"""SQLite access layer for RISKOPS.

The database path can be overridden with the RISKOPS_DB environment variable.
Tests use a temporary database so the demo data remains untouched.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DATA_DIR = ROOT / "data"
EVIDENCE_DIR = ROOT / "evidence"


def get_db_path() -> Path:
    return Path(os.environ.get("RISKOPS_DB", str(ROOT / "database" / "riskops.db")))


def get_evidence_dir() -> Path:
    path = Path(os.environ.get("RISKOPS_EVIDENCE_DIR", str(EVIDENCE_DIR)))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_connection() -> sqlite3.Connection:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    con = get_connection()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def query(sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    with session() as con:
        rows = con.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def query_one(sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    with session() as con:
        row = con.execute(sql, params).fetchone()
    return dict(row) if row else None


def scalar(sql: str, params: Sequence[Any] = ()) -> Any:
    with session() as con:
        row = con.execute(sql, params).fetchone()
    return row[0] if row else None


def execute(sql: str, params: Sequence[Any] = ()) -> int:
    with session() as con:
        cur = con.execute(sql, params)
        return int(cur.lastrowid or 0)


def executemany(sql: str, rows: Iterable[Sequence[Any]]) -> None:
    with session() as con:
        con.executemany(sql, rows)


def init_db(seed: bool = True) -> None:
    """Create tables if needed and load Nexora sample data on first run."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with session() as con:
        con.executescript(schema)
    if seed and (scalar("SELECT COUNT(*) FROM users") or 0) == 0:
        from database import seed as seed_module

        seed_module.seed_database()


def reset_db() -> None:
    """Drop all tables and rebuild a clean, seeded database (demo reset)."""
    with session() as con:
        con.execute("PRAGMA foreign_keys = OFF")
        tables = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        for table in tables:
            con.execute(f'DROP TABLE IF EXISTS "{table}"')
        con.commit()
    init_db(seed=True)


def next_ref(prefix: str, table: str, column: str, width: int = 3) -> str:
    """Return the next sequential reference such as R-017 or A-032."""
    allowed = {
        ("risks", "risk_id"): "R",
        ("controls", "control_id"): "A.",
        ("evidence", "evidence_ref"): "E",
        ("vendors", "vendor_id"): "V",
        ("vendor_findings", "finding_id"): "F",
        ("audits", "audit_ref"): "AUD",
        ("audit_findings", "finding_ref"): "F",
        ("policies", "policy_ref"): "P",
        ("remediation_actions", "action_ref"): "A",
    }
    if (table, column) not in allowed:
        raise ValueError("Unsupported reference table.")
    rows = query(f"SELECT {column} AS ref FROM {table}")
    max_num = 0
    for row in rows:
        ref = str(row["ref"] or "")
        digits = ""
        for char in reversed(ref):
            if char.isdigit():
                digits = char + digits
            else:
                break
        if digits:
            max_num = max(max_num, int(digits))
    return f"{prefix}-{max_num + 1:0{width}d}"


def log_action(
    action: str,
    entity_type: str,
    entity_ref: str | None = None,
    details: Any = None,
    user_name: str | None = None,
    role: str | None = None,
) -> None:
    """Write an entry to the audit trail. Falls back to the active persona."""
    from core.scoring import now_ts

    if user_name is None or role is None:
        try:
            import streamlit as st

            user_name = user_name or st.session_state.get("persona", "System")
            role = role or st.session_state.get("persona_role", "System")
        except Exception:
            user_name = user_name or "System"
            role = role or "System"
    if details is not None and not isinstance(details, str):
        details = json.dumps(details, default=str)
    execute(
        "INSERT INTO audit_log (timestamp, user_name, role, action, entity_type, entity_ref, details) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now_ts(), user_name, role, action, entity_type, entity_ref, details),
    )


def ensure_db_ready() -> None:
    """Called by the Streamlit app. Initialises on first use only."""
    init_db(seed=True)
