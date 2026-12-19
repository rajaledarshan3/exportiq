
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


def classify_document(
    text: str,
    filename: str,
    requested_type: Optional[str] = None,
) -> str:
    """Classify export documents using filename and document title."""

    if requested_type:
        requested = requested_type.strip()
        if requested.lower() not in {"auto-detect", "auto detect", ""}:
            return requested

    normalized_filename = re.sub(
        r"[_\-]+", " ", (filename or "").lower()
    )
    normalized_text = re.sub(
        r"\s+", " ", (text or "").lower()
    )

    # Filename is the strongest initial signal.
    filename_checks = [
        ("Packing List", r"\bpacking\s+list\b"),
        ("Commercial Invoice", r"\bcommercial\s+invoice\b|\btax\s+invoice\b"),
        ("Certificate of Origin", r"\bcertificate\s+of\s+origin\b"),
        ("Shipping Bill", r"\bshipping\s+bill\b"),
    ]

    for document_type, pattern in filename_checks:
        if re.search(pattern, normalized_filename):
            return document_type

    # Check document title in extracted text.
    title_checks = [
        ("Packing List", r"\bpacking\s+list\b"),
        ("Commercial Invoice", r"\bcommercial\s+invoice\b|\btax\s+invoice\b"),
        ("Certificate of Origin", r"\bcertificate\s+of\s+origin\b"),
        ("Shipping Bill", r"\bshipping\s+bill\b"),
    ]

    for document_type, pattern in title_checks:
        if re.search(pattern, normalized_text):
            return document_type

    return "General Export Document"


def _normalize_label(value: str) -> str:
    """Normalize labels for reliable comparison."""

    value = value.lower().strip()
    value = re.sub(r"[:\-]+$", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()



def _search_pattern(
    text: str,
    patterns: List[str],
    line_labels: Optional[List[str]] = None,
) -> Optional[str]:
    """Extract values from inline, next-line and PDF table layouts."""

    if not text:
        return None

    invalid_values = {
        "n/a", "na", "none", "-", "not specified"
    }

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    if line_labels:
        for line in lines:
            for label in line_labels:
                escaped_label = re.escape(label)
                escaped_label = escaped_label.replace(r"\ ", r"\s+")

                # Label and value separated by multiple spaces or tabs.
                match = re.match(
                    r"^\s*" + escaped_label + r"\s{2,}(.+?)\s*$",
                    line,
                    flags=re.IGNORECASE,
                )

                if match:
                    value = match.group(1).strip()
                    if value.lower() not in invalid_values:
                        return re.sub(r"\s+", " ", value)

                # Label and value separated by colon or dash.
                match = re.match(
                    r"^\s*" + escaped_label + r"\s*[:\-]\s*(.+?)\s*$",
                    line,
                    flags=re.IGNORECASE,
                )

                if match:
                    value = match.group(1).strip()
                    if value.lower() not in invalid_values:
                        return re.sub(r"\s+", " ", value)

        # Label on one line, value on next line.
        normalized_targets = {
            label.lower().strip() for label in line_labels
        }

        for index, line in enumerate(lines[:-1]):
            clean_label = re.sub(r"[:\-]+$", "", line).strip().lower()

            if clean_label in normalized_targets:
                value = lines[index + 1].strip()

                if value.lower() not in invalid_values:
                    return re.sub(r"\s+", " ", value)

    # Existing inline regex patterns.
    for pattern in patterns:
        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE | re.MULTILINE,
        )

        if match:
            value = match.group(1).strip()
            value = re.sub(r"\s+", " ", value)

            if value and value.lower() not in invalid_values:
                return value

    return None



def _parse_float(raw: Optional[str]) -> Optional[float]:
    """Convert a numeric string into a float."""

    if not raw:
        return None

    cleaned = re.sub(r"[^0-9.]", "", raw.replace(",", ""))

    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def compute_missing_fields(
    fields: ExtractedFieldsSchema,
    doc_type: str,
) -> List[str]:
    required = REQUIRED_FIELDS_BY_DOC_TYPE.get(
        doc_type,
        DEFAULT_REQUIRED_FIELDS,
    )

    missing: List[str] = []
    data = fields.model_dump()

    for key in required:
        value = data.get(key)

        if value is None or (
            isinstance(value, str) and not value.strip()
        ):
            missing.append(key)

    return missing


