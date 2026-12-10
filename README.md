# ChainScope（链视研究）

> 以"产业链"为分析单位的科技赛道投研副驾 —— AI Coding in Finance Fall 2026 · Final Project

## 作者

李雨晴 · 学号 EMF27E020

## 公司与产品（摘要）

ChainScope 是一家 AI-native 投研公司，服务**科技赛道权益研究员（卖方/买方通用）**。核心判断：科技赛道缺乏干净的可比公司，估值逻辑是**纵向的**——沿产业链传导，而不是横向同业对比。因此 ChainScope 把 AI 算力链建成一张**量化价值链图**（节点 = 细分环节/公司，边 = 价值量权重），由确定性代码计算事件冲击的链上传导，并在重大事件或预期背离时自动生成**多空双面 brief**，最终以**周度 PDF 监测报告 + 事件触发简报**的形式交付。

详细公司定义见 [docs/company-brief.md](docs/company-brief.md)；团队与工作流设计见 [docs/team-workflow.md](docs/team-workflow.md)。

## 仓库地址

不适用远程仓库。按作业要求，本项目以本地 ZIP（`EMF27E020-aic.zip`，内含完整 `.git/` 历史）形式提交。

## 环境与依赖

- Python ≥ 3.10（开发环境为 3.14）
- PyYAML（`pip install pyyaml`，仅用于读取链图/参数数据）

## 运行方式

```bash
# 1. 运行确定性传导引擎 demo：云厂 capex +10% 沿链传导到各环节
python src/calc/propagation.py

# 2. 运行单元测试
python -m unittest discover tests -v
```

## 文件导览

```
chainscope/
├── README.md                  # 本文件
├── docs/
│   ├── company-brief.md       # 公司/客户/产品/质量判据定义
│   └── team-workflow.md       # 团队架构、工作流、决策 vs 规则、Owner 审批清单
├── data/chain/
│   ├── chain_graph.yaml       # AI 算力链节点与价值量权重（边）
│   └── parameters.yaml        # 价值量参数表（数值/单位/来源/置信度/变更日志）
├── src/
│   ├── calc/propagation.py    # 确定性传导计算引擎（所有算术只在这里）
│   ├── agents/                # agent 角色（当前为设计桩，逐步实现）
│   └── report/                # 报告生成（后续迭代实现）
├── prompts/                   # 各 agent 角色的 prompt 定义
└── tests/test_propagation.py  # 传导引擎单元测试
```

## 数据边界与免责声明

- 所有数据来自公开渠道（SEC EDGAR、公司公告、公开报道）；链图权重与参数为**原型阶段的示意性估计**，逐条标注来源与置信度，由参数策展 agent 维护、Owner 审批修改。
- 本产品为研究基础设施，输出为情景测算与双面观点整理，**不构成投资建议**，不含评级与目标价。
