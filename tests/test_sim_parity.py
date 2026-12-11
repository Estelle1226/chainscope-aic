"""跨语言一致性测试：网页模拟器 sim.js 必须与 Python 引擎 propagate_shock 完全一致。

在多种起点、冲击幅度、跳数与截断阈值下对比两侧输出，防止前端展示与后台引擎漂移。
无 node 环境时跳过（不影响纯 Python 使用）。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from src.calc.propagation import CHAIN_PATH, load_graph, propagate_shock

SIM_JS = Path(__file__).resolve().parents[1] / "src" / "site" / "static" / "sim.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node not installed")
class TestSimulatorParity(unittest.TestCase):
    def _js_propagate(self, scenarios: list[tuple]) -> list[dict]:
        payload = json.dumps({
            "graph": load_graph(),
            "scenarios": scenarios,
        })
        script = (
            f"const sim=require({json.dumps(str(SIM_JS))});"
            f"const p=JSON.parse(process.argv[1]);"
            "const out=p.scenarios.map(([s,v,h,m])=>sim.propagateShock(p.graph,s,v,h,m));"
            "console.log(JSON.stringify(out));"
        )
        res = subprocess.run([NODE, "-e", script, payload], capture_output=True, text=True, check=True)
        return json.loads(res.stdout)

    def test_parity_across_scenarios(self):
        graph = load_graph()
        scenarios = [
            (origin, shock, hops, minw)
            for origin in ("hyperscalers", "gpu", "odm", "neocloud", "hbm")
            for shock in (10.0, -10.0, 25.0, -18.19)
            for hops in (1, 2, 3)
            for minw in (0.01, 0.0, 0.05)
        ]
        js_results = self._js_propagate(scenarios)
        self.assertEqual(len(js_results), len(scenarios))
        for sc, js_imp in zip(scenarios, js_results):
            py_imp = propagate_shock(graph, *sc)
            self.assertEqual(set(py_imp), set(js_imp), f"node set mismatch for {sc}")
            for k, v in py_imp.items():
                self.assertAlmostEqual(v, js_imp[k], places=9, msg=f"value mismatch for {sc} node {k}")

    def test_unknown_node_rejected_both(self):
        with self.assertRaises(ValueError):
            propagate_shock(load_graph(), "zzz", 10.0)
        with self.assertRaises(subprocess.CalledProcessError):
            self._js_propagate([("zzz", 10.0, 2, 0.01)])


if __name__ == "__main__":
    unittest.main()
