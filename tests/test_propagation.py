"""ChainScope 传导引擎单元测试。

验证规则（见 docs/team-workflow.md §7）：计算引擎的数学正确性
由确定性测试保证，agent 与 Owner 都以此为准复核测算输出。
"""
from __future__ import annotations

import unittest
from pathlib import Path

from src.calc.propagation import (
    annual_hbm_market_usd,
    hbm_value_per_gpu_usd,
    hyperscaler_server_spend_usd_bn,
    load_graph,
    load_parameters,
    propagate_shock,
)

ROOT = Path(__file__).resolve().parents[1]

TOY_GRAPH = {
    "nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}],
    "edges": [
        {"from": "a", "to": "b", "value_share": 0.5},
        {"from": "b", "to": "c", "value_share": 0.4},
        {"from": "a", "to": "d", "value_share": 0.001},  # 低于截断阈值
    ],
}


class TestPropagation(unittest.TestCase):
    def test_single_hop(self):
        impacts = propagate_shock(TOY_GRAPH, "a", 10.0, max_hops=1)
        self.assertAlmostEqual(impacts["b"], 5.0)
        self.assertNotIn("c", impacts)

    def test_multi_hop_multiplies_weights(self):
        impacts = propagate_shock(TOY_GRAPH, "a", 10.0, max_hops=3)
        self.assertAlmostEqual(impacts["c"], 10.0 * 0.5 * 0.4)

    def test_min_weight_cutoff(self):
        impacts = propagate_shock(TOY_GRAPH, "a", 10.0, max_hops=1, min_weight=0.01)
        self.assertNotIn("d", impacts)

    def test_unknown_node_raises(self):
        with self.assertRaises(ValueError):
            propagate_shock(TOY_GRAPH, "zzz", 10.0)

    def test_shock_preserved_at_start(self):
        impacts = propagate_shock(TOY_GRAPH, "a", -7.5)
        self.assertAlmostEqual(impacts["a"], -7.5)


class TestRealChainData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load_graph(ROOT / "data" / "chain" / "chain_graph.yaml")
        cls.params = load_parameters(ROOT / "data" / "chain" / "parameters.yaml")

    def test_chain_graph_valid(self):
        self.assertGreaterEqual(len(self.graph["nodes"]), 8)
        self.assertGreaterEqual(len(self.graph["edges"]), 10)

    def test_hyperscaler_shock_reaches_hbm(self):
        impacts = propagate_shock(self.graph, "hyperscalers", 10.0, max_hops=4)
        self.assertIn("hbm", impacts)
        self.assertGreater(impacts["hbm"], 0)

    def test_hbm_value_per_gpu_scales_with_model(self):
        v_b200 = hbm_value_per_gpu_usd("B200", self.params)
        v_gb300 = hbm_value_per_gpu_usd("GB300", self.params)
        self.assertGreater(v_gb300, v_b200)

    def test_annual_hbm_market_magnitude(self):
        mkt = annual_hbm_market_usd(self.params)
        self.assertGreater(mkt, 1e10)  # > 10 bn USD 量级合理性
        self.assertLess(mkt, 1e12)

    def test_hyperscaler_server_spend(self):
        spend = hyperscaler_server_spend_usd_bn(self.params)
        self.assertAlmostEqual(spend, 380 * 0.55, places=6)

    def test_per_company_capex_matches_aggregate(self):
        per_company = sum(
            float(self.params[f"P010{c}"]["value"]) for c in "ABCD"
        )
        self.assertAlmostEqual(per_company, float(self.params["P010"]["value"]))


if __name__ == "__main__":
    unittest.main()
