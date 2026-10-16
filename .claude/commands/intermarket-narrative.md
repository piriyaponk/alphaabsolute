# intermarket-narrative

Cross-asset signal interpretation for AlphaAbsolute / QuanTA. Reads `data/macro/intermarket_narrative.json` (written daily by `scripts/pre_compute/intermarket_narrative.py`) and translates raw signals into an investment narrative.

---

## 1. Purpose

The intermarket narrative engine runs every trading day (Mon-Fri) and writes a structured JSON with:
- Quad regime classification (Goldilocks / Overheating / Stagflation / Recession_Risk / Sideways_Ambiguous)
- Primary narrative signal (Risk_On / Risk_Off / Growth_Headwind / Stagflation_Fear / Peak_Inflation_Signal / Neutral)
- Yield curve, real yield, HY credit, DXY, oil, gold/bond, and rotation sub-signals
- Signal conflicts and confidence rating

Read this file FIRST in any macro analysis session.

---

## 2. Signal Reference Table

| Field | Source | Unit | Interpretation |
|-------|--------|------|----------------|
| `quad_regime` | IWF/IWD ratio + DFII10 delta | classification | Primary macro quadrant |
| `narrative_primary` | Multi-signal decoder | classification | Portfolio action signal |
| `narrative_confidence` | Conflict count | HIGH/MEDIUM/LOW | Reliability of narrative |
| `real_yield_pct` | DFII10 (FRED) | % | <0=Supportive, 0-2=Neutral, >2=Headwind |
| `yield_spread_bps` | DGS10 - DGS2 | bps | >25=Normal, 0-25=Flat, <0=Inverted |
| `hy_spread_bps` | BAMLH0A0HYM2 x 100 | bps | <350=tight, >500=stress |
| `hy_stress` | BAMLH0A0HYM2 > 5.0 pct | bool | true = credit deteriorating |
| `dxy_regime` | DTWEXBGS 20d ROC | Strong/Neutral/Weak | Strong = headwind for EM/commodities |
| `oil_signal` | DCOILWTICO + SPY 20d | classification | Growth_Aligned / Stagflation_Signal / Falling_Demand |
| `growth_vs_value` | IWF/IWD ratio vs 50d SMA | Growth_Leading / Value_Leading / Neutral | Leadership style signal |
| `small_vs_large` | IWM/SPY ratio vs 50d SMA | Small_Leading / Large_Leading / Neutral | Risk appetite proxy |
| `semis_health` | SMH/SPY ratio vs 50d SMA | Intact / Deteriorating / Neutral | AI/tech growth proxy |
| `rotation_summary` | Derived from above | classification | Top-level rotation call |

---

## 3. Narrative Decoder (IF/THEN Priority Logic)

The decoder runs in strict priority order -- once matched, lower rules do not apply:

```
Priority 1 (BLOCK): hy_stress=true OR fast_widening=true
  -> narrative = Risk_Off
  -> Action: Reduce exposure immediately. Credit leads equity by 2-4 weeks.

Priority 2: real_yield_pct < 0
  -> narrative = Peak_Inflation_Signal
  -> Action: Growth stocks favorable. Multiple expansion likely.

Priority 3: real_yield_pct > 2.0 AND direction = rising
  -> narrative = Growth_Headwind
  -> Action: Reduce growth duration. Rotate to quality/value/energy.

Priority 4: quad_regime = Goldilocks
  -> narrative = Risk_On
  -> Action: Full deployment. AI/growth/semis leadership phase.

Priority 5: quad_regime in (Stagflation, Overheating)
  -> narrative = Stagflation_Fear
  -> Action: Energy/commodities over growth. Short duration.

Default:
  -> narrative = Neutral
  -> Action: Selective. High RS leaders only.
```

---

## 4. Quad Framework

Quad is determined by TWO axes:

- **Growth axis**: IWF/IWD 20-day ROC (growth/value ratio) -- IWF=iShares S&P500 Growth, IWD=iShares S&P500 Value
- **Inflation axis**: DFII10 20-day delta (real yield change)

