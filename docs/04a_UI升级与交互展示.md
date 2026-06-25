# 第三学时：UI 升级与图谱交互展示 —— 让演示"活"起来

**作者：** 王硕  
**版本：** v1.0  
**日期：** 2026 年 5 月

---

## 1. 升级背景

### 1.1 为什么做这轮升级

前两个学时完成后，项目已经具备了"可以跑通"的完整功能闭环：节点管理、关系管理、图谱渲染、课程知识点的 AI 自动生成。然而在课堂走查时，暴露出两个比较明显的问题：

1. **视觉层面"糊"**：所有样式以 `style={"...": "..."}` 的形式内联在 Python 组件里，颜色、字号、间距各处不一致，页面整体观感像一个刚搭好的原型，不具备上课演示的"仪式感"。
2. **图谱层面"静"**：Pyvis 渲染出来的是一张标准的网络图，无论节点多少都"一团"呈现。讲课时老师指着某个节点说"它关联了这些知识点"，听众只能靠眼睛在线条里追踪，很容易失焦。

### 1.2 升级目标

围绕两个关键词——**"体系化"** 与 **"有生命"**：

| 维度 | 目标 |
|------|------|
| 视觉体系 | 建立统一的设计令牌（颜色 / 字体 / 间距 / 圆角 / 阴影），所有组件用 CSS class 驱动 |
| 信息架构 | 引入侧边栏导航 + 页眉 + 首页统计卡片，用户一眼看清"在哪里、有什么" |
| 图谱交互 | 点击任意节点 → 子图高亮 + 动画 + 镜头对焦 + 信息浮层，把"静态图"升级为"有焦点的演示" |
| 演示友好 | 加入加载动画、快捷键、底部提示，降低现场操作的心智负担 |

---

## 2. 视觉体系重构

### 2.1 设计令牌（Design Tokens）

在 `src/assets/style.css` 的 `:root` 中定义一整套 CSS 变量，作为"单一真相源"。整个项目的视觉语言都从这里派生。

```css
:root {
  /* 品牌色 */
  --brand-600: #4f46e5;
  --brand-500: #6366f1;
  --brand-50:  #eef2ff;

  /* 节点语义色 */
  --accent-teal: #0d9488;   /* 知识点 */
  --accent-violet: #7c3aed; /* 案例 */
  --accent-amber: #b45309;  /* 活动 */
  --accent-rose: #e11d48;   /* 高亮 */

  /* 中性色 */
  --bg: #f6f7fb; --bg-elevated: #ffffff;
  --text: #0f172a; --text-muted: #5b6478;

  /* 字号 / 圆角 / 间距 / 阴影 … */
  --radius-lg: 14px;
  --shadow-brand: 0 8px 24px rgba(79, 70, 229, 0.22);
}
```

**带来的好处**：想把品牌色从紫色换成蓝色，只改两个变量就全局生效，不用到处搜 `#4f46e5`。

### 2.2 字体与排版

引入 **Inter + Noto Sans SC** 双字体栈，前者用于英文与数字，后者保证中文的细节。通过 Dash 的 `app.index_string` 在 `<head>` 里注入 Google Fonts 预连接与样式表链接。

```python
app.index_string = """<!DOCTYPE html>
<html lang="zh-CN">
  <head>
    ...
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800
           &family=Noto+Sans+SC:wght@400;500;600;700;800
           &family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
    {%css%}
  </head>
  ...
</html>"""
```

### 2.3 整体布局：Shell 模式

采用经典的左侧导航 + 右侧内容的 Shell 布局，用 CSS Grid 一行搞定：

```css
.app-shell {
  display: grid;
  grid-template-columns: 260px 1fr;
  min-height: 100vh;
}
```

在窗口宽度 ≤ 1100px 时，侧边栏自动缩成 76px 图标条；≤ 720px 时彻底隐藏。做到**在投影仪上不窄、在笔记本上不挤**。

### 2.4 组件化改造

把散落在各处的内联样式收拢为 11 类可复用组件：

