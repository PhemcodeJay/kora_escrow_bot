"""Provision an administrator account outside the public registration flow."""
from __future__ import annotations

import asyncio
import os
import re
from getpass import getpass

from werkzeug.security import generate_password_hash

from db import Database

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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

    database = await Database.connect(database_url)
    try:
        user = await database.create_web_user(
            email,
            generate_password_hash(password, method="scrypt"),
            "admin",
        )
        if user is None:
            raise RuntimeError("An account with that email already exists.")
        print(f"Administrator account created for {email}.")
    finally:
        await database.close()


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:
        pass
    asyncio.run(provision_admin())
