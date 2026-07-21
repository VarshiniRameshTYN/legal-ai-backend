"""Allow 'failed' as a document status.

The documents_status_check constraint omitted 'failed', so extraction failures
could never be persisted — set_status(..., 'failed') violated the constraint and
the document stayed stuck in 'processing' forever (with the recovery worker
re-trying it indefinitely). Add 'failed' to the allowed set.
"""

from django.db import migrations


_FORWARD = """
ALTER TABLE laccis.documents DROP CONSTRAINT IF EXISTS documents_status_check;
ALTER TABLE laccis.documents ADD CONSTRAINT documents_status_check
    CHECK (status = ANY (ARRAY['pending', 'uploaded', 'processing', 'approved', 'rejected', 'completed', 'failed']));
"""


_REVERSE = """
ALTER TABLE laccis.documents DROP CONSTRAINT IF EXISTS documents_status_check;
ALTER TABLE laccis.documents ADD CONSTRAINT documents_status_check
    CHECK (status = ANY (ARRAY['pending', 'uploaded', 'processing', 'approved', 'rejected', 'completed']));
"""


class Migration(migrations.Migration):

    dependencies = [
        ('laccis', '0004_bedrock_embedding_dimensions'),
    ]

    operations = [
        migrations.RunSQL(sql=_FORWARD, reverse_sql=_REVERSE),
    ]
