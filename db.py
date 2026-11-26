import asyncio
import aiosqlite
from datetime import datetime, timedelta
from typing import Optional, Dict, Any


USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    tg_id INTEGER PRIMARY KEY,
    wallet_address TEXT NOT NULL
);
"""

DEALS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buyer_tg_id INTEGER NOT NULL,
    seller_tg_id INTEGER NOT NULL,
    amount_nanotons INTEGER NOT NULL,
    contract_address TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'CREATED',
    description TEXT,
    created_at TEXT NOT NULL,
    funded_at TEXT,
    timeout_at TEXT,
    seller_delivered INTEGER DEFAULT 0,
    FOREIGN KEY (buyer_tg_id) REFERENCES users(tg_id),
    FOREIGN KEY (seller_tg_id) REFERENCES users(tg_id)
);
"""

INIT_SQL = USERS_TABLE_SQL + DEALS_TABLE_SQL


def init_db(db_path: str = "escrow.db") -> None:
    """Create tables if they do not exist."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(USERS_TABLE_SQL)
    c.execute(DEALS_TABLE_SQL)
    conn.commit()
    conn.close()


def upsert_user(tg_id: int, wallet_address: str, db_path: str = "escrow.db") -> None:
    """Insert or update a user wallet address."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO users (tg_id, wallet_address) VALUES (?, ?)",
        (tg_id, wallet_address),
    )
    conn.commit()
    conn.close()


def get_user_wallet(tg_id: int, db_path: str = "escrow.db") -> Optional[str]:
    """Get wallet address for a Telegram user."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT wallet_address FROM users WHERE tg_id = ?", (tg_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None


def create_deal(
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
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO deals (buyer_tg_id, seller_tg_id, amount_nanotons,
                           contract_address, state, description, created_at, timeout_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            buyer_tg_id,
            seller_tg_id,
            amount_nanotons,
            contract_address,
            "CREATED",
            description,
            created_iso,
            timeout_iso,
        ),
    )
    conn.commit()
    deal_id = c.lastrowid
    conn.close()
    return deal_id


def get_deal(deal_id: int, db_path: str = "escrow.db") -> Optional[Dict[str, Any]]:
    """Get a deal by ID."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    row = c.fetchone()
    conn.close()
    if row is None:
        return None
    cols = [desc[0] for desc in c.description]
    return dict(zip(cols, row))


def get_active_deals(db_path: str = "escrow.db") -> list[Dict[str, Any]]:
    """Get all deals that are not yet RELEASED or REFUNDED."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "SELECT * FROM deals WHERE state NOT IN ('RELEASED', 'REFUNDED')"
    )
    rows = c.fetchall()
    conn.close()
    cols = [desc[0] for desc in c.description]
    return [dict(zip(cols, row)) for row in rows]


def update_deal_state(deal_id: int, state: str, **kwargs: Any) -> None:
    """Update a deal's state and optional fields."""
    conn = sqlite3.connect("escrow.db")
    c = conn.cursor()
    set_clause = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [state, deal_id]
    c.execute(
        f"UPDATE deals SET state = ?, {set_clause} WHERE id = ?", values
    )
    conn.commit()
    conn.close()


def set_funded(deal_id: int, funded_at_iso: str, db_path: str = "escrow.db") -> None:
    """Mark a deal as funded and record the timestamp."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "UPDATE deals SET state = 'FUNDED', funded_at = ? WHERE id = ?",
        (funded_at_iso, deal_id),
    )
    conn.commit()
    conn.close()


def set_timeouted(deal_id: int, db_path: str = "escrow.db") -> None:
    """Mark a deal as timed out (no delivery within 48h)."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "UPDATE deals SET state = 'REFUNDED', timeout_at = ? WHERE id = ? AND state = 'FUNDED'",
        (datetime.utcnow().isoformat(), deal_id),
    )
    conn.commit()
    conn.close()