"""ChainScope 周度工作流编排器（控制器）。

阶段（docs/team-workflow.md §2）：
  1. monitor   (agent)：原始 feed -> 结构化事件（node 映射 + 重大性）
  2. triggers  (规则)：materiality >= 阈值 或 背离残差 >= 阈值 -> 触发
  3. engine    (确定性)：传导测算快照，供 agent 引用
  4. debate    (agent)：多方/空方 brief
  5. qc        (规则)：质量门，不过即打回（exit 3）
  6. editor    (agent)：成稿
  7. assemble  (规则)：归档 run 目录 + 输出报告草稿

agent 阶段经 JsonFileBackend 交接：输出缺失时控制器写输入并抛
PendingAgentInput（exit 2），由执行体（人/LLM runtime）按 prompts/ 契约
写回 JSON 后重跑；已存在则直接读入 —— 整个运行可回放。

用法：python src/run_weekly.py [--week 2026-W50]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml

from src.backends import JsonFileBackend, PendingAgentInput
from src.calc.divergence import divergence_report, load_snapshot
from src.calc.propagation import (
    ROOT,
    annual_hbm_market_usd,
    hbm_value_per_gpu_usd,
    hyperscaler_server_spend_usd_bn,
    load_graph,
    load_parameters,
    propagate_shock,
)
from src.calc.qc import all_passed, check_brief

CONFIG_PATH = ROOT / "data" / "run_config.yaml"
FEED_DIR = ROOT / "data" / "events"
OUT_DIR = ROOT / "output"


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def run_dir_for(week: str) -> Path:
    return OUT_DIR / "runs" / week


def save_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- Stage 1: monitor (agent) ----------

def stage_monitor(run: Path, feed: list[dict], graph: dict, backend: JsonFileBackend) -> list[dict]:
    out = run / "agent" / "monitor.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    nodes = [{"id": n["id"], "name": n["name"], "tickers": n.get("tickers", [])} for n in graph["nodes"]]
    return backend.run("monitor", {"feed": feed, "nodes": nodes})


# ---------- Stage 2+3: triggers + engine (controller rules) ----------

def stage_triggers(run: Path, config: dict, events: list[dict], graph: dict) -> dict:
    trig_path = run / "engine" / "triggers.json"
    snap_path = run / "engine" / "engine_snapshot.json"
    if trig_path.exists() and snap_path.exists():
        return json.loads(trig_path.read_text(encoding="utf-8"))

    tcfg = config["triggers"]
    snapshot = load_snapshot()
    rows = divergence_report(
        graph, snapshot, tcfg["divergence_origin"],
        threshold_pp=tcfg["divergence_threshold_pp"],
    )
    div_flags = [
        {"node_id": r.node_id, "node_name": r.node_name, "residual_pp": r.residual_pp,
         "actual_pct": r.actual_pct, "explained_pct": r.explained_pct}
        for r in rows if r.flagged
    ]
    event_triggers = [e for e in events if e.get("materiality", 0) >= tcfg["materiality_min"]]

    topic = config["debate"]["topic_node"]
    if topic == "auto":
        topic = max(div_flags, key=lambda f: abs(f["residual_pp"]))["node_id"] if div_flags else None

    triggers = {
        "week": config["week"],
        "rules": tcfg,
        "event_triggers": event_triggers,
        "divergence_flags": div_flags,
        "debate_topic": topic,
    }
    save_json(trig_path, triggers)

    params = load_parameters()
    topic_events = [e for e in events if e.get("node_id") == topic] if topic else []
    snapshot_payload = {
        "divergence_all": [
            {"node_id": r.node_id, "node_name": r.node_name, "actual_pct": r.actual_pct,
             "explained_pct": r.explained_pct, "residual_pp": r.residual_pp, "flagged": r.flagged}
            for r in rows
        ],
        "sensitivity": {
            "+10": propagate_shock(graph, topic, 10.0) if topic else {},
            "-10": propagate_shock(graph, topic, -10.0) if topic else {},
        },
        "topic_events": topic_events,
        "key_metrics": {
            "hyperscaler_server_spend_usd_bn": round(hyperscaler_server_spend_usd_bn(params), 1),
            "annual_hbm_market_usd_bn": round(annual_hbm_market_usd(params) / 1e9, 1),
            "hbm_value_per_gpu": {m: hbm_value_per_gpu_usd(m, params) for m in ("B200", "GB300")},
        },
    }
    save_json(snap_path, snapshot_payload)
    return triggers


# ---------- Stage 4: debate (agent) ----------

def stage_debate(run: Path, config: dict, triggers: dict, backend: JsonFileBackend) -> dict:
    topic = triggers["debate_topic"]
    if not topic:
        return {"bull": None, "bear": None}
    snap = json.loads((run / "engine" / "engine_snapshot.json").read_text(encoding="utf-8"))
    payload = {
        "topic": {"node_id": topic, **next(f for f in triggers["divergence_flags"] if f["node_id"] == topic)},
        "engine_snapshot": snap,
        "min_sources": config["debate"]["min_sources_per_side"],
        "materials": "engine_snapshot 已由控制器算好，引用不重算；禁止投资建议措辞。",
    }
    bull_path = run / "agent" / "debate-bull.json"
    bear_path = run / "agent" / "debate-bear.json"
    bull = json.loads(bull_path.read_text(encoding="utf-8")) if bull_path.exists() else backend.run("debate-bull", payload)
    bear = json.loads(bear_path.read_text(encoding="utf-8")) if bear_path.exists() else backend.run("debate-bear", payload)
    return {"bull": bull, "bear": bear}


# ---------- Stage 5: qc (controller rules) ----------

def stage_qc(run: Path, config: dict, briefs: dict) -> list:
    params = load_parameters()
    banned = config["qc"]["banned_phrases"]
    min_sources = config["debate"]["min_sources_per_side"]
    report = {
        "bull": [g.__dict__ for g in check_brief(briefs["bull"], params, min_sources, banned)],
        "bear": [g.__dict__ for g in check_brief(briefs["bear"], params, min_sources, banned)],
    }
    save_json(run / "qc" / "qc_report.json", report)
    return report


# ---------- Stage 6: editor (agent) ----------

def stage_editor(run: Path, config: dict, triggers: dict, backend: JsonFileBackend) -> str:
    out = run / "report.md"
    if out.exists():
        return out.read_text(encoding="utf-8")
    payload = {
        "week": config["week"],
        "triggers": json.loads((run / "engine" / "triggers.json").read_text(encoding="utf-8")),
        "engine_snapshot": json.loads((run / "engine" / "engine_snapshot.json").read_text(encoding="utf-8")),
        "monitor_events": json.loads((run / "agent" / "monitor.json").read_text(encoding="utf-8")),
        "qc_report": json.loads((run / "qc" / "qc_report.json").read_text(encoding="utf-8")),
        "sections_required": ["本周链上回顾", "传导测算", "焦点辩论（多空双方）", "参数变更", "质量门结果", "Owner 审批栏（待批准）"],
    }
    result = backend.run("editor", payload)
    markdown = result["report_markdown"]
    out.write_text(markdown, encoding="utf-8")
    return markdown


# ---------- Stage 7: assemble (controller) ----------

def stage_assemble(run: Path, config: dict, markdown: str) -> Path:
    draft = OUT_DIR / f"ChainScope_{config['week']}_draft.md"
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(markdown, encoding="utf-8")
    return draft


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None)
    ap.add_argument("--feed", default=None)
    args = ap.parse_args()

    config = load_config()
    if args.week:
        config["week"] = args.week
    week = config["week"]
    graph = load_graph()

    feed_path = Path(args.feed) if args.feed else FEED_DIR / f"feed_{week}.json"
    feed = json.loads(feed_path.read_text(encoding="utf-8"))
    if isinstance(feed, dict):
        feed = feed["events"]

    run = run_dir_for(week)
    backend = JsonFileBackend(run / "agent")
    save_json(run / "inputs" / "feed.json", {"source": str(feed_path.relative_to(ROOT)), "events": feed})

    print(f"[week {week}] run dir: {run.relative_to(ROOT)}")

    # 1. monitor
    events = stage_monitor(run, feed, graph, backend)
    n_trig_hint = sum(1 for e in events if e.get("materiality", 0) >= config["triggers"]["materiality_min"])
    print(f"  [1] monitor    : {len(events)} 结构化事件（重大性>={config['triggers']['materiality_min']} 的 {n_trig_hint} 条）")

    # 2+3. triggers + engine
    triggers = stage_triggers(run, config, events, graph)
    print(f"  [2] triggers   : 事件触发 {len(triggers['event_triggers'])}，背离触发 {len(triggers['divergence_flags'])}，辩论主题 = {triggers['debate_topic']}")

    # 4. debate
    briefs = stage_debate(run, config, triggers, backend)
    print(f"  [3] debate     : bull/bear brief 就绪")

    # 5. qc
    qc_report = stage_qc(run, config, briefs)
    failed = {side: [g for g in gates if not g["passed"]] for side, gates in qc_report.items()}
    failed = {s: g for s, g in failed.items() if g}
    if failed:
        print(f"  [4] qc         : FAIL {list(failed)} -> 打回对应 agent 修正后重跑")
        save_json(run / "qc" / "reject.json", failed)
        return 3
    print(f"  [4] qc         : 全部通过")

    # 6. editor
    markdown = stage_editor(run, config, triggers, backend)
    print(f"  [5] editor     : 报告成稿 {len(markdown)} 字符")

    # 7. assemble
    draft = stage_assemble(run, config, markdown)
    print(f"  [6] assemble   : {draft.relative_to(ROOT)}")
    print("\n完成。Owner 审阅草稿后批准发布（PDF 渲染在 D7 接入）。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PendingAgentInput as pending:
        print(f"\n等待 agent 执行：{pending}")
        sys.exit(2)
