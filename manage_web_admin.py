"""Provision an administrator account outside the public registration flow."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import re
import secrets
from getpass import getpass
from urllib.parse import urlsplit

from werkzeug.security import generate_password_hash

from db import Database
from services.email import send_verification_email

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _admin_verification_url(token: str) -> str:
    base_url = (
        os.getenv("WEB_BASE_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    )
    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise RuntimeError("Set WEB_BASE_URL to the deployed HTTPS origin before provisioning admins.")
    return f"{base_url.rstrip('/')}/verify-email/{token}"


def _prompt_admin_pin() -> str:
    pin = getpass("Admin PIN (8-12 digits): ")
    confirmation = getpass("Confirm admin PIN: ")
    if pin != confirmation:
        raise ValueError("PINs do not match.")
    if not re.fullmatch(r"\d{8,12}", pin):
        raise ValueError("PIN must contain 8-12 digits.")
    return pin


async def provision_admin() -> None:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL is required.")
    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]

    email = input("Administrator email: ").strip().lower()
    if len(email) > 254 or not _EMAIL_RE.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    password = getpass("Password (12-128 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must contain 12-128 characters.")
    pin = _prompt_admin_pin()

    database = await Database.connect(database_url)
    try:
        user = await database.create_web_admin(
            email,
            generate_password_hash(password, method="scrypt"),
            generate_password_hash(pin, method="scrypt"),
        )
        if user is None:
            raise RuntimeError("An account with that email already exists.")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        if not await database.create_email_verification_token(user["id"], token_hash):
            raise RuntimeError("Could not create an administrator email-verification token.")
        send_verification_email(email, _admin_verification_url(token))
        print(f"Administrator account created for {email}; verify the emailed link before signing in.")
    finally:
        await database.close()


async def reset_admin_pin(email: str) -> None:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL is required.")
    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]
    pin = _prompt_admin_pin()
    database = await Database.connect(database_url)
    try:
        updated = await database.set_admin_pin_by_email(
            email.strip().lower(),
            generate_password_hash(pin, method="scrypt"),
        )
        if not updated:
            raise RuntimeError("No administrator exists with that email.")
        print(f"Admin PIN updated for {email}.")
    finally:
        await database.close()


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-pin", metavar="EMAIL")
    arguments = parser.parse_args()
    if arguments.reset_pin:
        asyncio.run(reset_admin_pin(arguments.reset_pin))
    else:
        asyncio.run(provision_admin())
