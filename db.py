"""PostgreSQL persistence for Kora Escrow's Telegram coordination layer.

Blockchain transactions are performed by this module.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import asyncpg
import json

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    tg_id BIGINT PRIMARY KEY,
    username TEXT UNIQUE,
    first_name TEXT NOT NULL DEFAULT '',
    last_name TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deals (
    id BIGSERIAL PRIMARY KEY,
    seller_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    buyer_tg_id BIGINT REFERENCES users(tg_id),
    buyer_username TEXT NOT NULL DEFAULT '',
    amount_usdt NUMERIC(20, 6) NOT NULL CHECK (amount_usdt > 0),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'CREATED'
        CHECK (status IN ('CREATED', 'JOINED', 'AWAITING_VERIFICATION', 'DISPUTED', 'RESOLVED', 'CANCELLED', 'COMPLETED', 'EXPIRED')),
    dispute_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    joined_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS deal_participants (
    deal_id BIGINT PRIMARY KEY REFERENCES deals(id) ON DELETE CASCADE,
    participant_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    role TEXT NOT NULL CHECK (role IN ('seller', 'buyer')),
    joined_at TIMESTAMPTZ,
    left_at TIMESTAMPTZ,
    UNIQUE (deal_id, participant_tg_id)
);

CREATE TABLE IF NOT EXISTS deal_status_history (
    id BIGSERIAL PRIMARY KEY,
    deal_id BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    actor_tg_id BIGINT NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reason TEXT
);

CREATE TABLE IF NOT EXISTS disputes (
    id BIGSERIAL PRIMARY KEY,
    deal_id BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    initiator_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'RESOLVED', 'CLOSED')),
    resolved_at TIMESTAMPTZ,
    resolved_by_tg_id BIGINT REFERENCES users(tg_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dispute_messages (
    id BIGSERIAL PRIMARY KEY,
    dispute_id BIGINT NOT NULL REFERENCES disputes(id) ON DELETE CASCADE,
    sender_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS admin_actions (
    id BIGSERIAL PRIMARY KEY,
    admin_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    action TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT 'deal',
    target_id BIGINT,
    details TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    user_tg_id BIGINT REFERENCES users(tg_id),
    action TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT 'deal',
    target_id BIGINT,
    details JSONB DEFAULT '{}'::jsonb,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS idempotency_records (
    id BIGSERIAL PRIMARY KEY,
    user_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    request_id TEXT NOT NULL,
    purpose TEXT NOT NULL,
    result_hash TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_tg_id, request_id)
);

CREATE TABLE IF NOT EXISTS notification_records (
    id BIGSERIAL PRIMARY KEY,
    user_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    deal_id BIGINT REFERENCES deals(id),
    notification_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'SENT', 'FAILED', 'RETRY')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    last_error TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE deals ADD COLUMN IF NOT EXISTS accepted_at TIMESTAMPTZ;
ALTER TABLE deals ADD COLUMN IF NOT EXISTS held_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS deals_seller_created_idx ON deals(seller_tg_id, created_at DESC);
CREATE INDEX IF NOT EXISTS deals_buyer_created_idx ON deals(buyer_tg_id, created_at DESC);
CREATE INDEX IF NOT EXISTS deals_status_created_idx ON deals(status, created_at DESC);
CREATE INDEX IF NOT EXISTS deals_buyer_idx ON deals(buyer_tg_id);
CREATE INDEX IF NOT EXISTS deal_participants_deal_idx ON deal_participants(deal_id);
CREATE INDEX IF NOT EXISTS dispute_messages_dispute_idx ON dispute_messages(dispute_id);
CREATE INDEX IF NOT EXISTS audit_logs_created_idx ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idempotency_user_req_idx ON idempotency_records(user_tg_id, request_id);
"""


