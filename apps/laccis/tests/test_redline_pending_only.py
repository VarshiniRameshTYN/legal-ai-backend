"""LACCIS redline DOCX preview must apply ONLY 'pending' suggestions on
top of the already-merged accepted edits. Including 'accepted' here
double-applies them (the accepted edit is already baked into
accepted_edited). Standalone backend/main.py:2132 makes this clear:
`if s[5] == 'pending'`.
"""
import os

import docx

from apps.laccis.views.redline import _build_redline_docx


def _docx_concat_t_text(path: str) -> str:
    """Concatenate every <w:t> text node in document order. Track-changes
    inserts (<w:ins>) keep their text in <w:t> too — we want both kept-text
    and inserted-text. We exclude <w:delText> (deletions). Difflib produces
    char-level edits, so a logical word like 'PATCHED' may be split across
    several <w:t> elements; we glue them back together."""
    doc = docx.Document(path)
    parts = []
    for elem in doc.element.iter():
        tag = elem.tag.rsplit('}', 1)[-1]
        if tag == 't' and elem.text:
            parts.append(elem.text)
    return ''.join(parts)


def _docx_concat_deltext(path: str) -> str:
    doc = docx.Document(path)
    parts = []
    for elem in doc.element.iter():
        tag = elem.tag.rsplit('}', 1)[-1]
        if tag == 'delText' and elem.text:
            parts.append(elem.text)
    return ''.join(parts)


def test_accepted_suggestions_are_not_re_applied_on_redline_docx(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cid = "c1"
    # Use single tokens so difflib doesn't split them across XML elements
    clause_rows = [(cid, "ORIGINAL", "INTACT", None)]
    all_sugs = [(cid, "INTACT", "REAPPLIED", "author", None, "accepted")]

    out_path = _build_redline_docx(clause_rows, all_sugs)
    try:
        text = _docx_concat_t_text(out_path)
        assert "REAPPLIED" not in text, (
            "Accepted suggestions are being re-applied on top of accepted_edited. "
            "Standalone backend filters to status == 'pending' only at the redline build step."
        )
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_pending_suggestions_are_applied(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cid = "c2"
    clause_rows = [(cid, "ORIGINAL", "BASE", None)]
    all_sugs = [(cid, "BASE", "PATCHED", "author", None, "pending")]

    out_path = _build_redline_docx(clause_rows, all_sugs)
    try:
        text = _docx_concat_t_text(out_path)
        assert "PATCHED" in text, (
            "Pending suggestions must still be applied to the redline preview"
        )
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)
