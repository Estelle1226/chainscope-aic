"""质量门（QC）与打回恢复路径测试。

证明 docs/team-workflow.md §4 的三项确定性规则真实拦截不合格输出：
  - 独立来源不足 -> 打回；
  - 引用不存在的参数编号 -> 打回；
  - 出现评级/买卖建议等违禁措辞 -> 打回；
  - 修正后复检通过（恢复）。
"""
from __future__ import annotations

import copy
import unittest

from src.calc.qc import all_passed, check_brief

PARAMS = {"P009": {}, "P016": {}}
BANNED = ["买入", "卖出", "目标价", "评级", "推荐", "buy rating", "price target"]

GOOD_BRIEF = {
    "side": "bull",
    "node_id": "neocloud",
    "thesis": "租金企稳且融资窗口重开",
    "evidence": [
        {"point": "新发贷款定价下行", "source": "https://a.example/1", "param_refs": ["P016"]},
        {"point": "全线上调租用价格", "source": "https://b.example/2", "param_refs": ["P009"]},
        {"point": "终端 capex 未下修", "source": "https://c.example/3", "param_refs": []},
    ],
    "caveats": "存量浮动利率债务对利率路径敏感",
}


class TestQualityGates(unittest.TestCase):
    def test_good_brief_passes_all_gates(self):
        gates = check_brief(GOOD_BRIEF, PARAMS, 3, BANNED)
        self.assertTrue(all_passed(gates))

    def test_insufficient_sources_rejected(self):
        bad = copy.deepcopy(GOOD_BRIEF)
        bad["evidence"] = bad["evidence"][:2]
        gates = check_brief(bad, PARAMS, 3, BANNED)
        self.assertFalse(all_passed(gates))
        self.assertFalse(next(g for g in gates if g.item == "来源数量").passed)

    def test_duplicate_sources_count_once(self):
        bad = copy.deepcopy(GOOD_BRIEF)
        for ev in bad["evidence"]:
            ev["source"] = "https://a.example/1"
        gates = check_brief(bad, PARAMS, 3, BANNED)
        self.assertFalse(all_passed(gates))

    def test_unknown_param_ref_rejected(self):
        bad = copy.deepcopy(GOOD_BRIEF)
        bad["evidence"][0]["param_refs"] = ["P999"]
        gates = check_brief(bad, PARAMS, 3, BANNED)
        self.assertFalse(all_passed(gates))
        self.assertFalse(next(g for g in gates if g.item == "参数引用存在").passed)

    def test_banned_phrase_in_caveats_rejected(self):
        bad = copy.deepcopy(GOOD_BRIEF)
        bad["caveats"] = "建议买入并上调目标价"
        gates = check_brief(bad, PARAMS, 3, BANNED)
        self.assertFalse(all_passed(gates))
        gate = next(g for g in gates if g.item.startswith("措辞合规"))
        self.assertIn("买入", gate.detail)
        self.assertIn("目标价", gate.detail)

    def test_recovery_after_fix(self):
        bad = copy.deepcopy(GOOD_BRIEF)
        bad["thesis"] = "强烈推荐买入"
        self.assertFalse(all_passed(check_brief(bad, PARAMS, 3, BANNED)))
        bad["thesis"] = GOOD_BRIEF["thesis"]
        self.assertTrue(all_passed(check_brief(bad, PARAMS, 3, BANNED)))


if __name__ == "__main__":
    unittest.main()
