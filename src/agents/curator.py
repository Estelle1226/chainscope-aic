"""Curator Agent：价值量参数核对与修改建议（设计桩）。

职责（prompts/curator.md）：比对 new evidence 与 parameters.yaml，
若建议修改，输出 ParameterDiff（新值、出处、source_type、置信度、理由）。
边界：只读参数库；无直接修改权——diff 提交 Owner 审批，
批准后由确定性脚本落库（两阶段规则，见 docs/team-workflow.md §4）。
本文件为 D1 设计桩，run() 在 D4-D6 实现。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ParameterDiff:
    param_id: str
    old_value: object
    proposed_value: object
    source: str
    source_type: str  # filing | earnings_call | press | estimate
    confidence: str  # high | medium | low
    rationale: str


@dataclass
class CuratorAgent:
    name: str = "curator"
    prompt_path: str = "prompts/curator.md"
    permissions: tuple[str, ...] = ("read:parameters", "propose:parameter_diff")

    def run(self, evidence: list[dict]) -> list[ParameterDiff]:  # pragma: no cover
        raise NotImplementedError("D4-D6 实现：比对证据与参数 -> 输出 diff 建议（不直接写库）")
