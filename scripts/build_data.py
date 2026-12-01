#!/usr/bin/env python3
"""
Kelvin Building Energy Index - data builder (v2: multifamily + universities).

Reads config/jurisdictions.json and config/incentives.json, downloads each
jurisdiction's official building-level benchmarking data where it is published
in a machine-readable form, keeps only MULTIFAMILY and UNIVERSITY buildings,
computes Kelvin's own statistics, and writes:

    docs/data/index.json                 overview of every jurisdiction
    docs/data/cities/<slug>.json         one profile per jurisdiction
                                         (policy + incentives + building stats)

Supported source types (see config): socrata, socrata_discover, socrata_wide,
arcgis, arcgis_hub, ckan_xlsx.

If a source fails, that jurisdiction keeps its previous building statistics
and the run continues. Policy and incentive text always comes from config.
"""

import argparse
import io
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUR_CONFIG = os.path.join(ROOT, "config", "jurisdictions.json")
INC_CONFIG = os.path.join(ROOT, "config", "incentives.json")
OUT_DIR = os.path.join(ROOT, "docs", "data")
CITY_DIR = os.path.join(OUT_DIR, "cities")

PAGE = 50000
ARC_PAGE = 2000
RANK_MIN_SQFT = 25000
GRADES = [("A", 85, 100), ("B", 70, 84), ("C", 55, 69), ("D", 1, 54)]
SEGMENTS = ("multifamily", "university")
STD_FIELDS = ("id", "name", "address", "year", "type", "gfa", "score", "eui", "ghg", "area")

APP_TOKEN = os.environ.get("SOCRATA_APP_TOKEN", "").strip()
_token_ok = bool(APP_TOKEN)
UA = "kelvin-building-energy-index/2.0 (+https://www.kel.vin)"


def log(*a):
    print(*a, file=sys.stderr)


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def http_get(url, retries=4, socrata=False, timeout=180):
    """GET bytes with retries. On Socrata, drop an app token the portal rejects."""
    global _token_ok
    last = None
    for attempt in range(retries):
        headers = {"User-Agent": UA, "Accept": "*/*"}
        if socrata and _token_ok:
            headers["X-App-Token"] = APP_TOKEN
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            last = f"HTTP {exc.code}: {body or exc.reason}"
            if exc.code == 403 and socrata and _token_ok:
                log(f"  ! Portal refused the app token ({last.strip()}); continuing without it. Check SOCRATA_APP_TOKEN.")
                _token_ok = False
                continue
            if exc.code in (400, 404):
                break
            time.sleep(3 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"GET failed: {url}\n  {last}")


def get_json(url, **kw):
    data = json.loads(http_get(url, **kw).decode("utf-8"))
    if isinstance(data, dict) and data.get("error") and not data.get("features"):
        raise RuntimeError(f"API error from {url}: {data['error']}")
    return data


# --------------------------------------------------------------------------
# Field specs: "col" | ["candidate", ...] | {"sum": [...]} | {"field": c, "scale": x}
# --------------------------------------------------------------------------

def _match(name, available):
    low = {a.lower(): a for a in available}
    return low.get(str(name).lower())


def resolve_spec(spec, available):
    if spec is None:
        return None
    if isinstance(spec, str):
        return _match(spec, available)
    if isinstance(spec, list):
        for cand in spec:
            hit = _match(cand, available)
            if hit:
                return hit
        return None
    if isinstance(spec, dict):
        if "sum" in spec:
            cols = [c for c in (_match(x, available) for x in spec["sum"]) if c]
            return {"sum": cols} if cols else None
        if "field" in spec:
            col = resolve_spec(spec["field"], available)
            return {"field": col, "scale": spec.get("scale", 1)} if col else None
    return None


def spec_columns(rspec):
    if rspec is None:
        return []
    if isinstance(rspec, str):
        return [rspec]
    if "sum" in rspec:
        return list(rspec["sum"])
    return [rspec["field"]]


