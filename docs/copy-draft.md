# Public-facing copy — final draft

Measured, corridor-review tone, with the evidence back in. Every figure is
re-derived from `data/tracts_v6.gpkg`; the two items needing an outside source
are listed at the end.

---

## Title and deck

> # What Zoning Reveals About Vancouver's Shopping Streets
> ### Where business licence records cluster, and where storefronts stood vacant in the City's March 2021 inventory

## Standfirst

> 7,956 licence records · 8,169 inventoried storefronts · 127 census tracts · City of Vancouver, 2021

## Opening

Commercial zoning had the strongest individual relationship with business licence
density of the four factors I tested across Vancouver's 127 census tracts. On its
own it accounts for **59%** of the variation in licence records per square
kilometre. Population density, the next strongest, accounts for 51%. All four
factors together reach 71%.

I expected household income to matter most, and weighted it accordingly when I
started. It came last for this question — p 0.10, improving the fit by 0.004. It
turned out to be far more informative when I asked a different one: where did the
City record a higher share of vacant storefronts? There, income is the strongest
term in the model, at p below 0.0001.

That split is the finding this piece is built around. Zoning tells you where a
shop can open. Income tells you something about whether it stays.

> **13.2% recorded vacant.** The City recorded 1,081 of 8,169 inventoried
> ground-floor units as vacant along surveyed commercial streets in March 2021.

## Two ways to look at the same street

To map where businesses cluster, I used City of Vancouver business licence
records issued in 2021 for food and drink, retail, personal care and bank
branches. Health services are excluded: a physiotherapy clinic is not a shop in
the sense this piece means. That leaves 7,956 qualifying records, which I divided
by tract land area. The licence data covers all 127 tracts.

To map vacancy, I used the City's ground-floor storefront inventory, which City
staff compile by visual inspection of ground-floor commercial retail units. The
City runs it every spring, in March or April, and the 2021 wave was completed in
March. It reached 105 tracts. The map
shades the 82 with at least 20 inventoried units and shows coverage separately
for the rest. Each unit counts once, regardless of size.

Both are 2021 observations. A current leasing assessment would need updated
availability, leasable floor area and asking rents, none of which this dataset
carries.

---

## What the analysis found

### Commercial zoning is a useful first layer for a corridor review

Tracts with more land in the selected commercial zoning districts had more
qualifying licence records per square kilometre, and the relationship is close:
across all 127 tracts the two rank-correlate at **0.92**. Of the 41 tracts with
at least 10% of their area in those districts, none falls below the citywide
median of 59 records per square kilometre. Adding population density to zoning
lifts the fit from 0.59 to 0.70.

For a corridor review, those two layers put a street in citywide context quickly,
and the zoning layer is a free download. At a specific address, the parcel's own
zoning and the space actually built for retail determine what can be considered.

One honest comparison, since it is the obvious question: density, transit and
income together reach 0.62, slightly ahead of zoning alone. Zoning wins as a
single variable, not against the other three combined.

### Correcting the zoning layer changed how I read transit

In an early version I assigned each zoning polygon to the tract containing its
centre. That put a 1.28 km² downtown district entirely inside a 0.86 km² tract,
produced one tract reading 404% commercial that a clip at 100% was quietly
hiding, and left several downtown tracts reading zero. The error overstated
zoning in some tracts and understated it in others.

I rebuilt the layer to allocate zoned land across tract boundaries, rasterising
the districts to 50 metre cells. The fit rose from 0.658 to 0.710. And transit,
which had looked significant at p 0.0012 under the broken measure, fell to
**p 0.38** — little evidence of a separate relationship between scheduled
departures and licence density.

Commercial zoning and bus service often follow the same main streets, which makes
their contributions difficult to distinguish at this scale. There is also a
timing difference: the transit layer uses a 2026 schedule while the licence and
storefront data are from 2021. Rerunning with stop density, which barely changes
year to year, gives the same answer; the two measures correlate at 0.91.

### Higher-income tracts generally had lower recorded vacancy

I compared vacant counts with the number of units inventoried in each tract. A
vacancy rate based on 38 units carries less information about the broader pattern
than the same rate based on 400, so I fitted a grouped binomial model weighted by
inventory count, including zoning, population density and transit service
alongside household income. Unweighted, the fit is 0.080 and income lands at
p 0.35. Weighted, the fit is **0.127** and income lands **below 0.0001**. The
unweighted version is the wrong tool for a proportion, and I report both so the
choice is visible.

