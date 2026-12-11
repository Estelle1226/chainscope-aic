"""静态站点生成器：把链图、参数库、W50 运行归档渲染为 GitHub Pages 就绪的 docs/。

输出 docs/index.html + docs/assets/{style.css,sim.js,app.js,data.js,divergence.png,
ChainScope_<week>.pdf} + docs/.nojekyll；docs/ 同时保留设计文档（*.md）。
若存在 data/market/live_divergence.json（由 Actions 刷新流程生成），背离看板与
图表使用最新行情重算结果；否则回退到已批准的 W50 归档。GitHub Pages 选 main+/docs。
用法：python src/site/build_site.py [--week 2026-W50]
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import yaml

from src.report.plots import render_divergence

ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = ROOT / "docs"
STATIC_DIR = Path(__file__).resolve().parent / "static"
OUT_DIR = ROOT / "output"

POSITIONS = {
    "apps": (40, 40), "hyperscalers": (300, 40), "neocloud": (580, 40),
    "odm": (60, 180), "gpu": (340, 180), "power_cooling": (600, 180),
    "networking": (60, 320), "foundry": (340, 320), "hbm": (600, 320),
    "optical": (60, 460),
}
TIER_LABELS = ["下游需求", "整机与算力", "上游制造/存储", "互联/电力"]

REVIEW_ITEMS = [
    {"issue": "黄仁勋辞职漏掉 11/23 复职反转且日期有误", "fix": "核实 11/12 辞职、11/23 复职（+31%）；重写叙事：12 月下跌主因归于宏观贴现率"},
    {"issue": "CoreWeave 新低日期与价位无法印证", "fix": "改用 11/5 $40.58（52 周新低）与 11/20 $39.51（跌破发行价），附 filing 债务本金"},
    {"issue": "GPU 抵押贷 9% 口径偏旧", "fix": "新增事件 E09 与参数 P016（新发 Meta 担保贷 7%-7.5%），区分新旧口径"},
    {"issue": "债务与持股数缺明确出处", "fix": "债务补 6/30 报告本金 355.5 亿美元（filing 口径），移除未独立坐实的持股表述"},
    {"issue": "事件窗口起点与 E07（10-22）矛盾", "fix": "事件窗口起点调整为 2026-10-20"},
    {"issue": "事件表编号与日期乱序", "fix": "报告与 PDF 表格统一按日期倒序排列"},
    {"issue": "HBM 残差舍入不一致（3.45 vs 3.44）", "fix": "修正 divergence.py：先舍入展示值再相减，统一为 +3.44pp 并加回归测试"},
    {"issue": "“本月”用词不准确", "fix": "全文改为“窗口期（2026-11-10 至 2026-12-10）”"},
    {"issue": "“建议客户”措辞偏指导性", "fix": "弱化为“可据以下三个数据点跟踪验证多空双方论点”"},
    {"issue": "引号混排", "fix": "正文引号统一"},
]


def esc(x: object) -> str:
    return html.escape(str(x), quote=True)


def render_chain_svg(nodes: list[dict], edges: list[dict]) -> str:
    names = {n["id"]: n["name"] for n in nodes}
    w, h = 180, 56
    parts = ['<svg viewBox="0 0 820 560" role="img" aria-label="AI 算力链价值量图谱">',
             '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#8aa2c8"/></marker></defs>',
             '<rect width="820" height="560" fill="#fff"/>']
    for label, y in zip(TIER_LABELS, (40, 180, 320, 460)):
        parts.append(f'<text x="806" y="{y - 8}" text-anchor="end" font-size="11" fill="#8b96a8">{esc(label)}</text>')
    for e in edges:
        x1, y1 = POSITIONS[e["from"]]
        x2, y2 = POSITIONS[e["to"]]
        sx, sy = x1 + w / 2, y1 + h / 2
        tx, ty = x2 + w / 2, y2 + h / 2
        if y1 == y2:
            d = f"M {sx} {y1 + h} C {sx} {y1 + h + 38}, {tx} {y2 + h + 38}, {tx} {y2 + h}"
            mx, my = (sx + tx) / 2, y1 + h + 26
        else:
            my_c = (y1 + h + y2) / 2
            d = f"M {sx} {y1 + h} C {sx} {my_c}, {tx} {my_c}, {tx} {y2 - 4}"
            mx, my = (sx + tx) / 2, (y1 + h + y2) / 2
        pct = round(float(e["value_share"]) * 100)
        parts.append(
            f'<path class="edge-path" data-edge="{esc(e["from"])}->{esc(e["to"])}" d="{d}" fill="none" '
            f'stroke="#8aa2c8" stroke-width="1.5" stroke-opacity="0.55" marker-end="url(#arr)"/>'
        )
        parts.append(f'<rect x="{mx - 16}" y="{my - 10}" width="32" height="16" rx="8" fill="#fff" stroke="#d5dfee" stroke-width="0.8" pointer-events="none"/>')
        parts.append(f'<text x="{mx}" y="{my + 2}" text-anchor="middle" font-size="10" fill="#203E70" pointer-events="none">{pct}%</text>')
    for n in nodes:
        x, y = POSITIONS[n["id"]]
        tickers = ", ".join(n.get("tickers", [])[:3])
        parts.append(f'<g class="chain-node" data-id="{esc(n["id"])}" tabindex="0" role="button" aria-label="{esc(names[n["id"]])}">')
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f4f7fc" stroke="#203E70" stroke-width="1.2"/>')
        parts.append(f'<text x="{x + 10}" y="{y + 22}" font-size="12" font-weight="bold" fill="#203E70" pointer-events="none">{esc(names[n["id"]])}</text>')
        parts.append(f'<text x="{x + 10}" y="{y + 42}" font-size="10" fill="#5b6575" pointer-events="none">{esc(tickers)}</text>')
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts)


def build(week: str) -> None:
    graph = yaml.safe_load((ROOT / "data/chain/chain_graph.yaml").read_text(encoding="utf-8"))
    params_doc = yaml.safe_load((ROOT / "data/chain/parameters.yaml").read_text(encoding="utf-8"))
    snap_meta = json.loads((ROOT / "data/market/price_snapshot.meta.json").read_text(encoding="utf-8"))
    run = OUT_DIR / "runs" / week
    triggers = json.loads((run / "engine/triggers.json").read_text(encoding="utf-8"))
    engine_snap = json.loads((run / "engine/engine_snapshot.json").read_text(encoding="utf-8"))
    monitor_events = json.loads((run / "agent/monitor.json").read_text(encoding="utf-8"))
    feed = json.loads((run / "inputs/feed.json").read_text(encoding="utf-8"))["events"]
    bull = json.loads((run / "agent/debate-bull.json").read_text(encoding="utf-8"))
    bear = json.loads((run / "agent/debate-bear.json").read_text(encoding="utf-8"))
    qc = json.loads((run / "qc/qc_report.json").read_text(encoding="utf-8"))
    approval = json.loads((run / "approval.json").read_text(encoding="utf-8"))

    # 若 CI 刷新流程产出了最新背离结果则优先使用，否则回退到已批准的 W50 归档
    live_path = ROOT / "data/market/live_divergence.json"
    live = json.loads(live_path.read_text(encoding="utf-8")) if live_path.exists() else None
    div_rows_data = live["rows"] if live else engine_snap["divergence_all"]
    div_window = live["window_label"] if live else "2026-11-10 至 2026-12-10"

    (SITE_DIR / "assets").mkdir(parents=True, exist_ok=True)
    for asset in ("style.css", "sim.js", "app.js"):
        shutil.copy2(STATIC_DIR / asset, SITE_DIR / "assets" / asset)
    pdf_fig, png_fig = render_divergence(div_rows_data, OUT_DIR / "figures", div_window)
    shutil.copy2(png_fig, SITE_DIR / "assets/divergence.png")
    shutil.copy2(OUT_DIR / f"ChainScope_{week}.pdf", SITE_DIR / f"assets/ChainScope_{week}.pdf")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")

    chain_payload = {
        "nodes": [{"id": n["id"], "name": n["name"], "tickers": n.get("tickers", [])} for n in graph["nodes"]],
        "edges": [
            {"from": e["from"], "to": e["to"], "value_share": e["value_share"],
             "confidence": e["confidence"], "basis": e["basis"]}
            for e in graph["edges"]
        ],
        "divergence": div_rows_data,
        "events": monitor_events,
    }
    wf_payload = {
        "rules": triggers["rules"],
        "feed_count": len(feed),
        "events": monitor_events,
        "event_triggers": triggers["event_triggers"],
        "divergence_flags": triggers["divergence_flags"],
        "debate_topic": triggers["debate_topic"],
        "bull": bull,
        "bear": bear,
        "qc": qc,
        "approval": approval,
        "review_items": REVIEW_ITEMS,
    }
    data_js = (
        "window.CHAIN_DATA = " + json.dumps(chain_payload, ensure_ascii=False) + ";\n"
        "window.WORKFLOW_DATA = " + json.dumps(wf_payload, ensure_ascii=False) + ";\n"
    )
    (SITE_DIR / "assets" / "data.js").write_text(data_js, encoding="utf-8")

    nodes, edges, params = graph["nodes"], graph["edges"], params_doc["parameters"]
    flagged_n = sum(1 for d in div_rows_data if d["flagged"])

    div_rows = "".join(
        f'<tr class="{"flag" if d["flagged"] else ""}"><td>{esc(d["node_name"])}</td>'
        f'<td class="num">{d["actual_pct"]:+.2f}%</td><td class="num">{d["explained_pct"]:+.2f}%</td>'
        f'<td class="num">{d["residual_pp"]:+.2f}pp</td><td>{"⚑ 触发" if d["flagged"] else "—"}</td></tr>'
        for d in div_rows_data
    )

    def side_card(b: dict, cls: str, label: str) -> str:
        def fmt_sources(raw: str) -> str:
            parts = []
            for u in (part.strip() for part in raw.split(" ; ")):
                if not u:
                    continue
                if u.startswith(("http://", "https://")):
                    parts.append(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(u)}</a>')
                else:
                    parts.append(f"<code>{esc(u)}</code>")
            return "；".join(parts)
        items = "".join(
            f'<li>{esc(ev["point"])}<br><small>来源：{fmt_sources(ev["source"])}'
            + "".join(f' <span class="badge">{esc(r)}</span>' for r in ev.get("param_refs", []))
            + "</small></li>"
            for ev in b["evidence"]
        )
        return (
            f'<div class="side {cls}"><h3>{label}</h3><p><b>{esc(b["thesis"])}</b></p>'
            f'<ul>{items}</ul><div class="caveat"><b>风险（caveats）：</b>{esc(b["caveats"])}</div></div>'
        )

    edge_rows = "".join(
        f'<tr><td>{esc(e["from"])} → {esc(e["to"])}</td><td class="num">{float(e["value_share"]):.0%}</td>'
        f'<td><span class="badge {esc(e["confidence"])}">{esc(e["confidence"])}</span></td><td>{esc(e["basis"])}</td></tr>'
        for e in edges
    )
    param_rows = "".join(
        f'<tr><td>{esc(p["id"])}</td><td>{esc(p["desc"])}</td><td class="num">{esc(p["value"])}</td>'
        f'<td>{esc(p["unit"])}</td><td><span class="badge">{esc(p["source_type"])}</span>'
        f'<span class="badge {esc(p["confidence"])}">{esc(p["confidence"])}</span></td>'
        f'<td>{esc(p["source"])}</td><td class="num">{len(p.get("changelog", []))}</td></tr>'
        for p in params
    )

    n_ok = sum(1 for gates in qc.values() for g in gates if g["passed"])
    n_all = sum(len(gates) for gates in qc.values())
    data_asof = snap_meta.get("status_note") or "2026-11-10 至 2026-12-10"

    html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChainScope 链视研究 · 以链为单位的科技投研</title><link rel="stylesheet" href="assets/style.css"></head>
<body>
<nav><div class="wrap">
<a class="brand" href="#top">ChainScope 链视研究</a>
<a href="#chain">产业链图谱</a><a href="#simulator">冲击模拟器</a><a href="#divergence">背离看板</a><a href="#debate">多空辩论</a><a href="#params">参数库</a><a href="#workflow">工作流</a>
<a class="btn" href="assets/ChainScope_{esc(week)}.pdf">下载周报 PDF</a>
</div></nav>

<header class="wrap" id="top" style="padding-top:44px">
<p class="sub">AI Coding in Finance · Fall 2026 Final Project · Owner：李雨晴（EMF27E020）</p>
<h1>以“产业链”为分析单位的科技投研副驾</h1>
<p class="sub">服务科技赛道权益研究员：价值量传导测算 + 触发式多空双面 brief，全部算术由确定性引擎完成、全程可追溯。</p>
<div class="finding"><b>本周核心判断（{esc(week)}）：</b>窗口期下跌主因是宏观贴现率冲击与 AI 融资重估，而非黄仁勋治理危机（11/23 复职已闭环）；HBM 是唯一正残差环节（+3.44pp），Neocloud 残差 -18.08pp 触发多空辩论。</div>
<div class="cards">
<div class="card"><div class="num">{len(nodes)}</div><div class="lbl">产业链节点</div></div>
<div class="card"><div class="num">{len(edges)}</div><div class="lbl">量化价值量边</div></div>
<div class="card"><div class="num">{snap_meta['ok']}</div><div class="lbl">成分股真实行情快照</div></div>
<div class="card"><div class="num">{len(params)}</div><div class="lbl">溯源价值量参数</div></div>
</div>
<div class="workspaces">
<a class="ws" href="#chain"><span class="idx">01 价值结构</span><b>产业链图谱</b>点击节点查看成分股与传导关系</a>
<a class="ws" href="#simulator"><span class="idx">02 交互测算</span><b>冲击传导模拟器</b>拖动滑块实时推演链上弹性</a>
<a class="ws" href="#divergence"><span class="idx">03 价格 vs 模型</span><b>背离看板</b>{flagged_n} 个节点残差 ≥5pp 触发</a>
<a class="ws" href="#debate"><span class="idx">04 辩证观点</span><b>多空辩论</b>Neocloud：超跌出清 vs 信用重定价</a>
<a class="ws" href="#params"><span class="idx">05 参数地基</span><b>价值量参数库</b>来源、置信度与变更日志</a>
<a class="ws" href="#workflow"><span class="idx">06 透明可审计</span><b>工作流回放</b>逐步查看 agent 输入输出与打回记录</a>
</div>
</header>

<section id="chain"><div class="wrap">
<h2>01 · AI 算力链价值量图谱（可点击）</h2>
<p class="sub">点击任意节点查看成分股、窗口期表现、上下游价值量权重与关联事件。边 value_share = 下游节点单位支出中流向该上游环节的比例。</p>
<div class="svgbox">{render_chain_svg(nodes, edges)}</div>
<div id="node-detail" class="panel"></div>
<table><thead><tr><th>传导边</th><th>权重</th><th>置信度</th><th>依据</th></tr></thead><tbody>{edge_rows}</tbody></table>
</div></section>

<section id="simulator"><div class="wrap">
<h2>02 · 冲击传导模拟器（实时计算）</h2>
<p class="sub">在浏览器中运行与 <code>src/calc/propagation.py</code> 完全一致的 BFS 权重连乘算法（跨语言一致性由测试保证）：设定冲击源与幅度，实时推演链上各环节的弹性。</p>
<div class="panel">
<div class="controls">
<div><label for="sim-origin">冲击起点节点</label><select id="sim-origin"></select></div>
<div><label for="sim-shock">冲击幅度（%）</label><input type="range" id="sim-shock" min="-30" max="30" value="10" step="1"></div>
<div><label for="sim-hops">最大传导跳数</label><select id="sim-hops"><option value="1">1 跳</option><option value="2" selected>2 跳</option><option value="3">3 跳</option></select></div>
<div><label for="sim-minw">单条边权重截断</label><select id="sim-minw"><option value="0">0%（全保留）</option><option value="0.01" selected>1%（默认）</option><option value="0.05">5%</option></select></div>
</div>
<div style="margin-top:8px;font-weight:700;color:var(--blue)">当前冲击：<span id="sim-shock-val">+10.00%</span></div>
<div id="sim-output"></div>
</div>
</div></section>

<section id="divergence"><div class="wrap">
<h2>03 · 背离检测看板</h2>
<p class="sub">以 GPU 实际涨跌幅为锚，沿链传导得到各节点“可解释涨幅”；残差 ≥5pp 由控制器规则自动触发多空辩论。行情窗口：{esc(div_window)}。</p>
<img src="assets/divergence.png" alt="窗口期价格 vs 模型可解释涨幅" style="width:100%;max-width:680px;background:#fff;border:1px solid var(--rule);border-radius:6px">
<table><thead><tr><th>节点</th><th>实际</th><th>模型可解释</th><th>残差</th><th>触发</th></tr></thead><tbody>{div_rows}</tbody></table>
</div></section>

<section id="debate"><div class="wrap">
<h2>04 · 焦点辩论：Neocloud（GPU 云）</h2>
<p class="sub">触发依据：残差 -18.08pp（全链最大）。双方各引独立来源，引用参数编号，并诚实披露本方最脆弱环节。</p>
<div class="debate">{side_card(bull, "bull", "多方 · Bull")}{side_card(bear, "bear", "空方 · Bear")}</div>
</div></section>

<section id="params"><div class="wrap">
<h2>05 · 价值量参数库</h2>
<p class="sub">维护规则：Curator Agent 只提议 diff，Owner 批准后由 <code>apply_diff.py</code> 落库；changelog 只追加不删除。</p>
<input type="search" id="param-search" placeholder="检索参数编号 / 名称 / 来源…">
<table id="param-table"><thead><tr><th>ID</th><th>含义</th><th>数值</th><th>单位</th><th>类型/置信度</th><th>来源</th><th>日志</th></tr></thead><tbody>{param_rows}</tbody></table>
</div></section>

<section id="workflow"><div class="wrap">
<h2>06 · Agent 工作流逐步回放</h2>
<p class="sub">点击步骤查看 2026-W50 真实运行的输入、规则判定、质量门与 Owner 审阅记录。运行归档见 <code>output/runs/{esc(week)}/</code>。</p>
<div class="cards">
<div class="card"><div class="num">{n_ok}/{n_all}</div><div class="lbl">确定性质量门通过</div></div>
<div class="card"><div class="num">44</div><div class="lbl">单元 / 回放 / 一致性测试</div></div>
<div class="card"><div class="num">{esc(approval['status'])}</div><div class="lbl">Owner 状态（{esc(approval['approved_date'])}）</div></div>
</div>
<div class="stepper">
<button class="step-btn active" data-step="step-1">1 Monitor</button>
<button class="step-btn" data-step="step-2">2 触发判定</button>
<button class="step-btn" data-step="step-3">3 引擎测算</button>
<button class="step-btn" data-step="step-4">4 多空辩论</button>
<button class="step-btn" data-step="step-5">5 QC 质量门</button>
<button class="step-btn" data-step="step-6">6 Owner 审阅</button>
</div>
<div id="step-1" class="panel step-panel active"><div class="step-body"></div></div>
<div id="step-2" class="panel step-panel"><div class="step-body"></div></div>
<div id="step-3" class="panel step-panel"><div class="step-body"><p>所有算术集中在 <code>src/calc/</code>（传导、背离、参数落库），agent 只引用不重算。详见第 02 节模拟器与第 03 节背离看板。</p></div></div>
<div id="step-4" class="panel step-panel"><div class="step-body"></div></div>
<div id="step-5" class="panel step-panel"><div class="step-body"></div></div>
<div id="step-6" class="panel step-panel"><div class="step-body"></div></div>
<p class="muted">自动刷新说明：仓库内置 <code>.github/workflows/refresh.yml</code>（默认仅手动触发），只运行行情抓取与确定性 Python 计算，不调用大模型、不消耗模型 token。</p>
</div></section>

<footer><div class="wrap">
<b>数据边界与免责声明：</b>所有数据来自公开渠道（Yahoo Finance、公司公告与公开报道）；链图权重与参数含示意性估计，逐条标注来源与置信度。本站点为研究基础设施原型，不构成投资建议。
</div></footer>
<script src="assets/data.js"></script>
<script src="assets/sim.js"></script>
<script src="assets/app.js"></script>
</body></html>
"""
    out = SITE_DIR / "index.html"
    tmp = SITE_DIR / "index.tmp.html"
    tmp.write_text(html_doc, encoding="utf-8")
    tmp.replace(out)
    print(f"site built -> {out.relative_to(ROOT)} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default="2026-W50")
    args = ap.parse_args()
    build(args.week)


if __name__ == "__main__":
    main()
