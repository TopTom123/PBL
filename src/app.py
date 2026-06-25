from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate

from data.db import KnowledgeGraphRepository
from services.qwen_generator import QwenKnowledgePointGenerator
from visualization.graph import build_graph_html

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
LOG_DIR = PROJECT_ROOT / "logs"
GRAPH_HTML_PATH = OUTPUTS_DIR / "knowledge_graph.html"
DB_PATH_RECORD_FILE = DATA_DIR / ".db_path"


def _load_project_env() -> None:
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=env_file, override=False)
    except Exception:
        return


_load_project_env()


def _is_db_path_usable(db_path: Path, log_path: Path) -> bool:
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS __health_check(id INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT);"
        )
        conn.execute("INSERT INTO __health_check(v) VALUES('ok');")
        conn.execute("DELETE FROM __health_check WHERE v = 'ok';")
        conn.commit()
        conn.close()
        return True
    except (sqlite3.Error, OSError, PermissionError):
        return False


def _path_to_log(db_path: Path) -> Path:
    return db_path.parent / "app.log"


def _try_migrate_db(src: Path, dst: Path) -> bool:
    if not src.exists() or src.resolve() == dst.resolve():
        return False
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        src_conn = sqlite3.connect(src)
        dst_conn = sqlite3.connect(dst)
        src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()
        return True
    except (sqlite3.Error, OSError, PermissionError):
        return False


def _table_count(db_path: Path, table: str) -> int:
    if not db_path.exists():
        return -1
    try:
        conn = sqlite3.connect(db_path)
        count = int(conn.execute(f"SELECT COUNT(1) FROM {table}").fetchone()[0])
        conn.close()
        return count
    except sqlite3.Error:
        return -1


def resolve_runtime_paths() -> tuple[Path, Path]:
    env_db = os.getenv("KG_DB_PATH", "").strip()
    if env_db:
        db_path = Path(env_db).expanduser()
        log_path = _path_to_log(db_path)
        if _is_db_path_usable(db_path, log_path):
            return db_path, log_path

    primary_db = DATA_DIR / "knowledge_graph.db"
    primary_log = _path_to_log(primary_db)
    local_app_data = Path(os.getenv("LOCALAPPDATA", str(DATA_DIR)))
    fallback_local_db = local_app_data / "ai_collab_demo" / "knowledge_graph.db"
    fallback_temp_db = Path(os.getenv("TEMP", str(DATA_DIR))) / "ai_collab_demo" / "knowledge_graph.db"
    fallback_candidates = [fallback_local_db, fallback_temp_db]

    recorded_db: Path | None = None
    if DB_PATH_RECORD_FILE.exists():
        recorded = DB_PATH_RECORD_FILE.read_text(encoding="utf-8").strip()
        if recorded:
            recorded_db = Path(recorded).expanduser()

    if _is_db_path_usable(primary_db, primary_log):
        migrate_sources: list[Path] = []
        if recorded_db is not None:
            migrate_sources.append(recorded_db)
        migrate_sources.extend(fallback_candidates)

        primary_nodes = _table_count(primary_db, "nodes")
        primary_edges = _table_count(primary_db, "edges")
        for src in migrate_sources:
            if src.exists() and src != primary_db:
                src_nodes = _table_count(src, "nodes")
                src_edges = _table_count(src, "edges")
                if src_nodes > primary_nodes or src_edges > primary_edges:
                    if _try_migrate_db(src, primary_db):
                        primary_nodes = _table_count(primary_db, "nodes")
                        primary_edges = _table_count(primary_db, "edges")

        DB_PATH_RECORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        DB_PATH_RECORD_FILE.write_text(str(primary_db), encoding="utf-8")
        return primary_db, primary_log

    stable_candidates: list[Path] = []
    if recorded_db is not None:
        stable_candidates.append(recorded_db)
    stable_candidates.extend(fallback_candidates)

    for db_path in stable_candidates:
        log_path = _path_to_log(db_path)
        if _is_db_path_usable(db_path, log_path):
            DB_PATH_RECORD_FILE.parent.mkdir(parents=True, exist_ok=True)
            DB_PATH_RECORD_FILE.write_text(str(db_path), encoding="utf-8")
            return db_path, log_path

    raise RuntimeError("No usable SQLite path found. Please check directory permissions.")

DB_PATH, LOG_PATH = resolve_runtime_paths()

repo = KnowledgeGraphRepository(db_path=DB_PATH, log_path=LOG_PATH)
repo.initialize_schema()
repo.cleanup_orphan_edges()
repo.seed_demo_data()
qwen_generator = QwenKnowledgePointGenerator(
    model=os.getenv("LLM_MODEL") or os.getenv("QWEN_MODEL"),
    base_url=os.getenv("LLM_BASE_URL"),
    api_key=os.getenv("LLM_API_KEY"),
    max_points=int(os.getenv("QWEN_MAX_POINTS", "8")),
)

app = Dash(__name__, suppress_callback_exceptions=True)
app.title = "知识图谱教学 Demo · 王硕"

app.index_string = """<!DOCTYPE html>
<html lang=\"zh-CN\">
  <head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
    <link rel=\"preconnect\" href=\"https://fonts.googleapis.com\" />
    <link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin />
    <link href=\"https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+SC:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap\" rel=\"stylesheet\" />
    {%css%}
  </head>
  <body>
    {%app_entry%}
    <footer>{%config%}{%scripts%}{%renderer%}</footer>
    <script>
    // Listen for AI explain/example requests from the graph iframe
    window.addEventListener('message', function(event) {
      var data = event.data;
      if (!data || data.type !== 'kg-ai-request' || !data.course) return;
      // Find the hidden input and update its value to trigger the callback
      var input = document.getElementById('ai-explain-input');
      if (input) {
        var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
          window.HTMLInputElement.prototype, 'value'
        ).set;
        nativeInputValueSetter.call(input, JSON.stringify({
          action: data.action,
          course: data.course
        }));
        input.dispatchEvent(new Event('input', { bubbles: true }));
      }
    });
    </script>
  </body>
</html>"""


