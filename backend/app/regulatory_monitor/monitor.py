from __future__ import annotations

import difflib
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.models import (
    RegulatoryAlert,
    RegulatoryDocumentVersion,
    RegulatorySource,
)
from app.rag.pipeline import ingest_knowledge_document

logger = logging.getLogger(__name__)

TOPIC_KEYWORDS = {
    "RoDTEP & Export Incentives": ["rodtep", "drawback", "advance authorisation", "epcg", "incentive", "remission"],
    "Cosmetics & Perfumery": ["perfume", "cosmetic", "fragrance", "montaji", "alcohol", "3303"],
    "UAE Customs & CEPA": ["uae", "cepa", "dubai", "certificate of origin", "moiat", "customs"],
    "Customs & ICEGATE Filing": ["shipping bill", "icegate", "cbic", "dgft", "hs code", "itc-hs"],
    "Dangerous Goods / Transport": ["msds", "flammable", "iata", "imdg", "un 1266", "dangerous goods"],
}


def detect_affected_topics(text: str) -> List[str]:
    lowered = text.lower()
    matched = [
        topic
        for topic, keywords in TOPIC_KEYWORDS.items()
        if any(kw in lowered for kw in keywords)
    ]
    return matched or ["General Export Compliance"]


def _hash_text(content: str) -> str:
    normalized = "\n".join(line.strip() for line in content.splitlines() if line.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _compute_text_diff(old_text: str, new_text: str) -> tuple[str, str, str]:
    old_lines = [l.strip() for l in old_text.splitlines() if l.strip()]
    new_lines = [l.strip() for l in new_text.splitlines() if l.strip()]
    diff = list(difflib.unified_diff(old_lines, new_lines, lineterm="", n=1))
    added = [l[1:] for l in diff if l.startswith("+") and not l.startswith("+++")]
    removed = [l[1:] for l in diff if l.startswith("-") and not l.startswith("---")]

    summary_parts = []
    if added:
        summary_parts.append(f"{len(added)} line(s) added")
    if removed:
        summary_parts.append(f"{len(removed)} line(s) removed/modified")
    summary = "; ".join(summary_parts) if summary_parts else "Content checksum changed"

    prev_excerpt = "\n".join(removed[:5])[:800] if removed else old_text[:400]
    new_excerpt = "\n".join(added[:5])[:800] if added else new_text[:400]
    return summary, prev_excerpt, new_excerpt


def record_source_snapshot(
    db: Session,
    source: RegulatorySource,
    content_text: str,
    *,
    is_sample: bool = False,
    index_in_rag: bool = True,
) -> Dict[str, Any]:
    """
    Save a new regulatory document snapshot, compare against the latest previous snapshot,
    and generate a dated RegulatoryAlert if meaningful changes are detected.
    """
    now = datetime.now(timezone.utc)
    cleaned = content_text.strip()
    if not cleaned:
        source.check_status = "Empty Content"
        source.last_checked_at = now
        source.last_error = "Retrieved document contained no readable text."
        db.commit()
        return {"changed": False, "alert_created": False, "status": source.check_status}

    new_hash = _hash_text(cleaned)
    latest_version: Optional[RegulatoryDocumentVersion] = (
        db.query(RegulatoryDocumentVersion)
        .filter(RegulatoryDocumentVersion.source_id == source.id)
        .order_by(RegulatoryDocumentVersion.retrieved_at.desc(), RegulatoryDocumentVersion.id.desc())
        .first()
    )

    if latest_version is None:
        version = RegulatoryDocumentVersion(
            source_id=source.id,
            content_hash=new_hash,
            content_text=cleaned,
            retrieved_at=now,
            change_summary="Initial snapshot recorded.",
        )
        db.add(version)
        source.check_status = "Snapshot Recorded (Baseline)"
        source.last_checked_at = now
        source.last_error = None
        db.commit()

        if index_in_rag:
            try:
                ingest_knowledge_document(
                    db,
                    title=source.title,
                    content_text=cleaned,
                    department=source.department,
                    category=source.category,
                    official_url=source.url,
                    source_id=source.id,
                    is_sample=is_sample,
                )
            except Exception as exc:
                logger.warning("RAG indexing skipped during snapshot save: %s", exc)

        return {"changed": False, "alert_created": False, "status": source.check_status, "hash": new_hash}

    if latest_version.content_hash == new_hash:
        source.check_status = "Checked — No Changes Detected"
        source.last_checked_at = now
        source.last_error = None
        db.commit()
        return {"changed": False, "alert_created": False, "status": source.check_status, "hash": new_hash}

    # Content changed -> store new snapshot and create dated alert
    change_summary, prev_excerpt, new_excerpt = _compute_text_diff(latest_version.content_text, cleaned)
    topics = detect_affected_topics(new_excerpt + "\n" + cleaned[:1500])

    new_version = RegulatoryDocumentVersion(
        source_id=source.id,
        content_hash=new_hash,
        content_text=cleaned,
        retrieved_at=now,
        change_summary=change_summary,
    )
    db.add(new_version)

    alert = RegulatoryAlert(
        source_id=source.id,
        title=f"Regulatory Update Detected: {source.title}",
        alert_date=now,
        change_summary=change_summary,
        affected_topics=topics,
        severity="High" if any("RoDTEP" in t or "Cosmetics" in t or "UAE" in t for t in topics) else "Medium",
        previous_excerpt=prev_excerpt,
        new_excerpt=new_excerpt,
        is_sample=is_sample,
    )
    db.add(alert)

    source.check_status = "Change Detected — Alert Created"
    source.last_checked_at = now
    source.last_error = None
    db.commit()
    db.refresh(alert)

    if index_in_rag:
        try:
            ingest_knowledge_document(
                db,
                title=source.title,
                content_text=cleaned,
                department=source.department,
                category=source.category,
                official_url=source.url,
                source_id=source.id,
                is_sample=is_sample,
            )
        except Exception as exc:
            logger.warning("RAG re-indexing skipped on update: %s", exc)

    return {
        "changed": True,
        "alert_created": True,
        "alert_id": alert.id,
        "change_summary": change_summary,
        "affected_topics": topics,
        "status": source.check_status,
        "hash": new_hash,
    }


def refresh_regulatory_source(db: Session, source: RegulatorySource) -> Dict[str, Any]:
    """
    Fetch accessible content from source.url using httpx, extract readable text (HTML or PDF),
    and compare against previous snapshot. Reports exact failure if source cannot be accessed.
    """
    now = datetime.now(timezone.utc)
    if not source.url:
        source.check_status = "No URL Configured (PDF Snapshot Mode)"
        source.last_checked_at = now
        source.last_error = "No remote URL configured; upload a new PDF snapshot to compare changes."
        db.commit()
        return {"ok": False, "status": source.check_status, "error": source.last_error}

    try:
        headers = {
            "User-Agent": "ExportIQ-RegulatoryMonitor/1.0 (+https://exportiq.local)",
            "Accept": "text/html,application/pdf,application/xhtml+xml;q=0.9,*/*;q=0.8",
        }
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(source.url, headers=headers)
            resp.raise_for_status()

        content_type = resp.headers.get("content-type", "").lower()
        extracted_text = ""

        if "pdf" in content_type or source.url.lower().endswith(".pdf"):
            doc = pymupdf.open(stream=resp.content, filetype="pdf")
            try:
                extracted_text = "\n".join(page.get_text("text") or "" for page in doc).strip()
            finally:
                doc.close()
        else:
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "noscript", "nav", "footer"]):
                tag.decompose()
            extracted_text = "\n".join(
                line.strip() for line in soup.get_text("\n").splitlines() if line.strip()
            )

        if len(extracted_text) < 50:
            source.check_status = "Retrieved — Insufficient Readable Text"
            source.last_checked_at = now
            source.last_error = "Page returned minimal text (possibly JavaScript-rendered or gated)."
            db.commit()
            return {"ok": False, "status": source.check_status, "error": source.last_error}

        outcome = record_source_snapshot(db, source, extracted_text, is_sample=source.is_sample)
        outcome["ok"] = True
        return outcome

    except Exception as exc:
        source.check_status = "Retrieval Failed"
        source.last_checked_at = now
        source.last_error = str(exc)
        db.commit()
        return {
            "ok": False,
            "status": source.check_status,
            "error": str(exc),
        }
