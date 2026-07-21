"""
laccis/vector_pipeline/config/settings.py — Django-backed pipeline config.

Ported from Tools/LACCIS-new/backend/vector_pipeline/config/settings.py. All
env vars now come from Django settings (populated via django-environ in
core/settings.py). The database connection helper delegates to
`laccis.utils.database.get_db_connection()` (Django's default connection).
"""

from django.conf import settings


# ── LLM provider ──────────────────────────────────────────────────────────────
# The FastAPI source hard-coded 'bedrock' as the default and fell back to
# Mistral. We keep the same behaviour but take the value from Django settings
# when present.
LLM_PROVIDER = getattr(settings, "LACCIS_LLM_PROVIDER", "mistral")

# AWS Bedrock
AWS_REGION = getattr(settings, "LACCIS_AWS_REGION", "us-east-1")
BEDROCK_MODEL = getattr(settings, "LACCIS_BEDROCK_MODEL", "mistral.mistral-large-2402-v1:0")

# Mistral
MISTRAL_API_KEY = getattr(settings, "LACCIS_MISTRAL_API_KEY", "")
MISTRAL_MODEL = getattr(settings, "LACCIS_MISTRAL_MODEL", "mistral-large-latest")
MISTRAL_TEMPERATURE = 0.2

# Backward-compatible generic aliases
LLM_MODEL = BEDROCK_MODEL if LLM_PROVIDER == "bedrock" else MISTRAL_MODEL
LLM_API_KEY = MISTRAL_API_KEY
LLM_TEMPERATURE = MISTRAL_TEMPERATURE

# ── Embeddings ────────────────────────────────────────────────────────────────
EMBEDDING_MODEL = getattr(
    settings,
    "LACCIS_BEDROCK_EMBEDDING_MODEL",
    "amazon.titan-embed-text-v2:0",
)
EMBEDDING_DIMENSIONS = getattr(
    settings,
    "LACCIS_BEDROCK_EMBEDDING_DIMENSIONS",
    1024,
)
EMBEDDING_NORMALIZE = True

# ── Pipeline tuning ───────────────────────────────────────────────────────────
TOP_K = 5
SBERT_HIGH_RISK_THRESHOLD = 0.80
SBERT_MEDIUM_RISK_THRESHOLD = 0.90


def get_db_connection():
    """
    Return Django's default DB connection. Raw-SQL callers inside the pipeline
    schema-qualify their tables (e.g. `laccis.clause_embeddings`), so no
    search_path magic is required.
    """
    from apps.laccis.utils.database import get_db_connection as _get

    return _get()
