#!/usr/bin/env python3
"""Tell Bing and the other IndexNow engines which books.keenpeak.net pages are new or changed.

The URL list is the site's own sitemap, read from the local app (the sitemap route records no visit; no
public page is fetched). A URL is submitted the first time it is listed and again whenever its <lastmod>
changes. The key is the one nginx already serves at https://books.keenpeak.net/<key>.txt; it is read from
the nginx site file and never printed. State: data/indexnow_state.json (outside git). No AI, no money; a
failed submission keeps the old state, so the next run retries.

    python3 scripts/indexnow_ping.py           # submit new/changed URLs
    python3 scripts/indexnow_ping.py --dry     # print what would be submitted
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HOST = "books.keenpeak.net"
ORIGIN = f"https://{HOST}/"
SITEMAP = "http://127.0.0.1:8200/sitemap.xml"
NGINX_SITE = Path("/etc/nginx/sites-enabled/books.keenpeak.net")
STATE = Path(__file__).resolve().parents[1] / "data" / "indexnow_state.json"
ENDPOINT = "https://api.indexnow.org/indexnow"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
UNDATED = "listed"


def key(site_file: Path = NGINX_SITE) -> str:
    keys = set(re.findall(r"location = /([0-9a-f]{32})\.txt", site_file.read_text()))
    if len(keys) != 1:
        raise SystemExit(f"expected one IndexNow key location in {site_file.name}, found {len(keys)}")
    return keys.pop()


def read_sitemap() -> str:
    request = urllib.request.Request(SITEMAP, headers={"Host": HOST, "User-Agent": "engpeak-sentinel"})
    return urllib.request.urlopen(request, timeout=20).read().decode("utf-8")


def current(xml: str) -> dict[str, str]:
    """URL -> its <lastmod>, or UNDATED when the sitemap gives none. Only this site's URLs."""
    pages = {}
    for node in ET.fromstring(xml).iter(f"{NS}url"):
        url = (node.findtext(f"{NS}loc") or "").strip()
        if url.startswith(ORIGIN):
            pages[url] = (node.findtext(f"{NS}lastmod") or "").strip() or UNDATED
    return pages


def changed(now: dict[str, str], state: dict[str, str]) -> list[str]:
    return sorted(url for url, stamp in now.items() if state.get(url) != stamp)


def submit(urls: list[str], k: str) -> int | str:
    body = json.dumps({"host": HOST, "key": k, "keyLocation": f"{ORIGIN}{k}.txt", "urlList": urls}).encode()
    request = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        return urllib.request.urlopen(request, timeout=30).status
    except urllib.error.HTTPError as error:
        return f"FAILED HTTP {error.code}"
    except (urllib.error.URLError, OSError) as error:
        return f"FAILED {type(error).__name__}"


def run(dry: bool, *, sitemap=read_sitemap, sender=submit, state_path: Path = STATE, site_file: Path = NGINX_SITE) -> int:
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    now = current(sitemap())
    urls = changed(now, state)
    if not urls:
        print("indexnow: nothing changed")
        return 0
    if dry:
        print("indexnow would submit:", *urls, sep="\n  ")
        return 0
    status = sender(urls, key(site_file))
    print(f"indexnow: {HOST} {status} · {len(urls)} urls")
    if status not in (200, 202):
        return 1
    state.update({url: now[url] for url in urls})
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=1, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    return run(parser.parse_args().dry)


if __name__ == "__main__":
    raise SystemExit(main())
