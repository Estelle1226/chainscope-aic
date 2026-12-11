"""报告生成器：run 归档 -> booktabs 表格 + 图表 -> XeLaTeX A4 PDF。

边界：本模块只读取控制器已归档的产物（engine/qc/agent），不改数、不补数；
编译走 latex skill 的 compile_pdf.py（xelatex，Fandol 中文字体）。
用法：python src/report/build_report.py [--week 2026-W50]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.calc.propagation import load_parameters
from src.report.plots import render_divergence

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "output"
TABLES_DIR = OUT_DIR / "tables"
FIGURES_DIR = OUT_DIR / "figures"
REPORT_DIR = ROOT / "report"
SKILL_COMPILE = Path.home() / ".agents" / "skills" / "latex" / "scripts" / "compile_pdf.py"

LATEX_SPECIAL = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def tex(text: object) -> str:
    s = str(text)
    return "".join(LATEX_SPECIAL.get(ch, ch) for ch in s)


def write_table(name: str, header: list[str], rows: list[list[str]], align: str) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    lines = [f"\\begin{{tabular}}{{{align}}}", r"\toprule"]
    lines.append(" & ".join(tex(h) for h in header) + r" \\")
    lines.append(r"\midrule")
    for row in rows:
        lines.append(" & ".join(row) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    (TABLES_DIR / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_tables(run: Path) -> None:
    snap = json.loads((run / "engine" / "engine_snapshot.json").read_text(encoding="utf-8"))
    feed = json.loads((run / "inputs" / "feed.json").read_text(encoding="utf-8"))["events"]
    events = json.loads((run / "agent" / "monitor.json").read_text(encoding="utf-8"))
    bull = json.loads((run / "agent" / "debate-bull.json").read_text(encoding="utf-8"))
    bear = json.loads((run / "agent" / "debate-bear.json").read_text(encoding="utf-8"))
    qc = json.loads((run / "qc" / "qc_report.json").read_text(encoding="utf-8"))

    km = snap["key_metrics"]
    params = load_parameters()
    write_table(
        "key_metrics.tex",
        ["指标", "数值"],
        [
            [tex("云厂 2026 capex 合计（$bn）"), tex(params["P010"]["value"])],
            [tex("→ 其中服务器支出（$bn）"), tex(km["hyperscaler_server_spend_usd_bn"])],
            [tex("HBM 年市场空间（$bn，示意）"), tex(km["annual_hbm_market_usd_bn"])],
            [tex("单卡 HBM 价值量 B200（$）"), f"{km['hbm_value_per_gpu']['B200']:,.0f}"],
            [tex("单卡 HBM 价值量 GB300（$）"), f"{km['hbm_value_per_gpu']['GB300']:,.0f}"],
        ],
        "lr",
    )

    short_name = {
        "neocloud": "Neocloud", "odm": "服务器 ODM", "foundry": "先进制程+CoWoS",
        "power_cooling": "电力与散热", "networking": "网络芯片", "hbm": "HBM 存储",
        "optical": "光模块", "hyperscalers": "云厂", "apps": "应用", "gpu": "GPU（锚点）",
    }
    div_rows = []
    for d in snap["divergence_all"]:
        flag = "是" if d["flagged"] else "—"
        div_rows.append([
            tex(short_name.get(d["node_id"], d["node_name"])),
            f"{d['actual_pct']:+.2f}",
            f"{d['explained_pct']:+.2f}",
            f"{d['residual_pp']:+.2f}",
            flag,
        ])
    write_table("divergence.tex", ["节点", "实际%", "可解释%", "残差 pp", "触发"], div_rows, "lrrrc")

    date_by_id = {e["id"]: e["date"] for e in feed}
    title_by_id = {e["id"]: e["title"] for e in feed}
    seen: dict[str, int] = {}
    ordered_events = sorted(events, key=lambda e: date_by_id[e["raw_id"]], reverse=True)
    ev_rows = []
    for e in ordered_events:
        rid = e["raw_id"]
        seen[rid] = seen.get(rid, 0) + 1
        code = rid if seen[rid] == 1 else f"{rid}{chr(ord('a') + seen[rid] - 1)}"
        ev_rows.append([
            tex(date_by_id[rid][5:]),
            tex(code),
            tex(short_name.get(e["node_id"], e["node_id"])),
            str(e["materiality"]),
            tex(title_by_id[rid]),
        ])
    write_table("events.tex", ["日期", "编号", "节点", "重大性", "事件"], ev_rows, "lll c p{0.50\\textwidth}")

    max_n = max(len(bull["evidence"]), len(bear["evidence"]))
    debate_rows = [[tex("论点"), tex(bull["thesis"]), tex(bear["thesis"])]]
    for i in range(max_n):
        b_pt = tex(bull["evidence"][i]["point"]) if i < len(bull["evidence"]) else ""
        s_pt = tex(bear["evidence"][i]["point"]) if i < len(bear["evidence"]) else ""
        debate_rows.append([tex(f"论据 {i + 1}"), b_pt, s_pt])
    debate_rows.append([tex("风险"), tex(bull["caveats"]), tex(bear["caveats"])])
    n_b = len({ev["source"] for ev in bull["evidence"]})
    n_s = len({ev["source"] for ev in bear["evidence"]})
    all_ok = all(g["passed"] for gates in qc.values() for g in gates)
    debate_rows.append([
        "质量门",
        tex(f"来源 {n_b} 个；参数/措辞 {'通过' if all_ok else '未过'}"),
        tex(f"来源 {n_s} 个；参数/措辞 {'通过' if all_ok else '未过'}"),
    ])
    write_table("debate.tex", ["", "多方（Bull）", "空方（Bear）"], debate_rows, "p{0.07\\textwidth} p{0.435\\textwidth} p{0.435\\textwidth}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default="2026-W50")
    args = ap.parse_args()
    week = args.week

    run = OUT_DIR / "runs" / week
    approval_path = run / "approval.json"
    if not approval_path.exists():
        raise SystemExit(f"refused: {week} has no Owner approval.json")
    approval = json.loads(approval_path.read_text(encoding="utf-8"))

    feed_doc = json.loads((run / "inputs" / "feed.json").read_text(encoding="utf-8"))
    window_label = "2026-11-10 至 2026-12-10"

    build_tables(run)
    pdf_fig, png_fig = render_divergence(
        json.loads((run / "engine" / "engine_snapshot.json").read_text(encoding="utf-8"))["divergence_all"],
        FIGURES_DIR, window_label,
    )
    print(f"tables -> {TABLES_DIR.relative_to(ROOT)}")
    print(f"figures -> {pdf_fig.relative_to(ROOT)}, {png_fig.relative_to(ROOT)}")

    if not SKILL_COMPILE.exists():
        raise SystemExit(f"latex skill compiler missing: {SKILL_COMPILE}")
    res = subprocess.run(
        [sys.executable, str(SKILL_COMPILE), "main.tex", "--engine", "xelatex"],
        cwd=REPORT_DIR,
    )
    if res.returncode != 0:
        print("xelatex compilation FAILED", file=sys.stderr)
        return res.returncode

    target = OUT_DIR / f"ChainScope_{week}.pdf"
    shutil.copy2(REPORT_DIR / "main.pdf", target)
    print(f"approved by {approval['approver']} on {approval['approved_date']} -> {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
