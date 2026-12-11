"""静态站点生成器：把链图、参数库、W50 运行归档渲染为 GitHub Pages 就绪的 docs/。

零外部模板依赖（标准库 html），输出：
  docs/index.html, docs/assets/style.css, docs/assets/divergence.png,
  docs/assets/ChainScope_<week>.pdf, docs/.nojekyll
docs/ 同时保留设计文档（*.md）；GitHub Pages 选 main + /docs 即可发布。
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

ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = ROOT / "docs"
OUT_DIR = ROOT / "output"

CSS = """
:root{--blue:#203E70;--rule:#B9C8DF;--ink:#1a2230;--muted:#5b6575;--bg:#f7f9fc;--red:#b23a3a;--green:#1f6f50}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:var(--ink);background:var(--bg);line-height:1.6}
a{color:var(--blue)}nav{position:sticky;top:0;background:#fff;border-bottom:1px solid var(--rule);z-index:10}
nav .wrap{display:flex;gap:18px;align-items:center;padding:12px 24px;flex-wrap:wrap}
nav .brand{font-weight:700;color:var(--blue);margin-right:auto;text-decoration:none}
nav a:not(.brand){text-decoration:none;font-size:14px}.btn{background:var(--blue);color:#fff!important;padding:6px 14px;border-radius:4px}
.wrap{max-width:1100px;margin:0 auto;padding:0 24px}section{padding:40px 0;border-bottom:1px solid var(--rule)}
h1{font-size:32px;line-height:1.3;margin:0 0 12px}h2{font-size:22px;color:var(--blue);margin:0 0 6px}h3{margin:0 0 8px}
.sub{color:var(--muted);margin:0 0 20px}.finding{background:#fff;border-left:4px solid var(--blue);padding:16px 20px;margin:24px 0;font-size:16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:20px 0}
.card{background:#fff;border:1px solid var(--rule);border-radius:6px;padding:14px 16px}.card .num{font-size:26px;font-weight:700;color:var(--blue)}
.card .lbl{font-size:13px;color:var(--muted)}
.workspaces{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}.ws{background:#fff;border:1px solid var(--rule);border-radius:6px;padding:16px;text-decoration:none;color:inherit}
.ws .idx{font-size:12px;color:var(--muted)}.ws b{display:block;color:var(--blue);margin:4px 0}
table{width:100%;border-collapse:collapse;background:#fff;font-size:13px}th,td{padding:8px 10px;border-bottom:1px solid #e5eaf2;text-align:left;vertical-align:top}
th{background:#eef3fa;color:var(--blue)}td.num{text-align:right;font-variant-numeric:tabular-nums}
tr.flag{background:#fff5f5}.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:#e8eef7;color:var(--blue);margin:1px 2px}
.badge.high{background:#e5f4ec;color:var(--green)}.badge.low{background:#fdecec;color:var(--red)}.badge.med{background:#fff6df;color:#8a6100}
.svgbox{overflow-x:auto;background:#fff;border:1px solid var(--rule);border-radius:6px;margin:16px 0}
.svgbox svg{min-width:780px;display:block}
.debate{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}.side{background:#fff;border:1px solid var(--rule);border-radius:6px;padding:18px}
.side.bull{border-top:4px solid var(--green)}.side.bear{border-top:4px solid var(--red)}
.side ul{padding-left:18px}.caveat{background:#f7f9fc;border-radius:4px;padding:10px 12px;font-size:13px;margin-top:12px}
input[type=search]{width:100%;max-width:360px;padding:8px 12px;border:1px solid var(--rule);border-radius:4px;margin-bottom:12px}
pre{background:#1f2937;color:#e5e7eb;padding:14px 16px;border-radius:6px;overflow-x:auto;font-size:13px}
footer{padding:28px 0 48px;color:var(--muted);font-size:13px}
"""

POSITIONS = {
    "apps": (40, 40), "hyperscalers": (300, 40), "neocloud": (580, 40),
    "odm": (60, 180), "gpu": (340, 180), "power_cooling": (600, 180),
    "networking": (60, 320), "foundry": (340, 320), "hbm": (600, 320),
    "optical": (60, 460),
}
TIER_LABELS = ["下游需求", "整机与算力", "上游制造/存储", "互联/电力"]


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
        parts.append(f'<path d="{d}" fill="none" stroke="#8aa2c8" stroke-width="1.5" stroke-opacity="0.55" marker-end="url(#arr)"/>')
        parts.append(f'<rect x="{mx - 16}" y="{my - 10}" width="32" height="16" rx="8" fill="#fff" stroke="#d5dfee" stroke-width="0.8"/>')
        parts.append(f'<text x="{mx}" y="{my + 2}" text-anchor="middle" font-size="10" fill="{ "#203E70" }">{pct}%</text>')
    for n in nodes:
        x, y = POSITIONS[n["id"]]
        tickers = ", ".join(n.get("tickers", [])[:3])
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f4f7fc" stroke="#203E70" stroke-width="1.2"/>')
        parts.append(f'<text x="{x + 10}" y="{y + 22}" font-size="12" font-weight="bold" fill="#203E70">{esc(names[n["id"]])}</text>')
        parts.append(f'<text x="{x + 10}" y="{y + 42}" font-size="10" fill="#5b6575">{esc(tickers)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build(week: str) -> None:
    graph = yaml.safe_load((ROOT / "data/chain/chain_graph.yaml").read_text(encoding="utf-8"))
    params_doc = yaml.safe_load((ROOT / "data/chain/parameters.yaml").read_text(encoding="utf-8"))
    snap_meta = json.loads((ROOT / "data/market/price_snapshot.meta.json").read_text(encoding="utf-8"))
    run = OUT_DIR / "runs" / week
    triggers = json.loads((run / "engine/triggers.json").read_text(encoding="utf-8"))
    engine_snap = json.loads((run / "engine/engine_snapshot.json").read_text(encoding="utf-8"))
    bull = json.loads((run / "agent/debate-bull.json").read_text(encoding="utf-8"))
    bear = json.loads((run / "agent/debate-bear.json").read_text(encoding="utf-8"))
    qc = json.loads((run / "qc/qc_report.json").read_text(encoding="utf-8"))
    approval = json.loads((run / "approval.json").read_text(encoding="utf-8"))

    (SITE_DIR / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_DIR / "figures/divergence.png", SITE_DIR / "assets/divergence.png")
    shutil.copy2(OUT_DIR / f"ChainScope_{week}.pdf", SITE_DIR / f"assets/ChainScope_{week}.pdf")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (SITE_DIR / "assets/style.css").write_text(CSS.strip() + "\n", encoding="utf-8")

    nodes, edges, params = graph["nodes"], graph["edges"], params_doc["parameters"]
    flagged_n = sum(1 for d in engine_snap["divergence_all"] if d["flagged"])

    div_rows = "".join(
        f'<tr class="{"flag" if d["flagged"] else ""}"><td>{esc(d["node_name"])}</td>'
        f'<td class="num">{d["actual_pct"]:+.2f}%</td><td class="num">{d["explained_pct"]:+.2f}%</td>'
        f'<td class="num">{d["residual_pp"]:+.2f}pp</td><td>{"⚑ 触发" if d["flagged"] else "—"}</td></tr>'
        for d in engine_snap["divergence_all"]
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
    html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChainScope 链视研究 · 以链为单位的科技投研</title><link rel="stylesheet" href="assets/style.css"></head>
<body>
<nav><div class="wrap">
<a class="brand" href="#top">ChainScope 链视研究</a>
<a href="#chain">产业链图谱</a><a href="#divergence">背离看板</a><a href="#debate">多空辩论</a><a href="#params">参数库</a><a href="#workflow">工作流与验证</a>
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
<a class="ws" href="#chain"><span class="idx">01 价值结构</span><b>产业链图谱</b>节点、标的与价值量权重依据</a>
<a class="ws" href="#divergence"><span class="idx">02 价格 vs 模型</span><b>背离看板</b>{flagged_n} 个节点残差 ≥5pp 触发</a>
<a class="ws" href="#debate"><span class="idx">03 辩证观点</span><b>多空辩论</b>Neocloud：超跌出清 vs 信用重定价</a>
<a class="ws" href="#params"><span class="idx">04 参数地基</span><b>价值量参数库</b>来源、置信度与变更日志</a>
</div>
</header>

<section id="chain"><div class="wrap">
<h2>01 · AI 算力链价值量图谱</h2>
<p class="sub">语义：边 value_share = 下游节点单位支出中流向该上游环节的比例；差额为未建模 residual。数值为示意性估计，逐条附依据。</p>
<div class="svgbox">{render_chain_svg(nodes, edges)}</div>
<table><thead><tr><th>传导边</th><th>权重</th><th>置信度</th><th>依据</th></tr></thead><tbody>{edge_rows}</tbody></table>
</div></section>

<section id="divergence"><div class="wrap">
<h2>02 · 背离检测看板</h2>
<p class="sub">以窗口期 GPU 实际涨跌幅（-18.19%）为锚，沿链传导得到各节点“可解释涨幅”；残差 ≥5pp 由控制器规则自动触发多空辩论。</p>
<img src="assets/divergence.png" alt="窗口期价格 vs 模型可解释涨幅" style="width:100%;max-width:680px;background:#fff;border:1px solid var(--rule);border-radius:6px">
<table><thead><tr><th>节点</th><th>实际</th><th>模型可解释</th><th>残差</th><th>触发</th></tr></thead><tbody>{div_rows}</tbody></table>
</div></section>

<section id="debate"><div class="wrap">
<h2>03 · 焦点辩论：Neocloud（GPU 云）</h2>
<p class="sub">触发依据：残差 -18.08pp（全链最大）。双方各引独立来源，引用参数编号，并诚实披露本方最脆弱环节。</p>
<div class="debate">{side_card(bull, "bull", "多方 · Bull")}{side_card(bear, "bear", "空方 · Bear")}</div>
</div></section>

<section id="params"><div class="wrap">
<h2>04 · 价值量参数库</h2>
<p class="sub">维护规则：Curator Agent 只提议 diff，Owner 批准后由 <code>apply_diff.py</code> 落库；changelog 只追加不删除。</p>
<input type="search" placeholder="检索参数编号 / 名称 / 来源…" oninput="filterParams(this.value)">
<table id="param-table"><thead><tr><th>ID</th><th>含义</th><th>数值</th><th>单位</th><th>类型/置信度</th><th>来源</th><th>日志</th></tr></thead><tbody>{param_rows}</tbody></table>
</div></section>

<section id="workflow"><div class="wrap">
<h2>05 · 工作流、质量门与验证</h2>
<p class="sub">控制器规则（{esc(week)}）：materiality ≥ {triggers['rules']['materiality_min']} 或背离残差 ≥ {triggers['rules']['divergence_threshold_pp']}pp → 触发辩论；Owner 批准后才可落库与发布。</p>
<div class="cards">
<div class="card"><div class="num">{n_ok}/{n_all}</div><div class="lbl">确定性质量门通过</div></div>
<div class="card"><div class="num">41</div><div class="lbl">单元与回放测试通过</div></div>
<div class="card"><div class="num">{esc(approval['status'])}</div><div class="lbl">Owner 状态（{esc(approval['approved_date'])}）</div></div>
</div>
<pre>Monitor (agent) → 触发判定 (规则) → propagation/divergence (确定性引擎)
     → Bull / Bear (agent) → QC 质量门 (规则) → Editor (agent) → Owner 批准 → PDF / 站点</pre>
<p>验证证据：<code>output/runs/{esc(week)}/</code> 完整留痕，重跑 MD5 逐字节一致；Owner 首轮审阅 10 项意见与修正对照见 <code>docs/reviews/2026-12-10-owner-review.md</code>。</p>
</div></section>

<footer><div class="wrap">
<b>数据边界与免责声明：</b>所有数据来自公开渠道（Yahoo Finance、公司公告与公开报道）；链图权重与参数含示意性估计，逐条标注来源与置信度。本站点为研究基础设施原型，不构成投资建议。
</div></footer>
<script>
function filterParams(q){{
  q=q.trim().toLowerCase();
  document.querySelectorAll('#param-table tbody tr').forEach(r=>{{
    r.style.display=r.innerText.toLowerCase().includes(q)?'':'none';
  }});
}}
</script>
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
