# Project Context

This project is intended to become a small quantitative auto-trading research
system for fintech graduate-school portfolio work.

## Product Goal

- Build a basic A-share-focused quantitative trading system within roughly two
  months.
- Prioritize a practical research system over live brokerage integration.
- Support reinforcement learning later, but only after the data, baseline
  strategy, backtest, and risk-control loop is reliable.
- Use the project as a demonstrable fintech engineering/research artifact.

## Market Scope

- Focus on China A-shares first.
- Use the existing 30-stock STAR Market universe only as a diagnostic fixture.
- Use CSI 300 as the next primary research universe so stock selection,
  benchmark comparison, and generalization are evaluated on a comparable
  market scope. Consider CSI 800 only after the CSI 300 path is reliable.
- Use daily data first. Do not optimize for high-frequency trading.

## Data Source

- Use AkShare as the primary data provider.
- Build around a stable local data schema before adding fallback providers.

## Desired Capabilities

- Initial data collection.
- Data cleaning and local storage.
- Basic NLP analysis and sentiment analysis.
- Baseline strategies using indicators such as RSI, MACD, and volume/order
  signals.
- Indicator-based decision logic.
- Backtesting.
- Dashboard/reporting.
- Risk control, including position sizing, drawdown limits, and A-share trading
  constraints.
- Reinforcement-learning strategy evolution after the baseline research loop is
  working.

## Engineering Preferences

