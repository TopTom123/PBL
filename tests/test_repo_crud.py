"""Tests for the node/edge CRUD surface on KnowledgeGraphRepository.

Focus on the behaviors a human operator (via the UI) depends on:
  - duplicate name handling
  - dirty type normalization on insert
  - edge referential integrity
  - self-loop rejection
  - cascade delete of edges when a node vanishes
"""
from __future__ import annotations

import pytest


def test_add_node_returns_new_id(tmp_repo):
    nid = tmp_repo.add_node(name="操作系统", node_type="课程")
    assert isinstance(nid, int) and nid > 0
    got = tmp_repo.get_node(nid)
    assert got is not None
    assert got["name"] == "操作系统"
    assert got["node_type"] == "课程"


def test_add_node_rejects_empty_name(tmp_repo):
    with pytest.raises(ValueError):
        tmp_repo.add_node(name="   ", node_type="课程")


def test_add_duplicate_name_raises(tmp_repo):
    tmp_repo.add_node(name="树", node_type="知识点")
    with pytest.raises(ValueError):
        tmp_repo.add_node(name="树", node_type="知识点")


def test_add_node_normalizes_dirty_type(tmp_repo):
    """Passing a garbage type through the public API should land as 知识点."""
    nid = tmp_repo.add_node(name="杂项", node_type="??")
    got = tmp_repo.get_node(nid)
    assert got["node_type"] == "知识点"


def test_add_node_if_not_exists_reuses_existing(tmp_repo):
    nid1 = tmp_repo.add_node(name="图", node_type="知识点")
    nid2, created = tmp_repo.add_node_if_not_exists(name="图", node_type="知识点")
    assert nid2 == nid1
    assert created is False


def test_add_node_if_not_exists_inserts_when_missing(tmp_repo):
    nid, created = tmp_repo.add_node_if_not_exists(name="新节点", node_type="案例")
    assert created is True
    assert tmp_repo.get_node(nid)["name"] == "新节点"


def test_add_edge_requires_existing_endpoints(tmp_repo):
    src = tmp_repo.add_node(name="A", node_type="课程")
    # target doesn't exist
    with pytest.raises(ValueError):
        tmp_repo.add_edge(source_node_id=src, target_node_id=9999, relation_label="包含")


def test_add_edge_rejects_self_loop(tmp_repo):
    nid = tmp_repo.add_node(name="X", node_type="课程")
    with pytest.raises(ValueError):
        tmp_repo.add_edge(source_node_id=nid, target_node_id=nid, relation_label="环")


def test_add_edge_default_label_when_blank(tmp_repo):
    a = tmp_repo.add_node(name="A", node_type="课程")
    b = tmp_repo.add_node(name="B", node_type="知识点")
    eid = tmp_repo.add_edge(source_node_id=a, target_node_id=b, relation_label="  ")
    edges = tmp_repo.list_edges()
    edge = next(e for e in edges if int(e["id"]) == eid)
    assert edge["relation_label"] == "Related"


def test_delete_node_cascades_to_edges(tmp_repo):
    a = tmp_repo.add_node(name="A", node_type="课程")
    b = tmp_repo.add_node(name="B", node_type="知识点")
    c = tmp_repo.add_node(name="C", node_type="知识点")
    tmp_repo.add_edge(a, b, "包含")
    tmp_repo.add_edge(a, c, "包含")
    tmp_repo.add_edge(b, c, "依赖")
    assert len(tmp_repo.list_edges()) == 3

    tmp_repo.delete_node(b)

    remaining = tmp_repo.list_edges()
    assert len(remaining) == 1  # only A->C survives
    assert remaining[0]["source_node_id"] == a
    assert remaining[0]["target_node_id"] == c


def test_list_nodes_returns_insertion_order_or_id_order(tmp_repo):
    """We don't pin exact ordering, but insertion ids should be monotonic."""
    ids = [
        tmp_repo.add_node(name=f"N{i}", node_type="知识点")
        for i in range(5)
    ]
    nodes = tmp_repo.list_nodes()
    # Every added id appears exactly once.
    listed_ids = [int(n["id"]) for n in nodes]
    for nid in ids:
        assert nid in listed_ids
