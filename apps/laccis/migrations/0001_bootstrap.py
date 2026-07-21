"""Bootstrap LACCIS schema dependencies.

LACCIS models declare ``managed = False`` because the schema lives in
``schema.sql`` from the legacy repo. This migration runs the two
prerequisites that schema.sql assumes: the pgvector extension and the
``laccis`` Postgres schema. Both are idempotent (IF NOT EXISTS).

Running this via ``manage.py migrate`` lets a fresh database boot the
LACCIS module without any out-of-band SQL execution.
"""
from django.db import migrations


CREATE_SQL = (
    'CREATE EXTENSION IF NOT EXISTS vector;'
    'CREATE SCHEMA IF NOT EXISTS laccis;'
)

# Reverse is intentionally a no-op. Dropping the schema would cascade-delete
# every LACCIS table; dropping the extension would break any other consumer.
REVERSE_SQL = migrations.RunSQL.noop


class Migration(migrations.Migration):

    initial = True

    dependencies: list[tuple[str, str]] = []

    operations = [
        migrations.RunSQL(sql=CREATE_SQL, reverse_sql=REVERSE_SQL),
    ]
