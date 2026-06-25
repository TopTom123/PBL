"""Tests for QwenKnowledgePointGenerator._parse_points.

This method is the robust-JSON-parsing layer between the LLM (which returns
free text with varying levels of conformance) and the SQLite insert. If
this ever regresses, the whole 'AI 一键生成' UX breaks without a clear
error — so we pin it down with high coverage.
"""
from __future__ import annotations

import pytest

from services.qwen_generator import QwenKnowledgePointGenerator


@pytest.fixture
def gen():
    # We need an instance to call _parse_points; we don't care about the
    # client (we never call .generate()). Pass no api_key so __init__ sets
    # _error_on_init and skips building a client.
    return QwenKnowledgePointGenerator(api_key=None, max_points=8)


def test_parse_empty_string_returns_empty(gen):
    assert gen._parse_points("") == []
    assert gen._parse_points("   \n  ") == []


def test_parse_plain_json(gen):
    text = '{"knowledge_points": ["线性表", "栈", "队列"]}'
    assert gen._parse_points(text) == ["线性表", "栈", "队列"]


def test_parse_fenced_json_block(gen):
    text = """Sure, here's the JSON you asked for:

```json
{"knowledge_points": ["DFS", "BFS", "Dijkstra"]}
```

Hope that helps."""
    assert gen._parse_points(text) == ["DFS", "BFS", "Dijkstra"]


def test_parse_fenced_without_lang_tag(gen):
    text = "```\n{\"knowledge_points\": [\"A\", \"B\"]}\n```"
    assert gen._parse_points(text) == ["A", "B"]


def test_parse_json_with_surrounding_prose(gen):
    text = (
        "Certainly! Here are the key knowledge points:\n"
        '{"knowledge_points": ["需求分析", "系统设计", "测试"]}\n'
        "Let me know if you need more."
    )
    assert gen._parse_points(text) == ["需求分析", "系统设计", "测试"]


def test_parse_deduplicates_repeated_items(gen):
    text = '{"knowledge_points": ["栈", "栈", "队列", "栈"]}'
    out = gen._parse_points(text)
    assert out == ["栈", "队列"]


def test_parse_respects_max_points(gen):
    text = (
        '{"knowledge_points": ["a","b","c","d","e","f","g","h","i","j","k"]}'
    )
    out = gen._parse_points(text)
    # max_points=8 from the fixture
    assert len(out) == 8
    assert out == list("abcdefgh")


def test_parse_strips_whitespace_around_items(gen):
    text = '{"knowledge_points": ["  栈  ", "\\n队列\\n", "树"]}'
    out = gen._parse_points(text)
    assert out == ["栈", "队列", "树"]


def test_parse_skips_empty_items(gen):
    text = '{"knowledge_points": ["栈", "", "   ", "队列"]}'
    assert gen._parse_points(text) == ["栈", "队列"]


def test_parse_falls_back_to_line_mode(gen):
    """Model didn't give us JSON at all — it returned a bullet list."""
    text = """
    1. 栈
    2. 队列
    - 树
    - 图
    * 哈希表
    """
    out = gen._parse_points(text)
    # Line-mode should catch all of them and strip the list markers.
    assert "栈" in out
    assert "队列" in out
    assert "树" in out
    assert "图" in out
    assert "哈希表" in out


def test_parse_line_mode_drops_overlong_lines(gen):
    """The heuristic rejects lines longer than 40 chars (likely prose)."""
    text = (
        "- 栈\n"
        "- 这是一段非常长的解释性文字，不应该被当成知识点名称"
        "因为它明显超过了 40 个字符的阈值，算作 prose 而不是 point\n"
        "- 队列"
    )
    out = gen._parse_points(text)
    assert out == ["栈", "队列"]


def test_parse_malformed_json_falls_back(gen):
    """Truncated JSON — should gracefully degrade to line mode."""
    text = '{"knowledge_points": ["栈", "队列"'  # unterminated
    # Line mode kicks in. It will parse the bare text, stripping
    # punctuation like {, ", etc. if they form lines. We just assert
    # it doesn't crash and returns a reasonable iterable.
    result = gen._parse_points(text)
    assert isinstance(result, list)


def test_parse_json_with_non_string_items_coerced_to_string(gen):
    """Model returned numbers — we coerce them to str."""
    text = '{"knowledge_points": [1, 2.5, "三"]}'
    out = gen._parse_points(text)
    assert out == ["1", "2.5", "三"]
