# FORESIGHT Topping v12 — Real-Time Distribution Classifier
**Date:** 2026-10-25
**Architecture:** Concurrent state classifier (NORMAL/WATCH/DIST), Method A valid

## Data Coverage
- Breadth history: 2024-06-26 to 2026-10-16 (N=578 days)
- T10Y2Y: 578 days forward-filled
- QQQ prices: 1887 days

## Classification Summary
| State | N days | % of sample |
|-------|--------|-------------|
| DIST (2) | 38 | 6.6% |
| WATCH (1) | 258 | 44.6% |
| NORMAL (0) | 282 | 48.8% |

## DIST Gate (AND logic)
- T10Y2Y ≤ 0.3 AND breadth_warn ≥ 0.5
- AND (up_vol_ratio_15d ≤ 0.47 OR pct_above_50dma ≤ 35.0)

## Forward Return Analysis

### DIST vs NORMAL
| Window | N(DIST) | N(NORM) | Mean DIST | Mean NORM | Diff | p-value | Cohen's d | Verdict |
|--------|---------|---------|-----------|-----------|------|---------|-----------|---------|
| fwd5d | 38 | 282 | +0.07% | +0.42% | -0.36pp | 0.5976 | -0.108 | ❌ |
| fwd10d | 38 | 282 | -0.58% | +0.86% | -1.44pp | 0.1528 | -0.3 | ❌ |
| fwd20d | 38 | 282 | -1.80% | +1.65% | -3.45pp | 0.0002 | -0.703 | ✅ SIG |

## Threshold Sweep (fwd10d, N≥5)
| Curve≤ | Warn≥ | N(DIST) | Mean DIST | Mean NORM | Diff | p-value |
|--------|-------|---------|-----------|-----------|------|---------|
| 0.3 | 0.5 | 38 | -0.58% | +0.84% | -1.43pp | 0.1565   |
| 0.35 | 0.5 | 56 | -0.51% | +0.88% | -1.40pp | 0.0806 ⚠️|
| 0.3 | 0.6 | 20 | -0.48% | +0.79% | -1.27pp | 0.4056   |
| 0.35 | 0.55 | 50 | -0.41% | +0.86% | -1.27pp | 0.1452 ⚠️|
| 0.3 | 0.55 | 32 | -0.44% | +0.82% | -1.26pp | 0.2764   |
| 0.35 | 0.45 | 61 | -0.36% | +0.88% | -1.24pp | 0.0968 ⚠️|
| 0.3 | 0.45 | 43 | -0.36% | +0.84% | -1.20pp | 0.1878   |
| 0.4 | 0.5 | 67 | -0.20% | +0.87% | -1.07pp | 0.1228 ⚠️|
| 0.4 | 0.55 | 60 | -0.18% | +0.86% | -1.04pp | 0.1656   |
| 0.4 | 0.45 | 72 | -0.09% | +0.87% | -0.96pp | 0.1437 ⚠️|
| 0.35 | 0.6 | 34 | +0.14% | +0.79% | -0.65pp | 0.4826   |
| 0.4 | 0.6 | 41 | +0.21% | +0.79% | -0.58pp | 0.465   |
| 0.25 | 0.6 | 13 | +0.75% | +0.75% | +0.00pp | 0.9739   |
| 0.25 | 0.5 | 25 | +0.91% | +0.74% | +0.16pp | 0.8938   |
| 0.25 | 0.45 | 29 | +1.06% | +0.73% | +0.33pp | 0.768   |
| 0.25 | 0.55 | 21 | +1.31% | +0.73% | +0.58pp | 0.683   |
| 0.2 | 0.45 | 17 | +3.91% | +0.65% | +3.26pp | 0.0201 ✅|
| 0.2 | 0.5 | 14 | +3.97% | +0.67% | +3.30pp | 0.0496 ✅|
| 0.2 | 0.6 | 8 | +4.30% | +0.70% | +3.60pp | 0.1777   |
| 0.2 | 0.55 | 12 | +4.54% | +0.67% | +3.88pp | 0.034 ✅|

## Sustained DIST Streaks (3+ consecutive days)
Total: 7 streaks

- 2024-08-02→2024-08-12 (6d): curve=-0.08 warn=0.64 fwd10d=+5.86%
- 2024-09-06→2024-09-10 (3d): curve=0.06 warn=0.63 fwd10d=+7.52%
- 2024-12-17→2024-12-20 (4d): curve=0.15 warn=0.53 fwd10d=-4.77%
- 2025-02-12→2025-02-14 (3d): curve=0.26 warn=0.58 fwd10d=-5.31%
- 2025-02-21→2025-03-05 (9d): curve=0.23 warn=0.65 fwd10d=-6.52%
- 2025-03-14→2025-03-24 (5d): curve=0.29 warn=0.54 fwd10d=-2.23%
- 2026-09-16→2026-09-23 (6d): curve=0.27 warn=0.62 fwd10d=+4.97%

## Methodology Note
**Why Method A is valid here (unlike v7-v11):**
- v7-v11 were LEADING indicators — they fired before tops, so during distribution
  QQQ was still rising → fwd return positive by construction → Method A invalid.
- v12 is a CONCURRENT classifier — it labels the current state. If DIST days
  show lower forward returns than NORMAL days, the classifier has discriminating
  power that can inform position sizing.
- This is the same principle as regime-conditional investing: 'when in distribution,
  expected return is lower, so size down.'

## Activation Criterion
- Pass: DIST mean_fwd10d significantly lower than NORMAL (diff < -1pp AND p < 0.10)
- If pass: size_modifier = 0.85 on DIST days (BoA review required first)
- This is independent of the predictive topping signal — concurrent sizing overlay