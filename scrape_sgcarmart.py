import json
import re
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scrapling.fetchers import FetcherSession, StealthySession

SEARCH_FEEDS = [
    {
        "segment": "SUV",
        "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=suv&sort_by=price&order=desc&limit=15&page={page}",
    },
    {
        "segment": "Sports/GT",
        "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=sports&sort_by=price&order=desc&limit=15&page={page}",
    },
]

MAX_PAGES = 18
BASE_URL = "https://www.sgcarmart.com"
SKIP_TEXT = {"view details", "specs", "reviews", "compare", "more info", "promos", "pricelist"}


def parse_price(text):
    """Extracts vehicle prices (>= $80k, ignoring /mth or /yr figures) and w/o COE flag."""
    without_coe = "w/o coe" in text.lower() or "bef. coe" in text.lower()
    # Ignore monthly installments and annual depreciation like $2,098 /mth or $24,100 /yr
    cleaned = re.sub(r"\$[\d,]+\s*/\s*(?:mth|yr|month|year)", "", text, flags=re.IGNORECASE)
    nums = [
        int(n.replace(",", ""))
        for n in re.findall(r"\$([\d,]+)", cleaned)
        if int(n.replace(",", "")) >= 80000
    ]
    if not nums:
        return None, None, without_coe
    return min(nums), max(nums), without_coe


def extract_from_html(html, segment):
    """Walks upward from each new-car model link until the enclosing card with a $ price is found."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else "(no title)"
    found = []
    seen = set()

    links = soup.select('a[href*="/new-cars/info/"], a[href*="new_cars/newcars_overview"]')
    for a in links:
        name = " ".join(a.get_text(" ", strip=True).split())
        if (
            not name
            or len(name) < 3
            or name.lower() in SKIP_TEXT
            or re.match(r"^\(\d{4}-\d{4}\)", name)
            or name in seen
        ):
            continue

        # Walk up to 6 parent containers to locate the card holding the price
        node = a.parent
        card_text = ""
        for _ in range(6):
            if node is None:
                break
            txt = " ".join(node.get_text(" ", strip=True).split())
            if "$" in txt and len(txt) < 1500:
                card_text = txt
                break
            node = node.parent

        if not card_text:
            continue

        min_p, max_p, wo_coe = parse_price(card_text)
        if min_p:
            seen.add(name)
            found.append({
                "model": name,
                "segment": segment,
                "price_min": min_p,
                "price_max": max_p,
                "incl_coe": not wo_coe,
                "url": urljoin(BASE_URL, a.get("href", "")),
            })

    return found, title, len(links)


def decode_body(resp):
    raw = getattr(resp, "body", b"")
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="ignore")
    return str(raw or "")


def fetch_segment(fetch_fn, feed, results, diagnostics, mode_label):
    segment = feed["segment"]
    for page_num in range(1, MAX_PAGES + 1):
        url = feed["url_template"].format(page=page_num)
        print(f"[{mode_label}][{segment}] Page {page_num}: {url}")
        try:
            resp = fetch_fn(url)
            status = getattr(resp, "status", None)
            html = decode_body(resp)
            items, title, link_count = extract_from_html(html, segment)
            print(
                f"  -> HTTP {status} | Title: {title!r} | Links: {link_count} | Cars parsed: {len(items)}"
            )

            if page_num == 1:
                diagnostics.append({
                    "mode": mode_label,
                    "segment": segment,
                    "status": status,
                    "title": title,
                    "raw_links": link_count,
                    "parsed": len(items),
                })

            new_count = 0
            for item in items:
                if item["model"] not in results:
                    new_count += 1
                results[item["model"]] = item

            if new_count == 0:
                break

            time.sleep(1.5)
        except Exception as e:
            print(f"  -> Error on page {page_num}: {e}")
            diagnostics.append({"mode": mode_label, "segment": segment, "error": str(e)})
            break


def scrape():
    results = {}
    diagnostics = []
    sgt = timezone(timedelta(hours=8))

    # Pass 1: Fast HTTP with Chrome TLS impersonation
    with FetcherSession(impersonate="chrome") as http_session:
        for feed in SEARCH_FEEDS:
            fetch_segment(
                lambda u: http_session.get(u, stealthy_headers=True),
                feed,
                results,
                diagnostics,
                "http",
            )

    # Pass 2: If HTTP got blocked or JS-rendered empty, retry with StealthySession + Cloudflare solver
    if len(results) == 0:
        print("HTTP pass returned 0 models. Switching to StealthySession (Cloudflare bypass)...")
        with StealthySession(headless=True, solve_cloudflare=True) as browser_session:
            for feed in SEARCH_FEEDS:
                fetch_segment(
                    lambda u: browser_session.fetch(u, network_idle=True),
                    feed,
                    results,
                    diagnostics,
                    "stealth",
                )

    output = {
        "last_updated": datetime.now(sgt).strftime("%Y-%m-%d %H:%M SGT"),
        "count": len(results),
        "diagnostics": diagnostics,
        "models": sorted(results.values(), key=lambda x: x["model"]),
    }

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"Done! Saved {len(results)} total models to prices.json")


if __name__ == "__main__":
    scrape()
