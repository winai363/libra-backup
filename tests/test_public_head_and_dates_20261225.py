"""Public guide pages answer HEAD, and every sitemap entry and Article carries a date.

Found 25 Dec 2026: HEAD on every public page returned 405 (link checkers, uptime
probes and some crawlers send HEAD first), and 20 of 25 sitemap entries had no
lastmod because only edited articles carried a date.
"""
import json
import re
import sqlite3

from bs4 import BeautifulSoup

import app as libra_app
from test_search_guides import READER_UA, client  # noqa: F401  (fixture)

BOOKS = {"host": "books.keenpeak.net", "user-agent": READER_UA}
PUBLIC = ["/guides/", "/guides/rutinas-tdah-adultos", "/growth/articles/a1", "/sitemap.xml", "/llms.txt"]


def views(ledger):
    if not ledger.exists():
        return 0
    with sqlite3.connect(ledger) as connection:
        return connection.execute("SELECT COUNT(*) FROM hub_events").fetchone()[0]


def test_head_on_public_pages_is_200_with_no_body_and_no_view(client):
    for path in PUBLIC:
        got = client.get(path, headers=BOOKS)
        before = views(libra_app.PROFIT_LEDGER_FILE)
        head = client.head(path, headers=BOOKS)
        assert head.status_code == 200, path
        assert head.content == b""
        assert head.headers["content-type"] == got.headers["content-type"]
        assert views(libra_app.PROFIT_LEDGER_FILE) == before, path


def test_head_never_reaches_click_or_download_routes(client):
    assert client.head("/growth/out/not-a-token", headers=BOOKS).status_code == 405
    assert client.head("/growth/articles/a1?download=1", headers=BOOKS).status_code == 405
    assert client.head("/api/books", headers=BOOKS).status_code in (401, 403, 404, 405)


def test_head_of_missing_page_stays_404(client):
    assert client.head("/guides/no-such-topic", headers=BOOKS).status_code == 404


def test_every_sitemap_entry_has_lastmod(client):
    sitemap = client.get("/sitemap.xml", headers=BOOKS).text
    entries = re.findall(r"<url>(.*?)</url>", sitemap)
    assert entries
    for entry in entries:
        assert "<lastmod>" in entry, entry


def test_article_without_an_edit_reports_its_publication_date_as_modified(client):
    article = json.loads((libra_app.GROWTH_ARTICLES_DIR / "a2.json").read_text())
    assert "updated_at" not in article
    page = client.get("/growth/articles/a2", headers=BOOKS)
    soup = BeautifulSoup(page.text, "html.parser")
    graph = json.loads(soup.select_one('script[type="application/ld+json"]').string)["@graph"]
    node = next(n for n in graph if n["@type"] == "Article")
    assert node["dateModified"] == node["datePublished"] == article["published_at"]
    assert soup.select_one('meta[name="twitter:card"]')["content"] == "summary"


def test_guide_pages_carry_the_newest_article_date(client):
    for path in ("/guides/", "/guides/rutinas-tdah-adultos"):
        soup = BeautifulSoup(client.get(path, headers=BOOKS).text, "html.parser")
        graph = json.loads(soup.select_one('script[type="application/ld+json"]').string)["@graph"]
        page = next(n for n in graph if n["@type"] == "CollectionPage")
        assert page["dateModified"].startswith("2026-09-12"), path
