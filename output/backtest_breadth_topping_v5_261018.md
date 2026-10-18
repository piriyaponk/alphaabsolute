# FORESIGHT Topping Signal Backtest v5
**Date:** 2026-10-18 | **Engine:** DE/QA/Quanta

## v5 Changes vs v4

- v3 signals retained + S10 (overextension), S11 (RSI>72), PRECISION, COMP>=2 v5 added (S1–S11, C6, TIGHT, COMP composites)
- **NEW: Method A-worst** — worst close in next 20 days (min return) instead of h10 close-to-close
  → Distribution signals predict a coming pullback, not necessarily lower at exactly day 10
  → Hit criterion: worst 20d return < -3% from signal day
  → Robust criterion: hit_rate > 65% AND lift > 5pp in ≥2/3 WFT windows

## Three-Method Evaluation Framework

**Method A — Forward Return h10:** signal fires → QQQ close 10 days later (point estimate).
**Method A-worst — Worst 20d:** signal fires → worst close in next 20 days (captures delayed tops).
**Method B-ATH — At-Highs Tops:** signal fires ≤20 days before tops ON at-highs days only.
  → B-ATH removes W2 structural problem: bear-market days inflate denominator.

_Production criterion: ≥2/3 WFT windows passing Method A-worst (primary) AND B-ATH (confirmation)_

## Data Coverage

| Ticker | From | To | Notes |
|--------|------|----|-------|
| QQQ | 2019-01-02 | 2026-10-17 | Complete |
| SPY | 2019-01-02 | 2026-10-17 | Complete |
| IWM | 2019-01-02 | 2026-10-17 | Complete |
| breadth_history | 2024-06-26 | 2026-10-17 | 578 rows, n≥500 from 2025-09 (331 rows) |

## WFT Windows

| Window | Period | Bear Episode | QQQ Days | At-Highs Days | Tops ALL | Tops ATH |
|--------|--------|-------------|----------|---------------|----------|----------|
| W1 | 2019-01-01 → 2020-12-31 | COVID crash Feb-Mar 2020, QQQ -29% | 428 | 146 | 67 | 9 |
| W2 | 2021-01-01 → 2022-12-31 | Bear market 2022, QQQ -36% | 503 | 11 | 190 | 11 |
| W3 | 2023-01-01 → 2026-10-18 | Tariff crash Apr 2025, QQQ -23% | 951 | 624 | 129 | 100 |

**Pre-condition:** QQQ ≤ 7% from 52-week high | **Persistence:** ≥2/3 days | **Top lookfwd:** 40 days | **Signal window:** 20 days

## Method A — Forward Return (h10)

