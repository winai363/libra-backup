"""Read-only KDP royalties and launch checkpoint reporting."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from scripts.search_organic_report import latest_search_console_snapshot

ROOT = Path(__file__).resolve().parent
BANGKOK = ZoneInfo("Asia/Bangkok")
REVIEW_SLUG = "ai-augmented-productivity-toolkit"
DOWNLOADS = ROOT.parent / "downloads"
REPORT_NAME = "libra-kdp-goal-latest"


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _local_time(value) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed.astimezone(BANGKOK) if parsed.tzinfo else parsed.replace(tzinfo=BANGKOK)


def _watched(config: dict) -> list[tuple[str, str, str]]:
    """(report key, slug, asin) per watched edition. A slug may list several
    ASINs (ebook + paperback of one title); each gets its own key."""
    out = []
    for slug, value in config["watch_asins"].items():
        asins = [value] if isinstance(value, str) else list(value)
        for asin in asins:
            out.append((slug if len(asins) == 1 else f"{slug}#{asin}", slug, asin))
    return out


def _book_status(listing: dict, roster: dict, slug: str, asin: str) -> dict:
    # A watched ASIN may be the ebook (top-level fields) or a print edition
    # (fields under its own "paperback"/"hardcover" key, as the roster writes them).
    fmt, edition = next(
        ((name, listing[name]) for name in ("paperback", "hardcover")
         if isinstance(listing.get(name), dict) and listing[name].get("asin") == asin),
        ("ebook", listing),
    )
    local = _local_time(edition.get("live_status_checked_at"))
    remote = _local_time(roster.get("fetched_at"))
    matches = [
        row for row in roster.get("entries", [])
        if row.get("slug") == slug and row.get("asin") == asin and row.get("format", "ebook") == fmt
    ]
    if matches and remote and (not local or remote >= local):
        return {"status": matches[0]["status"], "checked_at": remote.isoformat()}
    if local and edition.get("asin") == asin:
        return {"status": edition.get("live_status", "UNKNOWN"), "checked_at": local.isoformat()}
    return {"status": "UNKNOWN", "checked_at": None}


def _month_index(month: str) -> int:
    year, number = map(int, month.split("-"))
    return year * 12 + number


def _goal(rows: list[dict], config: dict, as_of: datetime) -> dict:
    month = as_of.strftime("%Y-%m")
    current = next((row for row in rows if row["month"] == month), None)
    closed = [row for row in rows if row["month"] < month]
    target = config["target_royalties_usd"]
    streak = 0
    expected = _month_index(month) - 1
    for row in reversed(closed):
        if (row["month"] < config["first_full_month"]
                or _month_index(row["month"]) != expected or row["royalties_usd"] < target):
            break
        streak += 1
        expected -= 1
    last_three = closed[-3:]
    return {
        "target": target,
        "required_months": config["consecutive_months"],
        "consecutive_months": streak,
        "achieved": streak >= config["consecutive_months"],
        "current_month": current,
        "mtd_gap": round(max(0, target - current["royalties_usd"]), 2) if current else None,
        "last_closed_month": closed[-1] if closed else None,
        "last_three_average": round(sum(row["royalties_usd"] for row in last_three) / 3, 2)
        if len(last_three) == 3 and _month_index(month) - _month_index(last_three[0]["month"]) == 3
        else None,
    }


def _money(ledger: sqlite3.Connection, as_of: datetime, asins: dict[str, str]) -> tuple[list[dict], dict]:
    """`asins` maps a report key to one ASIN."""
    ledger.row_factory = sqlite3.Row
    rows = ledger.execute(
        """
        WITH latest AS (
          SELECT id, month, observed_at, royalties_usd, orders_all_types, kenp,
                 ROW_NUMBER() OVER (PARTITION BY month ORDER BY observed_at DESC, id DESC) AS n
          FROM kdp_snapshots
          WHERE julianday(observed_at) <= julianday(?)
        )
        SELECT id, month, observed_at, royalties_usd, orders_all_types, kenp
        FROM latest WHERE n = 1 ORDER BY month
        """, (as_of.isoformat(),),
    ).fetchall()
    data = [dict(row) for row in rows]
    current = next((row for row in data if row["month"] == as_of.strftime("%Y-%m")), None)
    titles = {slug: None for slug in asins}
    if current:
        for slug, asin in asins.items():
            row = ledger.execute(
                "SELECT royalties_usd, orders_count, kenp FROM kdp_title_attribution WHERE snapshot_id=? AND asin=?",
                (current["id"], asin),
            ).fetchone()
            if row is not None:
                titles[slug] = dict(row)
    return data, titles


def _other_earners(ledger: sqlite3.Connection, as_of: datetime, watched: set[str]) -> list[dict]:
    """Titles outside the watch list that KDP reports royalties, orders or pages
    for in the current month's latest snapshot, so the report shows where the
    month's money really came from."""
    ledger.row_factory = sqlite3.Row
    snapshot = ledger.execute(
        "SELECT id FROM kdp_snapshots WHERE month=? AND julianday(observed_at) <= julianday(?)"
        " ORDER BY observed_at DESC, id DESC LIMIT 1",
        (as_of.strftime("%Y-%m"), as_of.isoformat()),
    ).fetchone()
    if snapshot is None:
        return []
    rows = ledger.execute(
        "SELECT asin, royalties_usd, orders_count, kenp FROM kdp_title_attribution"
        " WHERE snapshot_id=? ORDER BY royalties_usd DESC, asin", (snapshot["id"],),
    ).fetchall()
    return [dict(row) for row in rows
            if row["asin"] not in watched and (row["royalties_usd"] or row["orders_count"] or row["kenp"])]