NODE_TYPE_TAG = {
    "课程": "tag tag-course",
    "知识点": "tag tag-knowledge",
    "案例": "tag tag-case",
    "活动": "tag tag-activity",
}


def type_tag(node_type: str) -> html.Span:
    cls = NODE_TYPE_TAG.get(node_type, "tag tag-default")
    return html.Span(node_type or "未知", className=cls)


NAV_ITEMS = [
    ("首页", "/", "🏠"),
    ("图谱查看", "/graph", "🕸"),
    ("节点管理", "/nodes", "🗂"),
]


def nav_link(label: str, href: str, icon: str, active: bool = False) -> dcc.Link:
    cls = "nav-link is-active" if active else "nav-link"
    return dcc.Link(
        [
            html.Span(icon, className="nav-icon"),
            html.Span(label, className="nav-link-label"),
        ],
        href=href,
        className=cls,
        id={"type": "nav-link", "href": href},
    )


def home_section() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("总览", className="stat-card-label"),
                            html.Div("0", className="stat-card-value", id="stat-nodes"),
                            html.Div("节点数", className="stat-card-foot"),
                        ],
                        className="stat-card brand",
                    ),
                    html.Div(
                        [
                            html.Div("关系", className="stat-card-label"),
                            html.Div("0", className="stat-card-value", id="stat-edges"),
                            html.Div("条数", className="stat-card-foot"),
                        ],
                        className="stat-card teal",
                    ),
                    html.Div(
                        [
                            html.Div("课程", className="stat-card-label"),
                            html.Div("0", className="stat-card-value", id="stat-courses"),
                            html.Div("门数", className="stat-card-foot"),
                        ],
                        className="stat-card violet",
                    ),
                    html.Div(
                        [
                            html.Div("知识点", className="stat-card-label"),
                            html.Div("0", className="stat-card-value", id="stat-knowledge"),
                            html.Div("个数", className="stat-card-foot"),
                        ],
                        className="stat-card amber",
                    ),
                ],
                className="stat-grid",
                style={"marginBottom": "20px"},
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("项目简介"),
                                    html.P(
                                        "面向课堂演示的知识图谱工具，体现 AI 协同开发工作流：提问、验证、整合。",
                                        className="card-desc",
                                    ),
                                ],
                                className="card-title-left",
                            ),
                        ],
                        className="card-title",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div("技术栈", className="feature-title"),
                                    html.Div("Python · Dash · Pyvis · SQLite", className="feature-desc"),
                                ],
                                className="feature-item",
                            ),
                            html.Div(
                                [
                                    html.Div("核心流程", className="feature-title"),
                                    html.Div("提问 → 验证 → 整合", className="feature-desc"),
                                ],
                                className="feature-item",
                            ),
                            html.Div(
                                [
                                    html.Div("主要功能", className="feature-title"),
                                    html.Div("节点管理、关系管理、样式切换、搜索高亮", className="feature-desc"),
                                ],
                                className="feature-item",
                            ),
                            html.Div(
                                [
                                    html.Div("AI 能力", className="feature-title"),
                                    html.Div("课程节点可自动生成并关联知识点", className="feature-desc"),
                                ],
                                className="feature-item",
                            ),
                        ],
                        className="feature-list",
                    ),
                    html.Div(
                        [
                            html.Div("演示建议顺序", className="feature-title", style={"marginBottom": "6px"}),
                            html.Div(
                                "① 节点管理  →  ② 关系管理  →  ③ 图谱查看（搜索 / 样式切换）",
                                className="feature-desc",
                            ),
                        ],
                        className="card-section-split",
                    ),
                    html.Div(
                        [
                            html.Span("数据库路径", className="stat-card-label", style={"letterSpacing": "0.04em"}),
                            html.Div(
                                str(DB_PATH),
                                style={
                                    "fontFamily": "var(--font-mono)",
                                    "fontSize": "12.5px",
                                    "color": "var(--text-muted)",
                                    "marginTop": "4px",
                                    "wordBreak": "break-all",
                                },
                            ),
                        ],
                        style={"marginTop": "18px"},
                    ),
                ],
                className="card",
            ),
        ],
    )


