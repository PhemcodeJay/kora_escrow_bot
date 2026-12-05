"""PostgreSQL persistence for the Kora dashboard and Telegram coordination layer."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal
from typing import Any

import asyncpg
from werkzeug.security import check_password_hash

from services.accounting import LedgerLine, validate_account_code, validate_ledger_lines

_LEDGER_NETWORKS = {"tron-mainnet", "ethereum-mainnet", "bsc-mainnet"}
_LEDGER_ASSET_RE = re.compile(r"^[A-Z0-9._-]{2,20}$")
_CHAIN_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")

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

CREATE TABLE IF NOT EXISTS web_users (
    id BIGSERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'admin')),
    admin_pin_hash TEXT,
    admin_pin_failed_attempts INTEGER NOT NULL DEFAULT 0,
    admin_pin_locked_until TIMESTAMPTZ,
    email_verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE web_users ADD COLUMN IF NOT EXISTS admin_pin_hash TEXT;
ALTER TABLE web_users ADD COLUMN IF NOT EXISTS admin_pin_failed_attempts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE web_users ADD COLUMN IF NOT EXISTS admin_pin_locked_until TIMESTAMPTZ;
ALTER TABLE web_users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS web_email_verification_tokens (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES web_users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT NOW() + INTERVAL '24 hours',
    used_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS web_deals (
    id BIGSERIAL PRIMARY KEY,
    seller_id BIGINT NOT NULL REFERENCES web_users(id),
    buyer_id BIGINT REFERENCES web_users(id),
    buyer_email TEXT NOT NULL DEFAULT '',
    invite_token_hash TEXT,
    amount_usdt NUMERIC(20, 6) NOT NULL CHECK (amount_usdt > 0),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'INVITED'
        CHECK (status IN ('INVITED', 'ACTIVE', 'DISPUTED', 'RESOLVED', 'COMPLETED', 'CANCELLED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE web_deals ADD COLUMN IF NOT EXISTS buyer_id BIGINT REFERENCES web_users(id);
ALTER TABLE web_deals ADD COLUMN IF NOT EXISTS invite_token_hash TEXT;

CREATE TABLE IF NOT EXISTS web_milestones (
    id BIGSERIAL PRIMARY KEY,
    deal_id BIGINT NOT NULL REFERENCES web_deals(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position > 0),
    title TEXT NOT NULL,
    amount_usdt NUMERIC(20, 6) NOT NULL CHECK (amount_usdt > 0),
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'SUBMITTED', 'ACCEPTED')),
    submitted_at TIMESTAMPTZ,
    accepted_at TIMESTAMPTZ,
    UNIQUE (deal_id, position)
);

CREATE TABLE IF NOT EXISTS web_disputes (
    id BIGSERIAL PRIMARY KEY,
    deal_id BIGINT NOT NULL REFERENCES web_deals(id) ON DELETE CASCADE,
    opened_by BIGINT NOT NULL REFERENCES web_users(id),
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED')),
    resolution TEXT,
    resolved_by BIGINT REFERENCES web_users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS web_audit_events (
    id BIGSERIAL PRIMARY KEY,
    actor_id BIGINT REFERENCES web_users(id),
    deal_id BIGINT REFERENCES web_deals(id),
    action TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ledger_accounts (
    id BIGSERIAL PRIMARY KEY,
    network TEXT NOT NULL CHECK (network IN ('tron-mainnet', 'ethereum-mainnet', 'bsc-mainnet')),
    asset_code TEXT NOT NULL CHECK (asset_code ~ '^[A-Z0-9._-]{2,20}$'),
    account_code TEXT NOT NULL CHECK (account_code ~ '^[a-z][a-z0-9_]{1,63}$'),
    account_type TEXT NOT NULL
        CHECK (account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (network, asset_code, account_code)
);

CREATE TABLE IF NOT EXISTS ledger_transactions (
    id BIGSERIAL PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload_hash CHAR(64) NOT NULL,
    network TEXT NOT NULL CHECK (network IN ('tron-mainnet', 'ethereum-mainnet', 'bsc-mainnet')),
    asset_code TEXT NOT NULL CHECK (asset_code ~ '^[A-Z0-9._-]{2,20}$'),
    description TEXT NOT NULL,
    chain_tx_hash TEXT,
    event_index INTEGER CHECK (event_index IS NULL OR event_index >= 0),
    CHECK ((chain_tx_hash IS NULL) = (event_index IS NULL)),
    reference_type TEXT,
    reference_id BIGINT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (network, chain_tx_hash, event_index)
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    id BIGSERIAL PRIMARY KEY,
    transaction_id BIGINT NOT NULL REFERENCES ledger_transactions(id),
    account_id BIGINT NOT NULL REFERENCES ledger_accounts(id),
    side TEXT NOT NULL CHECK (side IN ('debit', 'credit')),
    amount_atomic NUMERIC(78, 0) NOT NULL CHECK (amount_atomic > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ledger_entries_transaction_idx
    ON ledger_entries(transaction_id);
CREATE INDEX IF NOT EXISTS ledger_entries_account_created_idx
    ON ledger_entries(account_id, created_at DESC);

CREATE OR REPLACE FUNCTION kora_assert_ledger_transaction_balanced()
RETURNS TRIGGER AS $$
DECLARE
    target_transaction_id BIGINT;
    entry_count INTEGER;
    debit_total NUMERIC;
    credit_total NUMERIC;
BEGIN
    IF TG_TABLE_NAME = 'ledger_transactions' THEN
        target_transaction_id := NEW.id;
    ELSE
        target_transaction_id := NEW.transaction_id;
    END IF;

    SELECT COUNT(*),
           COALESCE(SUM(amount_atomic) FILTER (WHERE side='debit'), 0),
           COALESCE(SUM(amount_atomic) FILTER (WHERE side='credit'), 0)
      INTO entry_count, debit_total, credit_total
      FROM ledger_entries
     WHERE transaction_id=target_transaction_id;

    IF entry_count < 2 OR debit_total <> credit_total THEN
        RAISE EXCEPTION 'Ledger transaction % is not balanced', target_transaction_id;
    END IF;

    IF EXISTS (
        SELECT 1
          FROM ledger_entries e
          JOIN ledger_accounts a ON a.id=e.account_id
          JOIN ledger_transactions t ON t.id=e.transaction_id
         WHERE e.transaction_id=target_transaction_id
           AND (a.network <> t.network OR a.asset_code <> t.asset_code)
    ) THEN
        RAISE EXCEPTION 'Ledger transaction % contains a mismatched account asset',
            target_transaction_id;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION kora_reject_ledger_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Ledger records are append-only';
END;
$$ LANGUAGE plpgsql;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='kora_ledger_transactions_balanced') THEN
        CREATE CONSTRAINT TRIGGER kora_ledger_transactions_balanced
        AFTER INSERT ON ledger_transactions
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION kora_assert_ledger_transaction_balanced();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='kora_ledger_entries_balanced') THEN
        CREATE CONSTRAINT TRIGGER kora_ledger_entries_balanced
        AFTER INSERT ON ledger_entries
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION kora_assert_ledger_transaction_balanced();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='kora_ledger_entries_immutable') THEN
        CREATE TRIGGER kora_ledger_entries_immutable
        BEFORE UPDATE OR DELETE ON ledger_entries
        FOR EACH ROW EXECUTE FUNCTION kora_reject_ledger_mutation();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='kora_ledger_transactions_immutable') THEN
        CREATE TRIGGER kora_ledger_transactions_immutable
        BEFORE UPDATE OR DELETE ON ledger_transactions
        FOR EACH ROW EXECUTE FUNCTION kora_reject_ledger_mutation();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='kora_ledger_accounts_immutable') THEN
        CREATE TRIGGER kora_ledger_accounts_immutable
        BEFORE UPDATE OR DELETE ON ledger_accounts
        FOR EACH ROW EXECUTE FUNCTION kora_reject_ledger_mutation();
    END IF;
END;
$$;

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
CREATE INDEX IF NOT EXISTS web_deals_seller_created_idx ON web_deals(seller_id, created_at DESC);
CREATE INDEX IF NOT EXISTS web_deals_buyer_created_idx ON web_deals(buyer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS web_deals_status_created_idx ON web_deals(status, created_at DESC);
CREATE INDEX IF NOT EXISTS web_milestones_deal_position_idx ON web_milestones(deal_id, position);
CREATE INDEX IF NOT EXISTS web_disputes_status_created_idx ON web_disputes(status, created_at DESC);
CREATE INDEX IF NOT EXISTS web_audit_events_deal_created_idx ON web_audit_events(deal_id, created_at);
CREATE INDEX IF NOT EXISTS web_email_verification_user_created_idx
    ON web_email_verification_tokens(user_id, created_at DESC);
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

    async def create_ledger_account(
        self, network: str, asset_code: str, account_code: str, account_type: str
    ) -> int:
        if network not in _LEDGER_NETWORKS:
            raise ValueError("Ledger accounts are restricted to supported mainnet networks.")
        asset_code = asset_code.upper()
        if not _LEDGER_ASSET_RE.fullmatch(asset_code):
            raise ValueError("Invalid ledger asset code.")
        validate_account_code(account_code)
        account_type = account_type.upper()
        if account_type not in {"ASSET", "LIABILITY", "EQUITY", "REVENUE", "EXPENSE"}:
            raise ValueError("Invalid ledger account type.")

        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO ledger_accounts (network, asset_code, account_code, account_type)
                   VALUES ($1, $2, $3, $4)
                   ON CONFLICT (network, asset_code, account_code) DO NOTHING
                   RETURNING id""",
                network,
                asset_code,
                account_code,
                account_type,
            )
            if row is not None:
                return int(row["id"])
            existing = await conn.fetchrow(
                """SELECT id, account_type FROM ledger_accounts
                   WHERE network=$1 AND asset_code=$2 AND account_code=$3""",
                network,
                asset_code,
                account_code,
            )
            if existing is None or existing["account_type"] != account_type:
                raise ValueError("Ledger account already exists with different metadata.")
            return int(existing["id"])

    async def post_ledger_transaction(
        self,
        *,
        idempotency_key: str,
        network: str,
        asset_code: str,
        description: str,
        entries: list[LedgerLine],
        chain_tx_hash: str | None = None,
        event_index: int | None = None,
        reference_type: str | None = None,
        reference_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        lines = validate_ledger_lines(entries)
        if network not in _LEDGER_NETWORKS:
            raise ValueError("Ledger transactions are restricted to supported mainnet networks.")
        asset_code = asset_code.upper()
        if not _LEDGER_ASSET_RE.fullmatch(asset_code):
            raise ValueError("Invalid ledger asset code.")
        if not idempotency_key or len(idempotency_key) > 256:
            raise ValueError("Idempotency key must contain 1-256 characters.")
        if not description.strip() or len(description) > 500:
            raise ValueError("Ledger description must contain 1-500 characters.")
        if not isinstance(metadata, (dict, type(None))):
            raise ValueError("Ledger metadata must be a JSON object.")
        metadata = metadata or {}
        if chain_tx_hash is not None:
            if not _CHAIN_HASH_RE.fullmatch(chain_tx_hash):
                raise ValueError("Chain transaction hash must be 32-byte hexadecimal.")
            chain_tx_hash = chain_tx_hash.lower()
        if (chain_tx_hash is None) != (event_index is None):
            raise ValueError("Chain transaction hash and event index must be provided together.")
        if event_index is not None:
            if isinstance(event_index, bool) or not isinstance(event_index, int):
                raise ValueError("Event index must be a non-negative integer.")
            if event_index < 0:
                raise ValueError("Event index cannot be negative.")
        canonical_payload = {
            "network": network,
            "asset_code": asset_code,
            "description": description,
            "chain_tx_hash": chain_tx_hash,
            "event_index": event_index,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "metadata": metadata,
            "entries": sorted(
                (line.account_code, line.side, line.amount_atomic) for line in lines
            ),
        }
        try:
            canonical_json = json.dumps(
                canonical_payload,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Ledger metadata must contain finite JSON values.") from exc
        payload_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                transaction = await conn.fetchrow(
                    """INSERT INTO ledger_transactions
                       (idempotency_key, payload_hash, network, asset_code, description,
                        chain_tx_hash, event_index, reference_type, reference_id, metadata)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb)
                       ON CONFLICT (idempotency_key) DO NOTHING
                       RETURNING id""",
                    idempotency_key,
                    payload_hash,
                    network,
                    asset_code,
                    description,
                    chain_tx_hash,
                    event_index,
                    reference_type,
                    reference_id,
                    json.dumps(metadata),
                )
                if transaction is None:
                    existing = await conn.fetchrow(
                        """SELECT id, payload_hash FROM ledger_transactions
                           WHERE idempotency_key=$1 FOR UPDATE""",
                        idempotency_key,
                    )
                    if existing is None:
                        raise RuntimeError("Ledger idempotency record could not be loaded.")
                    if existing["payload_hash"] != payload_hash:
                        raise ValueError("Idempotency key was reused for a different ledger payload.")
                    return int(existing["id"])

                transaction_id = int(transaction["id"])
                account_codes = sorted({line.account_code for line in lines})
                accounts = await conn.fetch(
                    """SELECT id, account_code FROM ledger_accounts
                       WHERE network=$1 AND asset_code=$2
                         AND account_code = ANY($3::text[])""",
                    network,
                    asset_code,
                    account_codes,
                )
                account_ids = {row["account_code"]: int(row["id"]) for row in accounts}
                missing_accounts = set(account_codes) - account_ids.keys()
                if missing_accounts:
                    raise ValueError(
                        f"Ledger accounts are not configured: {', '.join(sorted(missing_accounts))}."
                    )
                await conn.executemany(
                    """INSERT INTO ledger_entries
                       (transaction_id, account_id, side, amount_atomic)
                       VALUES ($1, $2, $3, $4)""",
                    [
                        (
                            transaction_id,
                            account_ids[line.account_code],
                            line.side,
                            Decimal(line.amount_atomic),
                        )
                        for line in lines
                    ],
                )
                return transaction_id

    async def create_web_user(self, email: str, password_hash: str, role: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO web_users (email, password_hash, role)
                   VALUES ($1, $2, $3)
                   ON CONFLICT (email) DO NOTHING
                   RETURNING id, email, role, created_at""",
                email, password_hash, role,
            )
            return dict(row) if row else None

    async def create_web_admin(
        self, email: str, password_hash: str, pin_hash: str
    ) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """INSERT INTO web_users (email, password_hash, role, admin_pin_hash)
                       VALUES ($1, $2, 'admin', $3)
                       ON CONFLICT (email) DO NOTHING
                       RETURNING id, email, role""",
                    email, password_hash, pin_hash,
                )
                if row is None:
                    return None
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, action, details)
                       VALUES ($1, 'admin_account_created', '{}'::jsonb)""",
                    row["id"],
                )
                return dict(row)

    async def get_web_user_by_email(self, email: str) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT id, email, password_hash, role, email_verified_at
                   FROM web_users WHERE email=$1""",
                email,
            )
            return dict(row) if row else None

    async def get_web_user(self, user_id: int) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT id, email, role, email_verified_at
                   FROM web_users WHERE id=$1""",
                user_id,
            )
            return dict(row) if row else None

    async def create_email_verification_token(
        self, user_id: int, token_hash: str
    ) -> bool:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user = await conn.fetchrow(
                    """SELECT email_verified_at FROM web_users
                       WHERE id=$1 FOR UPDATE""",
                    user_id,
                )
                if user is None or user["email_verified_at"] is not None:
                    return False
                recently_sent = await conn.fetchval(
                    """SELECT EXISTS (
                           SELECT 1 FROM web_email_verification_tokens
                           WHERE user_id=$1
                             AND created_at > NOW() - INTERVAL '1 minute'
                       )""",
                    user_id,
                )
                if recently_sent:
                    return False
                await conn.execute(
                    """UPDATE web_email_verification_tokens
                       SET used_at=NOW()
                       WHERE user_id=$1 AND used_at IS NULL""",
                    user_id,
                )
                await conn.execute(
                    """INSERT INTO web_email_verification_tokens (user_id, token_hash)
                       VALUES ($1, $2)""",
                    user_id,
                    token_hash,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, action)
                       VALUES ($1, 'email_verification_requested')""",
                    user_id,
                )
                return True

    async def verify_email_token(self, token_hash: str) -> bool:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                token = await conn.fetchrow(
                    """SELECT id, user_id FROM web_email_verification_tokens
                       WHERE token_hash=$1 AND used_at IS NULL
                         AND expires_at > NOW()
                       FOR UPDATE""",
                    token_hash,
                )
                if token is None:
                    return False
                await conn.execute(
                    """UPDATE web_email_verification_tokens
                       SET used_at=NOW() WHERE id=$1""",
                    token["id"],
                )
                await conn.execute(
                    """UPDATE web_users SET email_verified_at=COALESCE(email_verified_at, NOW())
                       WHERE id=$1""",
                    token["user_id"],
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, action)
                       VALUES ($1, 'email_verified')""",
                    token["user_id"],
                )
                return True

    async def set_admin_pin_by_email(self, email: str, pin_hash: str) -> bool:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """UPDATE web_users
                       SET admin_pin_hash=$2, admin_pin_failed_attempts=0,
                           admin_pin_locked_until=NULL
                       WHERE email=$1 AND role='admin'
                       RETURNING id""",
                    email, pin_hash,
                )
                if row is None:
                    return False
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, action, details)
                       VALUES ($1, 'admin_pin_rotated', '{}'::jsonb)""",
                    row["id"],
                )
                return True

    async def verify_admin_pin(self, user_id: int, pin: str) -> bool:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """SELECT role, admin_pin_hash, admin_pin_failed_attempts,
                              admin_pin_locked_until > NOW() AS is_locked
                       FROM web_users WHERE id=$1 FOR UPDATE""",
                    user_id,
                )
                if row is None or row["role"] != "admin":
                    return False
                if row["is_locked"]:
                    await conn.execute(
                        """INSERT INTO web_audit_events (actor_id, action, details)
                           VALUES ($1, 'admin_pin_locked_attempt', '{}'::jsonb)""",
                        user_id,
                    )
                    return False

                pin_hash = row["admin_pin_hash"]
                valid = bool(
                    pin_hash
                    and await asyncio.to_thread(check_password_hash, pin_hash, pin)
                )
                if not valid:
                    attempts = int(row["admin_pin_failed_attempts"]) + 1
                    lock_account = attempts >= 5
                    await conn.execute(
                        """UPDATE web_users
                           SET admin_pin_failed_attempts=$2,
                               admin_pin_locked_until=CASE WHEN $3
                                   THEN NOW() + INTERVAL '15 minutes'
                                   ELSE NULL END
                           WHERE id=$1""",
                        user_id, 0 if lock_account else attempts, lock_account,
                    )
                    await conn.execute(
                        """INSERT INTO web_audit_events (actor_id, action, details)
                           VALUES ($1, 'admin_pin_failed', $2::jsonb)""",
                        user_id,
                        json.dumps({"locked": lock_account}),
                    )
                    return False

                await conn.execute(
                    """UPDATE web_users SET admin_pin_failed_attempts=0,
                       admin_pin_locked_until=NULL WHERE id=$1""",
                    user_id,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, action, details)
                       VALUES ($1, 'admin_pin_verified', '{}'::jsonb)""",
                    user_id,
                )
                return True

    async def create_web_deal(
        self,
        seller_id: int,
        buyer_email: str,
        amount_usdt: Decimal,
        description: str,
        milestones: list[tuple[str, Decimal]],
        invite_token_hash: str,
    ) -> int:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    """INSERT INTO web_deals
                       (seller_id, buyer_email, amount_usdt, description, invite_token_hash)
                       VALUES ($1, $2, $3, $4, $5) RETURNING id""",
                    seller_id, buyer_email, amount_usdt, description, invite_token_hash,
                )
                deal_id = int(deal["id"])
                await conn.executemany(
                    """INSERT INTO web_milestones (deal_id, position, title, amount_usdt)
                       VALUES ($1, $2, $3, $4)""",
                    [
                        (deal_id, position, title, amount)
                        for position, (title, amount) in enumerate(milestones, start=1)
                    ],
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action, details)
                       VALUES ($1, $2, 'deal_created', $3::jsonb)""",
                    seller_id, deal_id,
                    json.dumps({"buyer_email": buyer_email, "amount_usdt": str(amount_usdt)}),
                )
                return deal_id

    async def list_web_deals(
        self, user_id: int, is_admin: bool, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT d.*, u.email AS seller_email
                   FROM web_deals d JOIN web_users u ON u.id=d.seller_id
                   WHERE $2 OR d.seller_id=$1 OR d.buyer_id=$1
                   ORDER BY d.created_at DESC LIMIT $3""",
                user_id, is_admin, limit,
            )
            return [dict(row) for row in rows]

    async def get_web_deal(
        self, deal_id: int, user_id: int, is_admin: bool
    ) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT d.*, u.email AS seller_email, b.email AS buyer_account_email
                   FROM web_deals d JOIN web_users u ON u.id=d.seller_id
                   LEFT JOIN web_users b ON b.id=d.buyer_id
                   WHERE d.id=$1 AND ($3 OR d.seller_id=$2 OR d.buyer_id=$2)""",
                deal_id, user_id, is_admin,
            )
            return dict(row) if row else None

    async def get_web_deal_by_invite(
        self, deal_id: int, invite_token_hash: str
    ) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT d.*, u.email AS seller_email
                   FROM web_deals d JOIN web_users u ON u.id=d.seller_id
                   WHERE d.id=$1 AND d.status='INVITED' AND d.invite_token_hash=$2""",
                deal_id, invite_token_hash,
            )
            return dict(row) if row else None

    async def list_web_milestones(self, deal_id: int) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT id, position, title, amount_usdt, status, submitted_at, accepted_at
                   FROM web_milestones WHERE deal_id=$1 ORDER BY position""",
                deal_id,
            )
            return [dict(row) for row in rows]

    async def accept_web_deal(
        self, deal_id: int, user_id: int, invite_token_hash: str
    ) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    "SELECT * FROM web_deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not deal:
                    return "not_found"
                if deal["status"] != "INVITED":
                    return "not_open"
                if deal["seller_id"] == user_id:
                    return "seller_cannot_accept"
                if deal["invite_token_hash"] != invite_token_hash:
                    return "forbidden"
                await conn.execute(
                    """UPDATE web_deals SET buyer_id=$2, invite_token_hash=NULL,
                       status='ACTIVE', updated_at=NOW() WHERE id=$1""",
                    deal_id, user_id,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action)
                       VALUES ($1, $2, 'deal_accepted')""",
                    user_id, deal_id,
                )
                return "accepted"

    async def submit_web_milestone(
        self, deal_id: int, milestone_id: int, user_id: int
    ) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    "SELECT * FROM web_deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not deal:
                    return "not_found"
                if deal["seller_id"] != user_id:
                    return "forbidden"
                if deal["status"] != "ACTIVE":
                    return "not_active"
                milestone = await conn.fetchrow(
                    "SELECT * FROM web_milestones WHERE id=$1 AND deal_id=$2 FOR UPDATE",
                    milestone_id, deal_id,
                )
                if not milestone:
                    return "not_found"
                if milestone["status"] != "PENDING":
                    return "not_pending"
                earlier = await conn.fetchval(
                    """SELECT EXISTS (
                           SELECT 1 FROM web_milestones
                           WHERE deal_id=$1 AND position<$2 AND status<>'ACCEPTED'
                       )""",
                    deal_id, milestone["position"],
                )
                if earlier:
                    return "out_of_order"
                await conn.execute(
                    """UPDATE web_milestones SET status='SUBMITTED', submitted_at=NOW()
                       WHERE id=$1""",
                    milestone_id,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action, details)
                       VALUES ($1, $2, 'milestone_submitted', $3::jsonb)""",
                    user_id, deal_id, json.dumps({"milestone_id": milestone_id}),
                )
                return "submitted"

    async def accept_web_milestone(
        self, deal_id: int, milestone_id: int, user_id: int
    ) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    "SELECT * FROM web_deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not deal:
                    return "not_found"
                if deal["buyer_id"] != user_id:
                    return "forbidden"
                if deal["status"] != "ACTIVE":
                    return "not_active"
                milestone = await conn.fetchrow(
                    "SELECT * FROM web_milestones WHERE id=$1 AND deal_id=$2 FOR UPDATE",
                    milestone_id, deal_id,
                )
                if not milestone:
                    return "not_found"
                if milestone["status"] != "SUBMITTED":
                    return "not_submitted"
                await conn.execute(
                    """UPDATE web_milestones SET status='ACCEPTED', accepted_at=NOW()
                       WHERE id=$1""",
                    milestone_id,
                )
                remaining = await conn.fetchval(
                    "SELECT EXISTS (SELECT 1 FROM web_milestones WHERE deal_id=$1 AND status<>'ACCEPTED')",
                    deal_id,
                )
                if not remaining:
                    await conn.execute(
                        "UPDATE web_deals SET status='COMPLETED', updated_at=NOW() WHERE id=$1",
                        deal_id,
                    )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action, details)
                       VALUES ($1, $2, 'milestone_accepted', $3::jsonb)""",
                    user_id, deal_id, json.dumps({"milestone_id": milestone_id}),
                )
                return "accepted"

    async def open_web_dispute(self, deal_id: int, user_id: int, reason: str) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    "SELECT * FROM web_deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not deal:
                    return "not_found"
                if user_id not in (deal["seller_id"], deal["buyer_id"]):
                    return "forbidden"
                if deal["status"] not in ("INVITED", "ACTIVE"):
                    return "not_disputable"
                await conn.execute(
                    """INSERT INTO web_disputes (deal_id, opened_by, reason)
                       VALUES ($1, $2, $3)""",
                    deal_id, user_id, reason,
                )
                await conn.execute(
                    "UPDATE web_deals SET status='DISPUTED', updated_at=NOW() WHERE id=$1",
                    deal_id,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action)
                       VALUES ($1, $2, 'dispute_opened')""",
                    user_id, deal_id,
                )
                return "disputed"

    async def list_open_web_disputes(self) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT d.id AS deal_id, d.amount_usdt, d.description,
                          COALESCE(b.email, d.buyer_email) AS buyer_email,
                          s.email AS seller_email,
                          x.reason, x.created_at
                   FROM web_disputes x
                   JOIN web_deals d ON d.id=x.deal_id
                   JOIN web_users s ON s.id=d.seller_id
                   LEFT JOIN web_users b ON b.id=d.buyer_id
                   WHERE x.status='OPEN' ORDER BY x.created_at"""
            )
            return [dict(row) for row in rows]

    async def resolve_web_dispute(
        self, deal_id: int, admin_id: int, resolution: str
    ) -> str:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                deal = await conn.fetchrow(
                    "SELECT * FROM web_deals WHERE id=$1 FOR UPDATE", deal_id
                )
                if not deal or deal["status"] != "DISPUTED":
                    return "not_open"
                dispute = await conn.fetchrow(
                    """SELECT id FROM web_disputes
                       WHERE deal_id=$1 AND status='OPEN'
                       ORDER BY created_at DESC LIMIT 1 FOR UPDATE""",
                    deal_id,
                )
                if not dispute:
                    return "not_open"
                await conn.execute(
                    """UPDATE web_disputes
                       SET status='RESOLVED', resolution=$2, resolved_by=$3,
                           resolved_at=NOW()
                       WHERE id=$1""",
                    dispute["id"], resolution, admin_id,
                )
                await conn.execute(
                    "UPDATE web_deals SET status='RESOLVED', updated_at=NOW() WHERE id=$1",
                    deal_id,
                )
                await conn.execute(
                    """INSERT INTO web_audit_events (actor_id, deal_id, action)
                       VALUES ($1, $2, 'dispute_resolved')""",
                    admin_id, deal_id,
                )
                return "resolved"