def _titles_by_asin(kdp_dir: Path) -> dict[str, str]:
    names = {}
    for path in kdp_dir.glob("*/listing.json"):
        listing = _read_json(path)
        if listing.get("asin"):
            names[listing["asin"]] = listing.get("title") or path.parent.name
    return names


def _launch_windows(ledger, config: dict, article: dict, as_of: datetime, site_campaign: str | None) -> list[dict]:
    launch = _local_time(article.get("published_at"))
    if not launch or not article.get("qa_approved") or launch > as_of:
        return []
    windows = []
    for days in config["launch_checkpoints_days"]:
        due = launch + timedelta(days=days)
        counts = {}
        if ledger is not None:
            counts = {kind: (total, site_total) for kind, total, site_total in ledger.execute(
                """
                SELECT event_kind, COUNT(*), SUM(campaign = ?) FROM hub_events
                WHERE slug=? AND julianday(occurred_at) >= julianday(?)
                  AND julianday(occurred_at) < julianday(?)
                  AND (event_kind='amazon_outbound' OR
                       (event_kind IN ('qualified_view', 'sample_download') AND
                        CASE WHEN json_valid(payload_json)
                             THEN json_extract(payload_json, '$.page_id') END = ?))
                GROUP BY event_kind
                """,
                (site_campaign, config["launch_slug"], launch.isoformat(), min(due, as_of).isoformat(),
                 "article:" + config["launch_article"]),
            )}
        views = counts.get("qualified_view", (0, 0))
        clicks = counts.get("amazon_outbound", (0, 0))
        downloads = counts.get("sample_download", (0, 0))
        window = {
            "days": days,
            "due": due.isoformat(),
            "state": "COMPLETE" if as_of >= due else "COLLECTING",
            "sample_requests": views[0] if ledger is not None else None,
            "title_amazon_clicks": clicks[0] if ledger is not None else None,
        }
        if site_campaign:
            window["owned_site"] = {
                "sample_requests": views[1] if ledger is not None else None,
                "sample_downloads": downloads[1] if ledger is not None else None,
                "title_amazon_clicks": clicks[1] if ledger is not None else None,
            }
        windows.append(window)
    return windows


