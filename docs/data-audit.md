# Data audit: Vancouver retail map

# Third audit, 7 December 2026: spot checks against official sources

A spot-check validation, not a full rebuild. It checked the committed data
against the bodies that publish it, and checked that the pipeline can produce
the published numbers.

### What matched official sources exactly

| check | source | result |
|---|---|---|
| 2021 survey units and vacancies, by category | City of Vancouver open data API, `storefronts-inventory`, year 2021 | 8,169 units; 989 "Vacant" + 92 "Vacant UC" = 1,081. Matches. |
| population, land area, median household income, tract 9330024.00 (Dunbar) | Statistics Canada 2021 Census Profile | 6,007; 1.70 km²; $123,000. Matches. |
| same, tract 9330058.00 (Downtown Eastside) | same | 4,151; 1.09 km²; $32,000. Matches. |
| same, tract 9330059.10 (Granville St, Downtown) | same | 7,089; 0.20 km²; $72,000. Matches. |
| licence counts from the committed licence extract | `data/storefront_licences_2021.csv` | 7,956 in total, every category, all 127 tracts. Matches. |
| model convergence | `models.py` | 25 of 25 fits converged. |

Not covered by this spot check: transit departures, zoning areas, and a full
rebuild from the raw census archive.

### Defect: the pipeline could not produce the published licence counts

`build.py` had no licence stage. Its `biz` column was occupied consumer units
from the storefront survey, a different measure: 7,088 occupied units at most,
against 7,956 licences. A full rerun would have replaced every presence figure
on the page. The published counts came from
`2026-11-27-validate-against-businesses.py`, outside the repository, with health
licences removed in a later step.

**Fix.** `build.py` now has a licence stage with the same type mapping. On the
committed tract geometry it reproduces every published count exactly. The survey
count is kept under its own name, `shop_units`, so the two cannot be confused.

### Defect: the fixture suite tested an old copy of the pipeline

`fixtures/build.py` was a separate copy of the pipeline that predated both join
fixes (`sjoin_nearest` for storefronts, the areal zoning overlay) and made no
assertions. It showed the old code did not crash; it tested neither the real
code nor its output.

**Fix.** `fixtures/build.py` now runs the real `build.py` against the fixture
files and checks nine columns in every fixture tract against hand-worked values.
A planted error (one food licence relabelled as health) fails it.

### Wording: a licence is not always a separate business

347 licence records in the extract repeat the business name and address of
another, 341 of them inside the city's tracts. They are mostly one business
holding two licence types, such as a gas station that also sells groceries.
Counted once per business there are 7,615 in the tracts, not 7,956. Refitted,
nothing changes: deviance explained 0.72 instead of 0.73, and every factor keeps
its significance. The page called these counts "businesses" in seven places; it
now says licences, and says that some businesses hold two.

### Disclosure: "Vacant" includes spaces under construction

The City's 1,081 vacant units include 92 recorded as "Vacant UC", under
construction. The page did not say so. Without them citywide vacancy is 12.1
percent, Downtown and Strathcona 14.9 against 11.2 elsewhere, and no factor
becomes significant. The page now says so, and `data/vacant_uc_2021.csv` keeps
the 92 locations from the City API so the verifier can recompute it.

### Retracted claims still in the share preview

The page's meta description and Open Graph text, and the link-preview image
`docs/og-card.png`, still said "Income decides which ones stay" and featured the
Granville Island zoning artefact. These are what LinkedIn shows when the link is
shared. They sat outside the text the verifier scanned. Fixed, the image is now
rebuilt from the page by `make_og_card.cjs`, and the verifier scans the page head.

### "2021 was a pandemic year": now checked, not asserted

The page said 2021 vacancy was elevated without showing it. The City's
published storefront data runs from 2020 to 2026, and 2021 is its highest year:

| year | units | vacant incl. under construction |
|---|---|---|
| 2020 | 8,205 | 11.9% |
| 2021 | 8,169 | 13.2% |
| 2022 | 8,384 | 12.9% |
| 2023 | 8,753 | 12.1% |
| 2024 | 9,107 | 11.1% |
| 2025 | 9,412 | 11.2% |
| 2026 | 9,610 | 10.5% |

`data/storefront_vacancy_by_year.csv` keeps these counts and the verifier checks
the claim. The 2026 survey also means the vacancy half of this analysis could be
rerun on current data; income and population would still be 2021 until the
2026 Census releases.

### Noted, not changed

The presence model clusters its standard errors on 22 local areas. With that few
clusters the errors can still run slightly small. Zoning, at p 0.037, is close to
the line, which is why it is graded moderate evidence.

---


# Second audit, 6 December 2026: the models

The first audit (below) checked that every number on the page matched the data.
This one checked whether the models behind those numbers were the right ones.
Two were not, and between them they carried most of the published argument.

