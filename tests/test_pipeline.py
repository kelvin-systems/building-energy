"""Offline end-to-end test: fakes every HTTP call so all six source types run without the internet.

    python tests/test_pipeline.py
Writes FAKE data into docs/data/ (handy for previewing the pages). Do not commit that output.
"""
import io
import json
import os
import random
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_data as b  # noqa: E402

rnd = random.Random(7)
TYPES = ["Multifamily Housing"] * 6 + ["College/University", "Residence Hall/Dormitory", "Office", "Hotel", "Senior Living Community"]


def fake_records(n, years):
    out = []
    for i in range(n):
        t = rnd.choice(TYPES)
        gfa = int(rnd.lognormvariate(11, 0.6))
        for y in years:
            eui = round(rnd.lognormvariate(4.2, 0.4), 1)
            out.append({"id": f"B{i}", "name": rnd.choice(["", f"The Linden {i}"]), "addr": f"{rnd.randint(1, 999)} MAIN ST",
                        "year": y, "type": t, "gfa": gfa, "score": rnd.choice([None, rnd.randint(1, 100)]),
                        "eui": eui, "ghg": round(gfa * eui * 0.00006, 1), "area": rnd.choice(["North", "South", "East"])})
    return out


def as_cols(src_fields, rec):
    """Map a fake record onto a source's column names (first candidate for lists)."""
    row = {}
    for std, spec in src_fields.items():
        if not spec:
            continue
        key = {"address": "addr"}.get(std, std)
        val = rec.get(key)
        if isinstance(spec, str):
            row[spec] = val
        elif isinstance(spec, list):
            row[spec[0]] = val
        elif "sum" in spec:
            row[spec["sum"][0]] = val / 2 if val else val
            row[spec["sum"][1]] = val / 2 if val else val
        else:
            row[spec["field"]] = val / spec.get("scale", 1) if val else val
    return row


JUR = {j["slug"]: j for j in json.load(open(b.JUR_CONFIG))["jurisdictions"]}
DATA = {}           # url-ish key -> payload
BYTES = {}


def build_fixtures():
    for slug, j in JUR.items():
        src = j.get("data")
        if not src:
            continue
        t = src["type"]
        if t == "socrata":
            rows = [as_cols(src["fields"], r) for r in fake_records(120, [2022, 2023, 2024])]
            DATA[("soc", src["dataset"])] = rows
        elif t == "socrata_discover":
            DATA[("cat", src["domain"])] = {"results": [
                {"resource": {"id": f"ds{y}-{slug[:3]}", "name": re.sub(r"\^|\$|\\\\d|\(.*?\)", "", src["name_regex"]).replace("(20\\d\\d)", "").strip() and f"{y} " + src["query"].replace("Community", "for Community").strip()}}
                for y in (2021, 2022, 2023)]}
            # make names match the regex exactly
            names = {"data.kcmo.org": "{y} Kansas City Energy and Water Consumption Benchmarking for Community Buildings",
                     "data.montgomerycountymd.gov": "{y} Energy Benchmarking All Sites"}
            for item, y in zip(DATA[("cat", src["domain"])]["results"], (2021, 2022, 2023)):
                item["resource"]["name"] = names[src["domain"]].format(y=y)
                DATA[("soc", item["resource"]["id"])] = [as_cols(src["fields"], r) for r in fake_records(60, [y])]
        elif t == "socrata_wide":
            rows = []
            for r in fake_records(50, [2024]):
                row = as_cols(src["fields"], r)
                for y in (2022, 2023, 2024, 2025):
                    row[f"_{y}_energy_star_score"] = rnd.choice([None, rnd.randint(1, 100)])
                    row[f"_{y}_site_eui_kbtu_ft2" + ("" if y == 2022 else "_")] = round(rnd.lognormvariate(4, .4), 1)
                rows.append(row)
            DATA[("soc", src["dataset"])] = rows
        elif t == "arcgis":
            url = src.get("url") or src["url_template"].format(year=2024)
            DATA[("arc", url)] = [as_cols(src["fields"], r) for r in fake_records(150, [2023, 2024])]
            if src.get("url_template"):
                DATA[("arc", src["url_template"].format(year=2023))] = [as_cols(src["fields"], r) for r in fake_records(140, [2023])]
        elif t == "arcgis_hub":
            DATA[("hub", src["hub"])] = {"features": [
                {"properties": {"title": "Energize Denver 2024 Master Dataset", "url": "https://broken.example/FeatureServer"}},
                {"properties": {"title": "Energize Denver 2022 Final Master Dataset", "url": "https://svc.example/den22/FeatureServer"}}]}
            DATA[("arc", "https://svc.example/den22/FeatureServer/28")] = [as_cols(src["fields"], r) for r in fake_records(100, [2023])]
        elif t == "ckan_xlsx":
            import openpyxl
            res = []
            for y, fname in ((2026, "2026-berdo-data-disclosure-9.30.26.xlsx"), (2025, "2025-reported-energy-and-water-metrics.xlsx")):
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.append(["Data disclosure"])  # junk row before header
                hdr = [v if isinstance(v, str) else (v.get("field") if isinstance(v, dict) else v[0]) for v in src["fields"].values()]
                ws.append(hdr)
                for r in fake_records(90, [y - 1]):
                    row = as_cols(src["fields"], r)
                    ws.append([row.get(h) for h in hdr])
                buf = io.BytesIO()
                wb.save(buf)
                url = f"https://data.boston.gov/dataset/x/resource/{y}/download/{fname}"
                BYTES[url] = buf.getvalue()
                res.append({"url": url})
            # 2024 file: download is broken (as on the live portal), datastore API works; values come back as strings.
            hdr = [v if isinstance(v, str) else (v.get("field") if isinstance(v, dict) else v[0]) for v in src["fields"].values()]
            ds_rows = [{h: (None if as_cols(src["fields"], r).get(h) is None else str(as_cols(src["fields"], r).get(h))) for h in hdr} for r in fake_records(80, [2023])]
            DATA[("ds", "ds2024")] = {"fields": [{"id": "_id"}] + [{"id": h} for h in hdr], "rows": ds_rows}
            res.append({"url": "https://data.boston.gov/dataset/x/resource/ds2024/download/2024-reported-energy-and-water-metrics-1.xlsx", "id": "ds2024", "datastore_active": True})
            res.append({"url": "https://data.boston.gov/x/2024-detailed-data-dictionary.xlsx"})
            DATA[("ckan", src["package"])] = {"result": {"resources": res}}


