"""
laccis/utils/database.py — sync PostgreSQL access via Django's default connection.

LACCIS tables live in the `laccis` schema of the default tyn-server Neon DB.
There is NO separate DATABASES alias: we use `from django.db import connection`
(the default connection) directly and schema-qualify every query as
`laccis.table_name`.

Primary entry point:
    with laccis_cursor() as cur:
        cur.execute('SELECT id FROM laccis.documents WHERE ...')

Legacy compatibility:
    with DBConnection() as conn:
        cur = conn.cursor()
        cur.execute('INSERT INTO laccis.users ...')
"""

from contextlib import contextmanager

from django.db import connection, transaction

from apps.laccis.utils.logger import logger


# ── Primary API ──────────────────────────────────────────────────────────────

@contextmanager
def laccis_cursor():
    """
    Yield a cursor against the default Django connection (same Neon DB as the
    rest of tyn-server). Callers are responsible for schema-qualifying their
    SQL (e.g. `SELECT ... FROM laccis.documents`).

    Wraps each use in transaction.atomic() so writes are always committed on
    clean exit. When called from inside an outer atomic() block (e.g. in a
    view that wraps multiple laccis_cursor calls together), the inner atomic()
    creates a savepoint instead of a full transaction — the outer block owns
    the final commit.
    """
    with transaction.atomic():
        cur = connection.cursor()
        try:
            yield cur
        finally:
            cur.close()


def get_db_connection():
    """Return the Django default connection. Compatibility shim for ported code."""
    return connection


def release_db_connection(conn):
    """No-op — Django manages the connection lifecycle."""
    return None


class DBConnection:
    """
    Sync context manager matching the original FastAPI psycopg2 pool interface.

        with DBConnection() as conn:
            cur = conn.cursor()
            cur.execute(...)
            conn.commit()
    """

    def __init__(self):
        self.conn = None

    def __enter__(self):
        self.conn = connection
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn is None:
            return False
        try:
            if exc_type:
                try:
                    self.conn.rollback()
                except Exception as e:
                    logger.warning(f"[DATABASE] rollback failed: {e}")
            else:
                try:
                    self.conn.commit()
                except Exception as e:
                    logger.warning(f"[DATABASE] commit failed: {e}")
        finally:
            self.conn = None
        return False


def execute_query(query, params=None, *, fetch=None):
    """Convenience helper to run a parameterised SQL statement."""
    with laccis_cursor() as cur:
        cur.execute(query, params or ())
        if fetch == "one":
            return cur.fetchone()
        if fetch == "all":
            return cur.fetchall()
        return None