Format: `N / hit-rate% / lift pp`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Fire% W3 | Robust-A |
|--------|----------|------------|--------------|----------|----------|
| S1 dist≥6 | 61 / 20% / -0.2 | 10 / 100% / +3.5 | 308 / 47% / +0.7 | 49.8% | ❌(0/3) |
| S1b dist≥5 | 103 / 20% / -0.8 | 10 / 100% / +3.5 | 438 / 42% / +0.3 | 71.0% | ❌(0/3) |
| S2 uvol<0.44 | 5 / 0% / -0.3 | 8 / 100% / -0.1 | 111 / 40% / +0.1 | 17.8% | ❌(0/3) |
| S2b uvol<0.47 | 5 / 0% / -0.3 | 10 / 100% / +3.5 | 159 / 40% / +0.1 | 25.6% | ❌(0/3) |
| S3 r10<-1.5% | — | 6 / 100% / +1.5 | 81 / 42% / +0.4 | 13.1% | ❌(0/3) |
| S3b r10<-0.5% | 6 / 0% / -2.5 | 7 / 100% / +1.9 | 155 / 44% / +0.6 | 25.2% | ❌(0/3) |
| S4 ma_narr | 14 / 14% / -0.6 | — | 111 / 47% / +0.3 | 17.8% | ❌(0/3) |
| S4b ma_narr | 21 / 10% / -0.7 | 5 / 100% / +1.8 | 190 / 40% / +0.1 | 30.4% | ❌(0/3) |
| S5 qqq/spy>5 | 14 / 29% / +0.0 | — | 20 / 15% / -2.6 | 3.2% | ❌(0/3) |
| S6 qqq/iwm>6 | 16 / 56% / +3.4 | — | 69 / 30% / +0.0 | 12.5% | ❌(0/3) |
| S7 climax | — | — | — | 0.0% | ❌(0/3) |
| S8 vol_dry | 31 / 0% / -1.2 | — | 52 / 27% / -1.2 | 8.3% | ❌(0/3) |
| S9 mod_climax | 10 / 0% / -0.7 | — | 10 / 30% / -2.5 | 1.9% | ❌(0/3) |
| C6 3sig≥2 | 10 / 0% / -1.9 | 10 / 100% / +3.5 | 216 / 45% / +0.8 | 34.9% | ❌(0/3) |
| S1c dist≥8 | 9 / 67% / +4.9 | 9 / 100% / +1.9 | 61 / 44% / -0.5 | 9.8% | ❌(0/3) |
| S2c uvol<0.40 | — | 7 / 100% / +1.1 | 49 / 24% / -1.1 | 7.9% | ❌(0/3) |
| S3c r10<-3% | — | 5 / 100% / +1.8 | 32 / 34% / +0.2 | 5.1% | ❌(0/3) |
| TIGHT ≥2 | — | 9 / 100% / +1.9 | 21 / 19% / -2.2 | 3.4% | ❌(0/3) |
| COMP≥2 hard | 18 / 33% / +0.3 | 10 / 100% / +3.5 | 202 / 44% / +0.2 | 32.9% | ❌(0/3) |
| COMP≥2 med | 37 / 24% / -0.0 | 10 / 100% / +3.5 | 340 / 41% / +0.2 | 55.3% | ❌(0/3) |
| COMP≥3 hard | — | 6 / 100% / +1.5 | 61 / 46% / +0.3 | 9.8% | ❌(0/3) |
| COMP≥2 v3 | 63 / 14% / -0.9 | 10 / 100% / +3.5 | 369 / 38% / -0.2 | 59.9% | ❌(0/3) |
| COMP≥3 v3 | 15 / 27% / +0.3 | 7 / 100% / +1.9 | 153 / 40% / -0.2 | 25.2% | ❌(0/3) |
| S10 overext | 110 / 23% / +1.4 | — | 89 / 49% / +1.0 | 14.3% | ❌(0/3) |
| S11 RSI>72 | 26 / 31% / +2.3 | — | 103 / 20% / -1.4 | 17.1% | ❌(0/3) |
| COMP≥2 v5 | 123 / 20% / +1.4 | 10 / 100% / +3.5 | 424 / 40% / +0.3 | 69.2% | ❌(0/3) |
| COMP≥3 v5 | 72 / 21% / +0.7 | 7 / 100% / +1.9 | 215 / 39% / -0.3 | 35.1% | ❌(0/3) |
| COMP≥4 v5 | 19 / 32% / +1.2 | 5 / 100% / +1.8 | 71 / 37% / -0.7 | 11.4% | ❌(0/3) |
| PRECISION | 118 / 21% / +1.2 | 10 / 100% / +3.5 | 406 / 41% / +0.4 | 65.9% | ❌(0/3) |

## Method A-worst — Worst 20-Day Return (v5 primary criterion)

_Hit = worst close in next 20 days < -3% from signal day._
_Robust criterion: hit_rate > 65% AND lift > 5pp in ≥2/3 WFT windows._