def build_report(
    data_dir: Path = ROOT / "data", kdp_dir: Path = ROOT.parent / "kdp", *, as_of: datetime | None = None,
) -> dict:
    now = _local_time((as_of or datetime.now(BANGKOK)).isoformat())
    config = json.loads((data_dir / "kdp_goal.json").read_text(encoding="utf-8"))
    roster = _read_json(kdp_dir / "bookshelf-roster.json")
    article = _read_json(data_dir / "growth_articles" / (config["launch_article"] + ".json"))
    portfolio = _read_json(data_dir / "search_portfolio.json")
    site_campaign = portfolio.get("public_site_campaign")
    ledger_path = data_dir / "libra-business.db"
    state = "AVAILABLE"
    try:
        with closing(sqlite3.connect(f"{ledger_path.resolve().as_uri()}?mode=ro", uri=True)) as ledger:
            rows, titles = _money(ledger, now, {key: asin for key, _, asin in _watched(config)})
            windows = _launch_windows(ledger, config, article, now, site_campaign)
            others = _other_earners(ledger, now, {asin for _, _, asin in _watched(config)})
    except sqlite3.Error:
        state = "UNKNOWN"
        rows, titles, others = [], {}, []
        windows = _launch_windows(None, config, article, now, site_campaign)
    books = {}
    for key, slug, asin in _watched(config):
        listing = _read_json(kdp_dir / slug / "listing.json")
        books[key] = {
            "slug": slug,
            "asin": asin,
            **_book_status(listing, roster, slug, asin),
            "mtd": titles.get(key),
            "pending_update": bool(listing.get("pending_update")),
        }
    names = _titles_by_asin(kdp_dir) if others else {}
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "ledger": state,
        "goal": _goal(rows, config, now),
        "books": books,
        "other_earners": [{**row, "title": names.get(row["asin"])} for row in others],
        "milestones": config["milestones_usd"],
        "launch": windows,
        "search_console_site": latest_search_console_snapshot(
            data_dir / "search_console_snapshots.jsonl", now.date(), site=portfolio.get("search_console_site"),
        ),
    }


