# Legal AI Backend — LACCIS standalone service

## Requirements

- Python 3.11+
- PostgreSQL (Neon) with `pgvector` extension enabled

## Quick Start

```bash
python -m venv env
.\env\Scripts\Activate.ps1    # Windows
pip install -r requirements.txt
pip install -r apps/laccis/requirements.txt
cp .env.example .env           # fill in real values
python manage.py migrate
python manage.py runserver
```

## Project Layout

```
legal-ai-backend/
├── config/          Django project (settings, urls, wsgi, exception_handler)
├── apps/
│   ├── auth/        LegalUser model + EmailBackend
│   ├── common/      Shared utilities
│   └── laccis/      Core LACCIS module
├── manage.py
├── requirements.txt
├── Dockerfile
└── .env.example
```

See `apps/laccis/README.md` for full LACCIS module documentation.
