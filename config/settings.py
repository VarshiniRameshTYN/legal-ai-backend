import os
import environ
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
env_file = os.path.join(BASE_DIR, ".env")
if os.path.exists(env_file):
    env.read_env(env_file)

SECRET_KEY = env.str("SECRET_KEY", default="django-insecure-legal-ai-fallback")
DEBUG = env.bool("DEBUG", default=True)

ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third party
    'rest_framework',
    'corsheaders',
    'drf_yasg',

    # Local apps
    'apps.auth',
    'apps.laccis.apps.LaccisConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': env.str('DATABASE_ENGINE', 'django.db.backends.postgresql_psycopg2'),
        'NAME': env.str('POSTGRES_DB', ''),
        'USER': env.str('POSTGRES_USER', ''),
        'PASSWORD': env.str('POSTGRES_PASSWORD', ''),
        'HOST': env.str('DATABASE_HOST', ''),
        'PORT': env.str('DATABASE_PORT', '5432'),
        'CONN_MAX_AGE': 600,
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {
            'sslmode': 'require' if not DEBUG else 'prefer',
            'options': '-c search_path=laccis_django',
        }
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'legal_auth.LegalUser'
AUTHENTICATION_BACKENDS = [
    'apps.auth.backends.EmailBackend',
    'django.contrib.auth.backends.ModelBackend',
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.BasicAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
        'rest_framework.parsers.FormParser',
        'rest_framework.parsers.MultiPartParser',
    ],
    'EXCEPTION_HANDLER': 'config.exception_handler.custom_exception_handler',
}



# LACCIS module settings
LACCIS_MISTRAL_API_KEY = env.str('LACCIS_MISTRAL_API_KEY', default='')
LACCIS_MISTRAL_MODEL = env.str('LACCIS_MISTRAL_MODEL', default='mistral-large-latest')
LACCIS_BEDROCK_EMBEDDING_MODEL = env.str('LACCIS_BEDROCK_EMBEDDING_MODEL', default='amazon.titan-embed-text-v2:0')
LACCIS_BEDROCK_EMBEDDING_DIMENSIONS = env.int('LACCIS_BEDROCK_EMBEDDING_DIMENSIONS', default=1024)
LACCIS_AWS_REGION = env.str('LACCIS_AWS_REGION', default='ap-south-1')
LACCIS_AWS_ACCESS_KEY_ID = env.str('LACCIS_AWS_ACCESS_KEY_ID', default='')
LACCIS_AWS_SECRET_ACCESS_KEY = env.str('LACCIS_AWS_SECRET_ACCESS_KEY', default='')
LACCIS_S3_BUCKET_NAME = env.str('LACCIS_S3_BUCKET_NAME', default='nifo')
LACCIS_GOOGLE_DRIVE_CREDENTIALS_JSON = env.str('LACCIS_GOOGLE_DRIVE_CREDENTIALS_JSON', default='')
LACCIS_GOOGLE_DRIVE_TOKEN_JSON = env.str('LACCIS_GOOGLE_DRIVE_TOKEN_JSON', default='')
LACCIS_SMTP_HOST = env.str('LACCIS_SMTP_HOST', default='')
LACCIS_SMTP_PORT = env.int('LACCIS_SMTP_PORT', default=587)
LACCIS_SMTP_USER = env.str('LACCIS_SMTP_USER', default='')
LACCIS_SMTP_PASSWORD = env.str('LACCIS_SMTP_PASSWORD', default='')
LACCIS_SMTP_FROM = env.str('LACCIS_SMTP_FROM', default='')
LACCIS_DATA_DIR = env.str('LACCIS_DATA_DIR', default=str(BASE_DIR / 'apps' / 'laccis' / 'data'))
LACCIS_LLM_PROVIDER = env.str('LACCIS_LLM_PROVIDER', default='bedrock')
LACCIS_BEDROCK_MODEL = env.str('LACCIS_BEDROCK_MODEL', default='mistral.mistral-large-2402-v1:0')
LACCIS_AGENTIC_EXTRACTION_ENABLED = env.bool('LACCIS_AGENTIC_EXTRACTION_ENABLED', default=True)
LACCIS_GOOGLE_DRIVE_FOLDER_ID = env.str('LACCIS_GOOGLE_DRIVE_FOLDER_ID', default='')
