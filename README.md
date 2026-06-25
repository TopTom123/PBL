# AI 协同开发知识图谱 Demo

> PBL 课程作品 · 作者：王硕 · 2026 年 3–5 月

一个面向课堂教学的知识图谱工具。一键从课程名生成**三层递进**的知识树，交互式展示、搜索、焦点追踪，整个项目在 **AI 协同开发**的工作流下完成：人提需求 → AI 出方案 → 人确认 → AI 写代码 → 人验证。

---

## 演示截图

> 目前仓库还没有截图占位，建议录屏前补上。打开 http://127.0.0.1:8050/graph 按键盘 `PrtScn` 截几张贴到 `docs/screenshots/` 下，然后把下面的占位行改成 `![](docs/screenshots/xxx.png)` 即可。

| 截图位 | 文件名建议                               | 建议展示内容                                |
|--------|------------------------------------------|----------------------------------------------|
| 1      | `docs/screenshots/01_default_view.png`   | 默认视图：4 课程 + 2 层知识点，清爽         |
| 2      | `docs/screenshots/02_expand_course.png`  | 点击课程后展开整棵树，深度色阶 + 虚线附属边 |
| 3      | `docs/screenshots/03_ai_expand_dialog.png` | AI 扩充知识树对话过程（消息横幅）           |
| 4      | `docs/screenshots/04_search_highlight.png` | 搜索关键词高亮 + 右侧匹配面板               |

---

## 核心能力

- **AI 一键生成知识树** · 给定课程名，模型生成 课程 → 一级知识点 → 二级 → 三级 的递进结构，直接落库。
- **深度驱动的视觉层级** · 不同深度用不同色相（indigo / 深青绿 / 琥珀橙 / 亮青），节点尺寸、字号、边粗、透明度按深度递减。主干与叶子肉眼可辨。
- **案例 / 活动 形状区分** · 案例=菱形，活动=三角形；附属关系用虚线。挂在知识点下面的教学素材一眼就能看出来。
- **点击焦点追踪** · 点一个深度 3 节点，自动高亮它到所属课程的整条路径，同时展开它自身的子树；其他节点灰化。
- **搜索高亮** · 关键词匹配节点加 rose 色描边，右侧列表显示命中数与逐条跳转。
- **浅色 / 深色 / 节点形状切换** · 浅/深主题一键切换，节点可切换圆点或方形。
- **双表追踪** · 节点表、关系表可分页、删除、跳转；AI 每次生成的 prompt / 响应 / 状态都落库到 `ai_generation_logs` 表方便复盘。

---

## 技术栈

| 层级   | 选型                                      | 作用                                    |
|--------|-------------------------------------------|-----------------------------------------|
| UI     | **Dash 2.17** + 手写 CSS 设计 tokens      | SPA 布局 / callback 驱动交互            |
| 图谱   | **Pyvis 0.3** + vis-network 9.1（本地）  | 物理布局 + 节点/边交互事件              |
| 交互层 | 自写 ~500 行 JS (`graph_interactions.js`) | 焦点追踪、路径高亮、边粒子动画          |
| 数据   | SQLite (stdlib)                           | 节点 / 关系 / AI 日志 3 张表            |
| AI     | **OpenAI 兼容 Chat Completions 协议**     | 不绑定具体厂商：api123 / DeepSeek / Kimi / OpenAI / 本地 Ollama 都可 |
| 测试   | pytest 8                                  | 34 用例覆盖 CRUD / BFS / 规范化 / 解析  |

### 为什么选 Pyvis 而不是 D3 / Cytoscape？
- Dash 原生不带图谱组件；D3 / Cytoscape 要自己写 React wrapper，PBL 体量不划算。
- Pyvis 直接导出 HTML + vis-network，嵌进 `dcc.Iframe` 就能用，迭代速度快。
- vis-network 的物理引擎够稳，300+ 节点规模流畅。

### 为什么选"OpenAI 兼容"而不是锁定通义千问？
- 市面上主流国产模型（DeepSeek / Kimi / 通义 / 豆包 / 智谱 ...）都已兼容 OpenAI Chat Completions 协议。
- 换厂商只改 `.env` 里 3 个变量，无需改代码。
- 同时兼顾本地部署场景（Ollama / vLLM）。

---

## 快速开始

```bash
# 1. 进入项目目录
cd 王硕Ai协同开发

# 2. 安装依赖（Python 3.10+）
pip install -r requirements.txt

# 3. 配置 .env（从模板复制一份）
copy .env.example .env      # Windows
# cp .env.example .env      # macOS / Linux
# 然后用编辑器打开 .env 填入你的 LLM_API_KEY

# 4. 启动（推荐从根目录启动）
python run.py

# 5. 浏览器访问
# http://127.0.0.1:8050
```

### 其他启动方式

```bash
# 指定端口 / 启用热重载
python run.py --port 9000 --debug

# 老式用法（会自动往下找 src/）
cd src && python app.py
```

### 运行测试

```bash
python -m pytest tests -v
```

预期输出：**34 passed in 1–2s**。

---

## 项目结构

