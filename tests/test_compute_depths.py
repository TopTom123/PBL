"""Tests for compute_depths BFS including cycle handling."""
from __future__ import annotations


def test_depths_simple_tree(tmp_repo):
    course = tmp_repo.add_node(name="C1", node_type="课程")
    k1 = tmp_repo.add_node(name="K1", node_type="知识点")
    k2 = tmp_repo.add_node(name="K2", node_type="知识点")
    k3 = tmp_repo.add_node(name="K3", node_type="知识点")
    tmp_repo.add_edge(course, k1, "包含")
    tmp_repo.add_edge(k1, k2, "包含")
    tmp_repo.add_edge(k2, k3, "包含")

    depths = tmp_repo.compute_depths()

    assert depths[course] == 0
    assert depths[k1] == 1
    assert depths[k2] == 2
    assert depths[k3] == 3


def test_depths_multi_course_takes_shortest(tmp_repo):
    c1 = tmp_repo.add_node(name="C1", node_type="课程")
    c2 = tmp_repo.add_node(name="C2", node_type="课程")
    k = tmp_repo.add_node(name="共享知识", node_type="知识点")
    # c1 -> k via a chain of 3 hops; c2 -> k directly (1 hop)
    mid1 = tmp_repo.add_node(name="M1", node_type="知识点")
    mid2 = tmp_repo.add_node(name="M2", node_type="知识点")
    tmp_repo.add_edge(c1, mid1, "包含")
    tmp_repo.add_edge(mid1, mid2, "包含")
    tmp_repo.add_edge(mid2, k, "包含")
    tmp_repo.add_edge(c2, k, "包含")

    depths = tmp_repo.compute_depths()

    # Shortest distance from any course wins.
    assert depths[k] == 1


def test_depths_orphan_node_is_minus_one(tmp_repo):
    course = tmp_repo.add_node(name="C", node_type="课程")
    orphan = tmp_repo.add_node(name="孤儿", node_type="知识点")
    depths = tmp_repo.compute_depths()
    assert depths[course] == 0
    assert depths[orphan] == -1


def test_depths_handles_cycle_without_infinite_loop(tmp_repo):
    """If the LLM/user accidentally creates A -> B -> C -> A, BFS must
    still terminate. We just assert it returns in reasonable time and
    gives finite depths for all nodes."""
    course = tmp_repo.add_node(name="C", node_type="课程")
    a = tmp_repo.add_node(name="A", node_type="知识点")
    b = tmp_repo.add_node(name="B", node_type="知识点")
    c = tmp_repo.add_node(name="C2", node_type="知识点")
    tmp_repo.add_edge(course, a, "包含")
    tmp_repo.add_edge(a, b, "rel")
    tmp_repo.add_edge(b, c, "rel")
    tmp_repo.add_edge(c, a, "rel")  # back-edge closes the cycle

    depths = tmp_repo.compute_depths()  # must not hang

    assert depths[course] == 0
    # All three cycle members reachable from course in finite steps.
    assert depths[a] == 1
    assert depths[b] == 2
    assert depths[c] == 3
