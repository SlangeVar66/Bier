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
 "Gütersloh": ("33330", 51.906, 8.378), "Bielefeld": ("33602", 52.021, 8.532), "Paderborn": ("33098", 51.719, 8.754),
 "Münster": ("48143", 51.961, 7.626), "Osnabrück": ("49074", 52.279, 8.047), "Detmold": ("32756", 51.936, 8.878),
 "Hamm": ("59065", 51.680, 7.815), "Bochum": ("44787", 51.482, 7.216), "Duisburg": ("47051", 51.435, 6.763),
 "Wuppertal": ("42103", 51.256, 7.150), "Bonn": ("53111", 50.737, 7.098), "Aachen": ("52062", 50.776, 6.084),
 "Mönchengladbach": ("41061", 51.195, 6.435), "Gelsenkirchen": ("45879", 51.517, 7.086), "Siegen": ("57072", 50.875, 8.024),
 "Kassel": ("34117", 51.312, 9.479), "Göttingen": ("37073", 51.533, 9.935), "Braunschweig": ("38100", 52.265, 10.521),
 "Wolfsburg": ("38440", 52.423, 10.787), "Magdeburg": ("39104", 52.131, 11.640), "Halle": ("06108", 51.482, 11.970),
 "Erfurt": ("99084", 50.978, 11.029), "Jena": ("07743", 50.927, 11.589), "Chemnitz": ("09111", 50.833, 12.920),
 "Potsdam": ("14467", 52.391, 13.066), "Rostock": ("18055", 54.092, 12.099), "Schwerin": ("19053", 53.629, 11.401),
 "Lübeck": ("23552", 53.866, 10.687), "Kiel": ("24103", 54.323, 10.123), "Flensburg": ("24937", 54.783, 9.436),
 "Lüneburg": ("21335", 53.249, 10.407), "Oldenburg": ("26122", 53.143, 8.214), "Bremerhaven": ("27568", 53.549, 8.581),
 "Mainz": ("55116", 50.000, 8.271), "Wiesbaden": ("65183", 50.083, 8.240), "Koblenz": ("56068", 50.357, 7.598),
 "Trier": ("54290", 49.757, 6.641), "Saarbrücken": ("66111", 49.234, 6.996), "Mannheim": ("68159", 49.488, 8.466),
 "Heidelberg": ("69115", 49.399, 8.672), "Karlsruhe": ("76133", 49.009, 8.404), "Pforzheim": ("75172", 48.892, 8.694),
 "Heilbronn": ("74072", 49.142, 9.218), "Freiburg": ("79098", 47.999, 7.842), "Konstanz": ("78462", 47.663, 9.175),
 "Ulm": ("89073", 48.401, 9.988), "Augsburg": ("86150", 48.371, 10.898), "Ingolstadt": ("85049", 48.765, 11.425),
 "Regensburg": ("93047", 49.013, 12.101), "Passau": ("94032", 48.574, 13.460), "Würzburg": ("97070", 49.794, 9.929),
 "Bayreuth": ("95444", 49.945, 11.578),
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
