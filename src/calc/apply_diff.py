"""参数变更审批流：Curator 提议 -> Owner 批准 -> 脚本落库（确定性）。

设计（docs/team-workflow.md §4）：agent 永不直接修改参数文件。
Curator 输出 batch JSON（diff 提议），本脚本做：
  1. 校验 schema 与来源字段（source_type/confidence 必填，枚举校验）；
  2. 乐观并发校验（diff 带 old_value 时须与现值一致，防止过期提议）；
  3. 无 --approve：只打印摘要，不写文件（待 Owner 决定）；
  4. 有 --approve：手术式文本编辑（不 YAML 往返，保留注释与格式），
     追加 changelog，原子写回。

用法：
  python src/calc/apply_diff.py examples/diff_p010_split.json          # 干跑
  python src/calc/apply_diff.py examples/diff_p010_split.json --approve # 落库
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARAMS_PATH = ROOT / "data" / "chain" / "parameters.yaml"

REQUIRED_META = ("source", "source_type", "confidence", "rationale")
SOURCE_TYPES = ("filing", "earnings_call", "press", "estimate")
CONFIDENCES = ("high", "medium", "low")
BLOCK_START = "  - id: "  # 参数块起始行（2 空格 + "- id: "）


@dataclass
class Diff:
    op: str  # update | add
    param_id: str
    meta: dict
    proposed_value: object = None
    old_value: object = None
    param: dict = None  # add 操作的完整参数定义


def load_batch(path: Path) -> dict:
    batch = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(batch.get("diffs"), list) or not batch["diffs"]:
        raise ValueError("batch must contain a non-empty 'diffs' list")
    return batch


def parse_diff(raw: dict) -> Diff:
    meta = {k: raw.get(k) for k in REQUIRED_META}
    missing = [k for k, v in meta.items() if not v]
    if missing:
        raise ValueError(f"diff missing required fields: {missing}")
    if meta["source_type"] not in SOURCE_TYPES:
        raise ValueError(f"source_type must be one of {SOURCE_TYPES}")
    if meta["confidence"] not in CONFIDENCES:
        raise ValueError(f"confidence must be one of {CONFIDENCES}")
    op = raw.get("op")
    if op == "update":
        if "param_id" not in raw or "proposed_value" not in raw:
            raise ValueError("update diff requires param_id + proposed_value")
        return Diff(op, raw["param_id"], meta, raw["proposed_value"], raw.get("old_value"))
    if op == "add":
        param = raw.get("param")
        if not param or "id" not in param or "value" not in param:
            raise ValueError("add diff requires a param dict with id and value")
        return Diff(op, param["id"], meta, param=param)
    raise ValueError(f"unknown op '{op}'")


# ---------- 纯文本手术编辑（保留注释与格式，不做 YAML 往返） ----------

def find_block(lines: list[str], param_id: str) -> tuple[int, int] | None:
    """返回参数块的 [start, end) 行区间；不存在返回 None。"""
    start = None
    for i, line in enumerate(lines):
        if line.startswith(BLOCK_START):
            if start is not None:
                return start, i
            if line[len(BLOCK_START):].strip() == param_id:
                start = i
    return (start, len(lines)) if start is not None else None


def _render_value(value: object) -> str:
    if isinstance(value, dict):
        inner = ", ".join(f"{k}: {v}" for k, v in value.items())
        return "{" + inner + "}"
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def _render_block(param: dict, date: str, note: str) -> list[str]:
    lines = [f"{BLOCK_START}{param['id']}\n"]
    for key in ("name", "desc"):
        if key in param:
            lines.append(f"    {key}: {param[key]}\n")
    lines.append(f"    value: {_render_value(param['value'])}\n")
    for key in ("unit", "source_type", "source", "confidence"):
        if key in param:
            lines.append(f"    {key}: {param[key]}\n")
    lines.append("    changelog:\n")
    lines.append(f'      - {{date: "{date}", by: owner, note: {note}}}\n')
    return lines


def apply_update(lines: list[str], diff: Diff, date: str, batch_id: str) -> list[str]:
    block = find_block(lines, diff.param_id)
    if block is None:
        raise ValueError(f"update target '{diff.param_id}' not found")
    start, end = block
    seg = lines[start:end]
    for i, line in enumerate(seg):
        if line.startswith("    value:"):
            current = line.split(":", 1)[1].strip()
            if diff.old_value is not None and _render_value(diff.old_value) != current:
                raise ValueError(
                    f"stale diff for {diff.param_id}: expected {diff.old_value}, file has {current}"
                )
            seg[i] = f"    value: {_render_value(diff.proposed_value)}\n"
            break
    else:
        raise ValueError(f"no value line in block '{diff.param_id}'")
    for i, line in enumerate(seg):
        if line.startswith("    changelog:"):
            seg.insert(i + 1, f'      - {{date: "{date}", by: owner, note: "approved batch {batch_id}: {diff.meta["rationale"]}"}}\n')
            break
    return lines[:start] + seg + lines[end:]


def apply_add(lines: list[str], diff: Diff, date: str, batch_id: str) -> list[str]:
    if find_block(lines, diff.param_id) is not None:
        raise ValueError(f"add target '{diff.param_id}' already exists")
    block = _render_block(diff.param, date, f'"approved batch {batch_id}: {diff.meta["rationale"]}"')
    return lines + block


def apply_batch(path: Path, batch: dict, date: str) -> str:
    """对参数文件文本应用整个 batch，返回新文本。失败抛异常（调用方不落盘）。"""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    diffs = [parse_diff(d) for d in batch["diffs"]]
    for d in diffs:
        if d.op == "update":
            lines = apply_update(lines, d, date, batch["batch_id"])
        else:
            lines = apply_add(lines, d, date, batch["batch_id"])
    return "".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="ChainScope parameter diff approval workflow")
    ap.add_argument("batch", help="batch JSON path (curator proposal)")
    ap.add_argument("--approve", action="store_true", help="owner approval: apply to parameters.yaml")
    ap.add_argument("--date", default=None, help="changelog date (default: today)")
    args = ap.parse_args()

    batch = load_batch(Path(args.batch))
    date = args.date or __import__("datetime").date.today().isoformat()
    diffs = [parse_diff(d) for d in batch["diffs"]]

    print(f"batch {batch['batch_id']} by {batch.get('proposed_by', '?')}: {len(diffs)} diff(s)")
    for d in diffs:
        if d.op == "update":
            print(f"  UPDATE {d.param_id}: {d.old_value} -> {d.proposed_value} [{d.meta['source_type']}/{d.meta['confidence']}]")
        else:
            print(f"  ADD    {d.param_id} = {_render_value(d.param['value'])} [{d.meta['source_type']}/{d.meta['confidence']}]")
        print(f"         source: {d.meta['source']}")
        print(f"         rationale: {d.meta['rationale']}")

    if not args.approve:
        print("\nDRY-RUN: pending owner approval. Re-run with --approve to apply.")
        return 0

    new_text = apply_batch(PARAMS_PATH, batch, date)
    tmp = PARAMS_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(new_text, encoding="utf-8")
    os.replace(tmp, PARAMS_PATH)
    print(f"\nAPPLIED {len(diffs)} diff(s) -> {PARAMS_PATH} (changelog date {date})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
