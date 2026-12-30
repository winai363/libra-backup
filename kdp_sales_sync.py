#!/usr/bin/env python3
"""
kdp_sales_sync.py — Pull real KDP sales into the Libra dashboard.

Logs into KDP Reports with the saved session, reads the dashboard JSON APIs
(per-ASIN orders, KENP pages, royalties for the current month), and records a
daily snapshot into each book's kdp/<slug>/feedback-history.json — the same file
profit_tracker.py / the Libra dashboard already read.

Why month-to-date + diff (not "today"):
  KDP processes orders up to a few days after they are placed, and restates
  royalties later. We store the last-seen cumulative per ASIN and record the
  daily *increment* (delta). That keeps profit_tracker's window sums correct and
  still captures late-arriving data.

Run daily via cron. Idempotent within a day (re-running replaces today's entry).

Usage:
  python3 kdp_sales_sync.py            # sync today
  python3 kdp_sales_sync.py --dry-run  # fetch + print, write nothing
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

from business_ledger import record_kdp_snapshot

LIBRA_DIR = Path(__file__).parent
KDP_DIR = LIBRA_DIR.parent / "kdp"
SESSION_FILE = LIBRA_DIR / "kdp_session.json"
STATE_FILE = KDP_DIR / "sales-sync-state.json"
LOG_FILE = LIBRA_DIR / "logs" / "sales-sync.log"
LEDGER_FILE = LIBRA_DIR / "data" / "libra-business.db"

BASE = "https://kdpreports.amazon.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# Approximate FX → USD (1 unit of currency = X USD). KDP reports royalties in
# each marketplace's local currency; without conversion the non-USD catalog
# (EU/UK/JP) records revenue_usd=0, so winner_signals / profit_tracker (which key
# on revenue_usd) rank real sellers as if they earned nothing. Approximate
# mid-2026 rates — update if they drift materially. Mirrors the static-rate
# convention already in profit_tracker.py (THB_RATE).
FX_TO_USD = {
    "USD": 1.0, "EUR": 1.08, "GBP": 1.27, "JPY": 0.0067, "CAD": 0.73,
    "AUD": 0.66, "INR": 0.012, "MXN": 0.058, "BRL": 0.18, "SEK": 0.095,
    "PLN": 0.25,
}


def _to_usd(amount: float, currency: str, *, persist_log: bool = True) -> float:
    """Convert a native-currency royalty to USD. Unknown currency -> 0.0 + warn
    (a visible zero beats a silently wrong number)."""
    cur = (currency or "").upper()
    rate = FX_TO_USD.get(cur)
    if rate is None:
        _log(
            f"    !! unknown currency '{cur}' — revenue_usd left 0 (add to FX_TO_USD)",
            persist=persist_log,
        )
        return 0.0
    return round(amount * rate, 2)


# ---------- helpers ----------

def _log(msg: str, persist: bool = True) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    if not persist:
        return
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def _tg(msg: str) -> None:
    """Telegram notify (best-effort). Same .env pattern as scripts/free_promo_auto."""
    import os
    import urllib.parse
    import urllib.request

    def _env(k):
        v = os.getenv(k)
        if v:
            return v
        envf = Path(__file__).parent / ".env"
        if envf.exists():
            for line in envf.read_text().splitlines():
                if line.startswith(k + "="):
                    return line.split("=", 1)[1].strip()
        return None

    tok, chat = _env("TELEGRAM_BOT_TOKEN"), _env("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return
    payload = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
    try:
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{tok}/sendMessage", data=payload, timeout=20)
    except Exception as e:
        _log(f"telegram failed: {e}")


def _load_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    return default


def merge_title_baselines(previous: dict, current_rows: list[dict]) -> dict:
    """Replace current ASINs without dropping rows omitted by KDP's top list."""
    merged = {asin: values.copy() for asin, values in previous.items()}
    for row in current_rows:
        asin = row.get("asin", "")
        if asin:
            merged[asin] = {
                "orders": int(row.get("orders", 0) or 0),
                "pagesRead": int(row.get("pagesRead", 0) or 0),
                "royalties": float(row.get("royalties", 0.0) or 0.0),
                "currency": row.get("currency", ""),
            }
    return merged


def merged_title_rows(merged: dict, current_rows: list[dict], overview_currency: str) -> list[dict]:
    """Month-cumulative title rows for the ledger snapshot: today's widget rows
    plus last-seen rows for titles KDP's top-N widget no longer lists (their MTD
    totals still count in the overview, so dropping them would fake a gap).
    Rows merged before currency was tracked fall back to the overview currency."""
    rows = {row["asin"]: dict(row) for row in current_rows if row.get("asin")}
    for asin, values in merged.items():
        if asin not in rows:
            rows[asin] = {
                "asin": asin,
                "orders": values.get("orders", 0),
                "pagesRead": values.get("pagesRead", 0),
                "royalties": values.get("royalties", 0.0),
                "currency": values.get("currency") or overview_currency,
            }
    return [rows[asin] for asin in sorted(rows)]


