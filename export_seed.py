"""Export the current DB state into data/seeds/demo_graph.json.

This lets a fresh clone reproduce the 248-node demo graph without having
to hand-click through the AI expand flow. Run it whenever the demo
dataset in the DB changes and you want the new state to be the canonical
seed.
"""
import sys, json, io, sqlite3
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
PROJECT = Path(__file__).resolve().parent
DB = PROJECT / 'data' / 'knowledge_graph.db'
OUT = PROJECT / 'data' / 'seeds' / 'demo_graph.json'
OUT.parent.mkdir(parents=True, exist_ok=True)

if not DB.exists():
    sys.stderr.write(f'[export_seed] DB not found: {DB}\n')
    sys.exit(1)

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

nodes = [
    {'name': r['name'], 'node_type': r['node_type']}
    for r in conn.execute(
        'SELECT name, node_type FROM nodes ORDER BY id'
    ).fetchall()
]

# Resolve edges to NAMES (not ids) so imports are robust against id churn.
edges_rows = conn.execute(
    '''SELECT s.name AS source, t.name AS target, e.relation_label AS label
         FROM edges e
         JOIN nodes s ON s.id = e.source_node_id
         JOIN nodes t ON t.id = e.target_node_id
         ORDER BY e.id'''
).fetchall()
edges = [
    {'source': r['source'], 'target': r['target'], 'label': r['label']}
    for r in edges_rows
]
conn.close()

payload = {
    'version': 1,
    'description': 'Seed data for the AI co-development knowledge graph demo.',
    'node_count': len(nodes),
    'edge_count': len(edges),
    'nodes': nodes,
    'edges': edges,
}

OUT.write_text(
    json.dumps(payload, ensure_ascii=False, indent=2),
    encoding='utf-8',
)
print(f'Exported {len(nodes)} nodes / {len(edges)} edges -> {OUT}')
print(f'Size: {OUT.stat().st_size:,} bytes')
