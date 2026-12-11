"""背离检测单元测试（toy 图 + 手工快照，不依赖真实行情）。"""
from __future__ import annotations

import unittest

from src.calc.divergence import divergence_report, node_actual_moves

TOY_GRAPH = {
    "nodes": [
        {"id": "gpu", "name": "GPU", "tickers": ["G1", "G2"]},
        {"id": "hbm", "name": "HBM", "tickers": ["H1"]},
        {"id": "idle", "name": "无关环节", "tickers": ["X1"]},
    ],
    "edges": [
        {"from": "gpu", "to": "hbm", "value_share": 0.2},
    ],
}

SNAPSHOT = {
    "G1": {"pct_change": "10.0"},
    "G2": {"pct_change": "12.0"},
    "H1": {"pct_change": "4.0"},
    "X1": {"pct_change": "-8.0"},
}


class TestNodeActualMoves(unittest.TestCase):
    def test_mean_of_constituents(self):
        moves = node_actual_moves(TOY_GRAPH, SNAPSHOT)
        self.assertAlmostEqual(moves["gpu"], 11.0)
        self.assertAlmostEqual(moves["hbm"], 4.0)
        self.assertAlmostEqual(moves["idle"], -8.0)


class TestDivergenceReport(unittest.TestCase):
    def test_explained_math_and_flagging(self):
        rows = divergence_report(TOY_GRAPH, SNAPSHOT, "gpu", threshold_pp=5.0)
        by_id = {r.node_id: r for r in rows}

        gpu = by_id["gpu"]
        self.assertAlmostEqual(gpu.actual_pct, 11.0)
        self.assertAlmostEqual(gpu.explained_pct, 11.0)
        self.assertAlmostEqual(gpu.residual_pp, 0.0)
        self.assertFalse(gpu.flagged)

        hbm = by_id["hbm"]
        self.assertAlmostEqual(hbm.explained_pct, 11.0 * 0.2)  # 传导可解释 2.2%
        self.assertAlmostEqual(hbm.residual_pp, 4.0 - 2.2)     # 残差 +1.8pp
        self.assertFalse(hbm.flagged)

        idle = by_id["idle"]  # 模型无可解释成分，实际 -8% -> 残差 -8pp
        self.assertAlmostEqual(idle.explained_pct, 0.0)
        self.assertTrue(idle.flagged)

    def test_sorted_by_abs_residual(self):
        rows = divergence_report(TOY_GRAPH, SNAPSHOT, "gpu")
        self.assertEqual(rows[0].node_id, "idle")

    def test_residual_matches_displayed_components(self):
        """残差须由已舍入的展示值相减（HBM 0.17 - (-3.27) = 3.44，而非全精度算完再舍入）。"""
        snap = {
            "G1": {"pct_change": "10.0"},
            "G2": {"pct_change": "10.0"},
            "H1": {"pct_change": "4.635"},
            "X1": {"pct_change": "-8.0"},
        }
        rows = divergence_report(TOY_GRAPH, snap, "gpu")
        for r in rows:
            self.assertAlmostEqual(r.residual_pp, round(r.actual_pct - r.explained_pct, 2), places=6)

    def test_unknown_origin_raises(self):
        with self.assertRaises(ValueError):
            divergence_report(TOY_GRAPH, SNAPSHOT, "zzz")


if __name__ == "__main__":
    unittest.main()