### Vacancy: the binomial model understated its uncertainty

**What was wrong.** Vacancy was fitted as a plain binomial: vacant units out of
units surveyed, as if each unit were an independent coin flip. Units on one
street are not independent. A block that loses its anchor tenant empties
together. The Pearson dispersion of the binomial fit is 3.1, three times what
the model assumes, so its standard errors were too small by a factor of about
1.8 and its p-values far too small.

**Fix.** A beta-binomial model, which estimates that extra spread
(`models.fit_vacancy`).

| | binomial (published) | beta-binomial |
|---|---|---|
| income | p <0.0001 | p 0.074 |
| transit | p 0.039 | p 0.075 |
| density | p 0.034 | p 0.12 |
| zoning | p 0.32 | p 0.62 |

No input is significant. Inputs are now on natural log scales and uncapped, as
in the presence model below.

**Where the income signal comes from.** On its own, income reaches p 0.021.
Leave out Strathcona's four surveyed tracts and it is p 0.46. Leaving out one
local area at a time in the full model, dropping Strathcona shrinks the income
coefficient by two-thirds and dropping Downtown by about a fifth (p 0.25), while
dropping any one of four others (Dunbar-Southlands, Hastings-Sunrise, Marpole,
Victoria-Fraserview) tips it just under p 0.05. Outside Downtown and Strathcona
the income quartiles run 10.6, 12.3, 15.2 and 10.6 percent vacant. The published
15.8 versus 10.9 percent quartile gap is real in the pooled counts, but six of
the 21 tracts in the poorest quartile are in those two neighbourhoods.

**What the page now says.** Location does not predict which storefronts sit
empty. Vacancy clusters in Downtown and Strathcona: 15.9 percent there against
12.4 percent elsewhere, 29.5 percent of empty units from 24.6 percent of the
surveyed stock.

### Presence: a shared denominator and capped inputs

**What was wrong.** The presence model was OLS on log(licences per km²) against
population per km² and departures per km², each capped at a fixed reference
(20 tracts at the density cap). Three of the variables shared tract area as a
denominator, and census tracts hold similar populations by design, so log area
alone explained 41 percent of the outcome before any real input entered.
Capping a regressor also discards the variation at the top of its range.

**Fix.** Negative binomial regression on licence counts with log land area as
an offset and uncapped log inputs (`models.fit_presence`). Standard errors are
clustered by local area because residuals are spatially clustered (Moran's I
0.118, p 0.015).

| | OLS (published) | negative binomial, clustered |
|---|---|---|
| fit | R² 0.710 | deviance explained 0.728 |
| density | p <0.001 | p <0.001 |
| transit | p 0.38 | p 0.0004 |
| zoning | p <0.001 | p 0.037 |
| income | p 0.10 | p 0.25 |
| zoning alone | 0.587 | 0.579 |
| transit alone | (not reported) | 0.583 |
| density alone | 0.505 | 0.530 |

Transit is no longer a null. Zoning is no longer clearly the strongest single
factor: zoning and transit tie on their own. Robustness checks show the two
share their signal. With stop counts in place of departures transit falls to
p 0.11; without Downtown zoning falls to p 0.14. Density holds in both.

### MAUP: the script was missing, now rebuilt

`maup_reaggregation.py` re-runs the boundary test on the new model with a fixed
seed and writes every run to `data/maup_results.csv`, which the verifier reads.
Local areas: fit 0.88. Random contiguous re-aggregation, share of 200 runs
significant at p <0.05:

| zones | median fit | density | zoning | transit | income |
|---|---|---|---|---|---|
| 90 | 0.75 | 100% | 100% | 89% | 4% |
| 60 | 0.77 | 98% | 99% | 50% | 6% |
| 40 | 0.80 | 88% | 84% | 40% | 4% |

### Smaller corrections

- The vacancy-layer annotation on Dunbar St read "despite the city's highest
  incomes". That tract ranks 4th of 127. It now states its median income,
  $123,000. Annotations are injected as data, outside the prose the verifier
  scanned, which is how it escaped; the verifier now checks them.
- The zoning-layer annotation pointed at the Johnston St tract on Granville
  Island, which the report itself calls a measurement artefact. It now points at
  Granville St downtown, 89 percent zoned.
- The model-error layer, its table and its counts now use the count model: 29 of
  127 tracts within 20 percent of fitted (was 25), 8 at twice or more (was 23),
  39 at half or less (was 18).
- The stop-density sentence said swapping stops for departures "gives the same
  answer". Under the count model it does not (transit p 0.11), and the page now
  says so.
- Transit moved from the olive colour family to terracotta and income from slate
  to olive, because the colour rule follows which question a variable answers
  (DESIGN.md §2).