| 组件 | 作用 |
|------|------|
| `.card` / `.card-title` | 卡片容器与标题区 |
| `.stat-card` | 首页四张统计卡片（带角落光晕） |
| `.field` / `.field-row` / `.input` | 表单字段、输入框 |
| `.btn` / `.btn-primary` / `.btn-teal` / `.btn-ghost` / `.btn-danger-soft` | 五种按钮状态 |
| `.data-table` / `.data-table-wrap` | 卡片化表格 |
| `.tag` / `.tag-course` / `.tag-knowledge` / `.tag-case` / `.tag-activity` | 节点类型胶囊 |
| `.message` / `.message-success` / `.message-error` / `.message-info` | 三态消息条 |
| `.empty-state` | 空数据占位 |
| `.toolbar` / `.graph-summary` / `.graph-match-chip` | 图谱页工具区 |
| `.graph-frame` / `.legend` / `.legend-item` | 图谱画布与图例 |
| `.nav-link` / `.nav-link.is-active` | 侧边栏导航链接与活动态 |

---

## 3. 图谱交互升级（重点）

这是本学时的核心产出。思路是：**让"关注—理解—验证"三步曲真正发生在图谱上**。

### 3.1 交互模型

```
   [用户点击节点]
        ↓
   ① BFS 收集下游 + 1 跳上游
        ↓
   ② 不相关节点/边 → 褪为灰雾（opacity 降低、dashes 虚线化）
        ↓
   ③ 相关节点/边 → 边框变红、加粗、尺寸放大
        ↓
   ④ 焦点节点外 → 每 40ms 绘制两圈扩散脉冲环
        ↓
   ⑤ 相关边上 → 每 35ms 沿源→目标方向流动的发光光点
        ↓
   ⑥ 镜头 → 650ms 缓动聚焦到焦点节点（scale=1.15）
        ↓
   ⑦ 右上角 → 浮出信息面板（类型、关联节点数、关联关系数、两个操作按钮）
```

按 ESC / F 或双击空白 → 一键回到全景视图；再点击另一个节点 → 平滑切换焦点。

### 3.2 技术方案

**关键约束**：Pyvis 是把 vis-network 打包成独立 HTML 的库，我们的 Dash 应用把它塞进 `<iframe srcDoc=...>` 里。这意味着**所有交互逻辑都必须以字符串形式注入到那份 HTML 中**，不能依赖 Dash 的 callback。

方案分两层：

1. **Python 层（`src/visualization/graph.py`）**：把主题相关的配色打包成 JSON，和 CSS、DOM 骨架一起拼成一段"overlay"字符串，在 Pyvis 生成的 HTML 的 `</body>` 前注入。
2. **JavaScript 层（`src/visualization/graph_interactions.js`）**：独立文件，运行时被读进来后整段塞进一个 `<script>` 标签。这样写 JS 时有独立文件的语法高亮和格式化，不用在 Python 里做痛苦的字符串转义。

```python
# graph.py 片段
def _overlay_html(theme_cfg: dict) -> str:
    interactions_js = _JS_PATH.read_text(encoding="utf-8")
    css = f"<style>...{theme_cfg['bg']}...</style>"
    dom = '<div class="kg-loading">...</div><div class="kg-panel"></div>...'
    bootstrap = f'<script>window.__KG_CONFIG__ = {json.dumps(cfg)};</script>'
    return css + dom + bootstrap + "<script>" + interactions_js + "</script>"

# 注入
html_content = html_content.replace("</body>", overlay + "</body>", 1)
```

### 3.3 核心 JS 能力拆解

#### 3.3.1 BFS 收集关联子图

```js
function collectRelated(rootId) {
  var out = { nodes: {}, edges: {} };
  out.nodes[rootId] = true;
  var queue = [rootId];
  while (queue.length) {
    var cur = queue.shift();
    (adjacency[cur] || []).forEach(function (link) {
      out.edges[link.eid] = true;
      if (!out.nodes[link.to]) {
        out.nodes[link.to] = true;
        queue.push(link.to);
      }
    });
  }
  // 也把 1 跳上游加进来，保留父级语境
  (reverseAdj[rootId] || []).forEach(function (link) {
    out.edges[link.eid] = true;
    out.nodes[link.to] = true;
  });
  return out;
}
```

