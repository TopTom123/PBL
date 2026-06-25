from __future__ import annotations

import json
from pathlib import Path

from pyvis.network import Network


# Brand-aligned palette — keep in sync with assets/style.css :root tokens.
NODE_COLOR_MAP = {
    "课程":   {"bg": "#6366f1", "border": "#4f46e5"},   # brand indigo
    "知识点": {"bg": "#14b8a6", "border": "#0d9488"},   # teal (default — depth-specific overrides below)
    "案例":   {"bg": "#a855f7", "border": "#7e22ce"},   # purple — doesn't clash with depth ramp
    "活动":   {"bg": "#ef4444", "border": "#b91c1c"},   # red — doesn't clash with depth ramp
}
DEFAULT_COLOR = {"bg": "#94a3b8", "border": "#64748b"}
HIGHLIGHT_BORDER = "#e11d48"  # rose — stands out on both themes

# Depth-based palette for 知识点 nodes. Previously this was a single-hue
# teal ramp (0d9488 / 14b8a6 / 5eead4) but because all three colors sit
# on the same hue at similar saturation, they visually blend into "青绿
# 一片". We now switch HUE between levels so L1 / L2 / L3 read instantly:
#
#   depth 1  = L1 knowledge point (direct child of course)  →  深青绿
#   depth 2  = L2 knowledge point                           →  琥珀橙（换色相）
#   depth 3  = L3 knowledge point (leaves, hidden default)  →  亮青
#   depth 4+ = extra-deep fallback                          →  蓝
#
# 案例/活动 nodes keep their own type color (purple / red) regardless of
# depth — they are attachments to a KP rather than part of the taxonomy.
KP_DEPTH_PALETTE_LIGHT = {
    1: {"bg": "#0d9488", "border": "#115e59"},   # deep teal
    2: {"bg": "#f59e0b", "border": "#b45309"},   # amber (hue shift!)
    3: {"bg": "#22d3ee", "border": "#0891b2"},   # bright cyan (another hue shift)
    4: {"bg": "#60a5fa", "border": "#2563eb"},   # blue fallback
}
KP_DEPTH_PALETTE_DARK = {
    1: {"bg": "#2dd4bf", "border": "#14b8a6"},   # brighter teal for dark bg
    2: {"bg": "#fbbf24", "border": "#f59e0b"},   # brighter amber
    3: {"bg": "#67e8f9", "border": "#22d3ee"},   # brighter cyan
    4: {"bg": "#93c5fd", "border": "#60a5fa"},   # brighter blue
}

# Size / border / font scale per depth. Courses at depth 0, knowledge points
# shrink gently as depth increases — gives a clear "主干 → 分支 → 叶子" read.
DEPTH_SIZE     = {0: 34, 1: 26, 2: 20, 3: 16, 4: 14}
DEPTH_BORDER   = {0: 4.0, 1: 2.5, 2: 2.0, 3: 1.5, 4: 1.5}
DEPTH_FONT     = {0: 17, 1: 15, 2: 13, 3: 12, 4: 11}


def _kp_palette_for_depth(depth: int, is_dark: bool) -> dict:
    """Return {bg, border} for a 知识点 node at the given depth."""
    table = KP_DEPTH_PALETTE_DARK if is_dark else KP_DEPTH_PALETTE_LIGHT
    # Clamp: depth <= 0 shouldn't happen for KPs but fall back to d=1 style,
    # and anything beyond the table max uses the last (deepest) entry.
    if depth <= 0:
        depth = 1
    max_d = max(table.keys())
    return table[min(depth, max_d)]


def _size_for_depth(depth: int) -> float:
    if depth < 0:
        return 22.0  # orphan — treat as mid-level size
    return DEPTH_SIZE.get(min(depth, max(DEPTH_SIZE.keys())), 14.0)


def _border_for_depth(depth: int) -> float:
    if depth < 0:
        return 2.0
    return DEPTH_BORDER.get(min(depth, max(DEPTH_BORDER.keys())), 1.5)


def _font_size_for_depth(depth: int) -> int:
    if depth < 0:
        return 14
    return DEPTH_FONT.get(min(depth, max(DEPTH_FONT.keys())), 11)