Across the 82 tracts with at least 20 inventoried units, the poorest quartile by
income — 21 tracts, $32,000 to $71,000, 1,851 units — had **15.8%** of units
recorded vacant. The richest quartile — 21 tracts, $93,000 to $143,000, 1,939
units — had **10.9%**. Just under five points apart.

Note the scale of what this model does not reach. The same four factors account
for 71% of the variation in where licence records are and 13% of the variation in
whether storefronts sit empty. Location answers one question well and the other
poorly.

Dunbar-Southlands shows where the wider pattern breaks down locally. In the
March 2021 inventory, 29 of 143 units (20.3%) were recorded vacant across the
tracts grouped under Dunbar-Southlands. In the Grandview-Woodland grouping, 39 of
458 (8.5%) were recorded vacant. Dunbar-Southlands had the higher
household-income measure. The intervals do not overlap, so the difference is
real. Income is a tendency across 82 tracts, not a property of any one street,
and I would not use it to judge a single address.

One more caution on reading income. Citywide, income and licence density
correlate at −0.39, which looks like shops avoiding wealth. Within comparable
density bands that falls to −0.05. Vancouver's higher-income tracts are its
lower-density ones, and density is what drives record counts, so the citywide
figure is composition rather than a real effect. Reporting it on its own would
have been wrong.

### Commercially zoned land can contain very different kinds of space

About 92% of the Fairview tract around Johnston Street and Granville Island fell
within the selected commercial zoning districts. Those districts include marina
space, studios and other uses alongside retail premises. The March 2021
storefront inventory recorded just two units in that tract.

This matters when comparing licence records per square kilometre **of zoned
land** rather than of tract area — the first asks whether a permission was taken
up, the second mostly reports how much of the tract is houses. Across the 55
tracts carrying at least 0.05 km² of commercial zoning, the median is 1,010
records per square kilometre of zoned land. The Johnston Street tract sits
lowest, at 196, and that is a measurement artefact rather than an opportunity.

The other tracts near the bottom of that list are mostly already more vacant than
the city average. On East Hastings in Strathcona, 23.4% of inventoried units were
recorded vacant. Where that pattern holds, the floorspace exists and some of it
is unused, which points at demand rather than permission.

To assess whether a corridor has room for more shops, I would check parcel
permissions, built retail floor area and current availability before concluding
anything from a tract-level figure.

### Some established shopping streets exceeded the model's estimates

Only 25 of 127 tracts land within 20% of their fitted licence density.
Twenty-three carry at least twice the fitted value and eighteen carry less than
half.

One tract along Commercial Drive had 130 qualifying licence records issued in
2021, or about 195 per square kilometre, against a fitted density of about 40 —
4.8 times the estimate. Tracts along West Broadway and Main Street came in 6.0
and 4.5 times above their fitted values.

A shopping street can concentrate activity along a narrow strip inside a much
larger tract, and a tract-wide model averages that strip together with the
surrounding area. Shops also cluster near other shops, which none of these four
factors measure. The result is systematic rather than random: the model
underestimates commercial strips and overestimates evenly zoned districts.

Large gaps between observed and fitted density give me a place to start looking.
At street level I would check how much frontage is devoted to retail and how
continuously those storefronts line the corridor.

---

## How I checked the results

### Nearby tracts can share conditions

Moran's I on the model residuals is **+0.125**, significant at p below 0.02, so
the residuals are spatially clustered and an ordinary regression understates its
standard errors. I refitted the model two further ways.

| | Ordinary | Spatial lag | Spatial error |
|---|---|---|---|
| Population density | +0.019 (p 0.00) | +0.017 (p 0.00) | +0.018 (p 0.00) |
| Transit service | +0.004 (p 0.38) | +0.004 (p 0.42) | +0.006 (p 0.19) |
| Household income | −0.010 (p 0.10) | −0.009 (p 0.10) | −0.012 (p 0.05) |
| Commercial zoning | +0.025 (p 0.00) | +0.023 (p 0.00) | +0.023 (p 0.00) |
| Fit | 0.710 | 0.716 | 0.709 |

Zoning and population density hold their positive relationships across all three
specifications. The evidence for a separate transit relationship stays limited in
all three. Household income is the only term that moves, reaching the edge of
significance under the spatial error model. The defensible statement is that
income is never a positive predictor of licence density, and that depending on
specification it is either negligible or weakly negative.

### Boundaries affect the comparison

I also grouped the tract data into the City's 22 local areas. The fit rises from
**0.710 to 0.848** at that scale, while the ordering of the four factors stays
the same. Aggregation changes what the model can see: larger units average out
noise, so a local-area result can describe a broad pattern while smoothing over
differences between shopping streets inside it.