def graph_section() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("图谱查看"),
                                    html.P("可视化所有节点和关系，支持搜索与样式切换。", className="card-desc"),
                                ],
                                className="card-title-left",
                            ),
                        ],
                        className="card-title",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Label("图谱主题", className="field-label"),
                                    dcc.Dropdown(
                                        id="graph-theme",
                                        options=[
                                            {"label": "浅色", "value": "light"},
                                            {"label": "深色", "value": "dark"},
                                        ],
                                        value="light",
                                        clearable=False,
                                    ),
                                ],
                                className="field",
                                style={"minWidth": "180px"},
                            ),
                            html.Div(
                                [
                                    html.Label("节点形状", className="field-label"),
                                    dcc.Dropdown(
                                        id="node-shape",
                                        options=[
                                            {"label": "圆形", "value": "dot"},
                                            {"label": "方形", "value": "box"},
                                        ],
                                        value="dot",
                                        clearable=False,
                                    ),
                                ],
                                className="field",
                                style={"minWidth": "180px"},
                            ),
                            html.Div(
                                [
                                    html.Label("默认展示深度", className="field-label"),
                                    dcc.Dropdown(
                                        id="default-depth",
                                        options=[
                                            {"label": "仅课程（深度 0）", "value": 0},
                                            {"label": "一级知识点（深度 1）", "value": 1},
                                            {"label": "二级知识点（深度 2）", "value": 2},
                                            {"label": "三级知识点（深度 3）", "value": 3},
                                            {"label": "全部展开", "value": 99},
                                        ],
                                        value=2,
                                        clearable=False,
                                    ),
                                ],
                                className="field",
                                style={"minWidth": "200px"},
                            ),
                            html.Div(
                                [
                                    html.Label("关键词搜索", className="field-label"),
                                    dcc.Input(
                                        id="search-keyword",
                                        type="text",
                                        debounce=True,
                                        placeholder="输入节点关键词（支持中文）",
                                        className="input",
                                    ),
                                ],
                                className="field grow",
                            ),
                        ],
                        className="toolbar",
                    ),
                    html.Div(id="graph-match-summary", className="graph-summary"),
                    html.Div(id="graph-match-list", className="graph-match-list"),
                    html.Iframe(id="graph-iframe", className="graph-frame"),
                    html.Div(
                        [
                            html.Span([html.Span(className="legend-dot", style={"background": "#4f46e5", "width": "14px", "height": "14px"}), "课程"], className="legend-item"),
                            html.Span([html.Span(className="legend-dot", style={"background": "#0d9488", "width": "12px", "height": "12px"}), "一级知识点"], className="legend-item"),
                            html.Span([html.Span(className="legend-dot", style={"background": "#f59e0b", "width": "10px", "height": "10px"}), "二级知识点"], className="legend-item"),
                            html.Span([html.Span(className="legend-dot", style={"background": "#22d3ee", "width": "8px", "height": "8px"}), "三级知识点"], className="legend-item"),
                            html.Span([html.Span(className="legend-dot", style={"background": "#a855f7"}), "案例"], className="legend-item"),
                            html.Span([html.Span(className="legend-dot", style={"background": "#ef4444"}), "活动"], className="legend-item"),
                        ],
                        className="legend",
                    ),
                ],
                className="card",
            ),
        ],
        id="section-graph",
    )


def node_section() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("节点管理"),
                                    html.P("添加或删除节点，课程节点可一键调用 AI 自动生成知识点。", className="card-desc"),
                                ],
                                className="card-title-left",
                            ),
                        ],
                        className="card-title",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Label("节点名称", className="field-label"),
                                    dcc.Input(
                                        id="node-name-input",
                                        type="text",
                                        placeholder="例如：排序算法",
                                        className="input",
                                    ),
                                ],
                                className="field grow",
                                style={"minWidth": "260px"},
                            ),
                            html.Div(
                                [
                                    html.Label("节点类型", className="field-label"),
                                    dcc.Dropdown(
                                        id="node-type-input",
                                        options=[
                                            {"label": "课程", "value": "课程"},
                                            {"label": "知识点", "value": "知识点"},
                                            {"label": "案例", "value": "案例"},
                                            {"label": "活动", "value": "活动"},
                                        ],
                                        value="知识点",
                                        clearable=False,
                                    ),
                                ],
                                className="field",
                                style={"minWidth": "180px"},
                            ),
                            html.Div(
                                html.Button("添加节点", id="add-node-btn", n_clicks=0, className="btn btn-primary"),
                                className="field",
                                style={"flex": "0 0 auto"},
                            ),
                        ],
                        className="field-row",
                        style={"marginBottom": "12px"},
                    ),
                    html.Div(
                        [
                            dcc.Checklist(
                                id="course-auto-generate",
                                options=[{"label": "课程节点启用 AI 自动生成知识点", "value": "enabled"}],
                                value=["enabled"],
                                className="dash-checklist",
                                inputStyle={"marginRight": "6px"},
                            ),
                            html.Span(
                                "需先配置 LLM_API_KEY；未配置时会使用本地兜底知识点。",
                                style={
                                    "color": "var(--text-soft)",
                                    "fontSize": "12px",
                                    "marginLeft": "10px",
                                },
                            ),
                        ],
                        style={"display": "flex", "alignItems": "center", "marginBottom": "14px", "flexWrap": "wrap", "gap": "8px"},
                    ),
                    html.Div(id="add-node-msg", className="message message-empty"),
                    html.Div(id="node-table-container", style={"marginTop": "14px"}),
                ],
                className="card",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("关系管理"),
                                    html.P("选择源节点和目标节点，添加两者之间的有向关系。", className="card-desc"),
                                ],
                                className="card-title-left",
                            ),
                        ],
                        className="card-title",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Label("源节点", className="field-label"),
                                    dcc.Dropdown(
                                        id="edge-source-node",
                                        options=[],
                                        placeholder="选择源节点",
                                    ),
                                ],
                                className="field grow",
                                style={"minWidth": "240px"},
                            ),
                            html.Div(
                                [
                                    html.Label("目标节点", className="field-label"),
                                    dcc.Dropdown(
                                        id="edge-target-node",
                                        options=[],
                                        placeholder="选择目标节点",
                                    ),
                                ],
                                className="field grow",
                                style={"minWidth": "240px"},
                            ),
                            html.Div(
                                [
                                    html.Label("关系标签", className="field-label"),
                                    dcc.Input(
                                        id="edge-label-input",
                                        type="text",
                                        value="关联",
                                        placeholder="例如：包含 / 前置",
                                        className="input",
                                    ),
                                ],
                                className="field",
                                style={"minWidth": "200px"},
                            ),
                            html.Div(
                                html.Button("添加关系", id="add-edge-btn", n_clicks=0, className="btn btn-teal"),
                                className="field",
                                style={"flex": "0 0 auto"},
                            ),
                        ],
                        className="field-row",
                        style={"marginBottom": "12px"},
                    ),
                    html.Div(id="edge-msg", className="message message-empty"),
                    html.Div(id="edge-table-container", style={"marginTop": "14px"}),
                ],
                className="card",
            ),
        ],
        id="section-node",
    )

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        dcc.Store(id="data-version", data=0),
        dcc.Input(id="ai-explain-input", type="text", value="", style={"display": "none"}),
        html.Div(
            [
                html.Aside(
                    [
                        html.Div(
                            [
                                html.Div("KG", className="sidebar-brand-logo"),
                                html.Div(
                                    [
                                        html.Div("知识图谱", className="title"),
                                        html.Div("AI 协同开发 Demo", className="subtitle"),
                                    ],
                                    className="sidebar-brand-text",
                                ),
                            ],
                            className="sidebar-brand",
                        ),
                        html.Div(
                            [
                                html.Div("导航", className="sidebar-section-label"),
                                html.Nav(id="nav-container", className="nav"),
                            ],
                        ),
                        html.Div(
                            [
                                html.Strong("提示"),
                                "先新增节点，再新增关系，最后在图谱页面搜索、切换样式查看效果。",
                            ],
                            className="sidebar-footer",
                        ),
                    ],
                    className="sidebar",
                ),
                html.Main(
                    [
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.Div("知识图谱教学 Demo", className="page-header-title"),
                                        html.Div(id="page-subtitle", className="page-header-subtitle"),
                                    ],
                                ),
                                html.Div(
                                    [
                                        html.Span("王硕 · AI 协同开发", className="tag tag-default"),
                                    ],
                                    className="page-header-meta",
                                ),
                            ],
                            className="page-header",
                        ),
                        html.Div(id="section-home", children=[home_section()]),
                        html.Div(id="section-graph-wrapper", children=[graph_section()]),
                        html.Div(id="section-node-wrapper", children=[node_section()]),
                    ],
                    className="content",
                ),
            ],
            className="app-shell",
        ),
    ],
)



