# ChainScope（链视研究）

> 以"产业链"为分析单位的科技赛道投研副驾 —— AI Coding in Finance Fall 2026 · Final Project

## 作者

李雨晴 · 学号 EMF27E020

## 公司与产品（摘要）

ChainScope 是一家 AI-native 投研公司，服务**科技赛道权益研究员（卖方/买方通用）**。核心判断：科技赛道缺乏干净的可比公司，估值逻辑是**纵向的**——沿产业链传导，而不是横向同业对比。因此 ChainScope 把 AI 算力链建成一张**量化价值链图**（节点 = 细分环节/公司，边 = 价值量权重），由确定性代码计算事件冲击的链上传导，并在重大事件或预期背离时自动生成**多空双面 brief**，最终以**周度 PDF 监测报告 + 事件触发简报**的形式交付。

详细公司定义见 [docs/company-brief.md](docs/company-brief.md)；团队与工作流设计见 [docs/team-workflow.md](docs/team-workflow.md)。

## 仓库地址

- GitHub：https://github.com/Estelle1226/chainscope-aic
- 展示站点（GitHub Pages）：https://estelle1226.github.io/chainscope-aic/

按作业要求，最终同时提交本地 ZIP（`EMF27E020-aic.zip`，内含完整 `.git/` 历史）。

## 环境与依赖

- Python ≥ 3.10（开发环境为 3.14）
- PyYAML（`pip install pyyaml`，仅用于读取链图/参数数据）

## 运行方式

```bash
# 1. 运行确定性传导引擎 demo：云厂 capex +10% 沿链传导到各环节
python src/calc/propagation.py

# 2. 刷新行情快照（真实数据，来源 Yahoo Finance，落盘 data/market/）
python src/data/fetch_prices.py

# 3. 背离检测：以 gpu 节点实际涨幅为锚，输出各节点"价格 vs 模型"残差
python src/calc/divergence.py

# 4. 参数审批流：干跑 -> Owner 批准 -> 落库（见 skills/chainscope-curator）
python src/calc/apply_diff.py examples/diff_p010_split.json            # 干跑
python src/calc/apply_diff.py examples/diff_p010_split.json --approve  # 批准后执行

# 5. 运行全部单元测试
python -m unittest discover tests -v

# 6. 周度工作流（控制器编排：Monitor -> 触发 -> 引擎 -> 辩论 -> 质检 -> 成稿）
python src/run_weekly.py            # 产物缺失时抛 PendingAgentInput 等待 agent 执行
python src/run_weekly.py            # agent 写回 JSON 后重跑进入下一阶段（可回放）

# 7. 渲染正式 PDF 报告（需 Owner 批准记录 approval.json + TeXLive + xelatex）
python src/report/build_report.py   # 输出 output/ChainScope_2026-W50.pdf

# 8. 生成静态展示站点（输出 docs/，GitHub Pages 选 main + /docs）
python src/site/build_site.py
```

## 文件导览

```
chainscope/
├── README.md                  # 本文件
├── docs/
│   ├── company-brief.md       # 公司/客户/产品/质量判据定义
│   └── team-workflow.md       # 团队架构、工作流、决策 vs 规则、Owner 审批清单
├── data/
│   ├── chain/
│   │   ├── chain_graph.yaml       # AI 算力链节点与价值量权重（边）
│   │   └── parameters.yaml        # 价值量参数表（数值/单位/来源/置信度/变更日志）
│   └── market/
│       ├── price_snapshot.csv     # 链上成分股行情快照（真实数据 + 抓取状态）
│       └── price_snapshot.meta.json
├── src/
│   ├── calc/
│   │   ├── propagation.py     # 确定性传导计算引擎（所有算术只在这里）
│   │   ├── divergence.py      # 背离检测：价格实际涨幅 vs 模型可解释涨幅
│   │   └── apply_diff.py      # 参数变更审批流（Curator 提议 -> Owner 批准 -> 落库）
│   ├── data/fetch_prices.py   # 行情快照抓取（数据层，网络请求只在这里）
│   ├── agents/                # agent 角色契约（dataclass；判断力经 backend 交接）
│   ├── backends.py            # JsonFileBackend：agent 输出=JSON 文件，缺则抛 PendingAgentInput
│   ├── run_weekly.py          # 周度管线编排器（控制器规则：触发/质检/落盘）
│   ├── site/build_site.py     # 静态展示站点生成器（输出 docs/，GitHub Pages）
│   └── report/                # 报告生成：build_report.py（表格+PDF）与 plots.py（图表）
├── docs/                      # 设计文档 + GitHub Pages 站点（index.html + assets/）
├── report/                    # LaTeX 报告源码（main.tex + sections/，latex skill 模板）
├── output/                    # 交付物：周报草稿(.md)、正式报告(.pdf)、图表/表格、runs/ 归档
├── prompts/                   # 各 agent 角色的 prompt 定义
├── skills/chainscope-curator/ # 项目 skill：参数策展标准流程与红线
├── examples/                  # 审批流 batch 示例（含已批准的 P010 拆分）
├── data/events/               # 周度事件 feed（原始材料，附来源）
├── data/run_config.yaml       # 控制器规则的显式载体（阈值/违禁词）
├── output/runs/               # 周度运行归档（agent 输入输出全留痕，可回放）
└── tests/                     # 单元测试（传导/审批流/背离/管线回放）
```

## GitHub Pages 与自动刷新（展示站点）

`docs/` 下的站点文件由 `python src/site/build_site.py` 从真实数据生成，包含：可点击产业链图谱、实时冲击传导模拟器（JS 与 Python 引擎跨语言一致性由测试保证）、背离看板、多空卡片、可检索参数库、工作流逐步回放器。

- **Pages 发布**：仓库 **Settings → Pages** → **Deploy from a branch** → `main` + `/docs`；
- **手动/定时刷新**：`.github/workflows/refresh.yml` 默认**仅手动触发**（Actions → `refresh-chainscope` → **Run workflow**），只运行行情抓取与确定性 Python 计算，**不调用大模型、不消耗模型 token**；如需每周一自动刷新，取消文件内 `schedule` 两行注释即可。

## 数据边界与免责声明

- 所有数据来自公开渠道（SEC EDGAR、公司公告、公开报道）；链图权重与参数为**原型阶段的示意性估计**，逐条标注来源与置信度，由参数策展 agent 维护、Owner 审批修改。
- 本产品为研究基础设施，输出为情景测算与双面观点整理，**不构成投资建议**，不含评级与目标价。