### The vacancy display cutoff barely changes the pooled rate

| Minimum inventoried units per tract | Tracts included | Recorded vacant / inventoried | Share of inventory retained | Pooled vacancy |
|---|---|---|---|---|
| 1 | 105 | 1,081 / 8,169 | 100.0% | 13.2% |
| 20 | 82 | 1,051 / 7,940 | 97.2% | 13.2% |
| 40 | 67 | 1,005 / 7,499 | 91.8% | 13.4% |

I calculated each pooled rate by adding the vacant counts and dividing by the
total units inventoried in the included tracts. The pooled figure changes little
across the three cutoffs. Individual tract rates can still move substantially
when the underlying counts are small.

### What this design can and cannot detect

With 82 tracts carrying a ratable vacancy figure, this design detects a
correlation of about 0.31 or stronger at conventional power, and the median 95%
interval on a single tract's rate is plus or minus 7 points. A null result here
rules out moderate effects, not weak ones.

---

## Limits to keep in view

- **Coverage varies.** Twenty-two tracts had no inventory records. Another 23 had
  fewer than 20 inventoried units. The map distinguishes these groups so readers
  can see where the City's survey provides limited or no coverage.
- **Vacancy is a single March 2021 observation.** The inventory captures whether a
  unit was recorded vacant on the day it was inspected. To study vacancy duration or business survival I
  would need repeated observations of the same units or businesses. 2021 was also
  a pandemic year, and vacancy was probably elevated unevenly.
- **Household income describes residents.** It leaves out spending by workers,
  visitors and shoppers who live elsewhere, which matters most downtown.
- **Part of the density relationship is mechanical.** Denser built form means more
  ground-floor units, so some of the correlation is structural rather than
  behavioural.
- **The input scales cap at 100.** Twenty tracts reach 100 on density and eight on
  transit, so the top of each range is compressed.
- **The zoning measure covers selected districts.** CD-1 and other site-specific
  districts may also permit retail, so the tract measure can miss permissions that
  matter at an individual address.
- **The transit schedule is from 2026** and measures scheduled departures. The
  timing difference limits what it can say about retail conditions in 2021.
- **2021 is the most recent census.** The 2026 counts release on 10 February 2027
  and income on 14 July 2027.

---

## Map labels

| Layer | Label | Legend |
|---|---|---|
| `comm_share` | Zoning | Share of tract in selected commercial districts |
| `biz_density` | Licence density | Qualifying 2021 licence records per km² of tract area |
| `vac_rate` | Recorded vacancy | Share of inventoried units recorded vacant · March 2021 |
| `ratio` | Observed vs. fitted | (Observed licence density + 1) ÷ (fitted licence density + 1) |
| `score_v2` | Zoning and density index | Combined zoning and population density · 0–100 |
| `density` | Population density | Residents per km² · 2021 Census |
| `median_hh_income` | Household income | Median household income, 2020 · 2021 Census |
| `transit_density` | Transit service | Scheduled weekly departures per km² · 2026 feed |

## Map annotations

- Johnston Street · 92% of this tract lies in selected commercial districts.
- Shaughnessy, zoning · 1.0% of this tract lies in selected commercial districts.
- Robson Street · 1,047 qualifying licence records per km² in this tract.
- Shaughnessy, licences · 7 qualifying licence records per km² across the neighbourhood.
- Commercial Drive · 195 observed against 40 fitted licence records per km².
- Champlain Crescent · 12× below its fitted licence density.
- East Hastings · 21 of 57 inventoried units recorded vacant (37%).
- Dunbar Street · 10 of 38 inventoried units recorded vacant (26%).

---

## Sources checked since the last draft

1. **The survey month is confirmed, and it is March.** The City's open data
   portal states that the storefront inventory "is conducted annually in the
   springtime (March/April) and this dataset is refreshed over the summer." A
   2021-04-26 memo to Mayor and Council records that "In March 2021, staff
   completed the first city-wide update of the entire inventory," and the 2023
   storefronts report describes an annual survey "performed each March" carried
   out by "visual inspection of ground floor Commercial Retail Units." The copy
   now says March 2021 and describes the method the way the City does.

2. **The income reference year is confirmed as 2020; the income *type* is not.**
   Statistics Canada's own 2021 Census material reports household income figures
   "in 2020", so the reference year is settled. What the repository cannot settle
   is whether census characteristic 243 is *total* household income or
   *after-tax* household income — `build.py` records only the numeric id, and the
   fixture carries placeholder characteristic names. The label now reads "Median
   household income, 2020", which is true either way. Reading the real Census
   Profile file would settle it in one line.
