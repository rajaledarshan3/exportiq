from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db_status
from app.documents.processor import extract_pdf_text
from app.models.models import KnowledgeChunk, RegulatorySource, VectorEmbedding

logger = logging.getLogger(__name__)


def chunk_text(content: str, chunk_size: int = 850, overlap: int = 120) -> List[str]:
    """Split regulatory text into overlapping chunks along paragraph/sentence boundaries."""
    cleaned = re.sub(r"\r\n?", "\n", content).strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks: List[str] = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = f"{current}\n\n{para}".strip() if current else para
        else:
            if current:
                chunks.append(current)
            if len(para) <= chunk_size:
                tail = current[-overlap:] if current and overlap > 0 else ""
                current = f"{tail}\n{para}".strip() if tail else para
            else:
                # Split oversized paragraph cleanly
                start = 0
                while start < len(para):
                    end = min(start + chunk_size, len(para))
                    chunks.append(para[start:end].strip())
                    if end >= len(para):
                        break
                    start = max(0, end - overlap)
                current = ""

    if current:
        chunks.append(current)

    return chunks


def generate_gemini_embedding(text_input: str) -> Optional[List[float]]:
    """Generate a 768-dim vector embedding using the Gemini Embedding API."""
    settings = get_settings()
    if not settings.gemini_configured or not text_input.strip():
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        res = client.models.embed_content(
            model=settings.GEMINI_EMBEDDING_MODEL,
            contents=text_input[:8000],
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        if res and getattr(res, "embeddings", None):
            values = list(res.embeddings[0].values)
            if len(values) == 768:
                return values
            if len(values) > 768:
                return values[:768]
            return values + [0.0] * (768 - len(values))
    except Exception as exc:
        logger.warning("Gemini embedding call failed: %s", exc)
    return None


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _format_pgvector(vec: List[float]) -> str:
    return "[" + ",".join(f"{v:.8f}" for v in vec) + "]"


def ingest_knowledge_document(
    db: Session,
    *,
    title: str,
    content_text: str,
    department: str,
    category: str,
    official_url: Optional[str] = None,
    publication_date: Optional[str] = None,
    source_id: Optional[int] = None,
    is_sample: bool = False,
) -> Dict[str, Any]:
    """
    Chunk a regulatory document, attach metadata, generate Gemini embeddings (when configured),
    and store chunks + vectors in PostgreSQL.
    """
    settings = get_settings()
    db_status = get_db_status()
    chunks = chunk_text(content_text)
    if not chunks:
        return {"chunks_created": 0, "embeddings_generated": 0}

    # Remove previous chunks with same title to keep ingestion idempotent
    existing_chunks = db.query(KnowledgeChunk).filter(KnowledgeChunk.document_title == title).all()
    for old in existing_chunks:
        db.delete(old)
    db.flush()

    now = datetime.now(timezone.utc)
    embeddings_generated = 0
    created_ids: List[int] = []

    for idx, text_piece in enumerate(chunks):
        chunk_row = KnowledgeChunk(
            source_id=source_id,
            document_title=title,
            official_url=official_url,
            department=department,
            category=category,
            publication_date=publication_date,
            retrieval_date=now,
            chunk_index=idx,
            chunk_text=text_piece,
            token_estimate=max(1, len(text_piece.split())),
            is_sample=is_sample,
        )
        db.add(chunk_row)
        db.flush()
        created_ids.append(chunk_row.id)

        vec = generate_gemini_embedding(text_piece)
        if vec is not None:
            embeddings_generated += 1
            emb_row = VectorEmbedding(
                chunk_id=chunk_row.id,
                embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                embedding_dim=len(vec),
                embedding_json=vec,
            )
            db.add(emb_row)
            db.flush()

            if db_status.get("pgvector_enabled"):
                db.execute(
                    text("UPDATE vector_embeddings SET embedding = CAST(:vec AS vector) WHERE id = :id"),
                    {"vec": _format_pgvector(vec), "id": emb_row.id},
                )

    db.commit()
    return {
        "document_title": title,
        "chunks_created": len(created_ids),
        "embeddings_generated": embeddings_generated,
        "pgvector_enabled": bool(db_status.get("pgvector_enabled")),
    }


def ingest_pdf_to_knowledge_base(
    db: Session,
    *,
    pdf_path: Path,
    title: str,
    department: str,
    category: str,
    official_url: Optional[str] = None,
    publication_date: Optional[str] = None,
    is_sample: bool = False,
) -> Dict[str, Any]:
    """Extract PDF text via PyMuPDF (+ PaddleOCR fallback) and ingest into PostgreSQL RAG."""
    raw_text, page_count, method, ocr_used, err = extract_pdf_text(pdf_path)
    if not raw_text.strip():
        raise ValueError(err or f"Unable to extract text from {pdf_path.name}")
    result = ingest_knowledge_document(
        db,
        title=title,
        content_text=raw_text,
        department=department,
        category=category,
        official_url=official_url,
        publication_date=publication_date,
        is_sample=is_sample,
    )
    result["page_count"] = page_count
    result["extraction_method"] = method
    result["ocr_used"] = ocr_used
    return result


def backfill_missing_embeddings(db: Session) -> Dict[str, int]:
    """Generate Gemini embeddings for any PostgreSQL knowledge chunks that do not yet have vectors."""
    settings = get_settings()
    if not settings.gemini_configured:
        return {"processed": 0, "skipped_no_api_key": 1}

    db_status = get_db_status()
    chunks = (
        db.query(KnowledgeChunk)
        .outerjoin(VectorEmbedding, VectorEmbedding.chunk_id == KnowledgeChunk.id)
        .filter(VectorEmbedding.id.is_(None))
        .all()
    )
    processed = 0
    for ch in chunks:
        vec = generate_gemini_embedding(ch.chunk_text)
        if vec is None:
            continue
        emb_row = VectorEmbedding(
            chunk_id=ch.id,
            embedding_model=settings.GEMINI_EMBEDDING_MODEL,
            embedding_dim=len(vec),
            embedding_json=vec,
        )
        db.add(emb_row)
        db.flush()
        if db_status.get("pgvector_enabled"):
            db.execute(
                text("UPDATE vector_embeddings SET embedding = CAST(:vec AS vector) WHERE id = :id"),
                {"vec": _format_pgvector(vec), "id": emb_row.id},
            )
        processed += 1
    db.commit()
    return {"processed": processed, "skipped_no_api_key": 0}


def retrieve_relevant_chunks(
    db: Session,
    query: str,
    top_k: int = 5,
    category_filter: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Retrieve relevant knowledge chunks using:
    1. Native PostgreSQL pgvector cosine similarity (<=>) when Gemini embeddings + pgvector are available.
    2. PostgreSQL stored embedding cosine similarity when pgvector extension is unavailable.
    3. Deterministic PostgreSQL lexical relevance scoring when GEMINI_API_KEY is not configured
       or chunks have not yet been embedded.

    Returns: (results, retrieval_mode)
    """
    db_status = get_db_status()
    query_vec = generate_gemini_embedding(query)

    # 1. Native pgvector similarity search inside PostgreSQL
    if query_vec is not None and db_status.get("pgvector_enabled"):
        qvec_str = _format_pgvector(query_vec)
        where_cat = "AND kc.category = :category" if category_filter else ""
        sql = text(
            f"""
            SELECT
                kc.id AS chunk_id,
                kc.document_title,
                kc.department,
                kc.category,
                kc.official_url,
                kc.publication_date,
                kc.chunk_text,
                kc.is_sample,
                1 - (ve.embedding <=> CAST(:qvec AS vector)) AS similarity
            FROM vector_embeddings ve
            JOIN knowledge_chunks kc ON kc.id = ve.chunk_id
            WHERE ve.embedding IS NOT NULL {where_cat}
            ORDER BY ve.embedding <=> CAST(:qvec AS vector)
            LIMIT :top_k
            """
        )
        params: Dict[str, Any] = {"qvec": qvec_str, "top_k": top_k}
        if category_filter:
            params["category"] = category_filter
        rows = db.execute(sql, params).mappings().all()
        if rows:
            results = [
                {
                    "chunk_id": r["chunk_id"],
                    "document_title": r["document_title"],
                    "department": r["department"],
                    "category": r["category"],
                    "official_url": r["official_url"],
                    "publication_date": r["publication_date"],
                    "similarity": round(float(r["similarity"]), 4),
                    "excerpt": r["chunk_text"],
                    "is_sample": bool(r["is_sample"]),
                }
                for r in rows
            ]
            return results, "pgvector_cosine"

    # 2. PostgreSQL JSONB embedding similarity fallback (if embeddings exist without pgvector binary)
    if query_vec is not None:
        q = db.query(KnowledgeChunk, VectorEmbedding).join(
            VectorEmbedding, VectorEmbedding.chunk_id == KnowledgeChunk.id
        )
        if category_filter:
            q = q.filter(KnowledgeChunk.category == category_filter)
        pairs = q.all()
        scored: List[Tuple[float, KnowledgeChunk]] = []
        for ch, emb in pairs:
            if emb.embedding_json:
                sim = _cosine_similarity(query_vec, emb.embedding_json)
                scored.append((sim, ch))
        if scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            results = [
                {
                    "chunk_id": ch.id,
                    "document_title": ch.document_title,
                    "department": ch.department,
                    "category": ch.category,
                    "official_url": ch.official_url,
                    "publication_date": ch.publication_date,
                    "similarity": round(float(sim), 4),
                    "excerpt": ch.chunk_text,
                    "is_sample": bool(ch.is_sample),
                }
                for sim, ch in scored[:top_k]
            ]
            return results, "postgres_vector_fallback"

    # 3. Lexical keyword relevance over PostgreSQL knowledge_chunks (transparent non-embedding mode)
    q_chunks = db.query(KnowledgeChunk)
    if category_filter:
        q_chunks = q_chunks.filter(KnowledgeChunk.category == category_filter)
    all_chunks = q_chunks.all()

    stop_words = {
        "what", "are", "the", "for", "from", "to", "in", "of", "and", "or", "is", "a", "an",
        "how", "can", "do", "we", "i", "generally", "required", "with", "on", "by", "this",
    }
    terms = [
        t for t in re.findall(r"[a-z0-9]{2,}", query.lower())
        if t not in stop_words
    ]
    if not terms:
        terms = re.findall(r"[a-z0-9]{2,}", query.lower())

    lexical_scored: List[Tuple[float, KnowledgeChunk]] = []
    for ch in all_chunks:
        haystack = f"{ch.document_title} {ch.department} {ch.category} {ch.chunk_text}".lower()
        hits = sum(1 for t in terms if t in haystack)
        if hits > 0:
            score = min(0.95, hits / max(len(terms), 1))
            lexical_scored.append((score, ch))

    lexical_scored.sort(key=lambda x: x[0], reverse=True)
    results = [
        {
            "chunk_id": ch.id,
            "document_title": ch.document_title,
            "department": ch.department,
            "category": ch.category,
            "official_url": ch.official_url,
            "publication_date": ch.publication_date,
            "similarity": round(float(score), 4),
            "excerpt": ch.chunk_text,
            "is_sample": bool(ch.is_sample),
        }
        for score, ch in lexical_scored[:top_k]
    ]
    return results, "postgres_lexical_fallback"
