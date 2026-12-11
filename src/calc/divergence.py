"""背离检测：价格实际变动 vs 模型传导测算（确定性）。

业务含义（docs/company-brief.md §3）：
  科技股的难点是"价格隐含了什么预期"。本模块用链图把一周的锚点冲击
  （如 GPU 龙头财报指引）换算成各节点的"模型可解释涨幅"，再与各节点
  成分股的实际涨幅对比：
    残差 = 实际涨幅 - 模型可解释涨幅
  |残差| >= 阈值 的节点即"价格隐含预期与模型测算背离"，
  进入多空辩论触发候选（控制器规则：与 materiality>=4 事件并列）。

输入：data/market/price_snapshot.csv（由 src/data/fetch_prices.py 落盘）。
本模块只读快照，不做网络请求、不做 LLM 调用。
"""
from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 允许以脚本方式运行

from src.calc.propagation import load_graph, propagate_shock

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = ROOT / "data" / "market" / "price_snapshot.csv"


@dataclass
class DivergenceRow:
    node_id: str
    node_name: str
    actual_pct: float
    explained_pct: float
    residual_pp: float
    flagged: bool
    n_tickers: int


def load_snapshot(path: Path = SNAPSHOT_PATH) -> dict[str, dict]:
    with path.open(encoding="utf-8") as f:
        return {r["ticker"]: r for r in csv.DictReader(f)}


def node_actual_moves(graph: dict, snapshot: dict[str, dict]) -> dict[str, float]:
    """节点实际涨幅 = 该节点在快照中成分股涨幅的简单平均。"""
    moves = {}
    for n in graph["nodes"]:
        pct = [
            float(snapshot[t]["pct_change"])
            for t in n.get("tickers", [])
            if t in snapshot
        ]
        if pct:
            moves[n["id"]] = sum(pct) / len(pct)
    return moves


def divergence_report(
    graph: dict,
    snapshot: dict[str, dict],
    origin_node: str,
    threshold_pp: float = 5.0,
    max_hops: int = 3,
) -> list[DivergenceRow]:
    actual = node_actual_moves(graph, snapshot)
    if origin_node not in actual:
        raise ValueError(f"origin node '{origin_node}' has no price data")

    explained = propagate_shock(graph, origin_node, actual[origin_node], max_hops=max_hops)
    names = {n["id"]: n["name"] for n in graph["nodes"]}
    counts = {
        n["id"]: sum(1 for t in n.get("tickers", []) if t in snapshot)
        for n in graph["nodes"]
    }

    rows = []
    for node_id, act in actual.items():
        exp = explained.get(node_id, 0.0)
        # 舍入口径：残差由展示值（已舍入）相减，保证表格自洽（0.17-(-3.27)=3.44 而非 3.45）
        act_r, exp_r = round(act, 2), round(exp, 2)
        residual = round(act_r - exp_r, 2)
        rows.append(DivergenceRow(
            node_id=node_id,
            node_name=names[node_id],
            actual_pct=act_r,
            explained_pct=exp_r,
            residual_pp=residual,
            flagged=abs(residual) >= threshold_pp,
            n_tickers=counts[node_id],
        ))
    return sorted(rows, key=lambda r: -abs(r.residual_pp))


def demo() -> None:
    graph = load_graph()
    snapshot = load_snapshot()
    print("=== ChainScope 背离检测 demo（锚点：gpu 节点实际涨幅）===\n")
    print(f"{'节点':<18}{'实际%':>8}{'可解释%':>10}{'残差pp':>9}   flag")
    for r in divergence_report(graph, snapshot, "gpu"):
        mark = "◀ 触发候选" if r.flagged else ""
        print(f"{r.node_name:<16}{r.actual_pct:>8.2f}{r.explained_pct:>10.2f}"
              f"{r.residual_pp:>9.2f}  {mark}  (n={r.n_tickers})")


def save_live(graph: dict) -> Path:
    """供定时/手动刷新流程调用：用最新快照重算背离并原子落盘（不改动已批准的周报归档）。"""
    import json

    import yaml

    cfg = yaml.safe_load((ROOT / "data" / "run_config.yaml").read_text(encoding="utf-8"))
    meta_path = ROOT / "data" / "market" / "price_snapshot.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    rows = divergence_report(
        graph, load_snapshot(), cfg["triggers"]["divergence_origin"],
        threshold_pp=cfg["triggers"]["divergence_threshold_pp"],
    )
    payload = {
        "window_label": meta.get("window_label", "latest 1mo snapshot"),
        "fetched_at": meta.get("fetched_at"),
        "rows": [
            {"node_id": r.node_id, "node_name": r.node_name, "actual_pct": r.actual_pct,
             "explained_pct": r.explained_pct, "residual_pp": r.residual_pp, "flagged": r.flagged}
            for r in rows
        ],
    }
    target = ROOT / "data" / "market" / "live_divergence.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
    return target


if __name__ == "__main__":
    if "--save-live" in sys.argv:
        print(f"saved -> {save_live(load_graph()).relative_to(ROOT)}")
    else:
        demo()
