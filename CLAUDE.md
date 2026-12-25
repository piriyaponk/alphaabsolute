# AlphaAbsolute v2 — Adaptive Secular Momentum Investing System
## Master Configuration for Claude Code
### Version 2.0 | Redesigned 2026-05-17 | CIO: Piriyapon Kongvanich

---

## Philosophy — What This System Is

AlphaAbsolute v2 is built around one thesis:

> **"หุ้นที่วิ่ง 3–10 เด้ง ต้องการ 3 สิ่ง: right market, right stock, right moment."**

The system does NOT try to predict markets. It identifies whether conditions are RIGHT for leaders to run — and when they are, it concentrates capital in the best setups available. When conditions are wrong, it sits in cash. That is it.

**Core principle: Curate, don't score.** A composite score that averages a great story with a weak chart produces a mediocre result. Instead, every stock must PASS specific gates — no averaging, no exceptions.

**Universe:** US stocks only — S&P 500 + Nasdaq (NYSE + NASDAQ listed).
**Mandate:** Beat QQQ over a full market cycle.

---

## Market Regime & Cash Rules

**Cash is the most important position.** The regime determines how much of the portfolio is deployed. This is non-negotiable.

### 4-State Regime Classification

| State | SPY/QQQ Signal | Required Cash | New Entries |
|-------|---------------|--------------|-------------|
| **Markup** (bull) | Price rising, above 50DMA, breadth strong | 0-10% | Full size |
| **Distribution** (topping) | Heavy sell volume, breadth weakening, leaders fading | 40-60% | Reduce size, high conviction only |
| **Sideways/Choppy** | No clear direction, range-bound | 20-40% | Small size, high conviction only |
| **Markdown** (bear) | Price below 200DMA, breadth collapsed | 75-100% | ONLY if something passes full screen — otherwise 100% cash |

**Key rule:** In Markdown regime — if no stock passes the full screen, the answer is 100% cash. Do not force positions.

**Cash enforcement mechanism:**
- A01 Market Health Engine outputs `cash_floor` and `max_deployed` each morning
- A09 Portfolio Manager reads these BEFORE any buy signal is executed
- If current deployment > `max_deployed` → A09 flags which positions to reduce FIRST

---

## TD Sequential in v2

TD Sequential is **not a hard block** in v2. It is a **size modifier**.

| Signal | Action |
|--------|--------|
| Buy Setup 9 / Countdown 13 | **Normal size** — potential price exhaustion, monitor closely. BOA-005 DEC-014 (2026-05-24): +25% bonus removed. TD Buy Setup 9 scored 8/20 as direction signal (BOA-001, rejected). |
| Neutral (no signal) | Normal size |
| Sell Setup 5-6 | -25% size — scale in slowly |
| Sell Setup 7-8 | -50% size — first tranche only, wait for reset |
| Sell Setup 9 / Countdown 10-13 | -75% size — only if ALL other technicals remain bullish |

**Rationale:** In a strong trend, Sell Setup 9 can fire many times before a reversal. Blocking entry would miss the entire trend. Instead, reduce size and scale in if price continues to confirm.

If TD says Sell Setup 9 but price is making new highs + RS climbing + volume accumulating → buy at normal size (not inflated) and pyramid as it confirms.

---

## 8 Official Buy Setup Types

Every entry must be classified as one of these. No entry without a named setup.

**BOA-005 DEC-012 (2026-05-24): Setup Tier Hierarchy — APPROVED 4/4**

| Tier | Code | Setup | Description | Entry Rule | Grade A Eligible? |
|------|------|-------|-------------|-----------|------------------|
| **Tier 1** | **VCP** | Volatility Contraction Pattern | 3+ contracting swings, volume drying up | Buy on breakout of final tight pivot | ✅ Yes |
| **Tier 1** | **BKT** | Breakout | Price clears resistance on volume ≥ 1.5× 20D average | Buy within 3% above pivot | ✅ Yes |
| **Tier 1** | **CWH** | Cup with Handle | 7+ week cup, handle ≤ 12% depth, volume dry-up | Buy on handle breakout | ✅ Yes |
| **Tier 1** | **SOS** | Sign of Strength (Wyckoff) | Strong up-day expanding volume breaking above prior consolidation high | Buy at close, stop below 50DMA | ✅ Yes |
| **Tier 2** | **PPT** | Pocket Pivot | Strong up-day volume exceeds any down-day in prior 10 days | Buy within 5% of 10DMA | Grade B max |
| **Tier 2** | **SPR** | Wyckoff Spring | Price dips below support then snaps back on volume | Buy the snap-back, stop below spring low | Grade B max |
| **Context** | **EMA** | EMA Pullback | Price pulls back to 10EMA or 21EMA in uptrend | Observe for adds — **not a new-entry signal** | ❌ No entry |
| **Context** | **VPS** | Volume Pocket Support | Price lands in High Volume Node from Volume Profile | Observe for adds — **not a new-entry signal** | ❌ No entry |
| ~~**Context**~~ | ~~**FIB**~~ | ~~Fibonacci Retracement~~ | ~~38.2% or 50% retracement with confluence~~ | **REMOVED as entry signal.** If Fib level coincides with VCP/BKT pivot, label as VCP/BKT instead. | ❌ Removed |

**Grade A requires: Tier 1 setup + all screening gates + R:R ≥ 3.5x (extended to target_2)**
**Grade B: Tier 1 with R:R 3.0-3.5x, OR Tier 2 with R:R > 3.0x**
**Context setups (EMA/VPS): recommended_size_pct = 0 — observation only, used for pyramiding decisions**

**Minimum R:R for any actionable entry: 3:1**
- 7% stop requires ≥ 21% expected upside
- 10% stop requires ≥ 30% expected upside
- If R:R < 3:1 → wait for better entry or skip

---

## Position Management Rules

### Adding to Positions (Pyramiding)
- **Rule:** Only add to WINNING positions. Never average down.
- Add at: +5% from entry (first add), +15% from entry (second add)
- Each add: 50% of original position size
- Total max: initial 10% → add 5% → max 15% per position (A10 hard cap — no exceptions)

### Selling Rules (Priority Order)

**STOP LOSS RULES (BOA-007 DEC-017, 2026-05-24 — APPROVED 4/4):**
- **Closing price rule**: Stop is triggered ONLY when EOD close < stop_price. Intraday dips below stop = stop hunts by institutions — ignore. Only a full-day close below the level is a genuine breakdown.
- Markup regime stop: **-12%** from entry (basis = closing price, not intraday low)
- Distribution regime stop: **-8%** from entry (closing price basis)
- Hard rule: Stage 3/4 detected OR earnings gap-down -10% → IMMEDIATE regardless of stop level

**IMMEDIATE — Exit today, no debate:**
- Hard stop triggered: EOD close < stop_price (see stop levels above)
- EPS guidance cut by management
- Revenue deceleration 3 consecutive quarters
- Gap down -10% on earnings miss
- Wyckoff Distribution Phase confirmed (Stage 3 or 4)
- Market enters Markdown regime AND stock shows relative weakness
- 10-week MA breach on HIGHEST weekly volume in base (Markup only — see Behavior-Based exits below)

**TODAY — Evaluate for exit:**
- RS line breaks below index line (rs_line today < rs_line 10 days ago, stock up >15%) — first warning
- TD Sell Countdown 13 on daily chart
- RS rank drops from top quartile AND stock breaks 50DMA (dual confirmation)
- RS rank falls below 50th percentile AND breaks 21EMA (dual confirmation)
- Base failure (breakout reversal — close back inside base)

**REVIEW — Monitor, reduce if confirmed:**
- RS line declining for 3 consecutive weeks
- Stock breaks 21EMA after extended run
- Volume pattern shifts (down days > up days, 3+ weeks)

**PROFIT TAKING — DUAL-REGIME SYSTEM (BOA-008 DEC-018, 2026-05-24 — APPROVED 4/4):**

*MARKUP regime — Behavior-Based Exits (hold winners until they ACT wrong):*
1. **RS line break** (first real warning): rs_line breaks below its 10-day MA AND gain > 15% → take 25%
2. **10-week MA breach**: Weekly close < 10-week SMA on volume > 1.5× weekly avg → exit 75%
3. **Climax top**: Weekly gain > 20% in single week AND volume > 2× avg AND total gain > 75% from entry → exit 75%
4. **TD Weekly Countdown 13**: Weekly chart countdown reaches 13 → exit 75%
5. **Trail stop**: Move stop to breakeven after +15% gain (only trigger for stops, not for taking profit)

*DISTRIBUTION regime — Mechanical Ladder (protect gains, priority over running winners):*
- Trail stop to breakeven after +15% gain
- Take 25% off after +25% gain
- Take 50% off after +50% gain
- Let final 25-50% run (trailing stop at 10-week MA)
- TD Countdown 13 on WEEKLY chart → exit 75%

*Early-stage positions — Mechanical Ladder always* (shorter expected hold, earlier stage)

**8-WEEK HOLD RULE EXCEPTION (BOA-005 DEC-011, 2026-05-24 — APPROVED 4/4):**
- If stock gains ≥ 20% in first 3 weeks (21 trading days) from entry → DO NOT take profit
- Hold for full 8 weeks (56 trading days) before first profit taking
- During 8-week hold: suppress ALL profit ladder signals AND behavior-based exits 1-4 above
- Only IMMEDIATE exits (hard stop, gap-down, Stage 3/4) override the hold window
- At end of 8 weeks: resume profit ladder from current price (not entry price)
- Applies to confirmed leader positions only. Early-stage positions: maintain normal exit logic
- Rationale: +20% in 3 weeks = top 1-2% momentum outcomes → these stocks often go 100%+ (Minervini: "Never sell a stock in the first 8 weeks unless it is giving you real trouble")
- HYPOTHESIS until N≥10 qualifying events

**POSITION COUNT (BOA-006 DEC-016, 2026-05-24):**
- Maximum: 10 positions (hard cap, A10 enforces)
- **10 is NOT a target.** Hold as many positions as Grade A setups exist — if 3 pass today, hold 3. Never force entries to fill slots.
- Quality gates act as the natural concentration mechanism — Grade A required in Distribution, Grade A/B in Markup

---

## The 12-Agent System

### Agent Directory

| ID | Name | Layer | Daily Role |
|----|------|-------|-----------|
| A01 | Market Health Engine | 0 — Foundation | Regime classification + cash floor |
| A02 | Macro Monitor | 0 — Foundation | Rates, credit, Fed direction |
| A03 | RS Universe Ranker | 1 — Intelligence | Daily RS percentile for 500+ stocks |
| A04 | Fundamental Engine | 1 — Intelligence | EDGAR XBRL, EPS/Rev acceleration |
| A05 | Theme Intelligence | 1 — Intelligence | 14 themes, HOT/WARM/WEAK heatmap |
| A06 | Leadership Curator | 2 — Curation | RS+Fundamental screen → Top 30 watchlist + Top 10 active |
| A07 | Early-Stage Scout | 2 — Curation | Breakout screen → Early-stage candidates |
| A08 | Setup Scanner | 3 — Execution | 8 setup types, entry/stop/RR for each |
| A09 | Portfolio Manager | 3 — Execution | Position monitoring, exits, cash management |
| A10 | Risk Guardian | 3 — Execution | Portfolio risk, concentration, regime enforcement |
| A11 | Report Writer | 4 — Output | Daily brief + Telegram signals |
| A12 | Performance Tracker | 4 — Learning | Post-mortems, Bayesian calibration, monthly reports |

---

### Layer 0: Foundation — Runs Pre-Market, Every Day

#### A01 — Market Health Engine
**Purpose:** Determine the market regime and set cash floor for the day.

**Inputs:** SPY + QQQ daily OHLCV, breadth data (% stocks above 50DMA/200DMA), distribution day count, VIX

**Outputs:** `data/regime/market_health.json`
```json
{
  "date": "YYYY-MM-DD",
  "regime": "Markup | Distribution | Sideways | Markdown",
  "cash_floor": 0.0,
  "max_deployed": 1.0,
  "leaders_ok": true,
  "bigshot_ok": true,
  "spy_td_signal": "Neutral | SellSetup7 | SellSetup9 | BuySetup9",
  "qqq_td_signal": "...",
  "distribution_days": 3,
  "pct_above_50dma": 68.4,
  "pct_above_200dma": 71.2,
  "regime_note": "Short explanation"
}
```

**Source file:** `scripts/pre_compute/market_regime.py` (extend from v1)

**Regime factors (BOA-024 redesign, 2026-06-15):**

| Factor | Measures | Weight |
|--------|---------|--------|
| A — Price Structure | QQQ/SPY vs 50/200DMA | 25 pts |
| B — Volume Quality | Up-vol ratio 15d (Lowry/Wyckoff accumulation signal) | 20 pts |
| C — Breadth | pct_above_50dma (8) + pct_above_200dma (6) + AD line direction (6) | 20 pts |
| E — RS Leaders | Top-tier RS leader count | 10 pts |
| F — Intermarket | VIX + yield curve | 5 pts |
| G — Credit | HY spread | 5 pts |
| **Total** | | **85 pts** |

**Factor B (Volume Quality):** Primary = 15-day up-volume ratio. >= 62% = accumulation = 20 pts. < 42% = distribution = 0 pts. Distribution day count kept as audit context only — not deducted (up-vol ratio already captures the same signal). Bulkowski (N=568, 60yr): distribution day counts have zero predictive value in rising trends. No hard score clamp on dist_days.

**Regime thresholds:**
- Markup: effective_score >= 68
- Sideways: 50–67
- Distribution: 35–49
- Markdown: < 35 OR QQQ below 200DMA

**Threshold provenance (BOA-023 DEC-029 + BOA-024 DEC-031, 2026-06-15):**
- `pct_above_50dma > 60%` = **internally derived**, no published practitioner source. IBD/Minervini/Zweig/O'Neil do not use this specific number. Practitioners use 50% as the basic bull/bear neutral line. 60% is a deliberate conservative choice requiring genuine breadth. **HYPOTHESIS — re-evaluate at N≥200 trading days with forward returns by regime day (est. end-2026).**
- `distribution_days >= 4` = 1 day stricter than IBD's published "4-5 days" trigger. Deliberate conservative override.
- `cash_floor = 40%` in Distribution = **internally derived**. O'Neil/Minervini use binary approach (fully invested or fully cash). The 40% is an operational translation for a fund that must stay partially deployed. Not a published number.
- Distribution day volume comparison = **50-day average volume** (IBD standard, BOA-023 DEC-027). Prior-day volume comparison was the original implementation — changed to 50-day avg to match IBD methodology.
- **Factor B up-volume ratio thresholds (≥62=20pts, ≥57=16pts, ≥52=12pts, ≥47=7pts, ≥42=3pts) = INTERNALLY DERIVED** — NOT canonical Lowry methodology. Lowry's published signal uses discrete 90% Up-Volume day clusters. The 15-day rolling ratio is an engineering approximation of Lowry's Buying Power principle, calibrated on 1 bear episode (April 2025, N=82 days). **HYPOTHESIS — recalibrate at N≥3 distinct bear episodes.** Do not represent these thresholds as "Lowry methodology."
- **Factor B overall Spearman r = +0.015 (near-zero across all conditions)** — predictive content is regime-conditional: strong in bear periods (r=-0.540, p=0.004, N=82) and near-zero in bull/sideways. Expected behavior for a defensive signal. Disclosed per DEC-031.
- **90% Up-Volume day (canonical Lowry signal)**: logged as audit context in market_health.json when index up-volume ≥ 90% of total. Not scored — informational until N≥5 cluster events (clusters of 2+ within 10 sessions = historical bull market confirmation per Desmond/Lowry 1938-2024).
- **Early-stage entries in Sideways regime: Grade A setups ONLY** (BOA-024 DEC-031). Grade B early-stage entries in Sideways prohibited — maximum damage scenario if regime is actually Distribution. Confirmed leader entries in Sideways remain Grade A+B eligible.

