# Mapping Vancouver's Shops: What Location Explains and What It Misses

Location predicts where shops are. It does not predict which ones sit empty.

A census-tract analysis of Vancouver's street-level retail, testing a location
model against 8,169 ground-floor storefronts the City surveys door to door.

**The finding.** Population density, transit service, commercial zoning and
income together account for 73% of the variation in licence records across
Vancouver's 127 census tracts (negative binomial count model, deviance
explained). Density is the one input that holds in every robustness check.
Zoning and transit both matter but run along the same arterials, and each loses
significance in one check. Income adds nothing detectable (p 0.25). Against which
storefronts the City recorded as vacant, none of the four inputs is significant
(beta-binomial model). Vacancy clusters in Downtown and Strathcona: 15.9% there
against 12.4% elsewhere.

**On the 6 December 2026 correction.** The previous version of this page said
income was the strongest predictor of vacancy (p <0.0001) and that transit added
nothing to presence. Both came from model choices that did not hold up. The
vacancy model was a plain binomial with three times the variance it assumes, so
its p-values were far too small, and the income signal it found disappears when
Strathcona's four tracts are left out. The presence model divided licences,
population and departures all by tract area and capped each input, which builds
a correlation into the data. `docs/data-audit.md` records both, and `models.py`
now defines each model once for every script.