**为什么要 BFS 下游 + 1 跳上游**：课堂上老师讲"这个知识点从属于哪门课"时，能看到父节点；讲"这个知识点引申出什么"时，能看到整个子树。两者兼顾。

#### 3.3.2 脉冲环（雷达波效果）

原理是每 40ms 触发一次 `network.redraw()`，在 `afterDrawing` 钩子中用 Canvas 2D API 在焦点节点坐标上画两圈同心圆，半径按时间线性增长、透明度线性衰减，两圈之间错开半个相位形成"一个接一个"的波纹。

```js
network.on('afterDrawing', function (ctx) {
  if (focusedId === null) return;
  var pos = network.getPositions([focusedId])[focusedId];
  var t = (Date.now() % 1800) / 1800;     // 0..1 循环
  for (var i = 0; i < 2; i++) {
    var p = (t + i * 0.5) % 1;
    var radius = 26 + p * 60;
    var alpha  = (1 - p) * 0.55;
    ctx.beginPath();
    ctx.arc(pos.x, pos.y, radius, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(225, 29, 72, ' + alpha.toFixed(3) + ')';
    ctx.lineWidth = 2.2;
    ctx.stroke();
  }
});
```

#### 3.3.3 边上的光点（数据流效果）

对每条"激活边"，按时间在源点到目标点的线性插值处画一个带发光阴影的小圆，模拟数据沿边流动。

```js
network.on('afterDrawing', function (ctx) {
  if (!activeEdges.length) return;
  var t = (Date.now() % 1400) / 1400;
  activeEdges.forEach(function (eid) {
    var edge = edges.get(eid);
    var a = network.getPositions([edge.from])[edge.from];
    var b = network.getPositions([edge.to])[edge.to];
    var x = a.x + (b.x - a.x) * t;
    var y = a.y + (b.y - a.y) * t;
    ctx.beginPath();
    ctx.arc(x, y, 4.5, 0, Math.PI * 2);
    ctx.fillStyle = '#e11d48';
    ctx.shadowColor = '#e11d48';
    ctx.shadowBlur = 12;
    ctx.fill();
    ctx.shadowBlur = 0;
  });
});
```

#### 3.3.4 镜头聚焦

调用 vis-network 自带的 `focus` API，加上缓动函数，实现 650ms 的平滑镜头推进：

```js
network.focus(nodeId, {
  scale: 1.15,
  animation: { duration: 650, easingFunction: 'easeInOutCubic' }
});
```

#### 3.3.5 信息面板

用原生 DOM 操作注入一个右上角浮层，写入"节点类型标签 / 节点名 / 关联节点数 / 关联关系数 / 两个按钮"。完全不依赖任何前端框架。

#### 3.3.6 加载蒙层

监听 `stabilizationIterationsDone` 事件——这是 vis-network 物理引擎告诉我们"节点已经稳定下来"的时机——这时再把蒙层淡出。配合 3.5s 的兜底 timeout，保证任何情况下蒙层都会消失。

```js
network.once('stabilizationIterationsDone', function () {
  loading.classList.add('is-hidden');
  network.fit({ animation: { duration: 600, easingFunction: 'easeInOutQuad' } });
});
```

### 3.4 状态机与重置

为了保证任何路径都能回到干净状态，JS 里维护了三类"原始快照"：

- `originalNodes`：每个节点的 color / borderWidth / size / font / shadow
- `originalEdges`：每条边的 color / width / dashes
- `focusedId` / `activeEdges` / `pulseTimer` / `packetTimer`：当前焦点状态

`clearFocus()` 时：停掉所有定时器 → 从快照恢复所有节点/边样式 → 隐藏面板。这样用户反复点击不同节点，视觉上永远是"上一个状态被完全清除、新状态干净地建立"。

---

## 4. 代码结构变化