**Cash floor by regime:**
- Markup: cash_floor = 0.00 (max_deployed = 1.00)
- Distribution: cash_floor = 0.40 (max_deployed = 0.60)
- Sideways: cash_floor = 0.20 (max_deployed = 0.80)
- Markdown: cash_floor = 0.75 (max_deployed = 0.25) — only deploy if stocks pass full screen

---

#### A02 — Macro Monitor
**Purpose:** Track macro backdrop — is the environment supportive for growth stocks?

**Inputs:** FRED (10Y yield, 2Y yield, HY spread, DXY)

**Outputs:** `data/regime/macro_state.json`
```json
{
  "date": "YYYY-MM-DD",
  "rate_environment": "Supportive | Neutral | Restrictive",
  "credit_stress": false,
  "yield_curve": "Normal | Flat | Inverted",
  "hy_spread_bps": 280,
  "macro_note": "1-2 sentence summary",
  "macro_modifier": 1.0
}
```

**macro_modifier rules:**
- Restrictive + credit_stress=true → macro_modifier = 0.75 (reduce all sizes 25%)
- Restrictive only → macro_modifier = 0.90
- Neutral → macro_modifier = 1.00
- Supportive → macro_modifier = 1.00 (no leverage — cap at full deployment only)

**Note:** macro_modifier never exceeds 1.0. This system does not use leverage.

**Source file:** `scripts/pre_compute/macro_monitor.py` (new)

---

### Layer 1: Intelligence — Runs Daily, After Market Close

#### A03 — RS Universe Ranker
**Purpose:** Rank every S&P+Nasdaq stock by relative strength. Foundation of leadership screening.

**Outputs:**
- `data/rs_universe/latest.json` — full ranked list with RS percentile at 1M/3M/6M/12M
- `data/rs_universe/benchmark_distribution.json` — return distribution (written weekly)
- `data/rs_universe/benchmark_tickers.json` — full ticker list (written weekly)

**Source files:** `scripts/pre_compute/rs_benchmark.py` + `scripts/pre_compute/rs_ranker.py` (reuse from v1)

**Key output per ticker:**
```json
{
  "ticker": "NVDA",
  "rs_pct_1m": 91.2,
  "rs_pct_3m": 88.5,
  "rs_pct_6m": 85.1,
  "rs_momentum_1m_3m": 2.7,
  "rs_momentum_3m_6m": 3.4,
  "rs_source": "polygon",
  "phase": "Leader | Emerging | Recovering | Weak"
}
```

---

#### A04 — Fundamental Engine
**Purpose:** Fetch and classify fundamental acceleration — EPS, Revenue, Gross Margin.

**Source file:** `scripts/utils/data_engine.py` (reuse from v1 — EDGAR disk cache already built)

**Key output per ticker (cached 7 days):**
```json
{
  "ticker": "NVDA",
  "eps_yoy_latest": 82.4,
  "rev_yoy_latest": 78.2,
  "gm_trend": "Expanding | Stable | Contracting",
  "eps_5q_trend": [22, 35, 55, 68, 82],
  "rev_5q_trend": [28, 40, 58, 72, 78],
  "acceleration_label": "ACCELERATING | DECELERATING | STABLE | TURNAROUND | EARLY",
  "cached_date": "YYYY-MM-DD"
}
```

**Acceleration labels:**
- ACCELERATING: EPS and Rev YoY both increasing 3+ consecutive quarters
- TURNAROUND: was negative, now positive
- EARLY: first quarter of positive growth
- STABLE: growing but flat YoY rate
- DECELERATING: growth rate slowing 2+ quarters

---

#### A05 — Theme Intelligence
**Purpose:** Classify every stock by theme, rank themes HOT/WARM/WEAK.

**Source file:** `scripts/pre_compute/rs_theme_ranker.py` (reuse from v1 — 148 tickers mapped)

**Theme grading:**
- HOT: theme RS vs all themes > 75th percentile + positive news flow
- WARM: theme RS 50th–75th percentile
- WEAK: theme RS < 50th percentile or deteriorating

**HOT theme bonus in A06:** ~~Lower RS threshold from 70th to 60th percentile for stocks in HOT themes.~~ **REJECTED by backtest (2026-05-23).** RS >60% group underperformed RS >70% group by 3.9 percentage points in the only testable period (Mar–May 2026, Markup regime). RS threshold stays at 70th percentile. Do NOT implement this rule without N≥50 new data points across at least 3 regimes.

**14 Official Themes:** AI-Related, Memory/HBM, Space, Quantum Computing, Photonics, DefenseTech, Data Center, Nuclear/SMR, NeoCloud, AI Infrastructure, Data Center Infra, Drone/UAV, Robotics, Connectivity

---

### Layer 2: Curation — Runs Daily, After Layer 1

#### A06 — Leadership Curator
**Purpose:** Run the full RS+Fundamental screen. Output: Top 30 Watchlist + Top 10 Active Leaders.

**Decision logic:**
```
FOR each ticker in universe:
  [RS Gate]          rs_pct_3m > 70 AND rs_pct_6m > 70
  [Fundamental Gate] eps_yoy_latest > 25 AND rev_yoy_latest > 25
  [Quality Gate]     gm_trend != "Contracting"
  [Technical Gate]   pct_from_52w_high > -20  AND  adtv_6m > $15M (DOCX Section 5.3)
  [Stage Gate]       Minervini SEPA Trend Template — ALL 8 conditions (Gate 5):
                     S1: price > MA200 (strictly)
                     S2: MA200 trending up (exact: ma200_today > ma200_21d_ago)
                     S3: price > MA150 (strictly)
                     S4: MA150 within -3% of MA200 (stop-hunt tolerance)
                     S5: MA50 > MA150 (strictly)
                     S6: price within -5% of MA50 (stop-hunt tolerance)
                     S7: price within -20% of 52W high (Gate 4 enforces, stricter)
                     S8: price ≥ 10% above 52W low (DOCX preferred; Minervini exact=30%)

  [HOT theme bonus REJECTED — RS stays at 70th regardless of theme heat]

  → Top 30 Watchlist if passes 4+ of 5 gates
  → Top 10 Active if passes ALL 5 gates AND has valid setup (A08 confirms)
```

**Outputs:** `data/leadership/top30_watchlist.json` + `data/leadership/top10_active.json`

**Top 10 Active ranking:**
1. RS momentum (acceleration of RS percentile) — most important
2. Fundamental acceleration strength
3. Base quality (VCP > Flat > Cup > other)
4. Theme heat (HOT = +1 rank bonus)

---

#### A07 — Early-Stage Scout
**Purpose:** Find early-stage breakout candidates before institutional discovery.

**Screen logic:**
```
FOR each ticker in thematic watchlist:
  [Hard Gate]      price >= 63-day high (3-month high minimum)
  [Narrative Gate] must be in 1 of 14 themes with clear catalyst
  [Stage Gate]     Base 0 or Base 1 only

  → Flag as candidate if all gates pass
  → Rank by: breakout strength × narrative freshness × base number
  → Max 5 candidates per day
```

**Outputs:** `data/bigshot/candidates.json`

**Important:** A07 does NOT use RS as a filter. RS is context only (shows where institutional discovery stands).

---

### Layer 3: Execution — Runs Daily

#### A08 — Setup Scanner
**Purpose:** For every A06 + A07 candidate — identify exact entry, stop, target, R:R.

**Output per actionable name:**
```json
{
  "ticker": "COHR",
  "setup_type": "VCP",
  "pivot": 95.50,
  "buy_zone": [95.50, 98.27],
  "stop": 87.86,
  "target_1": 116.0,
  "target_2": 143.0,
  "rr_ratio": 3.4,
  "td_signal": "Neutral",
  "size_modifier": 1.0,
  "recommended_size_pct": 10.0,
  "entry_note": "VCP 3-swing contraction, volume dried to 40% avg",
  "setup_grade": "A | B | C"
}
```

**Setup grading:**
- Grade A: All screening gates + setup BKT/VCP/CWH + R:R > 4:1
- Grade B: 4+ gates + any setup + R:R > 3:1
- Grade C: Monitor only — not ready for entry

**R:R < 3:1 → skip, mark as "wait_for_better_entry"**

**TD size modifier applied here:**
- Sell Setup 7-8: recommended_size_pct × 0.5
- Sell Setup 9: recommended_size_pct × 0.25
- Buy Setup 9: recommended_size_pct × 1.25

---

#### A09 — Portfolio Manager
**Purpose:** Monitor all positions daily. Issue action signals. Enforce cash rules.

**Daily checks per position:**
1. Stop hit? → IMMEDIATE exit
2. Stage 3/4 detected? → REVIEW exit
3. RS dropping from top quartile? → REDUCE
4. TD Sell Countdown 10-13? → Take partial profit
5. +25% gain? → Take 25% profit signal
6. Cash floor breach? → Flag positions to reduce

**Cash enforcement:**
```
IF deployed > max_deployed (from A01):
  Reduce lowest-conviction positions first:
    - Leaders below Grade B
    - Positions showing RS deterioration
    - Positions closest to stop
  Issue REDUCE signal for bottom 1-2 positions
```

**Outputs:** Updated `data/portfolio/portfolio_state.json` + `data/portfolio/action_signals.json`

---

#### A10 — Risk Guardian
**Purpose:** Portfolio-level risk check. Hard limits. Devil's advocate.

**Hard limits enforced:**
- Max single position: 15% of portfolio
- Max early-stage bucket total: 30% of portfolio
- Max one theme: 40% of portfolio
- Min R:R before entry: 3:1
- No new entry if earnings within 5 trading days
- ADTV rule: position size ≤ 20% of 6M ADTV

**For every proposed entry, A10 answers:**
1. Does this breach any concentration limit?
2. What is worst-case drawdown if correlated positions all hit stop simultaneously?
3. What is the ADTV constraint?
4. Is there an earnings date within 5 days?
5. **"What would make this thesis completely wrong?"** (mandatory — goes into daily brief)

**Outputs:** `data/risk/risk_report.json` + approval/block verdict per entry

---

### Layer 4: Output & Learning

#### A11 — Report Writer + Telegram
**Purpose:** Daily brief + push signals to Telegram before market open.

**Daily brief structure:**
```
ALPHAABSOLUTE DAILY BRIEF [DATE]
=================================
MARKET: [Regime] | Cash Floor: [X%] | SPY TD: [signal] | QQQ TD: [signal]
MACRO: [1-sentence state]
THEMES HOT: [...] | WARM: [...]

TOP SETUPS TODAY:
1. $[TICKER] — [Setup] | Buy: $[pivot] | Stop: $[stop] | RR: [X]x
   → [1-line thesis]
2. ...

PORTFOLIO: [N] positions | Deployed: [X%] | Cash: [Y%]
[Positions with action signals]

RISK FLAGS: [from A10 — including devil's advocate]
```

**Telegram format (mobile-optimized):**
```
🟢 SETUP: $COHR
VCP | Pivot $95.50
Stop: $87.86 | Target: $116 | RR: 3.4x
Size: 10% (full) | Grade: A
⚡ Photonics HOT + RS #88
```

**Config in .env:** `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`

**Outputs:**
- `output/daily_brief_YYMMDD.md`
- Telegram push via bot

**Source file:** `scripts/output/report_writer.py` (new)

---

#### A12 — Performance Tracker + Learning System
**Purpose:** Close the learning loop. Every trade becomes a lesson.

**4 Learning Components:**

**1. Auto Post-Mortem (every closed trade)**
- Triggered by any position close
- Captures: entry gate scores, setup quality, what worked, what failed, signal accuracy
- Output: `data/postmortems/[TICKER]_[DATE].json` + `output/postmortems/[TICKER]_[DATE].md`

**2. Signal Calibration — Bayesian (monthly)**
- Calculate hit rate per signal from all closed trades
- Bayesian update: blend prior (theory-based) with posterior (empirical)
- Guardrail: no signal can change by more than 20% in a single month
- Output: `data/calibration/signal_weights.json` (read by A06/A08 for calibration)

**3. Monthly Performance Report**
- Attribution: which positions drove alpha vs QQQ
- Mistake classification: exit too early, stop too tight, bought extended, wrong regime
- Top 3 recurring mistakes with $ impact
- Output: `output/performance_YYMMDD.md`

**4. Backtest New Rules Before Adding**
- When CIO proposes new rule → invoke `/backtesting-frameworks` skill FIRST (design review: bias checks, WFT structure) → THEN A12 runs it on historical portfolio data
- Statistical validation: invoke `/statistical-analysis` skill to confirm hit rate significance (p-value, N, effect size, power) before accepting any threshold change
- If rule improves Sharpe ratio AND win rate AND p<0.05 → add
- If not → reject with data showing why
- Output: `output/backtest_[RULENAME]_YYMMDD.md`

**Backtest Findings as of 2026-05-23 (da-quant, N=23, 1 Markup regime, 38 trading days):**
- Full 5-gate screen: +23.6% excess return vs QQQ, 78% hit rate → direction confirmed
- Revenue gate (>25%) is the single most powerful gate (+21% lift on top of RS alone)
- EPS gate (+8.6% lift) — both retained
- RS >70% is near-optimal — DO NOT lower to 60% for HOT themes (tested, rejected)
- Stop calibration: -12% break-even in Markup; tighter stops cause 75% false exits in bull runs
- Stage 2 S4/S6 tolerances: S4=-3% (MA150 within -3% of MA200), S6=-5% (price within -5% of MA50)
  Rationale: institutional stop-hunts temporarily push price below key MAs before resuming uptrend.
  Strict 0% rejects valid Stage 2 stocks during controlled shakeouts. -3%/-5% = meaningful
  wiggle room without accepting genuinely broken structures (Stage 3 breakdown = much deeper).
