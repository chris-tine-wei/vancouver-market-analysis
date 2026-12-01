# What Zoning Reveals About Vancouver's Shopping Streets

Zoning decides where shops can open. Income decides which ones stay.

A census-tract analysis of Vancouver's street-level retail, testing a location
model against 8,169 ground-floor storefronts the City surveys door to door.

**The finding.** Commercial zoning is the strongest predictor of where
storefronts are: alone it explains 59% of the variation, and with density,
transit and income it reaches 71%. Transit adds nothing once zoning is measured
by true areal overlap (p 0.38), and neither does income (p 0.10). Against whether
those storefronts stay occupied, the same inputs explain 13%, and income is the
strongest term in the model (p <0.0001). The two questions want different
variables: the bylaw decides where retail is possible and has no view on whether
it works.

**On an earlier error.** A previous version of this analysis assigned each
commercial zoning polygon to the tract containing its centroid. That put the
1.28 km² Downtown District entirely inside one 0.86 km² tract and left several
downtown tracts reading 0% commercial. Correcting it to a true areal measure
raised the fit from 0.658 to 0.710 and removed transit from the model.
`docs/data-audit.md` documents the audit that found it, and
`verify_published_figures.py` re-derives every number in the published piece
from source so it cannot drift again.

The map is a single HTML file with the data inlined and the geometry drawn as
inline SVG. There is no Mapbox token, no tile server and no build step for the
viewer: open `index.html`, or drop the repository on GitHub Pages, and it runs.
The only network request is the webfont stylesheet; with no connection the page
falls back to Georgia and the system sans and everything else still works.

## Running it

```bash
pip install -r requirements.txt
python3 build.py --check   # lists the seven source files and where to get each
python3 build.py           # runs all seven stages, writes to out/
python3 make_web.py        # builds index.html from data/ and template.html
python3 verify_published_figures.py   # every figure in the page vs source
npm i -D playwright && node check_rendering.cjs   # every pixel vs the data
```

`make_web.py` and the two verifiers read `data/tracts_v6.gpkg`, which is
committed, so the page can be rebuilt and checked without running the full
pipeline or downloading anything. `build.py` is what regenerates that file from
the original sources.

`build.py --check` prints a download URL for anything missing. The pipeline makes
no network calls: Statistics Canada and the City of Vancouver both require a
browser for their bulk files, so sources are fetched once by hand into `raw/` and
everything after that is reproducible offline.

Runtime is a few minutes, most of it streaming the 2.6 GB Census Profile archive
without extracting it.

## Testing

```bash
cd fixtures && python3 build.py
```

(The fixtures ship unpacked in `fixtures/`; nothing to extract.)

`fixtures/raw/` holds a miniature of every source file, matching the real schemas
exactly: three census tracts, a trimmed Census Profile archive with the real
column layout, a five-stop GTFS feed, nine storefronts and one commercial zone.
The pipeline runs against them in seconds, so a schema change or a broken join
surfaces without touching 400 MB of source data.

This caught two bugs during development: the models crashed rather than skipping
when too few tracts met the survey threshold, and HandyDART trips needed
excluding by `route_type` 715 (the fixture has a stop served only by HandyDART,
which must end up with zero departures).

## Validation

`build.py` asserts that tract populations sum to Statistics Canada's published
total for the City of Vancouver, 662,248. If a join silently breaks, that check
fails loudly. It caught a real bug during development: census tract IDs parsed as
floats turn `9330005.00` into `9330005.0`, which drops 26 tracts without raising
anything.

## Files

| File | What it is |
|---|---|
| `index.html` | the map and the full report, one self-contained file, no API key |
| `template.html` | the page with its data placeholders, before the data is injected |
| `build.py` | the pipeline, stages 1 to 7, `raw/` to `out/` |
| `vacancy_zoning_spatial.py` | vacancy, zoning and spatial-regression analysis |
| `robustness_checks.py` | MAUP, spatial dependence and sensitivity runs |
| `make_web.py` | builds `index.html` from `data/` and `template.html` |
| `verify_published_figures.py` | re-derives every figure in the page from source and fails on a mismatch |
| `check_rendering.cjs` | drives a real browser and asserts the page draws what the data says |
| `DESIGN.md` | the creative direction: colour rule, type, map decisions, what the piece deliberately is not |
| `docs/data-audit.md` | the audit record: what was wrong, what changed, what was verified |
| `data/tracts_v6.gpkg`, `data/tracts_corrected.csv` | per-tract results, committed so the page is rebuildable |
| `data/zoning_cells_50m.txt`, `data/zoning_meta.json` | zoning rasterised to 50 m cells, with its metadata |
| `fixtures/` | a miniature of every source file, for running the pipeline in seconds |

The map also exposes its own data: the "Download the data" button writes CSV and
GeoJSON from what the page is already holding, so the published figures and the
downloadable ones cannot drift apart.

## Method notes

- **Scoring** is density and commercial zoning, the two significant terms, each
  against a fixed reference (15,000 people/km², 50% of tract area zoned
  commercial) rather than min-max, so scores stay comparable across reruns and if
  other cities are added. Transit was in this score until the zoning measurement
  was corrected.
