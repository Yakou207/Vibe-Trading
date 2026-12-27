<div align="center">

# Vibe-Trading

**A 股量化工作台：选股、盯自己的股票、检验想法，并如实记录哪些有效、哪些无效**

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
[![CI](https://github.com/Yakou207/Vibe-Trading/actions/workflows/ci.yml/badge.svg)](https://github.com/Yakou207/Vibe-Trading/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)
[![Live Demo](https://img.shields.io/badge/demo-GitHub%20Pages-0969da?logo=githubpages&logoColor=white)](https://yakou207.github.io/Vibe-Trading/)
![Market](https://img.shields.io/badge/market-CSI%20300%20A--shares-c0392b)
![Mode](https://img.shields.io/badge/mode-paper%20trading%20only-6c757d)
![Data](https://img.shields.io/badge/data-AkShare-1f6feb)
![LLM](https://img.shields.io/badge/judge-TypeSafe%20Jev%20%7C%20DeepSeek-8e44ad)

[English](README.md) · [中文](README_zh.md) · [在线静态 Demo](https://yakou207.github.io/Vibe-Trading/)

</div>

![选股页](docs/assets/picker.png)

## 先试试

离线运行，内置虚构的样例股票，不需要 API Key，也不用注册：

```bash
git clone https://github.com/Yakou207/Vibe-Trading.git && cd Vibe-Trading
pip install numpy pandas
python scripts/serve_trading_desk.py --demo   # http://127.0.0.1:8765
```

也可以直接在浏览器里打开[在线静态 Demo](https://yakou207.github.io/Vibe-Trading/)。支持浅色和深色。

## 工作台里有什么

| 页面 | 作用 |
| --- | --- |
| **选股** | 搜索 5,500 多只 A 股：四步入场检查、支撑区和参考止损、因子评分、带事件标签的新闻公告，还可以让模型给参考意见 |
| **我的** | 自选、持仓盈亏和到价提醒。只存在本机一个文件里，不进 git |
| **因子库** | 沪深 300 上的 50 个因子，其中 23 个来自 Alpha101，逐个对比训练期和样本外 |
| **实验** | 每个登记过的实验：问了什么、结果怎样、学到什么。失败的和撤回的也在 |
| **强化学习** | DQN 的样本外表现，以及重新启用前要满足的条件。目前关闭 |
| **模拟验证** | 往前跑的模拟账户与沪深 300 对比，以及每一项审计门槛 |

<table>
<tr>
<td width="50%"><img src="docs/assets/my.png" alt="自选、持仓和提醒"/></td>
<td width="50%"><img src="docs/assets/factors.png" alt="因子库"/></td>
</tr>
<tr>
<td><img src="docs/assets/experiments.png" alt="实验"/></td>
<td><img src="docs/assets/validation.png" alt="模拟验证"/></td>
</tr>
</table>

选股、持仓和模拟验证的截图用的是虚构演示数据；因子库和实验页是真实结果。

## 有什么不同

- **失败也记录。** 目前没有一个策略通过验证，工作台里直接写明。曾经有一次很漂亮的回测（+118%），
  项目自己的审计发现它偷看了未来，已经撤回。
- **数据按当时能看到的来。** 沪深 300 历史成分由官方锚点加 186 组调整记录重建，基本面按公开披露日关联。
- **贴近真实的 A 股交易。** T+1、涨跌停、停牌、整手、5 元最低佣金、分日期印花税、滑点、先进先出股息税，
  以及 2,452 条公司行为台账。
- **宁可停下，不猜。** 数据缺失、因子过期、哈希链断裂或交易日缺口都会让流水线停下。每天的决策都能用
  带哈希的输入和已知代码版本复现。
- **小而本地。** 网页服务只用 Python 标准库，页面不需要构建。不连接券商，也不下单。

## 成果

正式时点一致回测覆盖沪深 300，区间为 2021-06-15 至 2026-07-13。初始资金 10 万元，含全部建模成本与个人
股息税。信号取 T 日收盘，T+1 开盘成交。风控判断与仓位计算只使用信号日收盘时已知的数据，
[修复](docs/research/2026-10-29-lag-fix-rerun.md)见提交 `5514a28`。

| 序列 | 总收益 | 年化 | 最大回撤 | Sharpe | 交易笔数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 风控版多因子基线 | −17.0% | −3.8% | 17.3% | −1.09 | 1,460 |
| 无风控多因子基线 | −34.4% | −8.3% | 39.5% | −0.78 | 4,244 |
| 沪深 300 全收益（H00300） | +3.7% | 0.7% | 35.8% | 0.13 | — |
| 沪深 300 价格指数 | −9.1% | −1.9% | 39.8% | −0.02 | — |

**基线没有被证明的超额能力。** 项目自己的审计发现，旧回测的大盘风控规则会先读到当天收盘，
再在当天开盘交易，因此旧结果（+118%，Sharpe 1.71）已撤回。[归因复核](docs/research/2026-10-18-backtest-attribution.md)
量化了这一泄漏：只看前一日收盘的规则不可能避开 489 个下跌日中的 487 个，旧回测却做到了
（择时 t = 11.7）。复核还把基准改为全收益指数。修复泄漏、策略不变后：

- 在相同仓位路径上，选股比指数少 15 个百分点。
- 换手 55.6 倍，成本占资金 10%。
- 回撤控制在 2023 年清仓后再未入场。

收盘决策、同一收盘成交的对照（不可能看到未来）得出同样结论。

Top 5 动量影子池（按时点成分、未调参回放，2024-01-02 至 2026-10-16）：+36.0%，同期沪深 300
+23.2%，但最大回撤 22.3%，因此只作为影子账户，不驱动计数策略。

> 历史结果是研究证据，不代表未来收益。第二期纸面验证（2026-10-19 至 12-25，50 个交易日）没有通过：
> 模拟账户 −7.79%，沪深 300 −6.42%，已于 2026-12-28 结束，见[复核](docs/research/2026-12-22-epoch-2-review.md)。

## 选股流程

```mermaid
flowchart LR
    U[沪深 300<br/>时点成分] --> H{数据健康门禁<br/>覆盖 · 过期 · 未来泄漏}
    H -->|未通过| X[停止，不出报告]
    H -->|通过| F[1 · 多因子评分<br/>基本面 35 · 技术 25<br/>资金代理 25 · 情绪 15]
    H --> E[2 · 入场位置研究<br/>Luk 四步<br/>EMA/AVWAP 共振]
    F --> R[风险否决与仓位<br/>单票 8% · 回撤状态]
    E --> P[Top 5 影子池<br/>收盘后固定刷新]
    E --> N[3 · 事件 NLP 与财报<br/>新闻 · 公告 · 研报 · 互动易]
    N --> J[4 · Jev 判断<br/>类型化问题 → 概率<br/>→ SOFT 阈值]
    R --> C[计数纸面周期<br/>次日开盘执行]
    J --> V[参考结论<br/>不能推翻技术面回避]
```

| 层 | 作用 | 实现 |
| --- | --- | --- |
| 多因子 | 35/25/25/15 评分，70 分 / 0.8 置信度入场门槛；第二期模拟盘用的就是它 | `research/scoring.py`、`risk/`、`backtesting/drawdown_control.py` |
| 入场研究 | 强势股 → 8 周整理平台 → 平台内强度 → 急跌至 ≥2 个共振支撑后收复；止损设在当日低点 | `research/momentum_setup.py` |
| 事件 NLP | 每只股票 6 个信息源，分句否定、公告/新闻/问答分权、14 天半衰期；年化 ROE 与增长趋势 | `information/stock_intel.py`、`information/event_nlp.py` |
| Jev 判断 | TypeSafe Jev 以概率回答 5 道类型化问题（DeepSeek 作为对话模型备选）；确定性阈值得出支持 / 中性 / 否决；每次调用记录模型、哈希与费用 | `research/jev.py` |

## 系统架构

```mermaid
flowchart TB
    subgraph Data["数据层"]
        A[AkShare 数据源] --> RAW[不可变原始运行<br/>SHA-256 清单]
        RAW --> PROC[加工快照<br/>后复权信号 · 未复权成交<br/>时点基本面 · 公司行为]
    end
    subgraph Research["研究层"]
        PROC --> FAC[因子与评分]
        FAC --> RISK[风险引擎<br/>回撤控制]
        RISK --> BT[回测与滚动前推]
    end
    subgraph Evidence["纸面证据 V2"]
        RISK --> CYC[收盘周期<br/>哈希相连清单]
        CYC --> AUD[确定性审计]
    end
    subgraph Desk["工作台"]
        CYC --> DASH[模拟验证]
        PROC --> PICK[选股 · 我的 · 影子池]
        PICK --> JEV[事件 NLP · Jev]
        FAC --> LAB[因子库]
        BT --> EXP[实验 · 强化学习]
    end
```

## 研究纪律

- 原始下载不可变；每个重建产物记录父清单哈希、请求参数、覆盖率和代码版本。失败范围以新的
  `-retry-N` 运行续跑，绝不覆盖。
- 基本面按公开披露日关联；基准数据不进入选股特征。
- 每个评分分量都检查覆盖率、变化和过期；分量恒定或过期即判定运行失败。
- 停牌成分股只有在两个独立价格源一致确认时才被接受，且不参与评分。
- 回测按自身仓位路径做归因审计。审计发现风控层的当日前视泄漏，已修复并加回归测试；旧结果直接撤回，未做调参美化。
- 强化学习（DQN）仅作诊断：Torch 与线性后端行为不一致，任何一方都不得提高仓位。
- 大模型输出只作参考并原样存档；不做回测（存在前视偏差），也不触碰计数策略和证据链。

## 技术栈

| 领域 | 工具 |
| --- | --- |
| 语言与测试 | Python 3.11+（CI 跑 3.11 和 3.14），pytest，ruff |
| 数据 | AkShare（新浪、腾讯、东方财富、巨潮、同花顺接口），Tushare 适配器 |
| 研究 | pandas / NumPy（研究扩展），自研时点关联与清单链 |
| 机器学习 | PyTorch DQN 与线性拟合 Q（仅诊断），Gymnasium |
| 大模型与决策 | TypeSafe Jev（OpenRouter decisions 接口）、DeepSeek（OpenAI 兼容）、Anthropic |
| 前端 | `http.server` + Server-Sent Events、Canvas 像素画、TradingView Lightweight Charts、手写 SVG 图表 |

## 完整环境

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pytest akshare pandas numpy matplotlib truststore
python -m pytest -q                           # 代码直接从 src/ 运行，无需安装成包
python scripts/serve_trading_desk.py          # 用自己的数据打开工作台
```

正式使用前要先采集每日数据，方法和定时运行见 [docs/operations.md](docs/operations.md)。

```bash
python scripts/refresh_momentum_pool.py       # 影子交易池，每个收盘交易日刷新一次
```

模型密钥写在被 git 忽略的 `.env` 中：TypeSafe Jev 用 `JEV_MODEL=Jev 1.14` 加 `OPENROUTER_API_KEY`，
DeepSeek 用 `DEEPSEEK_API_KEY`。完整的每日流程（成分、因子、收盘周期、审计、证据周期衔接）见
[docs/operations.md](docs/operations.md)。

## 目录结构

```text
src/fintech_quant/
  data/          数据源、时点成分、不可变清单链
  features/      技术、基本面与资金流因子
  research/      评分、数据健康、动量平台、影子池、Jev
  information/   多源个股信息、事件 NLP、财报
  risk/          分层风险规则（个股、大盘异常、系统性、组合回撤）
  backtesting/   A 股成本与约束、公司行为、股息税、回撤控制
  execution/     A 股纸面账户、证据链、人工执行台账
  training/      DQN、拟合 Q 与滚动前推评估（诊断）
  reports/       工作台各页、共用样式、盘前简报
scripts/         命令行入口
tests/           覆盖数据、研究、执行与报告的测试
docs/            运行手册、研究笔记、设计文档
```

## 路线图

- [x] 时点一致的沪深 300 数据、正式回测与回撤控制
- [x] 哈希相连的纸面证据 V2 与确定性审计
- [x] 研究台、选股页、影子池、事件 NLP 与 Jev 判断
- [x] 工作台：自选与提醒、含 Alpha101 的因子库、实验登记、强化学习页
- [x] 第二期纸面验证：50 个交易日，未通过
- [ ] 用大模型从公告与财报全文中抽取结构化信息
- [ ] 股息税批次与公司行为的独立重放审计
- [ ] 中证 800 泛化研究

## 文档

- [运行手册](docs/operations.md)：所有命令与流水线阶段
- [Martin Luk 方法在 A 股的改写](docs/research/2026-10-17-martin-luk-momentum-setup.md)：方法、回放与局限
- [Alpha101 因子](docs/research/2026-12-28-alpha101.md)：用同一套方法检验 23 个公开公式
- [AI 交易台拆解](docs/research/2026-10-17-ai-trading-desk-teardown.md)：设计参考与路线图
- [参与贡献](CONTRIBUTING.md)：环境、检查，以及怎么加因子和实验
- [项目约定](AGENTS.md) 与 [交接文档](handoff.md)：研究规则与当前运营状态

## 免责声明

仅用于研究与学习，不构成任何投资建议。系统不连接券商、不下单；历史与纸面结果不代表未来收益。