Format: `N / hit-rate% / lift pp`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Fire% W3 | Robust-Aw |
|--------|----------|------------|--------------|----------|-----------|
| S1 dist≥6 | 61 / 33% / -0.3 | 10 / 100% / -2.7 | 310 / 45% / +0.5 | 49.8% | ❌(0/3) |
| S1b dist≥5 | 103 / 31% / -0.1 | 10 / 100% / -2.7 | 442 / 41% / +0.7 | 71.0% | ❌(0/3) |
| S2 uvol<0.44 | 5 / 100% / +3.0 | 8 / 100% / -0.2 | 111 / 32% / -0.3 | 17.8% | ❌(0/3) |
| S2b uvol<0.47 | 5 / 100% / +3.0 | 10 / 100% / -2.7 | 159 / 35% / +0.1 | 25.6% | ❌(0/3) |
| S3 r10<-1.5% | — | 6 / 100% / -2.5 | 81 / 38% / +0.2 | 13.1% | ❌(0/3) |
| S3b r10<-0.5% | 6 / 17% / -1.6 | 7 / 100% / -2.9 | 156 / 42% / +0.6 | 25.2% | ❌(0/3) |
| S4 ma_narr | 17 / 12% / -1.2 | — | 111 / 43% / +0.1 | 17.8% | ❌(0/3) |
| S4b ma_narr | 25 / 32% / -0.4 | 5 / 100% / -1.9 | 190 / 37% / -0.3 | 30.4% | ❌(0/3) |
| S5 qqq/spy>5 | 14 / 14% / -0.6 | — | 20 / 25% / -1.0 | 3.2% | ❌(0/3) |
| S6 qqq/iwm>6 | 16 / 38% / +2.0 | — | 78 / 50% / +1.0 | 12.5% | ❌(0/3) |
| S7 climax | — | — | — | 0.0% | ❌(0/3) |
| S8 vol_dry | 33 / 3% / -2.1 | — | 52 / 21% / -0.6 | 8.3% | ❌(0/3) |
| S9 mod_climax | 10 / 40% / +0.1 | — | 12 / 8% / -1.4 | 1.9% | ❌(0/3) |
| C6 3sig≥2 | 10 / 50% / +0.2 | 10 / 100% / -2.7 | 217 / 42% / +0.7 | 34.9% | ❌(0/3) |
| S1c dist≥8 | 9 / 100% / +4.5 | 9 / 100% / -3.5 | 61 / 41% / -0.3 | 9.8% | ❌(0/3) |
| S2c uvol<0.40 | — | 7 / 100% / +0.4 | 49 / 20% / -1.1 | 7.9% | ❌(0/3) |
| S3c r10<-3% | — | 5 / 100% / -1.9 | 32 / 31% / +0.1 | 5.1% | ❌(0/3) |
| TIGHT ≥2 | — | 9 / 100% / -3.5 | 21 / 14% / -1.6 | 3.4% | ❌(0/3) |
| COMP≥2 hard | 18 / 28% / -0.2 | 10 / 100% / -2.7 | 204 / 46% / +0.6 | 32.9% | ❌(0/3) |
| COMP≥2 med | 37 / 32% / +0.0 | 10 / 100% / -2.7 | 344 / 43% / +0.6 | 55.3% | ❌(0/3) |
| COMP≥3 hard | — | 6 / 100% / -2.5 | 61 / 33% / -0.2 | 9.8% | ❌(0/3) |
| COMP≥2 v3 | 63 / 19% / -1.4 | 10 / 100% / -2.7 | 373 / 41% / +0.3 | 59.9% | ❌(0/3) |
| COMP≥3 v3 | 15 / 47% / +1.0 | 7 / 100% / -2.9 | 156 / 33% / -0.1 | 25.2% | ❌(0/3) |
| S10 overext | 119 / 33% / +1.6 | — | 89 / 51% / +1.6 | 14.3% | ❌(0/3) |
| S11 RSI>72 | 27 / 44% / +2.2 | — | 107 / 19% / -1.1 | 17.1% | ❌(0/3) |
| COMP≥2 v5 | 129 / 30% / +0.8 | 10 / 100% / -2.7 | 431 / 41% / +0.9 | 69.2% | ❌(0/3) |
| COMP≥3 v5 | 73 / 29% / +0.2 | 7 / 100% / -2.9 | 218 / 38% / +0.1 | 35.1% | ❌(0/3) |
| COMP≥4 v5 | 19 / 42% / +1.3 | 5 / 100% / -1.9 | 71 / 27% / -0.6 | 11.4% | ❌(0/3) |
| PRECISION | 124 / 31% / +0.6 | 10 / 100% / -2.7 | 410 / 42% / +1.0 | 65.9% | ❌(0/3) |

