from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Tuple

import pymupdf

from app.core.config import BACKEND_DIR

logger = logging.getLogger(__name__)

_ocr_instance = None


def _get_paddle_ocr():
    """Lazily initialize PaddleOCR so startup stays fast when OCR is not needed."""
    global _ocr_instance
    if _ocr_instance is None:
        cache_dir = BACKEND_DIR / ".paddlex_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(cache_dir))
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        from paddleocr import PaddleOCR

        _ocr_instance = PaddleOCR(use_textline_orientation=True, lang="en")
    return _ocr_instance


def _run_paddle_ocr_on_image(image_path: str) -> str:
    """Run PaddleOCR on a rendered page image and return joined recognized lines."""
    ocr = _get_paddle_ocr()
    lines: list[str] = []

    # Support both PaddleOCR 2.x (.ocr) and PaddleOCR 3.x (.predict) APIs
    if hasattr(ocr, "predict"):
        results = ocr.predict(image_path)
        for res in results or []:
            if isinstance(res, dict):
                rec_texts = res.get("rec_texts") or []
                lines.extend(str(t) for t in rec_texts if t)
            elif hasattr(res, "get"):
                rec_texts = res.get("rec_texts") or []
                lines.extend(str(t) for t in rec_texts if t)
    else:
        results = ocr.ocr(image_path, cls=True)
        for page_res in results or []:
            if not page_res:
                continue
            for item in page_res:
                if len(item) >= 2 and isinstance(item[1], (list, tuple)):
                    lines.append(str(item[1][0]))

    return "\n".join(lines).strip()


def extract_pdf_text(pdf_path: Path, force_ocr: bool = False) -> Tuple[str, int, str, bool, str | None]:
    """
    Extract text from a PDF using PyMuPDF first, falling back to PaddleOCR
    for scanned/image-only PDFs or when force_ocr=True.

    Returns: (text, page_count, extraction_method, ocr_used, error_message)
    """
    if not pdf_path.exists():
        return "", 0, "none", False, f"File not found: {pdf_path}"

    doc = None
    try:
        doc = pymupdf.open(str(pdf_path))
        page_count = len(doc)
        pages_text: list[str] = []

        if not force_ocr:
            for page in doc:
                pages_text.append(page.get_text("text") or "")

        combined_text = "\n".join(pages_text).strip()

        # Use PaddleOCR if digital text is empty/minimal (scanned PDF) or force_ocr is requested
        if force_ocr or len(combined_text) < 40:
            ocr_pages: list[str] = []
            temp_dir = pdf_path.parent / "_ocr_tmp"
            temp_dir.mkdir(parents=True, exist_ok=True)
            try:
                for idx, page in enumerate(doc):
                    pix = page.get_pixmap(dpi=200)
                    img_path = temp_dir / f"{pdf_path.stem}_p{idx + 1}.png"
                    pix.save(str(img_path))
                    try:
                        page_ocr_text = _run_paddle_ocr_on_image(str(img_path))
                        if page_ocr_text:
                            ocr_pages.append(page_ocr_text)
                    finally:
                        if img_path.exists():
                            img_path.unlink(missing_ok=True)
            except Exception as ocr_exc:
                logger.warning("PaddleOCR processing failed for %s: %s", pdf_path.name, ocr_exc)
                if combined_text:
                    return combined_text, page_count, "pymupdf", False, f"OCR fallback warning: {ocr_exc}"
                return "", page_count, "paddleocr", True, f"PaddleOCR failed: {ocr_exc}"
            finally:
                if temp_dir.exists() and not any(temp_dir.iterdir()):
                    temp_dir.rmdir()

            ocr_text = "\n".join(ocr_pages).strip()
            if ocr_text:
                return ocr_text, page_count, "paddleocr", True, None
            if combined_text:
                return combined_text, page_count, "pymupdf", False, None
            return "", page_count, "paddleocr", True, "No extractable text found via PyMuPDF or PaddleOCR."

        return combined_text, page_count, "pymupdf", False, None

    except Exception as exc:
        logger.exception("PDF extraction error for %s", pdf_path)
        return "", 0, "error", False, str(exc)
    finally:
        if doc is not None:
            doc.close()
