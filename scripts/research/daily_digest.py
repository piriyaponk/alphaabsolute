"""
daily_digest.py -- the one morning message, and the same content as a file
==========================================================================
1. the paper portfolios (US, DR, Thailand)
2. Focus List from every screen, in three groups: US stocks, Thai stocks, Depositary Receipts (every US
   name on any screen that has a DR on SET). Each name shows the screens it passed; most screens first
3. sectors to look at / avoid, from sector RS (not RRG: the in-house RRG awaits CIO approval)

Files (for an artifact page to read):
  data/digest/latest.json, data/digest/YYYY-MM-DD.json, data/digest/index.json (list of dates)

Screens (the counts overlap by design: all three reward relative strength)
  PULSE      TH pulse_th_daily_signals.json | US pulse_us_daily + pulse_us_best_final
  Minervini  8-point trend template, RS 3M and 6M > 70, liquidity floor. Price only, no fundamentals.
  RS         US composite RS >= 95 | TH 63-day RS >= 90

Usage: python scripts/research/daily_digest.py [--no-telegram]
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/research"))
from constants import RS_LOOKBACK_DAYS
from entry_screen_db import drop_non_session_dates
from scripts.pre_compute.trend_template_screener import (
    PCT_FROM_52W_MIN, RS_3M_MIN, RS_6M_MIN, _compute_technicals, _gate_stage)

D            = ROOT / "data"
TH_DB        = D / "research/thai_ohlcv.db"
TH_SIGNALS   = D / "research/thai_pulse/pulse_th_daily_signals.json"
TH_PORTFOLIO = D / "research/thai_paper_portfolio.json"
TH_SECTORS   = D / "research/thai_sector_map.json"
US_SIGNALS   = D / "research/pulse_us/pulse_us_daily_signals.json"
US_BEST      = D / "research/pulse_us/pulse_us_best_final_signals.json"
US_SCREENS   = D / "research/us_screens_daily.json"
US_STATE     = D / "paper_trading/state.json"
DR_MAP       = D / "research/dr/dr_map.json"
DR_SIGNALS   = D / "research/dr/aa_dr_signals.json"
DR_PULSE     = D / "research/dr/dr_daily_signals.json"
DR_STATE     = D / "paper_trading/dr_state.json"
OUT_DIR      = D / "digest"

BKK             = timezone(timedelta(hours=7))
NOT_STOCKS      = {"^SET.BK", "TDEX.BK"}
TH_ADTV_MIN     = 20e6   # THB, same floor as thai_entry_screen.py
TH_RS_LEADER    = 90     # PULSE-TH itself starts at 60
MIN_MEMBERS     = 3      # a sector with fewer liquid stocks is one stock's story, not a sector
N_SECTORS       = 3
MINERVINI_ONLY  = 15     # per market. ~20% of liquid US names pass the template, so on its own it is not a pick
MAX_SHOWN       = 7      # per market in the message; the file has every name
MAX_AGE         = 4      # calendar days: covers a weekend plus one holiday
MAX_DR_SHOWN    = 8
DR_THIN         = 500_000   # THB a day, same floor as aa_dr_trader.py
SCREEN_ORDER    = ["AA", "Minervini", "PULSE", "RS"]
RRG_NOTE        = "คิดจาก RS รายเซกเตอร์ ยังไม่ใช่ RRG (RRG ที่ทำเองรออนุมัติ)"


class Problems(list):
    """Everything wrong with today's inputs; shown at the end of the message."""

    def read(self, path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"[digest] cannot read {path.name}: {e}")
            return {}

    def check(self, label: str, value, today: date, max_age: int = MAX_AGE) -> bool:
        """True when the input is recent enough to use."""
        if not value:
            self.append(f"{label}: ไม่มีข้อมูล")
            return False
        if (today - date.fromisoformat(str(value)[:10])).days > max_age:
            self.append(f"{label}: ข้อมูลเก่า ({str(value)[:10]})")
            return False
        return True


# ── Portfolios ───────────────────────────────────────────────────────────────

