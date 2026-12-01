# Data audit: Vancouver retail map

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