def extract(row, rspec):
    if rspec is None:
        return None
    if isinstance(rspec, str):
        return row.get(rspec)
    if "sum" in rspec:
        vals = [num(row.get(c)) for c in rspec["sum"]]
        vals = [v for v in vals if v is not None]
        return sum(vals) if vals else None
    v = num(row.get(rspec["field"]))
    return None if v is None else v * rspec["scale"]


def resolve_all(fields, available, label):
    resolved = {k: resolve_spec(v, available) for k, v in fields.items() if v}
    missing = [k for k, v in fields.items() if v and resolved.get(k) is None]
    if missing:
        log(f"  ! {label}: fields not found and skipped: {missing}")
    for req in ("type",):
        if not resolved.get(req):
            raise RuntimeError(f"{label}: required field '{req}' not found")
    return {k: v for k, v in resolved.items() if v}


def to_std(row, resolved, fixed_year=None):
    out = {k: extract(row, rs) for k, rs in resolved.items()}
    if fixed_year is not None and not out.get("year"):
        out["year"] = fixed_year
    return out


# --------------------------------------------------------------------------
# Adapters - each returns a list of std rows (dicts keyed by STD_FIELDS)
# --------------------------------------------------------------------------

def socrata_columns(domain, dataset):
    cols = get_json(f"https://{domain}/api/views/{dataset}/columns.json", socrata=True)
    return [c["fieldName"] for c in cols if c.get("fieldName")]


def socrata_rows(domain, dataset, select):
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"$select": ",".join(select), "$limit": PAGE, "$offset": offset, "$order": ":id"})
        page = get_json(f"https://{domain}/resource/{dataset}.json?{q}", socrata=True)
        rows.extend(page)
        if len(page) < PAGE:
            return rows
        offset += PAGE


def fetch_socrata(src, label, dataset=None, fixed_year=None):
    ds = dataset or src["dataset"]
    resolved = resolve_all(src["fields"], socrata_columns(src["domain"], ds), label)
    cols = sorted({c for rs in resolved.values() for c in spec_columns(rs)})
    raw = socrata_rows(src["domain"], ds, cols)
    log(f"    {label}: {len(raw):,} rows from {ds}")
    return [to_std(r, resolved, fixed_year) for r in raw]


def fetch_socrata_discover(src, label):
    q = urllib.parse.urlencode({"domains": src["domain"], "q": src["query"], "only": "dataset", "limit": 100})
    res = get_json(f"https://api.us.socrata.com/api/catalog/v1?{q}")
    pat = re.compile(src["name_regex"], re.I)
    found = []
    for item in res.get("results", []):
        r = item.get("resource", {})
        m = pat.search(r.get("name", ""))
        if m:
            found.append((int(m.group(1)), r["id"], r["name"]))
    if not found:
        raise RuntimeError(f"{label}: no dataset matched {src['name_regex']}")
    found.sort(reverse=True)
    rows = []
    for year, ds, name in found[: src.get("max_datasets", 3)]:
        try:
            rows.extend(fetch_socrata(src, label, dataset=ds, fixed_year=year))
        except Exception as exc:
            log(f"  ! {label}: skipped '{name}': {exc}")
    return rows


def fetch_socrata_wide(src, label):
    """One row per building with year-specific columns (e.g. _2024_energy_star_score)."""
    cols = socrata_columns(src["domain"], src["dataset"])
    resolved = resolve_all(src["fields"], cols, label)
    year_cols = defaultdict(dict)  # year -> {std: col}
    for std, rx in src["year_fields"].items():
        pat = re.compile(rx, re.I)
        for c in cols:
            m = pat.match(c)
            if m:
                year_cols[int(m.group(1))][std] = c
    select = sorted({c for rs in resolved.values() for c in spec_columns(rs)} | {c for d in year_cols.values() for c in d.values()})
    raw = socrata_rows(src["domain"], src["dataset"], select)
    log(f"    {label}: {len(raw):,} buildings x {len(year_cols)} years")
    out = []
    for r in raw:
        base = to_std(r, resolved)
        for y, m in year_cols.items():
            rec = dict(base, year=y)
            for std, c in m.items():
                rec[std] = r.get(c)
            if any(rec.get(k) not in (None, "") for k in m):
                out.append(rec)
    return out