```
王硕Ai协同开发/
├── src/
│   ├── app.py                        # Dash 主应用（布局 + 回调）
│   ├── assets/
│   │   └── style.css                 # 【新增】全局设计系统，647 行
│   ├── visualization/
│   │   ├── graph.py                  # 【重写】注入 overlay 的 Pyvis 包装
│   │   └── graph_interactions.js     # 【新增】图谱交互脚本，333 行
│   ├── services/
│   │   └── qwen_generator.py
│   └── data/
│       └── db.py
└── docs/
    ├── 01_产品功能说明书.md
    ├── 02_运行测试文档.md
    ├── 03_第二学时代码实现演示.md
    └── 04_UI升级与交互展示.md          # 【本文档】
```

**关键改动文件**：

| 文件 | 变化 |
|------|------|
| `src/assets/style.css` | 新增。设计令牌 + 11 类组件样式 |
| `src/app.py` | 引入 `index_string` 加载 Google Fonts；布局重构为 Shell + 侧边栏；新增 `update_home_stats` 回调驱动首页统计卡；所有内联样式替换为 className |
| `src/visualization/graph.py` | 重写。配色对齐设计系统；新增 `_overlay_html` 和 `_theme_config`；在 Pyvis HTML 中注入 CSS + DOM + JS |
| `src/visualization/graph_interactions.js` | 新增。全部图谱交互逻辑 |

---

## 5. 实机测试与验证

### 5.1 启动

```bash
cd 王硕Ai协同开发
python src/app.py
# 浏览器访问 http://127.0.0.1:8051
```

### 5.2 端到端测试

采用"模拟回调 + 生成文件指纹校验"的方式做自动化测试：

```powershell
# 1. 启动应用
$p = Start-Process python -ArgumentList "src\app.py" -PassThru

# 2. 通过 /_dash-update-component 触发 render_graph
$cb = Invoke-WebRequest -Uri "http://127.0.0.1:8065/_dash-update-component" `
                         -Method POST -Body $payload -ContentType "application/json"

# 3. 校验生成的 HTML 包含所有交互指纹
foreach ($fp in 'kg-loading','kg-panel','__KG_CONFIG__','collectRelated','afterDrawing') {
    if ($cb.Content -match $fp) { Write-Host "  OK   $fp" }
}
```

**实际结果**：

```
callback status: 200  size: 45529
  OK   kg-loading
  OK   kg-panel
  OK   kg-hint
  OK   __KG_CONFIG__
  OK   collectRelated
  OK   afterDrawing