def extract_fields_deterministic(
    text: str,
    doc_type: str,
) -> ExtractedFieldsSchema:
    """Extract export document fields using deterministic patterns."""

    # EXPORTER
    exporter_name = _search_pattern(
        text,
        [
            r"(?:Exporter(?:\s*/\s*Shipper)?|Shipper\s*/\s*Exporter|Consignor)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=[
            "exporter",
            "exporter / shipper",
            "shipper / exporter",
            "consignor",
        ],
    )

    # IMPORTER
    importer_name = _search_pattern(
        text,
        [
            r"(?:Importer(?:\s*/\s*(?:Consignee|Buyer))?|Importer\s*/\s*Buyer|Consignee|Buyer|Bill\s*To)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=[
            "importer",
            "importer / consignee",
            "importer / buyer",
            "consignee",
            "buyer",
            "bill to",
        ],
    )

    # INVOICE NUMBER
    invoice_number = _search_pattern(
        text,
        [
            r"(?:Invoice\s*(?:Number|No\.?|#)|Ref\.?\s*Invoice\s*No\.?)\s*(?::|\s+-\s+)\s*([A-Z0-9\-\/]+)",
        ],
        line_labels=[
            "invoice number",
            "invoice no",
            "invoice no.",
            "ref invoice no",
        ],
    )

    # INVOICE DATE
    invoice_date = _search_pattern(
        text,
        [
            r"(?:Invoice\s*Date|Date\s*of\s*Issue|Date)\s*(?::|\s+-\s+)\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}[\/\-][0-9]{2}[\/\-][0-9]{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        ],
        line_labels=[
            "invoice date",
            "date of issue",
        ],
    )

    # PRODUCT DESCRIPTION / PRODUCT NAME
    product_description = _search_pattern(
        text,
        [
            r"(?:Product\s*Description|Description\s*of\s*Goods|Goods\s*Description|Item\s*Description|Product\s*Name|Product)\s*(?::|\s+-\s+)\s*(.+)",
        ],
        line_labels=[
            "product description",
            "description of goods",
            "goods description",
            "item description",
            "product name",
            "product",
        ],
    )

    # QUANTITY
    # Supports:
    # Quantity: 1000
    # Qty: 1000
    # Quantity & Unit: 1000 Cartons
    qty_raw = _search_pattern(
        text,
        [
            r"(?:Total\s*Quantity|Quantity\s*(?:&|and)\s*Unit|Quantity|Qty)\s*(?::|\s+-\s+)\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        ],
        line_labels=[
            "quantity",
            "total quantity",
            "qty",
            "quantity & unit",
            "quantity and unit",
        ],
    )

    # UNIT
    unit = _search_pattern(
        text,
        [
            r"(?:Unit\s*of\s*Measure|Unit|UOM)\s*(?::|\s+-\s+)\s*([A-Za-z]+(?:\s+[A-Za-z]+)?)",
            r"(?:Total\s*Quantity|Quantity\s*(?:&|and)\s*Unit|Quantity|Qty)\s*(?::|\s+-\s+)\s*[0-9][0-9,]*(?:\.[0-9]+)?\s*([A-Za-z]+)",
        ],
        line_labels=[
            "unit",
            "unit of measure",
            "uom",
        ],
    )

    # If quantity and unit are on the same line,
    # extract the unit from the quantity text.
    if not unit and qty_raw:
        unit_match = re.search(
            r"[0-9][0-9,]*(?:\.[0-9]+)?\s*([A-Za-z]+)",
            qty_raw,
        )

        if unit_match:
            unit = unit_match.group(1).strip()

    # DECLARED VALUE
    value_raw = _search_pattern(
        text,
        [
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|CIF\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*(?:[A-Z]{3}\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)",
        ],
        line_labels=[
            "declared value",
            "total value",
            "total invoice value",
            "fob value",
            "cif value",
            "total amount",
        ],
    )

    # CURRENCY
    currency = _search_pattern(
        text,
        [
            r"Currency\s*(?::|\s+-\s+)\s*([A-Z]{3})",
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|CIF\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*([A-Z]{3})\s*[0-9]",
            r"(?:Declared\s*Value|Total\s*(?:Invoice\s*)?Value|FOB\s*Value|CIF\s*Value|Total\s*Amount)\s*(?::|\s+-\s+)\s*[0-9][0-9,]*(?:\.[0-9]+)?\s*([A-Z]{3})",
        ],
        line_labels=[
            "currency",
        ],
    )

    # COUNTRY OF ORIGIN
    country_of_origin = _search_pattern(
        text,
        [
            r"(?:Country\s*of\s*Origin|Origin\s*Country)\s*(?::|\s+-\s+)\s*([A-Za-z][A-Za-z .'-]*)",
        ],
        line_labels=[
            "country of origin",
            "origin country",
        ],
    )

    # DESTINATION COUNTRY
    destination_country = _search_pattern(
        text,
        [
            r"(?:Destination\s*Country|Country\s*of\s*(?:Final\s*)?Destination|Final\s*Destination)\s*(?::|\s+-\s+)\s*([A-Za-z][A-Za-z .'-]*)",
        ],
        line_labels=[
            "destination country",
            "country of destination",
            "final destination",
        ],
    )

    # HS CODE
    hs_code = _search_pattern(
        text,
        [
            r"(?:HS\s*Code|HSN\s*Code|Tariff\s*Code|ITC-HS)\s*(?::|\s+-\s+)\s*([0-9]{4,10}(?:\.[0-9]{2,4})?)",
        ],
        line_labels=[
            "hs code",
            "hsn code",
            "tariff code",
            "itc-hs",
        ],
    )

    if hs_code:
        hs_code = hs_code.replace(".", "")

    # Build the existing Pydantic schema.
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
        confidence_notes="Extracted via deterministic parser from document text.",
    )

    schema.missing_fields = compute_missing_fields(
        schema,
        doc_type,
    )

    return schema


def _gemini_assist_extraction(
    text: str,
    doc_type: str,
    base: ExtractedFieldsSchema,
) -> Tuple[ExtractedFieldsSchema, bool]:
    """Use Gemini structured output to fill missing fields."""

    settings = get_settings()

    if not settings.gemini_configured or not text.strip():
        return base, False

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.GEMINI_API_KEY
        )

        prompt = (
            "You are an export documentation extraction assistant. "
            "Extract structured fields strictly from the supplied document. "
            "Do not guess or invent missing values. "
            "Return null for fields that are not present. "
            "Keep product names, company names, quantities and currencies "
            "faithful to the source document.\n\n"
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

        ai_fields = ExtractedFieldsSchema.model_validate(
            raw_json
        )

        # Preserve deterministic values.
        # Gemini fills only fields that are still missing.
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
            if (
                getattr(merged, field_name) is None
                and getattr(ai_fields, field_name) is not None
            ):
                setattr(
                    merged,
                    field_name,
                    getattr(ai_fields, field_name),
                )

        merged.confidence_notes = (
            "Extracted via deterministic parser + "
            "Gemini structured extraction (Pydantic-validated)."
        )

        merged.missing_fields = compute_missing_fields(
            merged,
            doc_type,
        )

        return merged, True

    except Exception as exc:
        logger.warning(
            "Gemini structured extraction fallback skipped: %s",
            exc,
        )
        return base, False


def extract_structured_fields(
    text: str,
    doc_type: str,
    use_ai_assist: bool = True,
) -> ExtractedFieldsSchema:
    """Run deterministic extraction and optionally Gemini assistance."""

    base = extract_fields_deterministic(
        text,
        doc_type,
    )

    if use_ai_assist and base.missing_fields:
        merged, _ = _gemini_assist_extraction(
            text,
            doc_type,
            base,
        )
        return merged

    return base
