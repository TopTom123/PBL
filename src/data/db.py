from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    node_type TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_node_id INTEGER NOT NULL,
    target_node_id INTEGER NOT NULL,
    relation_label TEXT NOT NULL DEFAULT 'Related',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(source_node_id) REFERENCES nodes(id) ON DELETE CASCADE,
    FOREIGN KEY(target_node_id) REFERENCES nodes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ai_generation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_name TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    raw_response TEXT NOT NULL,
    generated_points_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL,
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class KnowledgeGraphRepository:
    def __init__(self, db_path: Path, log_path: Path) -> None:
        self.db_path = db_path
        self.log_path = log_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.logger = self._build_logger()

    def _build_logger(self) -> logging.Logger:
        logger = logging.getLogger("knowledge_graph_repo")
        logger.setLevel(logging.INFO)
        if not logger.handlers:
            file_handler = logging.FileHandler(self.log_path, encoding="utf-8")
            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        return logger

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SCHEMA_DDL)
        return conn

    def initialize_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_DDL)
        fixed = self.normalize_unknown_node_types()
        if fixed > 0:
            self.logger.info("Normalized unknown node types. count=%s", fixed)
        self.logger.info("Schema initialized.")

    @staticmethod
    def _normalize_node_type_value(node_type: str) -> str:
        value = (node_type or "").strip()
        valid = {"课程", "知识点", "案例", "活动"}
        if value in valid:
            return value
        if not value or "?" in value:
            return "知识点"
        return "知识点"

    def normalize_unknown_node_types(self) -> int:
        """Re-write any node.node_type that isn't in the valid set.

        Historical bug: this method used to UPDATE every offending row to the
        literal string 'Knowledge Point', an English value that was NOT in
        the valid set {"课程","知识点","案例","活动"} and that the UI layer
        had no palette for. Any node touched by this function would fall
        through to DEFAULT_COLOR grey and be un-taggable.

        Now we actually write back the normalized value returned by
        _normalize_node_type_value() — grouping by that value so we still
        do at most one UPDATE per distinct target type.
        """
        with self._connect() as conn:
            rows = conn.execute("SELECT id, node_type FROM nodes").fetchall()
            # Group ids by the value we WANT them to end up as.
            by_target: dict[str, list[int]] = {}
            for row in rows:
                current = str(row["node_type"] or "")
                normalized = self._normalize_node_type_value(current)
                if normalized != current:
                    by_target.setdefault(normalized, []).append(int(row["id"]))
            if not by_target:
                return 0
            fixed = 0
            for target_type, ids in by_target.items():
                conn.executemany(
                    "UPDATE nodes SET node_type = ? WHERE id = ?",
                    [(target_type, item_id) for item_id in ids],
                )
                fixed += len(ids)
            return fixed

    def seed_demo_data(self) -> None:
        """Populate the DB with demo data on first run.

        Strategy:
          1. If the DB already has any nodes, no-op (don't overwrite user data).
          2. Else, try to load from <repo>/data/seeds/demo_graph.json — this
             is the rich 300+ node dataset the project demo was built on.
             Edges in that file reference nodes by NAME (not id) so the
             import is robust to auto-increment id changes.
          3. Fall back to the minimal 5-node "数据结构" demo if the seed
             file is absent or malformed.
        """
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT COUNT(1) AS cnt FROM nodes"
            ).fetchone()["cnt"]
            if existing > 0:
                return

            # Locate seed file: data/seeds/demo_graph.json (relative to
            # the same `data/` dir the DB lives in).
            seed_file = self.db_path.parent / "seeds" / "demo_graph.json"
            loaded_from_seed = False
            if seed_file.exists():
                try:
                    loaded_from_seed = self._load_seed_json(conn, seed_file)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    # Log and fall through to the minimal fallback below.
                    self.logger.warning(
                        "Seed JSON load failed (%s); using minimal demo.", exc
                    )
                    loaded_from_seed = False

            if not loaded_from_seed:
                self._seed_minimal_demo(conn)
        self.logger.info("Demo data seeded.")

    def _load_seed_json(
        self, conn: sqlite3.Connection, seed_file: Path
    ) -> bool:
        """Import a seed JSON file. Returns True on success, False if empty."""
        payload = json.loads(seed_file.read_text(encoding="utf-8"))
        nodes_in = payload.get("nodes") or []
        edges_in = payload.get("edges") or []
        if not nodes_in:
            return False

        # Insert nodes. Use the normalizer so we never let a dirty type
        # into the DB via the seed file either.
        conn.executemany(
            "INSERT OR IGNORE INTO nodes(name, node_type) VALUES(?, ?)",
            [
                (
                    str(n["name"]).strip(),
                    self._normalize_node_type_value(str(n.get("node_type", ""))),
                )
                for n in nodes_in
                if str(n.get("name", "")).strip()
            ],
        )

        # Build a name -> id map to resolve edges.
        id_map = {
            row["name"]: row["id"]
            for row in conn.execute("SELECT id, name FROM nodes").fetchall()
        }

        edge_rows = []
        skipped = 0
        for e in edges_in:
            s_id = id_map.get(str(e.get("source", "")).strip())
            t_id = id_map.get(str(e.get("target", "")).strip())
            if s_id is None or t_id is None:
                skipped += 1
                continue
            label = str(e.get("label") or "Related")
            edge_rows.append((s_id, t_id, label))
        if edge_rows:
            conn.executemany(
                "INSERT INTO edges(source_node_id, target_node_id, relation_label) "
                "VALUES(?, ?, ?)",
                edge_rows,
            )
        self.logger.info(
            "Loaded seed from %s: %s nodes, %s edges (%s edges skipped for missing endpoints).",
            seed_file.name, len(nodes_in), len(edge_rows), skipped,
        )
        return True

    def _seed_minimal_demo(self, conn: sqlite3.Connection) -> None:
        """The minimal 5-node fallback demo used when no seed JSON is present."""
        demo_nodes = [
            ("数据结构", "课程"),
            ("树结构", "知识点"),
            ("图结构", "知识点"),
            ("最短路径案例", "案例"),
            ("课堂测验", "活动"),
        ]
        conn.executemany(
            "INSERT INTO nodes(name, node_type) VALUES(?, ?)",
            demo_nodes,
        )
        id_map = {
            row["name"]: row["id"]
            for row in conn.execute("SELECT id, name FROM nodes").fetchall()
        }
        demo_edges = [
            (id_map["数据结构"], id_map["树结构"], "包含"),
            (id_map["数据结构"], id_map["图结构"], "包含"),
            (id_map["图结构"], id_map["最短路径案例"], "应用"),
            (id_map["图结构"], id_map["课堂测验"], "考核"),
        ]
        conn.executemany(
            """
            INSERT INTO edges(source_node_id, target_node_id, relation_label)
            VALUES(?, ?, ?)
            """,
            demo_edges,
        )

    def add_node(self, name: str, node_type: str) -> int:
        name = name.strip()
        node_type = self._normalize_node_type_value(node_type)
        if not name:
            raise ValueError("Node name cannot be empty.")
        if not node_type:
            raise ValueError("Node type cannot be empty.")

        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    "INSERT INTO nodes(name, node_type) VALUES(?, ?)",
                    (name, node_type),
                )
                node_id = int(cursor.lastrowid)
                self.logger.info("Node added. id=%s name=%s type=%s", node_id, name, node_type)
                return node_id
        except sqlite3.IntegrityError as exc:
            self.logger.warning("Add node failed. name=%s reason=%s", name, exc)
            raise ValueError(f"Node '{name}' already exists.") from exc

    def get_node_by_name(self, name: str) -> dict[str, Any] | None:
        name = name.strip()
        if not name:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, name, node_type, created_at
                FROM nodes
                WHERE name = ?
                LIMIT 1
                """,
                (name,),
            ).fetchone()
        return dict(row) if row else None

    def get_node(self, node_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, node_type, created_at FROM nodes WHERE id = ?",
                (int(node_id),),
            ).fetchone()
        return dict(row) if row else None


    def add_node_if_not_exists(self, name: str, node_type: str) -> tuple[int, bool]:
        node_type = self._normalize_node_type_value(node_type)
        existing = self.get_node_by_name(name)
        if existing:
            raw_type = str(existing.get("node_type", ""))
            normalized_existing = self._normalize_node_type_value(raw_type)
            if raw_type != normalized_existing:
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE nodes SET node_type = ? WHERE id = ?",
                        (node_type, int(existing["id"])),
                    )
            return int(existing["id"]), False
        return self.add_node(name=name, node_type=node_type), True

    def delete_node(self, node_id: int) -> bool:
        with self._connect() as conn:
            # Explicit cascade in addition to the FK constraint: this makes
            # the behaviour deterministic even if PRAGMA foreign_keys got
            # turned off on some connection, and it gives us a clear log line.
            edge_cursor = conn.execute(
                "DELETE FROM edges WHERE source_node_id = ? OR target_node_id = ?",
                (node_id, node_id),
            )
            cursor = conn.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
            deleted = cursor.rowcount > 0
            if deleted:
                self.logger.info(
                    "Node deleted. id=%s cascaded_edges=%s",
                    node_id,
                    edge_cursor.rowcount,
                )
            return deleted

    def cleanup_orphan_edges(self) -> int:
        """Remove edges whose endpoints no longer exist.

        Safety net for databases that were populated before ON DELETE CASCADE
        was reliable. Call once at startup.
        """
        with self._connect() as conn:
            cursor = conn.execute(
                """
                DELETE FROM edges
                WHERE source_node_id NOT IN (SELECT id FROM nodes)
                   OR target_node_id NOT IN (SELECT id FROM nodes)
                """
            )
            removed = cursor.rowcount or 0
            if removed > 0:
                self.logger.warning("Cleaned up orphan edges. count=%s", removed)
            return removed

    # -----------------------------------------------------------------
    # Hierarchy helpers (used by the course "AI 扩充" feature and by the
    # graph renderer that wants per-node depth / course-root hints).
    # -----------------------------------------------------------------

    def get_descendants(self, root_id: int) -> list[int]:
        """Return every node reachable from `root_id` following outgoing edges.

        The root itself is NOT included. Does a BFS in Python so we don't
        depend on sqlite recursive CTEs (broader compatibility).
        """
        with self._connect() as conn:
            adjacency: dict[int, list[int]] = {}
            for row in conn.execute(
                "SELECT source_node_id AS src, target_node_id AS tgt FROM edges"
            ).fetchall():
                adjacency.setdefault(int(row["src"]), []).append(int(row["tgt"]))

        visited: set[int] = set()
        queue: list[int] = list(adjacency.get(int(root_id), []))
        while queue:
            current = queue.pop(0)
            if current in visited or current == int(root_id):
                continue
            visited.add(current)
            for nxt in adjacency.get(current, []):
                if nxt not in visited:
                    queue.append(nxt)
        return sorted(visited)

    def prune_subtree(self, root_id: int) -> tuple[int, int]:
        """Delete every descendant of `root_id` and the edges that connect them.

        Returns (nodes_deleted, edges_cleaned). The root itself is preserved so
        callers can immediately repopulate it. Nodes that are also children of
        OTHER roots are preserved as well (we only prune nodes that have no
        incoming edge from outside the subtree).
        """
        descendants = set(self.get_descendants(int(root_id)))
        if not descendants:
            return 0, 0

        with self._connect() as conn:
            # Find descendants that ALSO have a parent outside the subtree.
            # Those are "shared" and should be kept.
            rows = conn.execute(
                "SELECT DISTINCT target_node_id AS tgt FROM edges "
                "WHERE source_node_id NOT IN ({root_marker}) "
                "  AND source_node_id NOT IN ({subtree})".format(
                    root_marker=str(int(root_id)),
                    subtree=",".join(str(d) for d in descendants) or "NULL",
                )
            ).fetchall()
            shared = {int(r["tgt"]) for r in rows if int(r["tgt"]) in descendants}
            to_delete = descendants - shared
            if not to_delete:
                return 0, 0

            placeholders = ",".join("?" for _ in to_delete)
            ids_tuple = tuple(to_delete)

            edge_cur = conn.execute(
                f"DELETE FROM edges WHERE source_node_id IN ({placeholders}) "
                f"   OR target_node_id IN ({placeholders})",
                ids_tuple + ids_tuple,
            )
            node_cur = conn.execute(
                f"DELETE FROM nodes WHERE id IN ({placeholders})",
                ids_tuple,
            )
            self.logger.info(
                "Pruned subtree. root=%s nodes=%s edges=%s",
                root_id, node_cur.rowcount, edge_cur.rowcount,
            )
            return int(node_cur.rowcount or 0), int(edge_cur.rowcount or 0)

    def save_tree(
        self,
        root_id: int,
        children,
        default_relation: str = "包含",
    ) -> dict[str, int]:
        """Persist a tree of `TreeNode`-like objects under `root_id`.

        `children` is an iterable of objects with attributes `name`, `kind`,
        and optional `children`. The recursion is depth-first. Duplicate
        names under the same parent are skipped.

        Returns stats: {"nodes_added": N, "edges_added": M, "nodes_reused": K}.
        """
        stats = {"nodes_added": 0, "edges_added": 0, "nodes_reused": 0}

        def walk(parent_id: int, items) -> None:
            if not items:
                return
            seen_names: set[str] = set()
            for item in items:
                name = (getattr(item, "name", "") or "").strip()
                if not name or name.lower() in seen_names:
                    continue
                seen_names.add(name.lower())
                kind = getattr(item, "kind", "") or "知识点"
                node_id, created = self.add_node_if_not_exists(name, kind)
                stats["nodes_added" if created else "nodes_reused"] += 1
                _, edge_created = self.add_edge_if_not_exists(
                    source_node_id=parent_id,
                    target_node_id=node_id,
                    relation_label=default_relation,
                )
                if edge_created:
                    stats["edges_added"] += 1
                grand_children = getattr(item, "children", None)
                if grand_children:
                    walk(node_id, grand_children)

        walk(int(root_id), children)
        self.logger.info(
            "Saved tree. root=%s nodes_added=%s edges_added=%s reused=%s",
            root_id, stats["nodes_added"], stats["edges_added"], stats["nodes_reused"],
        )
        return stats

    def compute_depths(self) -> dict[int, int]:
        """Multi-source BFS from every course node (node_type == '课程').

        Returns {node_id: depth}. Depth of any course is 0. Nodes never reached
        from a course (e.g. isolated knowledge points) get depth = -1 so the
        renderer can mark them specially.
        """
        with self._connect() as conn:
            nodes = conn.execute("SELECT id, node_type FROM nodes").fetchall()
            edges = conn.execute(
                "SELECT source_node_id AS src, target_node_id AS tgt FROM edges"
            ).fetchall()

        adjacency: dict[int, list[int]] = {}
        for e in edges:
            adjacency.setdefault(int(e["src"]), []).append(int(e["tgt"]))

        depths: dict[int, int] = {int(n["id"]): -1 for n in nodes}
        queue: list[tuple[int, int]] = []
        for n in nodes:
            if str(n["node_type"]) == "课程":
                nid = int(n["id"])
                depths[nid] = 0
                queue.append((nid, 0))

        head = 0
        while head < len(queue):
            nid, d = queue[head]
            head += 1
            for nxt in adjacency.get(nid, []):
                if depths.get(nxt, -1) < 0 or depths[nxt] > d + 1:
                    depths[nxt] = d + 1
                    queue.append((nxt, d + 1))
        return depths

    def get_course_root(self, node_id: int) -> int | None:
        """Walk UP from a node (following reverse edges) until we hit a 课程.

        Returns the course id, or None if the node isn't attached to one.
        Used by the graph UI to highlight the ancestor course when a deep
        knowledge point is focused.
        """
        with self._connect() as conn:
            nodes = {
                int(row["id"]): str(row["node_type"])
                for row in conn.execute("SELECT id, node_type FROM nodes").fetchall()
            }
            reverse: dict[int, list[int]] = {}
            for row in conn.execute(
                "SELECT source_node_id AS src, target_node_id AS tgt FROM edges"
            ).fetchall():
                reverse.setdefault(int(row["tgt"]), []).append(int(row["src"]))

        target = int(node_id)
        if nodes.get(target) == "课程":
            return target

        visited: set[int] = set()
        queue: list[int] = list(reverse.get(target, []))
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            if nodes.get(current) == "课程":
                return current
            for parent in reverse.get(current, []):
                if parent not in visited:
                    queue.append(parent)
        return None

    def add_edge(self, source_node_id: int, target_node_id: int, relation_label: str) -> int:
        relation_label = relation_label.strip() or "Related"
        if source_node_id == target_node_id:
            raise ValueError("Source and target nodes cannot be the same.")

        with self._connect() as conn:
            source_exists = conn.execute(
                "SELECT 1 FROM nodes WHERE id = ?",
                (source_node_id,),
            ).fetchone()
            target_exists = conn.execute(
                "SELECT 1 FROM nodes WHERE id = ?",
                (target_node_id,),
            ).fetchone()
            if not source_exists or not target_exists:
                raise ValueError("Source or target node does not exist.")

            cursor = conn.execute(
                """
                INSERT INTO edges(source_node_id, target_node_id, relation_label)
                VALUES(?, ?, ?)
                """,
                (source_node_id, target_node_id, relation_label),
            )
            edge_id = int(cursor.lastrowid)
            self.logger.info(
                "Edge added. id=%s source=%s target=%s label=%s",
                edge_id,
                source_node_id,
                target_node_id,
                relation_label,
            )
            return edge_id

    def get_edge(
        self,
        source_node_id: int,
        target_node_id: int,
        relation_label: str,
    ) -> dict[str, Any] | None:
        relation_label = relation_label.strip() or "Related"
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, source_node_id, target_node_id, relation_label, created_at
                FROM edges
                WHERE source_node_id = ?
                  AND target_node_id = ?
                  AND relation_label = ?
                LIMIT 1
                """,
                (source_node_id, target_node_id, relation_label),
            ).fetchone()
        return dict(row) if row else None

    def add_edge_if_not_exists(
        self,
        source_node_id: int,
        target_node_id: int,
        relation_label: str,
    ) -> tuple[int, bool]:
        existing = self.get_edge(
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            relation_label=relation_label,
        )
        if existing:
            return int(existing["id"]), False
        return self.add_edge(
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            relation_label=relation_label,
        ), True

    def delete_edge(self, edge_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM edges WHERE id = ?", (edge_id,))
            deleted = cursor.rowcount > 0
            if deleted:
                self.logger.info("Edge deleted. id=%s", edge_id)
            return deleted

    def list_nodes(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, node_type, created_at
                FROM nodes
                ORDER BY id ASC
                """
            ).fetchall()
            normalized_rows: list[dict[str, Any]] = []
            fixes: list[tuple[str, int]] = []
            for row in rows:
                item = dict(row)
                raw_type = str(item.get("node_type", ""))
                normalized_type = self._normalize_node_type_value(raw_type)
                if raw_type != normalized_type:
                    item["node_type"] = normalized_type
                    fixes.append((normalized_type, int(item["id"])))
                normalized_rows.append(item)
            if fixes:
                conn.executemany(
                    "UPDATE nodes SET node_type = ? WHERE id = ?",
                    fixes,
                )
        return normalized_rows

    def list_edges(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, source_node_id, target_node_id, relation_label, created_at
                FROM edges
                ORDER BY id ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_edges_with_names(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    e.id,
                    e.source_node_id,
                    s.name AS source_name,
                    e.target_node_id,
                    t.name AS target_name,
                    e.relation_label,
                    e.created_at
                FROM edges e
                JOIN nodes s ON e.source_node_id = s.id
                JOIN nodes t ON e.target_node_id = t.id
                ORDER BY e.id ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_neighbor_nodes(self, node_id: int) -> list[dict[str, Any]]:
        sql = """
        SELECT DISTINCT n.id, n.name, n.node_type, n.created_at
        FROM nodes n
        JOIN edges e
          ON n.id = e.source_node_id OR n.id = e.target_node_id
        WHERE (e.source_node_id = ? OR e.target_node_id = ?)
          AND n.id != ?
        ORDER BY n.id ASC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, (node_id, node_id, node_id)).fetchall()
        return [dict(row) for row in rows]

    def search_nodes(self, keyword: str) -> list[dict[str, Any]]:
        keyword = keyword.strip()
        if not keyword:
            return self.list_nodes()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, node_type, created_at
                FROM nodes
                WHERE name LIKE ?
                ORDER BY id ASC
                """,
                (f"%{keyword}%",),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_ai_generation_log(
        self,
        *,
        course_name: str,
        prompt_text: str,
        raw_response: str,
        generated_points: list[str],
        status: str,
        error_message: str | None = None,
    ) -> int:
        generated_points_json = json.dumps(generated_points, ensure_ascii=False)
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO ai_generation_logs(
                    course_name,
                    prompt_text,
                    raw_response,
                    generated_points_json,
                    status,
                    error_message
                )
                VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    course_name,
                    prompt_text,
                    raw_response,
                    generated_points_json,
                    status,
                    error_message,
                ),
            )
            log_id = int(cursor.lastrowid)
            self.logger.info(
                "AI generation log saved. id=%s course=%s status=%s",
                log_id,
                course_name,
                status,
            )
            return log_id
