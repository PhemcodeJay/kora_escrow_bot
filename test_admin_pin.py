import asyncio
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from db import Database


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, _exc_type, _exc, _traceback):
        return False


class FakeConnection:
    def __init__(self, role, pin_hash):
        self.role = role
        self.pin_hash = pin_hash
        self.failed_attempts = 0
        self.locked_until = None
        self.audit_actions = []

    def transaction(self):
        return FakeTransaction()

    async def fetchrow(self, query, _user_id):
        now = datetime.now(timezone.utc)
        return {
            "role": self.role,
            "admin_pin_hash": self.pin_hash,
            "admin_pin_failed_attempts": self.failed_attempts,
            "is_locked": self.locked_until is not None and self.locked_until > now,
        }

    async def execute(self, query, *args):
        if "admin_pin_failed_attempts=$2" in query:
            self.failed_attempts = args[1]
            self.locked_until = (
                datetime.now(timezone.utc) + timedelta(minutes=15)
                if args[2]
                else None
            )
        elif "admin_pin_failed_attempts=0" in query:
            self.failed_attempts = 0
            self.locked_until = None
        for action in (
            "admin_pin_failed",
            "admin_pin_verified",
            "admin_pin_locked_attempt",
        ):
            if f"VALUES ($1, '{action}'" in query:
                self.audit_actions.append(action)


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, _exc_type, _exc, _traceback):
        return False


class FakePool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return FakeAcquire(self.connection)


def test_admin_pin_locks_after_five_failures_and_resets():
    connection = FakeConnection(
        "admin", generate_password_hash("12345678", method="scrypt")
    )
    database = Database(FakePool(connection))

    async def exercise():
        for _ in range(5):
            assert not await database.verify_admin_pin(1, "00000000")
        assert connection.locked_until is not None
        assert not await database.verify_admin_pin(1, "12345678")
        connection.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        assert await database.verify_admin_pin(1, "12345678")

    asyncio.run(exercise())
    assert connection.failed_attempts == 0
    assert connection.locked_until is None
    assert connection.audit_actions.count("admin_pin_failed") == 5
    assert "admin_pin_locked_attempt" in connection.audit_actions
    assert "admin_pin_verified" in connection.audit_actions


def test_customer_cannot_verify_admin_pin():
    connection = FakeConnection(
        "customer", generate_password_hash("12345678", method="scrypt")
    )
    database = Database(FakePool(connection))
    assert not asyncio.run(database.verify_admin_pin(1, "12345678"))
    assert connection.failed_attempts == 0
