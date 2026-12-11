from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import ChatMessage, ChatSession, ExportProject
from app.rag.pipeline import retrieve_relevant_chunks

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """You are ExportIQ AI Export Copilot, an enterprise export compliance and trade intelligence assistant for Indian exporters.

STRICT GROUNDING RULES:
1. Answer ONLY using the retrieved regulatory knowledge base excerpts and the active export workspace context provided below.
2. NEVER invent official rules, document requirements, legal conditions, HS codes, duty/incentive rates, or citations.
3. Every factual claim must cite the matching source title from the retrieved excerpts (e.g., [Source: <Document Title>]).
4. If the retrieved context does not contain enough reliable information to answer part or all of the question, explicitly say: "Official verification is required — the current knowledge base does not contain sufficient verified details on this point."
5. Never provide a legal guarantee of compliance. Always remind users to verify final shipment requirements with DGFT, CBIC/ICEGATE, customs brokers, or destination-country authorities.
"""


def _format_context_block(chunks: List[Dict[str, Any]]) -> str:
    blocks = []
    for idx, ch in enumerate(chunks, start=1):
        sample_tag = " [SAMPLE REGULATORY DATA]" if ch.get("is_sample") else ""
        url_part = f" | URL: {ch['official_url']}" if ch.get("official_url") else ""
        blocks.append(
            f"[{idx}] Source: {ch['document_title']}{sample_tag}\n"
            f"Department: {ch['department']} | Category: {ch['category']}{url_part} | Relevance: {ch['similarity']}\n"
            f"Excerpt:\n{ch['excerpt']}"
        )
    return "\n\n---\n\n".join(blocks)


def ask_export_copilot(
    db: Session,
    *,
    question: str,
    project_id: Optional[int] = None,
    session_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Execute RAG-grounded AI Export Copilot turn:
    1. Load active export workspace context if project_id is provided.
    2. Retrieve relevant knowledge-base chunks from PostgreSQL (pgvector or fallback).
    3. Persist user and assistant messages in PostgreSQL chat_sessions/chat_messages.
    4. Generate grounded answer via Gemini API (or transparent excerpt-only fallback when API key is missing).
    """
    settings = get_settings()

    project: Optional[ExportProject] = None
    if project_id is not None:
        project = db.query(ExportProject).filter(ExportProject.id == project_id).first()

    if session_id is not None:
        chat_session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    else:
        chat_session = None

    if chat_session is None:
        title = f"Copilot: {project.product_name} ({project.origin_country} -> {project.destination_country})" if project else "General Export Copilot Session"
        chat_session = ChatSession(project_id=project.id if project else None, title=title)
        db.add(chat_session)
        db.flush()

    # Load prior conversation history for context
    prior_messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == chat_session.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(8)
        .all()
    )

    # Save user message
    user_msg = ChatMessage(
        session_id=chat_session.id,
        role="user",
        content=question,
        citations_json=[],
    )
    db.add(user_msg)
    db.flush()

    # Enrich retrieval query with active workspace product/destination context
    enriched_query = question
    if project:
        enriched_query = (
            f"{question} | Product: {project.product_name} | Origin: {project.origin_country} | "
            f"Destination: {project.destination_country} | HS Code: {project.hs_code or 'unspecified'}"
        )

    retrieved_chunks, retrieval_mode = retrieve_relevant_chunks(db, enriched_query, top_k=5)
    relevant_chunks = [c for c in retrieved_chunks if c.get("similarity", 0) >= 0.15]

    if not relevant_chunks:
        answer = (
            "Insufficient verified information was found in the ExportIQ knowledge base to answer this question reliably.\n\n"
            "Official verification is required with DGFT (dgft.gov.in), CBIC/ICEGATE (icegate.gov.in), "
            "or the destination country's customs/product authority. You can also upload relevant official regulatory PDFs "
            "in the Knowledge Base module to index them for grounded retrieval."
        )
        grounding_status = "insufficient_context"
        confidence_note = f"No matching regulatory chunks exceeded the relevance threshold (mode: {retrieval_mode})."
        gemini_used = False
    elif not settings.gemini_configured:
        # Transparent non-fabricated fallback when GEMINI_API_KEY is not set
        bullets = []
        for idx, ch in enumerate(relevant_chunks[:4], start=1):
            sample_label = " (Sample Regulatory Reference)" if ch.get("is_sample") else ""
            snippet = ch["excerpt"][:420].replace("\n", " ").strip()
            bullets.append(
                f"{idx}. **{ch['document_title']}**{sample_label} [{ch['department']}]:\n"
                f"   \"{snippet}...\""
            )
        answer = (
            "GEMINI_API_KEY is not configured in the backend environment, so AI synthesis is currently disabled. "
            "Below are the relevant regulatory excerpts retrieved directly from PostgreSQL:\n\n"
            + "\n\n".join(bullets)
            + "\n\n*Verification Note: Configure `GEMINI_API_KEY` in `.env` for conversational Gemini synthesis, "
            "and always confirm final compliance rules with official authorities.*"
        )
        grounding_status = "retrieved_excerpts_only"
        confidence_note = f"Gemini API key not configured; returned PostgreSQL retrieval results ({retrieval_mode})."
        gemini_used = False
    else:
        workspace_ctx = (
            f"Active Export Workspace:\n"
            f"- Project: {project.title}\n"
            f"- Product: {project.product_name} (Category: {project.product_category or 'General'})\n"
            f"- Origin Country: {project.origin_country}\n"
            f"- Destination Country: {project.destination_country}\n"
            f"- HS Code: {project.hs_code or 'Not provided'} ({project.hs_verification_status})\n"
            if project
            else "No active export workspace selected.\n"
        )
        history_text = "\n".join(
            f"{m.role.upper()}: {m.content[:600]}" for m in prior_messages[-6:]
        )
        context_block = _format_context_block(relevant_chunks)

        prompt = (
            f"{workspace_ctx}\n"
            f"Recent Conversation:\n{history_text or 'None'}\n\n"
            f"Retrieved Knowledge Base Context:\n{context_block}\n\n"
            f"User Question: {question}\n\n"
            "Provide a clear, structured, well-cited answer strictly grounded in the Retrieved Knowledge Base Context. "
            "Explicitly state if any aspect requires official verification."
        )

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            resp = client.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.15,
                ),
            )
            answer = (resp.text or "").strip()
            if not answer:
                raise ValueError("Empty response returned by Gemini API.")
            grounding_status = "grounded_rag"
            confidence_note = f"Grounded in {len(relevant_chunks)} PostgreSQL knowledge chunks ({retrieval_mode})."
            gemini_used = True
        except Exception as exc:
            logger.exception("Gemini Copilot generation failed")
            answer = (
                f"Gemini API request encountered an error ({exc}). "
                "Retrieved regulatory references are listed in the Citations panel below; please verify requirements officially."
            )
            grounding_status = "gemini_error_with_citations"
            confidence_note = f"Gemini API error; {len(relevant_chunks)} PostgreSQL chunks retrieved ({retrieval_mode})."
            gemini_used = False

    assistant_msg = ChatMessage(
        session_id=chat_session.id,
        role="assistant",
        content=answer,
        citations_json=relevant_chunks,
        confidence_note=confidence_note,
    )
    db.add(assistant_msg)
    db.commit()

    return {
        "session_id": chat_session.id,
        "answer": answer,
        "citations": relevant_chunks,
        "grounding_status": grounding_status,
        "confidence_note": confidence_note,
        "gemini_used": gemini_used,
    }