def build_portfolios(today: date, problems: Problems) -> dict:
    out = {}
    st = problems.read(US_STATE)
    hist, qqq = st.get("nav_history", {}), st.get("qqq_nav_history", {})
    days, qd = sorted(hist), sorted(qqq)
    problems.check("พอร์ต US", days[-1] if days else None, today, 0)
    if days:
        def chg(h, d):
            return round((h[d[-1]] / h[d[-2]] - 1) * 100, 2) if len(d) > 1 else None
        out["us"] = {
            "date": days[-1], "nav": hist[days[-1]], "day_pct": chg(hist, days),
            "since_start_pct": round((hist[days[-1]] / st["inception_nav"] - 1) * 100, 2),
            "qqq_day_pct": chg(qqq, qd),
            "qqq_since_start_pct": (round((qqq[qd[-1]] / st["qqq_inception"] - 1) * 100, 2)
                                    if qd and st.get("qqq_inception") else None),
            "holdings": sorted(st.get("positions", {})),
            "rebalanced_today": st.get("last_rebalance") == str(today)}
    dr = problems.read(DR_STATE)
    problems.check("พอร์ต DR", dr.get("updated"), today, 0)
    if dr:
        h, b = dr["nav_history"], dr["bench_history"]
        hd, start = sorted(h), dr["bench_start"]
        out["dr"] = {
            "date": dr["updated"], "nav": dr["nav"],
            "day_pct": round((h[hd[-1]] / h[hd[-2]] - 1) * 100, 2) if len(hd) > 1 else None,
            "since_start_pct": round((dr["nav"] / dr["inception_nav"] - 1) * 100, 2),
            # QQQ in baht, from the first day the portfolio held anything
            "qqq_since_start_pct": round((b[max(b)] / start - 1) * 100, 2) if start and b else None,
            "rebuilt_until": dr.get("rebuilt_until"),   # days before this were replayed, not traded live
            "holdings": sorted(dr["positions"]), "started": bool(dr["last_rebalance"]),
            "pending": sorted((dr["pending"] or {}).get("weights", {}))}
    th = problems.read(TH_PORTFOLIO)
    problems.check("พอร์ตไทย", th.get("last_update"), today)
    if th:
        # both NAVs started at 1,000,000 THB
        out["th"] = {"date": th.get("last_db_date"), "nav": round(th["nav"], 2),
                     "since_start_pct": round((th["nav"] / 1e6 - 1) * 100, 2),
                     "set_since_start_pct": round((th["set_nav"] / 1e6 - 1) * 100, 2),
                     "holdings": th.get("holdings", [])}
    return out


# ── Thai prices: RS, Minervini, sectors ──────────────────────────────────────

def load_th_prices():
    con = sqlite3.connect(TH_DB)
    since = str(date.today() - timedelta(days=500))
    df = pd.read_sql("SELECT ticker, date, close, volume FROM thai_ohlcv "
                     "WHERE date >= ? AND close > 0", con, params=(since,))
    con.close()
    df = drop_non_session_dates(df[~df["ticker"].isin(NOT_STOCKS)])
    px = df.pivot(index="date", columns="ticker", values="close").sort_index()
    vol = df.pivot(index="date", columns="ticker", values="volume").sort_index()
    live = px.columns[px.iloc[-1].notna()]      # no bar on the last session = not rankable
    return px[live], vol[live].fillna(0)


def th_screens(px: pd.DataFrame, vol: pd.DataFrame) -> pd.DataFrame:
    filled = px.ffill(limit=3)
    out = pd.DataFrame({"price": px.iloc[-1], "adtv": (px * vol).tail(126).mean()})
    for col, n in (("rs_1m", 21), ("rs_3m", RS_LOOKBACK_DAYS), ("rs_6m", 126)):
        out[col] = ((filled.iloc[-1] / filled.iloc[-1 - n]).rank(pct=True) * 100).round(1)
    out["liquid"] = out["adtv"] >= TH_ADTV_MIN
    out["minervini"] = False
    for t in out.index[out["liquid"] & (out["rs_3m"] > RS_3M_MIN) & (out["rs_6m"] > RS_6M_MIN)]:
        closes = px[t].dropna()
        tech = _compute_technicals(closes.tolist()[::-1][:252],
                                   vol[t].reindex(closes.index).tolist()[::-1][:252])
        p = float(closes.iloc[-1])
        out.loc[t, "minervini"] = bool(tech and _gate_stage(p, tech)[0]
                                       and p / tech["high_52w"] - 1 >= PCT_FROM_52W_MIN)
    out["rs_leader"] = out["liquid"] & (out["rs_3m"] >= TH_RS_LEADER)
    return out


