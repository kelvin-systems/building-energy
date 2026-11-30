"""Run the full pipeline on synthetic rows (no network) to test processing and the front end.

    python tests/make_sample.py
Writes sample output into docs/data/ exactly like a real run. The numbers are FAKE.
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_data  # noqa: E402

TYPES = ["Multifamily Housing", "Office", "K-12 School", "Hotel", "Non-Refrigerated Warehouse",
         "Retail Store", "Hospital (General Medical & Surgical)", "College/University", "Worship Facility"]
STREETS = ["Main St", "Broadway", "Park Ave", "Lake Shore Dr", "Market St", "Pine St", "Wilshire Blvd", "5th Ave"]
AREAS = {"new-york-city": ["MANHATTAN", "BROOKLYN", "QUEENS", "BRONX", "STATEN ISLAND"],
         "chicago": ["LOOP", "NEAR NORTH SIDE", "LAKE VIEW", "HYDE PARK", "WEST TOWN"]}
SIZES = {"new-york-city": 2600, "chicago": 900, "seattle": 700, "san-francisco": 500, "los-angeles": 1200}


def fake_fetch(city):
    rnd = random.Random(city["slug"])
    f = city["fields"]
    rows = []
    n = SIZES[city["slug"]]
    for i in range(n):
        t = rnd.choices(TYPES, weights=[45, 15, 8, 5, 6, 5, 2, 2, 3])[0]
        gfa = int(rnd.lognormvariate(11.2, 0.7))
        for year in (2022, 2023, 2024):
            if year == 2024 and rnd.random() < 0.1:
                continue
            score = rnd.choice([None, None] + list(range(1, 101)))
            eui = round(rnd.lognormvariate(4.1, 0.45), 1)
            r = {
                f["id"]: str(100000 + i),
                f["year"]: str(year),
                f["address"]: f"{rnd.randint(1, 2999)} {rnd.choice(STREETS)}".upper(),
                f["type"]: t,
                f["gfa"]: str(gfa),
                f["score"]: "Not Available" if score is None else str(score),
                f["eui"]: str(eui),
                f["ghg"]: str(round(gfa * eui * 0.00006, 1)),
            }
            if f.get("name"):
                r[f["name"]] = rnd.choice(["", f"The {rnd.choice(['Ashford','Belmont','Carlyle','Dorset','Everly'])} {rnd.randint(1,99)}"])
            if f.get("area"):
                r[f["area"]] = rnd.choice(AREAS[city["slug"]])
            rows.append({std: r.get(src) for std, src in f.items() if src})
    return rows


if __name__ == "__main__":
    build_data.run(fetch=fake_fetch)
