import json, re, sys, time
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from curl_cffi import requests

BASE_URL = "https://www.sgcarmart.com"
AD_FEEDS = [
    {"segment": "SUV", "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=suv&sort_by=price&order=desc&limit=15&page={page}", "max_pages": 18},
    {"segment": "Sports/GT", "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=ad&vehicle_type=sports&sort_by=price&order=desc&limit=15&page={page}", "max_pages": 18},
    {"segment": "JLR-Direct", "url_template": "https://www.sgcarmart.com/new-cars/listing/land%20rover", "max_pages": 1},
    {"segment": "JLR-Direct", "url_template": "https://www.sgcarmart.com/new-cars/listing/jaguar", "max_pages": 1},
]
JLR_DIRECT_PAGES = [
    ("Land Rover Range Rover Evoque Mild Hybrid", "https://www.sgcarmart.com/new-cars/info/12453/land-rover-range-rover-evoque-mild-hybrid"),
    ("Land Rover Range Rover Velar Mild Hybrid", "https://www.sgcarmart.com/new-cars/info/21901/land-rover-range-rover-velar-mild-hybrid"),
    ("Land Rover Range Rover Sport Mild Hybrid", "https://www.sgcarmart.com/new-cars/info/21674/land-rover-range-rover-sport-mild-hybrid"),
    ("Land Rover Range Rover Plug-in Hybrid", "https://www.sgcarmart.com/new-cars/info/21708/land-rover-range-rover-plug-in-hybrid"),
    ("Land Rover Defender 110 Plug-in Hybrid", "https://www.sgcarmart.com/new-cars/info/21936/land-rover-defender-110-plug-in-hybrid"),
    ("Land Rover Defender 110 Mild Hybrid", "https://www.sgcarmart.com/new-cars/info/12991/land-rover-defender-110-mild-hybrid"),
    ("Land Rover Defender 130", "https://www.sgcarmart.com/new-cars/info/21971/land-rover-defender-130"),
    ("Jaguar F-PACE Plug-in Hybrid", "https://www.sgcarmart.com/new-cars/info/21969/jaguar-f-pace-plug-in-hybrid"),
]
PI_FEEDS = [
    {"segment": "PI-SUV", "url_template": "https://www.sgcarmart.com/new-cars/listing/search?category=pi&vehicle_type=suv&sort_by=price&order=desc&limit=15&page={page}", "max_pages": 6},
]
DEEP_SCRAPE_BRANDS = ("land rover", "jaguar")
PI_LUXURY_BRANDS = ("bentley", "rolls", "mercedes", "lamborghini", "aston martin", "land rover", "porsche", "ferrari", "maserati")
BRAND_MIN_PRICE = {"bentley": 450000, "rolls": 700000, "ferrari": 600000, "lamborghini": 600000, "mclaren": 600000, "aston martin": 450000}

