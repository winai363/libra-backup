import json
from datetime import datetime
from pathlib import Path
import sqlite3

from business_ledger import init_ledger
import kdp_goal_report as goals
from scripts import libra_distribution_report


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_daily_report_uses_latest_kdp_totals_and_excludes_late_launch_events(tmp_path):
    data = tmp_path / "data"
    books = tmp_path / "kdp"
    config = json.loads((goals.ROOT / "data/kdp_goal.json").read_text())
    _write(data / "kdp_goal.json", config)
    _write(data / "search_portfolio.json", {"public_site_campaign": "keenpeak-books"})
    _write(data / "growth_articles" / (config["launch_article"] + ".json"), {
        "qa_approved": True,
        "published_at": "2026-12-18T16:06:00+07:00",
    })
    review = goals.REVIEW_SLUG
    _write(books / review / "listing.json", {
        "asin": config["watch_asins"][review],
        "live_status": "LIVE_UPDATES_IN_REVIEW",
        "live_status_checked_at": "2026-12-18T18:33:00+07:00",
    })
    _write(books / "bookshelf-roster.json", {
        "fetched_at": "2026-12-18T16:06:00",
        "entries": [{"slug": review, "asin": config["watch_asins"][review], "format": "ebook", "status": "LIVE"}],
    })
    ledger = data / "libra-business.db"
    init_ledger(ledger)
    with sqlite3.connect(ledger) as db:
        db.executemany(
            "INSERT INTO kdp_snapshots(id,observed_at,month,royalties_usd,orders_all_types,kenp,raw_json,source_key,content_hash) VALUES(?,?,?,?,?,?,'{}',?,?)",
            [
                (1, "2026-12-18T09:15:00+07:00", "2026-12", 6.46, 3, 198, "one", "one"),
                (2, "2026-12-25T09:15:00+07:00", "2026-12", 8.00, 4, 200, "two", "two"),
            ],
        )
        asin = config["watch_asins"][config["launch_slug"]]
        db.execute("INSERT INTO kdp_title_attribution VALUES(?,?,?,?,?)", (2, asin, 2.08, 1, 0))
        for number, (stamp, kind, page) in enumerate([
            ("2026-12-18T09:05:59+00:00", "qualified_view", "article:plantilla-para-pedir-aprobacion"),
            ("2026-12-19T09:00:00+00:00", "qualified_view", "article:plantilla-para-pedir-aprobacion"),
            ("2026-12-19T09:03:00+00:00", "qualified_view", "guide:entregas-de-trabajo"),
            ("2026-12-19T09:04:00+00:00", "amazon_outbound", ""),
            ("2026-12-25T09:07:00+00:00", "amazon_outbound", ""),
        ]):
            db.execute(
                "INSERT INTO hub_events(event_key,occurred_at,slug,campaign,event_kind,payload_json) VALUES(?,?,?,?,?,?)",
                (str(number), stamp, config["launch_slug"], "keenpeak-books" if number < 4 else "unattributed",
                 kind, json.dumps({"page_id": page})),
            )
    report = goals.build_report(data, books, as_of=datetime.fromisoformat("2026-12-26T09:50:00+07:00"))
    assert report["goal"]["mtd_gap"] == 992
    assert report["books"][config["launch_slug"]]["mtd"]["royalties_usd"] == 2.08
    assert report["books"][review]["status"] == "LIVE_UPDATES_IN_REVIEW"
    first, second = report["launch"]
    assert (first["state"], first["sample_requests"], first["title_amazon_clicks"]) == ("COMPLETE", 1, 1)
    assert (second["state"], second["sample_requests"], second["title_amazon_clicks"]) == ("COLLECTING", 1, 2)
    assert first["owned_site"] == second["owned_site"] == {
        "sample_requests": 1, "sample_downloads": 0, "title_amazon_clicks": 1,
    }


def test_paperback_watch_reads_its_own_status_from_listing_and_roster():
    slug, asin = "paper-only", "B0PAPER001"
    listing = {"paperback": {"asin": asin, "live_status": "IN_REVIEW",
                             "live_status_checked_at": "2026-12-19T18:30:00+07:00"}}
    assert goals._book_status(listing, {}, slug, asin)["status"] == "IN_REVIEW"
    roster = {"fetched_at": "2026-12-20T08:45:00",
              "entries": [{"slug": slug, "asin": asin, "format": "paperback", "status": "LIVE"}]}
    assert goals._book_status(listing, roster, slug, asin)["status"] == "LIVE"


def test_two_recent_closed_months_at_target_are_required():
    config = {"target_royalties_usd": 1000, "first_full_month": "2027-01", "consecutive_months": 2}
    rows = [
        {"month": "2027-01", "royalties_usd": 1000},
        {"month": "2027-02", "royalties_usd": 1100},
    ]
    assert goals._goal(rows, config, datetime(2027, 2, 25))["consecutive_months"] == 1
    assert goals._goal(rows, config, datetime(2027, 3, 1))["achieved"]
    assert not goals._goal(rows, config, datetime(2027, 4, 1))["achieved"]