def split_sectors(rows: list[dict], key: str, mid: float) -> dict:
    """Play = strong on both 1M and 3M; avoid = weak on both. Never pads to N_SECTORS."""
    rows = sorted(rows, key=lambda r: -(r["rs_1m"] + r["rs_3m"]))
    play = [r for r in rows if r["rs_1m"] > mid and r["rs_3m"] > mid][:N_SECTORS]
    avoid = [r for r in reversed(rows) if r["rs_1m"] < mid and r["rs_3m"] < mid][:N_SECTORS]
    return {"measure": key, "play": play, "avoid": avoid, "all": rows}


def th_sector_rs(th: pd.DataFrame, sectors: dict) -> list[dict]:
    df = th[th["liquid"]].assign(sector=lambda d: d.index.map(sectors))
    rows = []
    for s, g in df.groupby("sector"):          # unlabelled stocks drop out here
        if len(g) >= MIN_MEMBERS and not s.startswith("mai-"):
            rows.append({"sector": s, "name": s, "n": len(g),
                         "rs_1m": round(float(g["rs_1m"].median()), 1),
                         "rs_3m": round(float(g["rs_3m"].median()), 1)})
    return rows


# ── Top picks ────────────────────────────────────────────────────────────────

def merge_picks(tagged: list[tuple[str, str, str]], info: dict) -> list[dict]:
    """tagged = (market, ticker, screen). One row per name, most screens first, then RS.
    Names on the Minervini screen alone are cut to the MINERVINI_ONLY strongest per market."""
    by_name: dict = {}
    for market, ticker, screen in tagged:
        by_name.setdefault((market, ticker), set()).add(screen)
    picks = [{"market": m, "ticker": t, "screens": [s for s in SCREEN_ORDER if s in scr],
              "n_screens": len(scr), **info.get((m, t), {})}
             for (m, t), scr in by_name.items()]
    picks.sort(key=lambda p: (-p["n_screens"], -(p.get("rs_pct") or 0), p["ticker"]))
    kept, only = [], {}
    for p in picks:
        if p["screens"] == ["Minervini"]:
            only[p["market"]] = only.get(p["market"], 0) + 1
            if only[p["market"]] > MINERVINI_ONLY:
                continue
        kept.append(p)
    return kept


def dr_picks(tagged: list[tuple[str, str, str]], info: dict, dr_map: dict, extra: dict, dr_rs: dict) -> list[dict]:
    """Every US name with a DR that is on any screen. Not cut to MINERVINI_ONLY: few names have a DR,
    and that cut hid them. extra = {ticker: tags} from screens that only cover DR names.
    dr_rs = RS percentile among DR stocks only, the ranking AA-DR trades on."""
    tags: dict = {t: set(s) for t, s in extra.items() if t in dr_map}
    for market, t, screen in tagged:
        if market == "US" and t in dr_map:
            tags.setdefault(t, set()).add(screen)
    rows = []
    for t, scr in tags.items():
        m, traded = dr_map[t], dr_map[t].get("traded_thb", {})
        top = max(traded, key=traded.get) if traded else None
        rows.append({"ticker": t, "dr": m["set_symbol"], "dr_traded_thb": m["val_thb"],
                     # shown when the DR chosen by issuer order hardly trades and another one does
                     "dr_alt": top if top and m["val_thb"] < DR_THIN <= traded[top] else None,
                     "dr_alt_traded_thb": traded.get(top) if top else None,
                     "screens": [s for s in SCREEN_ORDER if s in scr], "n_screens": len(scr),
                     "price": info.get(("US", t), {}).get("price"), "rs_pct": dr_rs.get(t)})
    rows.sort(key=lambda r: (-r["n_screens"], -(r["rs_pct"] or 0), r["ticker"]))
    return rows