POA_BENCHMARKS = [
    {"model": "BMW X5 40 xDrive (G65)", "segment": "POA-Estimate", "price_min": 480000, "price_max": 480000, "incl_coe": False, "is_estimate": True, "price_tier": "estimate", "source_label": "G65 Indicative (2027 SG Launch)", "check_tokens": ["bmw", "x5"], "exclude_tokens": ["ix5"], "url": "https://www.pml-bmw.com.sg/models/bmw-x5-2026/"},
    {"model": "Bentley Bentayga 4.0 V8", "segment": "POA-Estimate", "price_min": 1098000, "price_max": 1098000, "incl_coe": True, "is_estimate": True, "price_tier": "estimate", "source_label": "Sgcarmart PI Benchmark (Dec 2026)", "check_tokens": ["bentley", "bentayga"], "url": "https://www.sgcarmart.com/new-cars/listing/bentley"},
    {"model": "Mercedes-Benz GLS 450", "segment": "POA-Estimate", "price_min": 694888, "price_max": 694888, "incl_coe": True, "is_estimate": True, "price_tier": "estimate", "source_label": "MB SG Configurator", "check_tokens": ["mercedes", "gls"], "exclude_tokens": ["maybach"], "url": "https://www.mercedes-benz.com.sg/"},
    {"model": "Mercedes-Benz Maybach GLS 600", "segment": "POA-Estimate", "price_min": 1316888, "price_max": 1316888, "incl_coe": True, "is_estimate": True, "price_tier": "estimate", "source_label": "MB SG / Dec 2026 Benchmark", "check_tokens": ["mercedes", "maybach", "gls"], "url": "https://www.mercedes-benz.com.sg/"},
    {"model": "Rolls-Royce Cullinan", "segment": "POA-Estimate", "price_min": 2246000, "price_max": 2300500, "incl_coe": True, "is_estimate": True, "price_tier": "estimate", "source_label": "Sgcarmart PI / Carma.sg (Dec 2026)", "check_tokens": ["rolls", "cullinan"], "url": "https://www.sgcarmart.com/new-cars/listing/rolls-royce"},
    {"model": "Land Rover Defender 110 OCTA", "segment": "POA-Estimate", "price_min": 817888, "price_max": 817888, "incl_coe": False, "is_estimate": True, "price_tier": "estimate", "source_label": "SG Press Launch (Sep 2026)", "check_tokens": ["land", "defender", "octa"], "url": "https://www.sgcarmart.com/new-cars/listing/land%20rover"},
    {"model": "Lamborghini Urus SE", "segment": "POA-Estimate", "price_min": 1150000, "price_max": 1150000, "incl_coe": False, "is_estimate": True, "price_tier": "estimate", "source_label": "SG Launch Guide Price", "check_tokens": ["lamborghini", "urus"], "url": "https://www.sgcarmart.com/new-cars/listing/lamborghini"},
    {"model": "Land Rover Range Rover Plug-in Hybrid 3.0 SV LWB", "segment": "POA-Estimate", "price_min": 1257888, "price_max": 1257888, "incl_coe": True, "is_estimate": True, "price_tier": "estimate", "source_label": "Sgcarmart Indexed Benchmark", "check_tokens": ["land", "range", "rover", "plug-in", "sv"], "exclude_tokens": ["sport", "velar", "evoque", "mild"], "url": "https://www.sgcarmart.com/new-cars/info/21708/land-rover-range-rover-plug-in-hybrid"},
]

SKIP_TEXT = {"view details", "specs", "reviews", "compare", "more info", "promos", "promo", "pricelist", "new", "new model", "shortlist", "coty nominee"}
SUBPAGE_SUFFIXES = ("/reviews", "/promo", "/pricing", "/specs", "/similar", "/compare", "/photos", "/videos")
TRIM_IGNORE = ("speed", "bhp", "km/l", "kwh", "compare", "past 6", "transmission", "review")
PRICE_IGNORE = ("/yr", "/mth", "month", "year", "loan", "downpayment", "category a coe", "category b coe", "category e coe", "quota premium", "omv", "arf", "past 6", "rebate", "surcharge")

def extract_car_id(href):
    if not href: return None
    m = re.search(r"/new-cars/info/(\d+)", href) or re.search(r"[?&]ID=(\d+)", href, re.I)
    return m.group(1) if m else None

def is_subpage(href):
    path = (href or "").split("?")[0].rstrip("/").lower()
    return any(path.endswith(s) for s in SUBPAGE_SUFFIXES)

def brand_floor(name):
    low = name.lower()
    for b, v in BRAND_MIN_PRICE.items():
        if b in low: return v
    return 80000

def parse_price(text, min_floor=80000):
    wo = "w/o coe" in text.lower() or "bef. coe" in text.lower()
    cleaned = re.sub(r"\$[\d,]+\s*/\s*(?:mth|yr|month|year)", "", text, flags=re.I)
    nums = [int(n.replace(",", "")) for n in re.findall(r"\$([\d,]+)", cleaned) if int(n.replace(",", "")) >= min_floor]
    return (min(nums), max(nums), wo) if nums else (None, None, wo)