- Prefer simple, working vertical slices over broad empty scaffolding.
- Keep changes surgical and tied to the current research-system goal.
- Use Git frequently for checkpoints.
- Research runs on Shanghai time (UTC+8), whatever zone the machine is set to; the desk Mac runs on
  GMT. Use `fintech_quant.clock` (`shanghai_today()`, `shanghai_now()`) instead of
  `date.today()` / `datetime.now()`, and convert provider times stamped in the machine's zone
  (AkShare's Tonghuashun and Futu flashes) with `machine_local_to_shanghai`. Explicit-offset UTC
  `created_at` values in evidence manifests name exact instants and stay as they are.
- The user's GitHub repository may be used as a remote backup once a remote URL
  is configured.

## Strategy Architecture

- Use the scored multi-factor baseline as the primary stock-selection and
  return engine.
- Keep the risk engine responsible for position sizing, portfolio drawdown
  reduction, and forced liquidation.
- Use DQN only as a timing or position-sizing overlay. Do not let RL become the
  sole stock-selection source or increase paper-trading exposure until its
  backend behavior is stable and independently validated.
- Evaluate all strategies primarily against CSI 300. Absolute return alone is
  not evidence of progress.

## Current Implementation Status

### 2026-12-28 workbench (display and research only, not a strategy change)

- The desk service on port 8765 is a workbench of six pages with one shared frame
  (`reports/page.py`, `base.css`, `base.js`): `/` picker (`/picks` kept), `/my`, `/factors`,
  `/experiments`, `/rl` and `/validation`. Templates hold only page-specific parts; a test enforces
  it. No page writes to the paper account or its evidence.
- `/my` keeps the watchlist, own holdings and price alerts in `data/personal/my_stocks.json`
  (git-ignored). Only requests from this machine can read or change it. Never commit or log it.
- `/factors` shows 27 base factors and 23 Alpha101 factors (150 tests). The study ends at 2026-10-16
  and its hold-out has been viewed. Data after 2026-10-16 has not been used for factor research: keep
  it as the clean sample for the next pre-registered test, and do not rerun the study on it casually.
- `/experiments` is the register, `reports/experiments.json`. Add a new experiment there with status
  `planned` and a `pass_rule`, and commit it before running anything. Record failures too.
- `/rl` explains why DQN is off. The reward gives cash a fixed 0 while holding pays costs and a
  drawdown penalty, which probably explains the near-cash policy; this is not verified.
- `/validation` marks an audit gate as void when its cycle references a withdrawn backtest
  (`WITHDRAWN_BACKTESTS` in `reports/desk.py`). Recorded reports are unchanged.
- The code runs on Python 3.11 or newer. CI runs lint, tests and the demo build on 3.11 and 3.14 for
  every pull request.

### 2026-12-28 epoch 2 closed as failed; daily run is data-only

- The owner closed epoch 2. Final cycle 2026-12-25: 50 sessions, paper -7.79% against CSI 300
  -6.42% (excess -1.37%), maximum drawdown 8.70%. The strategy did not pass and will not run in
  another epoch. Review: `docs/research/2026-12-22-epoch-2-review.md`.
- `data/paper/csi300_baseline/epoch_closure.json` records the closure and names the epoch anchor.
  While it matches the active anchor, `run_csi300_post_close.py` refuses paper cycles. The account
  is frozen at CNY 92,211.71 with 17 open positions. A new epoch needs a new account and anchor
  (the all-cash bridge does not apply), pre-registered rules, and `hfq-lagfix-20261029` as its
  comparison, never the withdrawn `hfq-formal-20260713`.
- The hourly launchd job now runs `run_csi300_post_close.py --data-only`: the same collection,
  health gate and scoring, with no account, cycle or audit. Its state and daily folders are in
  `outputs/research/csi300_daily/`. The shadow pools, v2 scores, market-only pre-market brief and
  the desk's `/picks` read from there. The desk's main page keeps showing the final paper cycle.
- DQN exposure and live trading remain disabled.

### 2026-12-28 daily data no longer depends on the validation verdict (not a strategy change)

- The user's direction: daily data is routine work and must not stop because of validation. The
  project is becoming a quant workbench plus a stock-picking side; paper validation will be one
  page of it.
- The scheduled wrapper refreshed the shadow pools, v2 scores and pre-market brief only after an
  accepted audit. The epoch-2 audit has failed on returns since 2026-12-14, so those outputs stayed
  at 2026-12-11 while raw data kept advancing. They now refresh after every committed cycle. The
  data-health gate inside the cycle still applies.
- Collection was split from the paper cycle when epoch 2 closed (above), so a missed session no
  longer stops new data. A checkout off `main` or uncommitted tracked changes still do.

### 2026-12-22 collector time budget: a stage timeout no longer loses progress (not a strategy change)

- The 2026-12-21 post-close failed all five attempts on a slow proxy. Three were killed by the
  1800s stage timeout during the signal-price fetch, at 168, 213 and 284 of 300 stocks. A killed
  collector writes no manifest, so each retry refetched every stock from the start.
- The price, factor and corporate-action collectors now take `--time-budget`. The post-close
  stages pass the stage timeout minus 300s. Once the budget is spent, a collector starts no new
  scope, marks the rest `failed` with "collector time budget reached", and still writes its
  manifest. The next attempt resumes only those scopes. No fetched data, threshold or strategy
  rule changed.
- 2026-12-21 was caught up at 01:30 on 12-22 by the hourly job, resuming from the finished price
  runs (`valid_sessions=46`).
- Since 2026-12-14 (41 sessions, 56+ calendar days) every audit is `FAILED` on one gate only:
  the completed window has no positive CSI 300 excess return. At 12-21 paper -7.29% against
  CSI 300 -4.39% (excess -2.90%), maximum drawdown 8.48%. This is the strategy result the window
  was built to measure, not an operational fault, and the daily "audit is FAILED" notification
  will repeat until the epoch is closed.
- The audit's `walk_forward_excess` pass is not valid: the epoch anchor references the withdrawn
  `hfq-formal-20260713` backtest. The corrected run fails two of four segments. The review
  is `docs/research/2026-12-22-epoch-2-review.md`; epoch 2 was closed on 2026-12-28.

### 2026-12-12 auditor: verified insufficient cash is not an anomaly (not a strategy change)

- The audit was `FAILED` from the 2026-12-01 cycle through 2026-12-10 (`valid_sessions=39`). The
  only failing gate was `execution_integrity`: seven buys blocked as `insufficient_cash` on 12-01
  (3) and 12-09 (4), a reason missing from `_ALLOWED_BLOCK_REASONS`.
- Cause: every name passing 70/0.8 gets 8% and nothing caps their number, so queued targets summed
  to 104% (11-27), 136% (11-30), 152% (12-08) and 160% (12-10). The account buys in stock-code
  order until cash runs out. The formal backtest does the same and skips the rest without
  recording them, so paper and backtest still agree.
- The auditor now accepts `insufficient_cash` only for a buy where the cash left when the account
  reached it (after the last trade whose code sorts before it) could not pay one lot plus cost.
  Anything else is still an anomaly. Re-auditing the 39 sessions read-only gives `COLLECTING` with
  no failures and all seven blocks verified. The cycle-local 12-01..12-10 reports stay as written;
  the next accepted cycle publishes the new audit.
- Known strategy weaknesses, left alone during the window and to be fixed only in a new epoch with
  pre-registered rules: no cap on total target weight, and fills follow stock code, not score
  (12-09 skipped the top score, 603799.SH at 82.5, because its code sorts last).
- At 39 sessions the excess return against CSI 300 was -2.03% (paper -5.71%, CSI 300 -3.68%), so
  the positive-excess gate would fail at review today.

### 2026-11-22 provider-stall fix and late catch-up of 2026-11-18..11-20 (not a strategy change)

- From the 2026-11-18 run the local proxy stalled connections. AkShare's Eastmoney index call and
  Sina statement call use `requests.get` with no timeout, so stages hung until the 1800s limit.
  All 20 attempts for 11-18 failed closed. After that the wrapper blocked on the evidence gap, as
  designed, and launchd reported exit 1 every hour. The real logs are in
  `outputs/automation/csi300_post_close/`; the `~/Library/Logs/VibeTrading/launchd.*.log` files are
  empty.
- `fe5be5d` gives each index call a 120s deadline. It also makes the CSIndex fallback fetch the
  full history, so its benchmark is byte-identical to Eastmoney's. Before, the fallback had no MA250
  warm-up and came out 249 rows short.
- `cf7f34a` gives each statement request a 120s deadline, so a stall fails one scope and resumes,
  instead of the run being killed and losing every finished scope. No threshold, weight, risk,
  cost or factor value changed.
- 11-18 and 11-19 were caught up manually and 11-20 by the launchd job. All three are `COLLECTING`,
  with `valid_sessions=25` after 11-20: paper -3.98% against CSI 300 -5.18%, maximum drawdown
  4.93%. The account is all cash.
- These cycles ran two to four days late and record `git_sha=9191dbf`, which exists only on local
  `main` until it is pushed. Whether late catch-up counts toward the window is an open decision for
  the final review; see `handoff.md`.

### 2026-11-05 late financial-statement fix (data collection, not a strategy change)

- On 2026-11-04 only 23 of 300 members had all three Q3 (2026-09-30) statements in the chain. 40
  had a partial Q3 and no ROE, which scored 0 of 8.75 ROE points in the counted baseline. 231 still
  used the half-year report. The cause: Sina dates an evening report to that day after the 16:30
  post-close fetch has run, and each daily window starts the next day, so the row was never kept.
- The daily statement fetch now looks back 92 days (`STATEMENT_LOOKBACK_DAYS`) for rows the chain
  never held, keyed on title, provider date and values. It dates them to the run's start
  (`available_date_source=first_observed`, original date in `provider_published_at`) and drops
  late rows older than the chain's newest period. When a period holds several versions of a
  statement, the newest is read first (000895.SZ's Q3 balance sheet was corrected in place).
- A dry run on 2026-11-05 picked up 766 missed Q3 rows. 299 members reached Q3 and no member
  lacks ROE or growth; `688981.SH` keeps its half-year report because Sina has no Q3 for it yet. 335 rows dated 2026-10-19..11-04 in the next processed table change
  because a partial Q3 now counts only once complete. Earlier cycles keep their own immutable
  processed runs. No threshold or weight changed, so the epoch-2 window continues.

### 2026-11-02 CSI 300 constituent change and stale-retry fix

- The index changed on 2026-10-19, when Cinda Securities was delisted after its CICC merger
  (CSIndex notice of 2026-09-09): `601059.SH` left CSI 300 and `002294.SZ` joined. The current-
  constituent source is the monthly CSIndex weight file. It showed the change only from its
  2026-10-30 edition, so the 2026-11-02 cycle failed closed on the constituent check.
- The new membership is `csi300_membership_20210615_20261030.csv`. It was rebuilt from the
  official 2026-10-30 anchor plus the adjustment and matches the old file on every date before
  2026-10-19. The old file stays untouched because cycles 10-19..10-30 hash-reference it. Those
  cycles used the 09-30 snapshot: suspended `601059.SH` was never scored and `002294.SZ` was never
  a candidate.
- Retries also could not recover. A raw price run where 101 Sina scopes came back empty at 16:30
  (not yet published) counted as complete and was reused. Complete runs are now stale when their
  membership hash differs or more than three price scopes are empty, and resumes refetch empty
  scopes. The 2026-11-02 cycle was then accepted (`valid_sessions=11`).
- `002294.SZ` had no price or factor history in the incremental chain (score 5, confidence 0.25).
  Each stage of `scripts/run_csi300_post_close.py` now first appends a `-backfill-raw-` run with
  the full history since the chain start for every current member the chain has not covered. The
  daily increment then chains to it. The first such run is the 2026-11-03 cycle. A dry run on the
  2026-11-02 inputs scored `002294.SZ` at 44.25 with confidence 0.81; the nine names passing the
  70/0.8 gate were unchanged. The December rebalance members get the same backfill automatically.

### 2026-10-29 backtest look-ahead fix (research runner only)

- The research runner (`backtesting/portfolio_research_runner.py`, commit `5514a28`) now reads risk
  inputs, dynamic risk and sizing from the signal-date close book under delayed execution. Before
  the fix, it read the execution day's close and then filled at that day's open.
- The rerun `outputs/csi300_research/hfq-lagfix-20261029` used the same inputs. The risk-controlled
  baseline returned -17.0% with a 17.3% max DD, and the unrestricted baseline -34.4% with a 39.5% max
  DD. CSI 300 total return (H00300) was +3.7%. A same-close (`execution_delay_sessions=0`)
  cross-check agrees.
- The +118.3% result is withdrawn. See `docs/research/2026-10-29-lag-fix-rerun.md`.
- No threshold, weight, risk, drawdown or cost parameter changed. The daily paper cycle never used
  this runner, so the epoch-2 window continues unchanged. Do not retune on the 2021-2026 sample;
  new strategy work needs pre-registered thresholds and a hold-out period.

### 2026-10-22 paper execution bug fix (not a strategy change)

- The 2026-10-21 cycle (third counted session, `valid_sessions=3`, run by the launchd job) sold only
  2,100 of 2,200 `601018.SH` shares after the name left the targets: a floating-point floor
  (`7876.0 // 3.58 == 2199.0`) plus lot rounding. The remainder was unsellable because sub-lot value
  differences are skipped, and the formal backtest sells the whole position, so paper and backtest
  disagreed.
- Fixed before the 2026-10-22 run: zero-target names are sold in full (odd lot allowed with the whole
  position) and partial sells use a tolerance. No target, score, threshold, risk rule or cost changed,
  so the epoch-2 window continues; see `handoff.md` for details.
- The 2026-10-21 cycle queued no targets (broad-market `reduce` on all 299 members), so the
  2026-10-22 open liquidates all eight positions, including the 100-share remainder.

### 2026-10-20 second counted session

- The 2026-10-20 cycle was accepted (`COLLECTING`, `valid_sessions=2`). The first attempt failed closed
  on one transient Sina failure (`603993.SH`) with the account unchanged; a plain resume completed it.
- The five queued targets filled at the open (CNY 25 modeled cost). NAV 99,904.47 (-0.10%) against
  CSI 300 -0.44%. Seven targets at 8% each are queued for the 2026-10-21 open.
- Daily runs were still manual because the Codex automation is `PAUSED` and the launchd wrapper was
  not installed. The wrapper is now merged on `main` and was installed the same evening (kickstart test: `up_to_date`).

### 2026-10-19 first counted session of the new epoch

- The 2026-10-19 post-close cycle completed and the audit returned `COLLECTING` with
  `valid_sessions=1`: the first accepted date of epoch 2 (cycle manifest `27ce354d25d0f61e44f49e87a0a9ed15646833483ef7e50019b3f1f84515e1a7`).
- Two operational failures preceded it and both failed closed with the account unchanged. Sina raises
  instead of returning nothing for a no-trade range, so the suspended `601059.SH` failed the
  signal-price stage. A Sina failure now counts as empty only when Tencent independently confirms no
  trades in the same range. The second failure was a transient proxy 503 on one dividend scope,
  which a plain resume fixed.
- The account stayed all cash (no targets were queued at the anchor): NAV 100,000 against CSI 300
  +0.09%. Five targets at 8% each (601877, 600938, 601088, 300832, 601018) execute at the
  2026-10-20 open.

### 2026-10-17 fresh validation epoch via all-cash bridge

- The canonical account stopped at 2026-07-21 (CNY 100,000 cash, no positions or tax lots,
  `normal` drawdown regime, seven queued targets). Replaying the roughly 60 missed sessions one
  provider cycle at a time would add no economic information for an all-cash account.
- `scripts/bridge_csi300_paper_epoch.py` collected 2026-07-22 through 2026-10-16 as one immutable
  increment chained to the 2026-07-21 manifests, required fresh data health (price coverage
  99.8879%, fundamental 100%, capital-flow proxy 98.53%, zero leakage, zero stale factors), cancelled
  the seven stale targets in `bridge_manifest.json`, moved the account date to 2026-10-16, and
  created the non-counted schema-2 anchor `anchor-20261016-epoch-2`. It supersedes the original
  anchor, the 2026-07-21 cycle and audit, and the bridge record. No existing anchor, cycle, or
  report was modified. The bridge refuses any account with positions, tax lots, or a non-normal
  regime and restores the canonical files on failure.
- The bridge exposed a daily-chain blocker: `601059.SH` has no price after 2026-09-14 in both
  Sina and Tencent data, and the decision report required 300 current feature rows. The report now
  accepts at most three members that both independent price sources confirm as suspended, lists
  them with their last trade date, and never scores them. Any other gap still fails closed.
- The new epoch audit is `NO_EVIDENCE` with zero sessions. Day 1 is the 2026-10-19 post-close run
  of `scripts/run_csi300_post_close.py`; it counts only if the audit returns `COLLECTING`.
  DQN exposure and live trading remain disabled.

### 2026-07-27 V2 evidence-chain repair

- The same-date processed-factor reuse bug is repaired. Reuse now requires the raw-parent,
  trading-calendar, and signal-price-feature SHA-256 values to match; otherwise the pipeline creates
  a new immutable `-retry-N` processed run. The decision-report equality gate is unchanged.
- Validation epochs can now be superseded explicitly. A schema-version-2 non-counted anchor
  snapshots the current account/state, hash-references the old anchor, latest cycle, and latest
  validation report, and sets an explicit active `evidence_parent` without modifying old evidence.
- The daily entrypoint now rejects a missing, duplicate, out-of-order, or non-session CSI 300 date
  before paper execution. A successful audit atomically mirrors the cycle-local report to the root
  status and records the immutable cycle-local reference in pipeline state; same-date replay
  refreshes only this audit reference.
- Supersession preserves the original formal run/comparison evidence even after incremental
  manifests advance. Its current benchmark must contain the canonical account date.
- No provider-backed cycle or evidence mutation was performed as part of this code repair.
  Read-only inspection on 2026-07-27 found the canonical account/state dated 2026-07-21, three
  preserved failed cycles (2026-07-15, 2026-07-16, and 2026-07-21), and zero accepted continuous
  sessions. Historical or delayed catch-up work must not be counted as fresh operational evidence.
- DQN exposure and live trading remain disabled. The next accepted evidence date requires an
  explicit fresh epoch and a cycle for exactly the next CSI 300 session after its active parent.

### 2026-07-15 CSI 300 PnL dashboard and active blocker

- `main` and `origin/main` were aligned at `5a6a9f2` before this documentation update. The formal
  dashboard now includes an interactive PnL curve backed by a hash-recording `pnl_curve.json`.
  Its 1,231 daily points cover 2021-06-15 through 2026-07-13 and compare the risk-controlled
  baseline, unrestricted baseline, and normalized CSI 300 benchmark on the same CNY 100,000 base.
- This chart is the formal point-in-time CSI 300 HFQ backtest, not the old 30-stock STAR Market
  diagnostic and not accumulated paper-account performance. The ending values are CNY 218,295.88
  for the risk-controlled baseline, CNY 215,321.64 for the unrestricted baseline, and CNY 90,880.26
  for CSI 300. Historical results do not prove future profit.
- The PnL artifact records the source hashes of both formal run reports and the benchmark. Daily V2
  cycle manifests hash-bind the optional curve, and same-date replay verifies it. The dashboard uses
  pinned Chart.js 4.5.1 while keeping the curve data embedded locally.
- The 2026-07-14 17:30 retry completed both signal-price and execution-price scopes for all 300
  active members. Decision-report generation then failed closed because the factor manifest's
  trading-calendar hash did not match the refreshed benchmark. No account/state mutation or audit
  occurred; the formal account remains at 100,000 cash, dated 2026-07-13, with zero valid sessions.
- The immediate task is to reproduce the calendar-hash mismatch, add a regression test, make the
  minimum repair without altering immutable manifests, and rerun only the fixed CSI 300 post-close
  entrypoint for a fresh eligible session. Do not tune strategy thresholds, restart the STAR30
  diagnostic, enable DQN exposure, or connect a live broker while this evidence-chain blocker exists.
- `handoff.md` is the operational source for exact commands, current hashes, artifacts, and the
  new-conversation resume prompt.

### 2026-07-14 CSI 300 paper-evidence V2

- A non-counted immutable validation anchor now snapshots and hashes the formal paper account,
  pipeline state, formal run manifest, benchmark comparison, and CSI 300 benchmark before the
  evidence clock starts.
- Counted post-close cycles use schema-version-2 manifests. They bind the exact parent record,
  material inputs, approved baseline-only policy, account transition, targets, paper report, and
  dashboard. The first fresh cycle chains to the anchor; later cycles chain to the prior cycle.
- Paper execution now defaults to the same 0.05% slippage as the formal backtest. V2 additionally
  fixes 0.03% commission, CNY 5 minimum commission, date-specific sell stamp duty, individual FIFO
  dividend tax, `do_not_subscribe` rights handling, 8% maximum stock weight, and the 8%/9%/10%
  drawdown policy. DQN exposure and live trading remain disabled.
- The deterministic auditor verifies hashes, account continuity, CSI 300 trading-session coverage,
  data health, point-in-time input references, 300-member scope, D+1 open execution, costs,
  corporate actions, NAV, drawdown, turnover, CSI 300 excess return, and anchored walk-forward
  excess. Its strongest result is `ELIGIBLE_FOR_REVIEW`, never live-trading authorization.
- The 2026-07-13 bootstrap and every V1 or rejected qfq record remain non-counted. The eight-week
  evidence clock is still zero until the first fresh post-anchor V2 cycle passes its audit.
- Daily collectors now limit incremental requests to membership intervals that overlap the requested
  dates, while five-year rebuilds still cover every historical member. Failed immutable stages resume
  only missing scopes; a price batch with no rows is never accepted or reused as a completed day.
- The pre-automation 2026-07-14 attempt completed the 300-member, factor, and corporate-action
  scopes, but both price providers still ended at 2026-07-13. The price freshness gate rejected the
  day before account or state mutation. The later 17:30 retry completed both 300-member price
  scopes, then stopped on the factor/benchmark trading-calendar hash mismatch described above.

### 2026-07-13 stable signal-price correction

- The daily incremental signal-price chain now requires `hfq`. Incremental `qfq` is rejected by
  both collection and processed-snapshot construction because future corporate actions rewrite its
  historical scale and violate the immutable parent-chain assumption.
- A full 439-symbol `hfq` bootstrap produced 530,682 signal rows. Sina supplied 436 scopes; three
  explicit Sina failures (`600705.SH`, `600837.SH`, `601989.SH`) were completed through the Tencent
  backend under a separate resumable manifest. No scope was silently backfilled.
- The formal `hfq` validation passed the same point-in-time health gate: 99.8914% price coverage,
  100% fundamental coverage, 98.4549% price-volume proxy coverage, no stale factor and no detected
  future leakage.
- The earlier 2026-07-13 `qfq` rerun (142.59% risk-controlled return) is rejected as an unstable
  research result. The stable `hfq` rerun returned 118.30% with 9.65% maximum drawdown and about
  1.71 Sharpe; excess return remained positive in all four reported segments. These remain
  historical research results, not proof of deployable profit.
- On 2026-07-13, eight names passed the 70/0.8 entry gate, but the broad-market drop rule emitted a
  `reduce` warning for all 300 active members. The baseline paper account therefore remained at
  100,000 cash with no positions, targets, trades, blocked orders or applied corporate actions.

### 2026-07-11 CSI 300 execution-price update

- The official CSI 300 history has been reconstructed from a 2026-06-30
  official anchor plus 186 regular and temporary adjustment pairs. It contains
  439 unique stocks and 461 membership intervals; every checked effective date
  has exactly 300 active members.
- The five-year formal path now has 526,767 adjusted signal-price rows,
  525,399 point-in-time fundamental rows, and 518,426 explicit price-volume
  proxy rows. The formal health gate passes with 99.8928% price coverage, 100%
  fundamental coverage, no stale decision-time factor, and no detected future
  leakage.
- Historical PE/PB uses the daily AkShare `stock_value_em` path, with a Baidu
  valuation fallback for delisted stocks. Financial metrics remain joined by
  verified public availability date. The price-volume proxy remains visibly
  labeled and never claims to be actual main-capital net flow.
- Backtest execution now separates adjusted signal prices from unadjusted
  transaction and mark-to-market prices. A versioned corporate-action ledger
  applies cash dividends and bonus/transfer shares on ex-dates. Formal runs
  require processed manifests proving `adjust=none` for execution prices and
  recording corporate-action artifact hashes.
- Under the repaired dual-price path, the scored baseline returned 104.09%
  over the observed five-year interval with 12.03% maximum drawdown. The
  shared drawdown controller reduces exposure to 50% after an 8% close,
  liquidates after a 10% close, and uses an unrestricted shadow strategy NAV
  for staged 8%/6% recovery. Its formal CSI 300 run returned 107.17% with
  9.34% maximum drawdown, approximately 1.60 Sharpe, and positive excess
  return in all four reported time segments after modeled costs.
- The drawdown state is persisted in the paper account together with actual
  and shadow books. Fixed tests cover staged re-entry and repeated liquidation
  attempts after a limit-down blocked exit. Target exports now record raw and
  drawdown-scaled weights while paper execution consumes the raw target and
  applies persisted drawdown state exactly once.
- Linear and Torch policy evaluation now share one execution, action-ledger,
  equity, maximum-drawdown, and portfolio drawdown-control path. Daily DQN
  decisions are recorded separately from position-changing trades; export
  prefers an exact-date decision and will not carry a stale decision forward.
  The default trainable backend is Torch; linear fitted-Q remains diagnostic.
- Individual-account dividend tax is now modeled by FIFO acquisition lot and
  settled on sale at 20%/10%/0% for holdings up to one month, up to one year,
  and over one year. A formal tax-aware rerun showed that a 10% liquidation
  trigger left no execution/re-entry buffer and produced 10.592% drawdown.
  Separating the 10% validation limit from a 9% liquidation trigger reduced
  formal maximum drawdown to 9.7278% while retaining 105.53% total return,
  approximately 1.61 Sharpe, and 1,705.92 of modeled dividend tax.
- These are still research results, not deployable-profit proof: unsupported
  corporate actions must fail closed, and eight weeks of continuous paper
  evidence remain required. Paper validation remains baseline-only while the
  RL overlay is disabled.
- The paper account now shares FIFO dividend-tax lots, minimum commission,
  date-specific sell stamp duty, corporate-action processing, actual/shadow
  books, and the 8%/9% drawdown action policy. T-close targets are persisted
  and execute at the next processed session open; close is used only for NAV.
  Duplicate or out-of-order processing dates fail closed.
- A baseline-only account was initialized on the latest available formal date,
  2026-06-30, with 100,000 cash and no RL report. It correctly queued no
  target: the only score above the entry gate, 002311.SZ at 73.5 confidence
  0.8125, was vetoed by the market-wide risk rule after 39 tracked names fell
  more than 3%. This is a reproducible bootstrap record, not the start of the
  eight-week evidence clock; fresh post-close data and cycles are required.
- Corporate-action collection now covers both distributions and CNInfo rights
  issues. The complete five-year CSI 300 ledger contains 2,452 events: 2,444
  distributions and eight rights issues. Eight dividend scopes that failed on
  CNInfo were completed with Sina dividend data while retaining CNInfo rights
  coverage; all 439 scopes passed. Formal runs reject older manifests that do
  not declare both action types.
- The explicit formal rights policy is `do_not_subscribe`; a held rights issue
  without an explicit policy fails closed in both backtest and paper execution.
  None of the eight historical rights events intersected a position in the
  risk-controlled run, so the complete-action result is unchanged: 105.53%
  total return, 9.7278% maximum drawdown, and 1,705.92 modeled dividend tax.
  The authoritative action ledger hash is
  `d02716c22c0f744815378946282650f6be6f582b94a006afdcce1af99df9f082`.

The system now has the engineering shape of a paper-trading research platform:

- The real-data research pipeline, benchmark-relative comparison, DQN
  walk-forward path, CSI 300 / CSI 800 universe ingestion, paper-trading loop,
  and daily monitoring dashboard have been implemented.
- Paper execution models A-share constraints including T+1, suspensions,
  limit-up / limit-down blocking, lot size, minimum commission, date-specific
  stamp duty, and slippage. Formal research signals execute on the next
  available session rather than the signal close.
- DQN rewards and strategy reports support benchmark-relative excess return,
  and resumable DQN checkpoints are available.
- The original platform branch was merged to `main` at `a6a63a9`. The subsequent point-in-time,
  execution, V2 evidence, and PnL-dashboard work is also on `main`; use the current status section
  above rather than the old feature-branch distance as the source of truth.
- The point-in-time repair added official-anchor-plus-adjustment historical
  membership reconstruction, immutable raw/processed manifests with SHA-256,
  disclosure-date joins, common as-of factor lookup for scoring/risk/RL,
  fail-closed coverage/variation checks, and a formal CSI 300 orchestration
  command. A fixed fixture reproduces identical factor, score-analysis, and RL
  dataset hashes across two complete runs.

Engineering completion must not be confused with deployable-profit proof. After
the 2026-10-29 look-ahead fix, the historical CSI 300 baseline loses to its
benchmark (-17.0% against +3.7% total return) and breaches the 10% drawdown
target (17.3%). It has not passed eight weeks of continuous paper validation.

## Historical Diagnostic Findings

The findings below are retained to explain why the STAR30 fixture was rejected as primary evidence.
They describe the 2026-07-10 diagnostic and do not override the current CSI 300 status or roadmap
above.

### 0. The repaired data path fails closed on the latest 30-stock diagnostic

- A new 2026-07-10 diagnostic attempted 90 AkShare scopes for the existing 30
  STAR Market stocks over the five-year research interval. All 30 financial
  statement scopes succeeded; all 30 fundamental/valuation scopes and all 30
  individual capital-flow scopes failed because the upstream Eastmoney proxy
  closed the connection.
- The successful statements produced 462 point-in-time fundamental snapshots.
  Statement-derived trailing/annualized ROE has 455 populated rows and
  same-period revenue growth has 396; the fundamental score now has three
  distinct values from 0 to 17.5 instead of being constant at zero. PE/PB still
  require a separately valid point-in-time valuation path. Capital-flow
  materialization produced zero rows.
- The latest preserved health report fails four gates: price coverage
  `0.806766` versus `0.95`, capital-flow coverage `0.0` versus `0.95`, 1,073
  stale fundamental observations, and all-zero capital-flow scores.
  Fundamental row coverage is `0.891751`, with ROE field coverage `0.992839`
  and growth field coverage `0.888683` among the usable snapshots.
- The formal orchestrator stopped before baseline, risk-controlled, RL, or
  benchmark-comparison artifacts were created. This is the intended behavior;
  the failed provider run and health report are evidence, not a strategy run.
- At that time, the full CSI 300 provider fan-out was held until the point-in-time factor path and
  official historical membership were available. Both were subsequently completed; the rule
  against current-constituent historical backfilling still applies.

### 1. The scored baseline produces no trades

- Fundamental scores, worth 35 points, and capital-flow scores, worth 25
  points, are zero for all 30 STAR Market stocks because the fetched data is not
  connected to the scoring inputs.
- Sentiment is effectively constant at 5, leaving technical indicators as the
  only varying component.
- The resulting practical score ceiling is about 45, below the buy threshold
  of 70. Mean confidence is about 0.43, below the 0.8 gate.
- The intended primary return engine therefore remains in cash and trails CSI
  300 by roughly 38 percentage points over the observed period.
- The paper-trading mechanics work, but the starved signal layer produced only
  one board lot and about 3% portfolio exposure. This is not meaningful
  strategy validation.

### 2. Linear DQN shows excess return but misses the risk target

- On the 2024-06 to 2026-06 out-of-sample interval, the linear-Q DQN reports
  about 67-70% total return, 29-32 percentage points of excess return over CSI
  300, and a Sharpe ratio around 1.68.
- Its maximum drawdown is about 17.2-17.7%, materially above the 10% target.
- The result comes from a concentrated 30-stock STAR Market universe during a
  strong STAR Market period, so sector beta is a major confounder. The first
  walk-forward window underperformed CSI 300 by about 9 percentage points.
- Treat this as preliminary positive evidence, not proof of a deployable edge.

### 3. RL backends disagree materially

- The linear-Q backend trades actively, with about 874 trades in the observed
  run.
- The torch DQN walk-forward backend stays almost entirely in cash, with mean
  window return around 3.1% and NAV often flat at 1.0.
- Until reward scale, exploration decay, feature normalization, action
  distribution, and implementation parity explain this divergence, RL signals
  must not be used to increase paper-trading exposure.

### 4. Full CSI 300 Torch diagnostics select cash, not an investable overlay

- The formal five-year CSI 300 RL dataset contains 365,768 point-in-time state
  samples. With 0.1% transition cost, 0.5 drawdown penalty, and shared 8%/10%
  portfolio control, a one-episode three-window diagnostic returned -0.0576%
  mean OOS return. Invested-step rates were only 0.74%-2.93%.
- Increasing training to five episodes did not repair the behavior. All three
  windows were non-positive, mean return was -0.1584%, and invested-step rates
  were 0%, 1.21%, and 0.28%. More training therefore does not explain the
  near-cash result under the current standalone reward and action semantics.
- The linear and Torch evaluators previously duplicated their loops and policy
  reports omitted maximum drawdown, causing walk-forward aggregation to show a
  false zero drawdown. The shared evaluator and explicit action diagnostics fix
  those measurement defects; the remaining near-cash behavior is a model
  outcome, not an accounting discrepancy.
- Torch is the only backend candidate for future checkpointed DQN work, but it
  is not approved for paper exposure. Paper trading must run the scored
  baseline plus the shared risk engine without a DQN report until an overlay
  evaluated specifically on baseline-selected candidates shows stable positive
  risk-controlled excess return across windows and seeds.

## Data Integrity Rules

The next experiments must use point-in-time data and remain reproducible:

- Preserve raw downloaded data as immutable inputs. Write rebuilt features,
  scores, and RL datasets to versioned or run-specific outputs.
- Join fundamentals and financial statements by their public disclosure date,
  not merely by report period. A trading date may only see information that was
  public by that date.
- Align capital-flow, market, sentiment, and price features to the same trading
  calendar. Lag any field that is not known before the simulated decision time.
- Split train, validation, and test periods before fitting scalers, imputers,
  thresholds, feature selection, or reward normalization. Fit on training data
  only and reuse the fitted transform out of sample.
- Keep benchmark series out of stock-selection features unless explicitly
  designed as lagged market-state inputs. Benchmark data may be used directly
  for reward and evaluation.
- Record universe membership, source timestamps, data coverage, missing-value
  handling, parameters, and commit SHA in each research run. Do not silently
  backfill missing historical inputs with current or future values.
- Add coverage and variation checks for every score component. A required
  component that is all-zero, constant, stale, or below the minimum coverage
  must fail the research run rather than quietly produce a strategy report.

## Next Priority Roadmap

The historical membership reconstruction, CSI 300 formal backtest, drawdown-control loop, and V2
paper-evidence platform are complete. The next phase is operational validation, not more platform
features or a return to the STAR30 diagnostic. Work in this order:

1. Fresh validation epoch: done on 2026-10-17 (`anchor-20261016-epoch-2`, all-cash bridge).
   - Future gaps with an all-cash account use `scripts/bridge_csi300_paper_epoch.py`; gaps with open
     positions still require explicit supersession plus non-counted catch-up.

2. Produce the first fresh counted V2 cycle.
   - Use only `scripts/run_csi300_post_close.py` after the eligible A-share session closes.
   - Require the date to be exactly the next CSI 300 session after the active evidence parent.
   - Verify the schema-version-2 manifest, parent and account hashes, data health, targets, paper
     report, dashboard, account/state dates, and deterministic audit.
   - Record a counted date only if the auditor accepts the complete cycle. Failed and partial dates
     remain non-counted evidence.

3. Accumulate the full paper-validation window without strategy drift.
   - Run after every trading session and retain targets, fills, blocked orders, positions, actual and
     shadow NAV, benchmark NAV, data health, model/configuration versions, and immutable parents.
   - Require at least 40 valid trading sessions spanning at least 56 calendar days.
   - Investigate missing data, unusual turnover, unexplained no-trade days, corporate actions, and
     reconciliation failures immediately. Do not tune thresholds while collecting the window.

4. Review the completed evidence against the fixed gates.
   - Require positive net CSI 300 excess return, maximum drawdown no worse than 10%, continuous
     evidence, and stable behavior across the predeclared walk-forward segments.
   - Review costs, turnover, sector/regime dependence, every failed gate, and every operational
     anomaly. `ELIGIBLE_FOR_REVIEW` is not live authorization.

5. Strengthen independent replay before any brokerage work.
   - Independently replay FIFO dividend-tax lots, corporate-action decisions, and account
     transitions from immutable parents rather than trusting reported daily aggregates alone.
   - Consider stronger crash recovery and external signed/WORM evidence retention only after the
     daily V2 chain is operating reliably.

6. Keep DQN and live trading outside the active path.
   - Diagnose the linear/Torch behavior divergence only as a later research task.
   - Do not let DQN increase paper exposure until a baseline-candidate overlay shows stable positive
     risk-controlled excess return across windows and seeds.
   - Do not integrate QMT, miniQMT, easytrader, or any live broker until every validation gate below
     passes and a human explicitly authorizes a separate live-integration phase.

## Validation Gates

Do not integrate QMT / miniQMT, easytrader, or another live brokerage interface
until all of the following hold:

- Paper trading has run for at least eight consecutive weeks of trading days.
- Net performance after modeled commission and slippage has positive excess
  return over CSI 300.
- Portfolio maximum drawdown is no worse than 10% over the validation period.
- The selected strategy is stable across walk-forward windows and is not
  dependent on a single sector regime or one RL backend anomaly.
- There are no unexplained data leaks, stale inputs, missing-factor fallbacks,
  reconciliation failures, or simulated execution anomalies.
- Every daily decision can be reproduced from immutable input data, recorded
  configuration, and a known code commit.

When resuming implementation, start from the 2026-12-28 closure above: epoch 2 is closed and only the
data-only daily run is active. The 30-stock STAR Market set is
only a diagnostic fixture and must not replace or block the CSI 300 paper-validation path.
