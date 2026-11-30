#!/usr/bin/env python3
"""
Kelvin Building Energy Index - data builder.

Downloads each city's official energy-benchmarking disclosures from its
open-data portal (Socrata), computes Kelvin's own summary statistics, and
writes small JSON files that the Squarespace pages read:

    docs/data/index.json              overview (all cities)
    docs/data/cities/<slug>.json      one file per city

Standard library only - no pip install needed.

Usage:
    python scripts/build_data.py                 # all cities
    python scripts/build_data.py --only chicago  # one city
If a city fails to download, its previous JSON file is kept so the site
never goes blank, and the run continues with the other cities.
"""

import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "cities.json")
OUT_DIR = os.path.join(ROOT, "docs", "data")
CITY_DIR = os.path.join(OUT_DIR, "cities")

PAGE_SIZE = 50000
LARGE_BUILDING_SQFT = 50000
MULTIFAMILY_WORDS = ("multifamily", "multi-family", "residential", "apartment", "residence hall")

# Letter-grade bands (same cut-offs NYC uses for its LL33 building grades).
GRADES = [("A", 85, 100), ("B", 70, 84), ("C", 55, 69), ("D", 1, 54)]

APP_TOKEN = os.environ.get("SOCRATA_APP_TOKEN", "").strip()


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------

_token_ok = bool(APP_TOKEN)  # switched off for the rest of the run if a portal rejects it


def http_get_json(url, retries=4):
    global _token_ok
    last = None
    for attempt in range(retries):
        headers = {"Accept": "application/json", "User-Agent": "kelvin-building-energy-index/1.1 (+https://www.kel.vin)"}
        if _token_ok:
            headers["X-App-Token"] = APP_TOKEN
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            last = f"HTTP {exc.code}: {body or exc.reason}"
            if exc.code == 403 and _token_ok:
                # Most often an invalid SOCRATA_APP_TOKEN (e.g. the Secret Token was pasted
                # instead of the App Token). Carry on without it rather than failing.
                print(f"  ! Portal refused the app token ({last.strip()}). "
                      "Continuing WITHOUT a token - check the SOCRATA_APP_TOKEN secret.", file=sys.stderr)
                _token_ok = False
                continue
            if exc.code in (400, 404):
                break  # retrying won't help
            time.sleep(3 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"GET failed after {retries} tries: {url}\n  {last}")


def dataset_columns(city):
    url = f"https://{city['domain']}/api/views/{city['dataset']}/columns.json"
    cols = http_get_json(url)
    return {c.get("fieldName") for c in cols if c.get("fieldName")}


def fetch_rows(city):
    """Download only the columns we need, for every year, paging through the dataset."""
    available = dataset_columns(city)
    wanted = {k: v for k, v in city["fields"].items() if v}
    missing = [v for v in wanted.values() if v not in available]
    if missing:
        print(f"  ! {city['slug']}: columns not found and skipped: {missing}", file=sys.stderr)
    fields = {k: v for k, v in wanted.items() if v in available}
    for required in ("year", "id"):
        if required not in fields:
            raise RuntimeError(f"{city['slug']}: required column '{required}' is missing from the dataset")

    select = ",".join(sorted(set(fields.values())))
    rows, offset = [], 0
    while True:
        params = urllib.parse.urlencode({
            "$select": select,
            "$limit": PAGE_SIZE,
            "$offset": offset,
            "$order": ":id",
        })
        page = http_get_json(f"https://{city['domain']}/resource/{city['dataset']}.json?{params}")
        rows.extend(page)
        print(f"    {city['slug']}: {len(rows):,} rows", file=sys.stderr)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    # Rename to our standard keys.
    return [{std: r.get(src) for std, src in fields.items()} for r in rows]


# --------------------------------------------------------------------------
# Cleaning helpers
# --------------------------------------------------------------------------