- A stale copy of the reading-depth, quiz and glossary JavaScript sat inside the
  `<style>` element. It never ran, but the CSS parser read it as a broken
  selector and dropped the `.tour` rule that followed, so the walkthrough had no
  box. Removed.

### The verifier could not fail on a changed number

`verify_published_figures.py` checked that each expected phrase, such as
"127 census tracts", appeared in the page. It recomputed the value but never
compared it with the phrase; the value appeared only in the failure message. A
check also passed if any one of its alternative phrases matched. Now every
phrase must be present and must contain the recomputed number. Planted errors
were used to confirm it fails: a changed p-value in the lede, a changed fit in
a table, a changed count repeated in three places, and the old Dunbar
annotation all fail the build.

### Not changed

The descriptive figures in the first audit below still reconcile, and the
take-up table is unchanged. The zoning measurement, storefront join and survey
totals were not revisited.

---

# First audit, 30 November 2026

Every number that appears in the published piece, recomputed from source and
checked against what is on the page. Run 30 November 2026.

Two real defects found and fixed. One claim found to be overstated. Everything
else reconciles.

---

## Defect 1: a storefront counted twice

**What was wrong.** The city's 2021 storefront survey was aggregated to a 110 m
grid before being joined to census tracts. One grid cell sat exactly on the
boundary between tracts 9330017.02 and 9330017.03, so `predicate='within'`
matched it to both and its 11 units and 2 vacancies were counted twice. A second
cell fell a fraction of a metre outside every tract polygon and was dropped,
losing 7 units.

| | units | vacant |
|---|---|---|
| City of Vancouver published | 8,169 | 1,081 |
| shipped map | 8,173 | 1,083 |
| after fix | **8,169** | **1,081** |

**Fix.** `sjoin_nearest` with a deduplication on cell index, so every cell lands
in exactly one tract and nothing is orphaned. Two tracts change: 9330017.03
loses 11 units and 2 vacancies, 9330025.00 gains 7 units.

**Effect on conclusions.** Negligible. Citywide vacancy moves 13.3% to 13.2%,
vacancy pseudo R² 0.121 to 0.123. No coefficient changes sign or significance.

---

## Defect 2: commercial zoning was assigned to the wrong tracts

**What was wrong, and it was material.** Each commercial zoning polygon was
assigned whole to the single tract containing its centroid. For the 181 small
C-zone polygons that is harmless, since they are about 100 m across and sit well
inside one tract. For the large district polygons it is badly wrong. The
Downtown District polygon is 1.28 km², spans most of the downtown peninsula, and
was dumped entirely into one 0.86 km² tract.

The result was impossible values, hidden by a `clip(upper=100)`:

| tract | land area | zoned m² assigned | implied share |
|---|---|---|---|
| 9330049.03 Fairview | 0.253 km² | 1,021,078 | **404%** |
| 9330059.11 Downtown | 0.860 km² | 1,280,093 | 149% |
| 9330049.02 Fairview | 0.851 km² | 1,013,966 | 119% |
| 9330059.17 Downtown | 0.566 km² | 640,689 | 113% |

And the mirror image of the same error: several Downtown tracts were shipped at
**0.0% commercial zoning**. Downtown Vancouver. On a published map.

**Fix.** Re-fetched all 1,637 zoning polygons from the City of Vancouver open
data portal, filtered to the nine retail-permitting district categories (C, DD,
FCCDD, CWD, HA, IC, DEOD, MC, FC, which reproduces the original 213 polygons
exactly), and rasterised them to 50 m cells by point-in-polygon across all rings
so holes are respected and overlapping polygons are not double counted. Cells
are then joined to tracts. Total commercial area is conserved at 8.43 km² inside
the city, no tract exceeds 100%, and the maximum is 91.7%.

**Effect on conclusions. This changes the story.**

| | shipped | corrected |
|---|---|---|
| density + transit | 0.614 | 0.614 |
| + income | 0.618 | 0.618 |
| + commercial zoning | 0.658 | **0.710** |
| zoning alone | 0.239 | **0.587** |
| transit p | 0.0012 | **0.38** |
| income p | 0.33 | 0.098 |

Commercial zoning alone now explains 0.587, nearly as much as all four inputs
together. And once zoning is measured properly, **transit stops mattering**
(p 0.38). That is not a loss. It is a cleaner finding: commercial zoning follows
the arterials the buses run on, so the apparent transit effect in the shipped
version was zoning showing through a broken measurement.

Under spatial regression the pattern holds. Moran's I on residuals falls from
+0.158 (p 0.003) to +0.125 (p 0.014). Fits become 0.710 OLS, 0.716 spatial lag,
0.709 spatial error. Income reaches p 0.047 under the spatial error
specification.

Vacancy model, corrected: pseudo R² 0.127. Income −0.0114 p<0.0001 remains the
strongest term by a wide margin. Transit moves to +0.0049 p 0.039 and commercial
zoning to −0.0019 p 0.32.