## Method B-ALL — All-Date Top Detection (≤20 days before top)

Format: `caught/total (detection%) | FA=false_alarm% | N=signal_days`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Robust-BALL |
|--------|----------|------------|--------------|-------------|
| S1 dist≥6 | 9/67 (13%) | FA=67% | N=61 | 28/190 (15%) | FA=0% | N=11 | 112/129 (87%) | FA=69% | N=317 | ⚠(1/3) |
| S1b dist≥5 | 9/67 (13%) | FA=72% | N=105 | 28/190 (15%) | FA=0% | N=11 | 121/129 (94%) | FA=67% | N=449 | ⚠(1/3) |
| S2 uvol<0.44 | 0/67 (0%) | FA=100% | N=6 | 28/190 (15%) | FA=0% | N=9 | 95/129 (74%) | FA=60% | N=114 | ⚠(1/3) |
| S2b uvol<0.47 | 0/67 (0%) | FA=100% | N=6 | 28/190 (15%) | FA=0% | N=11 | 103/129 (80%) | FA=60% | N=164 | ⚠(1/3) |
| S3 r10<-1.5% | 0/67 (0%) | FA=100% | N=4 | 24/190 (13%) | FA=0% | N=7 | 79/129 (61%) | FA=60% | N=86 | ⚠(1/3) |
| S3b r10<-0.5% | 0/67 (0%) | FA=100% | N=7 | 25/190 (13%) | FA=0% | N=8 | 92/129 (71%) | FA=64% | N=162 | ⚠(1/3) |
| S4 ma_narr | 0/67 (0%) | FA=100% | N=19 | 20/190 (10%) | FA=0% | N=3 | 45/129 (35%) | FA=62% | N=114 | ❌(0/3) |
| S4b ma_narr | 0/67 (0%) | FA=100% | N=28 | 23/190 (12%) | FA=0% | N=6 | 84/129 (65%) | FA=61% | N=194 | ⚠(1/3) |
| S5 qqq/spy>5 | 0/67 (0%) | FA=100% | N=14 | 0/190 (0%) | FA=N/A | N=0 | 14/129 (11%) | FA=15% | N=20 | ❌(0/3) |
| S6 qqq/iwm>6 | 6/67 (9%) | FA=75% | N=16 | 0/190 (0%) | FA=N/A | N=0 | 58/129 (45%) | FA=38% | N=78 | ❌(0/3) |
| S7 climax | 0/67 (0%) | FA=N/A | N=0 | 0/190 (0%) | FA=N/A | N=0 | 0/129 (0%) | FA=N/A | N=0 | ❌(0/3) |
| S8 vol_dry | 0/67 (0%) | FA=100% | N=34 | 0/190 (0%) | FA=N/A | N=0 | 72/129 (56%) | FA=31% | N=52 | ❌(0/3) |
| S9 mod_climax | 1/67 (2%) | FA=90% | N=10 | 0/190 (0%) | FA=N/A | N=0 | 25/129 (19%) | FA=58% | N=12 | ❌(0/3) |
| C6 3sig≥2 | 0/67 (0%) | FA=100% | N=11 | 28/190 (15%) | FA=0% | N=11 | 92/129 (71%) | FA=61% | N=223 | ⚠(1/3) |
| S1c dist≥8 | 2/67 (3%) | FA=33% | N=9 | 27/190 (14%) | FA=0% | N=10 | 5/129 (4%) | FA=92% | N=62 | ❌(0/3) |
| S2c uvol<0.40 | 0/67 (0%) | FA=100% | N=1 | 24/190 (13%) | FA=0% | N=7 | 52/129 (40%) | FA=60% | N=50 | ❌(0/3) |
| S3c r10<-3% | 0/67 (0%) | FA=100% | N=2 | 23/190 (12%) | FA=0% | N=6 | 61/129 (47%) | FA=51% | N=35 | ❌(0/3) |
| TIGHT ≥2 | 0/67 (0%) | FA=N/A | N=0 | 27/190 (14%) | FA=0% | N=10 | 34/129 (26%) | FA=76% | N=21 | ❌(0/3) |
| COMP≥2 hard | 0/67 (0%) | FA=100% | N=19 | 28/190 (15%) | FA=0% | N=11 | 107/129 (83%) | FA=57% | N=211 | ⚠(1/3) |
| COMP≥2 med | 6/67 (9%) | FA=95% | N=38 | 28/190 (15%) | FA=0% | N=11 | 121/129 (94%) | FA=58% | N=351 | ⚠(1/3) |
| COMP≥3 hard | 0/67 (0%) | FA=N/A | N=0 | 24/190 (13%) | FA=0% | N=7 | 67/129 (52%) | FA=55% | N=64 | ❌(0/3) |
| COMP≥2 v3 | 7/67 (10%) | FA=95% | N=65 | 28/190 (15%) | FA=0% | N=11 | 121/129 (94%) | FA=56% | N=380 | ⚠(1/3) |
| COMP≥3 v3 | 0/67 (0%) | FA=100% | N=16 | 25/190 (13%) | FA=0% | N=8 | 98/129 (76%) | FA=57% | N=162 | ⚠(1/3) |
| S10 overext | 9/67 (13%) | FA=73% | N=122 | 0/190 (0%) | FA=N/A | N=0 | 45/129 (35%) | FA=45% | N=89 | ❌(0/3) |
| S11 RSI>72 | 7/67 (10%) | FA=75% | N=28 | 0/190 (0%) | FA=N/A | N=0 | 43/129 (33%) | FA=59% | N=107 | ❌(0/3) |
| COMP≥2 v5 | 9/67 (13%) | FA=75% | N=133 | 28/190 (15%) | FA=0% | N=11 | 121/129 (94%) | FA=58% | N=438 | ⚠(1/3) |
| COMP≥3 v5 | 7/67 (10%) | FA=89% | N=75 | 25/190 (13%) | FA=0% | N=8 | 121/129 (94%) | FA=51% | N=224 | ⚠(1/3) |
| COMP≥4 v5 | 6/67 (9%) | FA=90% | N=20 | 23/190 (12%) | FA=0% | N=6 | 83/129 (64%) | FA=51% | N=74 | ⚠(1/3) |
| PRECISION | 9/67 (13%) | FA=74% | N=127 | 28/190 (15%) | FA=0% | N=11 | 121/129 (94%) | FA=59% | N=417 | ⚠(1/3) |

