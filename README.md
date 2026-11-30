# Kelvin Building Energy Index

Kelvin's own building-energy benchmarking pages for Squarespace 7.1, with:

- an **overview page** (headline stats, a sortable and clickable city table, report card, city comparisons, a multifamily spotlight, the largest emitters and property types)
- a **city page** for each jurisdiction (stats, grades, multifamily spotlight, most and least efficient buildings, biggest emitters, year-over-year trend, property types, borough or community-area breakdown)

Every figure is computed by Kelvin from each city's **official open-data benchmarking disclosures**. A GitHub Action refreshes the data every Monday, and the Squarespace pages always show the latest version, so nobody has to edit them by hand.

```
City open-data portals ──(weekly GitHub Action)──▶ docs/data/*.json on GitHub Pages
                                                         │
Squarespace code blocks ──── load kbe.js + kbe.css ──────┘
```

Cities at launch: New York City (LL84), Chicago, Seattle, San Francisco and Los Angeles.

---

## One-time setup (about 20 minutes)

### 1. Put the code on GitHub
1. Create a GitHub account if Kelvin doesn't have one, then create a **new public repository**, e.g. `building-energy`.
2. Upload everything in this folder, including the hidden `.github` folder. The **Add file → Upload files** button works; drag the whole folder in.

### 2. Turn on GitHub Pages
**Settings → Pages → Build and deployment**: Source = *Deploy from a branch*, Branch = `main`, Folder = `/docs`. Save.
Your files will be served at `https://YOUR-GITHUB-USER.github.io/building-energy/`.

### 3. (Recommended) Add a free Socrata app token
This stops the city portals from throttling the weekly download.
1. Sign up at https://evergreen.data.socrata.com/signup (or any city portal). Under **Developer Settings**, create an **App Token**.
2. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**. Name it `SOCRATA_APP_TOKEN` and paste in the token.

### 4. Run the first data refresh
**Actions** tab → *Refresh building energy data* → **Run workflow**. It takes a few minutes. When it turns green, `docs/data/index.json` and `docs/data/cities/*.json` will exist.
Check it worked by opening `https://YOUR-GITHUB-USER.github.io/building-energy/data/index.json` in a browser.

### 5. Build the two Squarespace pages
Code blocks need a Squarespace **Business plan or higher**.

1. **Overview page:** add a page (e.g. URL slug `/building-energy`), add a **Code** block and paste in `squarespace/1-overview-page-code-block.html`.
2. **City page:** add a second page (e.g. `/building-energy/city`). You can hide it from navigation. Add a Code block and paste in `squarespace/2-city-page-code-block.html`.
3. In both snippets, replace `YOUR-GITHUB-USER` and `YOUR-REPO`, and make sure the page paths (`data-kbe-city-page`, `data-kbe-overview-page`) match the URLs you chose.
4. Set the call-to-action link (`data-kbe-cta-url`) to Kelvin's contact or demo page. Delete the `data-kbe-cta-*` lines to hide the banner.

City links look like `/building-energy/city?city=new-york-city`. One Squarespace page serves every city, so new cities appear without creating new pages.

> Code blocks don't run in the Squarespace editor preview. Save, then view the live page to see the result.

---

## Day to day

- **Nothing to do.** The Action runs every Monday. If a city portal is down, that city keeps last week's data and the rest still update.
- **Refresh right now:** Actions → *Refresh building energy data* → Run workflow.
- **See failures:** GitHub emails the repo owner when a run fails. Open the run to see which city had the problem. Usually a dataset was renamed (see below).

## Customising

- **Brand styling:** `docs/kbe.css` follows the Kelvin Brand Guide 2026 and kel.vin. It uses Noto Serif for headings and DM Sans for body text, with the brand palette as variables at the top of the file (`--kbe-ink`, `--kbe-cream`, `--kbe-green`, `--kbe-coral`, `--kbe-blue`, `--kbe-mauve`, `--kbe-ivory`). The A–D grade colours (`--kbe-A` … `--kbe-D`) are deliberately separate from the brand palette. The pages are designed for a white or cream Squarespace section.
- **Wording:** headings and copy live in `docs/kbe.js` (search for the text you want to change).
- **Changes go live** within about 10 minutes of committing (GitHub Pages caching). You never need to edit Squarespace again.

## Adding a city

Any city that publishes benchmarking data on a Socrata portal (the ones with `/resource/xxxx-xxxx.json` APIs) can be added in `config/cities.json`:

1. Find the dataset on the city's open-data portal and note its domain and 9-character ID (from the URL, e.g. `data.cityofchicago.org/d/xq83-jr8c`).
2. Open `https://<domain>/api/views/<id>/columns.json` to see the column names (`fieldName`).
3. Copy an existing entry and map our standard fields (`id`, `name`, `address`, `year`, `type`, `gfa`, `score`, `eui`, `ghg`, `area`) to that city's column names. Use `null` for anything the dataset doesn't have. `id` and `year` are required.
4. Commit, then run the workflow.

Good next candidates: Montgomery County MD, Kansas City MO, Austin, Cambridge MA. Boston and DC publish spreadsheets or ArcGIS data rather than Socrata, so they'd need a small extra adapter.

**If a city renames or replaces its dataset** (they occasionally publish a new one each year), the run logs show `columns not found` or a download error for that city. Update its `dataset` ID or field names in the config.

## How the numbers are calculated

- One record per building per year. Duplicates keep the record with the largest floor area.
- Each city shows its **latest complete reporting year**. If the newest year has under 60% as many filings as the one before, it's treated as still coming in, and the previous year is shown with a note.
- Out-of-range values are excluded: ENERGY STAR scores outside 1–100, site EUI ≤0 or ≥1,000 kBtu/ft², and implausible emissions or floor areas.
- Grades: A 85–100, B 70–84, C 55–69, D 1–54 (the same bands NYC uses for its LL33 building grades).
- "Most/least efficient" rankings only include buildings of 50,000 ft² or more that have an ENERGY STAR score.
- "Multifamily" means the property type contains *multifamily*, *residential*, *apartment* or *residence hall*.
- Emissions are as reported by each city, which may use location-based factors, so cross-city comparisons are indicative.

## Testing without the internet

`python tests/make_sample.py` runs the whole pipeline on **fake** generated data and writes it to `docs/data/`. It's useful for previewing design changes locally (`cd docs && python -m http.server`). **Don't commit that fake data.** Run the real workflow afterwards to overwrite it.

## Files

| Path | What it is |
|---|---|
| `config/cities.json` | List of cities and their dataset/column mappings |
| `scripts/build_data.py` | Downloads and summarises the data (Python standard library only) |
| `.github/workflows/refresh-data.yml` | Weekly schedule + manual run button |
| `docs/kbe.js`, `docs/kbe.css` | The page renderer and styles (served by GitHub Pages) |
| `docs/data/` | Generated data (written by the Action) |
| `squarespace/*.html` | The two snippets to paste into Squarespace code blocks |
| `tests/make_sample.py` | Offline test with fake data |
