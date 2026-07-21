"""
laccis/utils/email.py — email notifications (invite / approval / rejection).

Uses LACCIS_SMTP_* settings when configured; falls back to the project-wide
EMAIL_HOST* settings so the system works without a dedicated LACCIS mailbox.
"""

from __future__ import annotations

import threading
from typing import Dict

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

from apps.laccis.utils.logger import logger


def send_email(to_email: str, subject: str, body: str) -> Dict[str, object]:
    """
    Send an HTML email. Returns {'success': bool, 'message': str}. Never raises.
    """
    laccis_host = getattr(settings, "LACCIS_SMTP_HOST", "")

    if laccis_host:
        host = laccis_host
        port = getattr(settings, "LACCIS_SMTP_PORT", 587)
        username = getattr(settings, "LACCIS_SMTP_USER", "")
        password = getattr(settings, "LACCIS_SMTP_PASSWORD", "")
        from_addr = getattr(settings, "LACCIS_SMTP_FROM", "") or username
    else:
        host = getattr(settings, "EMAIL_HOST", "smtp.gmail.com")
        port = getattr(settings, "EMAIL_PORT", 587)
        username = getattr(settings, "EMAIL_HOST_USER", "")
        password = getattr(settings, "EMAIL_HOST_PASSWORD", "")
        from_addr = (
            getattr(settings, "DEFAULT_FROM_EMAIL", "")
            or username
        )

    if not host or not username:
        logger.warning(
            "[EMAIL] LACCIS SMTP not configured (LACCIS_SMTP_HOST missing and "
            "EMAIL_HOST_USER not set). Email to %s skipped.", to_email
        )
        return {"success": False, "message": "SMTP not configured"}

    def _send():
        try:
            connection = get_connection(
                backend="django.core.mail.backends.smtp.EmailBackend",
                host=host,
                port=port,
                username=username,
                password=password,
                use_tls=getattr(settings, "EMAIL_USE_TLS", True),
                timeout=getattr(settings, "EMAIL_TIMEOUT", 300),
            )
            msg = EmailMultiAlternatives(
                subject=subject,
                body=body,
                from_email=from_addr,
                to=[to_email],
                connection=connection,
            )
            msg.attach_alternative(body, "text/html")
            msg.send(fail_silently=False)
            logger.info("[EMAIL] Sent to %s — subject: %s", to_email, subject)
        except Exception as exc:
            logger.error("[EMAIL] Send failed to %s: %s", to_email, exc)

    threading.Thread(target=_send, daemon=True).start()
    return {"success": True, "message": f"Email queued for {to_email}"}
