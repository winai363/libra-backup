"""Brand entity on the public guides (owner 21 Dec 2026: brand mention, citation, ranking)."""
import json

from bs4 import BeautifulSoup

import app as libra_app
import public_brand
from tests.test_search_guides import client, write_listing, write_article  # noqa: F401

SITE = "https://books.keenpeak.net"
HOST = {"host": "books.keenpeak.net", "user-agent": "curl/8 engpeak-sentinel"}


def _books_site():
    path = libra_app.SEARCH_PORTFOLIO_FILE
    config = json.loads(path.read_text())
    config.update(public_site_base=SITE, public_site_campaign="keenpeak-books")
    path.write_text(json.dumps(config))
    campaigns = json.loads(libra_app.GROWTH_CAMPAIGNS_FILE.read_text())
    campaigns["campaigns"].append("keenpeak-books")
    libra_app.GROWTH_CAMPAIGNS_FILE.write_text(json.dumps(campaigns))
    for slug in ("book-a", "held-book"):
        listing = libra_app.KDP_DIR / slug / "listing.json"
        data = json.loads(listing.read_text())
        data["author"] = "WK Bui"
        listing.write_text(json.dumps(data))


def _graphs(html):
    soup = BeautifulSoup(html, "html.parser")
    blocks = [json.loads(s.string) for s in soup.select('script[type="application/ld+json"]')]
    assert blocks, "no JSON-LD"
    nodes = []
    for block in blocks:
        assert block["@context"] == "https://schema.org"
        nodes.extend(block.get("@graph", [block]))
    return soup, nodes


def _by_type(nodes, kind):
    return [n for n in nodes if n.get("@type") == kind]


def test_index_has_brand_graph_and_about_block(client):
    _books_site()
    response = client.get("/guides/", headers=HOST)
    assert response.status_code == 200
    soup, nodes = _graphs(response.text)
    ids = public_brand.ids(SITE)
    org = _by_type(nodes, "Organization")[0]
    assert org["@id"] == ids["org"] and org["name"] == "Libra" and org["url"] == ids["guides"]
    assert org["knowsAbout"] == ["Rutinas prácticas"]
    assert _by_type(nodes, "Person")[0]["@id"] == ids["person"]
    assert _by_type(nodes, "WebSite")[0]["publisher"] == {"@id": ids["org"]}
    book = _by_type(nodes, "Book")[0]
    assert book["author"] == {"@id": ids["person"]}
    assert book["identifier"]["value"] == "B0TESTASIN1"
    assert "sameAs" not in org and "logo" not in org  # nothing unverified
    about = soup.select_one("section#acerca")
    assert about is not None
    assert public_brand.DEFINITION["es"] in about.get_text()
    link = about.select_one(".about-books a")
    assert link["href"].startswith("/libra/growth/out/")
    assert "sponsored" in link["rel"]


def test_held_books_never_reach_brand_graph_or_llms(client):
    _books_site()
    for path in ("/guides/", "/guides/rutinas-tdah-adultos", "/llms.txt"):
        text = client.get(path, headers=HOST).text
        assert "Guía visual para smartphone" not in text
        assert "held-book" not in text


def test_topic_page_book_and_breadcrumbs(client):
    _books_site()
    response = client.get("/guides/rutinas-tdah-adultos", headers=HOST)
    _, nodes = _graphs(response.text)
    book = _by_type(nodes, "Book")[0]
    assert book["@id"] == public_brand.book_id(SITE, "book-a")
    assert book["url"] == "https://www.amazon.com/dp/B0TESTASIN1"
    page = _by_type(nodes, "CollectionPage")[0]
    assert page["about"] == {"@id": book["@id"]}
    crumbs = _by_type(nodes, "BreadcrumbList")[0]["itemListElement"]
    assert crumbs[-1]["item"] == SITE + "/libra/guides/rutinas-tdah-adultos"


def test_article_author_publisher_are_the_brand(client):
    _books_site()
    response = client.get("/growth/articles/a1", headers=HOST)
    soup, nodes = _graphs(response.text)
    ids = public_brand.ids(SITE)
    article = _by_type(nodes, "Article")[0]
    assert article["author"] == {"@id": ids["org"]} == article["publisher"]
    assert article["about"] == {"@id": public_brand.book_id(SITE, "book-a")}
    every_id = {n.get("@id") for n in nodes}
    assert {ids["org"], ids["person"], ids["site"], article["about"]["@id"]} <= every_id
    assert soup.select_one('.editorial a[href="/libra/guides/#acerca"]')


def test_book_with_other_author_never_gets_wk_bui_id():
    node = public_brand.book(SITE, "x", {"asin": "B0X", "title": "T", "author": "Otra Persona"},
                             language="es", cover_url="c")
    assert node["author"] == {"@type": "Person", "name": "Otra Persona"}
    assert "offers" not in node


def test_llms_txt(client):
    _books_site()
    response = client.get("/llms.txt", headers=HOST)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    text = response.text
    assert text.startswith("# Libra Guides\n")
    assert public_brand.DEFINITION["es"] in text
    assert "https://www.amazon.com/dp/B0TESTASIN1" in text
    assert SITE + "/libra/growth/articles/a1" in text
    assert "## Cómo citar" in text