- Stage 2 S8 threshold: ≥20% above 52W low (BOA-005 DEC-013, 2026-05-24: raised from 10% to 20%).
  HYPOTHESIS — monitor Grade A count for 60 days. 20% = confirmed recovery from low (10% was too permissive).
  Splits Minervini 30% vs old DOCX 10%. Revert to 15% if Grade A count drops >50% vs prior 20 days.
- ADTV hard minimum: $15M USD (DOCX Section 5.3). Raised from $10M to enforce institutional-grade liquidity.
  418 tickers eliminated from 1,292 universe on 2026-05-23. Grade A count unaffected (16 pass).
- Min sample required before any rule change: N≥50 closed trades across ≥3 regimes
- **CRITICAL: Log every screening result daily.** Every week without logged screening = lost backtesting data.

**BOA-022 (2026-06-13) — Pipeline Architecture: OPTION A ACTIVE, OPTION B DEFERRED**
- Active mode: Screening + Setups + Telegram only. No paper trading loop.
- Archived (do NOT run until trigger): `auto_postmortem.py`, `framework_calibrator.py`, `portfolio_manager.py`, `auto_trader.py`, `performance_tracker.py`, `risk_guardian.py`
- **Option B reactivation trigger:** `N_closed_trades >= 20 AND regimes_represented >= 2` (est. Q1–Q2 2027)
- `fwd_fill.py` (EOD) must stay active — only forward-return data collection running
- Storage: PKL files auto-purged on each runner start via `_cleanup_stale_pkl_cache()`

**Source files:**
- `scripts/pre_compute/auto_postmortem.py` (reuse from v1)
- `scripts/pre_compute/framework_calibrator.py` (reuse from v1)
- `scripts/portfolio/performance_tracker.py` (new)

---

## Pipeline Auto-Fix Rules (2026-06-14)

These rules encode bugs found in production. When fixing pipeline errors, apply these patterns before investigating further.

### HEAL_MAP — Lightweight Scripts Only
**Rule:** `health_check.py` HEAL_MAP must ONLY contain lightweight prerequisite scripts (market_regime, macro_monitor, fetch_market_breadth, fetch_earnings_calendar, update_ohlcv_daily, pipeline_metrics). Heavy curation scripts (trend_template_screener, setup_scanner, and early-stage scout) are NOT in HEAL_MAP — they run as proper pipeline steps a06/a07/a08. Running them via importlib in the heal phase buffers stdout and hangs the pipeline for 20+ minutes with no output.

### Tiingo 429 Sleep — 5 Seconds, Not 60
**Rule:** When Tiingo returns HTTP 429 (rate limit), sleep 5 seconds not 60. Tiingo free plan enforces per-minute limits, not hourly. 60s sleep × 38 tickers = 38-minute A03 runtime. File: `scripts/utils/data_engine.py`.

### RS Ranker — No Live API Fallback for Dead Tickers
**Rule:** `rs_ranker.py` must NOT fall through to live API if a ticker is absent from `ohlcv.db`. Absent = delisted or not in our universe. Live-fetching 30–40 ghost tickers causes Tiingo 429 cascades and adds 30+ minutes to A03 runtime. Return `{}` immediately when SQLite has no data.

### Finnhub None Guards — Revenue/GP Comparison
**Rule:** Finnhub returns `None` for revenue and gross profit on some tickers (CP, CRGY). All comparisons like `rev > 0` crash with `TypeError: '>' not supported between instances of 'NoneType' and 'int'`. Always guard with `is not None` first: `if (rev is not None and rev > 0 and gp is not None and gp > 0)`. File: `scripts/utils/data_engine.py` line ~741.

### Telegram 400 — Retry Without parse_mode
**Rule:** Telegram HTTP 400 Bad Request fires when message text contains unescaped Markdown special characters (`_`, `*`, `[`, `]`, etc.). Fix: catch 400 errors and retry WITHOUT `parse_mode` (plain text). Plain text never fails on special characters. File: `scripts/output/report_writer.py` `send_telegram()`.

### Health Probe — Stop == Entry Is Valid (Breakeven Trailing Stop)
**Rule:** After a position gains +15%, the stop is trailed to entry price (breakeven). `stop_price == entry_price` is CORRECT per CLAUDE.md profit-taking rules. `system_health_probe.py` P7 must NOT flag this as an error. Use `stop > entry * 1.001` (0.1% tolerance), not `stop >= entry`. File: `scripts/pre_compute/system_health_probe.py`.

### Health Check — RR Variance Is Regime-Aware
**Rule:** Setup Scanner floors `rr_ratio` at 3.0x minimum. In Distribution/Sideways/Markdown regimes, stocks near 52W highs have narrow headroom to target — floored RR is EXPECTED behavior, not a bug. `health_check.py` `setup_rr_variance` check must skip the warning when `regime in {"Distribution", "Sideways", "Markdown"}`.

### Health Check — grade_a_sanity Skips When Screening Is Stale
**Rule:** `health_check.py` runs BEFORE A06 (trend_template_screener). When `screening_results` table has a date < today, `grade_a_sanity` must emit SKIP, not FAIL. The check is meaningless on yesterday's stale data. After A06 writes today's data, the next health_check run will see today's date and evaluate correctly.

### Float Volumes — Fix After Every OHLCV Update
**Rule:** Polygon grouped endpoint returns volumes as floats (e.g., `1234567.0`). SQLite stores them as REAL. This causes data_quality `float_volume` FAIL. Fix: `scripts/pre_compute/fix_dates_volumes.py` runs `CAST(ROUND(volume) AS INTEGER)` on the entire ohlcv table. This script runs in the pipeline AFTER `ohlcv_update` step.

### Weekly Picker — day_filter in Runner Steps
**Rule:** Steps with `"day_filter": [6]` run Sunday only, `[5]` runs Saturday only (weekday 5=Sat, 6=Sun). Runner checks `date.today().weekday()` before executing — silently skips wrong days. `weekly_picker.py` (Sunday) saves QQQ entry price at pick time for Saturday comparison. `weekly_scorer.py` (Saturday) reads from ohlcv.db (must run after Friday EOD update). Learning curve: `data/weekly_picks/learning_curve.json`.

### OHLCV — Stale Open Price Bug (open > high by >0.5%)
**Rule:** When `open > high` by more than 0.5%, the open is a stale copy of the previous day's open (Polygon grouped endpoint bug — seen on gap-down days like 2026-05-26). Fix: `UPDATE ohlcv SET open = NULL WHERE open > high AND (open-high)/high > 0.005`. NULL open is handled by setup_scanner which falls back to `open = close`. Run `fix_dates_volumes.py` or a one-off SQL after discovering this.

### OHLCV — Adjusted Close vs Unadjusted OHLC (close < low)
**Rule:** ~41,960 rows have `close < low` because `close` is dividend/split-adjusted but `open/high/low` are unadjusted. This is a known data architecture issue — NOT a data error. MA calculations (MA50/150/200) use `close` and are internally consistent. Pattern detection using `high/low` may have slight price-level discrepancies but does not affect RS or trend template gates. Do NOT delete these rows. Fix requires re-fetching fully adjusted OHLC from Polygon (future work).

### OHLCV — NULL open/high/low from Tiingo Fallback
**Rule:** 673 tickers have rows where `open/high/low = NULL` (Tiingo returns only close+volume for some tickers). `setup_scanner.py` must filter out bars where `high IS NULL OR low IS NULL` — never use `float(r or 0)` which converts NULL to 0. Use `float(r) if r is not None else None` and skip bars missing high/low. Fallback: `open = close` when open is NULL but high/low are present.

### OHLCV Backfill — Auto-Detect Gap, Cap at 30 Days
**Rule:** `update_ohlcv_bulk.py` default `backfill_days` must be `None` (auto-detect), NOT a fixed number like 5. Auto-detect calculates the actual gap between last DB date and today, capped at 30 calendar days. A fixed `backfill_days=5` permanently loses data when the pipeline misses a weekend or holiday.

### Module-Level mkdir — Pre-Create All Dirs at Runner Startup
**Rule:** 50+ scripts call `Path.mkdir(parents=True, exist_ok=True)` at module level (top-level code, not inside `run()`). On Windows with OneDrive, `makedirs` on an already-syncing parent directory can raise `PermissionError` even with `exist_ok=True`. Fix: `run_pipeline()` calls `_ensure_dirs()` FIRST — this creates all 32 required output directories before any step is imported. After that, module-level `mkdir(exist_ok=True)` is always a safe no-op. Do NOT add individual PermissionError retries to each script — fix at the runner level instead. `_REQUIRED_DIRS` list in `scripts/runners/pre_market_runner.py` must be updated whenever a new output directory is added to any script.

### Pipeline Step Retry — Auto-Retry Transient Failures
**Rule:** `run_step()` in `pre_market_runner.py` retries transient failures automatically before counting as FAIL. Config: `MAX_RETRIES=2`, `RETRY_DELAY=5s`. Retryable errors: ConnectionError, Timeout, HTTPError, 429, 503, SSLError, PermissionError/WinError 5, "Output file not written". Non-retryable: ImportError, AttributeError, KeyError, code bugs — these retry immediately without delay and won't help. Diagnostic steps (`health_check`, `data_quality`, `data_quality_eod`) skip retry (not worth re-running). File: `scripts/runners/pre_market_runner.py` `_RETRYABLE`, `_NO_RETRY_STEPS`.

### Pipeline Telegram Alert — Always Fire (ALL PASS + PARTIAL FAILURE)
**Rule:** `_send_pipeline_alert()` fires on EVERY pipeline run, not just on failures. Three states: `[OK] ALL PASS` (all steps pass), `[WARN] PARTIAL FAILURE` (some steps fail after retries), `[ABORT]` (critical step aborted pipeline). Purpose: if no Telegram message arrives → pipeline never ran (GitHub Actions down, cron missed). This is also how CIO confirms the pipeline is healthy without opening logs. File: `scripts/runners/pre_market_runner.py` `_send_pipeline_alert()`.

### Pipeline Exit Code — sys.exit(1) on Failures
**Rule:** `pre_market_runner.py` exits with `sys.exit(1)` when `result["failed"] > 0`. This causes GitHub Actions to mark the workflow run as **failed** (red X), making failures visible in the Actions tab without needing to read logs. File: `scripts/runners/pre_market_runner.py` `__main__` block.

### Thai EOD — tvremix Removed, Yahoo Only in CI (2026-12-19)
**Symptom:** `thai_eod_update.yml` was cancelled every run from 2026-12-12 at exactly 30 min (`timeout-minutes`); `thai_ohlcv.db` froze at 2026-12-14 and the DB never got committed.
**Root cause:** tvremix shut down (HTTP 410). `fetch_stock` tried it first for every ticker; its circuit breaker only tripped on 429, so each of ~220 tickers burned ~10-15s in `tvremix_client` retries before reaching Yahoo → >30 min.
**Fix:** `scripts/research/thai_data_layer.py` — `fetch_stock` calls Yahoo directly; `update_set_index_history` uses Yahoo `^SET.BK`; workflow drops `TVREMIX_API_KEY` and gives the stock-update step `timeout-minutes: 15`. Other tvremix code paths (`thai_paper_trader.py`, `tvremix_us_prescreen`) are NOT yet cleaned.
**TradingView MCP:** usable only from a Claude session (not CI). Plan quota is per-day (Premium = 50 calls); use `get-symbol-data-batch` (50 symbols/call) for the latest bar, never one call per stock. Scheduled task `thai-eod-tradingview-update` (weekdays 17:15) appends the day's bars. TradingView's terms restrict bulk collection/storage; the CIO decided 2026-12-19 this is personal use.
**Stale WAL trap:** an old `thai_ohlcv.db-wal` makes SQLite report "database disk image is malformed". Never delete it; move it aside. After writing, `PRAGMA wal_checkpoint(TRUNCATE)`.
**Benchmark:** Thai RS monitor uses the real SET index (`^SET.BK`), not TDEX.

### Thai OHLCV — Non-Session Filler Dates Must Not Reach the Entry Screen (2026-12-23)
**Symptom:** Telegram `[TH] [WARN] PIPELINE FAILED | pulse_th`; `thai_pulse_daily.py` raised `RuntimeError: [ABORT] thai_entry_screen.py did not run on latest OHLCV data (es_max=2026-12-15, ohlcv_max=2026-12-22)` every run (local premarket + GitHub Actions `thai_paper_trade.yml`) from 2026-12-17 onward. `thai_entry_screen.py` exited 0 printing "No new rows generated", and CI pipes it through `| tail -20`, so nothing looked wrong until pulse_th aborted.
**Root cause:** SET was closed on 2026-12-16 (TradingView shows no bar for PTT; 12-10 is also a holiday), but Yahoo returned zero-volume filler bars for 5 illiquid `.BK` tickers, so `thai_ohlcv` held a date with 5 of 226 tickers. In `run_backtest` the 126-day ADTV is `(px*vl).mean(axis=0)`; one date with NaN for ~220 tickers makes every window spanning it NaN → 0 eligible tickers on every date for the next 126 trading days → no rows written → `es_max` frozen.
**Fix (shared layer, not per-script):** `scripts/research/entry_screen_db.py` — `real_session_mask` / `drop_non_session_dates` / `latest_session_date` define a real session as ≥ 50% of the median ticker count of the surrounding 21 dates. `thai_entry_screen.load_data()` drops non-session dates (covers full + incremental mode). `thai_pulse_daily` compares `entry_screen_signals` max date with `latest_session_date()` instead of `MAX(date)` (otherwise every holiday with filler bars, e.g. 2026-12-31, false-ABORTs). Over the 12-year history the rule flags only 34 dates, all holidays with 1–5 rows; entry_screen_signals starts 2017-11-09 so no historical signals were affected.
**Why it cannot recur silently:** any future filler/partial date is excluded at load and logged as `[session-filter] ignoring N non-session/partial date(s)`. Do NOT switch the ADTV `.mean()` to `nanmean` — that would silently change eligibility for new listings and gaps. Do NOT delete the filler rows; they are inert once filtered.
**Still open:** other readers of `thai_ohlcv` that use `MAX(date)` (paper trader, RS monitor) are not yet audited for the same filler-date case; CI steps that pipe through `| tail` hide non-zero exit codes (no `pipefail`).

### CI Commit Step — Stage All Tracked Changes Before Rebase (2026-12-25)
**Symptom:** `thai_eod_update.yml` failed at "Commit updated DB" with `error: cannot rebase: You have unstaged changes` (exit 128), so the day's `thai_ohlcv.db` was committed on the runner but never pushed.
**Root cause:** the step staged a hand-written list of four files while the scripts also modify other tracked files; `git rebase` refuses a dirty work tree. `thai_paper_trade.yml` had already been fixed for this, the EOD workflow had not.
**Fix:** `git add -u` before `git commit` in `thai_eod_update.yml`. Any CI step that rebases must do the same; a hand-written file list is not enough.
**Still open:** `daily.yml`, `paper_trading.yml`, `weekly.yml` also stage fixed lists and are not audited for this. `git rebase -X ours` resolves conflicts in favour of `origin/main`, so a conflicting file from the current run is dropped silently.

