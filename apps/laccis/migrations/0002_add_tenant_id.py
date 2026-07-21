"""Add tenant_id to all LACCIS tables for multi-tenant isolation.

Each NIFO org (enterprise-N or startup-N) gets its own data silo.
Existing rows default to '' (empty string) — they remain visible only to
requests whose derived tenant_id is also ''. Back-filling should be done
out-of-band once the NIFO user → tenant mapping is confirmed.
"""
from django.db import migrations

_ADD_COLUMNS = """
ALTER TABLE laccis.users              ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.documents          ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.clauses            ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.document_reviews   ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.edited_clauses     ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.clause_suggestions ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.shared_contracts   ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.activity_log       ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.messages           ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
ALTER TABLE laccis.clause_embeddings  ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '';
"""

_ADD_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_laccis_documents_tenant         ON laccis.documents(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_shared_contracts_tenant  ON laccis.shared_contracts(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_activity_log_tenant      ON laccis.activity_log(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_clauses_tenant           ON laccis.clauses(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_clause_suggestions_tenant ON laccis.clause_suggestions(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_messages_tenant          ON laccis.messages(tenant_id);
CREATE INDEX IF NOT EXISTS idx_laccis_users_tenant             ON laccis.users(tenant_id);
"""

# Reverse: drop the indexes (columns are intentionally not dropped on reverse
# because removing a NOT NULL column is destructive and requires a table rewrite).
_DROP_INDEXES = """
DROP INDEX IF EXISTS laccis.idx_laccis_documents_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_shared_contracts_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_activity_log_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_clauses_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_clause_suggestions_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_messages_tenant;
DROP INDEX IF EXISTS laccis.idx_laccis_users_tenant;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('laccis', '0001_bootstrap'),
    ]

    operations = [
        migrations.RunSQL(
            sql=_ADD_COLUMNS + _ADD_INDEXES,
            reverse_sql=_DROP_INDEXES,
        ),
    ]
