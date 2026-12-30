#!/usr/bin/env python3
"""Read-only competitor read of Amazon Kindle search results (logged out, public pages).

    python3 scripts/probe_amazon_competitors.py OUT.json "es|tdah mujeres adultas" "com.mx|tdah en mujeres" ...
    A query ending in "|print" searches printed books instead of Kindle.
Collects the first result page per query (title, ASIN, price, rating, rating count, sponsored flag) and, for the
top organic ASINs, the Best Sellers Rank line and publication date from the product page. Never signs in.
"""
import json, re, sys, time, datetime as dt, urllib.parse
from playwright.sync_api import sync_playwright

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
CARDS = """() => [...document.querySelectorAll('div[data-component-type="s-search-result"]')].map(c => ({
  asin: c.dataset.asin, title: (c.querySelector('h2')||{}).innerText || '',
  sponsored: !!c.querySelector('.puis-sponsored-label-text, [aria-label*="atrocinado"], [aria-label*="ponsored"]'),
  price: (c.querySelector('.a-price .a-offscreen')||{}).innerText || '',
  rating: (c.querySelector('i.a-icon-star-small span, i.a-icon-star-mini span, .a-icon-alt')||{}).innerText || '',
  ratings: (c.querySelector('a[href*="customerReviews"] span, span.s-underline-text')||{}).innerText || '',
  text: c.innerText.slice(0, 400)}))"""


def main():
    out_path, queries = sys.argv[1], sys.argv[2:]
    result = {"generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "queries": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for spec in queries:
            tld, q = spec.split("|", 1)
            index = "digital-text"
            if q.endswith("|print"):
                q, index = q[:-len("|print")], "stripbooks"
            lang = "es-ES" if tld == "es" else "es-MX" if tld == "com.mx" else "es-US"
            ctx = browser.new_context(user_agent=UA, locale=lang, viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            url = f"https://www.amazon.{tld}/s?k={urllib.parse.quote_plus(q)}&i={index}"
            row = {"marketplace": tld, "query": q, "index": index, "url": url}
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(2500)
                cards = page.evaluate(CARDS)
                row["blocked"] = not cards and bool(re.search("captcha|robot", page.content(), re.I))
                m = re.search(r"(?:de |of )(?:más de |over )?([\d.,]+) resultados|([\d.,]+) results", page.inner_text("body")[:3000])
                row["result_count_text"] = m.group(0) if m else None
                row["cards"] = cards[:24]
                organic = [c for c in cards if not c["sponsored"] and c["asin"]][:6]
                for c in organic:
                    try:
                        page.goto(f"https://www.amazon.{tld}/dp/{c['asin']}", wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(1500)
                        body = page.inner_text("body")
                        rank = re.search(r"(Clasificación en los más vendidos de Amazon|Best Sellers Rank|Clasificación en los más vendidos)[^\n]*\n?[^\n]*", body)
                        pub = re.search(r"(Fecha de publicación|Publication date)[^\n]*\n?[^\n]*", body)
                        pages = re.search(r"(Longitud de impresión|Print length)[^\n]*\n?[^\n]*", body)
                        c["rank"] = rank.group(0)[:200] if rank else None
                        c["published"] = pub.group(0)[:80] if pub else None
                        c["length"] = pages.group(0)[:80] if pages else None
                    except Exception as exc:
                        c["detail_error"] = exc.__class__.__name__
                    time.sleep(1.5)
                row["top_organic"] = organic
            except Exception as exc:
                row["error"] = f"{exc.__class__.__name__}: {str(exc)[:120]}"
            result["queries"].append(row)
            ctx.close()
            time.sleep(2)
        browser.close()
    json.dump(result, open(out_path, "w"), ensure_ascii=False, indent=1)
    for r in result["queries"]:
        print("==", r["marketplace"], r["query"], r.get("result_count_text"), "blocked" if r.get("blocked") else "", r.get("error", ""))
        for c in r.get("cards", [])[:14]:
            print(("  [AD] " if c["sponsored"] else "  ") + f"{c['asin']} | {c['title'][:80]!r} | {c['price']} | {c['rating'][:12]} | {c['ratings'][:10]}")
        for c in r.get("top_organic", []):
            print("   >", c["asin"], "|", (c.get("rank") or "").replace("\n", " ")[:150], "|", (c.get("published") or "").replace("\n", " "), "|", (c.get("length") or "").replace("\n", " "))


if __name__ == "__main__":
    main()