class Database:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    @classmethod
    async def connect(cls, database_url: str) -> "Database":
        pool = await asyncpg.create_pool(
            dsn=database_url,
            min_size=1,
            max_size=5,
            command_timeout=30,
            server_settings={"application_name": "kora-escrow-bot"},
        )
        db = cls(pool)
        async with pool.acquire() as conn:
            await conn.execute(SCHEMA_SQL)
        return db

    async def close(self) -> None:
        await self.pool.close()

    async def upsert_user(self, tg_id: int, username: str | None, first_name: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO users (tg_id, username, first_name)
                   VALUES ($1, $2, $3)
                   ON CONFLICT (tg_id) DO UPDATE SET
                     username = EXCLUDED.username,
                     first_name = EXCLUDED.first_name,
                     updated_at = NOW()""",
                tg_id, username.lower() if username else None, first_name or "",
            )

    async def create_deal(
        self, seller_tg_id: int, buyer_username: str,
        amount_usdt: Decimal, description: str,
    ) -> int:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO deals
                   (seller_tg_id, buyer_username, amount_usdt, description)
                   VALUES ($1, $2, $3, $4) RETURNING id""",
                seller_tg_id, buyer_username.lstrip("@").lower(), amount_usdt, description,
            )
            return int(row["id"])

    async def get_deal(self, deal_id: int) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT d.*, s.username AS seller_username,
                          s.first_name AS seller_first_name,
                          b.username AS joined_buyer_username
                   FROM deals d
                   JOIN users s ON s.tg_id = d.seller_tg_id
                   LEFT JOIN users b ON b.tg_id = d.buyer_tg_id
                   WHERE d.id = $1""", deal_id,
            )
            return dict(row) if row else None

    async def join_deal(self, deal_id: int, buyer_tg_id: int, buyer_username: str | None) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM deals WHERE id=$1 FOR UPDATE", deal_id)
                if not row:
                    return "not_found"
                if row["seller_tg_id"] == buyer_tg_id:
                    return "seller_cannot_join"
                if row["status"] != "CREATED":
                    return "not_open"
                expected = (row["buyer_username"] or "").lower()
                actual = (buyer_username or "").lstrip("@").lower()
                if expected and expected != actual:
                    return "wrong_user"
                await conn.execute(
                    """UPDATE deals SET buyer_tg_id=$2, status='JOINED',
                       joined_at=NOW(), updated_at=NOW() WHERE id=$1""",
                    deal_id, buyer_tg_id,
                )
                return "joined"

    async def list_user_deals(self, tg_id: int, limit: int = 10) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT id, seller_tg_id, buyer_tg_id, buyer_username,
                          amount_usdt, description, status, created_at
                   FROM deals WHERE seller_tg_id=$1 OR buyer_tg_id=$1
                   ORDER BY created_at DESC LIMIT $2""", tg_id, limit,
            )
            return [dict(row) for row in rows]

    async def list_active_deals(self, limit: int = 20) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT id, seller_tg_id, buyer_tg_id, buyer_username,
                          amount_usdt, description, status, created_at
                   FROM deals WHERE status IN ('CREATED','JOINED','DISPUTED')
                   ORDER BY created_at DESC LIMIT $1""", limit,
            )
            return [dict(row) for row in rows]

    async def open_dispute(self, deal_id: int, tg_id: int, reason: str) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM deals WHERE id=$1 FOR UPDATE", deal_id)
                if not row:
                    return "not_found"
                if tg_id not in (row["seller_tg_id"], row["buyer_tg_id"]):
                    return "forbidden"
                if row["status"] not in ("CREATED", "JOINED"):
                    return "not_disputable"
                await conn.execute(
                    """UPDATE deals SET status='DISPUTED', dispute_reason=$2,
                       updated_at=NOW() WHERE id=$1""", deal_id, reason[:1000],
                )
                return "disputed"

    async def cancel_deal(self, deal_id: int, tg_id: int) -> str:
        async with self.pool.acquire() as conn:
            result = await conn.execute(
                """UPDATE deals SET status='CANCELLED', updated_at=NOW()
                   WHERE id=$1 AND seller_tg_id=$2 AND status='CREATED'""",
                deal_id, tg_id,
            )
            return "cancelled" if result.endswith("1") else "not_allowed"

    async def accept_deal(self, deal_id: int, tg_id: int) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not row:
                    return "not_found"
                if row["buyer_tg_id"] != tg_id:
                    return "forbidden"
                if row["status"] != "JOINED":
                    return "not_acceptible"
                if row.get("accepted_at") is not None:
                    return "already_accepted"
                await conn.execute(
                    """UPDATE deals SET accepted_at=NOW(), updated_at=NOW()
                       WHERE id=$1""",
                    deal_id,
                )
                await conn.execute(
                    """INSERT INTO deal_status_history
                       (deal_id, from_status, to_status, actor_tg_id, reason)
                       VALUES ($1, 'JOINED', 'JOINED', $2, 'Buyer accepted escrow terms')""",
                    deal_id, tg_id,
                )
                return "accepted"

    async def hold_deal(self, deal_id: int, tg_id: int) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not row:
                    return "not_found"
                if row["seller_tg_id"] != tg_id:
                    return "forbidden"
                if row["status"] != "JOINED":
                    return "not_holdable"
                if row.get("held_at") is not None:
                    return "already_held"
                await conn.execute(
                    """UPDATE deals SET status='AWAITING_VERIFICATION',
                       held_at=NOW(), updated_at=NOW() WHERE id=$1""",
                    deal_id,
                )
                await conn.execute(
                    """INSERT INTO deal_status_history
                       (deal_id, from_status, to_status, actor_tg_id, reason)
                       VALUES ($1, 'JOINED', 'AWAITING_VERIFICATION', $2,
                               'Seller marked funds as held')""",
                    deal_id, tg_id,
                )
                return "held"

    async def release_deal(self, deal_id: int, tg_id: int) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not row:
                    return "not_found"
                if tg_id not in (row["seller_tg_id"], row["buyer_tg_id"]):
                    return "forbidden"
                if row["status"] not in ("JOINED", "AWAITING_VERIFICATION"):
                    return "not_releasable"
                if row["status"] == "COMPLETED":
                    return "already_released"
                await conn.execute(
                    """UPDATE deals SET status='COMPLETED', completed_at=NOW(),
                       updated_at=NOW() WHERE id=$1""",
                    deal_id,
                )
                await conn.execute(
                    """INSERT INTO deal_status_history
                       (deal_id, from_status, to_status, actor_tg_id, reason)
                       VALUES ($1, $2, 'COMPLETED', $3,
                               'Participant authorized escrow release')""",
                    deal_id, row["status"], tg_id,
                )
                return "released"

    async def record_deal_status_change(self, deal_id: int, from_status: str, to_status: str, actor_tg_id: int, reason: str | None = None) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO deal_status_history (deal_id, from_status, to_status, actor_tg_id, reason)
                   VALUES ($1, $2, $3, $4, $5)""",
                deal_id, from_status, to_status, actor_tg_id, reason,
            )

    async def record_admin_action(self, admin_tg_id: int, action: str, target_type: str = "deal", target_id: int | None = None, details: str | None = None) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO admin_actions (admin_tg_id, action, target_type, target_id, details)
                   VALUES ($1, $2, $3, $4, $5)""",
                admin_tg_id, action, target_type, target_id, details,
            )

    async def record_audit_log(self, user_tg_id: int | None, action: str, target_type: str = "deal", target_id: int | None = None, details: dict | None = None, ip_address: str | None = None, user_agent: str | None = None) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO audit_logs (user_tg_id, action, target_type, target_id, details, ip_address, user_agent)
                   VALUES ($1, $2, $3, $4, $5, $6, $7)""",
                user_tg_id, action, target_type, target_id,
                json.dumps(details) if details else "{}", ip_address, user_agent,
            )

    async def record_idempotency(self, user_tg_id: int, request_id: str, purpose: str, result_hash: str | None = None) -> bool:
        async with self.pool.acquire() as conn:
            existing = await conn.fetchrow(
                """SELECT result_hash FROM idempotency_records WHERE user_tg_id=$1 AND request_id=$2""",
                user_tg_id, request_id,
            )
            if existing:
                return False  # Duplicate request
            await conn.execute(
                """INSERT INTO idempotency_records (user_tg_id, request_id, purpose, result_hash)
                   VALUES ($1, $2, $3, $4)""",
                user_tg_id, request_id, purpose, result_hash,
            )
            return True

    async def is_idempotent(self, user_tg_id: int, request_id: str) -> bool:
        async with self.pool.acquire() as conn:
            existing = await conn.fetchrow(
                """SELECT 1 FROM idempotency_records WHERE user_tg_id=$1 AND request_id=$2""",
                user_tg_id, request_id,
            )
            return existing is not None

    async def create_notification(self, user_tg_id: int, deal_id: int | None, notification_type: str, status: str = "PENDING", max_attempts: int = 3) -> int:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO notification_records (user_tg_id, deal_id, notification_type, status, max_attempts)
                   VALUES ($1, $2, $3, 'PENDING', $4) RETURNING id""",
                user_tg_id, deal_id, notification_type, max_attempts,
            )
            return int(row["id"])

    async def update_notification(self, notification_id: int, status: str, last_error: str | None = None, sent_at: datetime | None = None) -> None:
        async with self.pool.acquire() as conn:
            if sent_at:
                await conn.execute(
                    """UPDATE notification_records SET status=$1, attempts=attempts+1, last_error=$2, sent_at=$3 WHERE id=$4""",
                    status, last_error, sent_at, notification_id,
                )
            else:
                await conn.execute(
                    """UPDATE notification_records SET status=$1, attempts=attempts+1, last_error=$2 WHERE id=$3""",
                    status, last_error, notification_id,
                )

    async def get_user_deals_with_status(self, tg_id: int, limit: int = 10) -> list[dict[str, Any]]:
        """Get user deals with full status information."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT d.*, s.username AS seller_username,
                          s.first_name AS seller_first_name,
                          b.username AS buyer_username
                   FROM deals d
                   JOIN users s ON s.tg_id = d.seller_tg_id
                   LEFT JOIN users b ON b.tg_id = d.buyer_tg_id
                   WHERE d.seller_tg_id=$1 OR d.buyer_tg_id=$1
                   ORDER BY d.created_at DESC LIMIT $2""",
                tg_id, limit,
            )
            return [dict(row) for row in rows]