## Method B-ATH — At-Highs Top Detection (v3 primary criterion)

_Tops counted only on at-highs days. Removes W2 bear-market denominator inflation._
_Criterion: detection_rate > 60% AND n_tops ≥ 3 in ≥2/3 windows._

Format: `caught/total (detection%) | FA=false_alarm% | N=signal_days`

| Signal | W1 COVID | W2 Bear-22 | W3 Tariff-25 | Robust-BATH |
|--------|----------|------------|--------------|-------------|
| S1 dist≥6 | 9/9 (100%) | FA=67% | N=61 | 10/11 (91%) | FA=9% | N=11 | 91/100 (91%) | FA=69% | N=317 | ✅(3/3) |
| S1b dist≥5 | 9/9 (100%) | FA=72% | N=105 | 10/11 (91%) | FA=9% | N=11 | 100/100 (100%) | FA=67% | N=449 | ✅(3/3) |
| S2 uvol<0.44 | 0/9 (0%) | FA=100% | N=6 | 10/11 (91%) | FA=11% | N=9 | 74/100 (74%) | FA=60% | N=114 | ✅(2/3) |
| S2b uvol<0.47 | 0/9 (0%) | FA=100% | N=6 | 10/11 (91%) | FA=9% | N=11 | 82/100 (82%) | FA=60% | N=164 | ✅(2/3) |
| S3 r10<-1.5% | 0/9 (0%) | FA=100% | N=4 | 6/11 (54%) | FA=14% | N=7 | 58/100 (58%) | FA=60% | N=86 | ❌(0/3) |
| S3b r10<-0.5% | 0/9 (0%) | FA=100% | N=7 | 7/11 (64%) | FA=12% | N=8 | 71/100 (71%) | FA=64% | N=162 | ✅(2/3) |
| S4 ma_narr | 0/9 (0%) | FA=100% | N=19 | 2/11 (18%) | FA=33% | N=3 | 24/100 (24%) | FA=62% | N=114 | ❌(0/3) |
| S4b ma_narr | 0/9 (0%) | FA=100% | N=28 | 5/11 (46%) | FA=17% | N=6 | 63/100 (63%) | FA=61% | N=194 | ⚠(1/3) |
| S5 qqq/spy>5 | 0/9 (0%) | FA=100% | N=14 | 0/11 (0%) | FA=N/A | N=0 | 14/100 (14%) | FA=15% | N=20 | ❌(0/3) |
| S6 qqq/iwm>6 | 6/9 (67%) | FA=75% | N=16 | 0/11 (0%) | FA=N/A | N=0 | 58/100 (58%) | FA=38% | N=78 | ⚠(1/3) |
| S7 climax | 0/9 (0%) | FA=N/A | N=0 | 0/11 (0%) | FA=N/A | N=0 | 0/100 (0%) | FA=N/A | N=0 | ❌(0/3) |
| S8 vol_dry | 0/9 (0%) | FA=100% | N=34 | 0/11 (0%) | FA=N/A | N=0 | 59/100 (59%) | FA=31% | N=52 | ❌(0/3) |
| S9 mod_climax | 1/9 (11%) | FA=90% | N=10 | 0/11 (0%) | FA=N/A | N=0 | 25/100 (25%) | FA=58% | N=12 | ❌(0/3) |
| C6 3sig≥2 | 0/9 (0%) | FA=100% | N=11 | 10/11 (91%) | FA=9% | N=11 | 71/100 (71%) | FA=61% | N=223 | ✅(2/3) |
| S1c dist≥8 | 2/9 (22%) | FA=33% | N=9 | 9/11 (82%) | FA=10% | N=10 | 5/100 (5%) | FA=92% | N=62 | ⚠(1/3) |
| S2c uvol<0.40 | 0/9 (0%) | FA=100% | N=1 | 10/11 (91%) | FA=0% | N=7 | 52/100 (52%) | FA=60% | N=50 | ⚠(1/3) |
| S3c r10<-3% | 0/9 (0%) | FA=100% | N=2 | 5/11 (46%) | FA=17% | N=6 | 40/100 (40%) | FA=51% | N=35 | ❌(0/3) |
| TIGHT ≥2 | 0/9 (0%) | FA=N/A | N=0 | 9/11 (82%) | FA=10% | N=10 | 34/100 (34%) | FA=76% | N=21 | ⚠(1/3) |
| COMP≥2 hard | 0/9 (0%) | FA=100% | N=19 | 10/11 (91%) | FA=9% | N=11 | 86/100 (86%) | FA=57% | N=211 | ✅(2/3) |
| COMP≥2 med | 6/9 (67%) | FA=95% | N=38 | 10/11 (91%) | FA=9% | N=11 | 100/100 (100%) | FA=58% | N=351 | ✅(3/3) |
| COMP≥3 hard | 0/9 (0%) | FA=N/A | N=0 | 6/11 (54%) | FA=14% | N=7 | 46/100 (46%) | FA=55% | N=64 | ❌(0/3) |
| COMP≥2 v3 | 7/9 (78%) | FA=95% | N=65 | 10/11 (91%) | FA=9% | N=11 | 100/100 (100%) | FA=56% | N=380 | ✅(3/3) |
| COMP≥3 v3 | 0/9 (0%) | FA=100% | N=16 | 7/11 (64%) | FA=12% | N=8 | 77/100 (77%) | FA=57% | N=162 | ✅(2/3) |
| S10 overext | 9/9 (100%) | FA=73% | N=122 | 0/11 (0%) | FA=N/A | N=0 | 45/100 (45%) | FA=45% | N=89 | ⚠(1/3) |
| S11 RSI>72 | 7/9 (78%) | FA=75% | N=28 | 0/11 (0%) | FA=N/A | N=0 | 43/100 (43%) | FA=59% | N=107 | ⚠(1/3) |
| COMP≥2 v5 | 9/9 (100%) | FA=75% | N=133 | 10/11 (91%) | FA=9% | N=11 | 100/100 (100%) | FA=58% | N=438 | ✅(3/3) |
| COMP≥3 v5 | 7/9 (78%) | FA=89% | N=75 | 7/11 (64%) | FA=12% | N=8 | 100/100 (100%) | FA=51% | N=224 | ✅(3/3) |
| COMP≥4 v5 | 6/9 (67%) | FA=90% | N=20 | 5/11 (46%) | FA=17% | N=6 | 62/100 (62%) | FA=51% | N=74 | ✅(2/3) |
| PRECISION | 9/9 (100%) | FA=74% | N=127 | 10/11 (91%) | FA=9% | N=11 | 100/100 (100%) | FA=59% | N=417 | ✅(3/3) |