PAGE_SUBTITLES = {
    "/": "查看项目概览与实时统计",
    "/graph": "在交互式图谱中探索节点与关系",
    "/nodes": "管理节点与关系，支持 AI 自动生成知识点",
}


@app.callback(
    Output("section-home", "style"),
    Output("section-graph-wrapper", "style"),
    Output("section-node-wrapper", "style"),
    Output("nav-container", "children"),
    Output("page-subtitle", "children"),
    Input("url", "pathname"),
)
def toggle_sections(pathname: str) -> tuple[dict, dict, dict, list, str]:
    path = pathname or "/"
    if path not in {"/", "/graph", "/nodes"}:
        path = "/"

    home_style = {"display": "block"} if path == "/" else {"display": "none"}
    graph_style = {"display": "block"} if path == "/graph" else {"display": "none"}
    node_style = {"display": "block"} if path == "/nodes" else {"display": "none"}

    nav_children = [
        nav_link(label, href, icon, active=(path == href))
        for (label, href, icon) in NAV_ITEMS
    ]
    subtitle = PAGE_SUBTITLES.get(path, "")

    return home_style, graph_style, node_style, nav_children, subtitle


@app.callback(
    Output("stat-nodes", "children"),
    Output("stat-edges", "children"),
    Output("stat-courses", "children"),
    Output("stat-knowledge", "children"),
    Input("data-version", "data"),
)
def update_home_stats(data_version: int) -> tuple[str, str, str, str]:
    _ = data_version
    nodes = repo.list_nodes()
    edges = repo.list_edges()
    course_count = sum(1 for n in nodes if n.get("node_type") == "课程")
    knowledge_count = sum(1 for n in nodes if n.get("node_type") == "知识点")
    return str(len(nodes)), str(len(edges)), str(course_count), str(knowledge_count)


