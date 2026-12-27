# Epoch-2 paper validation review (2026-12-22, closed 2026-12-28)

Status: **closed as failed.** The project owner approved the closure. The analysis below covers the
46 sessions to 2026-12-21, when it was drafted. Four more cycles ran before the closure:

| | First full window (12-14) | This analysis (12-21) | Final cycle (12-25) |
|---|---:|---:|---:|
| Sessions | 41 | 46 | 50 |
| Paper account | −6.28% | −7.29% | −7.79% |
| CSI 300 | −4.13% | −4.39% | −6.42% |
| Excess | **−2.14%** | **−2.90%** | **−1.37%** |
| Maximum drawdown | 7.20% | 8.48% | 8.70% |

The gap narrowed at the end because the index fell, not because the account gained. The review only
read the recorded evidence; no cycle, account, anchor or strategy rule was changed.

## Verdict

**The scored baseline did not pass.** Over 46 sessions (2026-10-19 to 2026-12-21) the paper account
returned −7.29% against −4.39% for CSI 300, an excess of **−2.90%**. The gate requires more than
zero. Epoch 2 is closed as failed, its evidence stays unchanged, and this strategy will not run in
another epoch.

The window first met its length requirement on 2026-12-14 (41 sessions, 57 calendar days). Excess
was already −2.14% that day, and it has been negative at every close since 11-27. Extending the
window until the number turns positive would invalidate the test.

## Gates

| Gate | Required | Observed | Audit | This review |
|---|---|---|---|---|
| Sessions | 40 | 46 | pass | pass, but two were decided late (below) |
| Calendar days | 56 | 64 | pass | pass |
| Excess over CSI 300 | > 0 | −2.90% | **fail** | **fail** |
| Maximum drawdown | ≤ 10% | 8.48% | pass | pass |
| Walk-forward excess | every segment > 0 | +27.7, +19.0, +26.6, +20.7 pts | pass | **fail: withdrawn input** |
| Data health, reproducibility, execution, policy, DQN off, live off | true | true | pass | pass |

**The walk-forward pass is not valid.** The auditor reads those four numbers from the epoch
anchor, which references `hfq-formal-20260713`. That backtest had a look-ahead and was withdrawn
on 2026-10-29. The corrected run, `hfq-lagfix-20261029`, gives **+16.7, +4.5, −15.7 and −21.6
points**, so two of four segments fail. The verdict does not change, but a positive paper excess
would have been reported as `ELIGIBLE_FOR_REVIEW` on withdrawn evidence.

Against the CSI 300 total-return index (H00300, −4.06%) the excess is −3.23%.

## Why it lost

**1. It was in cash for the rebound.** The account ended 26 of 46 sessions with no positions; mean
end-of-day exposure was 30%. On 2026-11-27 CSI 300 rose 4.17% while the account held only cash, and
cumulative excess went from +2.49% to −1.40%. Without that day the index would be at −8.22% and
the excess at about +0.9%. That one day decides the sign, but it does not explain everything: from
the 11-27 close onward the account lost 3.44% against 1.86% for the index.

**2. One risk rule forced constant round trips.** When more than 15 of the 300 members fall over 3%
in a day, every target is cancelled and the account sells out at the next open. This happened on
25 of 46 sessions, with 16 to 84 members falling. By value, 83% of what was sold had been held for
one session, the minimum under T+1. Turnover was 19 times starting capital in nine weeks.

**3. Friction was large for the account size.** All 297 trades paid the CNY 5 minimum commission
because the average trade was only CNY 6,393.

| Component | CNY |
|---|---:|
| Loss before friction | −4,398 |
| Commission (CNY 570 at the 0.03% rate, without the minimum) | −1,485 |
| Slippage, 0.05% (estimated from notional) | −949 |
| Stamp duty | −456 |
| **Total** | **−7,289** |

**4. The picks showed no edge.** The loss before friction is 4.4% of capital. An index position
with the same daily exposure would have lost roughly 2.7% to 3.1% (approximate: it uses closing
exposure, not intraday timing). One third of the 144 sells made money, with an average gain of
CNY 78 against an average loss of CNY 112.

The loss was not one bad sector. Buying was spread over 20 Shenwan sectors, the largest being
basic chemicals (16.7%), non-ferrous metals (15.4%) and transport (12.4%), and 16 of the 20 lost
money.