**On an earlier error.** A previous version of this analysis assigned each
commercial zoning polygon to the tract containing its centroid. That put the
1.28 km² Downtown District entirely inside one 0.86 km² tract and left several
downtown tracts reading 0% commercial. Correcting it to a true areal measure
raised the fit of the model used at the time from 0.658 to 0.710. That model has
since been replaced (see above).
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
python3 build.py --check   # lists the eight source files and where to get each
python3 build.py           # runs all seven stages, writes to out/
python3 maup_reaggregation.py   # boundary test, writes data/maup_results.csv
python3 make_web.py        # builds index.html from data/ and template.html
python3 verify_published_figures.py   # every figure in the page vs source
npm i -D playwright @fontsource/lora @fontsource/source-sans-3
node check_rendering.cjs   # every pixel vs the data
node make_og_card.cjs      # rebuilds docs/og-card.png, the link-preview image
```

`make_web.py` and the two verifiers read `data/tracts_v6.gpkg`, which is
committed, so the page can be rebuilt and checked without running the full
pipeline or downloading anything. `build.py` is what regenerates that file from
the original sources.

Until 7 December 2026 that last sentence was not true. `build.py` had no licence
stage: its "where shops are" count came from the storefront survey, so a full
rerun would have replaced every presence figure on the page. The licence stage
is now in `build.py`, using the mapping the published figures were built with.
Run on the committed tract geometry it reproduces the published licence counts
exactly: 7,956 in total, every category, all 127 tracts. A full end-to-end rerun
from the raw census files has not been done since this change.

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
column layout, a five-stop GTFS feed, nine storefronts, nine licences and one
commercial zone. `fixtures/build.py` runs the real `build.py` against them (there
is no second copy of the pipeline) and then checks units, vacancies, occupied
survey units and every licence category in every tract against values worked out
by hand. The licence fixture includes a health licence that must be excluded, a
business holding two licences that must count twice, and one licence outside
every tract that must be dropped.

Until 7 December 2026 `fixtures/build.py` was an old copy of the pipeline that
predated both join fixes and made no assertions, so it tested neither the real
code nor its output.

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
| `build.py` | the pipeline, stages 1 to 7, `raw/` to `out/` (`--raw` and `--out` to point it elsewhere) |
| `models.py` | the presence and vacancy models, defined once and imported by every script below |
| `vacancy_zoning_spatial.py` | prints every model result the page rests on |
| `maup_reaggregation.py` | the boundary (MAUP) test: 22 local areas plus 200 random contiguous re-aggregations at 90, 60 and 40 zones, fixed seed |
| `robustness_checks.py` | MAUP, spatial dependence and sensitivity runs |
| `make_web.py` | builds `index.html` from `data/` and `template.html` |
| `verify_published_figures.py` | re-derives every figure in the page from source and fails on a mismatch |
| `check_rendering.cjs` | drives a real browser and asserts the page draws what the data says |
| `make_og_card.cjs` | rebuilds `docs/og-card.png`, the link-preview image, from the page's own title and map |
| `DESIGN.md` | the creative direction: colour rule, type, map decisions, what the piece deliberately is not |
| `docs/data-audit.md` | the audit record: what was wrong, what changed, what was verified |
| `data/tracts_v6.gpkg`, `data/tracts_corrected.csv` | per-tract results, committed so the page is rebuildable |
| `data/zoning_cells_50m.txt`, `data/zoning_meta.json` | zoning rasterised to 50 m cells, with its metadata |
| `data/maup_results.csv` | one row per boundary-test run, read back by the verifier |
| `data/storefront_licences_2021.csv` | the 2021 storefront licence extract the published counts come from |
| `data/vacant_uc_2021.csv` | the 92 spaces the City recorded as vacant but under construction, from the City API |
| `data/storefront_vacancy_by_year.csv` | survey units and vacancies for every year 2020 to 2026, from the City API |
| `fixtures/` | a miniature of every source file, and a suite that runs the real pipeline on them and checks the output |

The map also exposes its own data: the "Download the data" button writes CSV and
GeoJSON from what the page is already holding, so the published figures and the
downloadable ones cannot drift apart.

## Method notes

- **Presence model.** Negative binomial regression on the count of qualifying
  licence records per tract, with log land area as an offset, on log population
  density, log weekly departures per km², log median household income and
  commercial zoning share. Inputs are uncapped. Standard errors are clustered by
  the City's 22 local areas because the residuals are spatially clustered
  (Moran's I 0.118, p 0.015). Fit is reported as deviance explained.
- **The map index** is descriptive, not the model: density and commercial zoning,
  each against a fixed reference (15,000 people/km², 50% of tract area zoned
  commercial), so scores stay comparable across reruns and if other cities are
  added.
- **Commercial zoning is measured areally**, by `gpd.overlay` of the C, DD,
  FCCDD, CWD, HA, IC, DEOD, MC and FC district schedules against tract polygons.
  `build.py` raises if zoned area ever exceeds a tract's own area, because
  clipping that at 100% is what hid the original error. CD-1 districts are
  excluded: whether each permits retail means reading its own bylaw.
- **Vacancy is modelled as a beta-binomial proportion.** A 26% rate off 38
  units is far noisier than the same rate off 400, so each tract is weighted by
  its units. A plain binomial is not enough: its Pearson dispersion here is 3.1,
  because units on one street empty together. The beta-binomial estimates that
  extra spread. No input is significant (income p 0.074, transit 0.075, density
  0.12, zoning 0.62). Income alone reaches p 0.021, and 0.46 without Strathcona.
- **The storefront join uses `sjoin_nearest`, not `predicate="within"`.** A unit
  sitting exactly on a shared tract boundary matches both tracts under `within`
  and is counted twice; one a fraction of a metre outside every polygon matches
  none. Both occur in this dataset. The pipeline asserts its totals against the
  City's published 8,169 units and 1,081 vacancies.
- **Robustness.** Density stays significant with stop counts in place of
  departures and with Downtown left out. Transit does not survive the stop-count
  version (p 0.11) and zoning does not survive dropping Downtown (p 0.14).
- **MAUP** is tested both ways by `maup_reaggregation.py`. Aggregating to the
  City's 22 local areas lifts fit from 0.73 to 0.88, the expected scale effect.
  Across 200 random contiguous re-aggregations at each of 90, 60 and 40 zones,
  density and zoning stay significant in 84–100% of runs, transit in 40–89%, and
  income in 4–6%, about the chance rate.
- **Which script is current.** `models.py` defines both models.
  `vacancy_zoning_spatial.py`, `maup_reaggregation.py`, `make_web.py` and
  `verify_published_figures.py` all import from it. `robustness_checks.py`
  predates both corrections and runs against `data/tracts_validated.geojson`. It
  is kept only as provenance for the transit-versus-stop-density correlation and
  the income composition bands, which the verifier re-derives independently.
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
  re-derives 146 figures in the published page from `data/tracts_v6.gpkg`,
  `data/maup_results.csv` and the two licence and vacancy files, and fails the
  build on any mismatch. Every phrase it checks must be present and must carry
  the recomputed number, so a figure cannot pass on a string typed once and
  never compared again. The plain-language summary is checked the same way:
  "about three-quarters" and "1 in 8" are tested against the data. It also
  checks the map annotations, the share-preview text in the page head, and
  guards against 33 stale values from superseded versions.
- *Validate changes against the rendered interface.* `check_rendering.cjs`
  drives a real browser and asserts what the page actually draws: every tract
  renders, annotations stay inside the frame on every layer, no annotation
  covers a neighbourhood label or another annotation at desktop or phone width,
  the map starts within the first phone screen, the walkthrough follows the layer
  tabs, evidence starts folded, the scatter links both ways, and nothing
  overflows at phone width.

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
  strip under the legend, a plain-language verdict in the tract card for site
  selection, a water layer so False Creek does not read as missing data, the
  licence time series from 2013, and the standalone scrollytelling version.

## Licence

The code is MIT. The written analysis and the published page are CC BY 4.0. The
source data keeps its own terms, which `LICENSE` sets out in full: Statistics
Canada Open Licence, Open Government Licence &ndash; Vancouver, and TransLink's
attribution requirement.

## Sources

- Statistics Canada, 2021 Census Profile (98-401-X2021007) and 2021 cartographic
  boundary files.
- City of Vancouver Open Data: storefronts inventory, business licences 2013 to
  2024, zoning districts, local area boundaries.
- TransLink static GTFS. *Route and arrival data used in this product or service
  is provided by permission of TransLink.*

The 2021 Census remains the most recent available. 2026 Census population counts
release 10 February 2027 and income 14 July 2027.
