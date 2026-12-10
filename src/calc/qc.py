"""Editor 质量门（确定性部分）：可机器检查的规则全部在这里。

边界（docs/team-workflow.md §4）：Editor agent 负责成稿与综合判断，
但"每方来源数 >=3"、"引用参数存在"、"无投资建议措辞"是可确定性检查的
规则，由本模块执行，结果写入质检清单；任一 gate 不通过则打回对应 agent。
"""
from __future__ import annotations

from dataclasses import dataclass

from src.calc.propagation import load_parameters


@dataclass
class QualityGate:
    item: str
    passed: bool
    detail: str


def _brief_text(brief: dict) -> str:
    parts = [brief.get("thesis", ""), brief.get("caveats", "")]
    for ev in brief.get("evidence", []):
        parts.append(str(ev.get("point", "")))
    return " ".join(parts)


def check_brief(brief: dict, params: dict, min_sources: int, banned: list[str]) -> list[QualityGate]:
    gates = []

    n_sources = len({ev.get("source") for ev in brief.get("evidence", []) if ev.get("source")})
    gates.append(QualityGate(
        "来源数量",
        n_sources >= min_sources,
        f"{n_sources} 个独立来源（要求 >= {min_sources}）",
    ))

    missing = [
        ref
        for ev in brief.get("evidence", [])
        for ref in ev.get("param_refs", [])
        if ref not in params
    ]
    gates.append(QualityGate(
        "参数引用存在",
        not missing,
        "全部存在" if not missing else f"未知参数编号: {sorted(set(missing))}",
    ))

    text = _brief_text(brief).lower()
    hits = [p for p in banned if p.lower() in text]
    gates.append(QualityGate(
        "措辞合规（无投资建议）",
        not hits,
        "未检出违禁措辞" if not hits else f"检出: {hits}",
    ))

    return gates


def all_passed(gates: list[QualityGate]) -> bool:
    return all(g.passed for g in gates)