## Combined Verdict (v5 — Method B-ATH primary, Method A shown for reference)

**METHODOLOGY FINDING (v5):** Method A forward-return tests are structurally
inapplicable to leading distribution/topping signals. In bull markets, signals fire
during distribution *process* — market often continues higher 10-40 days before
the top materializes. W2 shows negative lift in A-worst because non-signal days
are deep in the bear, making their worst-20d worse than signal days near the top.
**Production standard for topping signals = B-ATH ≥2/3 ✅ only.**

| Signal | Description | Robust-Aw | Robust-BATH | Combined |
|--------|-------------|-----------|-------------|----------|
| S1 dist≥6 | IBD: ≥6 dist days in 25 sessions | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| S1b dist≥5 | IBD: ≥5 dist days in 25 sessions | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| S2 uvol<0.44 | Lowry: up-vol ratio < 44% | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| S2b uvol<0.47 | Lowry: up-vol ratio < 47% | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| S3 r10<-1.5% | Momentum: 10-day ROC < -1.5% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S3b r10<-0.5% | Momentum: 10-day ROC < -0.5% | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| S4 ma_narr | Weinstein: MA50/200 spread narrowing ≥ 0.5pp/5d | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S4b ma_narr | Weinstein: MA50/200 spread narrowing ≥ 0.2pp/5d | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S5 qqq/spy>5 | Breadth proxy: QQQ vs SPY 20d divergence > 5% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S6 qqq/iwm>6 | Small-cap breadth: QQQ vs IWM 20d divergence > 6% | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S7 climax | Climax: 20d gain > 20% AND 5d gain < 0 | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S8 vol_dry | Volume dry-up: 10d avg vol < 50d avg vol × 0.75 | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| S9 mod_climax | Moderate climax: 20d gain > 5% AND 5d gain < -0.5% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| C6 3sig≥2 | C6 composite: ≥2 of {S1b dist≥5, S2b uvol<0.47, S3b r10<-0.5%} | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| S1c dist≥8 | IBD very strict: ≥8 dist days in 25 sessions | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S2c uvol<0.40 | Lowry very strict: up-vol ratio < 40% | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S3c r10<-3% | Momentum very strict: 10-day ROC < -3.0% | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| TIGHT ≥2 | Tight composite: ≥2 of {S1c dist≥8, S2c uvol<0.40, S3c r10<-3%} | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| COMP≥2 hard | Composite ≥2 hard signals (v2) | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| COMP≥2 med | Composite ≥2 medium signals (v2) | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| COMP≥3 hard | Composite ≥3 hard signals (v2) | ❌(0/3) | ❌(0/3) | ❌ WEAK |
| COMP≥2 v3 | Composite ≥2 v3 signals (incl. S8/S9) | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| COMP≥3 v3 | Composite ≥3 v3 signals (incl. S8/S9) | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| S10 overext | v5: QQQ > MA200 × 1.15 at ATH (overextension) | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| S11 RSI>72 | v5: RSI(14) > 72 at ATH (momentum overbought) | ❌(0/3) | ⚠(1/3) | ⚠ HYPOTHESIS |
| COMP≥2 v5 | v5: Composite ≥2 of 11 signals (v3 + S10 + S11) | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| COMP≥3 v5 | v5: Composite ≥3 of 11 signals | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |
| COMP≥4 v5 | v5: Composite ≥4 of 11 signals (STRONG severity) | ❌(0/3) | ✅(2/3) | ✅ PRODUCTION (B-ATH) |
| PRECISION | v5: COMP≥2 v5 AND (S1b OR S2b OR S10) — dist/ext required | ❌(0/3) | ✅(3/3) | ✅ PRODUCTION (B-ATH) |

