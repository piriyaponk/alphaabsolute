# FORESIGHT Topping Signal Backtest v2
**Date:** 2026-10-18 | **Engine:** DE/QA/Quanta

## Two-Method Evaluation Framework

**Method A — Forward Return:** signal fires → QQQ h10 return. Measures daily predictive value.
**Method B — Event Detection:** does signal fire ≤15 days before a confirmed top (≥8% dd)? Measures real-world usefulness.

_Passing robustness in BOTH methods in ≥2/3 WFT windows = production-ready._

## Data Coverage

| Ticker | From | To | Rows | Notes |
|--------|------|----|------|-------|
| QQQ | 2019-01-02 | 2026-10-16 | 1,882 | Tiingo backfill 2020-2023 complete |
| SPY | 2019-01-02 | 2026-10-16 | 1,882 | Complete |
| IWM | 2019-01-02 | 2026-10-16 | 1,882 | Small-cap breadth proxy |
| breadth_history | 2024-06-26 | 2026-10-16 | 578 | n≥500 from 2025-09 (331 rows) |

## WFT Windows & Top Events

| Window | Period | Bear Episode | QQQ Days | At-Highs Days | Confirmed Tops (≥8% dd) |
|--------|--------|-------------|----------|---------------|------------------------|
| W1 | 2019-01-01 → 2020-12-31 | COVID crash Feb-Mar 2020, QQQ -29% | 428 | 120 | 59 |
| W2 | 2021-01-01 → 2022-12-31 | Bear market 2022, QQQ -36% | 503 | 7 | 167 |
| W3 | 2023-01-01 → 2026-10-18 | Tariff crash Apr 2025, QQQ -23% | 951 | 547 | 96 |

**Signal design criteria:** fires on ≤ 20% of at-highs days (precision focus)
**Persistence filter:** must fire on ≥ 2 of last 3 days
**Pre-condition:** QQQ ≤ 5% from 52-week high

## Method A Results — Forward Return (h10)

Format: `N / hit-rate% / lift pp`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Fire% W3 | Robust-A |
|--------|----------|------------|--------------|----------|----------|
| S1 dist≥6 | 47 / 13% / -0.8 | 5 / 100% / +0.7 | 237 / 50% / +0.8 | 43.7% | ❌(0/3) |
| S1b dist≥5 | 84 / 18% / -1.3 | 5 / 100% / +0.7 | 359 / 44% / +0.3 | 66.4% | ❌(0/3) |
| S2 uvol<0.44 | — | — | 64 / 42% / +0.1 | 11.7% | ❌(0/3) |
| S2b uvol<0.47 | — | 5 / 100% / +0.7 | 111 / 40% / +0.1 | 20.3% | ❌(0/3) |
| S3 r10<-1.5% | — | — | 35 / 49% / +0.2 | 6.4% | ❌(0/3) |
| S3b r10<-0.5% | 5 / 0% / -3.1 | — | 95 / 48% / +0.8 | 17.6% | ❌(0/3) |
| S4 ma_narr | 9 / 11% / -0.8 | — | 68 / 53% / +0.4 | 12.4% | ❌(0/3) |
| S4b ma_narr | 10 / 10% / -1.1 | — | 134 / 42% / +0.1 | 24.5% | ❌(0/3) |
| S5 qqq/spy>5 | 11 / 36% / +0.3 | — | 20 / 15% / -2.7 | 3.7% | ❌(0/3) |
| S6 qqq/iwm>6 | 14 / 50% / +2.7 | — | 65 / 32% / -0.0 | 13.5% | ❌(0/3) |
| S7 climax | — | — | — | 0.0% | ❌(0/3) |
| COMP≥2 hard | 14 / 29% / -0.1 | 5 / 100% / +0.7 | 127 / 47% / +0.4 | 23.6% | ❌(0/3) |
| COMP≥2 med | 27 / 26% / -0.0 | 5 / 100% / +0.7 | 258 / 43% / +0.2 | 47.9% | ❌(0/3) |
| COMP≥3 hard | — | — | 22 / 64% / +0.5 | 4.0% | ❌(0/3) |

## Method B Results — Top Detection (fired ≤15 days before top)