def build(today: date) -> dict:
    problems = Problems()
    portfolios = build_portfolios(today, problems)
    tagged, info, sectors_out, price_dates = [], {}, {}, {}

    # Thailand
    px, vol = load_th_prices()
    price_dates["th"] = px.index[-1]
    smap = problems.read(TH_SECTORS)
    coverage = {"labelled": smap.get("n_labelled", 0), "stocks": smap.get("n_stocks"),
                "unlabelled": smap.get("unlabelled", []), "fetched": smap.get("fetched")}
    sectors = smap.get("sectors", {})
    if problems.check("ราคาหุ้นไทย", px.index[-1], today):
        th = th_screens(px, vol)
        tagged += [("TH", t, "Minervini") for t in th.index[th["minervini"]]]
        tagged += [("TH", t, "RS") for t in th.index[th["rs_leader"]]]
        sig = problems.read(TH_SIGNALS)
        if problems.check("PULSE-TH", sig.get("date"), today):
            tagged += [("TH", t, "PULSE") for t in sig.get("ticker_hits", {})]
        for t in th.index:
            info["TH", t] = {"price": round(float(th.at[t, "price"]), 2),
                             "rs_pct": float(th.at[t, "rs_3m"]), "sector": sectors.get(t)}
        if sectors:
            sectors_out["th"] = split_sectors(
                th_sector_rs(th, sectors), "median RS percentile of member stocks (0-100)", 50)
        else:
            problems.append("ป้ายเซกเตอร์ไทย: ไม่มีข้อมูล")

    # US
    us = problems.read(US_SCREENS)
    price_dates["us"] = us.get("date")
    if problems.check("RS/Minervini US", us.get("date"), today):
        for r in us["minervini"] + us["rs_leaders"]:
            info["US", r["ticker"]] = {"price": r["price"], "rs_pct": r["rs_pct"], "sector": None}
        tagged += [("US", r["ticker"], "Minervini") for r in us["minervini"]]
        tagged += [("US", r["ticker"], "RS") for r in us["rs_leaders"]]
        sectors_out["us"] = split_sectors(us["sectors"], "sector ETF return minus SPY (%)", 0)
        rs_all = problems.read(D / "rs_universe/latest.json").get("universe", {})
        # PULSE-US ranks from latest.json, so it is only as good as the refresh above
        for path, label in ((US_SIGNALS, "PULSE-US"), (US_BEST, "PULSE-US Best")):
            sig = problems.read(path)
            if problems.check(label, sig.get("date"), today, 1):
                names = [s["ticker"] for s in sig.get("signals", [])] + list(sig.get("ticker_hits", {}))
                for t in names:
                    tagged.append(("US", t, "PULSE"))
                    u = rs_all.get(t, {})
                    info.setdefault(("US", t), {"price": u.get("price_last"),
                                                "rs_pct": u.get("rs_composite_pct"), "sector": None})

    picks = merge_picks(tagged, info)
    passed: dict = {}
    for m, _, scr in set(tagged):
        passed.setdefault(m, {}).setdefault(scr, 0)
        passed[m][scr] += 1
    dr_file = problems.read(DR_MAP)
    dr = dr_file.get("map", {})
    problems.check("รายชื่อ DR", dr_file.get("built_at"), today)
    extra: dict = {}
    dr_rs: dict = {}
    aa = problems.read(DR_SIGNALS)
    if problems.check("เกณฑ์ AA บน DR", aa.get("date"), today):
        dr_rs = aa["rs"]
        for r in aa["passed"]:
            extra.setdefault(r["ticker"], set()).add("AA")
            info.setdefault(("US", r["ticker"]), {"price": r["price"], "rs_pct": None, "sector": None})
    pulse_dr = problems.read(DR_PULSE)
    if problems.check("PULSE-DR", pulse_dr.get("date"), today, 1):
        for r in pulse_dr["picks"]:
            t = r["us_ticker"]
            extra.setdefault(t, set()).add("PULSE")
            u = problems.read(D / "rs_universe/latest.json").get("universe", {}).get(t, {})
            info.setdefault(("US", t), {"price": u.get("price_last"), "rs_pct": u.get("rs_composite_pct"),
                                        "sector": None})
    drs = dr_picks(tagged, info, dr, extra, dr_rs)
    held = {("US", t) for t in portfolios.get("us", {}).get("holdings", [])}
    held |= {("TH", t) for t in portfolios.get("th", {}).get("holdings", [])}
    dr_held = {p["us"] for p in problems.read(DR_STATE).get("positions", {}).values()}
    for r in drs:
        r["held"] = r["ticker"] in dr_held
    for p in picks:
        p["held"] = (p["market"], p["ticker"]) in held
        p["dr"] = dr.get(p["ticker"], {}).get("set_symbol") if p["market"] == "US" else None

    return {"schema": 1, "date": str(today), "built_at": datetime.now(BKK).isoformat(timespec="seconds"),
            "price_dates": price_dates, "portfolios": portfolios, "picks": picks, "dr_picks": drs,
            "dr_list": {"fetched": (dr_file.get("built_at") or "")[:10], "stocks": len(dr)},
            "passed_per_screen": passed,
            "sectors": sectors_out, "sector_note": RRG_NOTE, "th_sector_coverage": coverage,
            "problems": list(problems)}


