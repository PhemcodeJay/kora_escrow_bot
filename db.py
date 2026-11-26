"""PostgreSQL persistence for Kora Escrow's Telegram coordination layer.

No blockchain transactions are performed by this module.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import asyncpg


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    tg_id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deals (
    id BIGSERIAL PRIMARY KEY,
    seller_tg_id BIGINT NOT NULL REFERENCES users(tg_id),
    buyer_tg_id BIGINT REFERENCES users(tg_id),
    buyer_username TEXT NOT NULL,
    amount_usdt NUMERIC(20, 6) NOT NULL CHECK (amount_usdt > 0),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'CREATED'
        CHECK (status IN ('CREATED', 'JOINED', 'DISPUTED', 'CANCELLED', 'CLOSED')),
    dispute_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    joined_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS deals_seller_created_idx ON deals(seller_tg_id, created_at DESC);
CREATE INDEX IF NOT EXISTS deals_buyer_created_idx ON deals(buyer_tg_id, created_at DESC);
CREATE INDEX IF NOT EXISTS deals_status_created_idx ON deals(status, created_at DESC);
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