def extract_from_html(html, segment, is_estimate=False, source_label="Sgcarmart AD"):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else "(no title)"
    found, seen_ids = [], set()
    link_sel = 'a[href*="/new-cars/info/"], a[href*="new_cars/newcars_overview"]'
    links = soup.select(link_sel)
    for a in links:
        href = a.get("href", "")
        if is_subpage(href): continue
        cid = extract_car_id(href)
        name = " ".join(a.get_text(" ", strip=True).split())
        if not name or len(name) < 3 or name.lower() in SKIP_TEXT or re.match(r"^\(\d{4}-\d{4}\)", name) or re.match(r"^\(\d+\)$", name):
            continue
        key = cid or name
        if key in seen_ids: continue

        node, card_text = a.parent, ""
        for _ in range(6):
            if node is None: break
            cids = {extract_car_id(x.get("href", "")) for x in node.select(link_sel) if extract_car_id(x.get("href", ""))}
            if len(cids) > 1: break
            txt = " ".join(node.get_text(" ", strip=True).split())
            if "$" in txt and len(txt) < 1800:
                card_text = txt; break
            if re.search(r"\bpoa\b|price on application", txt, re.I):
                card_text = ""; break
            node = node.parent

        if not card_text: continue
        min_p, max_p, wo = parse_price(card_text, brand_floor(name))
        if min_p:
            seen_ids.add(key)
            found.append({
                "model": name, "car_id": cid, "segment": segment,
                "price_min": min_p, "price_max": max_p, "incl_coe": not wo,
                "is_estimate": is_estimate, "price_tier": "estimate" if is_estimate else "live",
                "source_label": source_label, "url": urljoin(BASE_URL, href.split("?")[0]),
            })
    return found, title, len(links)

def extract_trims_from_info_page(html, base_model, url):
    if "no longer for sale by the local distributor" in html.lower(): return []
    soup = BeautifulSoup(html, "html.parser")
    tokens = [" ".join(t.split()) for t in soup.stripped_strings if t.strip()]
    trims, seen, floor_v = [], set(), brand_floor(base_model)
    for i, tok in enumerate(tokens):
        if any(w in tok.lower() for w in TRIM_IGNORE): continue
        comb, step = tok, 1
        if i + 1 < len(tokens) and re.fullmatch(r"\([AM]\)", tokens[i + 1]):
            comb, step = f"{tok}{tokens[i + 1]}", 2
        m_in = re.match(r"^(.{2,65}?)\s*\([AM]\)\s*\$([\d,]+)", comb)
        if m_in:
            tname, price = m_in.group(1).strip(" -|•"), int(m_in.group(2).replace(",", ""))
            if price >= floor_v and tname not in seen:
                la = " ".join(tokens[i:i+4]).lower()
                seen.add(tname)
                trims.append({"model": f"{base_model} {tname}", "parent_model": base_model, "is_trim": True, "is_estimate": False, "price_tier": "live", "source_label": "Sgcarmart AD", "segment": "JLR-Trim", "price_min": price, "price_max": price, "incl_coe": not ("w/o coe" in la or "bef. coe" in la), "url": url})
            continue
        m_nm = re.match(r"^(.{2,65}?)\s*\([AM]\)$", comb)
        if not m_nm or "$" in comb: continue
        tname = m_nm.group(1).strip(" -|•")
        if tname in seen or len(tname) < 2: continue
        for j in range(i + step, min(i + 15, len(tokens))):
            nxt, nl = tokens[j], tokens[j].lower()
            if nl == "poa" or "past 6" in nl: break
            if j > i + step and re.search(r"\([AM]\)$", nxt) and not any(x in nl for x in ("speed", "cvt", "dct", "tronic")): break
            if any(w in nl for w in PRICE_IGNORE): continue
            nums = [int(n.replace(",", "")) for n in re.findall(r"\$([\d,]+)", nxt) if int(n.replace(",", "")) >= floor_v]
            if nums:
                la = " ".join(tokens[j:j+3]).lower()
                seen.add(tname)
                trims.append({"model": f"{base_model} {tname}", "parent_model": base_model, "is_trim": True, "is_estimate": False, "price_tier": "live", "source_label": "Sgcarmart AD", "segment": "JLR-Trim", "price_min": nums[0], "price_max": nums[0], "incl_coe": not ("w/o coe" in la or "bef. coe" in la), "url": url})
                break
    return trims

