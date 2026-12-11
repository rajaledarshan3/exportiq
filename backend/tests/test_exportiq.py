from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.compliance.engine import suggest_hs_codes
from app.documents.extractor import (
    classify_document,
    compute_missing_fields,
    extract_fields_deterministic,
)
from app.documents.processor import extract_pdf_text
from app.main import app
from app.models.models import (
    Document,
    EligibilityCondition,
    ExportProject,
    ExtractedField,
    IncentiveScheme,
    RegulatoryAlert,
    RegulatoryDocumentVersion,
    RegulatorySource,
)
from app.rag.pipeline import chunk_text
from app.regulatory_monitor.monitor import _compute_text_diff, _hash_text, detect_affected_topics
from app.services.sample_generator import ensure_sample_export_pdfs


def test_sample_pdfs_and_pymupdf_extraction():
    paths = ensure_sample_export_pdfs()
    inv_path = paths["commercial_invoice"]
    pl_path = paths["packing_list"]
    assert inv_path.exists()
    assert pl_path.exists()

    inv_text, inv_pages, inv_method, inv_ocr, inv_err = extract_pdf_text(inv_path)
    assert inv_err is None
    assert inv_pages >= 1
    assert inv_method == "pymupdf"
    assert inv_ocr is False
    assert "AromaCraft Exports" in inv_text
    assert "33030040" in inv_text

    pl_text, pl_pages, pl_method, pl_ocr, pl_err = extract_pdf_text(pl_path)
    assert pl_err is None
    assert pl_pages >= 1
    assert "90" in pl_text


def test_structured_extraction_and_missing_fields():
    paths = ensure_sample_export_pdfs()
    inv_text, *_ = extract_pdf_text(paths["commercial_invoice"])
    pl_text, *_ = extract_pdf_text(paths["packing_list"])

    inv_type = classify_document(inv_text, paths["commercial_invoice"].name)
    pl_type = classify_document(pl_text, paths["packing_list"].name)
    assert inv_type == "Commercial Invoice"
    assert pl_type == "Packing List"

    inv_fields = extract_fields_deterministic(inv_text, inv_type)
    assert inv_fields.quantity == 100.0
    assert inv_fields.currency == "USD"
    assert inv_fields.declared_value == 4500.0
    assert inv_fields.hs_code == "33030040"
    assert inv_fields.invoice_number == "INV-EXP-2026-0412"
    assert inv_fields.missing_fields == []

    pl_fields = extract_fields_deterministic(pl_text, pl_type)
    assert pl_fields.quantity == 90.0
    assert pl_fields.currency == "AED"
    assert pl_fields.hs_code is None

    # Verify missing field detector flags absent fields on a minimal doc
    incomplete = extract_fields_deterministic("Exporter: Test Corp\nQuantity: 10", "Commercial Invoice")
    missing = compute_missing_fields(incomplete, "Commercial Invoice")
    assert "importer_name" in missing
    assert "invoice_number" in missing
    assert "hs_code" in missing


def test_scanned_pdf_triggers_ocr_path(tmp_path, monkeypatch):
    # Create an image-only PDF (no embedded text) so PyMuPDF text < 40 chars and OCR path is invoked
    from PIL import Image, ImageDraw

    img_path = tmp_path / "scanned.png"
    img = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "Commercial Invoice INV-999", fill="black")
    img.save(img_path)

    pdf_path = tmp_path / "scanned_invoice.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=200)
    page.insert_image(pymupdf.Rect(0, 0, 600, 200), filename=str(img_path))
    doc.save(str(pdf_path))
    doc.close()

    # Patch PaddleOCR runner to avoid downloading large OCR model weights during unit test
    monkeypatch.setattr(
        "app.documents.processor._run_paddle_ocr_on_image",
        lambda _: "Commercial Invoice\nInvoice Number: INV-999\nQuantity: 50\nCurrency: USD",
    )

    text, page_count, method, ocr_used, err = extract_pdf_text(pdf_path)
    assert err is None
    assert page_count == 1
    assert method == "paddleocr"
    assert ocr_used is True
    assert "INV-999" in text


def test_hs_classification_and_rag_chunking():
    suggestions = suggest_hs_codes("Eau de Parfum Floral Essence 100ml")
    assert suggestions
    assert suggestions[0]["hs_code"] == "33030040"

    long_doc = "\n\n".join([f"Paragraph {i}: Export regulatory clause for DGFT RoDTEP compliance." for i in range(30)])
    chunks = chunk_text(long_doc, chunk_size=400, overlap=60)
    assert len(chunks) >= 3
    assert all(len(c) <= 450 for c in chunks)


def test_regulatory_snapshot_diff_and_topic_detection():
    v1 = "DGFT RoDTEP Appendix 4R baseline for perfumes HS 33030040."
    v2 = "DGFT RoDTEP Appendix 4R updated notice for perfumes HS 33030040 and UAE Montaji labeling."
    assert _hash_text(v1) != _hash_text(v2)

    summary, prev_exc, new_exc = _compute_text_diff(v1, v2)
    assert "added" in summary or "removed" in summary
    assert "Montaji" in new_exc
    topics = detect_affected_topics(v2)
    assert "RoDTEP & Export Incentives" in topics
    assert "Cosmetics & Perfumery" in topics


def test_risk_engine_cross_document_mismatch_logic():
    from app.risk_engine.engine import _normalize_country, _token_similarity

    assert _normalize_country("UAE") == "united arab emirates"
    assert _normalize_country("United Arab Emirates") == "united arab emirates"
    assert _token_similarity("AromaCraft Exports Pvt. Ltd.", "AromaCraft Exports Pvt. Ltd.") == 1.0
    assert _token_similarity("Eau de Parfum Floral Essence 100ml", "Floral Essence Perfume Bottles 100ml") < 0.8


def test_fastapi_health_and_validation_endpoints():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["app"] == "ExportIQ"
    assert "database" in body
    assert "gemini_configured" in body

    # Upload validation test (non-PDF rejected)
    bad_upload = client.post(
        "/api/projects/1/documents/upload",
        files={"file": ("not_a_pdf.txt", b"hello world", "text/plain")},
        data={"doc_type": "Commercial Invoice"},
    )
    # Either 404 (if DB disconnected / project missing) or 400 (validation error) — never 500!
    assert bad_upload.status_code in (400, 404)


def test_reportlab_pdf_generation_pipeline(tmp_path):
    from app.services.sample_generator import _build_pdf

    out_pdf = tmp_path / "test_report.pdf"
    _build_pdf(
        out_pdf,
        "TEST REPORT",
        "Sample Subtitle",
        [["Field", "Value"], ["Product", "Perfume"]],
        "Footer",
    )
    assert out_pdf.exists()
    assert out_pdf.read_bytes()[:4] == b"%PDF"
