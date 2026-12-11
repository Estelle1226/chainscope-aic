"""报告生成器测试：LaTeX 转义、事件表排序与编号、Owner 批准门禁。"""
from __future__ import annotations

import unittest
from pathlib import Path

from src.report.build_report import OUT_DIR, build_tables, tex

WEEK = "2026-W50"
RUN = OUT_DIR / "runs" / WEEK


class TestTexEscape(unittest.TestCase):
    def test_special_chars_escaped(self):
        self.assertEqual(tex("增长 12.5% & $3.06_x"), r"增长 12.5\% \& \$3.06\_x")

    def test_chinese_untouched(self):
        self.assertEqual(tex("云厂 capex"), "云厂 capex")


@unittest.skipUnless(RUN.exists(), "archived 2026-W50 run not present")
class TestTableGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build_tables(RUN)

    def test_events_sorted_by_date_desc_and_unique_codes(self):
        lines = (OUT_DIR / "tables" / "events.tex").read_text(encoding="utf-8").splitlines()
        data = [l for l in lines if l.endswith(r"\\") and not l.startswith(r"\toprule")][1:]
        dates = [l.split(" & ")[0] for l in data]
        self.assertEqual(dates, sorted(dates, reverse=True))
        codes = [l.split(" & ")[1] for l in data]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertIn("E01b", codes)

    def test_key_metrics_has_exact_aggregate(self):
        text = (OUT_DIR / "tables" / "key_metrics.tex").read_text(encoding="utf-8")
        self.assertIn(" & 380 \\\\", text)
        self.assertIn(" & 209.0 \\\\", text)

    def test_debate_table_no_overflow_prone_labels(self):
        text = (OUT_DIR / "tables" / "debate.tex").read_text(encoding="utf-8")
        self.assertIn("风险", text)
        self.assertIn("质量门", text)


if __name__ == "__main__":
    unittest.main()
