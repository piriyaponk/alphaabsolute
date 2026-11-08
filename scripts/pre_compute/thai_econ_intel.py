"""
Thai Economic Intelligence — weekly scraper of Thai macro/research institutions.
Callers: pre_market_runner.py (layer 3-Research, weekly Sunday day_filter=[6])
Schema reads: none — web scraping only
Schema writes: data/research/thai_econ_intel.json
Sources (all free, no login):
  SCBEIC   — eic.sc.th (SCB Economic Intelligence Center)
  KTEIC    — ktbcompass.com (Krungthai Compass)
  NESDC    — nesdc.go.th (สภาพัฒน์ — National Economic and Social Development Council)
  BOT      — bot.or.th (ธปท — Bank of Thailand)
User instruction: "ถ้า econ ก็เอามาจาก SCBEIC TISCOEIC หรือ krungthai compass
                   สภาพัน ธปท ก็ได้" (CIO 2026-11-08)
"""

import json
import re
import time
from datetime import date
from pathlib import Path

import requests
import urllib3
from html.parser import HTMLParser

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

OUTPUT_PATH = Path("data/research/thai_econ_intel.json")

SOURCES: list[dict] = [
    {
        "id":    "scbeic_en",
        "name":  "SCBEIC (SCB Economic Intelligence Center)",
        "url":   "https://www.scbeic.com/en/detail/product/all",
        "type":  "html_articles",
        "selectors": {
            "article_link": "/en/detail/product/",
            "title_pattern": r'<[hH][1-4][^>]*>([^<]{15,})</[hH][1-4]>',
        },
    },
    {
        "id":    "scbeic_th",
        "name":  "SCBEIC (ไทย)",
        "url":   "https://www.scbeic.com/th/detail/product/all",
        "type":  "html_articles",
        "selectors": {
            "article_link": "/th/detail/product/",
            "title_pattern": r'<[hH][1-4][^>]*>([^<]{15,})</[hH][1-4]>',
        },
    },
    {
        "id":    "bot",
        "name":  "BOT (Bank of Thailand)",
        "url":   "https://www.bot.or.th/en/research-and-publications.html",
        "type":  "html_articles",
        "selectors": {
            "article_link": "/en/research-and-publications/",
            "title_pattern": r'<[hH][1-4][^>]*>([^<]{15,})</[hH][1-4]>',
        },
    },
    {
        "id":    "nesdc",
        "name":  "NESDC (สภาพัฒน์)",
        "url":   "https://www.nesdc.go.th/nesdb_en/main.php?filename=index",
        "type":  "html_articles",
        "selectors": {
            "article_link": "nesdb_en",
            "title_pattern": r'<[hH][1-4][^>]*>([^<]{15,})</[hH][1-4]>',
        },
    },
    {
        "id":    "nesdc_gdp",
        "name":  "NESDC GDP Press Release",
        "url":   "https://www.nesdc.go.th/nesdb_en/main.php?filename=national_account",
        "type":  "html_articles",
        "selectors": {
            "article_link": "national_account",
            "title_pattern": r'<[hH][1-4][^>]*>([^<]{15,})</[hH][1-4]>',
        },
    },
]


# ── Session ───────────────────────────────────────────────────────────────────

def _session() -> requests.Session:
    s = requests.Session()
    s.verify = False
    s.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "th,en;q=0.9",
    })
    return s


# ── Simple link extractor ─────────────────────────────────────────────────────

class _LinkParser(HTMLParser):
    def __init__(self, link_substr: str):
        super().__init__()
        self.link_substr = link_substr
        self.links: list[str] = []
        self._cur_href: str | None = None
        self._cur_text = ""

    def handle_starttag(self, tag: str, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href and self.link_substr in href:
                self._cur_href = href
                self._cur_text = ""

    def handle_data(self, data: str):
        if self._cur_href is not None:
            self._cur_text += data.strip()

    def handle_endtag(self, tag: str):
        if tag == "a" and self._cur_href:
            text = re.sub(r"\s+", " ", self._cur_text).strip()
            if len(text) > 10:
                self.links.append(self._cur_href)
            self._cur_href = None
            self._cur_text = ""


def _extract_links(html: str, link_substr: str) -> list[str]:
    p = _LinkParser(link_substr)
    try:
        p.feed(html)
    except Exception:
        pass
    return p.links[:5]  # top 5 article links


def _extract_titles(html: str, pattern: str) -> list[str]:
    matches = re.findall(pattern, html)
    return [re.sub(r"\s+", " ", m).strip() for m in matches if len(m.strip()) > 10][:5]


def _clean_text(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"&[a-z]+;", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:500]


# ── Scraper ───────────────────────────────────────────────────────────────────

def _scrape_source(src: dict, s: requests.Session) -> dict:
    result = {
        "id":           src["id"],
        "name":         src["name"],
        "url":          src["url"],
        "status":       "error",
        "headlines":    [],
        "article_urls": [],
        "snippet":      "",
    }
    try:
        r = s.get(src["url"], timeout=20)
        if r.status_code != 200:
            result["status"] = f"http_{r.status_code}"
            return result

        html = r.text
        sel  = src.get("selectors", {})

        links  = _extract_links(html, sel.get("article_link", ""))
        titles = _extract_titles(html, sel.get("title_pattern", r"<h[1-4][^>]*>([^<]{15,})</h[1-4]>"))

        # Base URL for relative links
        from urllib.parse import urlparse, urljoin
        base = f"{urlparse(src['url']).scheme}://{urlparse(src['url']).netloc}"
        abs_links = [l if l.startswith("http") else urljoin(base, l) for l in links]

        result["status"]       = "ok"
        result["headlines"]    = titles
        result["article_urls"] = abs_links
        result["snippet"]      = _clean_text(html)[:300]

        print(f"[econ_intel] {src['id']}: {len(titles)} headlines, {len(abs_links)} links")

    except Exception as e:
        result["status"] = f"error: {str(e)[:80]}"
        print(f"[econ_intel] {src['id']}: {e}")

    return result


# ── Main ──────────────────────────────────────────────────────────────────────

def run() -> dict:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    today_str = date.today().isoformat()
    s         = _session()
    scraped   = []

    for src in SOURCES:
        result = _scrape_source(src, s)
        scraped.append(result)
        time.sleep(2)   # polite gap between sources

    ok_count = sum(1 for r in scraped if r["status"] == "ok")

    output = {
        "date":        today_str,
        "sources_ok":  ok_count,
        "sources_err": len(scraped) - ok_count,
        "cadence":     "weekly_sunday",
        "sources":     scraped,
    }

    OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[econ_intel] {ok_count}/{len(scraped)} sources OK | Written: {OUTPUT_PATH}")
    return {
        "status":      "ok",
        "sources_ok":  ok_count,
        "sources_err": len(scraped) - ok_count,
    }


if __name__ == "__main__":
    result = run()
    print("[econ_intel] Done:", result)