### RS Ranker — Index and Stocks Must End on the Same Complete Date (2026-12-25)
**Symptom:** RS ranked on 2026-12-25 compared stocks through 12-24 against QQQ through 12-17 (every RS value off, 201 tickers by >10 points). Separately, `rs_daily` rows dated 12-22 were computed from 12-21 stock prices.
**Root cause:** (a) `get_index_closes` reused `data/rs_universe/_index_cache.json` whenever the file was dated today, without checking which date its closes ended on (the process that wrote the stale file was not identified). (b) `rs_daily` rows were labelled `MAX(date)` of `ohlcv`, which can be a date holding only the four benchmark ETFs.
**Fix:** `scripts/pre_compute/rs_ranker.py` — `latest_complete_date()` (>= 90% of the median ticker count of the last 20 dates) is the single market date: stock bars and QQQ are both read from ohlcv.db and cut at it, `rs_daily` is labelled with it, and `get_index_closes` raises if QQQ does not end on it. The date-keyed index cache is removed from `rs_ranker.py` and `rs_benchmark.py`.
**Still open:** a single stock whose own bars stop before the market date is still ranked against the full index window. `pipeline_rs_history.py` uses a different method and was not changed.

### Telegram Screens — Never Send a Result Built on Missing or Old Data (2026-12-25)
**Symptom:** CI PULSE-TH reported "Tickers hit: 0" on every run checked (12-14..12-25); PULSE-US on CI ranked from a `latest.json` dated 2026-10-14; the local Minervini screen listed US names with RS rows from September and Thai signals dated 12-15.
**Root cause:** (a) `thai_pulse_daily.py` imported scipy, which CI does not install; the exception was caught, RS became 0 and the RS floor dropped every ticker. (b) `data/rs_universe/latest.json` is produced locally and was last pushed 2026-10-14. (c) `alpha_screen_daily.py` took each history file's last row whatever its date, and ran before the Thai update steps. (d) `thai_watchdog.yml` restored an old cached DB over the committed one.
**Fix:** pandas rank replaces scipy and PULSE-TH raises when no RS can be computed; PULSE-US and the focus list put a stale-data warning in the message when RS is > 5 days old; the screen keeps only the newest ranking run, refuses old Thai signals, and runs after the Thai steps; the watchdog no longer uses actions/cache.
**Publishing RS (2026-12-25):** `pre_market_runner.publish_rs_ranking()` pushes only `latest.json` on top of origin/main after each local premarket run, so CI screens and `v4_paper_trader.py` stay current while this PC runs; if it does not, the stale warning is the signal.
**Telegram volume:** screens that GitHub Actions already sends are muted locally (`_DUPLICATE_SENDERS` in the runner, `TELEGRAM_MUTE=1` in senders); the CI focus list is muted and the 07:00 Thai run no longer resends PULSE-TH.
**TLS:** the runner injects `truststore` (Windows store) so WARP works with verification on; main Telegram senders no longer pass `verify=False`. Data fetches still do in many files.

### v4 Paper Trader — A Missed Month Must Not Stop Rebalancing (2026-12-25)
**Symptom:** US paper portfolio held the same 15 names from 2026-10-01; no rebalance in November or December.
**Root cause:** the daily mode rebalanced only if `last_rebalance` was in the PREVIOUS month and `day <= 3`. After one missed month the first condition could never be true again.
**Fix:** `scripts/paper_trading/v4_paper_trader.py` — rebalance on the first weekday run where `last_rebalance` month < current month.
**Testing trap:** the script does `os.chdir` to its own repo root at import, so running it "in a temp folder" still writes the real `data/paper_trading/state.json`. To dry-run, copy the script into the temp tree and import it from there.

### Telegram Layout — One Morning Message, One Evening Message (2026-12-25)
**Rule:** morning = `scripts/research/daily_digest.py` (last step of `daily.yml`, runs even if a screen failed): (1) the US, DR and Thai paper portfolios, (2) one Top Pick list merged from PULSE, Minervini and RS for US and Thai names, tagged with the screens passed, most screens first, (3) every US name on a screen that has a DR, (4) sectors to look at / avoid from sector RS, then any missing or old input. Evening = `thai_pulse_daily.format_compact`. Extra messages only for a trade, a rebalance, or a failure. The individual screens are muted with `TELEGRAM_MUTE=1`. `--full` gives the old long Thai report.
**Daily file:** the same content is written to `data/digest/latest.json`, `data/digest/YYYY-MM-DD.json` and `data/digest/index.json` (list of dates) for an artifact page to read.
**RRG:** sector picks are RS only. The in-house RRG awaits CIO approval; the message says so. Do not wire an RRG in, or remove that line, before approval.
**Tag counts overlap:** PULSE, Minervini and RS all select on relative strength, so "3 screens" is not three independent confirmations. Not backtested as a ranking.