Format: `caught/total (detection%) | FA=false_alarm% | N=signal_days`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Robust-B |
|--------|----------|------------|--------------|----------|
| S1 dist≥6 | 8/59 (14%) | FA=77% | N=48 | 20/167 (12%) | FA=0% | N=7 | 84/96 (88%) | FA=76% | N=257 | ⚠(1/3) |
| S1b dist≥5 | 8/59 (14%) | FA=78% | N=86 | 20/167 (12%) | FA=0% | N=7 | 86/96 (90%) | FA=75% | N=384 | ⚠(1/3) |
| S2 uvol<0.44 | 0/59 (0%) | FA=N/A | N=0 | 16/167 (10%) | FA=0% | N=5 | 42/96 (44%) | FA=67% | N=67 | ❌(0/3) |
| S2b uvol<0.47 | 0/59 (0%) | FA=N/A | N=0 | 20/167 (12%) | FA=0% | N=7 | 61/96 (64%) | FA=68% | N=117 | ⚠(1/3) |
| S3 r10<-1.5% | 0/59 (0%) | FA=100% | N=2 | 13/167 (8%) | FA=0% | N=2 | 39/96 (41%) | FA=61% | N=41 | ❌(0/3) |
| S3b r10<-0.5% | 0/59 (0%) | FA=100% | N=5 | 17/167 (10%) | FA=0% | N=4 | 67/96 (70%) | FA=71% | N=110 | ⚠(1/3) |
| S4 ma_narr | 0/59 (0%) | FA=100% | N=14 | 0/167 (0%) | FA=N/A | N=0 | 11/96 (12%) | FA=78% | N=73 | ❌(0/3) |
| S4b ma_narr | 0/59 (0%) | FA=100% | N=16 | 13/167 (8%) | FA=0% | N=2 | 55/96 (57%) | FA=75% | N=148 | ❌(0/3) |
| S5 qqq/spy>5 | 0/59 (0%) | FA=100% | N=11 | 0/167 (0%) | FA=N/A | N=0 | 5/96 (5%) | FA=80% | N=20 | ❌(0/3) |
| S6 qqq/iwm>6 | 6/59 (10%) | FA=73% | N=15 | 0/167 (0%) | FA=N/A | N=0 | 30/96 (31%) | FA=61% | N=75 | ❌(0/3) |
| S7 climax | 0/59 (0%) | FA=N/A | N=0 | 0/167 (0%) | FA=N/A | N=0 | 0/96 (0%) | FA=N/A | N=0 | ❌(0/3) |
| COMP≥2 hard | 0/59 (0%) | FA=100% | N=14 | 20/167 (12%) | FA=0% | N=7 | 73/96 (76%) | FA=69% | N=141 | ⚠(1/3) |
| COMP≥2 med | 6/59 (10%) | FA=93% | N=28 | 20/167 (12%) | FA=0% | N=7 | 86/96 (90%) | FA=69% | N=284 | ⚠(1/3) |
| COMP≥3 hard | 0/59 (0%) | FA=N/A | N=0 | 0/167 (0%) | FA=N/A | N=0 | 11/96 (12%) | FA=67% | N=24 | ❌(0/3) |

## Combined Verdict

| Signal | Description | Robust-A | Robust-B | Combined |
|--------|-------------|----------|----------|----------|
| S1 dist≥6 | IBD: ≥6 dist days in 25 sessions | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S1b dist≥5 | IBD: ≥5 dist days in 25 sessions | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S2 uvol<0.44 | Lowry: up-vol ratio < 44% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S2b uvol<0.47 | Lowry: up-vol ratio < 47% | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S3 r10<-1.5% | Momentum: 10-day ROC < -1.5% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S3b r10<-0.5% | Momentum: 10-day ROC < -0.5% | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S4 ma_narr | Weinstein: MA50/200 spread narrowing ≥ 0.5pp/5d | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S4b ma_narr | Weinstein: MA50/200 spread narrowing ≥ 0.2pp/5d | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S5 qqq/spy>5 | Breadth proxy: QQQ vs SPY 20d divergence > 5% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S6 qqq/iwm>6 | Small-cap breadth: QQQ vs IWM 20d divergence > 6% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S7 climax | Climax: 20d gain > 20% AND 5d gain < 0 | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| COMP≥2 hard | Composite ≥2 hard signals | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| COMP≥2 med | Composite ≥2 medium signals | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| COMP≥3 hard | Composite ≥3 hard signals | ❌(0/3) | ❌(0/3) | ❌ WEAK |

## Breadth Universe Signals (W3 n≥500 only, 2025-09 onward)

_Cannot assess robustness — single window. For reference only._

| Signal | h5 (N/HR/Lift) | h10 | h20 | Top Detection (W3) |
|--------|----------------|-----|-----|--------------------|
| brd_net52<-5 | 4/25%/-0.6 | 3/33%/+0.8 | — | 0/73 (0.0%) |
| brd_net52<-2 | 27/44%/+0.1 | 23/30%/-0.9 | 14/0%/-5.3 | 0/73 (0.0%) |
| brd_adv<-15 | 122/40%/-0.3 | 121/36%/-0.6 | 116/24%/-0.8 | 23/73 (31.5%) |
| brd_warn>0.65 | 3/33%/-2.1 | 3/0%/-5.9 | 3/0%/-9.5 | 0/73 (0.0%) |

## Integration Recommendations

### No signals are production-ready in this evaluation.

Root cause analysis:
- W1 COVID: only 278 trading days, short at-highs window before crash
- W2 Bear-2022: now available with backfill — check Robust-A/B counts above
- W3 Tariff-2025: ≥55 QQQ 2023-2026 days sampled, check fire rates

### Hypothesis-only signals (partial evidence):
- S1 dist≥6 — monitor, do not integrate without ≥ 2/3 windows
- S1b dist≥5 — monitor, do not integrate without ≥ 2/3 windows
- S2b uvol<0.47 — monitor, do not integrate without ≥ 2/3 windows
- S3b r10<-0.5% — monitor, do not integrate without ≥ 2/3 windows
- COMP≥2 hard — monitor, do not integrate without ≥ 2/3 windows
- COMP≥2 med — monitor, do not integrate without ≥ 2/3 windows

### Revalidation trigger:
Rerun after next bear episode (QQQ drawdown ≥ 15%) with fresh breadth history.
Target: N≥10 confirmed topping episodes across ≥3 regimes.

## Methodology Notes

- At-highs pre-condition: QQQ within 5% of 52W high
- Persistence filter: ≥2 of last 3 days
- Top definition: ≥8% QQQ drawdown in next 30 trading days
- Signal window (Method B): ≤15 trading days before top
- Minimum N for Method A cell: 5 fired events
_Generated: 2026-10-18T14:24:30.185833_