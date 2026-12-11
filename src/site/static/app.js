/* ChainScope 静态站交互逻辑（原生 JS，无外部依赖）
 * 数据源：assets/data.js 注入的 window.CHAIN_DATA / window.WORKFLOW_DATA
 * 算法：assets/sim.js 的 ChainSim.propagateShock（与 Python 引擎一致）
 */
(function () {
  "use strict";

  function esc(x) {
    return String(x).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function signed(x, suffix) {
    const v = Number(x);
    return (v > 0 ? "+" : "") + v.toFixed(2) + (suffix || "");
  }

  /* ---------- 1. 冲击传导模拟器 ---------- */
  function initSimulator() {
    const data = window.CHAIN_DATA;
    if (!data || !window.ChainSim) return;
    const graph = { nodes: data.nodes, edges: data.edges };
    const originSel = document.getElementById("sim-origin");
    const shockInput = document.getElementById("sim-shock");
    const shockVal = document.getElementById("sim-shock-val");
    const hopsSel = document.getElementById("sim-hops");
    const minwSel = document.getElementById("sim-minw");
    const out = document.getElementById("sim-output");
    if (!originSel || !out) return;

    originSel.innerHTML = data.nodes
      .map(function (n) {
        return '<option value="' + esc(n.id) + '"' + (n.id === "hyperscalers" ? " selected" : "") + ">" + esc(n.name) + "</option>";
      })
      .join("");

    function render() {
      const origin = originSel.value;
      const shock = Number(shockInput.value);
      const hops = Number(hopsSel.value);
      const minw = Number(minwSel.value);
      shockVal.textContent = signed(shock, "%");
      const impacts = window.ChainSim.propagateShock(graph, origin, shock, hops, minw);
      const maxAbs = Math.max.apply(null, Object.values(impacts).map(Math.abs).concat([0.01]));
      const rows = data.nodes
        .filter(function (n) { return Object.prototype.hasOwnProperty.call(impacts, n.id); })
        .sort(function (a, b) { return Math.abs(impacts[b.id]) - Math.abs(impacts[a.id]); })
        .map(function (n) {
          const v = impacts[n.id];
          const width = (Math.abs(v) / maxAbs) * 50;
          const cls = v >= 0 ? "pos" : "neg";
          const style = v >= 0 ? "width:" + width + "%" : "width:" + width + "%";
          return (
            '<div class="sim-row"><span>' + esc(n.name) + "</span>" +
            '<div class="sim-track"><span class="zero"></span><span class="sim-bar ' + cls + '" style="' + style + '"></span></div>' +
            '<span class="sim-val">' + signed(v, "%") + "</span></div>"
          );
        })
        .join("");
      out.innerHTML =
        '<p class="muted">以 <b>' + esc(origin) + "</b> 变动 " + signed(shock, "%") + " 为冲击，最多传导 " + hops +
        " 跳，截断单条权重 &lt;" + Math.round(minw * 100) + "% 的边。右侧数值为相对冲击前的涨跌幅测算。</p>" +
        '<div class="sim-bars">' + rows + "</div>";
    }

    [originSel, shockInput, hopsSel, minwSel].forEach(function (el) {
      el.addEventListener("input", render);
      el.addEventListener("change", render);
    });
    render();
  }

  /* ---------- 2. 可点击产业链图谱 ---------- */
  function initChainMap() {
    const data = window.CHAIN_DATA;
    const panel = document.getElementById("node-detail");
    if (!data || !panel) return;
    const divByNode = {};
    data.divergence.forEach(function (d) { divByNode[d.node_id] = d; });

    function selectNode(id) {
      const node = data.nodes.find(function (n) { return n.id === id; });
      if (!node) return;
      document.querySelectorAll(".chain-node").forEach(function (g) {
        g.classList.toggle("active", g.getAttribute("data-id") === id);
      });
      document.querySelectorAll(".edge-path").forEach(function (p) {
        const key = p.getAttribute("data-edge");
        const parts = key.split("->");
        p.classList.toggle("hl", parts[0] === id || parts[1] === id);
      });

      const d = divByNode[id] || { actual_pct: 0, explained_pct: 0, residual_pp: 0, flagged: false };
      const incoming = data.edges.filter(function (e) { return e.to === id; });
      const outgoing = data.edges.filter(function (e) { return e.from === id; });
      const events = data.events.filter(function (e) { return e.node_id === id; });

      function edgeList(list, otherKey, arrow) {
        if (!list.length) return "<li>无</li>";
        return list.map(function (e) {
          return "<li>" + arrow + " <b>" + esc(e[otherKey]) + "</b>（" + Math.round(Number(e.value_share) * 100) + "%）" +
            '<br><small class="muted">' + esc(e.basis) + "</small></li>";
        }).join("");
      }
      const evHtml = events.length
        ? "<ul>" + events.map(function (e) {
            return "<li><span class='badge'>重大性 " + esc(e.materiality) + "</span> " + esc(e.summary) + "</li>";
          }).join("") + "</ul>"
        : "<p class='muted'>本周无映射事件。</p>";

      panel.innerHTML =
        '<div class="detail-grid">' +
        "<div><h3>" + esc(node.name) + ' <span class="badge">' + esc(node.id) + "</span></h3>" +
        "<p><b>成分股：</b>" + node.tickers.map(function (t) { return '<span class="badge">' + esc(t) + "</span>"; }).join("") + "</p>" +
        "<p><b>窗口期实际：</b>" + signed(d.actual_pct, "%") + "　<b>模型可解释：</b>" + signed(d.explained_pct, "%") +
        "　<b>残差：</b>" + signed(d.residual_pp, "pp") +
        (d.flagged ? ' <span class="badge fail">已触发辩论候选</span>' : "") + "</p>" +
        "<h4>关联事件（W50）</h4>" + evHtml + "</div>" +
        "<div><h4>上游采购流向（本节点支出 → 谁）</h4><ul>" + edgeList(outgoing, "to", "→") + "</ul>" +
        "<h4>下游需求来源（谁 → 本节点）</h4><ul>" + edgeList(incoming, "from", "←") + "</ul></div>" +
        "</div>";
    }

    document.querySelectorAll(".chain-node").forEach(function (g) {
      g.addEventListener("click", function () { selectNode(g.getAttribute("data-id")); });
    });
    selectNode("neocloud");
  }

  /* ---------- 3. 工作流逐步回放器 ---------- */
  function initStepper() {
    const wf = window.WORKFLOW_DATA;
    const buttons = document.querySelectorAll(".step-btn");
    const panels = document.querySelectorAll(".step-panel");
    if (!wf || !buttons.length) return;
    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        const target = btn.getAttribute("data-step");
        buttons.forEach(function (b) { b.classList.toggle("active", b === btn); });
        panels.forEach(function (p) { p.classList.toggle("active", p.id === target); });
      });
    });

    const s1 = document.getElementById("step-1");
    if (s1) {
      s1.querySelector(".step-body").innerHTML =
        "<p>Monitor Agent 将 <b>" + wf.feed_count + "</b> 条原始事件映射为 <b>" + wf.events.length + "</b> 条结构化事件（重大性 ≥4 共 " +
        wf.events.filter(function (e) { return e.materiality >= wf.rules.materiality_min; }).length + " 条）：</p>" +
        "<table><thead><tr><th>编号</th><th>节点</th><th>类型</th><th>重大性</th><th>置信度</th><th>判断摘要</th></tr></thead><tbody>" +
        wf.events.map(function (e) {
          return "<tr><td>" + esc(e.raw_id) + "</td><td>" + esc(e.node_id) + "</td><td>" + esc(e.event_type) +
            '</td><td class="num">' + esc(e.materiality) + "</td><td>" + esc(e.confidence) + "</td><td>" + esc(e.summary) + "</td></tr>";
        }).join("") + "</tbody></table>";
    }

    const s2 = document.getElementById("step-2");
    if (s2) {
      s2.querySelector(".step-body").innerHTML =
        "<p>控制器按确定性规则判定（agent 无权修改阈值）：重大性 ≥ <b>" + wf.rules.materiality_min +
        "</b> 或背离残差 ≥ <b>" + wf.rules.divergence_threshold_pp + "pp</b>（锚点 <b>" + esc(wf.rules.divergence_origin) + "</b>）。</p>" +
        '<p>命中事件触发 <b>' + wf.event_triggers.length + '</b> 条；命中背离触发 <b>' + wf.divergence_flags.length +
        '</b> 个节点；按 <code>topic_node=auto</code> 选中残差绝对值最大的 <b>' + esc(wf.debate_topic) + "</b> 进入辩论。</p>" +
        "<table><thead><tr><th>背离触发节点</th><th>实际</th><th>可解释</th><th>残差</th></tr></thead><tbody>" +
        wf.divergence_flags.map(function (f) {
          return "<tr><td>" + esc(f.node_name) + '</td><td class="num">' + signed(f.actual_pct, "%") +
            '</td><td class="num">' + signed(f.explained_pct, "%") + '</td><td class="num">' + signed(f.residual_pp, "pp") + "</td></tr>";
        }).join("") + "</tbody></table>";
    }

    const s4 = document.getElementById("step-4");
    if (s4) {
      s4.querySelector(".step-body").innerHTML =
        "<p>双方 brief 只引用引擎快照数值（不自行计算），每方 ≥3 独立来源，并须写明本方 caveats：</p>" +
        '<div class="debate"><div class="side bull"><h3>多方 · Bull</h3><p><b>' + esc(wf.bull.thesis) + "</b></p><p class='muted'>独立来源 4 个；caveats：" +
        esc(wf.bull.caveats) + '</p></div><div class="side bear"><h3>空方 · Bear</h3><p><b>' + esc(wf.bear.thesis) +
        "</b></p><p class='muted'>独立来源 4 个；caveats：" + esc(wf.bear.caveats) + "</p></div></div>";
    }

    const s5 = document.getElementById("step-5");
    if (s5) {
      const rows = [];
      ["bull", "bear"].forEach(function (side) {
        wf.qc[side].forEach(function (g) {
          rows.push("<tr><td>" + (side === "bull" ? "多方" : "空方") + "</td><td>" + esc(g.item) +
            '</td><td><span class="badge ' + (g.passed ? "pass" : "fail") + '">' + (g.passed ? "PASS" : "FAIL") +
            "</span></td><td>" + esc(g.detail) + "</td></tr>");
        });
      });
      s5.querySelector(".step-body").innerHTML =
        "<p>任一 gate 不通过，控制器以 <code>exit 3</code> 打回对应 agent 修正后重跑；全部通过才进入成稿。</p>" +
        "<table><thead><tr><th>对象</th><th>检查项</th><th>结果</th><th>明细</th></tr></thead><tbody>" + rows.join("") + "</tbody></table>";
    }

    const s6 = document.getElementById("step-6");
    if (s6) {
      s6.querySelector(".step-body").innerHTML =
        "<p><b>Owner：</b>" + esc(wf.approval.approver) + " · <b>批准日期：</b>" + esc(wf.approval.approved_date) +
        " · <b>状态：</b><span class='badge pass'>" + esc(wf.approval.status) + "</span></p>" +
        "<p>v1 草稿经 Owner 审阅提出 10 项事实/口径/措辞意见，全部修正后重跑为 v2（完整记录见仓库 <code>docs/reviews/2026-12-10-owner-review.md</code>）：</p>" +
        "<table><thead><tr><th>#</th><th>审阅意见</th><th>处理</th></tr></thead><tbody>" +
        wf.review_items.map(function (it, i) {
          return "<tr><td>" + (i + 1) + "</td><td>" + esc(it.issue) + "</td><td>" + esc(it.fix) + "</td></tr>";
        }).join("") + "</tbody></table>";
    }
  }

  /* ---------- 4. 参数库检索 ---------- */
  function initParamSearch() {
    const input = document.getElementById("param-search");
    const table = document.getElementById("param-table");
    if (!input || !table) return;
    input.addEventListener("input", function () {
      const q = input.value.trim().toLowerCase();
      table.querySelectorAll("tbody tr").forEach(function (r) {
        r.style.display = r.innerText.toLowerCase().indexOf(q) >= 0 ? "" : "none";
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSimulator();
    initChainMap();
    initStepper();
    initParamSearch();
  });
})();