# ── Output ───────────────────────────────────────────────────────────────────

def _pct(v) -> str:
    return "n/a" if v is None else f"{v:+.1f}%"


def format_telegram(d: dict) -> str:
    lines = [f"AlphaAbsolute {date.fromisoformat(d['date']):%d/%m/%Y}", "", "1) พอร์ต"]
    us, th, dr = (d["portfolios"].get(k) for k in ("us", "th", "dr"))
    if us:
        lines += [f"AA-US ${us['nav']:,.0f}  วันนี้ {_pct(us['day_pct'])} (QQQ {_pct(us['qqq_day_pct'])})",
                  f"  ตั้งแต่เริ่ม {_pct(us['since_start_pct'])} (QQQ {_pct(us['qqq_since_start_pct'])})"
                  f" | ถือ {len(us['holdings'])} ตัว"]
        if us["rebalanced_today"]:
            lines.append("  วันนี้ปรับพอร์ต ดูข้อความ Rebalance")
    if dr:
        lines.append(f"AA-DR ฿{dr['nav']:,.0f}  ตั้งแต่เริ่ม {_pct(dr['since_start_pct'])}"
                     + (f" (QQQ เป็นบาท {_pct(dr['qqq_since_start_pct'])})" if dr["holdings"] else ""))
        if not dr["started"]:
            lines.append("  ยังไม่ซื้อ เริ่มวันจันทร์-ศุกร์แรกของเดือนหน้า")
        else:
            lines.append("  ถือ: " + (", ".join(dr["holdings"]) or "เงินสดทั้งหมด"))
        if dr.get("rebuilt_until"):
            lines.append(f"  (1 ธ.ค. ถึง {date.fromisoformat(dr['rebuilt_until']):%d/%m} คำนวณย้อนหลัง)")
        if dr["pending"]:
            lines.append(f"  มีคำสั่งรอราคาปิด {len(dr['pending'])} ตัว")
    if th:
        names = ", ".join(t.removesuffix(".BK") for t in th["holdings"]) or "เงินสดทั้งหมด"
        lines += [f"AA-TH ฿{th['nav']:,.0f}  ตั้งแต่เริ่ม {_pct(th['since_start_pct'])}"
                  f" (SET {_pct(th['set_since_start_pct'])})", f"  ถือ: {names}"]

    picks = d["picks"]
    multi = sum(p["n_screens"] > 1 for p in picks)
    lines += ["", f"2) Focus List (หุ้น {len(picks)} ตัว ติดหลายสกรีน {multi})"]
    for market, flag, cur in (("US", "หุ้นสหรัฐฯ", "$"), ("TH", "หุ้นไทย", "฿")):
        rows = [p for p in picks if p["market"] == market]
        lines.append(f"{flag} {len(rows)} ตัว" + ("" if rows else " (ไม่มีข้อมูลหรือไม่มีตัวที่ผ่าน)"))
        for p in rows[:MAX_SHOWN]:
            line = f"- {p['ticker'].removesuffix('.BK')} [{' + '.join(p['screens'])}]"
            if p.get("price"):
                line += f" {cur}{p['price']:,.2f}"
            if p.get("rs_pct") is not None:
                line += f" RS{p['rs_pct']:.0f}"
            line += f" {p['sector']}" if p.get("sector") else ""
            line += f" DR:{p['dr']}" if p["dr"] else ""
            line += " (ถืออยู่)" if p["held"] else ""
            lines.append(line)
        if len(rows) > MAX_SHOWN:
            lines.append(f"  อีก {len(rows) - MAX_SHOWN} ตัวอยู่ในไฟล์ data/digest/latest.json")

    m = {k: v.get("Minervini", 0) for k, v in d["passed_per_screen"].items()}
    lines.append(f"  Minervini ผ่าน US {m.get('US', 0)} / ไทย {m.get('TH', 0)} ตัว"
                 f" ตัวที่ติดสกรีนนี้อย่างเดียวคัดมาตลาดละ {MINERVINI_ONLY} ตัวที่ RS สูงสุด")

    drs = d["dr_picks"]
    lines.append(f"DR {len(drs)} ตัว")
    for r in drs[:MAX_DR_SHOWN]:
        line = f"- {r['dr']} [{' + '.join(r['screens'])}]"
        if r["rs_pct"] is not None:
            line += f" RS{r['rs_pct']:.0f}"
        line += f" เทรด {r['dr_traded_thb'] / 1e6:.1f} ลบ./วัน"
        if r["dr_alt"]:
            line += f" (บาง, {r['dr_alt']} {r['dr_alt_traded_thb'] / 1e6:.1f} ลบ.)"
        elif r["dr_traded_thb"] < DR_THIN:
            line += " (บาง)"
        line += " (ถืออยู่)" if r["held"] else ""
        lines.append(line)
    if len(drs) > MAX_DR_SHOWN:
        lines.append("  ที่เหลือ: " + ", ".join(r["dr"] for r in drs[MAX_DR_SHOWN:]))
    lines.append("  AA = ผ่านเกณฑ์พอร์ต AA-DR | RS ของ DR จัดอันดับเฉพาะหุ้นที่มี DR")

    lines += ["", "3) เซกเตอร์"]
    for key, flag, unit in (("th", "ไทย", ""), ("us", "US", "%")):
        s = d["sectors"].get(key)
        if not s:
            continue
        def names(rows):
            return ", ".join(f"{r['name']} ({r['rs_1m']:g}/{r['rs_3m']:g}{unit})" for r in rows) or "ไม่มีตัวที่เข้าเกณฑ์"
        lines += [f"{flag} น่าเล่น: {names(s['play'])}", f"{flag} เลี่ยง: {names(s['avoid'])}"]
    lines.append("วงเล็บ = RS 1 เดือน/3 เดือน (ไทย: 0-100, US: ส่วนต่างจาก SPY)")
    lines.append(d["sector_note"])
    c = d["th_sector_coverage"]
    if c["unlabelled"]:
        lines.append(f"ป้ายเซกเตอร์ไทย {c['labelled']}/{c['stocks']} ตัว ไม่มีป้าย: "
                     + ", ".join(t.removesuffix(".BK") for t in c["unlabelled"][:5]))

    pd_ = d["price_dates"]
    lines += ["", f"ราคาถึง: ไทย {pd_.get('th')} | US {pd_.get('us') or 'ไม่มี'}"]
    if d["problems"]:
        lines += ["ต้องตรวจ:"] + [f"! {p}" for p in d["problems"]]
    else:
        lines.append("ระบบ: ปกติ")
    return "\n".join(lines)


def write_files(d: dict):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(d, ensure_ascii=False, indent=1)
    for name in (f"{d['date']}.json", "latest.json"):
        tmp = OUT_DIR / f"{name}.tmp"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, OUT_DIR / name)
    days = sorted(p.stem for p in OUT_DIR.glob("20??-??-??.json"))
    (OUT_DIR / "index.json").write_text(json.dumps({"dates": days}), encoding="utf-8")


def send_telegram(text: str) -> bool:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[digest] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set")
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": text}, timeout=15)   # plain text
        print(f"[digest] Telegram HTTP {r.status_code}")
        return r.ok
    except requests.RequestException as e:
        print(f"[digest] Telegram failed: {type(e).__name__}")   # the message would contain the token
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-telegram", action="store_true")
    args = ap.parse_args()
    digest = build(datetime.now(BKK).date())
    text = format_telegram(digest)
    digest["telegram_text"] = text
    write_files(digest)
    print(text)
    if not args.no_telegram and not send_telegram(text):
        sys.exit(1)


if __name__ == "__main__":
    main()