@app.callback(
    Output("add-node-msg", "children"),
    Output("add-node-msg", "className"),
    Output("data-version", "data"),
    Input("add-node-btn", "n_clicks"),
    Input({"type": "delete-node-btn", "index": ALL}, "n_clicks"),
    State("node-name-input", "value"),
    State("node-type-input", "value"),
    State("course-auto-generate", "value"),
    State("data-version", "data"),
    prevent_initial_call=True,
)
def add_or_delete_node(
    add_clicks: int,
    delete_clicks: list[int],
    node_name: str | None,
    node_type: str | None,
    auto_generate_flags: list[str] | None,
    data_version: int,
) -> tuple[str, str, int]:
    _ = add_clicks, delete_clicks
    triggered = ctx.triggered_id
    next_version = int(data_version) + 1
    empty_cls = "message message-empty"

    if isinstance(triggered, dict) and triggered.get("type") == "delete-node-btn":
        clicked_value = ctx.triggered[0].get("value") if ctx.triggered else None
        if not isinstance(clicked_value, (int, float)) or clicked_value <= 0:
            return "", empty_cls, int(data_version)
        node_id = int(triggered["index"])
        deleted = repo.delete_node(node_id)
        if deleted:
            return f"节点 #{node_id} 已删除，关联关系已自动清理。", "message message-success", next_version
        return f"未找到节点 #{node_id}，可能已被删除。", "message message-error", int(data_version)

    if not isinstance(add_clicks, (int, float)) or add_clicks <= 0:
        return "", empty_cls, int(data_version)

    try:
        new_id = repo.add_node(name=node_name or "", node_type=node_type or "")
    except ValueError as exc:
        return str(exc), "message message-error", int(data_version)

    current_name = (node_name or "").strip()
    current_type = (node_type or "").strip()
    should_auto_generate = (
        current_type == "课程" and isinstance(auto_generate_flags, list) and "enabled" in auto_generate_flags
    )
    if not should_auto_generate:
        return f"节点添加成功，ID=#{new_id}。", "message message-success", next_version

    ai_result = qwen_generator.generate(course_name=current_name)
    filtered_points: list[str] = []
    for point in ai_result.points:
        clean = point.strip()
        if not clean:
            continue
        if clean == current_name:
            continue
        filtered_points.append(clean)

    created_nodes = 0
    reused_nodes = 0
    created_edges = 0
    reused_edges = 0
    linked_points: list[str] = []
    for point in filtered_points:
        point_id, node_created = repo.add_node_if_not_exists(point, "知识点")
        if node_created:
            created_nodes += 1
        else:
            reused_nodes += 1

        _, edge_created = repo.add_edge_if_not_exists(
            source_node_id=new_id,
            target_node_id=point_id,
            relation_label="包含",
        )
        if edge_created:
            created_edges += 1
        else:
            reused_edges += 1
        linked_points.append(point)

    repo.save_ai_generation_log(
        course_name=current_name,
        prompt_text=ai_result.prompt,
        raw_response=ai_result.raw_response,
        generated_points=linked_points,
        status="success" if ai_result.success else "fallback",
        error_message=ai_result.error_message,
    )

    reason = (
        ""
        if ai_result.success
        else f"（AI 不可用或解析失败，已使用兜底知识点。原因：{ai_result.error_message}）"
    )
    message = (
        f"课程节点添加成功，ID=#{new_id}。"
        f"已自动生成并关联知识点 {len(linked_points)} 个：{', '.join(linked_points)}。"
        f"新增节点 {created_nodes} 个、复用节点 {reused_nodes} 个，"
        f"新增关系 {created_edges} 条、复用关系 {reused_edges} 条。{reason}"
    )
    cls = "message message-success" if ai_result.success else "message message-info"
    return message, cls, next_version


@app.callback(
    Output("add-node-msg", "children", allow_duplicate=True),
    Output("add-node-msg", "className", allow_duplicate=True),
    Output("data-version", "data", allow_duplicate=True),
    Input({"type": "expand-course-btn", "index": ALL}, "n_clicks"),
    State("data-version", "data"),
    prevent_initial_call=True,
)
def expand_course_tree(
    _expand_clicks: list[int],
    data_version: int,
) -> tuple[str, str, int]:
    """Regenerate the full knowledge tree for a course via AI.

    1. Prune existing descendants (knowledge points / cases / activities
       exclusively under this course).
    2. Ask the LLM for a hierarchical tree (depth up to 3).
    3. Persist the tree and bump data-version so the graph / table refresh.
    """
    triggered = ctx.triggered_id
    empty_cls = "message message-empty"
    if not isinstance(triggered, dict) or triggered.get("type") != "expand-course-btn":
        return "", empty_cls, int(data_version)

    clicked_value = ctx.triggered[0].get("value") if ctx.triggered else None
    if not isinstance(clicked_value, (int, float)) or clicked_value <= 0:
        return "", empty_cls, int(data_version)

    course_id = int(triggered["index"])
    course = repo.get_node(course_id)
    if not course or str(course.get("node_type")) != "课程":
        return (
            f"节点 #{course_id} 不是课程，无法扩充。",
            "message message-error",
            int(data_version),
        )

    course_name = str(course["name"])
    pruned_nodes, pruned_edges = repo.prune_subtree(course_id)

    tree_result = qwen_generator.generate_tree(course_name=course_name)
    stats = repo.save_tree(root_id=course_id, children=tree_result.tree)

    # Flatten for the AI log (same format as the simple generator path)
    flat: list[str] = []

    def walk(items):
        for item in items or []:
            flat.append(getattr(item, "name", ""))
            walk(getattr(item, "children", None))

    walk(tree_result.tree)

    repo.save_ai_generation_log(
        course_name=course_name,
        prompt_text=tree_result.prompt,
        raw_response=tree_result.raw_response,
        generated_points=flat,
        status="success" if tree_result.success else "fallback",
        error_message=tree_result.error_message,
    )

    reason = (
        ""
        if tree_result.success
        else f"（AI 不可用或解析失败，已使用兜底知识树。原因：{tree_result.error_message}）"
    )
    message = (
        f"已为课程「{course_name}」重建知识树。"
        f"清理旧节点 {pruned_nodes} 个 / 旧关系 {pruned_edges} 条；"
        f"新增节点 {stats['nodes_added']} 个、复用节点 {stats['nodes_reused']} 个，"
        f"新增关系 {stats['edges_added']} 条。{reason}"
    )
    cls = "message message-success" if tree_result.success else "message message-info"
    return message, cls, int(data_version) + 1