# --- Edge styling by depth -----------------------------------------------
# Edges carry the same visual language as the nodes they connect: the deeper
# the target, the thinner and more transparent the edge, so the "主干 vs 叶子"
# hierarchy reads instantly even without clicking.
#
# Convention: an edge's "tier" = depth of its target endpoint (the child).
#   tier 1  (course → L1)  → solid, thickest, brand indigo
#   tier 2  (L1 → L2)      → medium, amber
#   tier 3  (L2 → L3)      → thin, cyan
#   tier 4+ (L3 → deeper)  → thinnest, blue
EDGE_COLOR_LIGHT = {
    1: "#6366f1",   # indigo (course ⇒ L1)
    2: "#f59e0b",   # amber  (L1 ⇒ L2)
    3: "#22d3ee",   # cyan   (L2 ⇒ L3)
    4: "#60a5fa",   # blue   (very deep)
}
EDGE_COLOR_DARK = {
    1: "#818cf8",
    2: "#fbbf24",
    3: "#67e8f9",
    4: "#93c5fd",
}
EDGE_WIDTH   = {1: 2.4, 2: 1.8, 3: 1.3, 4: 1.0}
EDGE_OPACITY = {1: 0.85, 2: 0.75, 3: 0.55, 4: 0.45}


def _edge_tier(src_depth: int, tgt_depth: int) -> int:
    """An edge's tier follows its child (target) depth, clamped to 1..4.

    If either endpoint has an unknown depth (-1, orphan), fall back to tier 2
    so the edge renders in a neutral middle weight instead of disappearing.
    """
    if tgt_depth is None or tgt_depth < 0:
        return 2
    return max(1, min(tgt_depth, 4))


def _edge_style(tier: int, is_attachment: bool, is_dark: bool) -> dict:
    """Return (color, width, dashes, opacity) style tuple for an edge.

    is_attachment: True when the edge points to a 案例 or 活动 node — those
    are "leaf attachments", rendered dashed & dimmer regardless of depth.
    """
    table = EDGE_COLOR_DARK if is_dark else EDGE_COLOR_LIGHT
    color = table.get(tier, table[4])
    width = EDGE_WIDTH.get(tier, EDGE_WIDTH[4])
    opacity = EDGE_OPACITY.get(tier, EDGE_OPACITY[4])
    dashes: bool | list[int] = False
    if is_attachment:
        dashes = [4, 6]
        width = max(1.0, width - 0.4)
        opacity = max(0.35, opacity - 0.1)
    return {
        "color": color,
        "width": width,
        "dashes": dashes,
        "opacity": opacity,
    }


# --- Node shape by type ---------------------------------------------------
# 案例 and 活动 are attachments to a knowledge point rather than taxonomy
# nodes, so giving them a DIFFERENT SHAPE (on top of a different color) makes
# them instantly spottable — you can see "oh, that teaching case hangs off of
# 栈的应用" without reading the label.
SHAPE_BY_TYPE = {
    "案例": "diamond",
    "活动": "triangle",
}


def _shape_for(node_type: str, default_shape: str) -> str:
    return SHAPE_BY_TYPE.get(node_type, default_shape)


# --- Shadow gradient -----------------------------------------------------
# Courses get a strong drop-shadow (they ARE the anchor point of the
# taxonomy); L1 nodes a softer one; everything L2+ stays flat so the canvas
# doesn't drown in blur.
def _shadow_for_depth(depth: int, is_course: bool) -> dict | None:
    if is_course or depth == 0:
        return {"enabled": True, "color": "rgba(79, 70, 229, 0.28)", "size": 18, "x": 0, "y": 6}
    if depth == 1:
        return {"enabled": True, "color": "rgba(15, 23, 42, 0.14)", "size": 10, "x": 0, "y": 4}
    # L2 and deeper: no shadow, keep rendering light.
    return {"enabled": False}


_HERE = Path(__file__).resolve().parent
_JS_PATH = _HERE / "graph_interactions.js"


