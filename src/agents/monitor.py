"""Monitor Agent：事件筛选与链上节点映射（设计桩）。

职责（prompts/monitor.md）：从原始事件流中筛出与链上节点相关的事件，
输出结构化 JSON：{node_id, event_type, materiality(1-5), summary, sources[]}。
边界：只读链图；不做计算；无法判断时标低置信度，不编造。
本文件为 D1 设计桩：定义角色契约，run() 在 D4-D6 接入真实事件源后实现。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Event:
    node_id: str
    event_type: str  # earnings | guidance | supply_chain | policy | price_action | other
    materiality: int  # 1-5；>=4 触发辩论（控制器规则）
    summary: str
    sources: list[str] = field(default_factory=list)


@dataclass
class MonitorAgent:
    name: str = "monitor"
    prompt_path: str = "prompts/monitor.md"
    permissions: tuple[str, ...] = ("read:chain_graph",)

    def run(self, raw_feed: list[dict]) -> list[Event]:  # pragma: no cover - D4 实现
        raise NotImplementedError("D4 接入事件源后实现：筛选 -> 映射 -> 重大性打分")
