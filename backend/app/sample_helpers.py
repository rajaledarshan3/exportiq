from __future__ import annotations

import shutil
from typing import List
from sqlalchemy.orm import Session

from app.core.config import UPLOAD_DIR
from app.documents.extractor import classify_document, extract_structured_fields
from app.documents.processor import extract_pdf_text
from app.models.models import Document, ExportProject, ExtractedField
from app.services.sample_generator import ensure_sample_export_pdfs


def load_sample_docs_into_project(db: Session, project: ExportProject) -> List[Document]:
    """Load the demonstration Commercial Invoice & Packing List PDFs into a project workspace."""
    sample_pdfs = ensure_sample_export_pdfs()
    proj_dir = UPLOAD_DIR / f"project_{project.id}"
    proj_dir.mkdir(parents=True, exist_ok=True)

    created: List[Document] = []
    for hint, src_path in [
        ("Commercial Invoice", sample_pdfs["commercial_invoice"]),
        ("Packing List", sample_pdfs["packing_list"]),
    ]:
        dest_path = proj_dir / src_path.name
        shutil.copy2(src_path, dest_path)

        raw_text, page_count, method, ocr_used, err = extract_pdf_text(dest_path)
        detected_type = classify_document(raw_text, src_path.name, hint)
        fields = extract_structured_fields(raw_text, detected_type, use_ai_assist=False)

        doc_row = Document(
            project_id=project.id,
            doc_type=detected_type,
            filename=src_path.name,
            original_filename=src_path.name,
            file_path=str(dest_path),
            file_size_bytes=dest_path.stat().st_size,
            mime_type="application/pdf",
            extraction_method=method,
            ocr_used=ocr_used,
            processing_status="processed" if not err else "warning",
            raw_text=raw_text,
            page_count=page_count,
            error_message=err,
            is_sample=True,
        )
        db.add(doc_row)
        db.flush()

        db.add(
            ExtractedField(
                document_id=doc_row.id,
                project_id=project.id,
                exporter_name=fields.exporter_name,
                importer_name=fields.importer_name,
                invoice_number=fields.invoice_number,
                invoice_date=fields.invoice_date,
                product_description=fields.product_description,
                quantity=fields.quantity,
                unit=fields.unit,
                declared_value=fields.declared_value,
                currency=fields.currency,
                country_of_origin=fields.country_of_origin,
                destination_country=fields.destination_country,
                hs_code=fields.hs_code,
                missing_fields=fields.missing_fields,
                confidence_notes=fields.confidence_notes,
                raw_structured_json=fields.model_dump(),
            )
        )
        created.append(doc_row)

    db.commit()
    for d in created:
        db.refresh(d)
    return created