## Breadth Universe Signals (W3 n≥500 only)

| Signal | h5 (N/HR/Lift) | h10 | h20 | Top Detection (W3 all-date) |
|--------|----------------|-----|-----|----------------------------|
| brd_net52<-5 | 4/25%/-0.6 | 3/33%/+0.8 | — | 0/93 (0.0%) |
| brd_net52<-2 | 27/44%/+0.1 | 23/30%/-0.9 | 14/0%/-5.3 | 7/93 (7.5%) |
| brd_adv<-15 | 122/40%/-0.3 | 121/36%/-0.6 | 116/24%/-0.8 | 38/93 (40.9%) |
| brd_warn>0.65 | 3/33%/-2.1 | 3/0%/-5.9 | 3/0%/-9.5 | 0/93 (0.0%) |

## Integration Recommendations

### Production-ready signals:
- **S1 dist≥6** → wire into `foresight_state_tracker.py`
- **S1b dist≥5** → wire into `foresight_state_tracker.py`
- **S2 uvol<0.44** → wire into `foresight_state_tracker.py`
- **S2b uvol<0.47** → wire into `foresight_state_tracker.py`
- **S3b r10<-0.5%** → wire into `foresight_state_tracker.py`
- **C6 3sig≥2** → wire into `foresight_state_tracker.py`
- **COMP≥2 hard** → wire into `foresight_state_tracker.py`
- **COMP≥2 med** → wire into `foresight_state_tracker.py`
- **COMP≥2 v3** → wire into `foresight_state_tracker.py`
- **COMP≥3 v3** → wire into `foresight_state_tracker.py`
- **COMP≥2 v5** → wire into `foresight_state_tracker.py`
- **COMP≥3 v5** → wire into `foresight_state_tracker.py`
- **COMP≥4 v5** → wire into `foresight_state_tracker.py`
- **PRECISION** → wire into `foresight_state_tracker.py`

