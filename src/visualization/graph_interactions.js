/* =========================================================
   graph-interactions.js — injected into the pyvis iframe
   Runs INSIDE the vis-network document after `network`,
   `nodes`, `edges` are defined by pyvis.
   ========================================================= */

(function () {
  if (typeof network === 'undefined' || typeof nodes === 'undefined' || typeof edges === 'undefined') {
    return;
  }

  var CFG = window.__KG_CONFIG__ || {};
  var DIM_OPACITY = 0.14;
  var FOCUS_BORDER = '#e11d48';
  var COURSE_GLOW = '#f59e0b';        // amber used to spotlight ancestor courses
  var PULSE_COLOR = 'rgba(225, 29, 72, 0.55)';
  var PACKET_COLOR = '#e11d48';

  // ---------- Adjacency ----------
  var adjacency = {};
  var reverseAdj = {};
  edges.get().forEach(function (e) {
    (adjacency[e.from] = adjacency[e.from] || []).push({ to: e.to, eid: e.id });
    (reverseAdj[e.to] = reverseAdj[e.to] || []).push({ to: e.from, eid: e.id });
  });

  // snapshot original styles so we can restore on reset
  var originalNodes = {};
  nodes.get().forEach(function (n) {
    originalNodes[n.id] = {
      color: JSON.parse(JSON.stringify(n.color || {})),
      borderWidth: n.borderWidth,
      size: n.size,
      font: JSON.parse(JSON.stringify(n.font || {})),
      shadow: n.shadow,
      hidden: !!n.hidden,
      kgNodeType: n.kgNodeType,
      kgIsCourse: !!n.kgIsCourse,
      kgDepth: (typeof n.kgDepth === 'number') ? n.kgDepth : -1
    };
  });
  var originalEdges = {};
  edges.get().forEach(function (e) {
    originalEdges[e.id] = {
      color: JSON.parse(JSON.stringify(e.color || {})),
      width: e.width,
      dashes: e.dashes || false,
      hidden: !!e.hidden
    };
  });

  // ---------- Loading overlay ----------
  var loading = document.getElementById('kg-loading');
  network.once('stabilizationIterationsDone', function () {
    if (loading) { loading.classList.add('is-hidden'); setTimeout(function(){ loading.style.display='none'; }, 500); }
    // gentle fit after stabilisation
    try { network.fit({ animation: { duration: 600, easingFunction: 'easeInOutQuad' } }); } catch (_) {}
  });
  // fallback in case no stabilisation event fires
  setTimeout(function () {
    if (loading && !loading.classList.contains('is-hidden')) {
      loading.classList.add('is-hidden');
      setTimeout(function(){ loading.style.display='none'; }, 500);
    }
  }, 3500);

  // ---------- Subtree / ancestor traversal ----------
  //
  // collectDescendants: every node reachable from `rootId` via outgoing edges
  // (unlimited depth). Used both for "click course → expand entire subtree"
  // and for "click a KP → show its own full subtree beneath it".
  function collectDescendants(rootId) {
    var out = { nodes: {}, edges: {} };
    out.nodes[rootId] = true;
    var queue = [rootId];
    var seen = {};
    seen[rootId] = true;
    while (queue.length) {
      var cur = queue.shift();
      (adjacency[cur] || []).forEach(function (link) {
        out.edges[link.eid] = true;
        if (!seen[link.to]) {
          seen[link.to] = true;
          out.nodes[link.to] = true;
          queue.push(link.to);
        }
      });
    }
    return out;
  }

  // collectAncestorChain: walk UPWARD along reverse edges, gathering the path
  // from the current node all the way to its course root(s). Returns the set
  // of ancestor node ids plus the set of edges ON that path.
  function collectAncestorChain(rootId) {
    var out = { nodes: {}, edges: {}, courses: {} };
    var queue = [rootId];
    var seen = {};
    seen[rootId] = true;
    while (queue.length) {
      var cur = queue.shift();
      var meta = originalNodes[cur];
      if (meta && meta.kgIsCourse) {
        out.courses[cur] = true;
      }
      (reverseAdj[cur] || []).forEach(function (link) {
        // `link.to` is the parent id (we indexed reverseAdj by .to earlier).
        out.edges[link.eid] = true;
        if (!seen[link.to]) {
          seen[link.to] = true;
          out.nodes[link.to] = true;
          queue.push(link.to);
        }
      });
    }
    return out;
  }

  // collectRelated: what to show when a node is clicked.
  //
  //   - Course node → the entire subtree below it (full depth).
  //   - Any other node → ancestor chain up to course + its own subtree.
  //
  // The returned object has:
  //   nodes[id]       → true for every node to REVEAL
  //   edges[eid]      → true for every edge to REVEAL
  //   ancestors[id]   → subset of `nodes` that sits on the ancestor chain
  //   courses[id]     → ancestor courses (to be amber-glowed)
  function collectRelated(rootId) {
    var meta = originalNodes[rootId] || {};
    var isCourse = !!meta.kgIsCourse;

    var subtree = collectDescendants(rootId);
    var result = {
      nodes: {}, edges: {},
      ancestors: {}, courses: {}
    };
    Object.keys(subtree.nodes).forEach(function (k) { result.nodes[k] = true; });
    Object.keys(subtree.edges).forEach(function (k) { result.edges[k] = true; });
    result.nodes[rootId] = true;

    if (isCourse) {
      result.courses[rootId] = true;
    } else {
      var chain = collectAncestorChain(rootId);
      Object.keys(chain.nodes).forEach(function (k) {
        result.nodes[k] = true;
        result.ancestors[k] = true;
      });
      Object.keys(chain.edges).forEach(function (k) { result.edges[k] = true; });
      Object.keys(chain.courses).forEach(function (k) {
        result.courses[k] = true;
        result.ancestors[k] = true;
      });
    }
    return result;
  }

  // ---------- Focus / reset ----------
  var pulseTimer = null;
  var packetTimer = null;
  var focusedId = null;

  function clearAnimations() {
    if (pulseTimer) { clearInterval(pulseTimer); pulseTimer = null; }
    if (packetTimer) { clearInterval(packetTimer); packetTimer = null; }
    network.setSelection({ nodes: [], edges: [] });
  }

  function resetStyles() {
    var nodeUpdates = [];
    nodes.get().forEach(function (n) {
      var o = originalNodes[n.id];
      if (!o) return;
      nodeUpdates.push({
        id: n.id,
        color: o.color,
        borderWidth: o.borderWidth,
        size: o.size,
        font: o.font,
        shadow: o.shadow,
        hidden: o.hidden,          // back to the depth-filtered default
        physics: !o.hidden,        // keep physics aligned with visibility
        opacity: 1
      });
    });
    nodes.update(nodeUpdates);

    var edgeUpdates = [];
    edges.get().forEach(function (e) {
      var o = originalEdges[e.id];
      if (!o) return;
      edgeUpdates.push({
        id: e.id,
        color: o.color,
        width: o.width,
        dashes: o.dashes,
        hidden: o.hidden
      });
    });
    edges.update(edgeUpdates);
  }

  function dimUnrelated(related) {
    var nodeUpdates = [];
    nodes.get().forEach(function (n) {
      var o = originalNodes[n.id];
      if (!o) return;
      if (related.nodes[n.id]) {
        // focused / related: reveal + boost
        var isRoot = (n.id === focusedId);
        var isAncestorCourse = !!related.courses[n.id];
        var isAncestor = !!related.ancestors[n.id];
        var borderColor;
        if (isRoot)             borderColor = FOCUS_BORDER;
        else if (isAncestorCourse) borderColor = COURSE_GLOW;
        else                    borderColor = (o.color && o.color.border) || '#4f46e5';

        var borderWidth;
        if (isRoot)             borderWidth = 4;
        else if (isAncestorCourse) borderWidth = 5;   // thickest: that's the course we want to spotlight
        else if (isAncestor)    borderWidth = 3;
        else                    borderWidth = 3;

        var sizeBoost;
        if (isRoot)             sizeBoost = 10;
        else if (isAncestorCourse) sizeBoost = 12;
        else if (isAncestor)    sizeBoost = 6;
        else                    sizeBoost = 3;

        nodeUpdates.push({
          id: n.id,
          hidden: false,                // ensure revealed
          physics: true,                // re-enable physics so it gets laid out
          color: {
            background: (o.color && o.color.background) || '#6366f1',
            border: borderColor,
            highlight: o.color && o.color.highlight
          },
          borderWidth: borderWidth,
          size: (o.size || 22) + sizeBoost,
          font: Object.assign({}, o.font, {
            color: (o.font && o.font.color) || CFG.fontColor,
            bold: isAncestorCourse || isRoot
          }),
          opacity: 1,
          shadow: isAncestorCourse
            ? { enabled: true, color: COURSE_GLOW, size: 22, x: 0, y: 0 }
            : (o.shadow || undefined)
        });
      } else {
        // Unrelated: dim them AND keep them hidden if they were hidden
        // originally, so the user sees only the focused branch cleanly.
        nodeUpdates.push({
          id: n.id,
          hidden: o.hidden,             // restore the initial hidden flag
          physics: !o.hidden,
          color: { background: CFG.dimBg, border: CFG.dimBorder },
          borderWidth: 1,
          size: Math.max(10, (o.size || 20) - 6),
          font: Object.assign({}, o.font, { color: CFG.dimFont }),
          opacity: DIM_OPACITY + 0.08
        });
      }
    });
    nodes.update(nodeUpdates);

    var edgeUpdates = [];
    edges.get().forEach(function (e) {
      var oe = originalEdges[e.id];
      if (related.edges[e.id]) {
        edgeUpdates.push({
          id: e.id,
          hidden: false,
          color: { color: FOCUS_BORDER, highlight: FOCUS_BORDER, opacity: 0.9 },
          width: 2.4,
          dashes: false
        });
      } else {
        edgeUpdates.push({
          id: e.id,
          hidden: oe ? oe.hidden : false,
          color: { color: CFG.dimEdge, opacity: DIM_OPACITY },
          width: 0.8,
          dashes: [2, 6]
        });
      }
    });
    edges.update(edgeUpdates);
  }

  // ---------- Pulse rings around focused node ----------
  function startPulse(nodeId) {
    // Pulse itself has no side effect beyond keeping focus drawn; the
    // actual ring painting happens in the afterDrawing hook below.
    // Redraw is driven by startPackets() when there are active edges,
    // otherwise we run our own slower heartbeat.
    if (pulseTimer) return;
    pulseTimer = setInterval(function () {
      // Only redraw from here if packetTimer isn't already driving it,
      // to avoid double-redraws and getPositions duplication.
      if (!packetTimer) {
        try { network.redraw(); } catch (e) {}
      }
    }, 80);
  }

  network.on('afterDrawing', function (ctx) {
    if (focusedId === null) return;
    var pos = network.getPositions([focusedId])[focusedId];
    if (!pos) return;
    var t = (Date.now() % 1800) / 1800;  // 0..1
    for (var i = 0; i < 2; i++) {
      var p = (t + i * 0.5) % 1;
      var radius = 26 + p * 60;
      var alpha = (1 - p) * 0.55;
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, radius, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(225, 29, 72, ' + alpha.toFixed(3) + ')';
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }
  });

  // ---------- Light packets along focused edges ----------
  // Performance notes: earlier versions redrew every 35ms and called
  // network.getPositions() TWICE per edge per frame. For a course with
  // ~40 related edges that meant ~2280 getPositions calls/sec, which
  // pegged the main thread and made the graph look frozen after a
  // course click. We now:
  //   1. cap the number of animated edges (too many packets is visual
  //      noise anyway — keep it to the ancestor chain + 1-hop children)
  //   2. batch positions with a single getPositions() per frame
  //   3. drop redraw cadence to 50ms (20 fps) which is plenty for a
  //      gentle shimmer
  var MAX_PACKET_EDGES = 24;
  var activeEdges = [];
  function startPackets(relatedEdges) {
    var keys = Object.keys(relatedEdges);
    activeEdges = keys.length > MAX_PACKET_EDGES
      ? keys.slice(0, MAX_PACKET_EDGES)
      : keys;
    if (!activeEdges.length) return;
    packetTimer = setInterval(function () {
      try { network.redraw(); } catch (_) {}
    }, 50);
  }

  network.on('afterDrawing', function (ctx) {
    if (!activeEdges.length) return;
    // Collect unique endpoint node ids once, then ask vis-network for
    // every position in a single call (much cheaper than N*2 individual
    // getPositions calls).
    var endpointSet = {};
    var edgeObjs = [];
    for (var i = 0; i < activeEdges.length; i++) {
      var edge = edges.get(activeEdges[i]);
      if (!edge) continue;
      edgeObjs.push(edge);
      endpointSet[edge.from] = true;
      endpointSet[edge.to] = true;
    }
    var endpoints = Object.keys(endpointSet);
    if (!endpoints.length) return;
    var positions = network.getPositions(endpoints);
    var t = (Date.now() % 1400) / 1400;
    for (var j = 0; j < edgeObjs.length; j++) {
      var e = edgeObjs[j];
      var a = positions[e.from];
      var b = positions[e.to];
      if (!a || !b) continue;
      var x = a.x + (b.x - a.x) * t;
      var y = a.y + (b.y - a.y) * t;
      ctx.beginPath();
      ctx.arc(x, y, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = PACKET_COLOR;
      ctx.shadowColor = PACKET_COLOR;
      ctx.shadowBlur = 12;
      ctx.fill();
      ctx.shadowBlur = 0;
    }
  });

  // ---------- Info panel ----------
  var panel = document.getElementById('kg-panel');

  function showPanel(node, related) {
    if (!panel) return;
    var relatedNodeCount = Object.keys(related.nodes).length - 1; // exclude self
    var relatedEdgeCount = Object.keys(related.edges).length;
    var ancestorCount = Object.keys(related.ancestors || {}).length;
    var nodeType = (node.title || '').split('·')[0].trim() || '节点';
    var meta = originalNodes[node.id] || {};
    var isCourse = !!meta.kgIsCourse;

    var courseNames = Object.keys(related.courses || {}).map(function (cid) {
      var cn = nodes.get(parseInt(cid, 10));
      return cn ? cn.label : null;
    }).filter(Boolean);

    var kicker = isCourse
      ? '已聚焦课程 · 展开完整知识树'
      : (ancestorCount > 0
          ? '已聚焦知识点 · 显示祖先链 + 下属子树'
          : '已聚焦节点');

    var ancestorLine = courseNames.length
      ? '<div class="kg-panel-meta">所属课程：<b>' + escapeHtml(courseNames.join(' / ')) + '</b></div>'
      : '';

    // AI buttons: shown only for non-course leaf knowledge points
    var aiButtonsHtml = '';
    if (!isCourse) {
      aiButtonsHtml =
        '<div class="kg-panel-actions" style="margin-top:10px;">' +
          '<button class="kg-btn is-ai" id="kg-ai-explain-btn">📖 AI 讲解</button>' +
          '<button class="kg-btn is-ai" id="kg-ai-example-btn">📝 AI 例题</button>' +
        '</div>';
    }

    panel.innerHTML =
      '<div class="kg-panel-head">' +
        '<div class="kg-panel-kicker">' + escapeHtml(kicker) + '</div>' +
      '</div>' +
      '<div class="kg-panel-type">' + escapeHtml(nodeType) + '</div>' +
      '<div class="kg-panel-title">' + escapeHtml(node.label || '') + '</div>' +
      ancestorLine +
      '<div class="kg-panel-stats">' +
        '<div class="kg-panel-stat"><div class="v">' + relatedNodeCount + '</div><div class="l">关联节点</div></div>' +
        '<div class="kg-panel-stat"><div class="v">' + relatedEdgeCount + '</div><div class="l">关联关系</div></div>' +
      '</div>' +
      aiButtonsHtml +
      '<div class="kg-panel-actions">' +
        '<button class="kg-btn" id="kg-fit">回到全景</button>' +
        '<button class="kg-btn is-primary" id="kg-reset">重置</button>' +
      '</div>';
    panel.classList.add('is-visible');
    var btnFit = document.getElementById('kg-fit');
    var btnReset = document.getElementById('kg-reset');
    if (btnFit) btnFit.onclick = function () { fitAll(); };
    if (btnReset) btnReset.onclick = function () { clearFocus(); };

    // Wire up AI buttons — send postMessage to parent Dash app
    var btnExplain = document.getElementById('kg-ai-explain-btn');
    var btnExample = document.getElementById('kg-ai-example-btn');
    if (btnExplain) btnExplain.onclick = function () { requestAIContent('explain', node.label || ''); };
    if (btnExample) btnExample.onclick = function () { requestAIContent('example', node.label || ''); };
  }

  function hidePanel() { if (panel) panel.classList.remove('is-visible'); }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c];
    });
  }

  // ---------- High-level actions ----------
  function focusNode(nodeId) {
    var node = nodes.get(nodeId);
    if (!node) return;
    clearAnimations();
    focusedId = nodeId;
    var related = collectRelated(nodeId);
    dimUnrelated(related);
    startPulse(nodeId);
    startPackets(related.edges);
    showPanel(node, related);

    // Note: do NOT call network.stabilize() here.
    // dimUnrelated() only changes styles (color/dashes), it does not add/remove
    // nodes, so a physics restart would just make the layout jitter underneath
    // the focus animation. Let focus() handle the camera move on its own.
    try {
      network.focus(nodeId, {
        scale: 1.15,
        animation: { duration: 650, easingFunction: 'easeInOutCubic' }
      });
    } catch (_) {}
  }

  function clearFocus() {
    focusedId = null;
    activeEdges = [];
    clearAnimations();
    resetStyles();
    hidePanel();
    network.redraw();
  }

  function fitAll() {
    try { network.fit({ animation: { duration: 650, easingFunction: 'easeInOutCubic' } }); } catch (_) {}
  }

  // ---------- AI content requests (postMessage to parent Dash app) ----------
  function requestAIContent(action, pointName) {
    if (!pointName) return;
    // Hide the info panel while AI is working
    hidePanel();
    // Show status indicator
    var status = document.getElementById('kg-ai-status');
    var statusText = document.getElementById('kg-ai-status-text');
    if (status && statusText) {
      statusText.textContent = action === 'explain'
        ? 'AI 正在讲解「' + pointName + '」...'
        : 'AI 正在生成「' + pointName + '」考研例题...';
      status.classList.add('is-active');
    }
    // Notify parent Dash app
    try {
      window.parent.postMessage({
        type: 'kg-ai-request',
        action: action,
        course: pointName
      }, '*');
    } catch (_) {}
  }

  // Close AI overlay
  var aiOverlay = document.getElementById('kg-ai-overlay');
  var aiCloseBtn = document.getElementById('kg-ai-close');
  if (aiCloseBtn) {
    aiCloseBtn.onclick = function () {
      if (aiOverlay) aiOverlay.classList.remove('is-active');
      // Also hide status indicator
      var status = document.getElementById('kg-ai-status');
      if (status) status.classList.remove('is-active');
    };
  }
  if (aiOverlay) {
    aiOverlay.onclick = function (e) {
      // Close when clicking backdrop (outside the card)
      if (e.target === aiOverlay) {
        aiOverlay.classList.remove('is-active');
        var status = document.getElementById('kg-ai-status');
        if (status) status.classList.remove('is-active');
      }
    };
  }

  // Listen for messages FROM parent (e.g., to show results or close loading)
  window.addEventListener('message', function (ev) {
    var data = ev.data;
    if (!data || typeof data !== 'object') return;
    if (data.type === 'kg-ai-result') {
      // Hide status indicator
      var status = document.getElementById('kg-ai-status');
      if (status) status.classList.remove('is-active');
      // Show overlay with results
      var overlay = document.getElementById('kg-ai-overlay');
      var titleEl = document.getElementById('kg-ai-title');
      var explanationEl = document.getElementById('kg-ai-explanation');
      var exampleEl = document.getElementById('kg-ai-example');
      if (titleEl) titleEl.textContent = data.title || '';
      if (explanationEl) explanationEl.innerHTML = data.explanation || '(无内容)';
      if (exampleEl) exampleEl.innerHTML = data.example || '(无内容)';
      if (overlay) overlay.classList.add('is-active');
      // Trigger KaTeX rendering if available
      if (typeof renderMathInElement === 'function') {
        try {
          renderMathInElement(overlay, {
            delimiters: [
              {left: '$$', right: '$$', display: true},
              {left: '$', right: '$', display: false}
            ]
          });
        } catch (_) {}
      }
    }
  });

  // ---------- Events ----------
  network.on('click', function (params) {
    if (params.nodes && params.nodes.length) {
      focusNode(params.nodes[0]);
    } else {
      // click on empty canvas -> reset
      if (focusedId !== null) clearFocus();
    }
  });

  network.on('doubleClick', function (params) {
    if (!params.nodes || !params.nodes.length) {
      clearFocus();
      fitAll();
    }
  });

  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') { clearFocus(); fitAll(); }
    else if (ev.key === 'f' || ev.key === 'F') { fitAll(); }
  });

  // ---------- Subtle entrance: fade nodes in ----------
  var entranceFrom = Date.now();
  network.on('afterDrawing', function () {
    var dt = Date.now() - entranceFrom;
    if (dt > 650) return; // entrance lasts ~650ms
    // Force redraw during entrance window so nodes interpolate
    if (dt < 640) network.redraw();
  });
})();