@app.callback(
    Output("edge-msg", "children"),
    Output("edge-msg", "className"),
    Output("data-version", "data", allow_duplicate=True),
    Input("add-edge-btn", "n_clicks"),
    Input({"type": "delete-edge-btn", "index": ALL}, "n_clicks"),
    State("edge-source-node", "value"),
    State("edge-target-node", "value"),
    State("edge-label-input", "value"),
    State("data-version", "data"),
    prevent_initial_call=True,
)
def add_or_delete_edge(
    add_clicks: int,
    delete_clicks: list[int],
    source_node_id: int | None,
    target_node_id: int | None,
    relation_label: str | None,
    data_version: int,
) -> tuple[str, str, int]:
    _ = add_clicks, delete_clicks
    triggered = ctx.triggered_id
    next_version = int(data_version) + 1
    empty_cls = "message message-empty"

    if isinstance(triggered, dict) and triggered.get("type") == "delete-edge-btn":
        clicked_value = ctx.triggered[0].get("value") if ctx.triggered else None
        if not isinstance(clicked_value, (int, float)) or clicked_value <= 0:
            return "", empty_cls, int(data_version)
        edge_id = int(triggered["index"])
        deleted = repo.delete_edge(edge_id)
        if deleted:
            return f"关系 #{edge_id} 已删除。", "message message-success", next_version
        return f"未找到关系 #{edge_id}。", "message message-error", int(data_version)

    if not isinstance(add_clicks, (int, float)) or add_clicks <= 0:
        return "", empty_cls, int(data_version)

    if source_node_id is None or target_node_id is None:
        return "请先选择源节点和目标节点。", "message message-error", int(data_version)

    try:
        edge_id = repo.add_edge(
            source_node_id=int(source_node_id),
            target_node_id=int(target_node_id),
            relation_label=relation_label or "关联",
        )
        return f"关系添加成功，ID=#{edge_id}。", "message message-success", next_version
    except ValueError as exc:
        return str(exc), "message message-error", int(data_version)


@app.callback(
    Output("edge-source-node", "options"),
    Output("edge-target-node", "options"),
    Output("edge-source-node", "value"),
    Output("edge-target-node", "value"),
    Input("data-version", "data"),
)
def update_edge_node_options(data_version: int) -> tuple[list[dict], list[dict], int | None, int | None]:
    _ = data_version
    nodes = repo.list_nodes()
    options = [
        {
            "label": f"#{node['id']} · {node['name']} ({node['node_type']})",
            "value": int(node["id"]),
        }
        for node in nodes
    ]
    if len(options) >= 2:
        return options, options, options[0]["value"], options[1]["value"]
    if len(options) == 1:
        return options, options, options[0]["value"], options[0]["value"]
    return [], [], None, None


@app.callback(
    Output("node-table-container", "children"),
    Input("data-version", "data"),
)
def render_node_table(data_version: int) -> html.Div:
    _ = data_version
    nodes = repo.list_nodes()
    if not nodes:
        return html.Div(
            [
                html.Div("📭", className="empty-state-emoji"),
                "暂无节点数据，在上方添加第一个节点吧",
            ],
            className="empty-state",
        )

    header = html.Thead(
        html.Tr(
            [
                html.Th("ID", style={"width": "7%"}),
                html.Th("名称", style={"width": "26%"}),
                html.Th("类型", style={"width": "12%"}),
                html.Th("邻居", style={"width": "8%"}),
                html.Th("创建时间", style={"width": "20%"}),
                html.Th("操作", style={"width": "27%", "textAlign": "right"}),
            ]
        )
    )

    rows = []
    for node in nodes:
        neighbors = repo.get_neighbor_nodes(int(node["id"]))
        node_id_int = int(node["id"])
        is_course = str(node["node_type"]) == "课程"
        action_buttons: list = []
        if is_course:
            action_buttons.append(
                html.Button(
                    "AI 扩充知识树",
                    id={"type": "expand-course-btn", "index": node_id_int},
                    n_clicks=0,
                    className="btn-teal btn-sm",
                    title="调用 AI 重建这门课程下的完整知识树（会清空现有的下属节点）",
                )
            )
        action_buttons.append(
            html.Button(
                "删除",
                id={"type": "delete-node-btn", "index": node_id_int},
                n_clicks=0,
                className="btn-danger-soft btn-sm",
            )
        )
        rows.append(
            html.Tr(
                [
                    html.Td(f"#{node['id']}", className="cell-id"),
                    html.Td(node["name"], style={"fontWeight": 600}),
                    html.Td(type_tag(node["node_type"])),
                    html.Td(str(len(neighbors))),
                    html.Td(node["created_at"], className="cell-time"),
                    html.Td(
                        html.Div(action_buttons, className="row-actions"),
                        style={"textAlign": "right"},
                    ),
                ],
            )
        )

    return html.Div(
        [
            html.Div(
                [
                    html.Span(
                        [
                            html.Span(f"{len(nodes)}", className="count"),
                            " 个节点",
                        ]
                    ),
                    html.Span("点击行末删除按钮可移除节点及其关系", className="card-desc"),
                ],
                className="table-meta",
            ),
            html.Div(
                html.Table([header, html.Tbody(rows)], className="data-table"),
                className="data-table-wrap",
            ),
        ]
    )


