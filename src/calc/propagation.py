"""ChainScope 确定性传导计算引擎。

设计约束（见 docs/team-workflow.md）：
  - 所有数值计算只发生在本目录（src/calc/），agent 不得自行计算；
  - 纯函数、无随机性、无网络、无 LLM 调用，输出可复算；
  - 传导语义：edge(from->to, value_share=w) 表示下游 from 的单位支出中
    有 w 比例流向 to。冲击沿边方向传播，多跳影响按权重连乘（线性近似）。
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHAIN_PATH = ROOT / "data" / "chain" / "chain_graph.yaml"
PARAMS_PATH = ROOT / "data" / "chain" / "parameters.yaml"


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_graph(path: Path = CHAIN_PATH) -> dict:
    graph = load_yaml(path)
    node_ids = {n["id"] for n in graph["nodes"]}
    for e in graph["edges"]:
        for end in ("from", "to"):
            if e[end] not in node_ids:
                raise ValueError(f"edge endpoint '{e[end]}' not in nodes")
    return graph


def load_parameters(path: Path = PARAMS_PATH) -> dict:
    raw = load_yaml(path)
    return {p["id"]: p for p in raw["parameters"]}


def downstream_edges(graph: dict, node_id: str) -> list[dict]:
    return [e for e in graph["edges"] if e["from"] == node_id]


def propagate_shock(
    graph: dict,
    start_node: str,
    shock_pct: float,
    max_hops: int = 2,
    min_weight: float = 0.01,
) -> dict[str, float]:
    """冲击传导（BFS）。

    返回 {节点: 影响百分比}，含起点自身（shock_pct）。
    路径影响 = shock_pct × 路径上各 value_share 之积；
    同一节点多条路径取影响绝对值最大者（避免重复计数放大）。
    忽略单条权重 < min_weight 的边（截断阈值）。
    """
    node_ids = {n["id"] for n in graph["nodes"]}
    if start_node not in node_ids:
        raise ValueError(f"unknown node '{start_node}'")

    impacts: dict[str, float] = {start_node: shock_pct}
    frontier: list[tuple[str, float, int]] = [(start_node, shock_pct, 0)]
    while frontier:
        node, carried, hops = frontier.pop(0)
        if hops >= max_hops:
            continue
        for edge in downstream_edges(graph, node):
            w = float(edge["value_share"])
            if abs(w) < min_weight:
                continue
            nxt, impact = edge["to"], carried * w
            if abs(impact) > abs(impacts.get(nxt, 0.0)):
                impacts[nxt] = impact
            frontier.append((nxt, impact, hops + 1))
    return impacts


def hbm_value_per_gpu_usd(gpu_model: str, params: dict) -> float:
    """单卡 HBM 价值量 = 单卡容量 × 单价（参数 P003 × P004）。"""
    capacity = params["P003"]["value"][gpu_model]
    price = params["P004"]["value"]
    return float(capacity) * float(price)


def annual_hbm_market_usd(params: dict) -> float:
    """HBM 年市场空间 = GPU 出货 × 混合单卡容量 × 单价。

    混合单卡容量按 P003 各代际简单平均（原型近似，后续按出货结构加权）。
    """
    units = float(params["P014"]["value"])
    avg_capacity = sum(params["P003"]["value"].values()) / len(params["P003"]["value"])
    return units * avg_capacity * float(params["P004"]["value"])


def hyperscaler_server_spend_usd_bn(params: dict) -> float:
    """云厂 capex → 服务器支出 = 逐家 capex 合计 × 服务器占比（P010A-D × P011）。

    P010 为派生校验值，应等于 P010A-D 之和（一致性由测试保证）。
    """
    capex = sum(float(params[p]["value"]) for p in ("P010A", "P010B", "P010C", "P010D"))
    return capex * float(params["P011"]["value"])


def demo() -> None:
    graph = load_graph()
    params = load_parameters()

    print("=== ChainScope 传导引擎 demo ===\n")
    print("[场景] 四大云厂 2026 capex 超预期上调 +10%，沿链传导：")
    impacts = propagate_shock(graph, "hyperscalers", 10.0, max_hops=3)
    name = {n["id"]: n["name"] for n in graph["nodes"]}
    for node, impact in sorted(impacts.items(), key=lambda kv: -abs(kv[1])):
        print(f"  {name[node]:<16} {impact:+8.2f}%")

    print("\n[价值量换算]")
    capex_bn = hyperscaler_server_spend_usd_bn(params)
    print(f"  云厂 capex 中服务器支出: {capex_bn:.1f} (bn USD)")
    for model in ("B200", "GB300"):
        v = hbm_value_per_gpu_usd(model, params)
        print(f"  单卡 HBM 价值量({model}): {v:,.0f} USD")
    hbm_mkt = annual_hbm_market_usd(params)
    print(f"  HBM 年市场空间(示意): {hbm_mkt / 1e9:.1f} bn USD")


if __name__ == "__main__":
    demo()
