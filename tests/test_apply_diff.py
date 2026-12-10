"""apply_diff 审批流的单元测试。

覆盖：schema 校验、乐观并发（old_value 不匹配拒绝）、手术编辑保留注释、
add/update 语义、changelog 追加。测试使用内存中的小型参数文件文本，
不触碰真实 data/chain/parameters.yaml。
"""
from __future__ import annotations

import unittest
from pathlib import Path

from src.calc.apply_diff import apply_batch, parse_diff

FIXTURE = """# header comment must survive
meta:
  version: 0.1.0

parameters:
  - id: P001
    name: test_param
    desc: 测试参数
    value: 0.65
    unit: ratio
    source_type: estimate
    source: 初始来源
    confidence: medium
    changelog:
      - {date: "2026-12-10", by: owner, note: 初始值}
"""


def make_batch(diffs):
    return {"batch_id": "TEST-01", "proposed_by": "curator-agent", "diffs": diffs}


class TestParseDiff(unittest.TestCase):
    def test_missing_meta_rejected(self):
        with self.assertRaises(ValueError):
            parse_diff({"op": "update", "param_id": "P001", "proposed_value": 1})

    def test_bad_enum_rejected(self):
        raw = {
            "op": "update", "param_id": "P001", "proposed_value": 1,
            "source": "s", "source_type": "blog", "confidence": "low", "rationale": "r",
        }
        with self.assertRaises(ValueError):
            parse_diff(raw)


class TestApplyBatch(unittest.TestCase):
    def _write(self, tmp: Path, text: str = FIXTURE) -> Path:
        p = tmp / "parameters.yaml"
        p.write_text(text, encoding="utf-8")
        return p

    def test_update_preserves_comments_and_appends_changelog(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = self._write(Path(d))
            batch = make_batch([{
                "op": "update", "param_id": "P001",
                "old_value": 0.65, "proposed_value": 0.7,
                "source": "新证据来源", "source_type": "earnings_call",
                "confidence": "high", "rationale": "电话会确认",
            }])
            new_text = apply_batch(p, batch, "2026-12-11")
            self.assertIn("# header comment must survive", new_text)
            self.assertIn("value: 0.7", new_text)
            self.assertIn('by: owner, note: "approved batch TEST-01: 电话会确认"', new_text)
            self.assertIn('note: 初始值', new_text)  # 旧记录保留

    def test_stale_old_value_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = self._write(Path(d))
            batch = make_batch([{
                "op": "update", "param_id": "P001",
                "old_value": 0.99, "proposed_value": 0.7,
                "source": "s", "source_type": "press", "confidence": "low", "rationale": "r",
            }])
            with self.assertRaises(ValueError):
                apply_batch(p, batch, "2026-12-11")

    def test_add_inserts_new_block(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = self._write(Path(d))
            batch = make_batch([{
                "op": "add",
                "source": "s", "source_type": "press", "confidence": "low", "rationale": "r",
                "param": {
                    "id": "P999", "name": "new_param", "desc": "新增",
                    "value": 42, "unit": "units",
                    "source_type": "press", "source": "s", "confidence": "low",
                },
            }])
            new_text = apply_batch(p, batch, "2026-12-11")
            self.assertIn("P999", new_text)
            self.assertIn("value: 42", new_text)

    def test_add_duplicate_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = self._write(Path(d))
            batch = make_batch([{
                "op": "add",
                "source": "s", "source_type": "press", "confidence": "low", "rationale": "r",
                "param": {"id": "P001", "value": 1},
            }])
            with self.assertRaises(ValueError):
                apply_batch(p, batch, "2026-12-11")


if __name__ == "__main__":
    unittest.main()
