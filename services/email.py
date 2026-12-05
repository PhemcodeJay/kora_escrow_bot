"""SMTP delivery for account-verification messages."""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean value.")


def send_verification_email(recipient: str, verification_url: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip()
    username = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise RuntimeError("SMTP_PORT must be an integer.") from exc
    use_ssl = _env_bool("SMTP_USE_SSL", False)
    use_starttls = _env_bool("SMTP_STARTTLS", True)

    if not host or not sender or not 1 <= port <= 65535:
        raise RuntimeError("SMTP_HOST, SMTP_FROM, and a valid SMTP_PORT are required.")
    if bool(username) != bool(password):
        raise RuntimeError("SMTP_USER and SMTP_PASSWORD must either both be set or both be empty.")
    if use_ssl and use_starttls:
        raise RuntimeError("Configure either SMTP_USE_SSL or SMTP_STARTTLS, not both.")

    message = EmailMessage()
    message["Subject"] = "Verify your Kora account"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "Verify your Kora account using this one-time link:\n\n"
        f"{verification_url}\n\n"
        "The link expires in 24 hours. If you did not create this account, ignore this email."
    )

    if use_ssl:
        client_context = smtplib.SMTP_SSL(
            host, port, timeout=10, context=ssl.create_default_context()
        )
    else:
        client_context = smtplib.SMTP(host, port, timeout=10)
    with client_context as client:
        if use_starttls:
            client.starttls(context=ssl.create_default_context())
        if username:
            client.login(username, password)
        client.send_message(message)