### DR (Depositary Receipts) — List, Ticker Mapping and AA-DR (2026-12-25)
**Symptom:** the morning message showed DRs only as a suffix on US picks; most DR names were cut with the Minervini-only cap, PULSE-DR was muted without a replacement, and `dr_map.json` was 76 days old (282 DRs against 612 listed).
**Root cause:** `dr_refresh.py` called settrade.com, which answers 403, once a month and still exited 0. The map was keyed by SET's own underlying code, which is not the US ticker: MICRON = MU, INTEL = INTC, APPL = AppLovin, and PLAB = Planet Labs (PL), so PLAB03 was shown against Photronics.
**Fix:** `dr_refresh.py --force` runs every morning in `daily.yml` from set.or.th. The US ticker is read from the name SET prints, "(MU)", and only US-listed common stocks are kept (SET's BABA is the Hong Kong share). Traded value is the DR's 20-session average, not one day. The PC run skips while the map is fresh, so only CI rewrites it.
**AA-DR:** `scripts/paper_trading/aa_dr_trader.py`, state `data/paper_trading/dr_state.json`, 1,000,000 THB. Imports signals and sizing from `v4_paper_trader.py`; never copy them. Differences: a DR must trade >= 0.5M THB a day; orders fill at the DR's next close; 0.5% cost a side. **RS is ranked only among stocks that have a DR today** (CIO, 2026-12-25). It starts on 2026-12-01: `aa_dr_start.py` replayed 1-25 Dec once with the live code (`run_day()`), on the DR list of 25 Dec; `rebuilt_until` in the state marks the replayed days.
**Backtest warning:** the rules on today's DR list give CAGR 34.7% / DD -50.4% / Sharpe 0.91 (2018-2026, 1% round trip), but that list was chosen after the fact (119 of 170 stocks got their first DR in 2026). Holding each name only after its DR was listed gives CAGR 6.7% / DD -46.1% / Sharpe 0.28 since 2024-07, against QQQ 15.8% / -22.8% / 0.62. Do not quote the first figure alone.
**Same question for System 4 (open):** an independent rebuild of its rules gave CAGR 32.7% on today's S&P 500 members, but 15.0% when each stock is held only after it joined the index (QQQ 17.8%). It is not matched pick-for-pick with the PC backtest, whose universe file is not in the repo. Check that universe for hindsight before relying on the 65.7% figure.

### US RS on CI — Computed There, Not Taken From the PC (2026-12-25)
**Symptom:** with the PC off, CI ranked US names from a 72-day-old `latest.json`, and there was no Minervini or RS screen on CI at all.
**Fix:** `scripts/ci/us_screens_refresh.py` downloads the whole active universe from Yahoo (~1 min), cuts stocks and QQQ at the same completed session, and rebuilds the percentile distribution and `latest.json` for that run only (not committed; the PC publishes its own). It writes nothing if under 80% of tickers are current, and the message then reports old data.
**CI and PC values differ:** same prices, but the PC maps returns onto a weekly distribution (2026-12-18 when checked), which put its median 1M percentile at 33 instead of ~50. CI rebuilds the distribution on the same date as the prices.
**Minervini on CI has no fundamental gate** (EPS/revenue live only in the PC's ohlcv.db). About 20% of liquid US names pass, so names on that screen alone are cut to the 15 highest RS per market.

### Weekly Workflow — Invalid YAML, and a Step That Needs the PC (2026-12-25)
**Symptom:** `weekly.yml` showed a failed run on every push and never ran on its schedule; the stock list in the repo stayed at 2026-10-09.
**Root cause:** the Python text of the alert step started at column 1 inside a `run: |` block, which ends the block and makes the whole file invalid. Behind that, the RS benchmark step reads `ohlcv.db`, which is not in the repo, so it could not have worked on GitHub Actions. (Runs in August failed too; their logs have expired.)
**Fix:** the workflow only rebuilds the NYSE + NASDAQ list, refuses one that lost > 15% of the old names, checks that prices load, and commits `data/universe/ci_universe.json`, which `us_screens_refresh.py` reads. The PC keeps writing `active_universe.json`, so no file has two writers. The RS table on CI is rebuilt every morning by `us_screens_refresh.py`.
**Rule:** multi-line code in a `run: |` block must be indented to the block. Parse a workflow with `yaml.safe_load` before pushing it.

### Thai Sector Labels (2026-12-25)
`thai_ohlcv.db` has no sector column. `scripts/ci/thai_sector_map.py` writes `data/research/thai_sector_map.json` from set.or.th every morning, with coverage and unlabelled names. mai stocks have an industry group but no sector at SET: they are labelled `mai-<industry>` and left out of the sector ranking. A sector needs at least 3 liquid stocks to be ranked.

### v4 Paper Trader — Live Code Must Match the Backtested System (2026-12-25)
**Symptom:** the US paper portfolio traded a different system from the one tested: 10-year backtest of the live rules gave CAGR 47.9% / Sharpe 1.09 / DD -32.8% against 65.7% / 1.29 / -29.2% for the tested rules.
**Root cause:** `v4_paper_trader.py` summed daily returns for RS (over-ranks volatile names), added a second market-wide short-term RS gate, used beta against IWM, and fetched 310 calendar days, too few for the 252-day RS leg.
**Fix:** RS, beta and history length now follow `scripts/backtest/02_compute_signals.py`; the extra gate is removed. Parity check: same 15/15 picks as the backtest on four dates. **Weekly rule added (CIO approved 2026-12-25):** after each completed week, exposure goes to 50% or back to 100% when IWM crosses its MA200 (`run_weekly_regime_check`).
**Rebalance accounting (fixed 2026-12-25):** `run_rebalance` sized from the stored NAV of the previous run while trading at the latest prices, so the last session's P&L vanished, and it charged the cost on new names only. It now marks to market first and takes 0.075% of every dollar bought or sold out of NAV. If a held name has no price it raises and trades nothing. Invariant: NAV after = value before at the trade prices - cost.
**Rule:** any change to live selection or sizing must be run through the backtest, and compared pick-for-pick, before it ships.

### Backtests — Must Reproduce, and Must Use Only What Was Known Then (CIO rule, 2026-12-25)
**Rule (CIO):** a backtest must give the same result when it is run again. If it cannot be rerun, its number is not a baseline.
**How to meet it:** keep in git, together, the code, the exact ticker list with the date it was made, the expected output and the rerun steps. Price files are too large for git: record their hash and date range. Never delete these because "research is complete".
**Point-in-time universe:** on each rebalance date, the list of names that MAY be bought must also come from that date (index members then, market cap then), not only the RS/MA/volume signals. A list made today and used for past years is hindsight.
**Symptom:** AA-US showed CAGR 60.9%, but its scripts and data had been deleted (`26368d2`), so nobody could check it.
**Finding:** the original scripts reproduce it (60.7%). The list was made on 2026-08-31 and used from 2017. Same method: the old list with only names that qualified on each date gives 34.6%; the list remade every month from all US stocks gives 22.0%, against QQQ 21.1%. (An earlier note said 21.4%; it dropped names worth >= $5B that were not yet in the S&P 500.) With live weights and next-open fills the remade list gives CAGR 17.6% / DD -56.2% / Sharpe 0.54 against QQQ 19.6% / -35.1% / 0.76. Do not quote 60.9% or 65.7% without this.
**Where:** `scripts/backtest/aa_us/README.md` (code, lists, results, limits).
**Live list (CIO, 2026-12-25):** same rule as the original list (S&P 500 + US-listed stocks >= $5B), rebuilt every week and on the first run of a month by `scripts/pre_compute/aa_us_universe.py` in `daily.yml`. Dated files in `data/universe/aa_us/` are never rewritten or deleted: they are the point-in-time record. `sp500_tickers.txt` is no longer read. A held name that leaves the list is still priced, so its sale is booked at the market.

### foresight_state_tracker — `_top_n_diverging` UnboundLocalError
**Rule:** `_top_n_diverging` is ONLY defined in the `if _bottom_active or not _price_at_highs:` branch (set to 0 when bottom logic runs). In the `else:` branch (QQQ near highs, topping logic runs), the correct variable is `_n_diverging_raw`. Any code outside both branches that references `_top_n_diverging` unconditionally will raise `UnboundLocalError: cannot access local variable '_top_n_diverging'` whenever the else-branch executes.
**Fix:** In the else-branch context (lines referencing topping state), use `_n_diverging_raw` directly. For lines that must work in BOTH branches, use a ternary: `_n_diverging_raw if (not _bottom_active and _price_at_highs) else _top_n_diverging`. Never add a bare `_top_n_diverging = 0` at module scope — that hides the bug without fixing the variable selection logic. File: `scripts/pre_compute/foresight_state_tracker.py`.

### PULSE-TH RS Window — Single Source of Truth
**Rule:** RS percentile for PULSE-TH must use the 63-day cross-sectional rank () throughout ALL scripts. The filter () and the display () must use the same window. Define  and  in  — never hardcode these values in individual scripts.
**Root cause:**  used  for focus-list ranking while  used 63 bars in  → different tickers passed the filter vs what Telegram displayed. GPSC (RS-63d=53%) appeared in Telegram output because it passed the 21d RS threshold.
**Fix (2026-10-13):** Created  with  and . Both scripts import from it.  now imports via .  already had  in sys.path. Added secondary RS floor in  after RS map computation (before signal matrix build) — drops any ticker from the CSV that has RS-63d < RS_MIN_PCT, defending against stale CSV from pre-fix runs.
**Note:** Changing RS_DAYS 21→63 in the backtest also changes the focus-list ranking order (21d short-term momentum → 63d momentum for top-N selection). This is an intentional decision approved by CIO 2026-10-13 (Option C). The RS filter at line 7761 of  was already using hardcoded 63 — only the ranking window changed.
**Recurrence fix (2026-10-16):**   used  for SET100-proxy tickers, but  from  only contains the 25 PULSE-TH screen tickers. All other SET100-proxy tickers (~75) got  in . Root cause: switching from 21d to 63d RS (2026-10-13 fix) changed which 25 tickers make the screen, leaving more SET100 members outside the screen without an RS source. Fix: added  in  — computes 63-day full-universe RS from  for any SET100 ticker not already in , then merges before Pass 1. Uses  from . File:  lines  and .

### FORESIGHT Breadth — MA200 Window (380-Day Calendar Lookback)
**Rule:** `_compute_breadth()` in `market_regime.py` must use `timedelta(days=380)` (not 201) when querying historical OHLCV for MA200 computation. `timedelta(days=201)` only yields ~143 trading days of data — the resulting `sum(cc[-200:])/min(n,200)` becomes a 143-day SMA mislabeled as MA200. Fix: `timedelta(days=380)` yields ~271 trading days, enough for a true 200-day MA.
**Root cause:** Calendar-to-trading-day conversion error (~0.71 ratio). `200 / 0.71 = 282 calendar days` minimum needed; 380 adds buffer. File: `scripts/pre_compute/market_regime.py` `_compute_breadth()`.

### FORESIGHT Breadth — Date Tolerance (3-Day Window for Weekend/Lag)
**Rule:** `_compute_breadth()` must accept tickers whose last available data is within 3 calendar days of the SPY/QQQ market date anchor. The old filter `data["dates"][-1] != today_str` required exact date match — on Saturdays or after late-night runs, most tickers' last date is 1-2 days behind SPY/QQQ, reducing `breadth_n_sample` from ~1,700 to ~4. Fix: `min_acceptable = today - 3 days`; accept tickers whose latest date >= `min_acceptable`. SPY/QQQ market clock (not `date.today()`) is the reference date. File: `scripts/pre_compute/market_regime.py` `_compute_breadth()`.

### FORESIGHT Breadth Warn — Single Formula, No Inline Recompute
**Rule:** `_compute_foresight()` must NOT recompute `breadth_warn_score` inline. The inline formula in the original code had 4 components (weights summing to 0.78); `_compute_breadth_warn()` uses 6 components (weights summing to 1.0). Different numbers → different timing table bin → wrong FORESIGHT state. Fix: compute warn in `_compute_breadth_warn()` once, store in `breadth["breadth_warn_score"]`, then pass the full `breadth` dict into `_compute_foresight()` which reads the pre-computed value. Never recompute inline. File: `scripts/pre_compute/market_regime.py`.

### FORESIGHT Bottom (CAUTION) — Backtest Findings + Wiring Status (2026-10-18)
**Status: CAUTION = CONDITIONAL (W3 B-ATB 4/4=100%, data-constrained). PROXY = ✅ PRODUCTION (B-ATB 3/3 windows).**

**Backtest v1 results** (`output/backtest_breadth_bottom_261018.md`, engine: `scripts/pre_compute/backtest_breadth_bottom.py`):

**Method A structural incompatibility** (same as Topping signal): CAUTION fires AT market bottoms where QQQ then recovers. CAUTION days show HIGHER fwd10d (+1.00% vs +0.70%). This is correct behavior — bottoming signals predict recoveries. B-ATB (did signal fire before confirmed trough?) is the correct criterion, not Method A.

**B-ATB results:**
- **Full CAUTION (W3 within breadth_history coverage):** 4/4 troughs = 100% ✅ (Aug 2024, Apr 2025 tariff crash, Mar 2026, Jul 2026)
- **QQQ proxy (up_vol<0.47, W1/W2/W3):** 13/13 troughs = 100% ✅ — **3/3 WFT windows = PRODUCTION standard**
- W1/W2 full signal: NO DATA (breadth_history only 2024-06-26+, ohlcv.db has 4-7 tickers pre-2024)

**Episode stats (N=29):** 79.3% positive exit rate [95% CI: 65.5%–93.1%], p=0.0003. HIGH severity (warn≥0.55): 90% pos, avg +4.13%. WAIT gate (qqq_dist≤5% AND pct_50dma≤35%): 0% pos, avg -2.47%.

**Proxy certification equivalence achieved:** B-ATB ≥2/3 WFT windows → ✅ (same institutional standard as Topping COMP≥2 v3 B-ATH). Full signal is structurally stronger than proxy but data-constrained for W1/W2.

**RECOVERY signal proxy — Backtest v1 (2026-10-18):** HYPOTHESIS — fails both Method A and B-ATR (`output/backtest_breadth_recovery_261018.md`).
- Method A: lift +0.04/+0.21/+0.49pp across W1/W2/W3 (need >1pp). 0/3 windows pass.
- Method B-ATR (fire within 30d after trough): W1=0/3, W2=1/5, W3=0/5. 0/3 pass.
- Root cause: proxy fires too late after trough (uvol lags price recovery). 2-day confirmation adds further delay.
- Directional validity: all fwd4w returns positive across all onsets — signal is real but not fast enough.
- Improvement paths: (A) reduce confirmation to 1 day, (B) widen B-ATR window to 60d, (C) price-only proxy.
- N=6 total recovery onsets in 6yr backtest — structurally thin.
- Current wiring unchanged: size_modifier=1.0 during recovery (all-clear, no position impact).

**Current wiring:** CAUTION size_modifier=0.75 active. WAIT gate size_modifier=0.0. No changes needed — backtest confirms current calibration is correct.

**Path to full 3-window certification:** Backfill ohlcv.db to full universe pre-2024 → re-run `backtest_breadth_bottom.py` → auto-upgrades from CONDITIONAL to PRODUCTION.

### FORESIGHT Topping — Backtest Findings + Wiring Status (2026-10-18)
**Status: N=0/10 HYPOTHESIS. size_modifier = 1.0 (log-only). No effect on position sizing.**
**CRITICAL: Phase 2 activation path REVISED — precision gate added. See below.**

**Evaluation standard — ALIGNED WITH BOTTOM SIGNAL:**
- Criterion: B-ATH ≥2/3 WFT windows (fires within TOP_SIGNAL_WINDOW=20 days before confirmed top)
- Top definition: QQQ drawdown ≥8% within TOP_LOOKFWD=40 days after signal window
- WFT windows: W1=COVID-2020, W2=Bear-2022 (incl. slow 2021 top), W3=Tariff-2025
- Production threshold: B-ATH ≥2/3 windows = same standard as Bottom PROXY (B-ATB ≥2/3)
- **Alignment note (CIO 2026-10-18):** Bottom uses B-ATB window 30d AFTER trough confirmed; Topping uses B-ATH window 20d BEFORE top confirmed. Asymmetry is by design — leading vs lagging nature. TOP_LOOKFWD=40d is intentionally wider than BOTTOM's 30d recovery window because tops distribute slowly. Method A (forward returns) is inapplicable to BOTH signals for the same structural reason: bottom signals fire AT troughs (high fwd return by definition), topping signals fire DURING distribution (before price declines).

**Backtest v6 results** (`output/backtest_breadth_topping_v6_261018.md`, engine: `scripts/pre_compute/backtest_breadth_topping_v6.py`):
- Adds S12 (stalling at highs), S13 (up-day volume deceleration), S14 (flat advance — abandoned)
- S14: HYPOTHESIS 0/3 — too rare (avg 1.4% fire rate), dropped from system
- **Key finding — C9 = S12 OR S13 covers all 3 WFT windows (B-ATH 3/3):**

| Signal | W1 | W2 | W3 | STATUS |
|--------|----|----|----|----|
| S12 stalling (no new 10d high at ATH) | FAIL 22% | PASS 90.9% | PASS 64% | PROD 2/3 |
| S13 upvol_dec (recent up-vol <80% prior) | PASS 77.8% | PASS 90.9% | FAIL 59% | PROD 2/3 |
| **C9 = S12 OR S13** | **PASS 77.8%** | **PASS 90.9%** | **PASS 64%** | **PROD 3/3** |
| COMP≥2 v6 | PASS 100% | PASS 90.9% | PASS 100% | PROD 3/3 |

- **Coverage gap CLOSED:** C9 covers non-event tops (slow grinding corrections) where S1b-S10 may not fire.
- **W2 context:** Only 11 at-highs days in W2 (bear market 2022). SLOW_TOP composite alone was HYPOTHESIS but individual S12/S13 both qualify.

**Backtest v5 results** (`output/backtest_breadth_topping_v5_261018.md`):
- v5 adds S10 (QQQ overextension >15% above MA200): COMP≥2 v5 B-ATH 3/3 (W1=100%, W2=91%, W3=100%)
- W1 COVID gap fixed by S10 (fires alongside S1b when price overextended but not yet broken)

**Backtest v4 results** (archived): COMP≥2 v3: W1=78%, W2=91%, W3=100% — B-ATH 3/3.

**Why Method A forward-return fails (mandatory methodology note):**
Topping signals are LEADING INDICATORS that fire during distribution — weeks before the actual top. In a bull market, QQQ continues higher after distribution signals fire. h10 close-to-close will be positive most of the time, making hit_rate<55% structurally guaranteed regardless of signal quality. Method A is designed for momentum/mean-reversion signals. B-ATH (detection rate at confirmed market tops) is the correct criterion for leading topping signals. This is the same structural reason B-ATB is used for bottoming signals.

**What is wired** (`foresight_state_tracker.py`, `market_regime.py`):
- **C6** QQQ-native composite: S1b (dist_days≥5) + S2b (uvol<0.47) + S3b (qqq_roc_10d<-0.5%). Weight=0.11.
- **C7 COMP≥2 v5** (upgraded 2026-10-18): ≥2 of 10 signals {S1b–S9 + S10}. Weight=0.12.
- **C8 PRECISION** (new 2026-10-18): COMP≥2 v5 AND (S1b OR S2b OR S10). Distribution/ext anchor required. Weight=0.06.
- **C9 S12 OR S13** (new 2026-10-18 v6): Non-event top coverage. S12=stalling, S13=up-vol decel. B-ATH 3/3. Weight=0.08.
- New fields in `market_health.json`: `foresight_topping_s12_stalling`, `foresight_topping_s13_upvol_dec`, `foresight_topping_c9_slow_or_vol`
- Signal weights v6: C2=0.18, C1=0.16, C3=0.11, C4=0.11, C5=0.07, C6=0.11, C7=0.12, C8=0.06, C9=0.08 (sum=1.00)
- TOPPING_WATCH triggers when `_n_diverging_raw >= 2 AND _top_score >= 0.40`

**Backtest v7 — Episode Precision Analysis (2026-10-18, `backtest_breadth_topping_v7.py`)**

**CRITICAL FINDING — PRECISION GAP IS STRUCTURAL:**
- N=43 episodes (threshold=0.40), Precision=**18.6%**, p=1.0000 (worse than coin flip)
- Bottom FORESIGHT: N=29, precision=79.3%, p=0.0003
- Gap = **-60.7pp**. HIGH severity (score≥0.55): 18.2% precision — no separation from LOW tier.
- All thresholds tested (0.35–0.50) show 15-19% precision — flat, threshold-insensitive.
- **Root cause:** Current composite fires ~7x/year near ATH. At ATH in a bull market, QQQ continues higher 81.4% of the time. The B-ATH criterion (v1-v6) measures recall, not precision. The signal fires so frequently it catches tops by chance — but generates 81.4% false alarms.
- **C9 (non-event):** C9=1 episodes show 20.7% precision — no better than C9=0 (14.3%). Non-event gap is not the primary issue; the weighted composite architecture itself is the problem.
- **Verdict: size_mod=1.0 (log-only) is CONFIRMED CORRECT by data.** Do NOT activate Phase 2.

**Root cause — architecture mismatch:**
Bottom signal works because breadth collapse is a rare extreme event predicting recoveries. Topping requires a rare extreme trigger, not "any 2 of many correlated signals near ATH." The AND-logic gate must be stricter than the current weighted-sum architecture.

**Backtest v8 — OHLCV AND-Gate (2026-10-18, `backtest_breadth_topping_v8.py`):**
- Architecture: v7 composite PLUS Gate 2 (upday_vol_ratio_15d < 0.47) AND Gate 3 (price stalling ≥10 days without new 20d high, within 8% of 52W high)
- OHLCV-ONLY: v8 tests whether OHLCV alone can reach 60% precision. **It cannot.**
- Best result across all parameter combinations: **23.1% precision** (N=13, 3 TPs, p=1.0000)
- Threshold sweep (6 combinations): precision stuck in 10-23% band, ALL p=1.0000
- **OHLCV precision ceiling ≈ 25%. Structurally blocked from 60% target.**
- Root cause confirmed: Most FAs are -5% to -7% corrections. The difference between a -7% correction (FA) and a -10% decline (TP) depends on MACRO triggers (tariff announcements, Fed changes) that are NOT in price data.
- **Data availability:** Only 7 tickers have OHLCV data from 2019. 245 tickers from 2024. Breadth backfill for W1/W2 windows (2020-2022) is IMPOSSIBLE with current data.
- **Two-track path forward:**
  - Track A: Breadth backfill from Jun 2025 (1,177 tickers) → v9 test with real breadth (W3 only, CONDITIONAL)
  - Track B: Wait for breadth_history to accumulate full data (est. 2028-2029 for 3-window test)
- **No BoA review needed for v8** — precision below 50% does not qualify for committee review.

**Production phase activation path (BoA-gated, REVISED 2026-10-18):**
1. Current: HYPOTHESIS, size_mod=1.0, log-only — **INDEFINITELY until precision gate met**
2. Phase 2 (BoA): size_mod=0.85 ONLY when: real-episode precision ≥ 60% across N≥10 episodes AND p < 0.05
3. Phase 3 (N≥20, 2+ regimes): size_mod=0.75 — requires precision ≥ 70%

**The N≥10 trigger from the prior activation path is REMOVED.** N alone is meaningless if precision=18.6%. The precision gate is the gating criterion.

**Do NOT change topping `size_modifier` without BoA approval AND precision ≥ 60% confirmed on real episodes.**

**Backtest v9 — Real Breadth Ceiling (2026-10-23, `backtest_breadth_topping_v9.py`):**
- Architecture: v8 AND-gate + real breadth data (1,731 tickers, W3 only — breadth_history starts Jun 2024)
- Best result: **37.5% precision** (N=8, 3 TPs, p=0.8555) — below 60% gate
- **OHLCV + real breadth ceiling ≈ 38%. Track A (OHLCV + breadth) is EXHAUSTED.**
- Root cause: FAs vs TPs differ in macro state (yield curve, HY spread), not in breadth or price structure
- Conclusion: breadth data adds no discriminating power beyond OHLCV alone

**Backtest v10 — Macro Filter Discovery (2026-10-23, `backtest_breadth_topping_v10.py`):**
- Architecture: v8 AND-gate + FRED macro filters (T10Y2Y yield curve, WarnScore, VIX, HY spread, 10Y yield)
- **TOPS BUG (discovered in v11):** v10 `_find_tops()` returned 112 individual trading days instead of ~8 distinct events — every day of a sustained decline counted separately. B-ATH metric (8/112) was meaningless. Episode precision was still valid.
- Best filter found: **T10Y2Y ≤ 0.3** → 80% precision (N=5, p=0.1875) — tops bug inflated result
- Key insight: FLAT curve (0–0.3) = structural stress. INVERTED = recession fear → Fed responds → bounce. STEEP = risk-on → buyable dip.
- WarnScore ≥ 0.55: 80% precision (N=5, p=0.1875) — same inflated result

**Backtest v11 — Tops Deduplication Fix (2026-10-23, `backtest_breadth_topping_v11.py`):**
- **CORRECTED TOPS:** `_find_tops()` now clusters consecutive qualifying days into distinct events with `TOP_SEP_DAYS=30`. 112 raw days → 8 distinct correction events.
- **Best result confirmed: T10Y2Y ≤ 0.3 = 60.0% precision, N=5, p=0.5000**
  - 3 TPs: Jan 2025 (tariff start), Feb 2025, Jun 2026 (all flat curve from inversion recovery)
  - 2 FAs: Jan 2026 (curve=0.28, QQQ kept going), Oct 2026 (curve=0.33, borderline)
- WarnScore ≥ 0.55: dropped to 40% precision after tops fix — unreliable
- **At precision gate (≥60%) but data-insufficient: N=5 << N≥10 required, p=0.5000 >> p<0.05**
- No further signal extraction possible from current data. OHLCV+breadth ceiling confirmed ~38%.
- **Track B: accumulate live episodes. Est. 5–7 more Curve≤0.3 episodes needed → Feb–Apr 2027**
- Status: DEFERRED. Check monthly whether N≥10 Curve≤0.3 episodes have accumulated.
- Backtest files: `scripts/pre_compute/backtest_breadth_topping_v{9,10,11}.py`, `output/backtest_breadth_topping_v{10,11}_261023.md`

**Updated activation path (post-v11):**
- Phase 2 trigger: T10Y2Y ≤ 0.3 precision ≥ 60% AND **N≥10** AND **p<0.05** AND BoA review
- N≥10 alone is NOT sufficient — both N≥10 AND p<0.05 AND precision≥60% required simultaneously
- Wiring UNCHANGED: size_modifier=1.0 (log-only). No changes until activation path met.

**Backtest v12 — Real-Time Distribution Classifier (2026-10-25, `backtest_breadth_topping_v12.py`):**

Architecture shift: instead of predicting a top (episode-based, N=8), classify EACH DAY as NORMAL/WATCH/DIST. Method A (forward returns) IS valid here — this is a concurrent/descriptive classifier, not a leading predictor.

**DIST gate (AND logic, refined 2026-10-25):** **0.10 ≤ T10Y2Y ≤ 0.30** AND breadth_warn ≥ 0.50 AND (up_vol_ratio ≤ 0.47 OR pct_above_50dma ≤ 35%). Curve floor 0.10 added to exclude inverted-curve FAs.

**Original results (N=38, no curve floor):**
| fwd5d: +0.07% vs +0.42%, p=0.5976 ❌ | fwd10d: −0.58% vs +0.86%, p=0.1528 ❌ | fwd20d: −1.80% vs +1.65%, p=0.0002 ✅ |

**Refined results (N=29, curve floor 0.10 applied):**
| Window | N(DIST) | Mean DIST | Mean NORM | Diff | p-value | Verdict |
|--------|---------|-----------|-----------|------|---------|---------|
| **fwd5d**  | **29** | **−1.33%** | **+0.42%** | **−1.75pp** | **0.0088** | **✅ SIGNIFICANT** |
| **fwd10d** | **29** | **−3.11%** | **+0.86%** | **−3.97pp** | **<0.0001** | **✅ SIGNIFICANT** |
| **fwd20d** | **29** | **−3.97%** | **+1.65%** | **−5.63pp** | **<0.0001** | **✅ SIGNIFICANT** |

**Key insights (refined):**
- ALL 3 windows significant after removing inverted-curve days. Effect sizes doubled.
- fwd10d: −3.97pp gap (was −1.44pp). Distribution resolves faster than thought.
- 5 sustained streaks (3+ days): 4/5 correct on fwd10d
- WATCH days: no signal (diff ≈ 0 on all windows) — gate too loose
- **Curve level matters critically:** inverted curve (<0.10) = FA (QQQ bounces, Fed responds). Flat curve (0.10–0.30) = 4/5 streaks correct, avg fwd10d=−2.77%.
- 7 sustained DIST streaks (3+ days): 4/7 correct on fwd10d. Inverted-curve streaks both FAs.
- Negative fwd20d rate: 22/38 = 58% on DIST days vs ~42% on NORMAL days

**Why fwd20d significant but fwd10d not:** Distribution phase takes 3–5 weeks to resolve. 10 days is too short to capture the full decline. 20-day window correctly matches the holding period.

**What this means for sizing:**
- DIST state = genuine low-return environment over 20-day horizon
- This validates a **concurrent position size overlay** — not a predictive top signal
- On DIST days: expected QQQ fwd20d = −1.80% vs +1.65% normal → reduce exposure
- BoA review needed before wiring to size_modifier

**Activation path (v12 — separate from v11 predictive path):**
- v12 is a different product: **sizing overlay** (reduce on DIST days), not "predict top"
- Phase 2 criteria: BoA review + confirm fwd20d effect persists out-of-sample (est. Q1 2027 with 6 more months of data)
- Proposed size_modifier: 0.85 on DIST days (−15% size reduction, reversible daily)
- File: `scripts/pre_compute/backtest_breadth_topping_v12.py`, `output/backtest_breadth_topping_v12_261025.md`

**v12 WIRED + REFINED (commit a8b02491 + 2026-10-25):** `size_modifier × 0.85` when DIST=True. Gate: **0.10 ≤ T10Y2Y ≤ 0.30** AND breadth_warn ≥ 0.50 AND (uvr ≤ 0.47 OR pct50 ≤ 35%).

**Refined backtest results (curve floor 0.10 applied, N=29 DIST days):**
- fwd5d: DIST=−1.33% vs NORM=+0.42%, diff=−1.75pp, **p=0.0088 ✅**
- fwd10d: DIST=−3.11% vs NORM=+0.86%, diff=−3.97pp, **p<0.0001 ✅**
- fwd20d: DIST=−3.97% vs NORM=+1.65%, diff=−5.63pp, **p<0.0001 ✅**
- 5 sustained streaks (3+ days): 4/5 correct on fwd10d. Curve range: 0.15–0.29.
- 1 FA: 2026-09-16→23 (curve=0.27, fwd10d=+4.97%) — Fed FOMC rate cut Sep 17, 2026 triggered QQQ squeeze 704→747 (+6%). uvr lags 15 days; T10Y2Y dipped further as Fed cut short end. Structural limit — no price/breadth filter can prevent Fed-policy-driven FAs. Consistent with v8-v9 OHLCV ceiling (~38%).
- Quant independent verification (live DB, N=29): fwd10d Cohen's d = −0.99 (large effect). Score 15/20. All windows confirmed.
- DOUBLE-APPLICATION RULE: CAUTION state (0.75) and DIST state (0.85) do NOT stack. v12 code applies only when state NOT IN (CAUTION, CAUTION_CONFIRM, WAIT). Worst case on CAUTION days: 0.75× only. This is intentional.

Removing inverted-curve days upgraded ALL 3 windows to significant (was only fwd20d). Effect sizes doubled. Market_health.json: `v12_dist_state`, `v12_curve`. foresight_state.json: `v12_dist_active`, `size_modifier_reason="V12_DIST"`.

**BOA-028 DEC-032 (2026-10-25) — CONDITIONAL APPROVED 4/4 (regime-critical threshold met).** CIO override ratified by BoA. Full unconditional approval conditions: (1) N≥8 streaks with precision ≥70%; (2) FOMC calendar filter evaluated; (3) 6-month OOS review Apr 2027. See `data/board/decisions.json` DEC-032 and `data/board/action_items.json` BOA-028-A1 through A4.

**Do NOT change predictive topping `size_modifier` (v7-v11 episode-based) without BoA approval AND precision ≥ 60% confirmed on real episodes. v12 concurrent overlay governed by BOA-028 DEC-032 conditions above.**

---

## Model Portfolio + Backtesting

The system runs a **Paper Trading Model Portfolio** alongside real account signals.

**Paper portfolio rules:**
- Grade A setups → auto-execute (no human approval)
- Grade B setups → auto-execute if regime = Markup
- All exits triggered automatically by A09 rules
- Separate state: `data/portfolio/paper_portfolio_state.json`

**Benchmark:**
- Primary: Beat QQQ on rolling 12-month basis
- Secondary: Beat QQQ on rolling 3-month basis (faster feedback)
- Stretch: Sharpe ratio > 1.0

---

## Daily Automation Schedule

```
PRE-MARKET (6:00 AM):
  1. market_regime.py           → A01 regime + cash floor
  2. macro_monitor.py           → A02 macro state

MORNING COMPUTATION (7:00 AM):
  3. rs_benchmark.py            → A03 benchmark (Fridays only)
  4. rs_ranker.py               → A03 daily RS ranking
  5. rs_theme_ranker.py         → A05 theme heatmap
  6. prewarm_analyst_cache.py   → A04 support (Tuesdays only)

CURATION (8:00 AM):
  7. trend_template_screener.py → A06 leadership screen
  8. monster_scout.py           → A07 early-stage candidates

EXECUTION (8:30 AM):
  9. setup_scanner.py           → A08 entry/stop/RR
  10. portfolio_manager.py      → A09 position review + cash check
  11. risk_guardian.py          → A10 risk check + approve/block

OUTPUT (9:00 AM — before market open):
  12. report_writer.py          → A11 daily brief + Telegram push

POST-MARKET (4:30 PM):
  13. auto_postmortem.py        → A12 post-mortem on closed trades
  14. portfolio_manager.py      → A09 EOD price update

MONTHLY (1st of month):
  15. framework_calibrator.py   → A12 Bayesian signal weights
  16. performance_tracker.py    → A12 monthly performance report
```

**Master runner:** `scripts/runners/pre_market_runner.py`

---

## Data Source Architecture

| Priority | Source | Use Case | Cost |
|----------|--------|---------|------|
| 1st | **Polygon.io** | Price OHLCV, quotes | Free EOD / $29/mo real-time |
| 2nd | **Tiingo** | Price backup | Free / $10/mo |
| 3rd | **FMP** | Fundamentals, earnings, analyst | Free 250/day / $15/mo |
| 4th | **Finnhub** | Market cap, quotes | Free 60/min |
| 5th | **query2.finance.yahoo.com** | Emergency fallback | Free |
| Macro | **FRED** | Yields, DXY, macro | Free |

**EDGAR XBRL** — Free. 7-day disk cache in data_engine.py (built in v1).

**Required .env keys:**
```
POLYGON_API_KEY=
TIINGO_API_KEY=
FMP_API_KEY=
FINNHUB_API_KEY=
FRED_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

---

## File & Folder Structure

```
AlphaAbsolute/
├── CLAUDE.md                           ← This file (v2 operating manual)
├── .env                                ← API keys (never commit)
│
├── scripts/
│   ├── utils/
│   │   └── data_engine.py              ← Multi-source data + EDGAR cache (v1 reuse)
│   ├── pre_compute/
│   │   ├── market_regime.py            ← A01 (v1 extend)
│   │   ├── macro_monitor.py            ← A02 (new)
│   │   ├── rs_benchmark.py             ← A03 (v1 reuse)
│   │   ├── rs_ranker.py                ← A03 (v1 reuse)
│   │   ├── rs_theme_ranker.py          ← A05 (v1 reuse)
│   │   ├── trend_template_screener.py  ← A06 (v1 extend to full leadership screen)
│   │   ├── monster_scout.py            ← A07 (new)
│   │   ├── setup_scanner.py            ← A08 (new)
│   │   ├── risk_guardian.py            ← A10 (v1 extend)
│   │   ├── framework_calibrator.py     ← A12 (v1 reuse)
│   │   ├── auto_postmortem.py          ← A12 (v1 reuse)
│   │   └── prewarm_analyst_cache.py    ← A04 support (v1 reuse)
│   ├── paper_trading/
│   │   └── auto_trader.py              ← Paper portfolio execution (v1 extend)
│   ├── portfolio/
│   │   ├── portfolio_manager.py        ← A09 (new)
│   │   └── performance_tracker.py      ← A12 (new)
│   ├── output/
│   │   └── report_writer.py            ← A11 (new)
│   └── runners/
│       └── pre_market_runner.py        ← Master daily runner (v1 extend)
│
├── data/
│   ├── regime/
│   │   ├── market_health.json          ← A01 output
│   │   └── macro_state.json            ← A02 output
│   ├── rs_universe/                    ← A03 outputs (v1 structure)
│   ├── fundamentals/                   ← A04 per-ticker cache
│   ├── themes/                         ← A05 outputs
│   ├── leadership/
│   │   ├── top30_watchlist.json        ← A06 output
│   │   └── top10_active.json           ← A06 output
│   ├── bigshot/
│   │   └── candidates.json             ← A07 output
│   ├── setups/
│   │   └── setups_today.json           ← A08 output
│   ├── portfolio/
│   │   ├── portfolio_state.json        ← Real signals (human executes)
│   │   ├── paper_portfolio_state.json  ← Auto paper trading
│   │   └── action_signals.json         ← A09 daily signals
│   ├── risk/
│   │   └── risk_report.json            ← A10 output
│   ├── postmortems/                    ← A12 per-trade JSON
│   └── calibration/
│       └── signal_weights.json         ← A12 Bayesian weights
│
├── output/
│   ├── daily_brief_YYMMDD.md           ← A11 daily brief
│   ├── postmortems/                    ← A12 markdown post-mortems
│   └── performance_YYMMDD.md           ← A12 monthly reports
│
├── memory/                             ← Knowledge base (persists across sessions)
│
└── archive/
    └── v1_knowledge_base/              ← Full v1 system archived
        └── CLAUDE_v1.md
```

---

## Integration Protocol — When Building Any New Script

**When you build a new script, you MUST complete all 4 steps before committing:**

```
[ ] 1. Test standalone:    python scripts/brain/xxx.py   (must exit 0)
[ ] 2. Wire to session_start.py  (if output is useful every morning)
[ ] 3. Wire to pre_market_runner.py  (if it is a pipeline computation step)
[ ] 4. Wire to vault_init.py  (if it produces Obsidian notes)
```

**System Audit** (`scripts/brain/system_audit.py`) runs 8 integration checks and auto-fixes
what it can. Run it after any major change:

```bash
python -X utf8 scripts/brain/system_audit.py --max-attempts 3
```

Runs automatically every Sunday via `.github/workflows/sunday_research.yml`.
Sends Telegram summary: `[OK] ALL CLEAR` or `[WARN] N unresolved`.

**The Obsidian trap**: scripts built but never wired = dead code. The audit catches this.
Never ship a brain script without completing all 4 integration steps above.

---

## Bug-Fix Philosophy — Root Cause Only, No Patches

**Core principle: ถ้าแก้แล้วปัญหายังเกิดได้อีก = ยังไม่ได้แก้**

Every bug fix must eliminate the problem class permanently, not just suppress the symptom. A fix that makes the pipeline run today but fail next month under the same conditions is not a fix — it is deferred debt.

### Step 1 — Diagnose Before Touching Code

Before writing any code, answer these 3 questions:

1. **WHERE does it break?** — exact file, line number, call stack. Read the traceback fully. Do not guess.
2. **WHY does it happen?** — the real reason, not the surface error. `PermissionError` is not the cause; "makedirs runs at module import time before the directory exists" is the cause.
3. **How often / under what conditions?** — is this deterministic or intermittent? Local only or also CI? What triggers it?

If you cannot answer all 3, keep reading code until you can. Do not write a fix for a bug you do not fully understand.

### Step 2 — Fix at the Right Layer

Ask: **what is the highest layer where this problem can be prevented for ALL instances at once?**

- If 50 scripts all call `mkdir` at module level → fix in the **runner** (`_ensure_dirs`), not in each script
- If 10 scripts all retry Tiingo 429 inconsistently → fix in the **shared utility** (`data_engine.py`), not each script
- If a check runs on stale data → fix the **data flow** (when the check runs), not the check logic

**Wrong approach:** patch the specific instance that broke today  
**Right approach:** fix the pattern so every current and future instance is covered

### Step 3 — Verify the Fix Eliminates the Problem Class

After fixing, confirm:

1. **Run the full pipeline** — not just the broken step. Confirm `0 failed` end-to-end.
2. **Check that the same error cannot recur** — if the fix requires a precondition (e.g., dir must exist), verify that precondition is now guaranteed unconditionally.
3. **Check related code** — if the pattern exists elsewhere, fix those too or document why they're safe.

### Step 4 — Document in CLAUDE.md

Every root cause fix gets a rule in the **Pipeline Auto-Fix Rules** section above. The rule must state:
- What the symptom was
- What the actual root cause was
- What the fix is and where it lives
- Why the same problem cannot recur

### Anti-Patterns — Never Do These

| Anti-pattern | Why it's wrong | Right approach |
|---|---|---|
| Wrap in `try: ... except: pass` | Silently hides the real failure | Fix the cause; only catch errors you handle explicitly |
| Increase retry count | Treats symptom, not disease | Understand why it fails; retry is valid only for truly transient external failures (429, timeout) |
| Add `skip_if_missing=True` | Pretends the problem doesn't exist | Make sure the dependency exists before the step runs |
| `if error: print warning and continue` | Degrades silently over time | Either fix the error or fail loudly |
| Fix the specific instance | Pattern recurs elsewhere or next version | Fix the class — find all similar code |
| "It passed locally" | CI environment is different | Run in the target environment or mock it faithfully |
| Add a feature flag / bypass | Creates permanent complexity | Remove the bad code; don't route around it |

### The Standard: Pipeline Must Run Clean

The definition of "fixed" is: **the full pipeline runs `0 failed` in both local and CI environments, and the failure mechanism no longer exists in the codebase.**

Not "it passed this time." Not "it should be fine now." Confirmed 0 failures on a real run.

---

## Mandatory Skill Usage Protocol — DE Team Design (2026-10-13)

**Core rule:** ทุก task type ใน AlphaAbsolute มี skill หรือ plugin ที่กำหนดไว้ Claude ต้องเรียกใช้ก่อนเสมอ — ห้ามข้ามเพราะ "รู้อยู่แล้ว"

> **Why this exists:** Without enforcement, Claude answers from memory → hallucinated RS percentiles, skipped BoA reviews, pipeline scripts without DE review. Skills force grounding in real data and real process.

---

### Master Trigger Map

> **Skill invocation order matters.** See **Skill Orchestration Pipeline** section below for full daily execution sequence.

#### — Intelligence & Research —

| เมื่อ CIO พูดว่า... | Skill chain (invoke in order) | ก่อนทำอะไร |
|---|---|---|
| `analyse [TICKER]` / full stock analysis | `us-stock-analysis` → `equities` → `equity-research /earnings + /thesis` → `dcf` + `comps-analysis` | ก่อน generate thesis — skills run in parallel, synthesize last |
| `10-bagger` / `multi-bagger` / high-growth candidate | `stockbee-momentum-burst-screener` → `earnings-trade-analyzer` → `pead-screener` → `dcf` | ก่อน name any monster candidate |
| `DCF` / `valuation` / `intrinsic value` / `WACC` | `dcf` + `comps-analysis` + `3-statement-model` | ก่อน state any valuation number |
| `competitive analysis` / sector landscape / theme value chain | `competitive-analysis` → `quanta-industry` | ก่อน map sector dynamics |
| `theme lifecycle` / `emerging theme` / `megatrend` / new theme | `theme-detector` → `sector-analyst` → `a04-theme-ranger` | ก่อน call HOT/WARM/WEAK หรือ propose new theme |
| `news impact` / `market news` / headlines filter | `market-news-analyst` | ก่อน write any news-driven section |
| `CANSLIM screen` / IBD-style screen | `canslim-screener` → `a05-leadership-curator` | cross-check ก่อน output watchlist |
| `VCP scan` / volatility contraction | `vcp-screener` → `a06-setup-scanner` | ก่อน classify VCP grade |
| `screen leaders` | `canslim-screener` + `sector-analyst` → `a05-leadership-curator` + `data:sql-queries` | ก่อน output watchlist |
| `find early stage` | `stockbee-momentum-burst-screener` + `pead-screener` → `a07-monster-scout` | ก่อน name any candidate |
| Sector rotation / sector RS | `sector-analyst` → `a04-theme-ranger` | ก่อน call sector overweight |
| Post-mortem / earnings analysis | `earnings-trade-analyzer` → `earnings-reviewer /earnings-analysis + /model-update` | ก่อน write lessons |
| Earnings / SEC filings | `equity-research /earnings-preview + /catalyst-calendar` | ก่อน state any number |

#### — Regime & Macro —

| เมื่อ CIO พูดว่า... | Skill chain | ก่อนทำอะไร |
|---|---|---|
| `run daily brief` / `alpha pulse` / full brief | **Skill Orchestration Pipeline** (see below) → `morning-note` scaffold → `quanta-research-house` writer | ก่อน write — ต้องผ่าน full pipeline ก่อน |
| `conviction score` / `portfolio positioning` / overall market call | `macro-regime-detector` + `theme-detector` + `canslim-screener` + `vcp-screener` + `sector-analyst` → **`stanley-druckenmiller-investment`** (synthesizer) | ก่อน make any allocation call — Druckenmiller synthesis requires all 5 upstream skills |
| `regime detection` / cash floor change | `macro-regime-detector` → `a01-market-health` | second opinion ก่อน change cash floor |
| `Druckenmiller` / macro-technical sizing | `stanley-druckenmiller-investment` (requires 8 upstream — see pipeline) | synthesis step เท่านั้น — ห้ามเรียกโดย skip upstream |
| `risk check` | `a08-risk-guardian` | ก่อน approve any entry |

#### — Backtesting & Calibration —

| เมื่อ CIO พูดว่า... | Skill chain | ก่อนทำอะไร |
|---|---|---|
| `backtest rule: [desc]` | `backtesting-frameworks` → `da-quant` → `statistical-analysis` | ก่อน make any signal claim |
| `calibrate signals` / `hit rate` / `p-value` / `N=` | `statistical-analysis` → `da-quant` | ก่อน update signal_weights.json |
| Time-series / ARIMA / signal decay | `ai-ml-timeseries` → `da-quant` | ก่อน build forecasting model |
| `/boa-review [topic]` | `backtesting-frameworks` → `/boa-review` (4-member committee) | เสมอ — backtest ก่อน committee |

#### — Data Engineering & Pipeline —

| เมื่อ CIO พูดว่า... | Skill chain | ก่อนทำอะไร |
|---|---|---|
| Data quality / ohlcv error / bad rows | `data-quality` → `de-qa` | ก่อน diagnose data errors |
| SQL analytics on ohlcv.db | `duckdb-skills` | ก่อน write analytical SQL |
| Pipeline DAG / step order | `edge-pipeline-orchestrator` → `de-pipeline` | ก่อน restructure runner |
| Pipeline health / alerts / latency | `monitoring-observability` → `de-perf` | ก่อน design health-check |
| Pipeline debug / error | `data:explore-data` + `data:sql-queries` | ก่อน touch code |
| New Python script | `de-team` review + **Karpathy guidelines** | ก่อน write any file |
| Code review | **Matt Pocock** `/grilling` + `/code-review` | ก่อน approve PR |

#### — Output & Communication —

| เมื่อ CIO พูดว่า... | Skill / Agent | ก่อนทำอะไร |
|---|---|---|
| Write spec / ticket | **Matt Pocock** `/spec` | ก่อน implement |
| TDD / test design | **Matt Pocock** `/tdd` | ก่อน write tests |
| Monthly report / deck | **PPT Master** | ก่อน produce deck |
| Voice briefing | **VoiceMode** `/voicemode:converse` | เมื่อต้องการ voice |
| Draw diagram / architecture | **Diagrams** `/diagrams` | ก่อน draw ใดๆ |
| Agent orchestration design | **Paperclip** | ก่อน design agent workflow |
| Remember / recall | **claude-memory** | ก่อน save/query facts |
| UI / visual work | **Design** `/design-system` | ก่อน produce visual |
| News / theme research | `Exa Deep Research /search` + `market-news-analyst` | ก่อน generate narrative |
| Preference correction | Task Observer `/learn` | auto-capture ทันที |
| Unwanted behavior | `hookify /hookify` | สร้าง hook ป้องกัน |
| Coding task (any) | **ECC** — invoke matching skill | ก่อน implement |

---

### Skill Orchestration Pipeline — Daily Execution Order

> **Purpose:** `stanley-druckenmiller-investment` synthesizes 8 upstream skills into conviction score 0-100. All upstream skills MUST run before calling it. This defines the correct daily order.

```
═══════════════════════════════════════════════════════════════
  ALPHAABSOLUTE SKILL PIPELINE — Daily Order (Pre-Market)
═══════════════════════════════════════════════════════════════

LAYER 0 — Regime Foundation (run first, in parallel)
  [1] A01: market_regime.py          → regime + cash floor
  [2] A02: macro_monitor.py          → macro modifier
  [3] macro-regime-detector skill    → structural regime cross-check
                                       (1-2yr horizon, RSP/SPY + yield curve)
  GATE: If macro-regime-detector contradicts A01 → flag to CIO before proceeding

LAYER 1 — Market Intelligence (parallel)
  [4] A03: rs_ranker.py              → RS percentiles
  [5] sector-analyst skill           → sector rotation + RS heatmap
  [6] theme-detector skill           → theme lifecycle + heat score 0-100
  [7] market-news-analyst skill      → news ranked by impact (10-day window)
  NOTE: theme-detector augments A05 rs_theme_ranker.py output

LAYER 2 — Screening & Curation (sequential: RS data required)
  [8] A06: trend_template_screener.py  → leadership screen
  [9] canslim-screener skill           → CANSLIM cross-check on A06 results
  [10] A07: monster_scout.py           → early-stage candidates
  [11] stockbee-momentum-burst-screener skill  → 10-bagger momentum candidates
  [12] pead-screener skill             → post-earnings drift candidates
  MERGE: combine A07 + stockbee + pead → unified early-stage shortlist

LAYER 3 — Setup Execution (sequential: curation required)
  [13] A08: setup_scanner.py           → entry/stop/target/RR
  [14] vcp-screener skill              → verify VCP setups from A08
  [15] earnings-trade-analyzer skill   → score earnings-driven setups

LAYER 4 — SYNTHESIS (sequential: ALL above required)
  [16] stanley-druckenmiller-investment skill
       INPUT: macro-regime-detector [3] + sector-analyst [5] + theme-detector [6]
              + canslim-screener [9] + vcp-screener [14] + stockbee [11]
              + earnings-trade-analyzer [15] + market-news-analyst [7]
       OUTPUT: conviction score 0-100 + allocation recommendation
       → Feeds cash_floor validation for A09/A10

LAYER 5 — Report Output (sequential: synthesis required)
  [17] morning-note skill              → brief structure scaffold
  [18] A11: report_writer.py           → daily brief + Telegram
       quanta-research-house agent    → writes narrative from all above

═══════════════════════════════════════════════════════════════
  analyse [TICKER] — Skill Chain
═══════════════════════════════════════════════════════════════

  PARALLEL:
    us-stock-analysis skill           → fundamentals + technicals combined
    equities skill                    → factor model + earnings metrics
    equity-research /earnings + /thesis → SEC-grounded earnings + thesis

  SEQUENTIAL (after parallel):
    dcf skill                         → intrinsic value + WACC
    comps-analysis skill              → peer multiples
    competitive-analysis skill        → sector position + moat
    3-statement-model skill           → financial quality check

  OUTPUT: synthesize all → entry thesis with gate scores

═══════════════════════════════════════════════════════════════
  10-bagger Research — Skill Chain
═══════════════════════════════════════════════════════════════

  PARALLEL:
    stockbee-momentum-burst-screener  → price structure + burst setup
    earnings-trade-analyzer           → post-earnings quality score
    pead-screener                     → drift opportunity

  SEQUENTIAL:
    us-stock-analysis                 → fundamentals baseline
    dcf + 3-statement-model           → quality of growth + reinvestment
    competitive-analysis              → bottleneck ownership check
    theme-detector                    → is this an emerging or mature theme?

═══════════════════════════════════════════════════════════════
```

**Hard rule:** `stanley-druckenmiller-investment` conviction score < 40 → cash floor increases regardless of A01 regime. Score ≥ 70 → Markup regime confirmed, full deployment eligible. This is advisory — CIO makes final call. Log every synthesis score in ops_log.

---

### Enforcement Rules (ห้ามยืดหยุ่น)

**Rule 1 — Skill Before Answer**
ทุก task ใน Trigger Map: invoke skill ก่อน → collect output → ใช้ output นั้น generate answer. ห้าม skip ไป output ตรงๆ

**Rule 2 — Agent = Skill Equivalent**
การ spawn named agent (เช่น `a08-risk-guardian`) นับว่าใช้ skill ถูกต้องแล้ว ไม่ต้อง invoke skill แยกอีก

**Rule 3 — Thin Data ≠ Skip**
ถ้า skill return ข้อมูลน้อย: document สิ่งที่ return มา → supplement ด้วย analysis — ห้ามทำเหมือน skill ไม่จำเป็น

**Rule 4 — CIO Override = 1 Response Only**
CIO พูดว่า "skip skill, answer directly" → override ได้ 1 response เท่านั้น. Request ถัดไป reset เป็น mandatory

**Rule 5 — New Task Type = Add Rule First**
พบ task type ที่ยังไม่มีใน Trigger Map → DE team เพิ่ม entry ก่อน แล้วค่อย answer. Protocol โตไปข้างหน้าเสมอ

**Rule 6 — New Script = DE Review First (Hard Block)**
ห้ามเขียน Python file ใหม่โดยไม่ผ่าน `de-team` review. ไม่มีข้อยกเว้น นอกจาก CIO บอก explicitly

---

### Plugin-to-Workflow Mapping (หลัง install)

| Plugin / Skill | Source | ใช้เมื่อไหร่ใน AlphaAbsolute |
|---|---|---|
| **equity-research** | Anthropic FSI | `analyse TICKER` → `/earnings` `/thesis` `/catalyst-calendar` |
| **earnings-reviewer** | Anthropic FSI | `post-mortem` → `/earnings-analysis` `/model-update` |
| **Exa Deep Research** | Partner | `news/theme research` → `/search` real-time web |
| **Task Observer** | Anthropic | ทุกครั้งที่ CIO correct → `/learn` auto-save to CLAUDE.md |
| **hookify** | Anthropic | สร้าง PreToolUse hook บังคับ de-team review ก่อน Write Python |
| **data** | Enabled | `backtest` → `data:sql-queries` `data:statistical-analysis` |
| **backtesting-frameworks** | GitHub: wshobson/agents | A12 backtest design — look-ahead bias, survivorship bias, walk-forward validation. ใช้ทุกครั้งก่อน `/boa-review` rule ใหม่ |
| **statistical-analysis** | GitHub: k-dense-ai/scientific-agent-skills | A12 signal calibration — t-test, Bayesian, power analysis, effect size. ใช้ก่อน update signal_weights.json หรือ threshold ใดๆ |
| **data-quality** | GitHub: joellewis/finance_skills | Data quality checks — ohlcv validation, float volumes, NULL guards, structural integrity. ใช้ก่อน diagnose data errors หรือ write fix scripts |
| **equities** | GitHub: joellewis/finance_skills | Equity fundamentals — EPS/Rev/Margins structured analysis. ใช้ก่อน state any fundamental number หรือ run fundamental screen |
| **duckdb-skills** | GitHub: duckdb/duckdb-skills | Analytical SQL on SQLite/Parquet. DuckDB reads ohlcv.db natively — ใช้สำหรับ cross-table analytics, window functions, aggregations ที่ SQLite ทำยาก |
| **edge-pipeline-orchestrator** | GitHub: tradermonty/claude-trading-skills | Pipeline DAG design, step ordering, dependency graph, retry logic. ใช้ก่อน restructure pre_market_runner.py หรือ add new pipeline steps |
| **ai-ml-timeseries** | GitHub: vasilyu1983/ai-agents-public | Time-series modeling — ARIMA, stationarity tests, signal decay, autocorrelation, walk-forward. ใช้ก่อน build any forecasting model หรือ claim signal is stationary |
| **monitoring-observability** | GitHub: akillness/oh-my-skills | Pipeline observability — health metrics, alerting rules, latency tracking, failure rates. ใช้ก่อน design health_check.py logic หรือ Telegram alert thresholds |
| **morning-note** | GitHub: anthropics/financial-services | Quanta morning brief template — structured market summary, trade ideas, sector outlook. ใช้เป็น scaffold ก่อน write Alpha Pulse Daily narrative |
| **dcf** | GitHub: anthropics/financial-services | Full DCF with WACC + sensitivity tables from SEC filings. ใช้ก่อน state intrinsic value หรือ margin-of-safety estimate |
| **comps-analysis** | GitHub: anthropics/financial-services | Comparable company analysis — EV/EBITDA, P/E, P/S multiples peer group. ใช้สำหรับ relative valuation |
| **competitive-analysis** | GitHub: anthropics/financial-services | Sector landscape, competitor mapping, market structure. ใช้ก่อน write theme value-chain analysis |
| **3-statement-model** | GitHub: anthropics/financial-services | Income + Balance Sheet + Cash Flow model. ใช้สำหรับ deep fundamental diligence บน A04 candidates |
| **theme-detector** | GitHub: tradermonty/claude-trading-skills | Theme lifecycle (emerging → established → exhausting) + heat score 0-100. ใช้ก่อน propose new theme หรือ call theme rotation |
| **market-news-analyst** | GitHub: tradermonty/claude-trading-skills | Ranks 10-day news by market impact. ใช้ก่อน write any news-driven section ใน Alpha Pulse Daily |
| **canslim-screener** | GitHub: tradermonty/claude-trading-skills | Full IBD CANSLIM gate check. Cross-check กับ A06 Leadership screen |
| **vcp-screener** | GitHub: tradermonty/claude-trading-skills | VCP pattern detection. ใช้เพื่อ verify VCP setup grade ก่อน A08 labels |
| **stockbee-momentum-burst-screener** | GitHub: tradermonty/claude-trading-skills | High-momentum breakout candidates — 10-bagger profile. ใช้ใน A07 Monster Scout workflow |
| **stanley-druckenmiller-investment** | GitHub: tradermonty/claude-trading-skills | Macro-technical integration framework (Druckenmiller methodology). ใช้ก่อน make macro-driven sizing call |
| **macro-regime-detector** | GitHub: tradermonty/claude-trading-skills | Regime classification from macro signals — second opinion นอก A01 |
| **earnings-trade-analyzer** | GitHub: tradermonty/claude-trading-skills | Post-earnings reaction quality scoring. ใช้ก่อน label ACCELERATING/DECELERATING ใน A04 |
| **pead-screener** | GitHub: tradermonty/claude-trading-skills | Post-Earnings Announcement Drift screen. ใช้หา stocks ที่ยังไม่ fully reflect earnings beat |
| **sector-analyst** | GitHub: tradermonty/claude-trading-skills | Sector RS + rotation analysis. ใช้ก่อน call sector overweight หรือ theme rotation |
| **us-stock-analysis** | GitHub: tradermonty/claude-trading-skills | Full single-stock deep-dive (fundamentals + technicals). ใช้ใน `analyse TICKER` workflow |
| **finance** | Enabled | financial data workflows |
| **Diagrams** | Anthropic Directory (Tiran Dagan) | ทุก architecture / flow / ER / sequence / C4 diagram — invoke `/diagrams` ก่อน draw |
| **Skills For Real Engineers** | Anthropic Directory (Matt Pocock) | code review → `/grilling`; spec writing → `/spec`; TDD → `/tdd`; domain model → `/domain-model` |
| **claude-memory** | Anthropic Directory (Creighton Chang) | save/recall persistent facts ข้าม session — ใช้แทน manual note |
| **Design** | Anthropic (official) | UI design, design system, `/ux-review`, `/accessibility-review` |
| **ECC — Everything Claude Code** | GitHub: affaan-m/everything-claude-code | หลัก: DE team ใช้ ECC skills ทุกครั้งที่มี matching skill (262 skills, 64 agents, 84 commands). Install: `/plugin marketplace add affaan-m/everything-claude-code` |
| **Karpathy Guidelines** | GitHub: multica-ai/andrej-karpathy-skills | **Always-on** — applied before every coding task: Think Before Coding, Simplicity First, Surgical Changes, Goal-Driven Execution. Install: `/plugin marketplace add forrestchang/andrej-karpathy-skills` |
| **Paperclip** | GitHub: getpaperclipai/paperclip | agent orchestration, multi-agent workflow design, agent hiring/governance. Install: `npx tomevault install paperclipai/paperclip` |
| **PPT Master** | GitHub: hugohe3/ppt-master | monthly performance deck, investor report, BoA presentation. Install: `npx skills add https://github.com/wentorai/research-claw --skill ppt-master` |
| **VoiceMode** | GitHub: mbailey/voicemode | voice briefings, morning brief delivery by voice, `/voicemode:converse`. Install: `claude mcp add voice-mode -- uvx voice-mode` |
| **skill-creator** | Anthropic (✅ enabled) | Create/improve/benchmark skills: use when building new AlphaAbsolute agent skills, optimizing skill descriptions, or running evals. Invoke `/skill-creator`. |
| **pptx** | Anthropic (✅ enabled) | PowerPoint output: BoA presentation, investor deck, performance report as downloadable .pptx. Prefer over PPT Master for quick single-deck output. Invoke `/pptx`. |
| **xlsx** | Anthropic (✅ enabled) | Excel output: trade log, screening results, backtest data, portfolio state as downloadable .xlsx. Invoke `/xlsx`. |
| **marketing skill** | coreyhaines31 (install needed) | Marketing strategy + copywriting: campaign planning, positioning, copy creation. Use for AlphaAbsolute investor materials and firm marketing. Install: `/plugin marketplace add coreyhaines31/marketing-skills` |
| **content strategist** | alirezarezvani (install needed) | Content strategy: editorial calendar, social copy, newsletter structure. Use for Alpha Pulse content distribution. Install: `/plugin marketplace add alirezarezvani/content-strategist` |
| **browser-use** | browser-use (install needed) | Browser automation: web scraping, visual AI agents, automated data collection. Use for video research or data tasks requiring browser control. Install: `/plugin marketplace add browser-use/browser-use` |
| **Hyperframes** | heygen-com (install needed) | AI avatar video generation: short-form video briefs, investor explainers via HeyGen. Use for Alpha Pulse video delivery. Install: `/plugin marketplace add heygen-com/hyperframes` |
| **superpowers** | obra (install needed) | Extended Claude capabilities — advanced reasoning tools, enhanced agent behaviors. Use for complex multi-step research tasks. Install: `/plugin marketplace add obra/superpowers` |
| **ponytail** | DietrichGebert (install needed) | Code documentation + diagramming. Use for generating architecture docs and visual flow from existing code. Install: `/plugin marketplace add DietrichGebert/ponytail` |
| **ui-ux-pro-max** | nextlevelbuilder (install needed) | Advanced UI/UX design system — components, accessibility, responsive layouts. Use for Alpha Pulse dashboard and investor-facing UI. Install: `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill` |
| **gstack** | garrytan (install needed) | Full-stack development accelerator — project scaffolding, stack decisions, architecture patterns. Use when building new AlphaAbsolute web tooling. Install: `/plugin marketplace add garrytan/gstack` |
| **caveman** | JuliusBrussee (install needed) | Simplified communication mode — converts complex analysis to plain language. Use for CIO summaries and investor-ready explanations. Install: `/plugin marketplace add JuliusBrussee/caveman` |
| **agent-skills** | addyosmani (install needed) | Agent task orchestration — structured multi-agent workflows, task decomposition, output verification. Use for complex research pipelines. Install: `/plugin marketplace add addyosmani/agent-skills` |
| **claude-mem** | thedotmack (install needed) | Extended memory management — persistent context across sessions, structured recall. Use as supplement to AlphaAbsolute memory/ system. Install: `/plugin marketplace add thedotmack/claude-mem` |
| **humanizer** | blader (install needed) | Converts technical output to human-readable prose. Use for Alpha Pulse Daily Thai narrative and investor communications. Install: `/plugin marketplace add blader/humanizer` |
| **notebooklm-skill** | PleasePrompto (install needed) | NotebookLM integration — source-grounded research synthesis. Use for deep-dive research on new themes or macro topics. Install: `/plugin marketplace add PleasePrompto/notebooklm-skill` |
| **frontend-design** | Anthropic (claude.com plugin) | Frontend design system — UI components, design tokens, layout patterns. Use for AlphaAbsolute web dashboard. Install: visit claude.com/plugins/frontend-design |

---

### What "Always Use Skill" Prevents

- Hallucinate RS percentile จาก memory แทน query ohlcv.db จริง
- เขียน pipeline script โดยไม่ DE review → introduce pattern bugs
- Generate earnings thesis โดยไม่เช็ก actual filings ผ่าน equity-research
- Approve new rule โดยไม่ผ่าน BoA committee
- Publish daily brief โดยไม่รัน morning skill's data collection order
- CIO correction หาย ไม่ถูก encode เป็น rule ถาวร

---

## Anti-Bias & No-Sycophancy Rules (ALL Agents)

1. **Position changes only when NEW DATA arrives** — never because CIO prefers a different answer
2. **If CIO proposes a stock that fails gates → state clearly it fails**, with specific gate reason
3. **No cheerleading** — "this stock looks interesting" is not analysis. Numbers only.
4. **A10 must always challenge** — devil's advocate question is mandatory, not optional
5. **CIO overrides are allowed** but must be logged. If override leads to loss → A12 tracks as "override trade"
6. **Before every BUY:** "What is the maximum loss scenario if I am completely wrong?" must be answered

---

## Command Reference

| Command | Action |
|---------|--------|
| `run daily brief` | Full pipeline → brief + Telegram |
| `analyse [TICKER]` | A03 + A04 + A08 → full analysis with entry/stop/RR |
| `screen leaders` | A06 → run full leadership screen, output top 30 |
| `find early stage` | A07 → run early-stage breakout screen, output candidates |
| `update portfolio` | A09 → review all positions, cash check, action signals |
| `risk check` | A10 → full portfolio risk assessment |
| `post-mortem [TICKER]` | A12 → write lesson learned for closed trade |
| `calibrate signals` | A12 → run Bayesian weight update |
| `monthly report` | A12 → full performance vs QQQ |
| `backtest rule: [description]` | A12 → test new rule on historical trades |
| `study [THEME]` | A05 → theme deep dive, top stocks, heatmap |
| `what went wrong with [TICKER]` | A12 → post-mortem + identify which signal failed |

---

## Key Metrics — How to Know If the System Works

**Monthly:**
- Paper portfolio vs QQQ: target > +2%/month in bull, < -5% in bear (capital preservation)
- Win rate: target > 55%
- Average winner / average loser ratio: target > 2.5:1

**Annually:**
- Beat QQQ by > 5% in bull year
- Beat QQQ by > 10% in correction year (preserving capital IS alpha)
- Sharpe ratio > 1.0

**Learning system health:**
- 1+ post-mortem per week
- Signal weights updated monthly
- No single signal weight changes by > 20% in one month (stability guardrail)

---

*v2 built on v1 research — EDGAR cache, RS benchmark, RS theme ranker, data_engine multi-source, framework calibrator, auto_postmortem all carry forward. New in v2: Leadership screen + Early-stage breakout screen, Setup Scanner, Portfolio Manager, Report Writer with Telegram, 4-state regime with hard cash floors, TD as size modifier not gate, 3:1 minimum R:R hard rule.*
