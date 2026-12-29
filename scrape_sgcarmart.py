import json
import re
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

# Sgcarmart pages to track (Luxury SUVs >$300k, GTs/Coupes >$300k, Wearnes JLR)
TARGETS = [
    "https://www.sgcarmart.com/new-cars/listing/search?sort_by=price&order=desc&min_price=300000&vehicle_type=suv&limit=50&page=1",
    "https://www.sgcarmart.com/new-cars/listing/search?sort_by=price&order=desc&min_price=300000&vehicle_type=coupe&limit=50&page=1",
    "https://m.sgcarmart.com/new_cars/adpage.php?DID=20"
]

def parse_price(text):
    """Extracts the lowest and highest integer prices and checks if w/o COE."""
    without_coe = "w/o coe" in text.lower()
    nums = [int(n.replace(",", "")) for n in re.findall(r"\$([\d,]+)", text)]
    if not nums:
        return None, None, without_coe
    return nums[0], nums[-1], without_coe

def scrape():
    results = {}
    sgt = timezone(timedelta(hours=8))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        for url in TARGETS:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2500)

                # Extract listing cards/rows containing a model link and a $ price
                items = page.evaluate("""() => {
                    const rows = [];
                    document.querySelectorAll('a[href*="new_cars/newcars_overview"], a[href*="/new-cars/info/"]').forEach(a => {
                        const container = a.closest('div, li, tr') || a.parentElement;
                        const name = a.innerText.trim();
                        const text = container ? container.innerText : '';
                        if (name && text.includes('$')) {
                            rows.push({ name, text, href: a.href });
                        }
                    });
                    return rows;
                }""")

                for item in items:
                    min_p, max_p, wo_coe = parse_price(item["text"])
                    if min_p and min_p >= 100000:
                        results[item["name"]] = {
                            "model": item["name"],
                            "price_min": min_p,
                            "price_max": max_p,
                            "incl_coe": not wo_coe,
                            "url": item["href"]
                        }
            except Exception as e:
                print(f"Error scraping {url}: {e}")

        browser.close()

    output = {
        "last_updated": datetime.now(sgt).strftime("%Y-%m-%d %H:%M SGT"),
        "count": len(results),
        "models": list(results.values())
    }

    with open("prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Saved {len(results)} models to prices.json")

if __name__ == "__main__":
    scrape()
