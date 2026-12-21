"""Brand entity for the public Libra guides (books.keenpeak.net).

Owner request 21 Dec 2026: give search engines and AI answer engines one
consistent description of who publishes the guides, so the brand can be
mentioned, cited and ranked as the same entity on every page.

The facts here are deliberately few and checkable:
- the guides are published under the name "Libra" ("Libra Guides" as a site);
- the books they point to are on Amazon under the author name in each book's
  own listing.json (today "WK Bui" for every approved book).
Nothing is invented: no logo, no founding date, no social profile and no author
page URL until one is verified. A book whose listing names another author gets
that name inline, never the WK Bui @id.

Pure functions only; app.py passes in the data it already reads.
"""
from __future__ import annotations

import json

BRAND_NAME = "Libra"
SITE_NAME = "Libra Guides"
AUTHOR_NAME = "WK Bui"

DEFINITION = {
    "es": "Libra publica guías prácticas en español basadas en los libros de WK Bui disponibles en Amazon.",
    "en": "Libra publishes practical guides based on the books by WK Bui available on Amazon.",
}

INDEPENDENCE = {
    "es": (
        "Libra es independiente: no está afiliada a ninguna agencia del gobierno ni a los "
        "organismos que se citan en las guías. El contenido es educativo y no sustituye "
        "asesoramiento profesional, médico ni legal."
    ),
    "en": (
        "Libra is independent: it is not affiliated with any government agency or with the "
        "bodies the guides cite. The material is educational and does not replace "
        "professional, medical or legal advice."
    ),
}


def guides_url(site_base: str) -> str:
    return f"{site_base.rstrip('/')}/libra/guides/"


def ids(site_base: str) -> dict[str, str]:
    root = guides_url(site_base)
    return {
        "guides": root,
        "org": f"{root}#org",
        "person": f"{root}#wk-bui",
        "site": f"{root}#site",
    }


def book_id(site_base: str, slug: str) -> str:
    return f"{guides_url(site_base)}#book-{slug}"


def _ui(language: str) -> str:
    return "es" if language == "es" else "en"


def organization(site_base: str, topics: list[dict]) -> dict:
    ref = ids(site_base)
    knows = sorted({t["title"] for t in topics if isinstance(t.get("title"), str) and t["title"]})
    node = {
        "@type": "Organization",
        "@id": ref["org"],
        "name": BRAND_NAME,
        "alternateName": SITE_NAME,
        "url": ref["guides"],
        "description": DEFINITION["es"],
    }
    if knows:
        node["knowsAbout"] = knows
    return node


def person(site_base: str) -> dict:
    return {
        "@type": "Person",
        "@id": ids(site_base)["person"],
        "name": AUTHOR_NAME,
        "description": "Autor de los libros que acompañan las guías de Libra, publicados en Amazon.",
    }


def website(site_base: str) -> dict:
    ref = ids(site_base)
    return {
        "@type": "WebSite",
        "@id": ref["site"],
        "name": SITE_NAME,
        "alternateName": BRAND_NAME,
        "url": ref["guides"],
        "inLanguage": "es",
        "publisher": {"@id": ref["org"]},
    }


def book_author(site_base: str, listing: dict) -> dict | None:
    name = listing.get("author")
    if not isinstance(name, str) or not name.strip():
        return None
    if name.strip() == AUTHOR_NAME:
        return {"@id": ids(site_base)["person"]}
    return {"@type": "Person", "name": name.strip()}


def book(site_base: str, slug: str, listing: dict, *, language: str, cover_url: str,
         offer: dict | None = None) -> dict:
    """Schema.org Book for one live Amazon ebook. `offer` comes from the last
    bookshelf scrape; without a price there is no Offer node."""
    asin = listing["asin"]
    amazon = f"https://www.amazon.com/dp/{asin}"
    node = {
        "@type": "Book",
        "@id": book_id(site_base, slug),
        "name": listing.get("title") or slug,
        "inLanguage": language,
        "bookFormat": "https://schema.org/EBook",
        "url": amazon,
        "identifier": {"@type": "PropertyValue", "propertyID": "ASIN", "value": asin},
        "image": cover_url,
    }
    author = book_author(site_base, listing)
    if author:
        node["author"] = author
    if offer and offer.get("price"):
        node["offers"] = {
            "@type": "Offer",
            "price": f"{offer['price']:.2f}",
            "priceCurrency": offer.get("currency") or "USD",
            "url": amazon,
            "availability": "https://schema.org/InStock",
        }
    return node


def breadcrumbs(items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(items, start=1)
        ],
    }


def dump(graph: list[dict]) -> str:
    """JSON-LD text safe to place inside <script>."""
    return json.dumps(
        {"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=2,
    ).replace("<", "\\u003c")


def llms_txt(site_base: str, topics: list[dict], books: list[dict], editorial_text: str) -> str:
    """llms.txt (llmstxt.org format) for books.keenpeak.net.

    `books` rows: {"title", "asin", "format_line", "guide_url"} for live books only.
    """
    ref = ids(site_base)
    base = site_base.rstrip("/")
    lines = [
        f"# {SITE_NAME}",
        "",
        f"> {DEFINITION['es']} Las guías están en {ref['guides']}",
        "",
        "## Datos de la marca",
        "",
        f"- Nombre: {BRAND_NAME} (sitio: {SITE_NAME})",
        f"- Autor de los libros: {AUTHOR_NAME}",
        f"- Sitio: {ref['guides']}",
        f"- Acerca de Libra: {ref['guides']}#acerca",
        f"- Cómo se preparan las guías: {editorial_text}",
        f"- Aviso: {INDEPENDENCE['es']}",
        "",
        "## Libros",
        "",
    ]
    for row in books:
        detail = " · ".join(part for part in (row.get("format_line"), f"ASIN {row['asin']}") if part)
        lines.append(f"- [{row['title']}](https://www.amazon.com/dp/{row['asin']}): {detail} · guía: {row['guide_url']}")
    lines += ["", "## Guías", ""]
    for topic in topics:
        entry = f"- [{topic.get('title', topic['topic'])}]({base}/libra/guides/{topic['topic']})"
        lines.append(f"{entry}: {topic['description']}" if topic.get("description") else entry)
        for article in topic.get("articles", []):
            title = article.get("title", article["id"])
            desc = article.get("description", "")
            entry = f"  - [{title}]({base}/libra/growth/articles/{article['id']})"
            lines.append(f"{entry}: {desc}" if desc else entry)
    lines += [
        "",
        "## Cómo citar",
        "",
        f'{SITE_NAME} ({BRAND_NAME}), "<título del artículo>", books.keenpeak.net, <URL del artículo>.',
        "",
    ]
    return "\n".join(lines)