def num(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    s = str(value).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def year_of(value):
    n = num(value)
    if n is not None:
        return int(n)
    s = str(value or "")
    digits = "".join(ch for ch in s[:4] if ch.isdigit())
    return int(digits) if len(digits) == 4 else None


def text(value):
    if value is None:
        return ""
    s = " ".join(str(value).split())
    return "" if s.lower() in ("not available", "n/a", "na", "none", "null") else s


def title_case(s):
    """'2120 5TH AVE' -> '2120 5th Ave' (only touches ALL-CAPS text)."""
    if not s or not s.isupper():
        return s
    words = []
    for w in s.split(" "):
        words.append(w[:1] + w[1:].lower() if w[:1].isdigit() else w.capitalize())
    return " ".join(words)


def clean(raw):
    score = num(raw.get("score"))
    eui = num(raw.get("eui"))
    ghg = num(raw.get("ghg"))
    gfa = num(raw.get("gfa"))
    return {
        "id": text(raw.get("id")),
        "year": year_of(raw.get("year")),
        "name": title_case(text(raw.get("name"))),
        "address": title_case(text(raw.get("address"))),
        "type": text(raw.get("type")) or "Unspecified",
        "area": title_case(text(raw.get("area"))),
        "score": score if score is not None and 1 <= score <= 100 else None,
        "eui": eui if eui is not None and 0 < eui < 1000 else None,
        "ghg": ghg if ghg is not None and 0 <= ghg < 5_000_000 else None,
        "gfa": gfa if gfa is not None and 0 < gfa < 100_000_000 else None,
    }


def dedupe(records):
    """One record per building per year (keep the one with the biggest floor area)."""
    best = {}
    for r in records:
        if r["year"] is None or not r["id"]:
            continue
        key = (r["id"], r["year"])
        cur = best.get(key)
        if cur is None or (r["gfa"] or 0) > (cur["gfa"] or 0):
            best[key] = r
    return list(best.values())


def pick_year(by_year):
    """Most recent year, unless it is clearly still partial (<60% of the year before)."""
    years = sorted(by_year)
    latest = years[-1]
    if len(years) > 1 and len(by_year[latest]) < 0.6 * len(by_year[years[-2]]):
        return years[-2], latest
    return latest, None


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def grade(score):
    if score is None:
        return None
    for g, lo, hi in GRADES:
        if lo <= score <= hi:
            return g
    return None


def is_multifamily(t):
    t = (t or "").lower()
    return any(w in t for w in MULTIFAMILY_WORDS)


def label(r):
    return r["name"] or r["address"] or f"Building {r['id']}"


def building_row(r):
    return {
        "name": label(r),
        "address": r["address"] if r["name"] else "",
        "type": r["type"],
        "score": None if r["score"] is None else int(r["score"]),
        "eui": None if r["eui"] is None else round(r["eui"], 1),
        "ghg": None if r["ghg"] is None else round(r["ghg"]),
        "gfa": None if r["gfa"] is None else round(r["gfa"]),
    }


# --------------------------------------------------------------------------
# Summaries
# --------------------------------------------------------------------------

def core_stats(recs):
    scores = [r["score"] for r in recs]
    euis = [r["eui"] for r in recs]
    grades = Counter(grade(r["score"]) or "none" for r in recs)
    return {
        "buildings": len(recs),
        "scored": sum(1 for s in scores if s is not None),
        "avg_score": mean(scores),
        "median_score": median(scores),
        "avg_eui": mean(euis),
        "median_eui": median(euis),
        "emissions_t": round(sum(r["ghg"] for r in recs if r["ghg"] is not None)),
        "floor_area_sqft": round(sum(r["gfa"] for r in recs if r["gfa"] is not None)),
        "grades": {g: grades.get(g, 0) for g in ["A", "B", "C", "D", "none"]},
    }


def type_table(recs, limit=12):
    groups = defaultdict(list)
    for r in recs:
        groups[r["type"]].append(r)
    out = []
    for t, rs in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:limit]:
        out.append({
            "type": t,
            "buildings": len(rs),
            "share": round(100 * len(rs) / len(recs), 1) if recs else 0,
            "avg_score": mean(r["score"] for r in rs),
            "median_eui": median(r["eui"] for r in rs),
        })
    return out


def summarize_city(city, raw_rows):
    records = dedupe([clean(r) for r in raw_rows])
    if not records:
        raise RuntimeError(f"{city['slug']}: no usable records")
    by_year = defaultdict(list)
    for r in records:
        by_year[r["year"]].append(r)
    year, partial_year = pick_year(by_year)
    recs = by_year[year]

    large_scored = [r for r in recs if r["score"] is not None and (r["gfa"] or 0) >= LARGE_BUILDING_SQFT]
    best = sorted(large_scored, key=lambda r: (-r["score"], r["eui"] if r["eui"] is not None else 1e9))[:10]
    worst = sorted(large_scored, key=lambda r: (r["score"], -(r["eui"] or 0)))[:10]
    emitters = sorted([r for r in recs if r["ghg"]], key=lambda r: -r["ghg"])[:10]

    mf = [r for r in recs if is_multifamily(r["type"])]
    total_ghg = sum(r["ghg"] for r in recs if r["ghg"]) or 0
    mf_ghg = sum(r["ghg"] for r in mf if r["ghg"]) or 0

    areas = []
    if any(r["area"] for r in recs):
        groups = defaultdict(list)
        for r in recs:
            if r["area"]:
                groups[r["area"]].append(r)
        for a, rs in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:12]:
            areas.append({"area": a, "buildings": len(rs), "avg_score": mean(r["score"] for r in rs),
                          "median_eui": median(r["eui"] for r in rs)})

    trend = []
    for y in sorted(by_year):
        rs = by_year[y]
        trend.append({"year": y, "buildings": len(rs), "avg_score": mean(r["score"] for r in rs),
                      "median_eui": median(r["eui"] for r in rs),
                      "emissions_t": round(sum(r["ghg"] for r in rs if r["ghg"] is not None))})

    return {
        "slug": city["slug"],
        "name": city["name"],
        "law": city["law"],
        "state": city.get("state"),
        "source_url": city["source_url"],
        "area_label": city.get("area_label"),
        "report_year": year,
        "partial_year": partial_year,
        "stats": core_stats(recs),
        "multifamily": {
            "buildings": len(mf),
            "share": round(100 * len(mf) / len(recs), 1),
            "avg_score": mean(r["score"] for r in mf),
            "median_eui": median(r["eui"] for r in mf),
            "emissions_share": round(100 * mf_ghg / total_ghg, 1) if total_ghg else None,
        },
        "property_types": type_table(recs),
        "areas": areas,
        "most_efficient": [building_row(r) for r in best],
        "least_efficient": [building_row(r) for r in worst],
        "top_emitters": [building_row(r) for r in emitters],
        "trend": trend,
        "_records": recs,  # used for the overview, stripped before writing
    }


