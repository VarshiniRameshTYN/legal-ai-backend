# LACCIS Module

Standalone Django app extracted from the `tyn-server` monolith into `legal-ai-backend`.

- **Module ID:** `laccis`
- **Frontend:** `NIFO-Fe/src/app/tools/laccis/`
- **URL prefix (backend):** `/api/modules/laccis/`
- **URL prefix (frontend):** `/tools/laccis/`

## Database

LACCIS uses the shared Neon Postgres DB and lives exclusively in the `laccis` schema.
Django's own tables (auth, sessions, migrations, admin) are isolated in the `laccis_django`
schema via `search_path`, so there is **zero collision** with the `tyn-server` `public` schema.

**One-time Neon setup** (run as a superuser):

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS laccis;
CREATE SCHEMA IF NOT EXISTS laccis_django;
```

Then run the full DDL from `schema_laccis.md` in the original `tyn-server` repository to
create all `laccis.*` tables. All Django models for LACCIS data are `managed = False`
— ownership stays with the SQL script.

Every raw SQL query in `apps/laccis/services/` and `apps/laccis/views/` is
schema-qualified: `SELECT ... FROM laccis.documents ...`.

## Auth

- LACCIS's original JWT + bcrypt + OAuth flows are **dropped entirely**.
- Standard DRF `SessionAuthentication` / `BasicAuthentication` guard every endpoint.
- `LaccisModulePermission` is now a transparent alias for `IsAuthenticated`.
- `laccis.users` rows are auto-provisioned when an authenticated user first hits
  `/auth/me/` — role defaults to `legal_team`. Admins can promote via Django admin.
- **Demo persona switching ("View As"):** `identity_service.get_effective_role()`
  honours an `X-View-As: admin|legal_team|client` request header — but only for
  callers whose *real* `laccis.users.role` is `admin`.

## Environment Variables

| Name | Purpose |
|---|---|
| `SECRET_KEY` | Django secret key |
| `DATABASE_*` / `POSTGRES_*` | Neon Postgres connection |
| `LACCIS_LLM_PROVIDER` | `bedrock` (default), `mistral`, `openai`, etc. |
| `LACCIS_BEDROCK_MODEL` | Bedrock model id when provider=bedrock |
| `LACCIS_BEDROCK_EMBEDDING_MODEL` | Bedrock embedding model |
| `LACCIS_BEDROCK_EMBEDDING_DIMENSIONS` | Titan embedding size (default `1024`) |
| `LACCIS_AWS_REGION`, `LACCIS_AWS_ACCESS_KEY_ID`, `LACCIS_AWS_SECRET_ACCESS_KEY` | AWS IAM for Bedrock + S3 |
| `LACCIS_S3_BUCKET_NAME` | S3 bucket for document uploads |
| `LACCIS_MISTRAL_API_KEY`, `LACCIS_MISTRAL_MODEL` | Mistral API config (if provider=mistral) |
| `LACCIS_GOOGLE_DRIVE_CREDENTIALS_JSON`, `LACCIS_GOOGLE_DRIVE_TOKEN_JSON`, `LACCIS_GOOGLE_DRIVE_FOLDER_ID` | Drive/Docs integration |
| `LACCIS_SMTP_HOST`, `LACCIS_SMTP_PORT`, `LACCIS_SMTP_USER`, `LACCIS_SMTP_PASSWORD`, `LACCIS_SMTP_FROM` | Outbound email |
| `LACCIS_DATA_DIR` | Local uploads/reviews dir (defaults to `apps/laccis/data/`) |
| `LACCIS_AGENTIC_EXTRACTION_ENABLED` | `True` (default). Kill switch for LLM extractor. |

See `.env.example` for the full template.

## Running Locally

```bash
# 1. Create and activate virtual environment
python -m venv env
.\env\Scripts\Activate.ps1     # Windows
# source env/bin/activate       # macOS/Linux

# 2. Install dependencies
pip install -r requirements.txt
pip install -r apps/laccis/requirements.txt

# 3. Copy env and fill in secrets
cp .env.example .env

# 4. Run migrations
python manage.py migrate

# 5. Start dev server
python manage.py runserver
```

## Endpoints

All under `/api/modules/laccis/`. Health/root public; otherwise require `IsAuthenticated`.

See `apps/laccis/urls.py` for the canonical list (47 routes across auth,
clients, legal team, documents, document review, clauses, redline,
chat, contracts, templates, activity).

## Architecture

```
legal-ai-backend/
├── config/                  # Django project settings, urls, wsgi
│   ├── settings.py
│   ├── urls.py
│   ├── exception_handler.py
│   ├── wsgi.py
│   └── asgi.py
├── apps/
│   ├── auth/                # LegalUser model + EmailBackend
│   ├── common/              # Shared utilities
│   └── laccis/              # Core LACCIS module
│       ├── ai/              # LLM factory + risk pipeline (was vector_pipeline/)
│       ├── extracter/       # Clause extraction engines
│       ├── services/        # Business logic layer
│       ├── utils/           # DB cursor, S3, email, Google Drive, logger
│       ├── views/           # DRF APIViews
│       ├── models.py        # Unmanaged ORM models (managed=False)
│       ├── urls.py
│       └── apps.py
├── manage.py
├── requirements.txt
├── Dockerfile
└── .env.example
```

## Known Deviations from Original FastAPI

1. **Async → sync.** All endpoints are synchronous. Celery is a future candidate for the extraction pipeline.
2. **Own auth dropped.** No signup, no JWT, no password verify, no OTP. Authentication is delegated entirely to the host.
3. **Heavy AI/ML imports are lazy.** Bedrock, `langchain_*`, `mistralai`, `pdfplumber`, `python-docx` are imported inside functions so Django boots without them installed.
4. **Data on local disk** (`LACCIS_DATA_DIR`) — multi-pod deploys need a shared volume or full S3 migration.
5. **pgvector reads/writes via raw SQL** — Django ORM is not used for the `embedding` column.
