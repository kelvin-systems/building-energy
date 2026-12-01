# Kelvin Building Energy Index (v2)

Building-performance pages for kel.vin (Squarespace 7.1), focused on **multifamily housing and universities**:

- **Overview** (`/building-energy`): every jurisdiction Kelvin tracks (53), filterable by law type and searchable, plus multifamily and university report cards, city comparisons and the largest emitters.
- **Jurisdiction page** (`/building-energy/city?city=<slug>`): what the law requires (covered buildings, key dates, penalties); building results for multifamily and university properties where the city publishes data; and the local, state and federal incentives that apply.

```
City open-data portals ──(weekly GitHub Action)──▶ docs/data/*.json on GitHub Pages
config/jurisdictions.json + config/incentives.json ─┘          │
Squarespace code blocks ──── load kbe.js + kbe.css ────────────┘
```

## What updates automatically, and what doesn't

| Content | Source | Updates |
|---|---|---|
| Building statistics (14 jurisdictions) | Each city's official open-data benchmarking disclosure | **Every Monday**, automatically |
| Law summaries (53 jurisdictions) | `config/jurisdictions.json`, checked against official sources | **Manually.** Last verified 2026-12-01 |
| Incentive programs (~50) | `config/incentives.json`, checked against program pages | **Manually.** Last verified 2026-12-01 |

The pages show the "verified" dates, so visitors can see how current the policy and incentive text is. Review both files at least quarterly. Utility rebate amounts change most often, usually in January and July.

### Jurisdictions with building data
New York City, Boston, Cambridge, Philadelphia, Washington DC, Montgomery County MD, Chicago, Seattle, San Francisco, Berkeley, Los Angeles, Orlando, Denver and Kansas City MO.

For each one the pipeline downloads every published year, keeps only multifamily records (ENERGY STAR "Multifamily Housing" and local variants, excluding senior care and hotels) and university records ("College/University", "Residence Hall/Dormitory"), and shows the latest complete year. If the newest year has under 60% of the previous year's filings, it is treated as still in progress and the prior year is shown.

Notes:
- **Denver:** the newest year on Denver's public portal is 2023 data. The pipeline searches Denver's open-data hub each week and switches automatically when a newer dataset is published.
- **Boston** publishes Excel files; the workflow installs `openpyxl` to read them. As of December 2026 Boston's file downloads return a server error, so the pipeline falls back to Boston's datastore API, which currently goes up to 2023 data. When the downloads work again, the 2024 and 2025 files are picked up automatically.
- **Data cleaning:** a site EUI below 10 or above 400 kBtu/ft² (multifamily; 1,000 for universities) is treated as a reporting error, and that building's EUI, ENERGY STAR score and emissions are left out. Rankings only include buildings with a plausible EUI and, where there are 50 or more candidates, leave out the most extreme 2% at each end. Emissions above 25 kg CO₂e/ft² (multifamily) or 60 kg/ft² (university), or with an implausible EUI, are treated as reporting errors and left out.
- The other 39 jurisdictions don't publish downloadable building-level data (or publish only a map or PDF). Their pages show the law and incentives, with a link to whatever the city does publish.

## Adding or editing content

### Change a law summary
Edit the jurisdiction's `policy` block in `config/jurisdictions.json` (`kind` is `beps` or `benchmarking`). Update the top-level `verified` date when you've rechecked everything. Then run the workflow (Actions → *Refresh building energy data* → Run workflow) to republish.

### Add a jurisdiction
Add an entry to `config/jurisdictions.json` with `slug` (lowercase-with-dashes), `name`, `state`, `region`, `type` and `policy`. That's enough for a page with law and incentive information. To add building data, add a `data` block. Copy the closest existing example:

| Portal type | `source` | Example |
|---|---|---|
| Socrata, one dataset with a year column | `socrata` | Chicago, Seattle |
| Socrata, one dataset per year | `socrata_discover` | Montgomery County, Kansas City |
| Socrata, wide format (a column per year) | `socrata_wide` | Berkeley |
| ArcGIS FeatureServer | `arcgis` | Washington DC, Philadelphia |
| ArcGIS Hub, one dataset per year | `arcgis_hub` | Denver |
| CKAN with Excel files | `ckan_xlsx` | Boston |

Field names in `fields` can be one column name, a list of candidates (the first one present is used), `{"sum": [...]}` or `{"field": ..., "scale": ...}`.

Good next candidates: Evanston, San Jose, California statewide (CEC), Massachusetts (LBER), Ann Arbor, Detroit and Reno.

### Add or update an incentive
Edit `config/incentives.json`. Each program has:
- `where`: state codes and/or jurisdiction slugs, or `"federal": true`
- `segments`: `multifamily` and/or `university`
- `status`: `open`, `limited`, `closed` or `check`
- `name`, `admin`, `summary` and `url`
- `verified`: set this to the date you checked the program page. Programs without it show "Amounts not listed; see program."

Only put amounts in `summary` that you've confirmed on the official program page.

## Testing locally
`python3 tests/test_pipeline.py` runs the whole pipeline against fake data. It writes FAKE files into `docs/data`, so don't commit them; run the real workflow afterwards.
`python3 scripts/build_data.py --only boston denver` refreshes just those sources (needs internet access).

## Squarespace
The two code blocks in `squarespace/` haven't changed since v1. They load `kbe.js` and `kbe.css` from GitHub Pages, so publishing new files to the repo updates the live pages.
- Overview: `/building-energy`
- Jurisdiction page: `/building-energy/city`. The jurisdiction comes from `?city=<slug>`; with no slug, the page lists every jurisdiction.

Code blocks need a Squarespace Business plan or higher, and they don't run in the editor preview.

## Day to day
Nothing to do. If a portal is down, that city keeps last week's figures and is marked as stale; everything else still updates. GitHub emails the repo owner if a run fails.