def _overlay_html(theme_cfg: dict, initial_depth: int = 2) -> str:
    """CSS + DOM + <script> that we splice into the pyvis iframe just before </body>."""
    try:
        interactions_js = _JS_PATH.read_text(encoding="utf-8")
    except OSError:
        interactions_js = "/* graph_interactions.js missing */"

    # ---- KaTeX for math rendering (loaded from CDN) ----
    katex_head = (
        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" />'
        '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
        '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>'
    )

    # ---- Styles ----
    css = f"""
<style>
  body {{ margin: 0; padding: 0; background: {theme_cfg['bg']};
          font-family: Inter, 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif; }}
  #mynetwork {{ border: none !important; transition: filter .35s ease; }}
  .vis-tooltip {{ background: #0f172a !important; color: #f8fafc !important;
                 border: none !important; border-radius: 8px !important;
                 padding: 6px 10px !important;
                 font-family: Inter, 'Noto Sans SC', sans-serif !important;
                 font-size: 12px !important;
                 box-shadow: 0 8px 24px rgba(15,23,42,0.22) !important; }}

  .kg-loading {{ position: absolute; inset: 0; z-index: 20;
                display: flex; align-items: center; justify-content: center;
                background: {theme_cfg['bg']};
                color: {theme_cfg['muted']};
                font-family: Inter, 'Noto Sans SC', sans-serif;
                transition: opacity .45s ease;
                pointer-events: none; }}
  .kg-loading.is-hidden {{ opacity: 0; }}
  .kg-loading-core {{ display: flex; flex-direction: column; align-items: center; gap: 14px; }}
  .kg-spinner {{ width: 54px; height: 54px; border-radius: 50%;
                border: 3px solid rgba(99, 102, 241, 0.18); border-top-color: #6366f1;
                animation: kg-spin 0.9s linear infinite; }}
  @keyframes kg-spin {{ to {{ transform: rotate(360deg); }} }}

  .kg-panel {{ position: absolute; top: 16px; right: 16px;
              min-width: 220px; max-width: 300px; padding: 14px 16px;
              background: {theme_cfg['panel_bg']}; color: {theme_cfg['panel_text']};
              border: 1px solid {theme_cfg['panel_border']}; border-radius: 14px;
              box-shadow: 0 12px 32px rgba(15, 23, 42, 0.18);
              font-family: Inter, 'Noto Sans SC', sans-serif;
              font-size: 13px; line-height: 1.55;
              opacity: 0; transform: translateY(-6px);
              transition: opacity .25s ease, transform .25s ease;
              z-index: 25; backdrop-filter: blur(6px); }}
  .kg-panel.is-visible {{ opacity: 1; transform: translateY(0); }}
  .kg-panel-head {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }}
  .kg-panel-kicker {{ font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase;
                     color: {theme_cfg['muted']}; font-weight: 700; }}
  .kg-panel-type {{ display: inline-block; padding: 2px 10px; border-radius: 999px;
                   background: rgba(99, 102, 241, 0.12); color: #4f46e5;
                   font-size: 11px; font-weight: 600; margin-bottom: 8px; }}
  .kg-panel-title {{ font-size: 15px; font-weight: 700; margin: 2px 0 6px;
                    color: {theme_cfg['panel_title']}; letter-spacing: -0.01em;
                    word-break: break-word; }}
  .kg-panel-stats {{ display: flex; gap: 14px; margin-top: 8px; }}
  .kg-panel-stat .v {{ font-size: 18px; font-weight: 800;
                      color: {theme_cfg['panel_title']}; letter-spacing: -0.02em; }}
  .kg-panel-stat .l {{ font-size: 11px; color: {theme_cfg['muted']}; margin-top: 2px; }}
  .kg-panel-meta {{ margin-top: 6px; font-size: 12px; color: {theme_cfg['muted']}; }}
  .kg-panel-meta b {{ color: {theme_cfg['panel_title']}; font-weight: 700; }}
  .kg-panel-actions {{ margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; }}
  .kg-btn {{ flex: 1; padding: 6px 10px; height: 30px;
            border-radius: 8px; border: 1px solid {theme_cfg['panel_border']};
            background: transparent; color: {theme_cfg['panel_text']};
            font-family: inherit; font-size: 12px; font-weight: 600;
            cursor: pointer;
            transition: background .15s ease, border-color .15s ease, color .15s ease; }}
  .kg-btn:hover {{ background: rgba(99, 102, 241, 0.12); color: #4f46e5; border-color: #c7cbff; }}
  .kg-btn.is-primary {{ background: linear-gradient(180deg, #6366f1 0%, #4f46e5 100%);
                       color: #fff; border-color: transparent;
                       box-shadow: 0 6px 16px rgba(79, 70, 229, 0.28); }}
  .kg-btn.is-primary:hover {{ filter: brightness(1.06); color: #fff; }}
  .kg-btn.is-ai {{ background: linear-gradient(180deg, #0d9488 0%, #0f766e 100%);
                  color: #fff; border-color: transparent; flex: auto;
                  box-shadow: 0 6px 16px rgba(13, 148, 136, 0.28); }}
  .kg-btn.is-ai:hover {{ filter: brightness(1.06); color: #fff; }}

  .kg-hint {{ position: absolute; bottom: 14px; left: 14px;
             padding: 6px 12px;
             background: {theme_cfg['panel_bg']}; color: {theme_cfg['muted']};
             border: 1px solid {theme_cfg['panel_border']}; border-radius: 999px;
             font-family: Inter, 'Noto Sans SC', sans-serif;
             font-size: 11.5px; font-weight: 500;
             opacity: .88; z-index: 22; pointer-events: none; }}
  .kg-hint kbd {{ display: inline-block; padding: 1px 6px; margin: 0 2px;
                 background: rgba(99, 102, 241, 0.14);
                 border: 1px solid {theme_cfg['panel_border']};
                 border-radius: 4px;
                 font-family: 'JetBrains Mono', monospace;
                 font-size: 10.5px; color: #4f46e5; }}

  /* ---- AI Content Overlay ---- */
  .kg-ai-overlay {{ position: fixed; inset: 0; z-index: 100;
                   display: none; align-items: center; justify-content: center;
                   background: rgba(0,0,0,0.45); backdrop-filter: blur(4px);
                   animation: kg-fade-in .2s ease; }}
  .kg-ai-overlay.is-active {{ display: flex; }}
  @keyframes kg-fade-in {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  .kg-ai-card {{ position: relative;
               width: 90vw; max-width: 780px; max-height: 85vh;
               background: {theme_cfg['panel_bg']};
               color: {theme_cfg['panel_text']};
               border: 1px solid {theme_cfg['panel_border']};
               border-radius: 18px;
               box-shadow: 0 20px 60px rgba(0,0,0,0.25);
               padding: 28px 32px;
               overflow-y: auto;
               font-family: Inter, 'Noto Sans SC', sans-serif; }}
  .kg-ai-card::-webkit-scrollbar {{ width: 8px; }}
  .kg-ai-card::-webkit-scrollbar-thumb {{ background: {theme_cfg['panel_border']}; border-radius: 8px; }}
  .kg-ai-close {{ position: absolute; top: 14px; right: 18px;
                 width: 32px; height: 32px; border-radius: 50%;
                 border: 1px solid {theme_cfg['panel_border']};
                 background: transparent; color: {theme_cfg['muted']};
                 font-size: 18px; cursor: pointer; line-height: 30px; text-align: center;
                 transition: background .15s, color .15s; }}
  .kg-ai-close:hover {{ background: rgba(225,29,72,0.1); color: #e11d48; }}
  .kg-ai-title {{ font-size: 20px; font-weight: 800;
                 margin: 0 0 20px 0; padding-right: 40px;
                 color: {theme_cfg['panel_title']}; letter-spacing: -0.02em; }}
  .kg-ai-section {{ margin-bottom: 24px; }}
  .kg-ai-section:last-child {{ margin-bottom: 0; }}
  .kg-ai-section h4 {{ font-size: 14px; font-weight: 700;
                      color: {theme_cfg['muted']}; margin: 0 0 10px 0;
                      letter-spacing: 0.04em; text-transform: uppercase; }}
  .kg-ai-content {{ font-size: 14.5px; line-height: 1.75; color: {theme_cfg['panel_text']}; }}
  .kg-ai-content h1 {{ font-size: 19px; font-weight: 800; margin: 18px 0 8px; }}
  .kg-ai-content h2 {{ font-size: 17px; font-weight: 700; margin: 16px 0 6px; }}
  .kg-ai-content h3 {{ font-size: 15px; font-weight: 700; margin: 14px 0 6px; }}
  .kg-ai-content p {{ margin: 8px 0; }}
  .kg-ai-content ul, .kg-ai-content ol {{ margin: 8px 0 8px 20px; }}
  .kg-ai-content li {{ margin: 4px 0; }}
  .kg-ai-content code {{ font-family: 'JetBrains Mono', monospace; font-size: 13px;
                        background: rgba(99,102,241,0.08); padding: 2px 6px; border-radius: 4px; }}
  .kg-ai-content pre {{ background: {theme_cfg['dim_bg']}; padding: 14px 16px;
                       border-radius: 10px; overflow-x: auto; margin: 12px 0; }}
  .kg-ai-content pre code {{ background: none; padding: 0; }}
  .kg-ai-content strong {{ font-weight: 700; }}
  .kg-ai-content hr {{ border: none; border-top: 1px dashed {theme_cfg['panel_border']}; margin: 18px 0; }}
  .kg-ai-content blockquote {{ border-left: 3px solid #6366f1;
                              margin: 10px 0; padding: 8px 14px;
                              background: rgba(99,102,241,0.06);
                              border-radius: 0 8px 8px 0; }}

  /* ---- AI Loading Status ---- */
  .kg-ai-status {{ position: absolute; top: 16px; left: 16px;
                  padding: 10px 16px;
                  background: {theme_cfg['panel_bg']}; color: {theme_cfg['panel_text']};
                  border: 1px solid {theme_cfg['panel_border']};
                  border-radius: 10px;
                  box-shadow: 0 6px 20px rgba(15,23,42,0.14);
                  font-size: 13px; font-weight: 600;
                  display: none; align-items: center; gap: 10px;
                  z-index: 30; backdrop-filter: blur(6px);
                  animation: kg-fade-in .2s ease; }}
  .kg-ai-status.is-active {{ display: flex; }}
  .kg-ai-status .kg-spinner {{ width: 20px; height: 20px; border-width: 2px; }}
</style>
""".strip()

    # ---- Config object for JS ----
    cfg = {
        "bg": theme_cfg["bg"],
        "fontColor": theme_cfg["font"],
        "dimBg": theme_cfg["dim_bg"],
        "dimBorder": theme_cfg["dim_border"],
        "dimFont": theme_cfg["dim_font"],
        "dimEdge": theme_cfg["dim_edge"],
        "initialDepth": int(initial_depth),
    }

    # ---- DOM ----
    dom = (
        '<div class="kg-loading" id="kg-loading">'
        '<div class="kg-loading-core"><div class="kg-spinner"></div>'
        '<div>正在布局图谱&hellip;</div></div></div>'
        '<div class="kg-ai-status" id="kg-ai-status">'
        '<div class="kg-spinner"></div>'
        '<span id="kg-ai-status-text">AI 正在思考...</span></div>'
        '<div class="kg-panel" id="kg-panel"></div>'
        '<div class="kg-ai-overlay" id="kg-ai-overlay">'
        '<div class="kg-ai-card">'
        '<button class="kg-ai-close" id="kg-ai-close">&times;</button>'
        '<div class="kg-ai-title" id="kg-ai-title"></div>'
        '<div class="kg-ai-section"><h4>📖 AI 讲解</h4>'
        '<div class="kg-ai-content" id="kg-ai-explanation"></div></div>'
        '<div class="kg-ai-section"><h4>📝 AI 例题（考研难度）</h4>'
        '<div class="kg-ai-content" id="kg-ai-example"></div></div>'
        '</div></div>'
        '<div class="kg-hint">点击课程展开全部下属 &middot; '
        '点击知识点查看祖先链 + 下属关系网 &middot; '
        '<kbd>Esc</kbd> 重置 &middot; <kbd>F</kbd> 回到全景</div>'
    )

    bootstrap = (
        '<script>window.__KG_CONFIG__ = '
        + json.dumps(cfg, ensure_ascii=False)
        + ';</script>'
    )

    # ---- KaTeX auto-render trigger (runs after KaTeX JS loads) ----
    katex_trigger = (
        '<script>document.addEventListener("DOMContentLoaded",function(){'
        'if(typeof renderMathInElement==="function"){renderMathInElement('
        'document.body,{delimiters:['
        '{left:"$$",right:"$$",display:true},'
        '{left:"$",right:"$",display:false}'
        ']});}});</script>'
    )

    return (
        katex_head + "\n"
        + css + "\n"
        + dom + "\n"
        + bootstrap + "\n"
        + katex_trigger + "\n"
        + "<script>" + interactions_js + "</script>"
    )


