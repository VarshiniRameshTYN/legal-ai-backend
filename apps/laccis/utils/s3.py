"""
laccis/utils/s3.py — S3 client factory and helpers.

Ported from FastAPI main.py. If AWS access keys are empty, boto3 will fall
back to instance-role credentials. The client is lazily created on first use
so the Django app can still boot when S3 is not configured.
"""

from __future__ import annotations

from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from django.conf import settings

from apps.laccis.utils.logger import logger


_s3_client = None

S3_PREFIX = "laccis/"


def _prefixed(key: str) -> str:
    """Ensure every key is stored under the laccis/ folder in the bucket."""
    if key.startswith(S3_PREFIX):
        return key
    return S3_PREFIX + key


def get_s3_client():
    """Return a boto3 S3 client, or None if the region is not configured."""
    global _s3_client
    if _s3_client is not None:
        return _s3_client

    region = getattr(settings, "LACCIS_AWS_REGION", "")
    if not region:
        logger.warning("[S3] LACCIS_AWS_REGION not set; skipping client init.")
        return None

    key = getattr(settings, "LACCIS_AWS_ACCESS_KEY_ID", "") or None
    secret = getattr(settings, "LACCIS_AWS_SECRET_ACCESS_KEY", "") or None

    kwargs = {
        "region_name": region,
        "config": Config(
            connect_timeout=10,
            read_timeout=30,
            retries={"max_attempts": 2},
        ),
    }
    if key and secret:
        kwargs["aws_access_key_id"] = key
        kwargs["aws_secret_access_key"] = secret

    _s3_client = boto3.client("s3", **kwargs)
    logger.info("[S3] Client initialised.")
    return _s3_client


def get_bucket_name() -> str:
    return getattr(settings, "LACCIS_S3_BUCKET_NAME", "") or ""


def put_object(key: str, body: bytes, content_type: Optional[str] = None) -> Optional[str]:
    """Upload an object to S3, returning the https URL or None on error."""
    client = get_s3_client()
    bucket = get_bucket_name()
    if not client or not bucket:
        logger.warning("[S3] put_object skipped — client or bucket missing.")
        return None
    key = _prefixed(key)
    extra = {}
    if content_type:
        extra["ContentType"] = content_type
    try:
        client.put_object(Bucket=bucket, Key=key, Body=body, **extra)
        region = getattr(settings, "LACCIS_AWS_REGION", "")
        return f"https://{bucket}.s3.{region}.amazonaws.com/{key}"
    except ClientError as e:
        logger.error(f"[S3] put_object ClientError: {e}")
        return None
    except Exception as e:
        logger.error(f"[S3] put_object error: {e}")
        return None


def generate_presigned_get(key: str, mime_type: str = "application/octet-stream", expires_in: int = 3600):
    """Return a presigned GET URL or None on failure."""
    client = get_s3_client()
    bucket = get_bucket_name()
    if not client or not bucket:
        return None
    key = _prefixed(key)
    try:
        return client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": bucket,
                "Key": key,
                "ResponseContentDisposition": "inline",
                "ResponseContentType": mime_type,
            },
            ExpiresIn=expires_in,
        )
    except Exception as e:
        logger.error(f"[S3] presigned URL failed: {e}")
        return None


def content_type_for(file_name: str) -> str:
    """Content type for inline serving so PDFs/DOCX render in-browser rather
    than download as an opaque octet-stream."""
    name = (file_name or "").lower()
    if name.endswith(".pdf"):
        return "application/pdf"
    if name.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return "application/octet-stream"


def delete_object(key: str) -> bool:
    """Delete an S3 object. Returns True on success."""
    client = get_s3_client()
    bucket = get_bucket_name()
    if not client or not bucket:
        return False
    try:
        client.delete_object(Bucket=bucket, Key=_prefixed(key))
        return True
    except Exception as e:
        logger.error(f"[S3] delete failed: {e}")
        return False


def get_object_bytes(key: str) -> Optional[bytes]:
    """Download object bytes or None on failure."""
    client = get_s3_client()
    bucket = get_bucket_name()
    if not client or not bucket:
        return None
    try:
        response = client.get_object(Bucket=bucket, Key=_prefixed(key))
        return response["Body"].read()
    except Exception as e:
        logger.error(f"[S3] get_object failed: {e}")
        return None


def download_file(key: str, local_path: str) -> bool:
    client = get_s3_client()
    bucket = get_bucket_name()
    if not client or not bucket:
        return False
    try:
        client.download_file(bucket, _prefixed(key), local_path)
        return True
    except Exception as e:
        logger.error(f"[S3] download_file failed: {e}")
        return False
