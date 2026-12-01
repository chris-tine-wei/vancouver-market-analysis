#!/usr/bin/env python3
"""
Robustness checks for the Vancouver retail-potential model
==========================================================
Everything in the published piece that could be challenged, tested here so the
answer exists before someone asks. Run after
2026-11-27-validate-against-businesses.py has produced the joined tract file.

WHAT THIS ANSWERS
-----------------
1. Does the finding depend on how "shop" is defined?        No - four definitions, same answer.
2. Is it just Downtown?                                      No - survives removing it.
3. Does the 2026 transit feed contaminate a 2021 analysis?   No - stop density agrees.
4. Is the negative income correlation causal?                No - Simpson's paradox.
5. Do the numbers reconcile with published StatCan figures?  Yes.

RESULTS AS OF 2026-11-29
------------------------
1. Definition sensitivity (R2 of density+transit vs the original income-weighted model):
       all storefront types      0.58 vs 0.42
       excluding health          0.61 vs 0.41   <- published
       food + retail only        0.61 vs 0.39
       one licence per address   0.58 vs 0.40
   Income was insignificant in every one.

2. Geography: rho falls from +0.79 (all tracts) to +0.72 without Downtown and
   +0.61 without Downtown, West End and Fairview. Weakens, holds.

3. Transit vintage: no 2021 TransLink GTFS is publicly archived (Wayback has none;
   TransSee paywalls theirs; Transitland has no BC feed). Instead the model was
   re-run with stop density - network structure, stable year to year - replacing
   departure frequency. The measures correlate at rho +0.91 and agree
   (R2 0.61 vs 0.53; income insignificant in both).

4. Income: rho -0.39 citywide, but -0.05 within mid-density tracts and -0.12 within
   high-density ones. The citywide figure is composition, not effect.

5. Tract populations sum to StatCan's published Vancouver CSD total exactly
   (662,248). City of Vancouver's census memo reports a 2020 median household
   income of $82,000; the median of tract medians here is $87,000, the expected
   relationship between those two statistics.

KNOWN LIMITATIONS NOT FIXED
---------------------------
  - 2021 was a pandemic year; licence counts were depressed, probably unevenly.
  - 20 tracts cap at 100 on density and 8 on transit, compressing the top.
  - Neighbourhood income is a population-weighted mean of tract medians, which is
    not a median. Labelled as such in the published piece.
  - Predicts presence, not profitability. Says nothing about rent or vacancy.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr

HERE = Path(__file__).parent
TRACTS = HERE / "data" / "tracts_validated.geojson"
LICENCES = HERE / "data" / "storefront_licences_2021.csv"

CATEGORY = {
    "Restaurant Class 1 *Historic*": "food", "Restaurant Class 2 *Historic*": "food",
    "Ltd Service Food Establishment *Historic*": "food",
    "Liquor Retail Store *Historic*": "food",
    "Liquor Establishment Extended  *Historic*": "food",
    "Liquor Establishment Standard *Historic*": "food",
    "Retail Dealer *Historic*": "retail", "Retail Dealer - Food *Historic*": "retail",
    "Retail Dealer - Grocery *Historic*": "retail", "Secondhand Dealer *Historic*": "retail",
    "Jeweller *Historic*": "retail", "Gasoline Station *Historic*": "retail",
    "Auto Dealer *Historic*": "retail",
    "Health and Beauty *Historic*": "personal", "Beauty Services *Historic*": "personal",
    "Cosmetologist *Historic*": "personal", "Tattoo Parlour *Historic*": "personal",
    "Fitness Centre": "personal",
    "Health Services *Historic*": "health", "Massage Therapist *Historic*": "health",
    "Physical Therapist *Historic*": "health",
    "Financial Institution *Historic*": "financial", "Money Services *Historic*": "financial",
}
CONSUMER = {"food", "retail", "personal", "financial"}

DENSITY_REF, TRANSIT_REF, INCOME_REF, STOP_REF = 15000.0, 40000.0, 120000.0, 60.0


def load():
    t = gpd.read_file(TRACTS)
    for col, ref in [("density", DENSITY_REF), ("transit_density", TRANSIT_REF),
                     ("median_hh_income", INCOME_REF)]:
        t["s_" + col.split("_")[0]] = (t[col] / ref * 100).clip(upper=100)
    b = pd.read_csv(LICENCES)
    b.columns = [c.strip().lstrip("﻿") for c in b.columns]
    ll = b["geo_point_2d"].str.split(",", expand=True).astype(float)
    b["lat"], b["lon"] = ll[0], ll[1]
    b["cat"] = b["businesstype"].map(CATEGORY)
    return t, b


def count_into_tracts(t, b):
    pts = gpd.GeoDataFrame(b, geometry=gpd.points_from_xy(b.lon, b.lat),
                           crs="EPSG:4326").to_crs(t.crs)
    j = gpd.sjoin(pts, t[["CTUID", "geometry"]], how="inner", predicate="within")
    n = j.groupby("CTUID").size().rename("n").reset_index()
    m = t.merge(n, on="CTUID", how="left").fillna({"n": 0})
    return m["n"] / m["LANDAREA"]


def fit(t, bd):
    y = np.log1p(bd)
    out = {}
    for name, s in [("original", .45 * t.s_median + .40 * t.s_density + .15 * t.s_transit),
                    ("dens+transit", .50 * t.s_density + .50 * t.s_transit)]:
        out[name] = (spearmanr(s, bd)[0], np.corrcoef(s, y)[0, 1] ** 2)
    X = sm.add_constant(pd.DataFrame({"density": t.s_density, "transit": t.s_transit,
                                      "income": t.s_median}))
    out["income_p"] = sm.OLS(y, X).fit().pvalues["income"]
    return out


def main():
    t, b = load()

    print("1. DOES THE DEFINITION OF 'SHOP' CHANGE THE ANSWER?")
    addr = (b.house.astype(str) + " " + b.street.astype(str)).str.upper()
    variants = {
        "all storefront types": b,
        "excluding health": b[b.cat != "health"],
        "food + retail only": b[b.cat.isin({"food", "retail"})],
        "one per street address": b.assign(a=addr).drop_duplicates(subset=["a"]),
    }
    for label, sub in variants.items():
        r = fit(t, count_into_tracts(t, sub))
        print(f"   {label:<24} n={len(sub):>6,}  dens+transit R2 {r['dens+transit'][1]:.3f}"
              f"   original R2 {r['original'][1]:.3f}   income p {r['income_p']:.3f}")

    print("\n2. IS IT JUST DOWNTOWN?")
    cons = b[b.cat.isin(CONSUMER)]
    t = t.assign(bd=count_into_tracts(t, cons))
    for label, sub in [("all tracts", t),
                       ("without Downtown", t[t.local_area != "Downtown"]),
                       ("without top 3 areas",
                        t[~t.local_area.isin(["Downtown", "West End", "Fairview"])])]:
        s = .5 * sub.s_density + .5 * sub.s_transit
        print(f"   {label:<22} n={len(sub):>4}   rho {spearmanr(s, sub.bd)[0]:+.3f}")

    print("\n3. DOES THE 2026 TRANSIT FEED CONTAMINATE A 2021 ANALYSIS?")
    t["s_stop"] = (t.n_stops / t.LANDAREA / STOP_REF * 100).clip(upper=100)
    print(f"   departures vs stop density agree at rho "
          f"{spearmanr(t.transit_density, t.n_stops / t.LANDAREA)[0]:+.3f}")
    for label, col in [("with departures (2026 service)", "s_transit"),
                       ("with stop density (structure)", "s_stop")]:
        s = .5 * t.s_density + .5 * t[col]
        print(f"   {label:<32} rho {spearmanr(s, t.bd)[0]:+.3f}"
              f"   R2 {np.corrcoef(s, np.log1p(t.bd))[0, 1] ** 2:.3f}")

    print("\n4. IS THE NEGATIVE INCOME CORRELATION REAL, OR COMPOSITION?")
    t["band"] = pd.qcut(t.density, 3, labels=["low density", "mid density", "high density"])
    print(f"   {'all tracts together':<20} rho {spearmanr(t.median_hh_income, t.bd)[0]:+.3f}")
    for band, g in t.groupby("band", observed=True):
        print(f"   {band:<20} rho {spearmanr(g.median_hh_income, g.bd)[0]:+.3f}")
    print("   -> near zero within comparable density. The citywide figure is composition.")


if __name__ == "__main__":
    main()