def arcgis_layer_rows(url, fields, label, fixed_year=None):
    info = get_json(f"{url}?f=json")
    available = [f["name"] for f in info.get("fields", [])]
    if not available:
        raise RuntimeError(f"{label}: layer has no fields ({url})")
    resolved = resolve_all(fields, available, label)
    cols = sorted({c for rs in resolved.values() for c in spec_columns(rs)})
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": ",".join(cols), "returnGeometry": "false",
                                    "resultOffset": offset, "resultRecordCount": ARC_PAGE, "f": "json"})
        page = get_json(f"{url}/query?{q}")
        feats = page.get("features", [])
        rows.extend(f.get("attributes", {}) for f in feats)
        if not feats or not page.get("exceededTransferLimit") and len(feats) < ARC_PAGE:
            break
        offset += len(feats)
    log(f"    {label}: {len(rows):,} rows from {url}")
    return [to_std(r, resolved, fixed_year) for r in rows]


def fetch_arcgis(src, label):
    if src.get("url"):
        return arcgis_layer_rows(src["url"], src["fields"], label)
    rows, got = [], 0
    this_year = datetime.now(timezone.utc).year
    for y in range(this_year, this_year - 8, -1):
        if got >= src.get("max_years", 3):
            break
        try:
            rows.extend(arcgis_layer_rows(src["url_template"].format(year=y), src["fields"], label, fixed_year=y))
            got += 1
        except Exception:
            continue
    if not rows:
        raise RuntimeError(f"{label}: no yearly layer found")
    return rows


def _first_layer(service_url):
    info = get_json(f"{service_url.rstrip('/')}?f=json")
    layers = (info.get("layers") or []) + (info.get("tables") or [])
    if not layers:
        raise RuntimeError("service has no layers")
    return f"{service_url.rstrip('/')}/{layers[0]['id']}"


def fetch_arcgis_hub(src, label):
    q = urllib.parse.urlencode({"q": src["query"], "limit": 100})
    rows, got = [], 0
    candidates = []
    try:
        res = get_json(f"{src['hub'].rstrip('/')}/api/search/v1/collections/dataset/items?{q}")
        pat = re.compile(src["title_regex"], re.I)
        for feat in res.get("features", []):
            p = feat.get("properties", {})
            m = pat.search(p.get("title", ""))
            if m and p.get("url"):
                candidates.append((int(m.group(1)), p["url"]))
    except Exception as exc:
        log(f"  ! {label}: hub search failed: {exc}")
    candidates.sort(reverse=True)
    for year, url in candidates:
        if got >= src.get("max_years", 3):
            break
        try:
            layer = url if re.search(r"/\d+$", url) else _first_layer(url)
            rows.extend(arcgis_layer_rows(layer, src["fields"], label, fixed_year=year))
            got += 1
        except Exception as exc:
            log(f"  ! {label}: {year} dataset not usable ({str(exc)[:120]})")
    if not rows and src.get("fallback_url"):
        rows = arcgis_layer_rows(src["fallback_url"], src["fields"], label)
    if not rows:
        raise RuntimeError(f"{label}: no usable datasets")
    return rows