def summarize_overview(cities):
    all_recs = [r for c in cities for r in c["_records"]]
    city_of = {}
    for c in cities:
        for r in c["_records"]:
            city_of[id(r)] = c["name"]
    emitters = sorted([r for r in all_recs if r["ghg"]], key=lambda r: -r["ghg"])[:10]
    stats = core_stats(all_recs)
    return {
        "stats": stats,
        "city_count": len(cities),
        "cities": sorted([{
            "slug": c["slug"], "name": c["name"], "law": c["law"], "state": c.get("state"),
            "report_year": c["report_year"], **{k: c["stats"][k] for k in
            ("buildings", "scored", "avg_score", "median_eui", "avg_eui", "emissions_t", "floor_area_sqft")},
            "multifamily_share": c["multifamily"]["share"],
        } for c in cities], key=lambda c: -c["buildings"]),
        "property_types": type_table(all_recs, limit=10),
        "top_emitters": [{**building_row(r), "city": city_of[id(r)]} for r in emitters],
        "multifamily": {
            "buildings": sum(c["multifamily"]["buildings"] for c in cities),
            "avg_score": mean(r["score"] for r in all_recs if is_multifamily(r["type"])),
            "median_eui": median(r["eui"] for r in all_recs if is_multifamily(r["type"])),
        },
    }


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def load_previous_city(slug):
    path = os.path.join(CITY_DIR, f"{slug}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


def run(fetch=fetch_rows, only=None):
    with open(CONFIG, encoding="utf-8") as f:
        config = json.load(f)
    os.makedirs(CITY_DIR, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    fresh, failures = [], []
    for city in config["cities"]:
        if only and city["slug"] not in only:
            continue
        print(f"- {city['name']}", file=sys.stderr)
        try:
            summary = summarize_city(city, fetch(city))
            summary["refreshed_at"] = now
            fresh.append(summary)
            public = {k: v for k, v in summary.items() if not k.startswith("_")}
            write_json(os.path.join(CITY_DIR, f"{city['slug']}.json"), public)
        except Exception as exc:  # keep going; keep last good file
            failures.append(city["slug"])
            print(f"  ! {city['slug']} failed, keeping previous data: {exc}", file=sys.stderr)

    if only:
        print("Single-city run: overview not rebuilt.", file=sys.stderr)
        return failures

    if not fresh:
        raise SystemExit("Every city failed - nothing written.")

    overview = summarize_overview(fresh)
    # Cities that failed this run still appear in the table using their last good file.
    for slug in failures:
        prev = load_previous_city(slug)
        if prev:
            overview["cities"].append({
                "slug": prev["slug"], "name": prev["name"], "law": prev["law"], "state": prev.get("state"),
                "report_year": prev["report_year"],
                **{k: prev["stats"][k] for k in ("buildings", "scored", "avg_score", "median_eui",
                                                  "avg_eui", "emissions_t", "floor_area_sqft")},
                "multifamily_share": prev["multifamily"]["share"], "stale": True,
            })
            # Fold its counts into the headline totals so they don't dip.
            for k in ("buildings", "scored", "emissions_t", "floor_area_sqft"):
                overview["stats"][k] += prev["stats"][k]
            for g, n in prev["stats"]["grades"].items():
                overview["stats"]["grades"][g] = overview["stats"]["grades"].get(g, 0) + n
            overview["city_count"] += 1
    overview["cities"].sort(key=lambda c: -c["buildings"])
    overview["refreshed_at"] = now
    overview["sources"] = [{"name": c["name"], "law": c["law"], "url": c["source_url"]} for c in config["cities"]]
    write_json(os.path.join(OUT_DIR, "index.json"), overview)
    print(f"Done: {len(fresh)} cities refreshed, {len(failures)} kept from last run.", file=sys.stderr)
    return failures


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="city slugs to refresh")
    args = ap.parse_args()
    run(only=set(args.only) if args.only else None)