---

## Overstated claim: "the highest household income in the city"

The Dunbar passage reconciles arithmetically. It describes a local area, not a
tract, and 29 of 136 units is exactly what the pre-fix join produced for
Dunbar-Southlands.

Two problems with it anyway:

1. **The lead is inside the noise.** Dunbar-Southlands sits at $122,469 against
   Shaughnessy at $122,147. A gap of $322, or 0.3%. These are population-weighted
   means of tract medians, which is not a median of anything, and the piece
   already says so. Calling Dunbar "the highest household income in the city" on
   a $322 lead is a stronger claim than the data supports.
2. **The figures shift after the join fix.** 29 of 143, not 29 of 136. 20.3%
   rather than 21.3%, CI 14.5 to 27.6. And the stated income should be $122,000.

Suggested rewrite: one of the two highest-income areas in the city, about
$122,000, running 20.3% vacant.

---

## MAUP checks, recomputed

The scale effect holds and strengthens. 127 tracts give 0.710, the City's 22
local areas give 0.851.

The zoning-effect table moves, and one sentence in the piece now needs changing:

| | median R² | 5th to 95th | income significant | was published |
|---|---|---|---|---|
| 90 zones | 0.72 | 0.68 to 0.76 | 12% of runs | 0.64 / 2% |
| 60 zones | 0.75 | 0.69 to 0.81 | 9% of runs | 0.69 / 5% |
| 40 zones | 0.80 | 0.70 to 0.86 | 4% of runs | 0.75 / 3% |

The piece currently says income clears p 0.05 in "2 to 5 percent of random
zonings, which is the rate you would expect by chance." With corrected zoning it
is 4 to 12 percent. At the finest resolution that is above the chance rate, so
the honest reading is weaker than the current text: income is a weak effect that
is sometimes detectable, not an artefact that never appears.

---

## Everything that checked out

| claim | published | recomputed |
|---|---|---|
| census tracts | 127 | 127 |
| storefront units surveyed | 8,169 | 8,169 ✓ after fix |
| tract populations sum to StatCan CSD total | 662,248 | 662,248 |
| median of tract median incomes | $87,000 | $87,000 |
| income-weighted index R² | 0.41 | 0.410 |
| density alone R² | 0.51 | 0.505 |
| density + transit R² | 0.61 | 0.614 |
| income lift on fit | 0.004 | 0.004 |
| income alone on vacancy | 10% | 10% |
| poorest income quartile vacancy | 15.8% (14.2–17.6) | 15.8% (14.2–17.6) |
| richest income quartile vacancy | 11.0% (9.7–12.4) | 10.9% (9.6–12.4) |
| income vs storefronts, citywide ρ | −0.39 | −0.389 |
| ρ within mid-density tracts | −0.05 | −0.047 |
| ρ within high-density tracts | −0.12 | −0.124 |
| tracts in vacancy model | 82 | 82 |
| median 95% CI half-width | ±7 points | ±7.0 points |
| detectable correlation at n=82 | 0.31 | 0.31 |
| departures vs stop density ρ | 0.91 | +0.907 |
| tracts capped at 100 on density | 20 | 20 |
| tracts capped at 100 on transit | 8 | 8 |

Strathcona's $32,000 median household income, which looked wrong, was confirmed
against the City's own Strathcona profile in an earlier pass. Tract 9330058.00 is
the Downtown Eastside.

---

## What is still approximate, stated plainly

- **The storefront survey is corridor-based.** The city walks commercial streets,
  not the whole city. Licence counts cover everywhere. The two datasets are not
  comparable at tract level and the piece should keep saying so.
- **The zoning raster is 50 m.** Total area is accurate to about 0.5%. Tract-level
  shares carry a little more error than that near boundaries.
- **CD-1 districts are excluded.** 900+ site-specific comprehensive development
  polygons may or may not permit retail, and resolving each one means reading
  individual bylaws. Excluding them is defensible and it is a choice, not a fact.
- **2021 was a pandemic year.** Licence counts were depressed, probably unevenly.
- **The GTFS feed is 2026** against 2021 census and survey, because no 2021
  TransLink feed is publicly archived. Stop density, which is structural, agrees
  with departure frequency at ρ +0.907.
- **Neighbourhood income is a population-weighted mean of tract medians.** Not a
  median. Labelled as such on the page.
- **The model predicts presence, not profitability.** It says nothing about rent.

## Sources

- Statistics Canada, 2021 Census Profile, 98-401-X2021007, census tract level, and
  2021 cartographic boundary files
- City of Vancouver open data, `storefronts-inventory`, 2021 wave
- City of Vancouver open data, `zoning-districts-and-labels`, retrieved 30 Nov 2026
- City of Vancouver open data, business licences, 2021
- TransLink static GTFS, feed 26JUN_20260814
