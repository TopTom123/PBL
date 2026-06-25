import sqlite3
import os

db_path = r"C:\Users\Asus\Downloads\文档\pbl - 副本\王硕Ai协同开发\data\knowledge_graph.db"
os.makedirs(os.path.dirname(db_path), exist_ok=True)

conn = sqlite3.connect(db_path)
conn.execute("DROP TABLE IF EXISTS nodes")
conn.execute("DROP TABLE IF EXISTS edges")
conn.execute("DROP TABLE IF EXISTS ai_generation_logs")

conn.execute('''
CREATE TABLE nodes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    node_type TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)''')

conn.execute('''
CREATE TABLE edges (
    id INTEGER PRIMARY KEY,
    source_node_id INTEGER,
    target_node_id INTEGER,
    relation_label TEXT DEFAULT "关联",
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)''')

conn.execute("INSERT INTO nodes (name, node_type) VALUES ('数据结构', '课程')")
conn.execute("INSERT INTO nodes (name, node_type) VALUES ('树结构', '知识点')")
conn.execute("INSERT INTO nodes (name, node_type) VALUES ('图结构', '知识点')")
conn.execute("INSERT INTO nodes (name, node_type) VALUES ('最短路径案例', '案例')")
conn.execute("INSERT INTO nodes (name, node_type) VALUES ('课堂测验', '活动')")

conn.execute("INSERT INTO edges (source_node_id, target_node_id, relation_label) VALUES (1, 2, '包含')")
conn.execute("INSERT INTO edges (source_node_id, target_node_id, relation_label) VALUES (1, 3, '包含')")
conn.execute("INSERT INTO edges (source_node_id, target_node_id, relation_label) VALUES (3, 4, '应用')")
conn.execute("INSERT INTO edges (source_node_id, target_node_id, relation_label) VALUES (3, 5, '考核')")

conn.commit()
conn.close()

print("Database reset with Chinese data!")