def ledger_snapshot_from_kdp(
    data: dict, observed_at: str, *, persist_log: bool = True
) -> dict:
    """Convert a KDP dashboard response to the business-ledger contract."""
    overview = data["overview"]
    return {
        "observed_at": observed_at,
        "month": observed_at[:7],
        "overview": {
            "royalties_usd": _to_usd(
                float(overview.get("totalRoyalties", 0.0) or 0.0),
                overview.get("currency", ""),
                persist_log=persist_log,
            ),
            "orders_all_types": int(overview.get("digitalOrders", 0) or 0)
            + int(overview.get("printOrders", 0) or 0),
            "kenp": int(overview.get("kenpRead", 0) or 0),
        },
        "titles": [
            {
                "asin": row.get("asin", ""),
                "orders": int(row.get("orders", 0) or 0),
                "kenp": int(row.get("pagesRead", 0) or 0),
                "royalties_usd": _to_usd(
                    float(row.get("royalties", 0.0) or 0.0),
                    row.get("currency", ""),
                    persist_log=persist_log,
                ),
            }
            for row in data["titles"]
            if row.get("asin")
        ],
    }


# Stopwords (multi-language) dropped before token-overlap matching so generic
# connectors don't inflate the score. Topic words carry the signal.
_STOP = {
    "the", "a", "an", "of", "for", "and", "to", "in", "on", "with", "your", "you",
    "de", "la", "el", "los", "las", "para", "en", "y", "con", "del", "un", "una",
    "le", "les", "des", "et", "der", "die", "das", "und", "fur", "mit", "im",
    "guia", "guide", "guida", "guide", "paso", "step", "book", "edition",
}


def _norm_title(t: str) -> str:
    """Lowercase, strip accents (ó->o, ñ->n), collapse to single spaces."""
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def _tokens(t: str) -> set[str]:
    return {w for w in _norm_title(t).split() if w not in _STOP and len(w) > 1}


def build_indexes() -> tuple[dict, dict, dict]:
    """Return (asin->slug, normtitle->slug, slug->{path,tokens})."""
    by_asin, by_title, listings = {}, {}, {}
    for lf in sorted(KDP_DIR.glob("*/listing.json")):
        slug = lf.parent.name
        d = _load_json(lf, {})
        listings[slug] = {"path": lf, "tokens": _tokens(d.get("title", ""))}
        if d.get("asin"):
            by_asin[d["asin"]] = slug
        t = _norm_title(d.get("title", ""))
        if t:
            by_title[t] = slug
    return by_asin, by_title, listings


def _backfill_asin(slug: str, asin: str, idx) -> None:
    by_asin, _, listings = idx
    lf = listings[slug]["path"]
    d = _load_json(lf, {})
    if d.get("asin") != asin:
        d["asin"] = asin
        lf.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        by_asin[asin] = slug
        _log(f"  backfilled asin {asin} -> {slug}")


def resolve_slug(
    asin: str, title: str, idx, *, backfill: bool = True, persist_log: bool = True
) -> str | None:
    by_asin, by_title, listings = idx
    if asin in by_asin:
        return by_asin[asin]

    # Exact normalized title (fast path).
    slug = by_title.get(_norm_title(title))
    if slug:
        if backfill:
            _backfill_asin(slug, asin, idx)
        return slug

    # Token-overlap: KDP often merges title+subtitle, so match by how much of a
    # listing's title tokens appear in the (longer) KDP title. Pick the best.
    api_tokens = _tokens(title)
    if not api_tokens:
        return None
    best_slug, best_score = None, 0.0
    for s, info in listings.items():
        lt = info["tokens"]
        if not lt:
            continue
        score = len(lt & api_tokens) / len(lt)
        if score > best_score:
            best_slug, best_score = s, score
    if best_slug and best_score >= 0.6 and len(listings[best_slug]["tokens"] & api_tokens) >= 3:
        _log(f"  matched by tokens ({best_score:.2f}) -> {best_slug}", persist=persist_log)
        if backfill:
            _backfill_asin(best_slug, asin, idx)
        return best_slug
    return None


def upsert_today_snapshot(slug: str, snap: dict) -> str:
    """Append today's snapshot, or replace it if one already exists for today."""
    path = KDP_DIR / slug / "feedback-history.json"
    history = _load_json(path, [])
    today = snap["date"]

    prev = next((s for s in reversed(history) if s.get("date") != today), None)
    snap["delta_units"] = snap.get("units_7d", 0) - (prev or {}).get("units_7d", 0)
    snap["delta_kenp"] = snap.get("kenp_7d", 0) - (prev or {}).get("kenp_7d", 0)

    history = [s for s in history if s.get("date") != today]
    history.append(snap)
    path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    return "updated" if prev is not None and any(s.get("date") == today for s in _load_json(path, [])) else "added"


# ---------- KDP fetch ----------

