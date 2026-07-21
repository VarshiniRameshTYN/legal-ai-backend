from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand

from apps.laccis.services.document_service import UPLOADS_DIR
from apps.laccis.synthetic_seed import (
    ACTIVITIES,
    CLAUSE_COMMENTS,
    CLIENT_DOCUMENTS,
    DEMO_TENANT_ID,
    DOCUMENT_REVIEWS,
    EDITED_CLAUSES,
    MESSAGES,
    SHARED_CONTRACTS,
    SUGGESTIONS,
    TEMPLATE_CLAUSES,
    TEMPLATES,
    USERS,
    all_documents,
    counts,
)
from apps.laccis.utils.database import laccis_cursor


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf(title: str, lines: list[str]) -> bytes:
    body_lines = [title] + lines
    text_ops = ["BT", "/F1 14 Tf", "50 780 Td", f"({_pdf_escape(body_lines[0])}) Tj"]
    y_step = 22
    current_y = 780
    for line in body_lines[1:]:
        current_y -= y_step
        text_ops.append(f"50 {current_y} Td")
        text_ops.append(f"({_pdf_escape(line)}) Tj")
    text_ops.append("ET")
    stream = "\n".join(text_ops).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Length "
        + str(len(stream)).encode("ascii")
        + b" >> stream\n"
        + stream
        + b"\nendstream endobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    xref_positions = [0]
    for obj in objects:
        xref_positions.append(len(pdf))
        pdf.extend(obj)
    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(xref_positions)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for pos in xref_positions[1:]:
        pdf.extend(f"{pos:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(xref_positions)} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(pdf)


def write_pdf(path: Path, title: str, lines: list[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = build_simple_pdf(title, lines)
    path.write_bytes(content)
    return len(content)


def cleanup_demo_seed(tenant_id: str) -> None:
    with laccis_cursor() as cur:
        cur.execute("DELETE FROM laccis.clause_comments WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.clause_suggestions WHERE tenant_id = %s", (tenant_id,))
        cur.execute(
            """
            DELETE FROM laccis.edited_clauses
            WHERE content_id IN (
                SELECT content_id FROM laccis.clauses WHERE tenant_id = %s
            )
            """,
            (tenant_id,),
        )
        cur.execute("DELETE FROM laccis.document_reviews WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.clause_embeddings WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.clauses WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.messages WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.activity_log WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.shared_contracts WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.documents WHERE tenant_id = %s", (tenant_id,))
        cur.execute("DELETE FROM laccis.users WHERE tenant_id = %s", (tenant_id,))


class Command(BaseCommand):
    help = "Seed an isolated synthetic LACCIS demo tenant with realistic documents, clauses, reviews, and collaboration data."

    def add_arguments(self, parser):
        parser.add_argument("--tenant-id", default=DEMO_TENANT_ID)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        tenant_id = options["tenant_id"]
        dry_run = options["dry_run"]

        summary = counts()
        summary["tenant_id"] = tenant_id

        if dry_run:
            self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
            return

        cleanup_demo_seed(tenant_id)

        # Remove old tenant-owned local files before recreating them.
        for doc in list(all_documents()) + list(SHARED_CONTRACTS):
            target = UPLOADS_DIR / doc.file_slug
            if target.exists():
                target.unlink()

        document_sizes: dict[str, int] = {}
        for doc in all_documents():
            title = doc.filename.replace(".pdf", "").replace("-", " ").title()
            lines = [
                f"Document type: {doc.template_type or doc.document_type}",
                f"Prepared for seed tenant: {tenant_id}",
                f"Record id: {doc.id}",
            ]
            size = write_pdf(UPLOADS_DIR / doc.file_slug, title, lines)
            document_sizes[doc.id] = size

        contract_sizes: dict[str, int] = {}
        for contract in SHARED_CONTRACTS:
            title = contract.filename.replace(".pdf", "").replace("-", " ").title()
            lines = [
                f"Shared contract type: {contract.document_type}",
                f"Client id: {contract.client_id}",
                f"Contract id: {contract.id}",
            ]
            size = write_pdf(UPLOADS_DIR / contract.file_slug, title, lines)
            contract_sizes[contract.id] = size

        with laccis_cursor() as cur:
            cur.executemany(
                """
                INSERT INTO laccis.users
                    (id, name, email, password_hash, role, created_at,
                     nda_accepted, nda_rejected, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        user.id,
                        user.name,
                        user.email,
                        user.password_hash,
                        user.role,
                        user.created_at,
                        user.nda_accepted,
                        user.nda_rejected,
                        tenant_id,
                    )
                    for user in USERS
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.documents
                    (id, filename, document_type, user_id, user_email, user_role,
                     size, status, shared_with, uploaded_at, file_path, s3_url, s3_key,
                     template_type, is_finalized, client_marked_final, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL,
                        %s, %s, %s, %s)
                """,
                [
                    (
                        doc.id,
                        doc.filename,
                        doc.document_type,
                        doc.user_id,
                        doc.user_email,
                        doc.user_role,
                        document_sizes[doc.id],
                        doc.status,
                        json.dumps(list(doc.shared_with)),
                        doc.uploaded_at,
                        str(UPLOADS_DIR / doc.file_slug),
                        doc.template_type,
                        doc.is_finalized,
                        doc.client_marked_final,
                        tenant_id,
                    )
                    for doc in TEMPLATES + CLIENT_DOCUMENTS
                ],
            )

            template_meta = {
                doc.id: (doc.template_type or doc.document_type)
                for doc in TEMPLATES
            }
            clause_rows = []
            for template_id, clauses in TEMPLATE_CLAUSES.items():
                for clause in clauses:
                    clause_rows.append(
                        (
                            clause["clause_id"],
                            clause["clause_type"],
                            clause["content_id"],
                            clause["content"],
                            clause["page_number"],
                            template_meta[template_id],
                            "legal",
                            template_id,
                            "approved",
                            tenant_id,
                        )
                    )
            client_doc_types = {doc.id: doc.document_type for doc in CLIENT_DOCUMENTS}
            for document_id, reviews in DOCUMENT_REVIEWS.items():
                document_type = client_doc_types[document_id]
                for clause in reviews:
                    clause_rows.append(
                        (
                            clause["clause_id"],
                            clause["clause_type"],
                            clause["content_id"],
                            clause["content"],
                            clause["page_number"],
                            document_type,
                            "client",
                            document_id,
                            "approved" if clause.get("status") == "approved" else "pending",
                            tenant_id,
                        )
                    )

            cur.executemany(
                """
                INSERT INTO laccis.clauses
                    (clause_id, clause, content_id, content, page_number,
                     document, source, document_id, approval_status, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                clause_rows,
            )

            client_uploaded_at = {doc.id: doc.uploaded_at for doc in CLIENT_DOCUMENTS}
            cur.executemany(
                """
                INSERT INTO laccis.document_reviews (document_id, review_data, created_at, tenant_id)
                VALUES (%s, %s, %s, %s)
                """,
                [
                    (
                        document_id,
                        json.dumps(list(reviews)),
                        client_uploaded_at[document_id],
                        tenant_id,
                    )
                    for document_id, reviews in DOCUMENT_REVIEWS.items()
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.edited_clauses
                    (content_id, original_clause, edited_clause, comment, updated_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                [
                    (
                        edit["content_id"],
                        edit["original_clause"],
                        edit["edited_clause"],
                        edit["comment"],
                    )
                    for edit in EDITED_CLAUSES
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.clause_suggestions
                    (id, clause_id, clause, content_id, content, page_number, document,
                     document_id, change_type, original_text, suggested_text, author,
                     timestamp, status, tenant_id, reject_reason)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        suggestion["id"],
                        suggestion["clause_id"],
                        suggestion["clause"],
                        suggestion["content_id"],
                        suggestion["content"],
                        suggestion["page_number"],
                        suggestion["document"],
                        suggestion["document_id"],
                        suggestion["change_type"],
                        suggestion["original_text"],
                        suggestion["suggested_text"],
                        suggestion["author"],
                        suggestion["timestamp"],
                        suggestion["status"],
                        tenant_id,
                        suggestion["reject_reason"],
                    )
                    for suggestion in SUGGESTIONS
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.clause_comments
                    (id, document_id, content_id, author, author_id, text, created_at, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        comment["id"],
                        comment["document_id"],
                        comment["content_id"],
                        comment["author"],
                        comment["author_id"],
                        comment["text"],
                        comment["created_at"],
                        tenant_id,
                    )
                    for comment in CLAUSE_COMMENTS
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.messages (id, sender_id, recipient_id, content, timestamp, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        message["id"],
                        message["sender_id"],
                        message["recipient_id"],
                        message["content"],
                        message["timestamp"],
                        tenant_id,
                    )
                    for message in MESSAGES
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.activity_log (id, user_id, client_id, action, details, timestamp, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        activity["id"],
                        activity["user_id"],
                        activity["client_id"],
                        activity["action"],
                        activity["details"],
                        activity["timestamp"],
                        tenant_id,
                    )
                    for activity in ACTIVITIES
                ],
            )

            cur.executemany(
                """
                INSERT INTO laccis.shared_contracts
                    (id, filename, document_type, client_id, shared_by, shared_by_email,
                     message, size, status, shared_at, accepted_at, file_path, s3_key, s3_url,
                     is_finalized, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL, %s, %s)
                """,
                [
                    (
                        contract.id,
                        contract.filename,
                        contract.document_type,
                        contract.client_id,
                        contract.shared_by,
                        contract.shared_by_email,
                        contract.message,
                        contract_sizes[contract.id],
                        contract.status,
                        contract.shared_at,
                        contract.accepted_at,
                        str(UPLOADS_DIR / contract.file_slug),
                        contract.is_finalized,
                        tenant_id,
                    )
                    for contract in SHARED_CONTRACTS
                ],
            )

        summary["tenant_id"] = tenant_id
        self.stdout.write(json.dumps(summary, indent=2, sort_keys=True))