def render_report(report: dict) -> str:
    def dollars(number):
        return "ยังไม่มีข้อมูล" if number is None else f"${number:,.2f}"

    def count(value):
        return "ยังไม่มีข้อมูล" if value is None else str(value)

    goal = report["goal"]
    current = goal["current_month"]
    closed = goal["last_closed_month"]
    month_label = report["generated_at"][:7]
    lines = [
        f"📚 Libra KDP · เป้า ${goal['target']:,}/เดือน",
        f"{month_label} ถึงวันที่รายงาน {dollars(current['royalties_usd'] if current else None)}"
        f" · ขาด {dollars(goal['mtd_gap'])}"
        + (f" · KDP อัปเดต {current['observed_at'][:16]}" if current else ""),
        f"เดือนปิดล่าสุด {closed['month'] if closed else '—'} "
        f"{dollars(closed['royalties_usd'] if closed else None)}"
        f" · เฉลี่ย 3 เดือน {dollars(goal['last_three_average'])}"
        f" · ถึงเป้าแล้ว {goal['consecutive_months']}/{goal['required_months']} เดือนติด",
        "หมุดวัด " + " → ".join(f"${value:,}" for value in report["milestones"]),
        "",
    ]
    labels = {
        "entregas-de-trabajo-es": "Entregas",
        "adhd-adults-workbook-es": "Cuaderno de Ejercicios",
        REVIEW_SLUG: "Toolkit",
        "ciudadania-128-bilingue-es": "Ciudadanía",
        "tdah-mujeres-cuaderno-es": "TDAH mujeres",
    }
    status_labels = {
        "LIVE_UPDATES_IN_REVIEW": "ฉบับเดิมขายอยู่ · ฉบับแก้รอตรวจ",
        "LIVE_UPDATES_PUBLISHING": "Amazon กำลังเผยแพร่ฉบับแก้",
        "LIVE": "Live",
        "BLOCKED": "ถูกบล็อก",
    }
    for key, book in report["books"].items():
        slug = book.get("slug", key)
        mtd = book["mtd"]
        sales_text = (
            f"{dollars(mtd['royalties_usd'])} · {mtd['orders_count']} ออเดอร์ที่รายงาน"
            if mtd is not None else "ยังไม่มีข้อมูลราย ASIN ในรอบนี้"
        )
        status = status_labels.get(book["status"], book["status"])
        if slug == REVIEW_SLUG and book["checked_at"]:
            status += f" (เช็ก {book['checked_at'][:16]})"
        lines.append(f"• {labels.get(slug, slug)} {book['asin']} · {status} · {sales_text}")
    for other in report.get("other_earners", []):
        lines.append(f"• นอกรายการเฝ้า · {other.get('title') or 'ไม่ทราบชื่อ'} {other['asin']}"
                     f" · {dollars(other['royalties_usd'])} · {other['orders_count']} ออเดอร์ที่รายงาน"
                     f" · {other['kenp']} หน้าที่อ่าน")
    for window in report["launch"]:
        progress = "ครบกำหนด" if window["state"] == "COMPLETE" else "กำลังเก็บข้อมูล"
        lines.append(f"• Entregas {window['days']} วัน {window['due'][:10]} · {progress}"
                     f" · เปิดหน้าตัวอย่าง {count(window['sample_requests'])}"
                     f" · คลิกไป Amazon ของเล่มนี้ {count(window['title_amazon_clicks'])}")
        if "owned_site" in window:
            site = window["owned_site"]
            lines.append(f"  KeenPeak · เปิดตัวอย่าง {count(site['sample_requests'])}"
                         f" · ดาวน์โหลด {count(site['sample_downloads'])}"
                         f" · คลิกไป Amazon {count(site['title_amazon_clicks'])}")
    search = report["search_console_site"]
    if search.get("status") == "AVAILABLE":
        metrics = search["metrics"]
        window = search.get("window") or {}
        lines.append(
            f"• Google Search Console รวมหน้าในรายงาน {window.get('start', '—')}–{window.get('end', '—')}"
            f" · แสดง {count(metrics.get('impressions'))} · คลิก {count(metrics.get('clicks'))}"
        )
    page_index = search.get("page_index") or {}
    if page_index.get("coverage"):
        lines.append(f"• ดัชนี Google หน้าตัวอย่าง Entregas · {page_index['coverage']}")
    search_page = search.get("page_performance") or {}
    if search_page.get("metrics"):
        metrics = search_page["metrics"]
        lines.append(f"• Google หน้าตัวอย่าง Entregas · แสดง {count(metrics.get('impressions'))}"
                     f" · คลิก {count(metrics.get('clicks'))}")
        queries = [row["query"] for row in search_page.get("queries", [])[:3]]
        if queries:
            lines.append("  คำค้นที่ Google รายงาน · " + " / ".join(queries))
    review_status = report["books"].get(REVIEW_SLUG, {}).get("status")
    if review_status == "LIVE_UPDATES_IN_REVIEW":
        lines.append("งานถัดไป · รอผลตรวจ Toolkit แล้วตรวจว่า Kindle ส่งฉบับแก้จริง")
    elif review_status == "LIVE_UPDATES_PUBLISHING":
        lines.append("งานถัดไป · รอ Toolkit กลับเป็น Live แล้วตรวจว่าฉบับที่ขายมี QR และเปิดชุดดาวน์โหลดได้")
    elif review_status == "LIVE" and report["books"][REVIEW_SLUG].get("pending_update"):
        lines.append("งานถัดไป · Toolkit กลับเป็น Live แล้ว ตรวจว่า Kindle ส่งฉบับแก้ก่อนปิดงาน")
    elif review_status == "BLOCKED":
        lines.append("งานถัดไป · เปิด Bookshelf เพื่ออ่านเหตุผลที่ Amazon ระบุ")
    if report["launch"]:
        first = report["launch"][0]
        if first["state"] == "COLLECTING":
            lines.append("งานถัดไป · เก็บผลหน้า Entregas จนถึงรอบ 7 วันและ 30 วัน")
        elif first["sample_requests"] == 0:
            lines.append("งานถัดไป · ตรวจการจัดทำดัชนีและช่องทางเข้าถึงแบบฟอร์ม")
        elif first["title_amazon_clicks"] == 0:
            lines.append("งานถัดไป · ตรวจตำแหน่งและข้อความลิงก์ไป Amazon บนหน้า Entregas")
        else:
            lines.append("งานถัดไป · เทียบแนวโน้มคลิกกับค่าลิขสิทธิ์ราย ASIN ก่อนเลือกเล่มถัดไป")
    lines.append("คลิกจาก Libra และออเดอร์จาก Amazon เป็นข้อมูลคนละชุด ออเดอร์ที่รายงานอาจรวมโปรฟรี")
    return "\n".join(lines)


def write_report(report: dict, directory: Path = DOWNLOADS) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    contents = {
        ".md": "# เป้ารายได้ KDP ของ Libra\n\n" + render_report(report).replace("\n", "\n\n") + "\n",
        ".json": json.dumps(report, ensure_ascii=False, indent=2) + "\n",
    }
    for suffix, payload in contents.items():
        path = directory / (REPORT_NAME + suffix)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as tmp:
            tmp.write(payload)
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(path)
