"""Standalone LACCIS shipped a styled HTML welcome email
(`email_template.html`). The integrated copy fell back to a 2-line inline
template because the file was never copied. This test pins the styled
parity so the absorbed module looks the same to clients.
"""
import pytest


def test_welcome_email_uses_styled_template():
    from apps.laccis.views.clients import _build_welcome_email_html
    html = _build_welcome_email_html('Acme Inc', 'acme@example.com', 'p4ssw0rd!')

    assert 'Acme Inc' in html
    assert 'acme@example.com' in html
    assert 'p4ssw0rd!' in html
    # Marker text from the styled template that is NOT present in the
    # 2-line inline fallback. If we accidentally fall back, this fails.
    assert 'Login Credentials' in html, (
        "welcome email must use the styled template, not the inline fallback"
    )
    assert 'Legal Clause Classification' in html
    assert 'linear-gradient' in html, "styled CSS markup must be present"


def test_welcome_email_helper_does_not_leak_unfilled_placeholders():
    from apps.laccis.views.clients import _build_welcome_email_html
    html = _build_welcome_email_html('Bob', 'bob@example.com', 'pwd')

    for placeholder in ('{CLIENT_NAME}', '{CLIENT_EMAIL}', '{CLIENT_PASSWORD}'):
        assert placeholder not in html, f"Unfilled placeholder leaked: {placeholder}"
