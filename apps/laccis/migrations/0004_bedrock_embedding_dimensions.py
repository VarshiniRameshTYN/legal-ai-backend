"""Switch LACCIS clause embeddings to Titan-compatible vector dimensions."""

from django.db import migrations


_FORWARD = """
TRUNCATE TABLE laccis.clause_embeddings;
ALTER TABLE laccis.clause_embeddings
    ALTER COLUMN embedding TYPE laccis.vector(1024);
"""


_REVERSE = """
TRUNCATE TABLE laccis.clause_embeddings;
ALTER TABLE laccis.clause_embeddings
    ALTER COLUMN embedding TYPE laccis.vector(384);
"""


class Migration(migrations.Migration):

    dependencies = [
        ('laccis', '0003_clause_comments_and_reject_reason'),
    ]

    operations = [
        migrations.RunSQL(sql=_FORWARD, reverse_sql=_REVERSE),
    ]