def _theme_config(is_dark: bool) -> dict:
    if is_dark:
        return {
            "bg": "#0b1220",
            "font": "#e2e8f0",
            "muted": "#94a3b8",
            "panel_bg": "rgba(15, 23, 42, 0.92)",
            "panel_border": "rgba(148, 163, 184, 0.25)",
            "panel_text": "#e2e8f0",
            "panel_title": "#f8fafc",
            "dim_bg": "#1e293b",
            "dim_border": "#334155",
            "dim_font": "#64748b",
            "dim_edge": "#334155",
            "edge": "#64748b",
        }
    return {
        "bg": "#ffffff",
        "font": "#0f172a",
        "muted": "#64748b",
        "panel_bg": "rgba(255, 255, 255, 0.96)",
        "panel_border": "#e3e6ee",
        "panel_text": "#0f172a",
        "panel_title": "#0f172a",
        "dim_bg": "#e2e8f0",
        "dim_border": "#cbd5e1",
        "dim_font": "#94a3b8",
        "dim_edge": "#cbd5e1",
        "edge": "#94a3b8",
    }


def build_graph_html(
    nodes: list[dict],
    edges: list[dict],
    output_html_path: Path,
    highlight_ids: set[int] | None = None,
    theme: str = "light",
    node_shape: str = "dot",
    node_depths: dict[int, int] | None = None,
    initial_depth: int = 2,
) -> tuple[str, str]:
    highlight_ids = highlight_ids or set()
    node_depths = node_depths or {}
    output_html_path.parent.mkdir(parents=True, exist_ok=True)
    is_dark = theme == "dark"
    theme_cfg = _theme_config(is_dark)

    network = Network(
        height="640px",
        width="100%",
        directed=True,
        bgcolor=theme_cfg["bg"],
        font_color=theme_cfg["font"],
    )

    shape = node_shape if node_shape in {"dot", "box"} else "dot"

    # Collect valid node ids first so we can defensively skip any edge that
    # points to a non-existing node. Such orphan edges can sneak in if the
    # database was populated without ON DELETE CASCADE; feeding them to
    # vis-network would crash the whole canvas rendering ("Edge connected
    # to a non existing node").
    valid_node_ids: set[int] = set()

    for node in nodes:
        node_id = int(node["id"])
        node_type = node["node_type"]
        is_highlighted = node_id in highlight_ids
        depth = int(node_depths.get(node_id, -1))
        is_course = node_type == "课程"

        # Choose palette: 课程 uses its brand indigo; 知识点 uses the
        # depth-based teal ramp so L1/L2/L3 are visually distinct;
        # 案例/活动 keep their own type color regardless of depth.
        if is_course:
            palette = NODE_COLOR_MAP["课程"]
        elif node_type == "知识点":
            palette = _kp_palette_for_depth(depth, is_dark)
        else:
            palette = NODE_COLOR_MAP.get(node_type, DEFAULT_COLOR)

        # Size / border / font: scaled by depth so 主干 > 分支 > 叶子.
        base_size = _size_for_depth(0 if is_course else depth)
        base_border_width = _border_for_depth(0 if is_course else depth)
        base_font_size = _font_size_for_depth(0 if is_course else depth)

        color_spec = {
            "background": palette["bg"],
            "border": HIGHLIGHT_BORDER if is_highlighted else palette["border"],
            "highlight": {
                "background": palette["bg"],
                "border": HIGHLIGHT_BORDER,
            },
            "hover": {
                "background": palette["bg"],
                "border": HIGHLIGHT_BORDER,
            },
        }

        # Hide anything deeper than `initial_depth`. Depth = -1 means the
        # node isn't connected to any course; treat those as always visible.
        hidden_initially = (
            depth > initial_depth
            if depth >= 0
            else False
        )

        network.add_node(
            n_id=node_id,
            label=node["name"],
            title=f"{node_type} · #{node_id} · depth={depth}",
            color=color_spec,
            borderWidth=base_border_width + (1 if is_highlighted else 0),
            size=base_size + (6 if is_highlighted else 0),
            shape=_shape_for(node_type, shape),
            hidden=hidden_initially,
            # Hidden nodes are excluded from the physics simulation so they
            # don't yank visible nodes toward empty space.
            physics=not hidden_initially,
            # Custom data we read from the JS side. vis-network preserves
            # unknown node properties on the DataSet.
            kgDepth=depth,
            kgNodeType=str(node_type),
            kgIsCourse=is_course,
        )
        # Workaround for a pyvis quirk: Node.__init__() UNCONDITIONALLY
        # overwrites self.options["font"] = {"color": font_color} whenever
        # the network has a font_color set, which silently discards any
        # font dict we pass via add_node(font=...). Override it directly
        # on the node_map entry so size/face/bold actually make it into
        # the emitted DataSet.
        network.node_map[node_id]["font"] = {
            "size": base_font_size,
            "face": "Inter, 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif",
            "color": theme_cfg["font"],
            "strokeWidth": 0,
            "bold": is_course or (depth == 1),
        }
        # Per-depth shadow gradient — makes courses "pop" without giving the
        # whole canvas a blurry halo.
        shadow = _shadow_for_depth(depth, is_course)
        if shadow is not None:
            network.node_map[node_id]["shadow"] = shadow
        valid_node_ids.add(node_id)

    skipped_edges = 0
    # Lookup table so we can tell "is this edge pointing at a 案例/活动 leaf"
    # in O(1) instead of rescanning nodes per edge.
    node_type_by_id = {int(n["id"]): n["node_type"] for n in nodes}

    for edge in edges:
        src = int(edge["source_node_id"])
        tgt = int(edge["target_node_id"])
        if src not in valid_node_ids or tgt not in valid_node_ids:
            # Defensive skip: edge references a node that no longer exists.
            skipped_edges += 1
            continue

        src_depth = int(node_depths.get(src, -1))
        tgt_depth = int(node_depths.get(tgt, -1))
        # An edge is hidden iff either of its endpoints is hidden at load time.
        edge_hidden = (src_depth >= 0 and src_depth > initial_depth) or (
            tgt_depth >= 0 and tgt_depth > initial_depth
        )

        tier = _edge_tier(src_depth, tgt_depth)
        is_attachment = node_type_by_id.get(tgt) in ("案例", "活动")
        edge_style = _edge_style(tier, is_attachment, is_dark)

        network.add_edge(
            source=src,
            to=tgt,
            label=edge["relation_label"],
            color={
                "color": edge_style["color"],
                "highlight": HIGHLIGHT_BORDER,
                "opacity": edge_style["opacity"],
            },
            arrows="to",
            width=edge_style["width"],
            dashes=edge_style["dashes"],
            hidden=edge_hidden,
            smooth={"enabled": True, "type": "continuous", "roundness": 0.15},
            font={
                "size": 12,
                "face": "Inter, 'Noto Sans SC', sans-serif",
                "color": theme_cfg["muted"],
                "strokeWidth": 0,
                "align": "middle",
            },
        )

    if skipped_edges:
        # Keep this visible in the console so stale data gets noticed.
        print(
            f"[graph] skipped {skipped_edges} orphan edge(s) referencing deleted nodes."
        )

    network.set_options(
        """
        var options = {
          "nodes": {
            "shape": "__NODE_SHAPE__",
            "shadow": { "enabled": false },
            "scaling": {
              "label": { "enabled": true, "min": 13, "max": 18 }
            },
            "font": { "size": 15 }
          },
          "edges": {
            "font": { "size": 12, "strokeWidth": 0, "align": "middle" },
            "smooth": { "enabled": true, "type": "continuous", "roundness": 0.15 },
            "arrows": { "to": { "enabled": true, "scaleFactor": 0.7 } },
            "selectionWidth": 2
          },
          "physics": {
            "enabled": true,
            "solver": "forceAtlas2Based",
            "forceAtlas2Based": {
              "gravitationalConstant": -45,
              "centralGravity": 0.012,
              "springLength": 140,
              "springConstant": 0.08,
              "damping": 0.6,
              "avoidOverlap": 0.6
            },
            "stabilization": {
              "enabled": true,
              "iterations": 250,
              "updateInterval": 25,
              "fit": true
            },
            "minVelocity": 0.5
          },
          "interaction": {
            "hover": true,
            "dragNodes": true,
            "zoomView": true,
            "tooltipDelay": 150,
            "navigationButtons": false,
            "keyboard": { "enabled": true }
          }
        }
        """.replace("__NODE_SHAPE__", shape)
    )

    network.save_graph(str(output_html_path))
    html_content = output_html_path.read_text(encoding="utf-8")

    overlay = _overlay_html(theme_cfg, initial_depth=initial_depth)
    if "</body>" in html_content:
        html_content = html_content.replace("</body>", overlay + "</body>", 1)
    else:
        html_content += overlay

    output_html_path.write_text(html_content, encoding="utf-8")
    return html_content, str(output_html_path)
