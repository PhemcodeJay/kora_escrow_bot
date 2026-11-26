"""Database models and async CRUD for the escrow bot using PostgreSQL."""

import asyncio
import os
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

import asyncpg

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/escrow")

USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    tg_id BIGINT PRIMARY KEY,
    wallet_address TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);
"""

DEALS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS deals (
    id SERIAL PRIMARY KEY,
    buyer_tg_id BIGINT NOT NULL,
    seller_tg_id INTEGER NOT NULL,
    amount_nanotons BIGINT NOT NULL,
    contract_address TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'CREATED',
    description TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    funded_at TIMESTAMP,
    timeout_at TIMESTAMP,
    seller_delivered INTEGER DEFAULT 0,
    FOREIGN KEY (buyer_tg_id) REFERENCES users(tg_id),
    FOREIGN KEY (seller_tg_id) REFERENCES users(tg_id)
);
"""

INIT_SQL = USERS_TABLE_SQL + DEALS_TABLE_SQL


async def init_db() -> None:
    """Create tables if they do not exist."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            await conn.execute(USERS_TABLE_SQL)
            await conn.execute(DEALS_TABLE_SQL)
    finally:
        await pool.close()


async def close_db() -> None:
    """Close database connection pool."""
    pool = await asyncpg.connect(DATABASE_URL)
    await pool.close()
    await pool.close()


async def upsert_user(tg_id: int, wallet_address: str, db_path: str = "escrow.db") -> None:
    """Insert or update a user's wallet address."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                "INSERT OR REPLACE INTO users (tg_id, wallet_address) VALUES ($1, $2)",
                tg_id, wallet_address,
            )
    finally:
        await pool.close()


async def get_user_wallet(tg_id: int, db_path: str = "escrow.db") -> Optional[str]:
    """Get wallet address for a Telegram user."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT wallet_address FROM users WHERE tg_id = $1", tg_id
            )
            return row["wallet_address"] if row else None
    finally:
        await pool.close()


async def create_deal(
    buyer_tg_id: int,
    seller_tg_id: int,
    amount_nanotons: int,
    contract_address: str,
    description: str = "",
    db_path: str = "escrow.db",
) -> int:
    """Create a new escrow deal. Returns the deal ID."""
    timeout_iso = (datetime.utcnow() + timedelta(hours=48)).isoformat()
    created_iso = datetime.utcnow().isoformat()
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            deal_id = await conn.fetchval(
                """
                INSERT INTO deals (buyer_tg_id, seller_tg_id, amount_nanotons,
                                   contract_address, state, description, created_at, timeout_at)
                VALUES ($1, $2, $3, $4, 'CREATED', $5, $6, $7)
                RETURNING id
                """,
                buyer_tg_id, seller_tg_id, amount_nanotons, contract_address,
                description, created_iso, timeout_iso,
            )
            return deal_id
    finally:
        await pool.close()


async def get_deal(deal_id: int, db_path: str = "escrow.db") -> Optional[Dict[str, Any]]:
    """Get a deal by ID."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM deals WHERE id = $1", deal_id
            )
            if row is None:
                return None
            return dict(row)
    finally:
        await pool.close()


async def get_active_deals(db_path: str = "escrow.db") -> list[Dict[str, Any]]:
    """Get all deals that are not yet RELEASED or REFUNDED."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM deals WHERE state NOT IN ('RELEASED', 'REFUNDED')"
            )
            return [dict(row) for row in rows]
    finally:
        await pool.close()


async def update_deal_state(deal_id: int, state: str, **kwargs: Any) -> None:
    """Update a deal's state and optional fields."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        set_clause = ", ".join(f"{k} = ?" for k in kwargs.keys())
        values = list(kwargs.values()) + [state, deal_id]
        await conn.execute(
            f"UPDATE deals SET state = ?, {set_clause} WHERE id = ?", values
        )
    finally:
        await pool.close()


async def set_funded(deal_id: int, funded_at_iso: str, db_path: str = "escrow.db") -> None:
    """Mark a deal as funded and record the timestamp."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE deals SET state = 'FUNDED', funded_at = $1 WHERE id = $2",
                funded_at_iso, deal_id,
            )
    finally:
        await pool.close()


async def set_timeouted(deal_id: int, db_path: str = "escrow.db") -> None:
    """Mark a deal as timed out (no delivery within 48h)."""
    pool = await asyncpg.connect(DATABASE_URL)
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE deals SET state = 'REFUNDED', timeout_at = $1 WHERE id = $2 AND state = 'FUNDED'",
                (datetime.utcnow().isoformat(), deal_id),
            )
    finally:
        await pool.close()