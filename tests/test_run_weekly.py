"""周度管线的回放测试：用已归档的 2026-W50 运行目录验证端到端确定性。

验证目标（docs/team-workflow.md §7）：
  - 给定相同的 feed / 配置 / agent 输出，管线重放报告逐字节一致（可复算）；
  - 各阶段产物结构完整（inputs / agent / engine / qc / report）；
  - 触发判定符合 run_config.yaml 的规则。
运行前需先存在 output/runs/2026-W50（由 git 归档提供），否则跳过。
"""
from __future__ import annotations

import json
import unittest

from src.backends import JsonFileBackend
from src.calc.propagation import load_graph
from src.run_weekly import (
    OUT_DIR,
    load_config,
    stage_editor,
    stage_monitor,
    stage_qc,
    stage_triggers,
)

WEEK = "2026-W50"
ARCHIVED = OUT_DIR / "runs" / WEEK


@unittest.skipUnless(ARCHIVED.exists(), "archived 2026-W50 run not present")
class TestReplayDeterminism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_graph()
        cls.config = load_config()
        cls.config["week"] = WEEK
        cls.feed = json.loads(
            (ARCHIVED / "inputs" / "feed.json").read_text(encoding="utf-8")
        )["events"]
        cls.triggers = json.loads(
            (ARCHIVED / "engine" / "triggers.json").read_text(encoding="utf-8")
        )

    def test_full_replay_byte_identical(self):
        expected = (ARCHIVED / "report.md").read_text(encoding="utf-8")
        events = stage_monitor(ARCHIVED, self.feed, self.graph, JsonFileBackend(ARCHIVED / "agent"))
        triggers = stage_triggers(ARCHIVED, self.config, events, self.graph)
        briefs = {
            side: json.loads((ARCHIVED / "agent" / f"debate-{side}.json").read_text(encoding="utf-8"))
            for side in ("bull", "bear")
        }
        qc = stage_qc(ARCHIVED, self.config, briefs)
        failed = [g for gates in qc.values() for g in gates if not g["passed"]]
        self.assertFalse(failed)
        markdown = stage_editor(ARCHIVED, self.config, triggers, JsonFileBackend(ARCHIVED / "agent"))
        self.assertEqual(markdown, expected)

    def test_run_dir_structure(self):
        for sub in ("agent", "engine", "qc", "inputs"):
            self.assertTrue((ARCHIVED / sub).is_dir(), f"missing {sub}/")
        for f in ("monitor.json", "debate-bull.json", "debate-bear.json", "editor.json"):
            self.assertTrue((ARCHIVED / "agent" / f).exists(), f"missing agent/{f}")
        self.assertTrue((ARCHIVED / "report.md").exists())

    def test_triggers_match_config_rules(self):
        tmin = self.config["triggers"]["materiality_min"]
        for e in self.triggers["event_triggers"]:
            self.assertGreaterEqual(e["materiality"], tmin)
        dthr = self.config["triggers"]["divergence_threshold_pp"]
        for f in self.triggers["divergence_flags"]:
            self.assertGreaterEqual(abs(f["residual_pp"]), dthr)
        topic_residual = next(
            f["residual_pp"] for f in self.triggers["divergence_flags"]
            if f["node_id"] == self.triggers["debate_topic"]
        )
        self.assertEqual(
            abs(topic_residual),
            max(abs(f["residual_pp"]) for f in self.triggers["divergence_flags"]),
        )


if __name__ == "__main__":
    unittest.main()
