# CHANGELOG

本文件按 PBL 学时（milestone）顺序记录项目的主要变更。最新的放最上面。

---

## [M5] 2026-05 · 视觉层级打磨 + 稳定性修复

### 新增
- **深度驱动的节点样式阶梯**：课程 / L1 / L2 / L3 使用不同色相（indigo / 深青绿 / 琥珀橙 / 亮青），配合 34 → 26 → 20 → 16 的尺寸梯度和 17 → 15 → 13 → 12 的字号梯度。肉眼就能分辨主干与叶子，不再"一片青绿"。
- **深度驱动的边样式**：主干边粗、深色、不透明度 0.85；叶子边细、浅色、不透明度 0.55。指向案例/活动的附属边改用虚线。
- **节点形状分类**：案例 → diamond，活动 → triangle；知识点/课程保持圆点。图上一眼能看出"这个分支挂着 2 个教学案例"。
- **节点阴影梯度**：课程 indigo 阴影最重、L1 浅灰阴影、L2+ 无阴影，画面不再被模糊糊一片。
- **图例自动跟随配色**：legend 分 6 项（课程 / L1 / L2 / L3 / 案例 / 活动）。
- 新增 `.env.example` 模板（含多种 LLM 兼容接口的示例 URL）。
- 新增 `run.py` 根目录入口，解决"必须 `cd src && python app.py`"的使用痛点。
- 新增本 `CHANGELOG.md`。
- 新增 `data/seeds/demo_graph.json` 种子文件（4 课程 + 244 知识点/案例/活动），`seed_demo_data()` 现在优先加载此文件，保证演示数据可复现。
- 新增 `tests/` 目录 + pytest 回归测试套。

### 修复
- **真 bug**：`normalize_unknown_node_types` 会把所有脏 `node_type` 改写成英文字符串 `'Knowledge Point'`，而这个值**不在**合法集里，受害节点会掉进 DEFAULT_COLOR 灰色且无法在 UI 上打标签。现在按 `_normalize_node_type_value` 返回值分组 UPDATE，正确写回中文 `"知识点"`。
- **真 bug**：`.gitignore` 的 `lib/` 规则来自 GitHub Python 模板（用于过滤虚拟环境），但本项目根下的 `lib/` 是 pyvis iframe 离线加载的 vis-network + tom-select 资源（≈740 KB），导致 clone 后图谱 iframe 空白。删掉这条规则；虚拟环境 `venv/`、`ENV/`、`env/` 依然被屏蔽。
- **`font` 字段被 pyvis 吞掉**：`pyvis.node.Node.__init__()` 会无条件用 `{"color": font_color}` 覆盖 `self.options["font"]`，任何通过 `add_node(font=...)` 传入的 size/face/bold 全部丢失。绕过方法是在 `add_node` 后直接改 `network.node_map[id]["font"]`。
- **点击课程后卡顿**：`startPackets` 的 setInterval 每 35ms 强制 redraw + `afterDrawing` 监听器里对每条活跃边调两次 `network.getPositions()`。40+ 条边活跃时每秒 ~2300 次 getPositions 调用，主线程被霸占导致 UI 无响应。现限制最多 24 条活跃边，每帧只调一次 `getPositions(endpoints)` 批量查，redraw 节流到 50ms。
- **重复 redraw**：`pulseTimer` 和 `packetTimer` 各自 setInterval 触发 redraw，互相叠加到 ~44 fps。现在 pulse 让位给 packet timer，只在 packet 不活跃时自行驱动。
- 删掉 `focusNode` 里多余的同步 `network.stabilize(120)` 调用——`dimUnrelated` 只改样式没有新增节点，没必要重新跑 120 轮物理解算。
- 重命名 `docs/04_UI升级与交互展示.md` → `04a_…`；`04_第四学时实战演练与调试.md` → `04b_…`，解决编号冲突。

---

## [M4] 2026-04 · AI 扩充知识树 + 图谱交互升级

### 新增
- **AI 一键扩充知识树**：为课程节点添加"AI 扩充"按钮，调用 `generate_tree()` 生成三层递进的知识树（课程 → L1 → L2 → L3），落库并刷新图谱。
- **图谱分层默认隐藏**：默认只显示 ≤ L2 的节点；点击课程节点展开完整子树（含 L3）；点击非课程节点高亮"课程 → 祖先 → 自身"路径 + 自身子树。
- **焦点视觉**：被点击节点带脉冲光环，祖先路径的课程节点带琥珀色外发光，其它节点灰化降到 12% 透明度。
- **右侧信息面板**：显示节点类型、所属课程、祖先数、下属节点数。
- **重复插入保护**：同名节点 INSERT OR IGNORE；AI 返回"基础概念"等占位名时不会污染已有数据。

### 修复
- `compute_depths` 现在处理循环引用（visited 集合）。
- `ai_generation_logs` 表加 `error_message` 字段；prompt 和 raw_response 存全文便于复盘。

---

## [M3] 2026-04 · 样式切换 + 搜索高亮

### 新增
- 浅色 / 深色主题切换（Dash 的 RadioItems）。
- 圆形 / 方形节点切换。
- 默认显示深度选择器（1–4 层）。
- 搜索关键词高亮：命中节点加 rose 色粗边框，数量统计显示在图谱上方。

---

## [M2] 2026-03 · 数据层 + AI 生成接入

### 新增
- `KnowledgeGraphRepository`：封装所有 SQLite 操作，含日志落地。
- `QwenKnowledgePointGenerator`：走 OpenAI 兼容 Chat Completions 协议，可对接 api123 / DeepSeek / Kimi / OpenAI / 本地 Ollama。
- 扁平版 AI 知识点生成：为课程生成 ≤ 8 个知识点并自动建边。
- 三种节点类型：课程 / 知识点 / 案例 / 活动（为 M4 的分层结构做铺垫）。
- SQLite 自动回退：如果 `data/` 不可写，落到 `%LOCALAPPDATA%\ai_collab_demo\` 或 `%TEMP%\`。

---

## [M1] 2026-03 · 项目初始化

### 新增
- Dash 多页骨架：首页 / 节点管理 / 关系管理 / 图谱查看。
- Pyvis 图谱渲染：vis-network 9.1.2 离线打包在 `lib/` 目录。
- 节点 / 边的增删 CRUD。
- 基础 CSS 品牌色（indigo + teal）。
