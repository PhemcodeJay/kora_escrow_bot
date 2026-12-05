"""Validation primitives for the append-only, atomic-unit general ledger."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Literal

_ACCOUNT_CODE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


@dataclass(frozen=True)
class LedgerLine:
    account_code: str
    side: Literal["debit", "credit"]
    amount_atomic: int


def validate_account_code(code: str) -> None:
    if not _ACCOUNT_CODE.fullmatch(code):
        raise ValueError("Account codes must be 2-64 lowercase letters, digits, or underscores.")


def validate_ledger_lines(lines: Iterable[LedgerLine]) -> tuple[LedgerLine, ...]:
    validated = tuple(lines)
    if len(validated) < 2:
        raise ValueError("A posted ledger transaction requires at least two entries.")

    debits = 0
    credits = 0
    for line in validated:
        validate_account_code(line.account_code)
        if line.side not in {"debit", "credit"}:
            raise ValueError("Ledger entry side must be debit or credit.")
        if isinstance(line.amount_atomic, bool) or not isinstance(line.amount_atomic, int):
            raise ValueError("Ledger amounts must be integers in atomic units.")
        if line.amount_atomic <= 0:
            raise ValueError("Ledger amounts must be positive.")
        if line.side == "debit":
            debits += line.amount_atomic
        else:
            credits += line.amount_atomic

    if debits != credits:
        raise ValueError("Ledger transaction debits and credits must balance.")
    return validated
