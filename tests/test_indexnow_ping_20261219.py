"""IndexNow sender for books.keenpeak.net: what is submitted, when, and that the key never reaches output."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "libra_indexnow_ping", Path(__file__).resolve().parents[1] / "scripts" / "indexnow_ping.py")
ping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ping)

KEY = "0123456789abcdef0123456789abcdef"


def sitemap(*rows):
    urls = "".join(
        f"<url><loc>{loc}</loc>{f'<lastmod>{mod}</lastmod>' if mod else ''}</url>" for loc, mod in rows)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'


def site_file(tmp_path, keys=(KEY,)):
    path = tmp_path / "books.keenpeak.net"
    path.write_text("".join(f"location = /{k}.txt {{ return 200 \"{k}\"; }}\n" for k in keys))
    return path


def test_new_and_re_dated_pages_are_submitted_once(tmp_path, capsys):
    state = tmp_path / "state.json"
    sent = []

    def sender(urls, key):
        sent.append((urls, key))
        return 200

    first = sitemap(("https://books.keenpeak.net/libra/guides/", ""),
                    ("https://books.keenpeak.net/libra/growth/articles/a", "2026-12-19T09:55:23+07:00"),
                    ("https://elsewhere.example/x", ""))
    args = dict(sender=sender, state_path=state, site_file=site_file(tmp_path))
    assert ping.run(False, sitemap=lambda: first, **args) == 0
    assert sent == [(["https://books.keenpeak.net/libra/growth/articles/a",
                      "https://books.keenpeak.net/libra/guides/"], KEY)]
    assert ping.run(False, sitemap=lambda: first, **args) == 0
    assert len(sent) == 1
    second = first.replace("2026-12-19T09:55:23", "2026-12-25T10:00:00")
    assert ping.run(False, sitemap=lambda: second, **args) == 0
    assert sent[1][0] == ["https://books.keenpeak.net/libra/growth/articles/a"]
    assert KEY not in capsys.readouterr().out


def test_refused_submission_keeps_the_old_state_and_fails(tmp_path, capsys):
    state = tmp_path / "state.json"
    page = sitemap(("https://books.keenpeak.net/libra/guides/", ""))
    code = ping.run(False, sitemap=lambda: page, sender=lambda urls, key: "FAILED HTTP 429",
                    state_path=state, site_file=site_file(tmp_path))
    assert code == 1 and not state.exists()
    assert "FAILED HTTP 429" in capsys.readouterr().out


def test_dry_run_sends_nothing_and_writes_nothing(tmp_path, capsys):
    state = tmp_path / "state.json"
    page = sitemap(("https://books.keenpeak.net/libra/guides/", ""))

    def sender(urls, key):
        raise AssertionError("dry run must not submit")

    assert ping.run(True, sitemap=lambda: page, sender=sender, state_path=state, site_file=site_file(tmp_path)) == 0
    assert not state.exists()
    assert "would submit" in capsys.readouterr().out


def test_key_must_be_exactly_one(tmp_path):
    for keys in ((), (KEY, "f" * 32)):
        try:
            ping.key(site_file(tmp_path, keys))
        except SystemExit as stop:
            assert KEY not in str(stop)
        else:
            raise AssertionError("expected refusal")


def test_request_body_names_the_served_key_file(monkeypatch):
    seen = {}

    class Reply:
        status = 202

    def fake_open(request, timeout):
        seen.update(json.loads(request.data), url=request.full_url)
        return Reply()

    monkeypatch.setattr(ping.urllib.request, "urlopen", fake_open)
    assert ping.submit(["https://books.keenpeak.net/libra/guides/"], KEY) == 202
    assert seen["host"] == "books.keenpeak.net"
    assert seen["keyLocation"] == f"https://books.keenpeak.net/{KEY}.txt"
    assert seen["url"] == "https://api.indexnow.org/indexnow"
