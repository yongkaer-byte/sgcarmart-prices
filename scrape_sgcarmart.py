import json
import re
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

# Sgcarmart Authorised Distributor (category=ad) searches to paginate completely
SEARCH_FEEDS = [
    {
        "segment": "SUV",
        "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=suv&sort_by=price&order=desc&limit=30&page={page}",
    },
    {
        "segment": "Sports/GT",
        "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=sports&sort_by=price&order=desc&limit=30&page={page}",
    },
]

MAX_PAGES = 15  # Safety cap per segment


def parse_price(text):
    """Extracts min/max integer prices and checks whether price excludes COE."""
    without_coe = "w/o coe" in text.lower()
    nums = [int(n.replace(",", "")) for n in re.findall(r"\$([\d,]+)", text)]
    if not nums:
        return None, None, without_coe
    return nums[0], nums[-1], without_coe


def extract_cards(page):
    """Extracts active new-car model links and their container text."""
    return page.evaluate("""() => {
        const rows = [];
        const seen = new Set();
        document.querySelectorAll('a[href*="/new-cars/info/"], a[href*="new_cars/newcars_overview"]').forEach(a => {
            const name = (a.innerText || '').trim();
            // Skip empty names or Sgcarmart's archived "(2019-2026) Past New Cars" section
            if (!name || /^\(\d{4}-\d{4}\)/.test(name) || seen.has(name)) return;

            const container = a.closest('article, li, tr, div[class*="card"], div[class*="item"]') || a.parentElement?.parentElement || a.parentElement;
            const text = container ? container.innerText : '';
            if (text.includes('$')) {
                seen.add(name);
                rows.push({ name, text, href: a.href });
            }
        });
        return rows;
    }""")


def scrape():
    results = {}
    sgt = timezone(timedelta(hours=8))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # Skip heavy assets (images, media, fonts) to speed up multi-page scraping
        page.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in ("image", "media", "font")
            else route.continue_(),
        )

        for feed in SEARCH_FEEDS:
            segment = feed["segment"]
            for page_num in range(1, MAX_PAGES + 1):
                url = feed["url_template"].format(page=page_num)
                print(f"[{segment}] Scraping page {page_num}: {url}")

                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    try:
                        page.wait_for_selector(
                            'a[href*="/new-cars/info/"], a[href*="new_cars/newcars_overview"]',
                            timeout=10000,
                        )
                    except Exception:
                        print(f"[{segment}] No listings found on page {page_num}. Stopping.")
                        break

                    page.wait_for_timeout(1200)
                    items = extract_cards(page)

                    new_count = 0
                    for item in items:
                        min_p, max_p, wo_coe = parse_price(item["text"])
                        if min_p and min_p >= 100000:
                            if item["name"] not in results:
                                new_count += 1
                            results[item["name"]] = {
                                "model": item["name"],
                                "segment": segment,
                                "price_min": min_p,
                                "price_max": max_p,
                                "incl_coe": not wo_coe,
                                "url": item["href"],
                            }

                    print(f"[{segment}] Page {page_num}: {len(items)} cards read, {new_count} new models added.")

                    # Stop when Sgcarmart runs out of pages or repeats the last page
                    if new_count == 0:
                        break

                    page.wait_for_timeout(1200)

                except Exception as e:
                    print(f"[{segment}] Error on page {page_num}: {e}")
                    break

        browser.close()

    output = {
        "last_updated": datetime.now(sgt).strftime("%Y-%m-%d %H:%M SGT"),
        "count": len(results),
        "models": sorted(results.values(), key=lambda x: x["model"]),
    }

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"Done! Saved {len(results)} total models to prices.json")


if __name__ == "__main__":
    scrape()
