"""Guide topic pages: optional book-based sections, FAQ data and a visible date (27 Dec 2026)."""
import json
import re

from fastapi.testclient import TestClient

import app as libra_app

client = TestClient(libra_app.app)
TOPIC = "/guides/acuarela-principiantes"


def _page():
    response = client.get(TOPIC, headers={"user-agent": "engpeak-sentinel"})
    assert response.status_code == 200
    return response.text


def _graph(html):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]


def test_watercolor_page_shows_sections_faq_and_date():
    html = _page()
    assert '<section class="article-body topic-extra">' in html
    assert "Qué necesitas para empezar a pintar con acuarela" in html
    assert 'id="faq"' in html
    assert re.search(r'<p class="updated"><time datetime="\d{4}-\d\d-\d\d">Actualizado el \d+ de \w+ de \d{4}</time>', html)


def test_faq_data_matches_the_visible_questions():
    html = _page()
    faq = next(node for node in _graph(html) if node["@type"] == "FAQPage")
    assert len(faq["mainEntity"]) >= 3
    for question in faq["mainEntity"]:
        assert f"<h3>{question['name']}</h3>" in html
        assert question["acceptedAnswer"]["text"] in html


def test_visible_date_equals_date_modified():
    html = _page()
    page = next(node for node in _graph(html) if node["@type"] == "CollectionPage")
    shown = re.search(r'<time datetime="([\d-]+)"', html).group(1)
    assert page["dateModified"].startswith(shown)


def test_topic_without_extra_text_has_no_empty_section_or_faq_data():
    html = client.get("/guides/entregas-de-trabajo", headers={"user-agent": "engpeak-sentinel"}).text
    assert "topic-extra" not in html
    assert all(node["@type"] != "FAQPage" for node in _graph(html))


def test_extra_text_is_escaped():
    out = libra_app._topic_extra_sections({"guide_sections": [{"heading": "<b>x</b>", "items": ["a & b"]}]})
    assert "<b>x</b>" not in out and "a &amp; b" in out
