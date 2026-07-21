"""
laccis/extracter/run_agentic_classifier.py — standalone CLI for the agentic
clause extractor. Mirrors run_classifier.py's ergonomics for the LLM-based
path, so it can be sanity-checked against real documents before it's anywhere
near the live request path. Not used by the Django request path.

Needs Django settings (the LLM factory reads them) — run from the tyn-server
root with the project on PYTHONPATH:
    PYTHONPATH=. python modules/laccis/extracter/run_agentic_classifier.py --file path/to/extracted.txt
"""

import argparse
import json
import os
from pathlib import Path

import django


def main():
    parser = argparse.ArgumentParser(description="Run the agentic clause extractor over an extracted text file.")
    parser.add_argument(
        "--file",
        default=os.path.join(os.path.dirname(__file__), "extracted_texts", "Mutual NDA.txt"),
        help="Path to extracted .txt file (PAGE-marker format, same as extract_text_from_file() output).",
    )
    parser.add_argument(
        "--document",
        default="NDA",
        help="Document type label (e.g. NDA, MSA, SOW, RA). Default: NDA",
    )
    parser.add_argument(
        "--source",
        default="client",
        choices=["client", "legal", "unknown"],
        help="Source of the document — who uploaded it. Default: client",
    )
    args = parser.parse_args()

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
    django.setup()

    from apps.laccis.extracter.agentic_extract import extract_and_classify

    file_path = args.file
    if not os.path.exists(file_path):
        print(f"[X] File not found: {file_path}")
        return

    with open(file_path, "r", encoding="utf-8") as f:
        extracted_text = f.read()

    print(f"\n{'=' * 60}")
    print("  LACCIS Agentic Clause Extractor")
    print(f"{'=' * 60}")
    print(f"  File     : {file_path}")
    print(f"  Document : {args.document}")
    print(f"  Source   : {args.source}")
    print(f"{'=' * 60}\n")

    try:
        results = extract_and_classify(extracted_text, document=args.document, source=args.source)
    except Exception as exc:
        print(f"[X] Agentic extraction failed: {exc!r}")
        print("    (this is exactly the case trigger_extraction() falls back on in production)")
        return

    base_name = Path(file_path).stem
    output_path = Path(file_path).parent / (base_name + ".agentic.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"[OK] Extraction complete --> {output_path}\n")

    col_widths = {"clause_id": 14, "clause": 50, "content_id": 14, "page": 4}
    header = (
        f"{'clause_id':<{col_widths['clause_id']}}  "
        f"{'clause':<{col_widths['clause']}}  "
        f"{'content_id':<{col_widths['content_id']}}  "
        f"{'pg':>{col_widths['page']}}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['clause_id']:<{col_widths['clause_id']}}  "
            f"{r['clause']:<{col_widths['clause']}}  "
            f"{r['content_id']:<{col_widths['content_id']}}  "
            f"{str(r['page_number']):>{col_widths['page']}}"
        )

    print(f"\n{len(results)} record(s) saved to {output_path}")


if __name__ == "__main__":
    main()