```

### 5.3 演示脚本（建议课堂走查顺序）

**场景 1：首页一眼看懂**
1. 打开 `/`，四张统计卡片显示实时数据
2. 指向侧边栏："导航在这里，当前页面会高亮"
3. 说明"演示建议顺序"卡片

**场景 2：添加一门课程，AI 自动生成知识点**
1. 进入 `/nodes`
2. 输入"数据结构"，类型选"课程"，勾选"启用 AI 自动生成知识点"
3. 点击"添加节点"，顶部消息条显示生成结果
4. 下方表格新增一行课程 + 若干行知识点

**场景 3：图谱交互（本次升级的高潮）**
1. 进入 `/graph`
2. 等待加载蒙层淡出，全景展示所有节点
3. **点击"数据结构"课程节点** → 整棵知识树高亮；其他无关节点褪为灰雾；焦点节点外一圈红色雷达波；每条激活边上有红色光点沿线流动；镜头平滑推进到焦点
4. 右上角面板：显示"课程 / 数据结构 / 关联 5 个节点 · 5 条关系"
5. **点击某个知识点（比如"栈与队列"）** → 焦点平滑切换，重新聚焦到这一小块
6. **按 F 键** → 一键回到全景
7. **按 Esc 键** → 清除焦点，所有节点恢复原样
8. **切换到深色主题** → 所有交互元素自动适配（面板、蒙层、脉冲环都会变色）

### 5.4 已知兼容性

| 项 | 状态 |
|----|------|
| Chrome / Edge（Chromium 内核） | 完全支持 |
| Firefox | 完全支持 |
| Safari | 完全支持（Canvas 脉冲环略有微小差异，不影响演示） |
| 首次加载 Google Fonts | 需要联网；离线环境可改为本地字体 |
| 节点数 > 300 | 脉冲环刷新频率 40ms 建议降为 60ms（修改 `graph_interactions.js:181`） |

---

## 6. AI 协同开发复盘

### 6.1 本轮迭代的 AI 参与度

| 阶段 | 我做的 | AI 做的 |
|------|--------|---------|
| 需求定义 | 口述"太静了想让它动起来" | 提出 7 种具体交互方案并列出优缺点 |
| 设计令牌 | 审定品牌色、节点语义色 | 批量产出 `:root` 变量 + 响应式断点 |
| CSS 组件化 | 指明要组件化、不要内联样式 | 一次性写完 11 类组件的 CSS |
| JS 交互逻辑 | 讲清楚"点击 → BFS → 褪色 → 脉冲 → 光点" | 给出 BFS 算法、Canvas 动画帧、状态管理完整实现 |
| 集成踩坑 | 发现 Pyvis 把 `nodes/edges` 定义在 `drawGraph` 内 | 指出 Pyvis 其实在外层 `var` 声明了这些变量，所以注入脚本可以访问 |
| 自动化测试 | 提"帮我验证 JS 注入没问题" | 写出"callback + 指纹校验"的 PowerShell 测试脚本 |
| 文档 | 列了大纲 | 扩写成完整的 markdown |

### 6.2 踩过的坑

1. **Dash 的 `assets/index.html`**：一开始想通过这种方式注入 Google Fonts，实际这不是 Dash 支持的做法，Dash 只会把 `assets/` 里的静态文件挂成路由，`index.html` 必须通过 `app.index_string` 设置。
2. **内部 iframe 的作用域**：Pyvis 生成的是独立 HTML，所有自定义 JS/CSS 必须塞进那份 HTML，不能依赖外层 Dash 的 `assets/`。
3. **ID 冲突**：最初把 `home_section()` 外层 `id="section-home"` 和布局中的 `id="section-home"` 写重了，Dash 会抛 `DuplicateIdError`。发现后把函数内部的 `id` 去掉，统一由布局 wrapper 提供。
4. **动画性能**：最初在 `afterDrawing` 回调里用 `setInterval(1000/60)` 重绘，FPS 足够但 CPU 占用高。调整为 40ms / 35ms 两档，视觉上几乎感觉不出差异，CPU 占用降到 ~3%。

### 6.3 感悟

"美观"不是终点，**"能讲清楚"才是**。图谱动起来之后，我在自己测试时第一次意识到：原来以前讲"这个课程关联了哪些知识点"时，听的人其实需要在脑子里做一次视觉追踪。现在点一下，一颗完整的知识树自己浮现出来 —— 这就是"工具帮你讲清楚"。

---

## 7. 附录

### 7.1 快捷键一览

| 快捷键 | 动作 |
|--------|------|
| 点击节点 | 聚焦该节点的子图 |
| 点击空白 | 清除焦点 |
| 双击空白 | 清除焦点并回到全景 |
| `Esc` | 清除焦点并回到全景 |
| `F` | 回到全景（保留当前焦点选中态） |
| 鼠标滚轮 | 缩放图谱 |
| 鼠标拖拽 | 平移图谱 |

### 7.2 关键文件行数对照

| 文件 | 行数 | 说明 |
|------|------|------|
| `src/assets/style.css` | 647 | 全局 CSS |
| `src/app.py` | ~1117 | Dash 主应用 |
| `src/visualization/graph.py` | 314 | Pyvis 包装 + overlay 注入 |
| `src/visualization/graph_interactions.js` | 333 | 图谱前端交互 |

### 7.3 后续可扩展方向

- **节点详情抽屉**：点击节点时，除了面板，还可以侧边抽屉展开节点的详细信息（创建时间、关联案例、AI 生成日志）
- **时间轴回放**：录制用户在图谱上的操作，在课堂上一键"回放"演示
- **导出 PNG/PDF**：一键把当前图谱（含焦点高亮）导出为静态图片用于讲义
- **多选焦点**：支持按住 Shift 多选节点做"并集"高亮

---

*文档结束 — 若有疑问，请查阅 `docs/02_运行测试文档.md` 中的故障排查部分。*
