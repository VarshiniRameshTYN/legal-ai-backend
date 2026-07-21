"""Add threaded clause comments + reject_reason for suggestions.

Adds:
  - laccis.clause_comments — append-only conversation per clause.
  - laccis.clause_suggestions.reject_reason — captured when a suggestion is
    rejected so the proposer can see why.
"""

from django.db import migrations


_FORWARD = """
CREATE TABLE IF NOT EXISTS laccis.clause_comments (
    id           text PRIMARY KEY,
    document_id  text NOT NULL,
    content_id   text NOT NULL,
    author       text NOT NULL,
    author_id    text NOT NULL DEFAULT '',
    text         text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT NOW(),
    tenant_id    text NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_clause_comments_doc_content
    ON laccis.clause_comments(document_id, content_id);

CREATE INDEX IF NOT EXISTS idx_clause_comments_tenant
    ON laccis.clause_comments(tenant_id);

ALTER TABLE laccis.clause_suggestions
    ADD COLUMN IF NOT EXISTS reject_reason text;
"""


_REVERSE = """
DROP INDEX IF EXISTS laccis.idx_clause_comments_doc_content;
DROP INDEX IF EXISTS laccis.idx_clause_comments_tenant;
DROP TABLE IF EXISTS laccis.clause_comments;
ALTER TABLE laccis.clause_suggestions DROP COLUMN IF EXISTS reject_reason;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('laccis', '0002_add_tenant_id'),
    ]

    operations = [
        migrations.RunSQL(sql=_FORWARD, reverse_sql=_REVERSE),
    ]