async def fetch_kdp() -> dict:
    """Return {'overview': {...}, 'titles': [{asin,title,orders,pagesRead,royalties,currency}]}."""
    from playwright.async_api import async_playwright

    date_param = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=str(SESSION_FILE), user_agent=UA)
        page = await context.new_page()
        await page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)

        async def get_json(path: str):
            resp = await context.request.get(BASE + path)
            if resp.status != 200 or "json" not in resp.headers.get("content-type", ""):
                raise RuntimeError(f"{path} -> status {resp.status} ({resp.headers.get('content-type','')[:30]})")
            return await resp.json()

        overview = (await get_json(
            f"/reports/dashboard/overview?date={date_param}&viewOption=THIS_MONTH"
        )).get("overviewWidget", {})
        titles = (await get_json(
            f"/reports/dashboard/topEarningTitles?date={date_param}&viewOption=THIS_MONTH"
        )).get("topTitlesWidget", {}).get("topTitles", [])

        await browser.close()
        return {"overview": overview, "titles": titles}


# ---------- main ----------

def sync(dry_run: bool = False) -> None:
    today = date.today().isoformat()
    month = today[:7]

    def emit(message: str) -> None:
        _log(message, persist=not dry_run)

    emit(f"=== KDP sales sync {today} (dry_run={dry_run}) ===")
    data = asyncio.run(fetch_kdp())
    ov = data["overview"]
    emit(f"Overview THIS_MONTH: digitalOrders={ov.get('digitalOrders')} "
         f"printOrders={ov.get('printOrders')} "
         f"kenpRead={ov.get('kenpRead')} royalties={ov.get('totalRoyalties')} {ov.get('currency')}")

    state = _load_json(STATE_FILE, {})
    if state.get("month") != month:
        state = {"month": month, "titles": {}}  # cumulative resets each calendar month
    baseline = state["titles"]

    idx = build_indexes()
    new_baseline = merge_title_baselines(baseline, data["titles"])

    observed_at = datetime.now().astimezone().isoformat(timespec="seconds")
    ledger_snapshot = ledger_snapshot_from_kdp(
        {**data, "titles": merged_title_rows(
            new_baseline, data["titles"], data["overview"].get("currency", ""))},
        observed_at, persist_log=not dry_run,
    )
    if dry_run:
        emit(f"[dry-run] reconciliation input: {ledger_snapshot}")
    else:
        record_kdp_snapshot(LEDGER_FILE, ledger_snapshot)
    recorded = 0
    events = []

    for t in data["titles"]:
        asin = t.get("asin", "")
        cur_orders = int(t.get("orders", 0) or 0)
        cur_pages = int(t.get("pagesRead", 0) or 0)
        cur_roy = float(t.get("royalties", 0.0) or 0.0)
        prev = baseline.get(asin, {"orders": 0, "pagesRead": 0, "royalties": 0.0})
        d_orders = max(0, cur_orders - int(prev.get("orders", 0)))
        d_pages = max(0, cur_pages - int(prev.get("pagesRead", 0)))
        d_roy = round(max(0.0, cur_roy - float(prev.get("royalties", 0.0))), 2)

        slug = resolve_slug(
            asin,
            t.get("title", ""),
            idx,
            backfill=not dry_run,
            persist_log=not dry_run,
        )
        tag = slug or f"UNMATCHED({asin})"
        emit(f"  {tag}: MTD orders={cur_orders} pages={cur_pages} roy={cur_roy} "
             f"| today +{d_orders}o +{d_pages}p +{d_roy}{t.get('currency','')}")

        if slug is None:
            emit(f"    !! no listing.json matches '{t.get('title','')[:60]}' — skipped")
            continue

        # Record a snapshot when there is a daily increment, or to seed the first
        # observation of a book that already has month-to-date sales.
        first_seen = asin not in baseline
        if d_orders == 0 and d_pages == 0 and not (first_seen and (cur_orders or cur_pages)):
            continue

        snap = {
            "date": today,
            "source": "kdp_sales_sync",
            "units_7d": d_orders,
            "kenp_7d": d_pages,
            "revenue_usd": _to_usd(
                d_roy, t.get("currency", ""), persist_log=not dry_run
            ),
            "mtd_orders": cur_orders,
            "mtd_kenp": cur_pages,
            "mtd_royalties": cur_roy,
            "currency": t.get("currency", ""),
        }
        if dry_run:
            emit(f"    [dry-run] would record -> {slug}: {snap}")
        else:
            how = upsert_today_snapshot(slug, snap)
            emit(f"    {how} snapshot -> {slug}")
            recorded += 1
            events.append(
                f"• {slug}: +{d_orders} order, +{d_pages} KU pages, "
                f"+{d_roy} {t.get('currency','')} (MTD {cur_orders}o/{cur_pages}p)")

    if not dry_run:
        state["titles"] = new_baseline
        state["updated_at"] = datetime.now().isoformat(timespec="seconds")
        STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        emit(f"Done. {recorded} book(s) updated. State saved -> {STATE_FILE.name}")
        if events:
            _tg("📚 Libra KDP — ความเคลื่อนไหววันนี้:\n" + "\n".join(events))
    else:
        emit("Done (dry-run, nothing written).")


if __name__ == "__main__":
    sync(dry_run="--dry-run" in sys.argv)
