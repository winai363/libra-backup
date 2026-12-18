"""Tests for quality_gate.py — deterministic checks only, no API calls."""
import json
import sys
import tempfile
import zipfile
import pytest
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))
from quality_gate import validate_book, GateReport, MIN_WORDS, MIN_FICTION_WORDS, kindle_unsuitable

KDP_DIR = Path("/root/kdp")


@pytest.fixture(autouse=True)
def _stub_epubcheck(monkeypatch):
    """The synthetic fixture EPUB is not a fully conforming package. These
    tests exercise validate_book's deterministic logic (word count, sections,
    references, URLs, cover), not the epubcheck integration — so stub it clean.
    Real books are still epubchecked by the production pipeline."""
    monkeypatch.setattr(
        "quality_gate._epubcheck",
        lambda book_dir: {"fatals": 0, "errors": 0, "warnings": 0},
    )


def _make_book(tmp_path, words=12000, sections=15, refs=10, fiction=False):
    """Create a minimal valid book for testing."""
    book_dir = tmp_path / "test-book"
    book_dir.mkdir()

    # Build manuscript
    body = ""
    for i in range(1, sections + 1):
        body += f"\n## Section {i}: Content Here\n\n"
        body += ("This is test content. " * 20) + "\n\n"

    # Pad to word count
    while len(body.split()) < words:
        body += "Additional content for padding purposes. " * 50 + "\n\n"

    # Add references
    refs_text = "\n## References\n\n"
    for i in range(1, refs + 1):
        refs_text += f"[{i}] Author (2025). *Title*. Publisher. https://example.com/ref{i}\n"

    (book_dir / "ebook.md").write_text(body + refs_text)

    # listing.json
    listing = {
        "title": "Test Book",
        "subtitle": "Test Subtitle",
        "language": "English",
        "keywords": ["keyword one", "keyword two", "keyword three",
                     "keyword four", "keyword five", "keyword six", "keyword seven"],
        "categories": ["Computers > AI", "Business > Technology"],
        "description": "x" * 150,
        "status": "uploaded",
    }
    (book_dir / "listing.json").write_text(json.dumps(listing))

    # metadata.yaml
    (book_dir / "metadata.yaml").write_text(
        f'---\ntitle: "Test Book"\nauthor: "Author"\nlang: en\ndate: "2025"\n---\n'
    )

    # Cover: valid 1600x2560 RGB JPEG required by quality_gate
    img = Image.new("RGB", (1600, 2560), color="white")
    img.save(str(book_dir / "cover.jpg"))

    # This package contains a real spine document for the resource check.
    with zipfile.ZipFile(book_dir / "ebook.epub", "w") as archive:
        archive.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        archive.writestr("book.opf", '<package><manifest><item id="pr" href="chapter.xhtml"/></manifest><spine><itemref idref="pr"/></spine></package>')
        archive.writestr("chapter.xhtml", "<html><body><p>" + "Test content. " * 500 + "</p></body></html>")

    # Research files
    (book_dir / "market-research.md").write_text("# Market Research\n\nTest market research content.")
    (book_dir / "content-research.md").write_text("# Content Research\n\nTest content research.")

    return book_dir, "test-book"


def test_pass_nonfiction(tmp_path, monkeypatch):
    """A valid non-fiction book should pass all deterministic checks."""
    book_dir, slug = _make_book(tmp_path, words=13000, sections=15, refs=10)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    # Disable URL check (no network in tests)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert report.passed, f"Expected PASS, got errors: {report.errors}"


def test_fail_too_short(tmp_path, monkeypatch):
    """A book with < MIN_WORDS should fail."""
    book_dir, slug = _make_book(tmp_path, words=5000, sections=15, refs=10)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed
    assert any("too short" in e.lower() for e in report.errors), f"Expected word-count error, got: {report.errors}"


def test_fail_too_few_sections(tmp_path, monkeypatch):
    """A book with < 12 sections should fail."""
    book_dir, slug = _make_book(tmp_path, words=12000, sections=5, refs=10)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed
    assert any("section" in e.lower() for e in report.errors), f"Expected section error, got: {report.errors}"


def test_fail_keyword_too_long(tmp_path, monkeypatch):
    """A keyword > 50 chars should fail."""
    book_dir, slug = _make_book(tmp_path, words=12000, sections=15, refs=10)
    listing = json.loads((book_dir / "listing.json").read_text())
    listing["keywords"][0] = "a" * 51
    (book_dir / "listing.json").write_text(json.dumps(listing))
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed
    assert any("keyword" in e.lower() for e in report.errors)


def test_fail_too_few_keywords(tmp_path, monkeypatch):
    """Fewer than 5 keywords should fail."""
    book_dir, slug = _make_book(tmp_path, words=12000, sections=15, refs=10)
    listing = json.loads((book_dir / "listing.json").read_text())
    listing["keywords"] = listing["keywords"][:4]
    (book_dir / "listing.json").write_text(json.dumps(listing))
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed


