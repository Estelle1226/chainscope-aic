"""Editor Agent：质量门检查与报告成稿（设计桩）。

职责（prompts/editor.md）：汇总周度材料（事件、测算、多空 brief、参数 changelog），
执行质量门逐项检查：参数溯源完整 / brief 每方 >=3 独立来源 /
无投资建议措辞 / 引用参数编号存在；输出报告草稿 + 质检清单。
边界：可组装报告，无发布权——发布必须 Owner 批准。
本文件为 D1 设计桩，run() 在 D4-D7 实现。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class QualityGate:
    item: str
    passed: bool
    detail: str


@dataclass
class EditorAgent:
    name: str = "editor"
    prompt_path: str = "prompts/editor.md"
    permissions: tuple[str, ...] = ("read:all_outputs", "write:draft_report")

    def check(self, materials: dict) -> list[QualityGate]:  # pragma: no cover
        raise NotImplementedError("D4-D7 实现：质量门逐项检查")

    def run(self, materials: dict) -> tuple[str, list[QualityGate]]:  # pragma: no cover
        raise NotImplementedError("D4-D7 实现：成稿 + 质检清单（发布需 Owner 批准）")