def fetch_ckan_xlsx(src, label):
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        raise RuntimeError("openpyxl is required for ckan_xlsx sources (pip install openpyxl)")
    import openpyxl
    pkg = get_json(f"{src['base'].rstrip('/')}/api/3/action/package_show?id={src['package']}")["result"]
    pat = re.compile(src["file_regex"], re.I)
    files = []
    for res in pkg.get("resources", []):
        url = res.get("url") or ""
        fname = urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1])
        m = pat.search(fname)
        if m and fname.lower().endswith((".xlsx", ".xlsm")):
            files.append((int(m.group(1)) + src.get("year_offset", 0), url, fname, res))
    if not files:
        raise RuntimeError(f"{label}: no files matched {src['file_regex']}")
    files.sort(key=lambda f: f[0], reverse=True)
    base = src["base"].rstrip("/")

    def from_xlsx(url):
        wb = openpyxl.load_workbook(io.BytesIO(http_get(url)), read_only=True, data_only=True)
        it = wb.worksheets[0].iter_rows(values_only=True)
        for r in it:
            cells = [str(c).strip() if c is not None else "" for c in r]
            if any(src["header_contains"].lower() == c.lower() for c in cells):
                return cells, ({h: v for h, v in zip(cells, r2) if h} for r2 in it)
        raise RuntimeError("header row not found")

    def from_datastore(res_id):
        # Fallback when the file download fails: CKAN's datastore API serves the same table as JSON.
        out, offset = [], 0
        while True:
            q = urllib.parse.urlencode({"resource_id": res_id, "limit": 10000, "offset": offset})
            page = get_json(f"{base}/api/3/action/datastore_search?{q}")["result"]
            recs = page.get("records", [])
            out.extend({k: v for k, v in r.items() if k != "_id"} for r in recs)
            offset += len(recs)
            if not recs or offset >= page.get("total", 0):
                break
        header = [f["id"] for f in page.get("fields", []) if f["id"] != "_id"]
        return header, iter(out)

    seen_years, rows = set(), []
    for year, url, fname, res in files:
        if year in seen_years:
            continue
        if len(seen_years) >= src.get("max_files", 3):
            break
        try:
            try:
                header, records = from_xlsx(url)
                how = "file"
            except Exception as exc:
                if not res.get("datastore_active"):
                    raise
                log(f"    {label}: {fname} download failed ({str(exc)[:60]}), using datastore API")
                header, records = from_datastore(res["id"])
                how = "datastore"
            resolved = resolve_all(src["fields"], [h for h in header if h], label)
            n = 0
            for row in records:
                if not any(v not in (None, "") for v in row.values()):
                    continue
                rows.append(to_std(row, resolved, fixed_year=year))
                n += 1
            seen_years.add(year)
            log(f"    {label}: {n:,} rows from {fname} via {how} (data year {year})")
        except Exception as exc:
            log(f"  ! {label}: skipped {fname}: {str(exc)[:200]}")
    if not rows:
        raise RuntimeError(f"{label}: no usable files")
    return rows


ADAPTERS = {
    "socrata": fetch_socrata,
    "socrata_discover": fetch_socrata_discover,
    "socrata_wide": fetch_socrata_wide,
    "arcgis": fetch_arcgis,
    "arcgis_hub": fetch_arcgis_hub,
    "ckan_xlsx": fetch_ckan_xlsx,
}


def fetch_rows(jur):
    src = jur["data"]
    return ADAPTERS[src["type"]](src, jur["slug"])


# --------------------------------------------------------------------------
# Cleaning + classification
# --------------------------------------------------------------------------

