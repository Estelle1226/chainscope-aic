"""行情快照抓取：Yahoo Finance chart API（数据层，不属于计算引擎）。

职责边界（见 docs/team-workflow.md）：网络请求只发生在数据层（src/data/），
计算引擎（src/calc/）只读取落盘的 CSV 快照，保证测算可复算。
输出：data/market/price_snapshot.csv + price_snapshot.meta.json（含每票抓取状态）。
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
GRAPH_PATH = ROOT / "data" / "chain" / "chain_graph.yaml"
OUT_DIR = ROOT / "data" / "market"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=1mo"


def ticker_node_map(graph: dict) -> dict[str, str]:
    """ticker -> node_id，单一事实来源为链图。"""
    return {
        t: n["id"]
        for n in graph["nodes"]
        for t in n.get("tickers", [])
    }


def fetch_one(ticker: str) -> dict:
    req = urllib.request.Request(
        YAHOO_URL.format(t=ticker),
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read())
    result = payload["chart"]["result"][0]
    ts = result["timestamp"]
    closes = result["indicators"]["quote"][0]["close"]
    pairs = [(t, c) for t, c in zip(ts, closes) if c is not None]
    if len(pairs) < 2:
        raise ValueError("insufficient data points")
    (t0, c0), (t1, c1) = pairs[0], pairs[-1]
    return {
        "first_date": datetime.fromtimestamp(t0, tz=timezone.utc).date().isoformat(),
        "last_date": datetime.fromtimestamp(t1, tz=timezone.utc).date().isoformat(),
        "first_close": round(float(c0), 4),
        "last_close": round(float(c1), 4),
        "pct_change": round((float(c1) / float(c0) - 1.0) * 100.0, 2),
    }


def main() -> None:
    graph = yaml.safe_load(GRAPH_PATH.read_text(encoding="utf-8"))
    tmap = ticker_node_map(graph)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    rows, status = [], {}
    for ticker in sorted(tmap):
        try:
            quote = fetch_one(ticker)
            rows.append({"ticker": ticker, "node_id": tmap[ticker], **quote})
            status[ticker] = "ok"
        except Exception as exc:  # noqa: BLE001 - 抓取失败记录状态后跳过
            status[ticker] = f"fail: {exc}"
        time.sleep(0.3)

    csv_path = OUT_DIR / "price_snapshot.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    meta = {
        "source": "Yahoo Finance chart API (query1.finance.yahoo.com)",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window": "1mo, daily close",
        "window_label": f"{min(r['first_date'] for r in rows)} 至 {max(r['last_date'] for r in rows)}" if rows else "",
        "ok": sum(1 for v in status.values() if v == "ok"),
        "fail": sum(1 for v in status.values() if v != "ok"),
        "status": status,
    }
    (OUT_DIR / "price_snapshot.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"saved {len(rows)} tickers -> {csv_path} (ok={meta['ok']}, fail={meta['fail']})")
    for t, s in status.items():
        if s != "ok":
            print(f"  SKIP {t}: {s}")


if __name__ == "__main__":
    main()