```
王硕Ai协同开发/
├── run.py                          # ⭐ 根目录启动入口（推荐）
├── export_seed.py                  # 从当前 DB 导出 seed JSON
├── requirements.txt                # 依赖
├── .env.example                    # 配置模板（.env 不进版本库）
├── CHANGELOG.md                    # 按学时记录的变更
├── README.md                       # 本文件
│
├── src/                            # 源代码（2600+ 行 Python + 500 行 JS）
│   ├── app.py                      # Dash 应用 · 布局 + 10 个 callback
│   ├── data/
│   │   └── db.py                   # KnowledgeGraphRepository 封装
│   ├── services/
│   │   └── qwen_generator.py       # LLM 调用层（OpenAI 协议兼容）
│   └── visualization/
│       ├── graph.py                # pyvis 渲染 · 深度色阶 / 形状 / 阴影
│       └── graph_interactions.js   # 图谱 JS 交互层 · 焦点 / 路径 / 粒子
│
├── lib/                            # 离线前端资源（勿删，进版本库）
│   ├── vis-9.1.2/                  # 458 KB + 215 KB 的 JS/CSS
│   └── tom-select/                 # 44 KB 下拉搜索
│
├── tests/                          # pytest 测试套
│   ├── conftest.py
│   ├── test_repo_crud.py           # 节点/边 CRUD
│   ├── test_compute_depths.py      # BFS 含环路径
│   ├── test_normalize_types.py     # 节点类型规范化（含 M5 bug 回归）
│   └── test_parse_points.py        # AI 响应解析（13 个 case）
│
├── data/
│   ├── knowledge_graph.db          # SQLite 实时数据（git 忽略）
│   ├── app.log                     # 运行日志（git 忽略）
│   └── seeds/
│       └── demo_graph.json         # 319 节点 / 321 边 演示种子
│
├── outputs/
│   └── knowledge_graph.html        # pyvis 渲染产物（git 忽略）
│
├── logs/                           # 启动期诊断日志（可空）
│
└── docs/                           # 学时文档
    ├── 01_产品功能说明书.md
    ├── 02_运行测试文档.md
    ├── 03_第二学时代码实现演示.md
    ├── 04a_UI升级与交互展示.md
    └── 04b_实战演练与调试.md
```

---

## 数据可复现性

演示数据已导出到 `data/seeds/demo_graph.json`（319 节点 / 321 边）。删掉 `data/knowledge_graph.db` 再启动应用，会自动读这份 JSON 重建整张图，不用手动点 AI 扩充。

如果你改动了 DB 内容并想让新状态成为默认种子：

```bash
python export_seed.py
```

---

## 演示流程建议（12–15 分钟）

1. **开场 1'** — 讲清楚"AI 协同开发"的工作流闭环。
2. **首页 1'** — 项目简介 + 数据总量卡片（课程 / 知识点 / 案例 / 活动 计数）。
3. **节点管理 3'** — 手动添加一个节点；再添加一个课程，点 **AI 扩充** 按钮，现场让 AI 生成 3 层知识树，展示消息横幅。
4. **关系管理 2'** — 手动新建一条关系；删除时观察节点表/图谱同步刷新。
5. **图谱查看 5'** — 默认视图 → 点击课程展开 → 点击深层知识点看路径高亮 → 搜索关键词 → 浅色深色切换 → 圆/方节点切换。
6. **代码与文档 2'** — 打开 `src/visualization/graph.py` 展示深度色阶常量；打开 `CHANGELOG.md` 讲两个 M5 修的真 bug；`pytest -q` 秀一下 34 个绿色勾。

---

## 已知限制

- 单用户工具，没做并发锁。多人同时操作同一份 DB 会撞锁。
- 节点数建议 **500 以内**；再多的话 vis-network 的 stabilization 耗时会超过 5 秒。
- AI 生成依赖外网 API。如果 API 不可达，会自动回退到基于课程名关键词的兜底列表（"数据结构" / "计算机网络" / "软件工程" / "前端" 有预置，其他课程回退为通用 4 项）。
- `compute_depths` 对环的处理是"保留最短路径"，不会报错，但如果你的业务需要 DAG 约束，应在 `add_edge` 层加环检测。

---

## 关联文档

- 产品功能说明书 → [`docs/01_产品功能说明书.md`](docs/01_产品功能说明书.md)
- 运行测试文档 → [`docs/02_运行测试文档.md`](docs/02_运行测试文档.md)
- 第二学时代码实现演示 → [`docs/03_第二学时代码实现演示.md`](docs/03_第二学时代码实现演示.md)
- 第四学时 UI 升级与交互 → [`docs/04a_UI升级与交互展示.md`](docs/04a_UI升级与交互展示.md)
- 第四学时实战演练与调试 → [`docs/04b_实战演练与调试.md`](docs/04b_实战演练与调试.md)
- 变更记录 → [`CHANGELOG.md`](CHANGELOG.md)

---

## 常见问题

**Q: 启动时报 `ModuleNotFoundError: No module named 'data'`**
A: 从根目录 `python run.py` 启动，不要直接 `python src/app.py`（后者需要 cwd 在 `src/` 下）。

**Q: 启动时报 `No usable SQLite path found`**
A: `data/` 目录没写权限。设置环境变量 `KG_DB_PATH=C:\想放的路径\kg.db` 指定一个可写位置。

**Q: 图谱 iframe 空白**
A: 检查 `lib/vis-9.1.2/` 目录是否存在。如果 clone 时被旧 `.gitignore` 漏掉，从仓库重新 fetch 一次，或手动下载 vis-network 9.1.2 放到 `lib/` 下。

**Q: "AI 扩充"按钮不响应**
A: 打开 `data/app.log` 看末尾几行。多半是 `.env` 里的 `LLM_API_KEY` 没设或者 Base URL 不通。试试 `python -c "import os; from services.qwen_generator import QwenKnowledgePointGenerator as Q; print(Q().generate_points('数据结构'))"` 本地跑一下。

**Q: 节点数量太多图谱很卡**
A: 在图谱查看页右上角 **默认显示层数** 选择 1 或 2，浅层加载；需要看深层时再手动点展开。