@app.callback(
    Output("edge-table-container", "children"),
    Input("data-version", "data"),
)
def render_edge_table(data_version: int) -> html.Div:
    _ = data_version
    edges = repo.list_edges_with_names()
    if not edges:
        return html.Div(
            [
                html.Div("🔗", className="empty-state-emoji"),
                "暂无关系数据，先添加两个节点再创建关系",
            ],
            className="empty-state",
        )

    header = html.Thead(
        html.Tr(
            [
                html.Th("ID", style={"width": "8%"}),
                html.Th("源节点", style={"width": "26%"}),
                html.Th("关系", style={"width": "14%"}),
                html.Th("目标节点", style={"width": "26%"}),
                html.Th("创建时间", style={"width": "14%"}),
                html.Th("操作", style={"width": "12%", "textAlign": "right"}),
            ]
        )
    )

    rows = []
    for edge in edges:
        rows.append(
            html.Tr(
                [
                    html.Td(f"#{edge['id']}", className="cell-id"),
                    html.Td(
                        [
                            html.Span(f"#{edge['source_node_id']}", className="cell-id"),
                            html.Span(" "),
                            html.Span(edge["source_name"], style={"fontWeight": 600}),
                        ]
                    ),
                    html.Td(
                        html.Span(edge["relation_label"], className="tag tag-default"),
                    ),
                    html.Td(
                        [
                            html.Span(f"#{edge['target_node_id']}", className="cell-id"),
                            html.Span(" "),
                            html.Span(edge["target_name"], style={"fontWeight": 600}),
                        ]
                    ),
                    html.Td(edge["created_at"], className="cell-time"),
                    html.Td(
                        html.Button(
                            "删除",
                            id={"type": "delete-edge-btn", "index": int(edge["id"])},
                            n_clicks=0,
                            className="btn-danger-soft",
                        ),
                        style={"textAlign": "right"},
                    ),
                ],
            )
        )

    return html.Div(
        [
            html.Div(
                [
                    html.Span(
                        [
                            html.Span(f"{len(edges)}", className="count"),
                            " 条关系",
                        ]
                    ),
                ],
                className="table-meta",
            ),
            html.Div(
                html.Table([header, html.Tbody(rows)], className="data-table"),
                className="data-table-wrap",
            ),
        ]
    )


@app.callback(
    Output("graph-iframe", "srcDoc", allow_duplicate=True),
    Output("graph-match-summary", "children"),
    Output("graph-match-list", "children"),
    Input("data-version", "data"),
    Input("search-keyword", "value"),
    Input("graph-theme", "value"),
    Input("node-shape", "value"),
    Input("default-depth", "value"),
    prevent_initial_call="initial_duplicate",
)
def render_graph(
    data_version: int,
    keyword: str | None,
    theme: str | None,
    node_shape: str | None,
    default_depth: int | None,
):
    _ = data_version
    nodes = repo.list_nodes()
    edges = repo.list_edges()
    depths = repo.compute_depths()

    if not nodes:
        empty_html = (
            "<html><body style=\"font-family: 'Inter', 'Noto Sans SC', sans-serif; "
            "display:flex; align-items:center; justify-content:center; height:100vh; color:#8a92a6;\">"
            "<div style=\"text-align:center\"><div style=\"font-size:40px\">🕸</div>"
            "<div style=\"margin-top:8px; font-size:14px\">暂无图谱数据，请先添加节点</div></div></body></html>"
        )
        return empty_html, "暂无图谱数据", html.Div()

    keyword = (keyword or "").strip()
    matched = repo.search_nodes(keyword) if keyword else nodes
    highlight_ids = {int(item["id"]) for item in matched} if keyword else set()

    try:
        initial_depth = int(default_depth) if default_depth is not None else 2
    except (TypeError, ValueError):
        initial_depth = 2

    graph_html, _saved_path = build_graph_html(
        nodes=nodes,
        edges=edges,
        output_html_path=GRAPH_HTML_PATH,
        highlight_ids=highlight_ids,
        theme=theme or "light",
        node_shape=node_shape or "dot",
        node_depths=depths,
        initial_depth=initial_depth,
    )

    if keyword:
        summary = html.Span(
            [
                "共 ",
                html.Span(f"{len(nodes)}", className="highlight"),
                " 个节点、",
                html.Span(f"{len(edges)}", className="highlight"),
                " 条关系；关键词 ",
                html.Span(f"“{keyword}”", className="highlight"),
                " 匹配 ",
                html.Span(f"{len(matched)}", className="highlight"),
                " 个节点。",
            ]
        )
        match_list = [
            html.Span(
                f"#{item['id']} · {item['name']}",
                className="graph-match-chip",
                title=item["node_type"],
            )
            for item in matched
        ]
    else:
        summary = html.Span(
            [
                "共 ",
                html.Span(f"{len(nodes)}", className="highlight"),
                " 个节点、",
                html.Span(f"{len(edges)}", className="highlight"),
                " 条关系，显示全部数据。",
            ]
        )
        match_list = html.Div("输入关键词可高亮匹配节点", className="card-desc")

    return graph_html, summary, match_list


