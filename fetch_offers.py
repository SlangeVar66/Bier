"""Build offers.json for the beer app from marktguru (unofficial API, same as the udondan/marktguru tool).
Usage: python fetch_offers.py [--raw]   (--raw dumps one raw sample to sample.json and exits)
Respect marktguru's terms: personal use, run rarely (e.g. once or twice a day)."""
import json, re, sys, time, urllib.request, urllib.parse
from datetime import datetime, timezone

HDR = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0 Safari/537.36",
       "accept-language": "de-DE,de;q=0.9"}
API = "https://api.marktguru.de/api/v1"
# city -> (zip, lat, lon). More cities = more requests; add as needed.
CITIES = {
 "Berlin": ("10115", 52.52, 13.405), "Hamburg": ("20095", 53.551, 9.994), "München": ("80331", 48.137, 11.575),
 "Köln": ("50667", 50.938, 6.96), "Frankfurt": ("60311", 50.11, 8.682), "Stuttgart": ("70173", 48.775, 9.182),
 "Düsseldorf": ("40213", 51.228, 6.774), "Leipzig": ("04109", 51.34, 12.375), "Dresden": ("01067", 51.05, 13.738),
 "Nürnberg": ("90402", 49.453, 11.077), "Hannover": ("30159", 52.375, 9.732), "Bremen": ("28195", 53.079, 8.802),
 "Dortmund": ("44135", 51.514, 7.468), "Essen": ("45127", 51.455, 7.012),
}
QUERIES = ["bier", "pils", "weizen", "helles", "radler"]
TYPES = [("alkoholfrei", "Alkoholfrei"), ("radler", "Radler"), ("shandy", "Radler"), ("kölsch", "Kölsch"), ("weiz", "Weißbier"),
         ("weiß", "Weißbier"), ("hefe", "Weißbier"), ("helles", "Helles"), ("schwarz", "Schwarzbier"), ("alt", "Alt"), ("pils", "Pils")]

def get(url, extra=None):
    req = urllib.request.Request(url, headers={**HDR, **(extra or {})})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")

def find_key():
    html = get("https://www.marktguru.de/")
    scripts = [("https:" + s if s.startswith("//") else "https://www.marktguru.de" + s if s.startswith("/") else s)
               for s in re.findall(r'<script[^>]+src=["\']([^"\']+)', html)][:20]
    cands = set()
    for text in [html] + [get(s) for s in scripts if s.startswith("http")]:
        cands |= set(re.findall(r'x-apikey\s*[\'"]?\s*[:=]\s*[\'"]([^\'"]{10,})', text, re.I))
        cands |= set(re.findall(r'apiKey\s*[:=]\s*[\'"]([^\'"]{10,})', text, re.I))
        cands |= {m for m in re.findall(r'[A-Za-z0-9+/]{40,80}={0,2}', text) if 40 <= len(m) <= 60 and "=" in m}
    for c in cands:
        try:
            get(f"{API}/offers/search?as=web&q=test&limit=1&zipCode=10115", {"x-apikey": c, "accept": "application/json"})
            return c
        except Exception:
            pass
    raise SystemExit("Could not extract an API key - the site may have changed.")

def search(key, q, zipc, limit=100):
    p = urllib.parse.urlencode({"as": "web", "q": q, "limit": limit, "offset": 0, "zipCode": zipc})
    return json.loads(get(f"{API}/offers/search?{p}", {"x-apikey": key, "accept": "application/json"}))

def litres_of(o):
    """Best-effort pack size in litres from volume/quantity/description."""
    vol, qty = o.get("volume"), o.get("quantity") or 1
    if vol:
        q = int(qty) if float(qty).is_integer() else qty
        return round(vol * qty, 3), (f"{q}×{vol:g} l".replace(".", ",") if q != 1 else f"{vol:g} l".replace(".", ","))
    d = (o.get("description") or "").lower()
    m = re.search(r'(\d+)\s*[x×]\s*(0[,.]\d+|\d+)\s*(l|ml)\b', d)
    if m:
        n, v, u = int(m[1]), float(m[2].replace(",", ".")), m[3]
        return n * (v / 1000 if u == "ml" else v), f"{n}×{m[2]} {u}"
    m = re.search(r'(0[,.]\d+|\d+(?:[,.]\d+)?)\s*(l|ml)\b', d)
    if m:
        v = float(m[1].replace(",", ".")); v = v / 1000 if m[2] == "ml" else v
        return v, m[0]
    ref = o.get("referencePrice")
    if ref and o.get("price"):  # price / referencePrice(per litre) = litres
        return round(o["price"] / ref, 3), (o.get("description") or "")[:40]
    return None, (o.get("description") or "")[:40]

def main():
    key = find_key()
    if "--raw" in sys.argv:
        json.dump(search(key, "bier", "80331", 3), open("sample.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return
    stores, offers, sid, seen = [], [], 0, set()
    for city, (zipc, lat, lon) in CITIES.items():
        chains = {}
        for q in QUERIES:
            try:
                res = search(key, q, zipc)["results"]
            except Exception as e:
                print("skip", city, q, e); continue
            time.sleep(0.7)
            for o in res:
                adv = (o.get("advertisers") or [{}])[0].get("name")
                v = (o.get("validityDates") or [{}])[0]
                if not adv or not v.get("to") or not o.get("price"): continue
                name = (o.get("product") or {}).get("name") or ""
                brand = ((o.get("brand") or {}).get("name") or name).strip()
                cat = " ".join(c.get("name", "") for c in o.get("categories", []) if isinstance(c, dict)).lower()
                if not re.search(r'bier|pils|weiz|weiß|helles|radler|kölsch|lager|märzen|bock|malz', (name + " " + brand + " " + cat).lower()): continue
                k = (city, o["id"])
                if k in seen: continue
                seen.add(k)
                if adv not in chains:
                    sid += 1; chains[adv] = sid
                    stores.append({"id": sid, "chain": adv, "lat": lat, "lon": lon, "addr": city})
                lit, pack = litres_of(o)
                if not lit: continue
                low = (name + " " + brand + " " + (o.get("description") or "")).lower()
                typ = next((t for k2, t in TYPES if k2 in low), "Pils")
                offers.append({"id": f"{city}-{o['id']}", "storeId": chains[adv], "brand": brand, "type": typ, "pack": pack or name,
                               "litres": round(lit, 3), "price": o["price"], "regular": o.get("oldPrice") or None,
                               "from": v.get("from", "")[:10], "to": v["to"][:10], "name": name})
        print(city, len(chains), "retailers")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "marktguru (unofficial)",
           "stores": stores, "offers": offers}
    json.dump(out, open("offers.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote offers.json:", len(stores), "retailer-areas,", len(offers), "offers")

main()
