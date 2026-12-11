from __future__ import annotations

import json
import logging
import re
from typing import List, Optional, Tuple

from app.core.config import get_settings
from app.schemas.schemas import ExtractedFieldsSchema

logger = logging.getLogger(__name__)

REQUIRED_FIELDS_BY_DOC_TYPE = {
    "Commercial Invoice": [
        "exporter_name",
        "importer_name",
        "invoice_number",
        "invoice_date",
        "product_description",
        "quantity",
        "unit",
        "declared_value",
        "currency",
        "country_of_origin",
        "destination_country",
        "hs_code",
    ],
    "Packing List": [
        "exporter_name",
        "importer_name",
        "invoice_number",
        "product_description",
        "quantity",
        "unit",
        "country_of_origin",
        "destination_country",
    ],
    "Certificate of Origin": [
        "exporter_name",
        "importer_name",
        "product_description",
        "country_of_origin",
        "destination_country",
        "hs_code",
    ],
}

DEFAULT_REQUIRED_FIELDS = [
    "exporter_name",
    "importer_name",
    "product_description",
    "quantity",
    "country_of_origin",
    "destination_country",
]


def classify_document(text: str, filename: str, requested_type: Optional[str] = None) -> str:
    """Classify export PDF type using explicit hint or document text markers."""
    if requested_type and requested_type.strip() and requested_type != "Auto-Detect":
        return requested_type.strip()

    lowered = f"{filename}\n{text}".lower()
    if "packing list" in lowered or "gross weight" in lowered or "net weight" in lowered:
        if "commercial invoice" not in lowered:
            return "Packing List"
    if "commercial invoice" in lowered or "tax invoice" in lowered or "invoice no" in lowered:
        return "Commercial Invoice"
    if "certificate of origin" in lowered or "chamber of commerce" in lowered:
        return "Certificate of Origin"
    if "shipping bill" in lowered or "icegate" in lowered:
        return "Shipping Bill"
    return "General Export Document"


def _search_pattern(text: str, patterns: List[str], line_labels: Optional[List[str]] = None) -> Optional[str]:
    # 1. Check exact table-row layout: Label on line i, Value on line i+1
    if line_labels:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        normalized_targets = {lbl.lower() for lbl in line_labels}
        for idx, line in enumerate(lines[:-1]):
            clean_lbl = re.sub(r"[:\-]+$", "", line).strip().lower()
            if clean_lbl in normalized_targets:
                candidate = lines[idx + 1]
                if candidate.lower() not in {"n/a", "na", "none", "-", "not specified"}:
                    return re.sub(r"\s+", " ", candidate)

    # 2. Check inline Label: Value (avoid matching arrows like '->')
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            val = match.group(1).strip()
            val = re.sub(r"\s+", " ", val)
            if val and val.lower() not in {"n/a", "na", "none", "-", "not specified"}:
                return val
    return None


