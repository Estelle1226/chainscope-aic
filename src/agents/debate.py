"""Bull / Bear Agents：触发式多空辩论（设计桩）。

触发条件（控制器规则）：事件 materiality >= 4，或价格与模型测算背离超阈值。
职责（prompts/debate-bull.md / debate-bear.md）：基于传导测算结果与证据包，
分别输出多方/空方 brief：论点、>=3 个独立来源的证据、引用参数编号。
边界：只读；禁止评级/目标价等投资建议措辞；引用测算必须来自确定性引擎输出。
本文件为 D1 设计桩，run() 在 D4-D6 实现。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DebateBrief:
    side: str  # bull | bear
    node_id: str
    thesis: str
    evidence: list[dict]  # 每条 {point, source, param_refs[]}
    caveats: str


@dataclass
class DebateAgent:
    side: str  # bull | bear
    prompt_path: str = ""  # 实例化时按 side 指定
    permissions: tuple[str, ...] = ("read:graph+params+engine_output",)

    def run(self, event: dict, engine_output: dict, evidence_pack: dict) -> DebateBrief:  # pragma: no cover
        raise NotImplementedError("D4-D6 实现：基于引擎测算与证据包生成本方 brief")