def fake_get_json(url, **kw):
    u = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(u.query)
    if "/api/views/" in url and url.endswith("columns.json"):
        ds = u.path.split("/")[3]
        rows = DATA.get(("soc", ds))
        if rows is None:
            raise RuntimeError("404")
        cols = sorted({k for r in rows for k in r})
        return [{"fieldName": c} for c in cols]
    if u.path.startswith("/resource/"):
        ds = u.path.split("/")[2].replace(".json", "")
        rows = DATA[("soc", ds)]
        sel = qs["$select"][0].split(",")
        return [{k: r.get(k) for k in sel} for r in rows]
    if "api/catalog" in url:
        return DATA[("cat", qs["domains"][0])]
    if "/api/search/v1/" in url:
        return DATA[("hub", f"{u.scheme}://{u.netloc}")]
    if "datastore_search" in url:
        d = DATA[("ds", qs["resource_id"][0])]
        off, n = int(qs["offset"][0]), int(qs["limit"][0])
        recs = [dict(r, _id=i) for i, r in enumerate(d["rows"])][off:off + n]
        return {"result": {"records": recs, "total": len(d["rows"]), "fields": d["fields"]}}
    if "package_show" in url:
        return DATA[("ckan", qs["id"][0])]
    base = url.split("?")[0]
    if base.endswith("/query"):
        rows = DATA[("arc", base[:-6])]
        off, n = int(qs["resultOffset"][0]), int(qs["resultRecordCount"][0])
        page = rows[off:off + n]
        return {"features": [{"attributes": r} for r in page], "exceededTransferLimit": off + n < len(rows)}
    if base.endswith("den22/FeatureServer"):
        return {"layers": [], "tables": [{"id": 28}]}
    if ("arc", base) in DATA:
        return {"fields": [{"name": k} for k in sorted({k for r in DATA[("arc", base)] for k in r})]}
    raise RuntimeError(f"404 {url}")


def fake_http_get(url, **kw):
    if url in BYTES:
        return BYTES[url]
    raise RuntimeError(f"404 {url}")


if __name__ == "__main__":
    build_fixtures()
    b.get_json = fake_get_json
    b.http_get = fake_http_get
    failures = b.run()
    idx = json.load(open(os.path.join(b.OUT_DIR, "index.json")))
    with_data = [r for r in idx["jurisdictions"] if r["has_data"]]
    print("jurisdictions:", idx["counts"]["jurisdictions"], "| with data:", len(with_data), "| failures:", failures)
    for r in with_data:
        print(f"  {r['slug']:<18} year={r['report_year']} mf={r['mf_buildings']} univ={r['univ_buildings']} mf_score={r['mf_avg_score']}")
    nyc = json.load(open(os.path.join(b.CITY_DIR, "new-york-city.json")))
    print("NYC incentives:", [p["id"] for p in nyc["incentives"]])
    print("Lakewood incentives:", [p["id"] for p in json.load(open(os.path.join(b.CITY_DIR, "lakewood.json")))["incentives"]])
    assert not failures, failures
    assert len(with_data) == 14, len(with_data)
    print("OK")
