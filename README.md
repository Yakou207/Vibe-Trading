<div align="center">

# Vibe-Trading

**A quant workbench for China A-shares: pick stocks, watch your own, test ideas, and keep an honest record of what worked**

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
[![CI](https://github.com/Yakou207/Vibe-Trading/actions/workflows/ci.yml/badge.svg)](https://github.com/Yakou207/Vibe-Trading/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)
[![Live Demo](https://img.shields.io/badge/demo-GitHub%20Pages-0969da?logo=githubpages&logoColor=white)](https://yakou207.github.io/Vibe-Trading/)
![Market](https://img.shields.io/badge/market-CSI%20300%20A--shares-c0392b)
![Mode](https://img.shields.io/badge/mode-paper%20trading%20only-6c757d)
![Data](https://img.shields.io/badge/data-AkShare-1f6feb)
![LLM](https://img.shields.io/badge/judge-TypeSafe%20Jev%20%7C%20DeepSeek-8e44ad)

[English](README.md) · [中文](README_zh.md) · [Interactive Static Demo](https://yakou207.github.io/Vibe-Trading/)

</div>

![Stock picker](docs/assets/picker.png)

## Try it

Offline, with fictional sample stocks. No API key and no account:

```bash
git clone https://github.com/Yakou207/Vibe-Trading.git && cd Vibe-Trading
pip install numpy pandas
python scripts/serve_trading_desk.py --demo   # http://127.0.0.1:8765
```

Or open the [static demo](https://yakou207.github.io/Vibe-Trading/) in the browser. The interface is in
Chinese and has light and dark themes.

## What is in the workbench

| Page | What it does |
| --- | --- |
| **Picker** 选股 | Search any of 5,500+ A-shares. You get a four-step entry check, support zone and reference stop, factor scores, news and filings with event tags, and an optional model opinion |
| **My stocks** 我的 | Watchlist, holdings with profit and loss, and price alerts. Stored in one local file that git ignores |
| **Factor library** 因子库 | 50 factors on CSI 300, 23 of them from Alpha101, each compared in training and out of sample |
| **Experiments** 实验 | Every registered test with its question, result and lesson, including the failed and withdrawn ones |
| **RL** 强化学习 | What the DQN did out of sample and what it must pass before it may act. It is switched off |
| **Paper validation** 模拟验证 | The forward paper account against CSI 300, with each audit gate |

<table>
<tr>
<td width="50%"><img src="docs/assets/my.png" alt="Watchlist, holdings and alerts"/></td>
<td width="50%"><img src="docs/assets/factors.png" alt="Factor library"/></td>
</tr>
<tr>
<td><img src="docs/assets/experiments.png" alt="Experiment register"/></td>
<td><img src="docs/assets/validation.png" alt="Paper validation"/></td>
</tr>
</table>

The picker, holdings and validation screenshots use the fictional demo data. The factor and experiment
pages show real results.

## What makes it different

- **It records failures.** No strategy here has passed yet, and the workbench says so. A backtest that
  looked great (+118%) was withdrawn after the project's own audit found it could see the future.
- **Point-in-time data.** CSI 300 membership is rebuilt from an official anchor plus 186 adjustment
  pairs, and fundamentals join on their public disclosure date.
- **Realistic A-share trading.** T+1, price limits, suspensions, board lots, CNY 5 minimum commission,
  dated stamp duty, slippage, FIFO dividend tax and a 2,452-event corporate-action ledger.
- **It stops instead of guessing.** Missing data, stale factors, broken hash chains and session gaps
  stop the pipeline. Every daily decision can be reproduced from hashed inputs and a known commit.
- **Small and local.** The web server uses only the Python standard library, and pages need no build
  step. It never connects to a broker or places orders.

## Results

The formal point-in-time backtest covers CSI 300 from 2021-06-15 to 2026-07-13. It starts with CNY
100,000 and includes all modeled costs and individual dividend tax. Signals use the T close and
fills happen at the T+1 open. Risk checks and position sizing see only data available at the
signal close; the [fix](docs/research/2026-10-29-lag-fix-rerun.md) is in commit `5514a28`.

| Series | Total return | Annualized | Max drawdown | Sharpe | Trades |
| --- | ---: | ---: | ---: | ---: | ---: |
| Risk-controlled multi-factor baseline | −17.0% | −3.8% | 17.3% | −1.09 | 1,460 |
| Unrestricted multi-factor baseline | −34.4% | −8.3% | 39.5% | −0.78 | 4,244 |
| CSI 300 total return (H00300) | +3.7% | 0.7% | 35.8% | 0.13 | — |
| CSI 300 price index | −9.1% | −1.9% | 39.8% | −0.02 | — |

**The baseline has no demonstrated edge.** The project's own audit found that an earlier
backtest let the broad-market risk rule read each day's close before trading at that day's open.
That headline (+118%, Sharpe 1.71) is therefore withdrawn. The [attribution
review](docs/research/2026-10-18-backtest-attribution.md) quantified the leak: a rule limited to
the prior close cannot avoid 487 of 489 down days, yet the old backtest did (timing t = 11.7).
It also restated the benchmark to total return. With the leak fixed and the strategy unchanged:

- Stock selection lost 15 points against the index on the same exposure path.
- Costs were 10% of capital at 55.6× turnover.
- The drawdown controller liquidated in 2023 and never re-entered.

A same-close cross-check, which cannot see the future, gives the same picture.

Shadow top-5 momentum pool (untuned replay on point-in-time membership, 2024-01-02 → 2026-10-16):
+36.0% vs CSI 300 +23.2%, but 22.3% maximum drawdown, so it stays a shadow book and never drives the
counted strategy.

> Historical results are research evidence, not proof of future profit. The second
> paper-validation epoch (2026-10-19 to 12-25, 50 sessions) did not pass: the paper account returned
> −7.79% against −6.42% for CSI 300. It was closed on 2026-12-28; see the
> [review](docs/research/2026-12-22-epoch-2-review.md).

## Stock selection pipeline

```mermaid
flowchart LR
    U[CSI 300<br/>point-in-time members] --> H{Data-health gate<br/>coverage · staleness · leakage}
    H -->|fail| X[Stop, no report]
    H -->|pass| F[1 · Multi-factor score<br/>fundamental 35 · technical 25<br/>capital-flow proxy 25 · sentiment 15]
    H --> E[2 · Entry research<br/>Luk four-step setup<br/>EMA/AVWAP confluence]
    F --> R[Risk veto & sizing<br/>8% cap · drawdown regime]
    E --> P[Shadow top-5 pool<br/>fixed post-close refresh]
    E --> N[3 · Event NLP & financials<br/>news · notices · research · Q&A]
    N --> J[4 · Jev judgment<br/>typed questions → probabilities<br/>→ soft thresholds]
    R --> C[Counted paper cycle<br/>D+1 open execution]
    J --> V[Advisory verdict<br/>never upgrades an avoid]
```

| Layer | What it does | Implementation |
| --- | --- | --- |
| Multi-factor | 35/25/25/15 score with a 70-point / 0.8-confidence entry gate; drove the paper account until epoch 2 closed | `research/scoring.py`, `risk/`, `backtesting/drawdown_control.py` |
| Entry research | Momentum leader → 8-week base → strength inside the base → flush into ≥2 confluent supports and reclaim; stop at the day's low | `research/momentum_setup.py` |
| Event NLP | Six sources per stock, clause-level negation, filing/news/Q&A weighting, 14-day half-life; annualized ROE and growth trends | `information/stock_intel.py`, `information/event_nlp.py` |
| Jev judgment | TypeSafe Jev answers five typed questions with probabilities (DeepSeek as a chat fallback); deterministic thresholds give support / neutral / veto; every call is recorded with model, hashes and cost | `research/jev.py` |

## Architecture

```mermaid
flowchart TB
    subgraph Data["Data layer"]
        A[AkShare providers] --> RAW[Immutable raw runs<br/>SHA-256 manifests]
        RAW --> PROC[Processed snapshots<br/>hfq signals · unadjusted fills<br/>PIT fundamentals · corporate actions]
    end
    subgraph Research["Research layer"]
        PROC --> FAC[Factors & scoring]
        FAC --> RISK[Risk engine<br/>drawdown controller]
        RISK --> BT[Backtest & walk-forward]
    end
    subgraph Evidence["Paper evidence V2"]
        RISK --> CYC[Post-close cycle<br/>hash-linked manifest]
        CYC --> AUD[Deterministic auditor]
    end
    subgraph Desk["Workbench"]
        CYC --> DASH[Paper validation]
        PROC --> PICK[Picker · my stocks · shadow pool]
        PICK --> JEV[Event NLP · Jev]
        FAC --> LAB[Factor library]
        BT --> EXP[Experiments · RL]
    end
```

## Research integrity

- Raw downloads are immutable; every rebuilt artifact records its parent manifest hash, request,
  coverage and commit. Failed scopes resume as new `-retry-N` runs instead of overwriting.
- Fundamentals join on public disclosure date; benchmark data never enters stock-selection features.
- Coverage, variation and staleness are checked for every score component; a constant or stale
  component fails the run.
- Suspended members are accepted only when two independent price sources agree, and are never scored.
- Backtests are audited on their own exposure path. That audit caught a same-day look-ahead in the
  risk layer; it is fixed with regression tests and the headline was withdrawn, not retuned.
- RL (DQN) is diagnostic only: the Torch and linear backends disagree, so neither may raise exposure.
- LLM output is advisory and recorded verbatim; it is never backtested (look-ahead bias) and never
  touches the counted strategy or the evidence chain.

## Tech stack

| Area | Tools |
| --- | --- |
| Language & tests | Python 3.11+ (CI runs 3.11 and 3.14), pytest, ruff |
| Data | AkShare (Sina, Tencent, Eastmoney, CNInfo, Tonghuashun endpoints), Tushare adapter |
| Research | pandas / NumPy for research extras, custom point-in-time joins and manifest chain |
| ML | PyTorch DQN and linear fitted-Q (diagnostic only), Gymnasium |
| LLM & decisions | TypeSafe Jev via OpenRouter decisions API, DeepSeek (OpenAI-compatible), Anthropic |
| Web | `http.server` + Server-Sent Events, Canvas pixel art, TradingView Lightweight Charts, hand-written SVG charts |

## Full setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pytest akshare pandas numpy matplotlib truststore
python -m pytest -q                           # code runs from src/, no package install needed
python scripts/serve_trading_desk.py          # the workbench on your own data
```

The live workbench needs the daily data first; [docs/operations.md](docs/operations.md) explains how to
collect it and how to schedule it.

```bash
python scripts/refresh_momentum_pool.py       # shadow pool, once per closed session
python scripts/refresh_momentum_pool_v2.py    # shadow pool v2, after the v1 refresh
```

Optional model keys go in a git-ignored `.env`: `JEV_MODEL=Jev 1.14` with `OPENROUTER_API_KEY`
for TypeSafe Jev, or `DEEPSEEK_API_KEY` for DeepSeek. The full daily pipeline (membership,
factors, post-close cycle, audit, epoch bridge) is documented in
[docs/operations.md](docs/operations.md).

## Repository layout

```text
src/fintech_quant/
  data/          providers, point-in-time membership, immutable manifest chain
  features/      technical, fundamental and capital-flow factors
  research/      scoring, data health, momentum setup, shadow pool, Jev
  information/   multi-source stock intel, event NLP, financial reports
  risk/          layered risk rules (single stock, broad market, systemic, portfolio drawdown)
  backtesting/   A-share costs and constraints, corporate actions, dividend tax, drawdown control
  execution/     A-share paper account, evidence chain, human execution ledger
  training/      DQN, fitted-Q and walk-forward evaluation (diagnostic)
  reports/       workbench pages, shared style, pre-market brief
scripts/         command-line entry points
tests/           tests across data, research, execution and reports
docs/            operations guide, research notes, design specs
```

## Roadmap

- [x] Point-in-time CSI 300 data, formal backtest and drawdown control
- [x] Hash-chained paper-evidence V2 with deterministic audit
- [x] Research desk, stock picker, shadow pool, event NLP and Jev judgment
- [x] Cross-sectional factor lab: 27 neutralized factors, IC/quintile metrics, locked hold-out
- [x] Scoring v2 research score: rank composite with ICIR category weights, shown in the picker and pre-market brief
- [ ] Costed backtest of scoring v2 before it can be proposed for a future evidence epoch
- [x] Workbench: watchlist and alerts, factor library with Alpha101, experiment register, RL page
- [x] Epoch-2 paper validation: 50 sessions, did not pass
- [ ] LLM-assisted extraction from full announcement and report text
- [ ] Independent replay audit of tax lots and corporate actions
- [ ] CSI 800 generalization study

## Documentation

- [Operations guide](docs/operations.md): every command and pipeline stage
- [Martin Luk setup on A-shares](docs/research/2026-10-17-martin-luk-momentum-setup.md): method, replay and limits
- [Factor lab](docs/research/2026-10-19-factor-lab.md): IC, quintiles and combined signals with a locked hold-out
- [Alpha101 factors](docs/research/2026-12-28-alpha101.md): 23 public formulas tested the same way
- [Scoring v2](docs/research/2026-10-20-scoring-v2.md): predeclared rank composite against the counted score
- [AI trading desk teardown](docs/research/2026-10-17-ai-trading-desk-teardown.md): design references and roadmap
- [Contributing](CONTRIBUTING.md): setup, checks, and how to add a factor or an experiment
- [Project contract](AGENTS.md) and [handoff](handoff.md): research rules and current operational state

## Disclaimer

For research and education only. Nothing here is investment advice. The system never connects to a
broker or places orders, and historical or paper results do not guarantee future returns.