def num(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    s = str(value).strip().replace(",", "").replace("$", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def year_of(value):
    if isinstance(value, datetime):
        return value.year
    n = num(value)
    if n is not None:
        if n > 10_000_000_000:  # epoch milliseconds (ArcGIS dates)
            return datetime.fromtimestamp(n / 1000, timezone.utc).year
        if 1990 <= n <= 2100:
            return int(n)
    m = re.match(r"\s*(\d{4})", str(value or ""))
    return int(m.group(1)) if m else None


def text(value):
    if value is None:
        return ""
    s = " ".join(str(value).split())
    return "" if s.lower() in ("not available", "n/a", "na", "none", "null", "nan") else s


def title_case(s):
    if not s or not s.isupper():
        return s
    return " ".join(w[:1] + w[1:].lower() if w[:1].isdigit() else w.capitalize() for w in s.split(" "))


_UNIV = re.compile(r"college|universit|residence hall|dormitor", re.I)
_MF = re.compile(r"multi[\s-]?family|apartment", re.I)
_MF_EXCLUDE = re.compile(r"senior|care|assisted|nursing|hotel|lodging", re.I)


def segment_of(ptype):
    t = ptype or ""
    if _UNIV.search(t):
        return "university"
    if _MF.search(t) and not _MF_EXCLUDE.search(t):
        return "multifamily"
    return None


# Emissions above these intensities (kg CO2e per ft2) are almost always data-entry errors
# (for example kg reported as metric tons), so the emissions value is dropped.
MAX_GHG_INTENSITY = {"multifamily": 25, "university": 60}
# Plausible site EUI range (kBtu/ft2). Outside it the energy data is a reporting error, so the
# EUI, the ENERGY STAR score calculated from it and the emissions are all dropped.
EUI_RANGE = {"multifamily": (10, 400), "university": (10, 1000)}


def clean(raw):
    score, eui, ghg, gfa = num(raw.get("score")), num(raw.get("eui")), num(raw.get("ghg")), num(raw.get("gfa"))
    ptype = text(raw.get("type"))
    seg = segment_of(ptype)
    lo, hi = EUI_RANGE.get(seg, (10, 1000))
    eui_ok = eui is not None and lo <= eui <= hi
    if eui is not None and not eui_ok:
        score = None
    gfa = gfa if gfa is not None and 0 < gfa < 100_000_000 else None
    ghg = ghg if ghg is not None and 0 <= ghg < 5_000_000 else None
    if ghg is not None and eui is not None and not eui_ok:
        ghg = None  # energy use is implausible, so emissions derived from it are too
    if ghg is not None and gfa and ghg * 1000 / gfa > MAX_GHG_INTENSITY.get(seg, 60):
        ghg = None
    return {
        "id": text(raw.get("id")) or text(raw.get("address")),
        "year": year_of(raw.get("year")),
        "name": title_case(text(raw.get("name"))),
        "address": title_case(text(raw.get("address"))),
        "type": ptype or "Unspecified",
        "segment": seg,
        "area": title_case(text(raw.get("area"))),
        "score": score if score is not None and 1 <= score <= 100 else None,
        "eui": eui if eui_ok else None,
        "ghg": ghg,
        "gfa": gfa,
    }


def dedupe(records):
    best = {}
    for r in records:
        if r["year"] is None or not r["id"] or not r["segment"]:
            continue
        key = (r["id"], r["year"])
        if key not in best or (r["gfa"] or 0) > (best[key]["gfa"] or 0):
            best[key] = r
    return list(best.values())


def pick_year(by_year):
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
    for g, lo, hi in GRADES:
        if score is not None and lo <= score <= hi:
            return g
    return None


def label_of(r):
    return r["name"] or r["address"] or f"Building {r['id']}"


def building_row(r):
    return {
        "name": label_of(r), "address": r["address"] if r["name"] else "", "type": r["type"], "segment": r["segment"],
        "score": None if r["score"] is None else int(r["score"]),
        "eui": None if r["eui"] is None else round(r["eui"], 1),
        "ghg": None if r["ghg"] is None else round(r["ghg"]),
        "gfa": None if r["gfa"] is None else round(r["gfa"]),
    }


def core_stats(recs):
    g = Counter(grade(r["score"]) or "none" for r in recs)
    return {
        "buildings": len(recs),
        "scored": sum(1 for r in recs if r["score"] is not None),
        "avg_score": mean(r["score"] for r in recs),
        "median_eui": median(r["eui"] for r in recs),
        "emissions_t": round(sum(r["ghg"] for r in recs if r["ghg"] is not None)),
        "floor_area_sqft": round(sum(r["gfa"] for r in recs if r["gfa"] is not None)),
        "grades": {k: g.get(k, 0) for k in ("A", "B", "C", "D", "none")},
    }


def summarize_data(jur, raw_rows):
    records = dedupe([clean(r) for r in raw_rows])
    if not records:
        raise RuntimeError("no multifamily or university buildings found in the data")
    by_year = defaultdict(list)
    for r in records:
        by_year[r["year"]].append(r)
    year, partial = pick_year(by_year)
    recs = by_year[year]
    seg = {s: [r for r in recs if r["segment"] == s] for s in SEGMENTS}

    def ranked(rs, best=True):
        pool = [r for r in rs if r["score"] is not None and r["eui"] is not None and (r["gfa"] or 0) >= RANK_MIN_SQFT]
        # Leave out the most extreme 2% of EUIs at each end: these are mostly reporting errors.
        euis = sorted(r["eui"] for r in pool)
        if len(euis) >= 50:
            lo, hi = euis[int(len(euis) * 0.02)], euis[int(len(euis) * 0.98) - 1]
            pool = [r for r in pool if lo <= r["eui"] <= hi]
        # Ties on score (common at 100 and 1) go to the larger building.
        key = (lambda r: (-r["score"], -(r["gfa"] or 0))) if best else (lambda r: (r["score"], -(r["gfa"] or 0)))
        return [building_row(r) for r in sorted(pool, key=key)[:10]]

    areas = []
    if any(r["area"] for r in seg["multifamily"]):
        groups = defaultdict(list)
        for r in seg["multifamily"]:
            if r["area"]:
                groups[r["area"]].append(r)
        for a, rs in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:12]:
            areas.append({"area": a, "buildings": len(rs), "avg_score": mean(r["score"] for r in rs), "median_eui": median(r["eui"] for r in rs)})

    trend = []
    for y in sorted(by_year):
        rs = by_year[y]
        mf = [r for r in rs if r["segment"] == "multifamily"]
        un = [r for r in rs if r["segment"] == "university"]
        trend.append({"year": y, "multifamily": len(mf), "university": len(un),
                      "mf_avg_score": mean(r["score"] for r in mf), "mf_median_eui": median(r["eui"] for r in mf)})

    types = Counter(r["type"] for r in recs)
    return {
        "report_year": year,
        "partial_year": partial,
        "segments": {s: core_stats(seg[s]) for s in SEGMENTS},
        "property_types": [{"type": t, "buildings": n, "segment": segment_of(t)} for t, n in types.most_common(8)],
        "most_efficient_mf": ranked(seg["multifamily"], True),
        "least_efficient_mf": ranked(seg["multifamily"], False),
        "universities": [building_row(r) for r in sorted(seg["university"], key=lambda r: -(r["gfa"] or 0))[:10]],
        "top_emitters": [building_row(r) for r in sorted([r for r in recs if r["ghg"]], key=lambda r: -r["ghg"])[:10]],
        "areas": areas,
        "area_label": jur["data"].get("area_label"),
        "trend": trend,
        "source_url": jur["data"].get("source_url"),
        "_records": recs,
    }


# --------------------------------------------------------------------------
# Profiles, overview, main
# --------------------------------------------------------------------------

def incentives_for(jur, programs):
    out = []
    for p in programs:
        where = p.get("where", [])
        if p.get("federal") or jur["slug"] in where or jur["state"] in where:
            level = "federal" if p.get("federal") else ("state" if jur["state"] in where else "local")
            out.append({k: v for k, v in p.items() if k not in ("where", "federal")} | {"level": level})
    order = {"local": 0, "state": 1, "federal": 2}
    out.sort(key=lambda p: (order[p["level"]], 0 if p.get("verified") else 1, p["name"]))
    return out


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def run(fetch=fetch_rows, only=None):
    jcfg = read_json(JUR_CONFIG)
    icfg = read_json(INC_CONFIG)
    os.makedirs(CITY_DIR, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    programs = icfg["programs"]

    summaries, failures = {}, []
    for jur in jcfg["jurisdictions"]:
        prev = read_json(os.path.join(CITY_DIR, f"{jur['slug']}.json")) or {}
        data = prev.get("data")
        if not (isinstance(data, dict) and "segments" in data):
            data = None  # ignore missing or older-format data
        if jur.get("data") and (not only or jur["slug"] in only):
            log(f"- {jur['name']}")
            try:
                s = summarize_data(jur, fetch(jur))
                summaries[jur["slug"]] = s
                data = {k: v for k, v in s.items() if not k.startswith("_")} | {"refreshed_at": now}
            except Exception as exc:
                failures.append(jur["slug"])
                log(f"  ! {jur['slug']} failed, keeping previous data: {exc}")
                if data:
                    data["stale"] = True
        profile = {
            "slug": jur["slug"], "name": jur["name"], "state": jur["state"], "region": jur.get("region"), "type": jur.get("type"),
            "policy": jur["policy"], "policy_verified": jcfg.get("verified"),
            "data": data if jur.get("data") else None,
            "data_link": jur.get("data_link"), "data_note": jur.get("data_note"),
            "incentives": incentives_for(jur, programs), "incentives_verified": icfg.get("verified"),
            "generated_at": now,
        }
        write_json(os.path.join(CITY_DIR, f"{jur['slug']}.json"), profile)

    # Remove profiles for jurisdictions no longer in the config.
    keep = {f"{j['slug']}.json" for j in jcfg["jurisdictions"]}
    for f in os.listdir(CITY_DIR):
        if f.endswith(".json") and f not in keep:
            os.remove(os.path.join(CITY_DIR, f))

    # Overview built from the city files just written (includes kept-from-last-run data).
    rows, all_recs = [], []
    for jur in jcfg["jurisdictions"]:
        p = read_json(os.path.join(CITY_DIR, f"{jur['slug']}.json"))
        d = p.get("data") or {}
        segs = d.get("segments", {})
        mf, un = segs.get("multifamily", {}), segs.get("university", {})
        rows.append({
            "slug": p["slug"], "name": p["name"], "state": p["state"], "region": p["region"], "type": p["type"],
            "kind": p["policy"]["kind"], "law": p["policy"]["law"], "has_data": bool(segs),
            "report_year": d.get("report_year"), "stale": d.get("stale", False),
            "mf_buildings": mf.get("buildings"), "mf_avg_score": mf.get("avg_score"), "mf_median_eui": mf.get("median_eui"),
            "mf_emissions_t": mf.get("emissions_t"), "univ_buildings": un.get("buildings"), "univ_avg_score": un.get("avg_score"),
            "incentives": len(p["incentives"]),
        })
        if jur["slug"] in summaries:
            for r in summaries[jur["slug"]]["_records"]:
                all_recs.append(r | {"city": p["name"]})

    def total(key):
        return sum(r[key] or 0 for r in rows)

    seg_tot = {}
    for s in SEGMENTS:
        grades = Counter()
        for r in rows:
            if r["has_data"]:
                p = read_json(os.path.join(CITY_DIR, f"{r['slug']}.json"))
                grades.update(p["data"]["segments"][s]["grades"])
        seg_tot[s] = {"grades": {k: grades.get(k, 0) for k in ("A", "B", "C", "D", "none")}}
    overview = {
        "refreshed_at": now,
        "policy_verified": jcfg.get("verified"),
        "counts": {
            "jurisdictions": len(rows),
            "beps": sum(1 for r in rows if r["kind"] == "beps"),
            "benchmarking": sum(1 for r in rows if r["kind"] == "benchmarking"),
            "with_data": sum(1 for r in rows if r["has_data"]),
            "mf_buildings": total("mf_buildings"),
            "univ_buildings": total("univ_buildings"),
            "programs": len(programs),
        },
        "segments": seg_tot,
        "jurisdictions": rows,
        "top_emitters": [building_row(r) | {"city": r["city"]} for r in sorted([r for r in all_recs if r["ghg"]], key=lambda r: -r["ghg"])[:10]] if all_recs else [],
    }
    write_json(os.path.join(OUT_DIR, "index.json"), overview)
    log(f"Done: {len(summaries)} data sources refreshed, {len(failures)} kept from last run: {failures}")
    return failures


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="refresh data only for these slugs (profiles are always rebuilt)")
    args = ap.parse_args()
    run(only=set(args.only) if args.only else None)
