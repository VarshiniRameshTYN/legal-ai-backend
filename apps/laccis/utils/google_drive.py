"""
laccis/utils/google_drive.py — Google Drive/Docs uploader.

Ported from Tools/LACCIS-new/backend/google_drive_service.py. The heavy
google-api-python-client imports are deferred to call time so the Django app
boots cleanly even if those libraries are not installed yet.

Credentials come from Django settings (populated via env vars):
    settings.LACCIS_GOOGLE_DRIVE_TOKEN_JSON    — either an authorised-user OAuth
                                                   token JSON, or a service-account
                                                   key JSON (detected by "type").
    settings.LACCIS_GOOGLE_DRIVE_CREDENTIALS_JSON — OAuth client credentials JSON
    settings.LACCIS_GOOGLE_DRIVE_FOLDER_ID     — target folder/Shared Drive
                                                   (service accounts have no
                                                   personal Drive storage, so this
                                                   MUST point at a Shared Drive the
                                                   service account has edit access
                                                   to, or uploads fail on quota).
"""

from __future__ import annotations

import io
import json
import mimetypes

from django.conf import settings

from apps.laccis.utils.logger import logger


SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveError(Exception):
    pass


def _get_drive_service():
    """Lazily create a Google Drive API client.

    LACCIS_GOOGLE_DRIVE_TOKEN_JSON holds either a service-account key (has
    "type": "service_account") or an authorised-user OAuth token — both are
    valid `Credentials` sources, just built differently.
    """
    token_json_str = getattr(settings, "LACCIS_GOOGLE_DRIVE_TOKEN_JSON", "")
    if not token_json_str:
        raise GoogleDriveError(
            "Google Drive credentials not configured (LACCIS_GOOGLE_DRIVE_TOKEN_JSON empty)."
        )

    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise GoogleDriveError(f"google-api-python-client not installed: {exc}")

    try:
        creds_data = json.loads(token_json_str)
    except Exception as exc:
        raise GoogleDriveError(f"LACCIS_GOOGLE_DRIVE_TOKEN_JSON is not valid JSON: {exc}")

    try:
        if creds_data.get("type") == "service_account":
            from google.oauth2.service_account import Credentials as ServiceAccountCredentials

            creds = ServiceAccountCredentials.from_service_account_info(creds_data, scopes=SCOPES)
        else:
            from google.oauth2.credentials import Credentials

            creds = Credentials.from_authorized_user_info(creds_data, SCOPES)
        return build("drive", "v3", credentials=creds)
    except GoogleDriveError:
        raise
    except Exception as exc:
        logger.error(f"[Google Drive] Service init failed: {exc}")
        raise GoogleDriveError(f"Failed to initialise Drive service: {exc}")


def upload_to_google_docs(file_content: bytes, filename: str) -> str:
    """Upload raw bytes as a Google Doc and return the new document ID."""
    service = _get_drive_service()

    try:
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError as exc:
        raise GoogleDriveError(f"google-api-python-client not installed: {exc}")

    file_metadata = {
        "name": filename,
        "mimeType": "application/vnd.google-apps.document",
    }

    folder_id = getattr(settings, "LACCIS_GOOGLE_DRIVE_FOLDER_ID", "") or ""
    if folder_id:
        clean_folder_id = folder_id
        if "folders/" in clean_folder_id:
            clean_folder_id = clean_folder_id.split("folders/")[-1].split("?")[0].strip("/").strip()
        file_metadata["parents"] = [clean_folder_id]

    source_mimetype, _ = mimetypes.guess_type(filename)
    if not source_mimetype:
        source_mimetype = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

    media = MediaIoBaseUpload(
        io.BytesIO(file_content),
        mimetype=source_mimetype,
        resumable=True,
    )

    try:
        # supportsAllDrives is required when the target folder is a Shared
        # Drive — which a service account MUST use, since service accounts
        # have no personal "My Drive" storage quota of their own.
        created = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id",
            supportsAllDrives=True,
        ).execute()
        doc_id = created.get("id")
        logger.info(f"[Google Drive] Uploaded/converted to Doc ID {doc_id}")

        # Make the doc writable by anyone with the link.
        service.permissions().create(
            fileId=doc_id,
            body={"type": "anyone", "role": "writer"},
            fields="id",
            supportsAllDrives=True,
        ).execute()
        return doc_id
    except Exception as exc:
        logger.error(f"[Google Drive] Upload failed: {exc}")
        raise GoogleDriveError(f"Failed to upload to Google Docs: {exc}")
