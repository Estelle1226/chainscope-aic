---
name: chainscope-curator
description: "Propose, review, and apply value-chain parameter updates for ChainScope. Use when updating data/chain/parameters.yaml, processing new evidence (filings, earnings calls, teardowns), or running the curator approval workflow. Enforces source/confidence standards and the owner-approval gate."
---
# ChainScope 参数策展流程

参数表是全部传导测算的地基。任何对 `data/chain/parameters.yaml` 的修改都必须走本流程，**禁止手工直接编辑该文件**（Owner 批准的脚本落库除外）。

## 角色边界（docs/team-workflow.md §4）

- Curator agent：只输出 diff 提议，无写权限；
- Owner（李雨晴）：批准或驳回；批准后由确定性脚本落库；
- 脚本：`src/calc/apply_diff.py`。

## 工作流

1. **核对证据**。读入新证据（财报电话会摘录、公告、拆解、报道）与现有参数表，逐项比对。判断标准：
   - filing / earnings_call 级来源可支撑 high/medium 置信度；
   - press 级最高 medium；
   - estimate 必须写明估计区间；
   - 新证据与现值矛盾时，列出双方依据，未决则降档置信度，不默认新证据对。
2. **生成 batch JSON**。格式见 `examples/diff_p010_split.json`：必填 `source`、`source_type`（filing/earnings_call/press/estimate）、`confidence`（high/medium/low）、`rationale`；update 操作带 `old_value`（乐观并发校验，防过期提议）；add 操作给出完整参数定义（id/name/desc/value/unit/来源字段）。
3. **干跑校验**：`python src/calc/apply_diff.py <batch.json>`。只打印摘要不写文件。
4. **Owner 审批**。把摘要交给 Owner：说明改了什么、为什么、来源是什么。Owner 说"批准"才可执行下一步。
5. **落库**：`python src/calc/apply_diff.py <batch.json> --approve`。脚本做 schema 校验、并发校验、手术式文本编辑（保留注释）、追加 changelog、原子写回。
6. **回归验证**：`python -m unittest discover tests -v` 必须全绿；涉及数值语义的参数（如 P010A-D 与 P010 的合计关系）确认对应测试覆盖。
7. **提交**：参数变更单独 commit，message 注明 batch id 与理由。

## 红线

- 无 source/confidence 的参数不入库；
- 单条 changelog 只追加、不删除旧记录；
- 单价/份额类参数优先 filing/earnings_call 来源；
- 任何"差不多就行"的数值都标 estimate + low confidence，不许拔高。
