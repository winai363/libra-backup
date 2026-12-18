"""Verify promised companion downloads from the final Kindle manuscript."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
import zipfile

import httpx

QR_PROMISE = re.compile(r"\b(?:qr[ -]?(?:linked|codes?)|c[oó]digos?\s+qr|code\s+qr|qr[ -]code)\b", re.I)
DOWNLOAD_PROMISE = re.compile(
    r"\b(?:downloadable|descargables?|t[ée]l[ée]chargeables?|herunterladbar\w*|"
    r"scaricabil\w*|baix[aá]ve\w*|companion (?:website|downloads)|"
    r"download\s+(?:the\s+)?(?:templates?|files?|worksheets?|resources?|assets?))\b",
    re.I,
)
QR_PLACEHOLDER = re.compile(r"\[\s*QR(?:[\s_-]*(?:\d+|CODE))?\s*\]", re.I)
QR_IMAGE = re.compile(r"(?:^|[ /_-])qr(?:[ /_.-]|$)", re.I)
BOOK_PROMISE = re.compile(
    r"\b(?:(?:scan|scanea|scan the|scannez|scansiona)\b.{0,24}\bqr|"
    r"companion website|download the (?:templates?|worksheets?|assets?|files?))\b", re.I,
)


def _book_evidence(epub: Path) -> tuple[str, set[str], dict[str, bytes]]:
    blocks = []
    links = set()
    qr_images = {}
    with zipfile.ZipFile(epub) as archive:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(".//{*}rootfile")
        if rootfile is None:
            raise ValueError("EPUB has no package document")
        package_path = rootfile.attrib["full-path"]
        package = ET.fromstring(archive.read(package_path))
        items = {item.attrib["id"]: item.attrib["href"] for item in package.findall("{*}manifest/{*}item")}
        for ref in package.findall("{*}spine/{*}itemref"):
            href = items[ref.attrib["idref"]]
            page = posixpath.normpath(posixpath.join(posixpath.dirname(package_path), unquote(href)))
            root = ET.fromstring(archive.read(page))
            blocks.append("".join(root.itertext()))
            for element in root.iter():
                tag = element.tag.rsplit("}", 1)[-1]
                if tag == "a" and element.get("href"):
                    links.add(element.attrib["href"])
                if tag != "img":
                    continue
                source = element.get("src", "")
                if not QR_IMAGE.search(element.get("alt", "") + " " + source):
                    continue
                asset = posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(source)))
                if asset not in qr_images:
                    qr_images[asset] = archive.read(asset)
    return "\n".join(blocks), links, qr_images


def _decoded_qr_codes(images: dict[str, bytes]) -> tuple[set[str], list[str]]:
    if not images:
        return set(), []
    try:
        import cv2
        import numpy
    except ImportError:
        return set(), ["OpenCV and NumPy are required to verify promised QR codes."]
    detector = cv2.QRCodeDetector()
    destinations = set()
    errors = []
    for name, data in images.items():
        image = cv2.imdecode(numpy.frombuffer(data, numpy.uint8), cv2.IMREAD_GRAYSCALE)
        destination = detector.detectAndDecode(image)[0] if image is not None else ""
        if destination:
            destinations.add(destination)
        else:
            errors.append(f"QR image could not be scanned in the final EPUB: {name}.")
    return destinations, errors


def _download_errors(downloads: dict[str, str]) -> list[str]:
    errors = []
    with httpx.Client(timeout=12, follow_redirects=False) as client:
        for url, expected_digest in downloads.items():
            try:
                digest = sha256()
                size = 0
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        digest.update(chunk)
                if size == 0 or digest.hexdigest() != expected_digest:
                    raise ValueError("download is empty or differs from the reviewed file")
            except (httpx.HTTPError, ValueError) as error:
                errors.append(f"Reader download failed verification: {url} ({error}).")
    return errors


def reader_resource_errors(
    book_dir: Path, listing: dict, source: str = "", *, check_downloads: bool = False
) -> list[str]:
    copy = "\n".join(str(listing.get(field) or "") for field in
                     ("title", "subtitle", "description", "description_html"))
    placeholders = set(QR_PLACEHOLDER.findall(source))
    manifest = book_dir / "reader-resources.json"
    qr_promised = bool(QR_PROMISE.search(copy))
    promised = qr_promised or bool(DOWNLOAD_PROMISE.search(copy))
    try:
        book, links, qr_images = _book_evidence(book_dir / "ebook.epub")
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as error:
        return [f"Final EPUB could not be inspected for reader resources: {error}."]
    placeholders.update(QR_PLACEHOLDER.findall(book))
    errors = []
    if placeholders:
        errors.append("Unresolved QR placeholders: " + ", ".join(sorted(placeholders)) + ".")
    if not (promised or BOOK_PROMISE.search(book) or qr_images or manifest.exists()):
        return errors
    try:
        downloads = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return errors + ["Promised reader resources require reader-resources.json and verified download URLs."]
    if not isinstance(downloads, dict) or not downloads or any(
        not isinstance(url, str) or not url.startswith("https://")
        or not urlsplit(url).hostname or urlsplit(url).username is not None
        or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
        for url, digest in downloads.items()
    ):
        return errors + ["reader-resources.json must map HTTPS download URLs to SHA-256 digests."]
    for url in downloads.keys() - links:
        errors.append(f"Promised download is not linked in the final EPUB: {url}.")
    decoded, decode_errors = _decoded_qr_codes(qr_images)
    errors.extend(decode_errors)
    if qr_promised and not decoded:
        errors.append("The listing promises QR codes, but no scannable QR image was found in the final EPUB.")
    for url in decoded - downloads.keys():
        errors.append(f"QR code points to a download that was not reviewed: {url}.")
    if not errors and check_downloads:
        errors.extend(_download_errors(downloads))
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book_dir", type=Path, help="Directory containing ebook.epub and listing.json")
    args = parser.parse_args()
    folder = args.book_dir
    listing = json.loads((folder / "listing.json").read_text(encoding="utf-8"))
    source_path = folder / "ebook.md"
    source = source_path.read_text(encoding="utf-8") if source_path.exists() else ""
    errors = reader_resource_errors(folder, listing, source, check_downloads=True)
    if errors:
        print("\n".join(errors))
        raise SystemExit(1)
    print("Reader resource check passed.")
