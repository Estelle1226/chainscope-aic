"""Agent 执行后端：把"判断力"阶段与确定性控制器解耦。

约定（docs/team-workflow.md §4）：
  - 控制器（run_weekly.py）只负责调度、规则判定、引擎调用与落盘；
  - agent 的判断力（Monitor 映射、多空论证、Editor 成稿）由外部执行体完成
    —— 人、LLM runtime 或 API；
  - JsonFileBackend 是交接协议：agent 输出 = run/agent/<role>.json。
    不存在 -> 控制器把输入写盘并抛 PendingAgentInput（等待执行体）；
    已存在 -> 读入（运行可回放、可审计）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PendingAgentInput(Exception):
    role: str
    input_path: Path
    prompt_path: str

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return (
            f"[pending] role={self.role}\n"
            f"  按 prompts/{self.role}.md 的契约，用输入文件产出 JSON：\n"
            f"  input : {self.input_path}\n"
            f"  output: {self.input_path} （同路径写回，即完成本阶段）"
        )


class JsonFileBackend:
    """agent 输出以 JSON 文件交接；缺文件时由控制器先写好输入。"""

    def __init__(self, agent_dir: Path):
        self.agent_dir = agent_dir

    def run(self, role: str, payload: dict) -> dict:
        path = self.agent_dir / f"{role}.json"
        if not path.exists():
            self.agent_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            raise PendingAgentInput(role, path, f"prompts/{role}.md")
        return json.loads(path.read_text(encoding="utf-8"))
