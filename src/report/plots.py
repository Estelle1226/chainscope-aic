"""周报图表生成（plot skill 规范）：价格实际涨幅 vs 模型可解释涨幅。

输出：
  - output/figures/divergence.pdf：供 LaTeX 嵌入（矢量，不带重复标题/来源注，由 report/sections/ 提供）
  - output/figures/divergence.png：独立 300dpi 图（带标题与来源注）
约定：单位为窗口期涨跌幅（%），非年化、未含股息再投资（Yahoo 未复权收盘口径）；
先写临时文件、校验后再替换正式输出，避免失败刷新覆盖旧图。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

MEMO_BLUE = "#203E70"
LIGHT_BLUE = "#A6B7D4"

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 100,
    "savefig.dpi": 300,
    "font.size": 8.5,
    "axes.labelsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "pdf.fonttype": 42,
})


def render_divergence(rows: list[dict], out_dir: Path, window_label: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: abs(r["residual_pp"]))
    name_map = {
        "neocloud": "Neocloud",
        "odm": "服务器 ODM",
        "foundry": "代工/CoWoS",
        "power_cooling": "电力与散热",
        "networking": "网络芯片",
        "hyperscalers": "云厂",
        "apps": "应用",
        "hbm": "HBM 存储",
        "optical": "光模块",
        "gpu": "GPU（锚点）",
    }
    labels = [name_map.get(r["node_id"], r["node_name"]) for r in ordered]
    actual = np.array([r["actual_pct"] for r in ordered], dtype=float)
    explained = np.array([r["explained_pct"] for r in ordered], dtype=float)

    y = np.arange(len(ordered))
    h = 0.36

    for with_title in (False, True):
        figsize = (5.6, 4.6) if with_title else (4.4, 3.9)
        fig, ax = plt.subplots(figsize=figsize)
        ax.barh(y + h / 2, actual, height=h, color=MEMO_BLUE, label="窗口期实际涨跌幅")
        ax.barh(y - h / 2, explained, height=h, color=LIGHT_BLUE, label="模型可解释涨跌幅（GPU 锚点）")
        ax.axvline(0, color="black", linewidth=0.7)
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=8.5 if not with_title else 9.5)
        ax.set_xlabel("窗口期涨跌幅（%）")
        ax.tick_params(axis="x", labelsize=8)
        xmax = max(abs(actual.max()), abs(actual.min())) * 1.15
        ax.set_xlim(-xmax, xmax * 0.35)
        ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01, 1.0, 0.12), fontsize=8, handlelength=1.2)
        if with_title:
            fig.suptitle("AI 算力链：窗口期价格 vs 模型可解释涨幅", x=0.02, y=1.02, ha="left", fontsize=11)
            fig.text(0.01, -0.02, f"来源：Yahoo Finance 快照（{window_label}）；测算：ChainScope propagation.py。", fontsize=7.5)
        fig.tight_layout()
        ext = "png" if with_title else "pdf"
        target = out_dir / f"divergence.{ext}"
        tmp = out_dir / f"divergence.tmp.{ext}"
        fig.savefig(tmp, bbox_inches="tight")
        plt.close(fig)
        if not tmp.exists() or tmp.stat().st_size < 1000:
            raise RuntimeError(f"figure render failed: {tmp}")
        tmp.replace(target)

    return out_dir / "divergence.pdf", out_dir / "divergence.png"
