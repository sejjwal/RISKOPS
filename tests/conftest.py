"""Shared pytest fixtures. Every test gets a fresh, seeded temporary database."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database import db  # noqa: E402


@pytest.fixture()
def seeded_db(tmp_path, monkeypatch):
    monkeypatch.setenv("RISKOPS_DB", str(tmp_path / "riskops_test.db"))
    monkeypatch.setenv("RISKOPS_EVIDENCE_DIR", str(tmp_path / "evidence"))
    db.init_db(seed=True)
    return tmp_path


@pytest.fixture()
def users(seeded_db):
    rows = {row["name"]: row for row in db.query("SELECT * FROM users")}
    return {
        "ciso": rows["Priya Raman"],
        "analyst": rows["Aarav Mehta"],
        "owner": rows["Neha Kapoor"],
        "auditor": rows["Rohan Iyer"],
    }
