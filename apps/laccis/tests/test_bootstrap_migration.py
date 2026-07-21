"""LACCIS uses managed=False on its models because the schema is owned by
schema.sql in the original repo. Two prerequisites must exist on the
target DB before any LACCIS query works: the `vector` Postgres extension
and the `laccis` schema. Standalone deployments ran a one-off SQL script;
under tyn-server we want `manage.py migrate` to handle this so fresh
deployments boot without manual ops.
"""
from pathlib import Path

import pytest

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / 'migrations'


def test_bootstrap_migration_exists():
    candidates = sorted(MIGRATIONS_DIR.glob('0001_*.py'))
    assert candidates, (
        "laccis/migrations/0001_*.py is missing. Without it, fresh DBs lack "
        "the `vector` extension and `laccis` schema, and every LACCIS query "
        "fails until somebody runs schema.sql by hand."
    )


def test_bootstrap_migration_creates_vector_extension_and_schema():
    candidates = sorted(MIGRATIONS_DIR.glob('0001_*.py'))
    assert candidates, "Bootstrap migration not present"
    src = candidates[0].read_text(encoding='utf-8')
    assert 'CREATE EXTENSION IF NOT EXISTS vector' in src or \
        'CREATE EXTENSION IF NOT EXISTS "vector"' in src, (
            "Bootstrap migration must enable pgvector (CREATE EXTENSION IF NOT EXISTS vector)"
        )
    assert 'CREATE SCHEMA IF NOT EXISTS laccis' in src or \
        'CREATE SCHEMA IF NOT EXISTS "laccis"' in src, (
            "Bootstrap migration must create the `laccis` schema"
        )