def _parse_float(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    cleaned = re.sub(r"[^0-9.]", "", raw.replace(",", ""))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def compute_missing_fields(fields: ExtractedFieldsSchema, doc_type: str) -> List[str]:
    required = REQUIRED_FIELDS_BY_DOC_TYPE.get(doc_type, DEFAULT_REQUIRED_FIELDS)
    missing: List[str] = []
    data = fields.model_dump()
    for key in required:
        val = data.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(key)
    return missing


def extract_fields_deterministic(text: str, doc_type: str) -> ExtractedFieldsSchema:
    """Deterministic key-value and pattern extraction from extracted PDF text."""
    exporter_name = _search_pattern(
        text,
        [
            r"(?:Exporter(?:\s*/\s*Shipper)?|Shipper\s*/\s*Exporter|Consignor)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=["exporter", "exporter / shipper", "shipper / exporter", "consignor"],
    )
    importer_name = _search_pattern(
        text,
        [
            r"(?:Importer(?:\s*/\s*Consignee)?|Consignee|Buyer|Bill\s*To)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=["importer", "importer / consignee", "consignee", "buyer", "bill to"],
    )
    invoice_number = _search_pattern(
        text,
        [
            r"(?:Invoice\s*(?:Number|No\.?|#)|Ref\.?\s*Invoice\s*No\.?)\s*(?::|\s+-\s+)\s*([A-Z0-9\-\/]+)",
        ],
        line_labels=["invoice number", "invoice no", "invoice no.", "ref invoice no"],
    )
    invoice_date = _search_pattern(
        text,
        [
            r"(?:Invoice\s*Date|Date\s*of\s*Issue|Date)\s*(?::|\s+-\s+)\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}[\/\-][0-9]{2}[\/\-][0-9]{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        ],
        line_labels=["invoice date", "date of issue"],
    )
    product_description = _search_pattern(
        text,
        [
            r"(?:Product\s*Description|Description\s*of\s*Goods|Goods\s*Description|Item\s*Description)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=["product description", "description of goods", "goods description", "item description"],
    )
    qty_raw = _search_pattern(
        text,
        [
            r"(?:Total\s*Quantity|Quantity|Qty)\s*(?::|\s+-\s+)\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        ],
        line_labels=["quantity", "total quantity", "qty"],
    )
    unit = _search_pattern(
        text,
        [
            r"(?:Unit(?:\s*of\s*Measure)?|UOM)\s*(?::|\s+-\s+)\s*([A-Za-z]+(?:\s+[A-Za-z]+)?)",
            r"(?:Total\s*Quantity|Quantity|Qty)\s*(?::|\s+-\s+)\s*[0-9][0-9,]*(?:\.[0-9]+)?\s*([A-Za-z]+)",
        ],
        line_labels=["unit", "unit of measure", "uom"],
    )
    value_raw = _search_pattern(
        text,
        [
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|CIF\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*(?:[A-Z]{3}\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)",
        ],
        line_labels=["declared value", "total value", "total invoice value", "fob value", "cif value", "total amount"],
    )
    currency = _search_pattern(
        text,
        [
            r"(?:Currency)\s*(?::|\s+-\s+)\s*([A-Z]{3})",
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*([A-Z]{3})\s*[0-9]",
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*[0-9][0-9,]*(?:\.[0-9]+)?\s*([A-Z]{3})",
        ],
        line_labels=["currency"],
    )
    country_of_origin = _search_pattern(
        text,
        [
            r"(?:Country\s*of\s*Origin|Origin\s*Country)\s*(?::|\s+-\s+)\s*([A-Za-z\s]+?)(?:\n|$)",
        ],
        line_labels=["country of origin", "origin country"],
    )
    destination_country = _search_pattern(
        text,
        [
            r"(?:Destination\s*Country|Country\s*of\s*(?:Final\s*)?Destination|Final\s*Destination)\s*(?::|\s+-\s+)\s*([A-Za-z\s]+?)(?:\n|$)",
        ],
        line_labels=["destination country", "country of destination", "final destination"],
    )
    hs_code = _search_pattern(
        text,
        [
            r"(?:HS\s*Code|HSN\s*Code|Tariff\s*Code|ITC-HS)\s*(?::|\s+-\s+)\s*([0-9]{4,10}(?:\.[0-9]{2,4})?)",
        ],
        line_labels=["hs code", "hsn code", "tariff code", "itc-hs"],
    )
    if hs_code:
        hs_code = hs_code.replace(".", "")

    schema = ExtractedFieldsSchema(
        exporter_name=exporter_name,
        importer_name=importer_name,
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        product_description=product_description,
        quantity=_parse_float(qty_raw),
        unit=unit,
        declared_value=_parse_float(value_raw),
        currency=currency.upper() if currency else None,
        country_of_origin=country_of_origin,
        destination_country=destination_country,
        hs_code=hs_code,
        confidence_notes="Extracted via deterministic parser from PDF text.",
    )
    schema.missing_fields = compute_missing_fields(schema, doc_type)
    return schema


def _gemini_assist_extraction(text: str, doc_type: str, base: ExtractedFieldsSchema) -> Tuple[ExtractedFieldsSchema, bool]:
    """Use Gemini structured output to fill missing fields and validate with Pydantic."""
    settings = get_settings()
    if not settings.gemini_configured or not text.strip():
        return base, False

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        prompt = (
            "Extract structured export document fields strictly from the provided document text. "
            "Do NOT guess or invent values that are not present in the text. Return null for absent fields.\n\n"
            f"Document Type: {doc_type}\n\n"
            f"Document Text:\n{text[:12000]}"
        )
        response = client.models.generate_content(
            model=settings.GEMINI_CHAT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtractedFieldsSchema,
                temperature=0.0,
            ),
        )
        raw_json = json.loads(response.text)
        ai_fields = ExtractedFieldsSchema.model_validate(raw_json)

        # Merge AI-extracted values only where deterministic parser left None
        merged = base.model_copy()
        for field_name in [
            "exporter_name",
            "importer_name",
            "invoice_number",
            "invoice_date",
            "product_description",
            "quantity",
            "unit",
            "declared_value",
            "currency",
            "country_of_origin",
            "destination_country",
            "hs_code",
        ]:
            if getattr(merged, field_name) is None and getattr(ai_fields, field_name) is not None:
                setattr(merged, field_name, getattr(ai_fields, field_name))

        merged.confidence_notes = (
            "Extracted via deterministic parser + Gemini structured extraction (Pydantic-validated)."
        )
        merged.missing_fields = compute_missing_fields(merged, doc_type)
        return merged, True
    except Exception as exc:
        logger.warning("Gemini structured extraction fallback skipped: %s", exc)
        return base, False


def extract_structured_fields(text: str, doc_type: str, use_ai_assist: bool = True) -> ExtractedFieldsSchema:
    """Run deterministic extraction and optionally Gemini structured assist."""
    base = extract_fields_deterministic(text, doc_type)
    if use_ai_assist and base.missing_fields:
        merged, _ = _gemini_assist_extraction(text, doc_type, base)
        return merged
    return base