def has_match(res, req, excl=None):
    excl = excl or []
    return any(all(t in k.lower() for t in req) and not any(e in k.lower() for e in excl) for k in res)

def scrape():
    results, sgt = {}, timezone(timedelta(hours=8))
    session = requests.Session(impersonate="chrome")

    for feed in AD_FEEDS:
        for p in range(1, feed["max_pages"] + 1):
            url = feed["url_template"].format(page=p)
            print(f"[AD {feed['segment']}] Page {p}...")
            try:
                resp = session.get(url, timeout=25)
                items, title, lcnt = extract_from_html(resp.text, feed["segment"])
                print(f"  -> HTTP {resp.status_code} | Links: {lcnt} | Cars: {len(items)}")
                if resp.status_code == 403 or "Just a moment" in title: break
                added = sum(1 for it in items if it["model"] not in results)
                for it in items: results[it["model"]] = it
                if added == 0: break
                time.sleep(1.0)
            except Exception as e:
                print(f"  -> Error: {e}"); break

    deep = {extract_car_id(u) or n: (n, u) for n, u in JLR_DIRECT_PAGES}
    for it in list(results.values()):
        if any(b in it["model"].lower() for b in DEEP_SCRAPE_BRANDS) and it.get("url"):
            cid = it.get("car_id") or extract_car_id(it["url"]) or it["model"]
            deep.setdefault(cid, (it["model"], it["url"]))

    print(f"\nDeep-scraping {len(deep)} JLR model pages...")
    for cid, (bm, url) in deep.items():
        try:
            trims = extract_trims_from_info_page(session.get(url, timeout=25).text, bm, url)
            print(f"  -> {bm}: {len(trims)} trims")
            for t in trims: print(f"       * {t['model']} -> ${t['price_min']:,}")
            if trims:
                results.pop(bm, None)
                for t in trims: results[t["model"]] = t
            time.sleep(1.0)
        except Exception as e:
            print(f"  -> Error {bm}: {e}")

    print("\nChecking Sgcarmart PI for POA luxury models...")
    pi_added = 0
    for feed in PI_FEEDS:
        for p in range(1, feed["max_pages"] + 1):
            try:
                resp = session.get(feed["url_template"].format(page=p), timeout=25)
                items, title, _ = extract_from_html(resp.text, feed["segment"], True, "Sgcarmart PI")
                if resp.status_code == 403 or "Just a moment" in title: break
                pnew = 0
                for it in items:
                    if not any(b in it["model"].lower() for b in PI_LUXURY_BRANDS): continue
                    if it["model"] not in results and f"{it['model']} (PI)" not in results:
                        results[f"{it['model']} (PI)"] = it; pi_added += 1; pnew += 1
                if pnew == 0 and p >= 2: break
                time.sleep(1.0)
            except Exception as e:
                print(f"  -> PI Error: {e}"); break
    print(f"  -> Added {pi_added} PI estimates")

    b_added = 0
    for b in POA_BENCHMARKS:
        if not has_match(results, b["check_tokens"], b.get("exclude_tokens")):
            entry = {k: v for k, v in b.items() if k not in ("check_tokens", "exclude_tokens")}
            results[entry["model"]] = entry; b_added += 1
    print(f"  -> Added {b_added} SG benchmark estimates")

    if not results: sys.exit(1)
    clean = [{k: v for k, v in r.items() if k != "car_id"} for r in sorted(results.values(), key=lambda x: x["model"])]
    live_c = sum(1 for r in clean if not r.get("is_estimate"))
    out = {"last_updated": datetime.now(sgt).strftime("%Y-%m-%d %H:%M SGT"), "count": len(clean), "live_count": live_c, "estimate_count": len(clean) - live_c, "models": clean}
    with open("prices.json", "w", encoding="utf-8") as f: json.dump(out, f, indent=2)
    print(f"\nSUCCESS: Saved {len(clean)} entries ({live_c} live AD, {len(clean) - live_c} estimates)")

if __name__ == "__main__":
    scrape()