| | Growth Rising (IWF>IWD) | Growth Falling (IWD>IWF) |
|---|---|---|
| Real Yield Falling | Goldilocks -- best for equities | Recession Risk -- defensive |
| Real Yield Rising | Overheating -- late cycle | Stagflation -- worst for growth |

Dead Zone: If |growth_ROC| < 1% AND |real_yield_delta| < 0.05ppt -> Sideways_Ambiguous (Low confidence). Both axes must be in dead zone (AND condition -- not OR).

Confidence: High when |g_roc| > 3% AND |i_delta| > 0.10ppt. Medium otherwise.

---

## 5. Rotation Matrix

| growth_vs_value | small_vs_large | semis_health | Read as |
|----------------|----------------|--------------|---------|
| Growth_Leading | Small_Leading | Intact | Full risk-on. Buy AI leaders. |
| Growth_Leading | Large_Leading | Intact | Institutional rotation into growth mega-caps. |
| Value_Leading | Large_Leading | Deteriorating | Defensive. Late cycle. |
| NOT_COMPUTED | any | any | Insufficient history -- do not use rotation for sizing. |

Rotation uses 50-day SMA of ratio as anchor. Leading = ratio above SMA by >0.5%. Lagging = ratio below SMA by >0.5%. Neutral = within band.

---

## 6. Conflict Resolution Rules

When `signal_conflicts` is non-empty:

| Conflict | Resolution |
|----------|-----------|
| gold_bond=InflationFear but HY tight (<350bps) | Trust HY spread. Tighter credit = no real stress. Gold = regime uncertainty only. |
| HY_STRESS but quad=Goldilocks | Trust HY stress. Credit markets are faster than equity rotation. |
| gold_bond active but threshold uncalibrated | Cap narrative_confidence at MEDIUM. GOLD_BOND_THRESHOLD_UNCALIBRATED flag always present. |

The GOLD_BOND_THRESHOLD_UNCALIBRATED flag is in every output. The +-5% gold/bond threshold has only 1 bear episode of calibration. Informational context only.

---

## 7. Two-Source Confirmation Rule

| data_completeness_pct | Action |
|-----------------------|--------|
| < 50% | Do not trade off this output. State INSUFFICIENT DATA. |
| 50-79% | Use narrative with LOW confidence override. |
| >= 80% | Use computed confidence level. |

---

## 8. Output Format When Reporting

```
INTERMARKET SIGNAL -- [date]
=============================
Quad       : [quad_regime] ([quad_confidence])
Narrative  : [narrative_primary] -- confidence [narrative_confidence]
Rotation   : [rotation_summary]

Sub-signals:
  Real yield    : [real_yield_pct]% ([direction])
  Yield curve   : [yield_spread_bps]bps ([shape])
  HY stress     : [hy_stress] ([hy_spread_bps]bps)
  DXY           : [dxy_regime]
  Oil           : [oil_signal]
  Growth/Value  : [growth_vs_value]
  Semis         : [semis_health]

Portfolio implication:
  [portfolio_implication -- direct quote from file]

Conflicts: [list or none]
Data completeness: [data_completeness_pct]%
```

---

## 9. Staleness Rules

- File date != today: state STALE, reduce confidence one level.
- File missing: state "intermarket_narrative.json not found -- pipeline did not run."
- quad_regime = NOT_COMPUTED: do not use for position sizing.

---

## 10. Integration with AlphaAbsolute Regime

| market_health regime | Consistent intermarket narrative | Action |
|---------------------|----------------------------------|--------|
| Markup | Risk_On / Peak_Inflation_Signal | Confirmed -- full deployment OK |
| Markup | Risk_Off / Growth_Headwind | Divergence -- reduce size |
| Distribution | Stagflation_Fear / Neutral | Consistent -- 40-60% cash |
| Distribution | Risk_Off | Double confirmation -- 60%+ cash |
| Markdown | Risk_Off | Confirmed bear -- 75-100% cash |
| Markdown | Risk_On | Rare divergence -- regime takes precedence |

The market_health regime ALWAYS takes precedence for cash floor and entry decisions. Intermarket narrative is an input to regime scoring, not a replacement.
