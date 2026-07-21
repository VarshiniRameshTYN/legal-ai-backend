"""
laccis/extracter/extract.py — PDF/DOCX/TXT text extractor.

Ported from Tools/LACCIS-new/extracter/extract.py (Flask helpers stripped).
Contracts are read directly from their bytes (fetched from S3 — the single
source of truth), so there is no local-disk dependency. Digital documents
(text-based PDF / DOCX / TXT) take the fast, free, exact path: their text layer
is lifted out with pdfplumber / python-docx. A PDF with NO text layer (a scan /
image-only PDF) falls back to Claude Sonnet's vision — its pages are rendered to
images and transcribed by the multimodal model. That vision branch is the only
one that costs a model call; digital PDFs never reach it.

Heavy imports (pdfplumber, python-docx, pdf2image, boto3) are deferred to the
functions that actually need them so Django can boot without those packages.
"""

import os
from io import BytesIO

from apps.laccis.utils.logger import logger


def extract_text_from_file(file_name: str, data: bytes) -> str:
    """Extract text from the document `data` (its bytes) in PAGE-marker format.

    `file_name` is used only to determine the file type; `data` is the raw
    content fetched from S3.
    """
    ext = os.path.splitext(file_name)[1].lower()
    extracted_text = ""

    if ext == ".pdf":
        import pdfplumber

        text_content = ""
        pages_with_text = 0
        total_pages = 0

        with pdfplumber.open(BytesIO(data)) as pdf:
            total_pages = len(pdf.pages)
            for page_number, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text()
                if page_text and len(page_text.strip()) > 20:
                    pages_with_text += 1
                    text_content += page_text + " "
                    extracted_text += f"PAGE {page_number}\n"
                    extracted_text += "-" * 20 + "\n"
                    extracted_text += page_text + "\n\n"

        # No text layer → scanned / image-only PDF. Read it with Claude Sonnet's
        # vision instead of failing. This is the ONLY branch that pays for a
        # vision call — digital PDFs (which have a text layer) return above and
        # never reach here.
        if total_pages > 0 and (pages_with_text == 0 or len(text_content.strip()) < 50):
            logger.info("[Extract] %s has no text layer; transcribing via Sonnet vision", file_name)
            return _extract_scanned_pdf_via_vision(data)

        return extracted_text

    elif ext == ".docx":
        from docx import Document

        doc = Document(BytesIO(data))
        extracted_text += "PAGE 1\n" + "-" * 20 + "\n"
        for para in doc.paragraphs:
            if para.text.strip():
                extracted_text += para.text.strip() + "\n"
        return extracted_text

    elif ext == ".txt":
        content = data.decode("utf-8", errors="replace")
        return "PAGE 1\n" + "-" * 20 + "\n" + content

    raise ValueError(f"Unsupported file type: {ext}")


def _extract_scanned_pdf_via_vision(data: bytes) -> str:
    """Transcribe a scanned / image-only PDF with Claude Sonnet's vision.

    Only reached when a PDF has no extractable text layer. Each page is rendered
    to a PNG (pdf2image → poppler) and read directly by the multimodal model —
    no separate OCR service. Uses the Bedrock Converse API with the same region
    and LACCIS_AWS_* credentials as the LLM factory.
    """
    import boto3
    from pdf2image import convert_from_bytes

    from apps.laccis.ai.config.settings import AWS_REGION, BEDROCK_MODEL

    pages = convert_from_bytes(data, dpi=150)
    if not pages:
        raise ValueError("Could not render the scanned PDF for transcription.")

    client = boto3.client(
        "bedrock-runtime",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("LACCIS_AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("LACCIS_AWS_SECRET_ACCESS_KEY"),
    )
    prompt = (
        "Transcribe ALL text from this scanned contract page verbatim. Preserve "
        "clause headings, numbering, and reading order. Output only the transcribed "
        "text — no commentary, no summary, no markdown."
    )

    extracted_text = ""
    for page_number, image in enumerate(pages, start=1):
        buf = BytesIO()
        image.save(buf, format="PNG")
        resp = client.converse(
            modelId=BEDROCK_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"text": prompt},
                    {"image": {"format": "png", "source": {"bytes": buf.getvalue()}}},
                ],
            }],
            inferenceConfig={"maxTokens": 8192, "temperature": 0},
        )
        page_text = "".join(
            block.get("text", "")
            for block in resp["output"]["message"]["content"]
        ).strip()
        if page_text:
            extracted_text += f"PAGE {page_number}\n" + "-" * 20 + "\n" + page_text + "\n\n"

    if len(extracted_text.strip()) < 20:
        raise ValueError("The scanned PDF could not be transcribed (no readable text found).")

    logger.info("[Extract] Sonnet vision transcribed %d scanned page(s)", len(pages))
    return extracted_text
