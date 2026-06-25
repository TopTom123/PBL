"""Shared pytest fixtures."""
from __future__ import annotations

import sys
from pathlib import Path

# Make `src/` importable so tests can do `from data.db import ...`
# without any install step.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402  -- import after sys.path tweak


@pytest.fixture
def tmp_repo(tmp_path):
    """Build a fresh KnowledgeGraphRepository against a temp SQLite file.

    Each test gets its own isolated DB; logs land in the same tmp dir.
    """
    from data.db import KnowledgeGraphRepository  # noqa: WPS433

    db = tmp_path / "kg.db"
    log = tmp_path / "app.log"
    repo = KnowledgeGraphRepository(db_path=db, log_path=log)
    repo.initialize_schema()
    return repo