@app.callback(
    Output("graph-iframe", "srcDoc", allow_duplicate=True),
    Input("ai-explain-input", "value"),
    State("search-keyword", "value"),
    State("graph-theme", "value"),
    State("node-shape", "value"),
    State("default-depth", "value"),
    State("data-version", "data"),
    prevent_initial_call=True,
)
def update_explain_panel(
    input_json: str | None,
    keyword: str | None,
    theme: str | None,
    node_shape: str | None,
    default_depth: int | None,
    _data_version: int,
):
    # Parse the request
    action = None
    course_name = None
    if input_json:
        try:
            data = json.loads(input_json)
            action = data.get("action")
            course_name = data.get("course")
        except (json.JSONDecodeError, TypeError):
            pass

    if not action or not course_name:
        raise PreventUpdate

    # Generate graph HTML (same logic as render_graph)
    nodes = repo.list_nodes()
    edges = repo.list_edges()
    depths = repo.compute_depths()
    keyword = (keyword or "").strip()
    matched = repo.search_nodes(keyword) if keyword else nodes
    highlight_ids = {int(item["id"]) for item in matched} if keyword else set()
    try:
        initial_depth = int(default_depth) if default_depth is not None else 2
    except (TypeError, ValueError):
        initial_depth = 2

    graph_html, _ = build_graph_html(
        nodes=nodes, edges=edges, output_html_path=GRAPH_HTML_PATH,
        highlight_ids=highlight_ids, theme=theme or "light",
        node_shape=node_shape or "dot", node_depths=depths,
        initial_depth=initial_depth,
    )

    # Generate AI content
    if action == "explain":
        result = qwen_generator.generate_explanation(course_name)
        explanation_html = _simple_md_to_html(result.content)
        example_html = "<p style='color:#94a3b8;'>点击「AI 例题」按钮生成</p>"
    elif action == "example":
        explain_result = qwen_generator.generate_explanation(course_name)
        explanation_html = _simple_md_to_html(explain_result.content)
        result = qwen_generator.generate_example(course_name)
        example_html = _simple_md_to_html(result.content)
    else:
        raise PreventUpdate

    title = escape_html(course_name)

    # Inject AI content directly into the overlay elements and show it.
    # This is far more reliable than the postMessage approach which breaks
    # when the HTML content contains special characters.
    graph_html = graph_html.replace(
        '<div class="kg-ai-title" id="kg-ai-title"></div>',
        f'<div class="kg-ai-title" id="kg-ai-title">{title}</div>',
    )
    graph_html = graph_html.replace(
        '<div class="kg-ai-content" id="kg-ai-explanation"></div>',
        f'<div class="kg-ai-content" id="kg-ai-explanation">{explanation_html}</div>',
    )
    graph_html = graph_html.replace(
        '<div class="kg-ai-content" id="kg-ai-example"></div>',
        f'<div class="kg-ai-content" id="kg-ai-example">{example_html}</div>',
    )
    # Activate the overlay so it shows immediately on load
    graph_html = graph_html.replace(
        '<div class="kg-ai-overlay" id="kg-ai-overlay">',
        '<div class="kg-ai-overlay is-active" id="kg-ai-overlay">',
    )
    # Trigger KaTeX rendering after the overlay content is in the DOM
    katex_trigger = (
        '<script>document.addEventListener("DOMContentLoaded",function(){'
        'if(typeof renderMathInElement==="function"){try{renderMathInElement('
        'document.getElementById("kg-ai-overlay"),{delimiters:['
        '{left:"$$",right:"$$",display:true},'
        '{left:"$",right:"$",display:false}'
        ']});}catch(e){}}});</script>'
    )
    if "</body>" in graph_html:
        graph_html = graph_html.replace("</body>", katex_trigger + "</body>", 1)

    return graph_html,


def escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _simple_md_to_html(text: str) -> str:
    """Very lightweight Markdown → HTML converter for AI-generated content.

    Handles: headings, bold, inline code, code blocks, unordered lists,
    ordered lists, horizontal rules, and plain paragraphs.  Not meant to
    be a full Markdown parser — just enough for LLM output formatting.
    """
    import re
    lines = (text or "").split("\n")
    html_parts: list[str] = []
    in_code = False
    code_buf: list[str] = []
    in_list = False
    list_tag = "ul"

    for line in lines:
        # Code block toggle
        if line.strip().startswith("```"):
            if in_code:
                html_parts.append(
                    "<pre><code>" + escape_html("\n".join(code_buf)) + "</code></pre>"
                )
                code_buf = []
                in_code = False
            else:
                if in_list:
                    html_parts.append(f"</{list_tag}>")
                    in_list = False
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue

        stripped = line.strip()

        # Horizontal rule
        if re.match(r"^-{3,}$|^\*{3,}$|^_{3,}$", stripped):
            if in_list:
                html_parts.append(f"</{list_tag}>")
                in_list = False
            html_parts.append("<hr/>")
            continue

        # Heading
        m = re.match(r"^(#{1,6})\s+(.*)", stripped)
        if m:
            if in_list:
                html_parts.append(f"</{list_tag}>")
                in_list = False
            level = len(m.group(1))
            html_parts.append(f"<h{level}>{_inline_md(m.group(2))}</h{level}>")
            continue

        # Blockquote
        if stripped.startswith("> ") or stripped == ">":
            if in_list:
                html_parts.append(f"</{list_tag}>")
                in_list = False
            content = stripped[2:].strip() if stripped.startswith("> ") else ""
            html_parts.append(f"<blockquote>{_inline_md(content)}</blockquote>")
            continue

        # Unordered list item
        m = re.match(r"^[-*+]\s+(.*)", stripped)
        if m:
            if not in_list:
                html_parts.append("<ul>")
                in_list = True
                list_tag = "ul"
            html_parts.append(f"<li>{_inline_md(m.group(1))}</li>")
            continue

        # Ordered list item
        m = re.match(r"^\d+[.)]\s+(.*)", stripped)
        if m:
            if not in_list or list_tag != "ol":
                if in_list:
                    html_parts.append(f"</{list_tag}>")
                html_parts.append("<ol>")
                in_list = True
                list_tag = "ol"
            html_parts.append(f"<li>{_inline_md(m.group(1))}</li>")
            continue

        # Close list if we hit a non-list line
        if in_list:
            html_parts.append(f"</{list_tag}>")
            in_list = False

        # Empty line → paragraph break
        if not stripped:
            html_parts.append("")
            continue

        # Normal paragraph
        html_parts.append(f"<p>{_inline_md(stripped)}</p>")

    if in_list:
        html_parts.append(f"</{list_tag}>")
    if in_code and code_buf:
        html_parts.append(
            "<pre><code>" + escape_html("\n".join(code_buf)) + "</code></pre>"
        )

    return "\n".join(html_parts)


def _inline_md(text: str) -> str:
    """Convert inline Markdown (bold, inline code) to HTML."""
    import re
    text = escape_html(text)
    # Bold **text**
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # Inline code `text`
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


if __name__ == "__main__":
    run_port = int(os.getenv("PORT", "8051"))
    app.run(host="127.0.0.1", port=run_port, debug=False)
