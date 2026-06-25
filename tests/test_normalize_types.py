"""Regression tests for KnowledgeGraphRepository.normalize_unknown_node_types.

This is the method that carried the 'Knowledge Point' English-string bug in
M5 — we keep the test in tree so nobody reintroduces it.
"""
from __future__ import annotations

import sqlite3


def _insert_raw(repo, name: str, node_type: str) -> None:
    """Plant a node directly, bypassing add_node() validation.

    Tests need to seed dirty values the public API would reject.
    """
    conn = sqlite3.connect(repo.db_path)
    conn.execute(
        "INSERT INTO nodes(name, node_type) VALUES (?, ?)",
        (name, node_type),
    )
    conn.commit()
    conn.close()


def _read_type(repo, name: str) -> str | None:
    conn = sqlite3.connect(repo.db_path)
    row = conn.execute(
        "SELECT node_type FROM nodes WHERE name = ?", (name,)
    ).fetchone()
    conn.close()
    return row[0] if row else None


VALID_TYPES = {"课程", "知识点", "案例", "活动"}


def test_no_dirty_values_is_noop(tmp_repo):
    _insert_raw(tmp_repo, "好课程", "课程")
    _insert_raw(tmp_repo, "好知识", "知识点")
    _insert_raw(tmp_repo, "好活动", "活动")

    fixed = tmp_repo.normalize_unknown_node_types()

    assert fixed == 0
    assert _read_type(tmp_repo, "好课程") == "课程"
    assert _read_type(tmp_repo, "好知识") == "知识点"
    assert _read_type(tmp_repo, "好活动") == "活动"


def test_empty_string_is_normalized_to_zhishidian(tmp_repo):
    _insert_raw(tmp_repo, "脏1", "")
    fixed = tmp_repo.normalize_unknown_node_types()
    assert fixed == 1
    assert _read_type(tmp_repo, "脏1") == "知识点"


def test_english_knowledge_point_gets_chinese_replacement(tmp_repo):
    """Specific regression for the M5 bug — the old UPDATE wrote this
    literal English string as a 'fix', which itself wasn't valid."""
    _insert_raw(tmp_repo, "旧脏值", "Knowledge Point")
    fixed = tmp_repo.normalize_unknown_node_types()
    assert fixed == 1
    assert _read_type(tmp_repo, "旧脏值") == "知识点"
    assert _read_type(tmp_repo, "旧脏值") in VALID_TYPES


def test_multiple_distinct_dirty_types_all_normalized(tmp_repo):
    _insert_raw(tmp_repo, "n1", "Knowledge Point")
    _insert_raw(tmp_repo, "n2", "?")
    _insert_raw(tmp_repo, "n3", "UnknownType")
    _insert_raw(tmp_repo, "n4", "活动")  # clean

    fixed = tmp_repo.normalize_unknown_node_types()

    assert fixed == 3  # n1 / n2 / n3
    for name in ("n1", "n2", "n3"):
        assert _read_type(tmp_repo, name) == "知识点"
    assert _read_type(tmp_repo, "n4") == "活动"  # untouched


def test_idempotent(tmp_repo):
    _insert_raw(tmp_repo, "脏", "")
    first = tmp_repo.normalize_unknown_node_types()
    second = tmp_repo.normalize_unknown_node_types()
    assert first == 1
    assert second == 0


def test_every_normalized_value_is_in_valid_set(tmp_repo):
    """Belt-and-suspenders: whatever the normalizer returns, it must be
    one of the 4 valid types the UI knows how to render."""
    # Exhaustive probe of the dirty-input space we care about:
    samples = [
        "", " ", "?", "??", "nope", "Knowledge Point",
        "KnowledgePoint", "知识 点",  # embedded space
        "KNOWLEDGE", "类型", None,
    ]
    for i, s in enumerate(samples):
        _insert_raw(tmp_repo, f"sample_{i}", s or "")

    tmp_repo.normalize_unknown_node_types()

    for i in range(len(samples)):
        t = _read_type(tmp_repo, f"sample_{i}")
        assert t in VALID_TYPES, f"sample_{i} ended up with invalid type {t!r}"