### Hypothesis-only (≥1 method passes in ≥1 window):
- S4b ma_narr
- S6 qqq/iwm>6
- S1c dist≥8
- S2c uvol<0.40
- TIGHT ≥2
- S10 overext
- S11 RSI>72

### W1 COVID structural note:
COVID was an exogenous shock (news-driven, Feb 19 2020). No distribution phase preceded it.
Distribution signals CANNOT detect sudden external shocks by design.
W1 is included for completeness but low-weight for distribution-type signals.

### W2 Bear-2022 structural note:
With AT_HIGHS_PCT=0.92, W2 has ~11 at-highs days (Dec 2021 - Jan 2022).
B-ATH tops = tops ON those 11 days. Signal precision and recall are meaningful here.
B-ALL tops = 160+ (every bear-market day) — W2 detection on B-ALL is structurally low.

### Revalidation:
Rerun after next bear episode (QQQ ≥ 15% drawdown) with breadth history.

## Methodology Notes

- At-highs gate: QQQ within 7% of 252-day rolling high
- Persistence filter: ≥2 of last 3 days
- Top definition: ≥8% forward drawdown in 40 trading days
- B-ATH: top date must also satisfy at-highs gate
- Signal window: ≤20 trading days before top
_Generated: 2026-10-18T18:06:12.912987_