def test_scheduled_wrapper_uses_existing_notification_and_keeps_legacy_outputs(monkeypatch):
    sent = []
    legacy = []
    monkeypatch.setattr(goals, "build_report", lambda: {})
    monkeypatch.setattr(goals, "write_report", lambda report: None)
    monkeypatch.setattr(goals, "render_report", lambda report: "current goal")
    monkeypatch.setattr(libra_distribution_report.distribution_report, "send_telegram",
                        lambda message: sent.append(message) or True)
    monkeypatch.setattr(libra_distribution_report.distribution_report, "main",
                        lambda *, send: legacy.append(send))
    assert libra_distribution_report.main(send=True) == 0
    assert sent == ["current goal"] and legacy == [False]


def test_one_title_can_watch_ebook_and_paperback(tmp_path):
    # 20 Dec 2026: the citizenship guide sells as ebook B0HTXJ6N25 and paperback
    # B0HWXV4X5Y; the goal report must show both editions.
    data = tmp_path / "data"
    books = tmp_path / "kdp"
    config = json.loads((goals.ROOT / "data/kdp_goal.json").read_text())
    config["watch_asins"] = {"ciudadania-128-bilingue-es": ["B0HTXJ6N25", "B0HWXV4X5Y"]}
    _write(data / "kdp_goal.json", config)
    _write(data / "search_portfolio.json", {})
    _write(books / "ciudadania-128-bilingue-es" / "listing.json", {
        "asin": "B0HTXJ6N25", "paperback": {"asin": "B0HWXV4X5Y"},
    })
    _write(books / "bookshelf-roster.json", {
        "fetched_at": "2026-12-20T13:25:00",
        "entries": [
            {"slug": "ciudadania-128-bilingue-es", "asin": "B0HTXJ6N25", "format": "ebook", "status": "LIVE"},
            {"slug": "ciudadania-128-bilingue-es", "asin": "B0HWXV4X5Y", "format": "paperback", "status": "LIVE"},
        ],
    })
    ledger = data / "libra-business.db"
    init_ledger(ledger)
    with sqlite3.connect(ledger) as db:
        db.execute(
            "INSERT INTO kdp_snapshots(id,observed_at,month,royalties_usd,orders_all_types,kenp,raw_json,source_key,content_hash) VALUES(1,'2026-12-20T09:15:00+07:00','2026-12',1.0,1,0,'{}','k','h')"
        )
        db.execute("INSERT INTO kdp_title_attribution VALUES(1,'B0HWXV4X5Y',4.26,1,0)")
    report = goals.build_report(data, books, as_of=datetime.fromisoformat("2026-12-20T14:00:00+07:00"))
    ebook = report["books"]["ciudadania-128-bilingue-es#B0HTXJ6N25"]
    paper = report["books"]["ciudadania-128-bilingue-es#B0HWXV4X5Y"]
    assert (ebook["status"], ebook["mtd"]) == ("LIVE", None)
    assert (paper["status"], paper["mtd"]["royalties_usd"]) == ("LIVE", 4.26)
    text = goals.render_report(report)
    assert "B0HTXJ6N25" in text and "B0HWXV4X5Y" in text


def test_report_lists_earning_titles_outside_the_watch_list(tmp_path):
    data = tmp_path / "data"
    books = tmp_path / "kdp"
    config = json.loads((goals.ROOT / "data/kdp_goal.json").read_text())
    _write(data / "kdp_goal.json", config)
    _write(data / "search_portfolio.json", {})
    _write(data / "growth_articles" / (config["launch_article"] + ".json"), {
        "qa_approved": True, "published_at": "2026-12-18T16:06:00+07:00",
    })
    _write(books / "watercolor" / "listing.json", {"asin": "B0OTHER0001", "title": "Acuarela"})
    ledger = data / "libra-business.db"
    init_ledger(ledger)
    watched = config["watch_asins"][config["launch_slug"]]
    watched = watched if isinstance(watched, str) else watched[0]
    with sqlite3.connect(ledger) as db:
        db.execute(
            "INSERT INTO kdp_snapshots(id,observed_at,month,royalties_usd,orders_all_types,kenp,raw_json,source_key,content_hash)"
            " VALUES(1,'2026-12-25T09:15:00+07:00','2026-12',9.01,4,249,'{}','a','a')")
        db.executemany("INSERT INTO kdp_title_attribution VALUES(?,?,?,?,?)", [
            (1, "B0OTHER0001", 4.78, 2, 83), (1, "B0OTHER0002", 0.0, 0, 0), (1, watched, 2.08, 1, 0),
        ])
    report = goals.build_report(data, books, as_of=datetime.fromisoformat("2026-12-26T09:50:00+07:00"))

    assert report["other_earners"] == [
        {"asin": "B0OTHER0001", "royalties_usd": 4.78, "orders_count": 2, "kenp": 83, "title": "Acuarela"},
    ]
    assert "นอกรายการเฝ้า · Acuarela B0OTHER0001 · $4.78 · 2 ออเดอร์ที่รายงาน · 83 หน้าที่อ่าน" in goals.render_report(report)
