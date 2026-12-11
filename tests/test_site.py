"""静态站点生成器测试：产物完整、本地资源引用全部存在、数据与源文件一致。"""
from __future__ import annotations

import re
import unittest

from src.site.build_site import ROOT, SITE_DIR, build


class TestSiteBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build("2026-W50")
        cls.html = (SITE_DIR / "index.html").read_text(encoding="utf-8")

    def test_required_files_exist(self):
        for rel in ("index.html", ".nojekyll", "assets/style.css", "assets/divergence.png",
                    "assets/ChainScope_2026-W50.pdf", "assets/data.js", "assets/sim.js", "assets/app.js"):
            self.assertTrue((SITE_DIR / rel).exists(), f"missing {rel}")

    def test_all_local_asset_references_resolve(self):
        refs = re.findall(r'(?:src|href)="([^"]+)"', self.html)
        local = [r for r in refs if not r.startswith(("http", "#"))]
        expected = {"assets/style.css", "assets/divergence.png", "assets/ChainScope_2026-W50.pdf",
                    "assets/data.js", "assets/sim.js", "assets/app.js"}
        self.assertTrue(expected.issubset(set(local)))
        for r in local:
            self.assertTrue((SITE_DIR / r).resolve().exists(), f"broken local ref: {r}")

    def test_interactive_hooks_present(self):
        for hook in ('id="sim-origin"', 'id="sim-shock"', 'id="sim-output"', 'id="node-detail"',
                     'class="chain-node"', 'data-step="step-6"', 'id="param-search"'):
            self.assertIn(hook, self.html)
        data_js = (SITE_DIR / "assets" / "data.js").read_text(encoding="utf-8")
        self.assertIn("window.CHAIN_DATA", data_js)
        self.assertIn("window.WORKFLOW_DATA", data_js)
        self.assertIn("review_items", data_js)

    def test_external_links_wellformed(self):
        urls = re.findall(r'href="(https?://[^"]+)"', self.html)
        self.assertGreaterEqual(len(urls), 8)
        for u in urls:
            self.assertNotIn(" ; ", u)

    def test_real_values_rendered(self):
        self.assertIn("李雨晴", self.html)
        self.assertIn("P016", self.html)
        self.assertIn("-18.08pp", self.html)
        self.assertIn("+3.44pp", self.html)
        self.assertNotIn("{{", self.html)

    def test_workflow_diagram_has_all_nodes(self):
        for node_id in ("apps", "hyperscalers", "neocloud", "gpu", "foundry", "hbm"):
            self.assertIn(node_id, self.html)


if __name__ == "__main__":
    unittest.main()
