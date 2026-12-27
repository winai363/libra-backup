"""Public search portfolio policy and privacy-safe organic measurements."""
from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "libra-search-portfolio/1"
SEARCH_CAMPAIGN = "search-surface"
UNATTRIBUTED_CAMPAIGN = "unattributed"


def load_search_portfolio(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise ValueError("unsupported search portfolio schema")
    if not isinstance(payload.get("books"), list):
        raise ValueError("search portfolio books must be a list")
    return payload


def _listing_for(kdp_dir: Path, slug: str) -> dict | None:
    try:
        listing = json.loads((kdp_dir / slug / "listing.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if listing.get("live_status") != "LIVE" or not listing.get("asin"):
        return None

    roster_path = kdp_dir / "bookshelf-roster.json"
    if roster_path.exists():
        try:
            roster = json.loads(roster_path.read_text(encoding="utf-8"))
            live = any(
                entry.get("slug") == slug
                and entry.get("format") == "ebook"
                and entry.get("status") == "LIVE"
                for entry in roster.get("entries", [])
            )
        except (OSError, json.JSONDecodeError, AttributeError):
            return None
        if not live:
            return None
    return listing


def _approved_articles(articles_dir: Path, slug: str) -> list[dict]:
    articles = []
    for path in sorted(articles_dir.glob("*.json")):
        try:
            article = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if article.get("qa_approved") is not True or article.get("target_slug") != slug:
            continue
        try:
            published_at = datetime.fromisoformat(article["published_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if published_at.tzinfo is None or published_at > datetime.now(timezone.utc):
            continue
        row = dict(article)
        row["id"] = path.stem
        articles.append(row)
    return sorted(articles, key=lambda row: (row.get("published_at") or "", row["id"]))


def eligible_topics(config: dict, kdp_dir: Path, articles_dir: Path) -> list[dict]:
    topics = []
    books = config.get("books") if isinstance(config, dict) else None
    if not isinstance(books, list):
        return topics
    for book in books:
        if not isinstance(book, dict) or book.get("promotion_status") != "APPROVED":
            continue
        slug = book.get("slug")
        topic = book.get("topic")
        if not isinstance(slug, str) or not isinstance(topic, str):
            continue
        listing = _listing_for(kdp_dir, slug)
        articles = _approved_articles(articles_dir, slug)
        if listing is None or not articles:
            continue
        row = dict(book)
        row["listing"] = listing
        row["articles"] = articles
        topics.append(row)
    return sorted(topics, key=lambda row: row["topic"])


def topic_for_article(topics: list[dict], article_id: str) -> dict | None:
    for topic in topics:
        if any(article.get("id") == article_id for article in topic.get("articles", [])):
            return topic
    return None


def related_articles(topic: dict | None, article_id: str, *, limit: int = 3) -> list[dict]:
    if topic is None:
        return []
    return [
        article for article in topic.get("articles", [])
        if article.get("id") != article_id
    ][:limit]


def article_modified_at(article: dict) -> str | None:
    """Date of the last change: the edit date when it is valid, else the
    publication date, so every published article reports one."""
    try:
        published = datetime.fromisoformat(article["published_at"])
    except (KeyError, TypeError, ValueError):
        return None
    now = datetime.now(timezone.utc)
    try:
        updated = datetime.fromisoformat(article["updated_at"])
        if published <= updated <= now:
            return updated.isoformat()
    except (KeyError, TypeError, ValueError):
        pass
    try:
        return published.isoformat() if published <= now else None
    except TypeError:  # naive timestamp: not comparable, not publishable as a date
        return None


def latest_modified_at(articles: list[dict]) -> str | None:
    """Newest article date of a guide page that lists these articles."""
    dates = [datetime.fromisoformat(d) for a in articles if (d := article_modified_at(a))]
    return max(dates).isoformat() if dates else None


def topic_modified_at(topic: dict) -> str | None:
    """Newest date of a guide page: its articles, or its own text (guide_updated_at)."""
    own = [{"published_at": topic["guide_updated_at"]}] if topic.get("guide_updated_at") else []
    return latest_modified_at(list(topic.get("articles") or []) + own)


def public_search_urls(topics: list[dict], site_base: str, public_mount: str) -> list[str]:
    base = site_base.rstrip("/")
    mount = "/" + public_mount.strip("/")
    urls = [f"{base}{mount}/guides/"]
    for topic in topics:
        urls.append(f"{base}{mount}/guides/{topic['topic']}")
        urls.extend(
            f"{base}{mount}/growth/articles/{article['id']}"
            for article in topic.get("articles", [])
        )
    return urls


def build_view_event(slug: str, campaign: str, page_id: str, *, now=None, event_kind="qualified_view") -> dict:
    return {
        "event_key": secrets.token_hex(16),
        "occurred_at": (now or datetime.now(timezone.utc)).isoformat(),
        "slug": slug,
        "campaign": campaign,
        "event_kind": event_kind,
        "payload": {"page_id": page_id},
    }


def build_scorecard(ledger_path: Path, config: dict, *, now=None) -> dict:
    snapshots = []
    counts = {}
    ledger_status = {"status": "UNKNOWN", "reason": "ledger_unavailable"}
    try:
        uri = f"file:{ledger_path.resolve()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as connection:
            snapshots = connection.execute(
                "SELECT s.month, s.observed_at, s.royalties_usd, s.orders_all_types, s.kenp "
                "FROM kdp_snapshots s JOIN ("
                " SELECT month, MAX(observed_at) observed_at FROM kdp_snapshots GROUP BY month"
                ") latest ON latest.month=s.month AND latest.observed_at=s.observed_at "
                "ORDER BY s.month"
            ).fetchall()
            counts = dict(connection.execute(
                "SELECT event_kind, COUNT(*) FROM hub_events "
                "WHERE campaign=? GROUP BY event_kind", (SEARCH_CAMPAIGN,)
            ).fetchall())
        ledger_status = {"status": "AVAILABLE", "reason": None}
    except (OSError, sqlite3.Error):
        pass
    months = {
        month: {
            "observed_at": observed_at,
            "royalties_usd": royalties,
            "orders_all_types": orders,
            "kenp": kenp,
        }
        for month, observed_at, royalties, orders, kenp in snapshots
    }
    return {
        "generated_at": (now or datetime.now(timezone.utc)).isoformat(),
        "release": config.get("release", {}),
        "ledger": ledger_status,
        "kdp_months": months,
        "traffic": {
            "qualified_views": counts.get("qualified_view", 0) if ledger_status["status"] == "AVAILABLE" else None,
            "amazon_outbound": counts.get("amazon_outbound", 0) if ledger_status["status"] == "AVAILABLE" else None,
        },
        "search_console": {"status": "UNKNOWN", "reason": "not_connected"},
        "purchase_attribution": "UNKNOWN",
    }