def test_kindle_unsuitable_flags_puzzle_books():
    """Puzzle/coloring/journal/pattern/activity books are not Kindle-suitable."""
    # The real book Amazon rejected (French senior puzzle/activity book).
    assert kindle_unsuitable({
        "title": "Carnet d'Activités Cérébrales Grand Format pour Seniors : Jeux de Mots, Sudoku et Mémorisation",
        "subtitle": "Stimulez votre cerveau chaque jour",
        "keywords": ["cahier de jeux pour seniors", "sudoku grand format facile"],
    })
    # A spread of unsuitable formats across languages.
    for listing in [
        {"title": "Easy Sudoku for Adults"},
        {"title": "Large Print Crossword Puzzle Book"},
        {"title": "Word Search for Seniors"},
        {"title": "Adult Coloring Book", "subtitle": "stress relief"},
        {"title": "Kreuzworträtsel für Senioren"},
        {"title": "Sopa de Letras para Adultos"},
        {"title": "Blank Lined Journal", "subtitle": "120 pages"},
        {"title": "Knitting Pattern Book"},
    ]:
        assert kindle_unsuitable(listing), f"should flag: {listing}"


def test_kindle_unsuitable_allows_real_text_books():
    """Text-based workbooks/guides/journaling guides must NOT be flagged."""
    for listing in [
        {"title": "AI Augmented Productivity Toolkit", "subtitle": "a workbook for professionals"},
        {"title": "Anxiety Workbook for New Moms", "subtitle": "a guided self-help workbook"},
        {"title": "Personal Finance for Beginners",
         "description": "Navigate the maze of taxes and solve the puzzles of money."},
        {"title": "How to Start Journaling", "subtitle": "a beginner's guide to journal writing"},
    ]:
        assert kindle_unsuitable(listing) is None, f"should NOT flag: {listing}"


def test_gate_blocks_puzzle_book(tmp_path, monkeypatch):
    """validate_book must hard-fail a puzzle/activity book (Amazon rejects these)."""
    book_dir, slug = _make_book(tmp_path, words=13000, sections=15, refs=10)
    listing = json.loads((book_dir / "listing.json").read_text())
    listing["title"] = "Sudoku and Word Search Activity Book for Seniors"
    (book_dir / "listing.json").write_text(json.dumps(listing))
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed
    assert any("kindle format" in e.lower() for e in report.errors), report.errors


def test_fiction_threshold(tmp_path, monkeypatch):
    """Fiction books shorter than MIN_FICTION_WORDS should fail the gate."""
    book_dir, slug = _make_book(tmp_path, words=MIN_FICTION_WORDS - 1000, sections=10, refs=10, fiction=True)
    listing = json.loads((book_dir / "listing.json").read_text())
    listing["categories"] = ["Fiction > Romance", "Fiction > Historical"]
    (book_dir / "listing.json").write_text(json.dumps(listing))
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    report = validate_book(slug)
    assert not report.passed
    assert any("too short" in e.lower() for e in report.errors)


def test_all_ready_books_pass_quality_gate(monkeypatch):
    """All books with status=ready must pass the deterministic quality gate."""
    # Disable URL check for speed
    monkeypatch.setattr("quality_gate._unreachable_urls", lambda urls: [])
    failures = []
    for d in KDP_DIR.iterdir():
        if not d.is_dir():
            continue
        listing_path = d / "listing.json"
        if not listing_path.exists():
            continue
        listing = json.loads(listing_path.read_text())
        if listing.get("status") != "ready":
            continue
        report = validate_book(d.name)
        if not report.passed:
            failures.append(f"{d.name}: {report.errors[:2]}")
    assert not failures, f"Ready books failing quality gate:\n" + "\n".join(failures)


def test_url_network_error_is_warning(tmp_path, monkeypatch):
    """A transient connection failure must not block an otherwise valid book."""
    book_dir, slug = _make_book(tmp_path, words=13000, sections=15, refs=10)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr(
        "quality_gate._check_urls",
        lambda urls: ([], ["https://example.com/ref1 (ConnectTimeout)"]),
    )

    report = validate_book(slug, check_urls=True)

    assert report.passed
    assert any("temporary network errors" in warning for warning in report.warnings)


def test_real_http_error_blocks_book(tmp_path, monkeypatch):
    """A confirmed HTTP error must still fail the gate."""
    book_dir, slug = _make_book(tmp_path, words=13000, sections=15, refs=10)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    monkeypatch.setattr(
        "quality_gate._check_urls",
        lambda urls: (["https://example.com/ref1 (404)"], []),
    )

    report = validate_book(slug, check_urls=True)

    assert not report.passed
    assert any("Unreachable reference URLs" in error for error in report.errors)


def test_reader_resource_check_rejects_placeholder_in_final_epub(tmp_path, monkeypatch):
    book_dir, slug = _make_book(tmp_path)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    with zipfile.ZipFile(book_dir / "ebook.epub", "w") as archive:
        archive.writestr("updated.xhtml", "<html><body><p>Scan [QR7].</p></body></html>" + " " * 6000)
        archive.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="updated.opf"/></rootfiles></container>',
        )
        archive.writestr(
            "updated.opf",
            '<package><manifest><item id="p" href="updated.xhtml"/></manifest>'
            '<spine><itemref idref="p"/></spine></package>',
        )
    assert any("Unresolved QR placeholders: [QR7]" in error for error in validate_book(slug).errors)


def test_download_promise_must_have_a_link_in_the_epub(tmp_path, monkeypatch):
    book_dir, slug = _make_book(tmp_path)
    monkeypatch.setattr("quality_gate.KDP_DIR", tmp_path)
    path = book_dir / "listing.json"
    listing = json.loads(path.read_text())
    listing["title"] += " with Downloadable Templates"
    path.write_text(json.dumps(listing))
    url = "https://example.com/templates.zip"
    (book_dir / "reader-resources.json").write_text(json.dumps({url: "a" * 64}))
    assert any(f"Promised download is not linked in the final EPUB: {url}" in error for error in validate_book(slug).errors)