## How strong is this evidence?

- **It does not prove the strategy is worse than the index.** Daily excess has a t-statistic of
  −0.47. A block bootstrap (5-day blocks, 10,000 draws) gives a 95% range of −13.4% to +5.8%, with
  28% of draws above zero. Forty-six sessions are too few to measure a small edge.
- **It does agree with the corrected backtest**, which lost 17.0% while the total-return index
  gained 3.7%, and which also blamed costs and a lack of selection edge.
- **It covers one market regime.** CSI 300 was below its 250-day average on all 46 sessions.

## Evidence quality

**Late sessions.** Three cycles were caught up on 2026-11-22. The 11-20 cycle ran before the next
open, so its decisions were still made in advance. The 11-18 and 11-19 cycles ran after the
sessions in which their orders were filled, so they are not true forward evidence. Recommendation:
do not count those two. If the account had stayed flat on the two sessions their orders affected
(11-19 and 11-20), its return would be −6.23% and the excess −1.84%, still a failure.

**Changes during the window.** The cycles span 15 code commits. No threshold, weight, risk limit or
cost changed, but these fixes did affect inputs, execution or the audit:

- 10-22: odd-lot remainders are now sold in full.
- 11-02 and 11-03: new index membership, plus history backfill for `002294.SZ`.
- 11-05: Q3 statements missed by the evening cut-off now reach the scores.
- 12-12: the auditor accepts a verified cash shortfall. This changed after the audit had already
  failed on it, so it deserves a separate look. It does not affect the return gate.

**Operations.** The scheduled job recorded 17 failed runs, including proxy failures on 11-18, 12-11
and 12-21. Every session was eventually processed.

## Design flaws to fix before any new epoch

1. **Target weights have no cap.** Each qualifying name gets 8%, and the queued total reached 200%
   on 12-18.
2. **Fills follow stock code, not score.** Cash ran out on 16 buys. On 12-09 and 12-15 a top-scored
   name was among those skipped.
3. **The drawdown brake barely brakes.** The `reduced` regime, active since the 12-17 close, halves
   each weight. With 200% queued, half is still 100%. Exposure was 67% and 74% on the two sessions
   since, not the intended 50% or less.
4. **Some targets vanish silently.** 19 of the 246 queued targets were neither bought nor recorded
   as blocked. The known cause is a board lot costing more than the target weight.
5. **The walk-forward gate cannot notice withdrawn evidence.**

## Side effects while the epoch was open

- The "audit is FAILED" notification repeated after every session.
- **Research outputs went stale.** The job refreshed them only after an accepted audit, so both
  shadow pools, the v2 scores and the pre-market brief stopped at 2026-12-11.
- The trading desk and the daily dashboards plotted the withdrawn +118.35% curve with no warning.

## Decisions

| # | Decision | Outcome |
|---|---|---|
| 1 | Verdict on epoch 2 | Closed as failed |
| 2 | Do 11-18 and 11-19 count? | No; 11-20 does. The verdict is the same either way |
| 3 | Daily paper cycle | Stopped after 2026-12-25. The account is frozen at CNY 92,211.71 with 17 open positions; no orders were queued |
| 4 | Research refresh | No longer depends on the audit. A data-only daily run feeds it |
| 5 | Withdrawn backtest | The live desk now shows the corrected run. Past daily dashboards are hash-bound evidence and stay as they were. A new anchor must reference the corrected run |
| 6 | Next epoch | Only for a new strategy with rules fixed in advance and a hold-out period |

Do not tune the 15-name rule, the 70/0.8 gate or the position weights on these 46 sessions. The
flaws above are reasons to design a new test, not evidence that fixing them would make the strategy
profitable. DQN exposure and live trading stay disabled.

## Sources

- Audit: `outputs/paper_trading/csi300_baseline/cycles/2026-12-21/validation_report.json`
- Daily evidence: the 46 cycle directories from `2026-10-19` to `2026-12-21`
- Corrected backtest: [2026-10-29 lag-fix rerun](2026-10-29-lag-fix-rerun.md)
- H00300: CSIndex history through AkShare, fetched 2026-12-22
- Sectors: `data/raw/industry/swsresearch/StockClassifyUse_stock.xls`