- **Commercial zoning is measured areally**, by `gpd.overlay` of the C, DD,
  FCCDD, CWD, HA, IC, DEOD, MC and FC district schedules against tract polygons.
  `build.py` raises if zoned area ever exceeds a tract's own area, because
  clipping that at 100% is what hid the original error. CD-1 districts are
  excluded: whether each permits retail means reading its own bylaw.
- **Vacancy is modelled as a proportion.** A 26% rate off 38 units is far noisier
  than the same rate off 400. Unweighted OLS on the rate gives R² 0.080 with
  income at p 0.35; the binomial GLM gives 0.127 with income at p <0.0001. The
  unweighted version is wrong.
- **The storefront join uses `sjoin_nearest`, not `predicate="within"`.** A unit
  sitting exactly on a shared tract boundary matches both tracts under `within`
  and is counted twice; one a fraction of a metre outside every polygon matches
  none. Both occur in this dataset. The pipeline asserts its totals against the
  City's published 8,169 units and 1,081 vacancies.
- **Spatial dependence** is real here. Moran's I on the OLS residuals is 0.125
  (p 0.014), so spatial lag and error models are fitted alongside. Zoning and
  density hold across all three specifications and transit fails in all three.
- **MAUP** is tested both ways. Aggregating to the City's 22 local areas lifts
  fit from 0.71 to 0.85, the expected scale effect. 200 random contiguous
  re-aggregations at 90, 60 and 40 zones leave the ranking of inputs unchanged,
  with zoning leading at every resolution. Income clears p 0.05 in 4–12% of runs,
  above the chance rate at the finest resolution, so it is treated as a weak real
  effect on presence rather than an artefact.
- **Which script is current.** `vacancy_zoning_spatial.py` is the post-correction
  analysis and is what the published presence, vacancy and spatial-model figures
  come from. `robustness_checks.py` predates the zoning correction and runs
  against `data/tracts_validated.geojson`; it is kept because it is the
  provenance for the transit-versus-stop-density agreement and the income
  composition bands, both of which the verifier re-derives from the corrected
  file independently. Where the two disagree, they disagree in the third decimal.
- **The MAUP re-aggregation script is not in this repository.** The scale and
  zoning tests reported above were run during development and the code was not
  kept. Those two figures are therefore the only published claims here that
  `verify_published_figures.py` does not re-derive from source. Treat them as
  unreplicated until the script is rewritten.
- **Detection floor.** With 82 surveyed tracts this design detects a correlation
  of about 0.31 or stronger. A null here rules out moderate effects, not weak
  ones.

## Design and Iteration Principles

These govern how this project is changed. They are the standing brief for any
session that touches it.

- Treat analytical accuracy, usability and visual design as distinct but complementary disciplines.
- Apply the relevant custom skills in sequence rather than attempting to optimize every aspect simultaneously.
- Inspect the existing implementation before proposing changes.
- Preserve successful design decisions and working functionality from previous iterations.
- Prefer targeted improvements over wholesale redesigns.
- Do not introduce new features unless explicitly requested or approved.
- Never fabricate data, research findings, analytical results or testing outcomes.
- Prioritize clarity over complexity, meaningful interactions over decorative features, and distinctive editorial design over generic AI aesthetics.
- Use the project's `DESIGN.md` and visual references as the source of truth for creative direction, when provided.
- Validate changes against the rendered interface whenever browser testing is available.
- Document significant decisions, limitations and unresolved issues.
- Treat every iteration as a refinement of the product, not an opportunity to rebuild it.

### How these are enforced here

Two of these are machine-checked rather than left to judgment:

- *Never fabricate analytical results.* `verify_published_figures.py`
  re-derives all 67 figures in the published page from `data/tracts_v6.gpkg`
  and fails the build on any mismatch. It also guards against stale values from
  superseded versions reappearing in the prose.
- *Validate changes against the rendered interface.* `check_rendering.cjs`
  drives a real browser and asserts what the page actually draws: every tract
  renders, annotations stay inside the frame on every layer, the reading levels
  open progressively, the scatter links both ways, and nothing overflows at
  phone width.

Run both after any change. Neither is optional.

### Open items

- **The contents rail is shorter than it was.** Enlarging the map meant the
  sticky column had to give something back on a 900px-tall screen, and the rail
  gave it. It still scrolls and still tracks the current section, but shows
  about four entries at once instead of seven. `DESIGN.md` §10 records the
  trade in case it should be reversed.
- **The Mapbox token is gone** along with Mapbox itself; the map is inline SVG
  and needs no key. Nothing to restrict any more.
- **Still unbuilt:** arrow-key movement between adjacent tracts, a distribution
  strip under the legend, a site-selection tool, and the standalone
  scrollytelling version.

## Licence

The code is MIT. The written analysis and the published page are CC BY 4.0. The
source data keeps its own terms, which `LICENSE` sets out in full: Statistics
Canada Open Licence, Open Government Licence &ndash; Vancouver, and TransLink's
attribution requirement.

## Sources

- Statistics Canada, 2021 Census Profile (98-401-X2021007) and 2021 cartographic
  boundary files.
- City of Vancouver Open Data: storefronts inventory, zoning districts, local
  area boundaries.
- TransLink static GTFS. *Route and arrival data used in this product or service
  is provided by permission of TransLink.*

The 2021 Census remains the most recent available. 2026 Census population counts
release 10 February 2027 and income 14 July 2027.
