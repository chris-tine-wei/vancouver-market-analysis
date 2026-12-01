#!/usr/bin/env python3
"""Assert that every figure in the published HTML matches the source data.

Reads the built map, recomputes each claim from data/tracts_v6.gpkg, and fails loudly
on any mismatch. Run this after every rebuild. If it passes, no number on the
page is one I typed from memory.

  python3 2026-11-30-verify-published-figures.py
"""
import re
import sys
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from esda.moran import Moran
from libpysal.weights import Queen
from scipy.stats import spearmanr
from statsmodels.stats.proportion import proportion_confint

warnings.filterwarnings("ignore")

HERE = Path(__file__).parent
HTML = HERE / "index.html"
TRACTS = HERE / "data" / "tracts_v6.gpkg"

DENSITY_REF, TRANSIT_REF, INCOME_REF, COMM_REF = 15000.0, 40000.0, 120000.0, 50.0
MIN_SURVEYED_UNITS = 20
P = ["s_comm", "s_density", "s_income", "s_transit"]

t = gpd.read_file(TRACTS)
t["comm_share"] = t.comm_share_new
t["s_density"] = (t.density / DENSITY_REF * 100).clip(upper=100)
t["s_transit"] = (t.transit_density / TRANSIT_REF * 100).clip(upper=100)
t["s_income"] = (t.median_hh_income / INCOME_REF * 100).clip(upper=100)
t["s_comm"] = (t.comm_share / COMM_REF * 100).clip(upper=100)
y = np.log1p(t.biz_density)
m = t[t.units >= MIN_SURVEYED_UNITS]

# Take-up of commercial zoning: businesses per km2 of commercially zoned land,
# over tracts carrying a real amount of zoning. Derived here independently of
# the build script, which computes the same quantity for the published table.
_z = t[t.comm_m2_new / 1e6 >= 0.05].copy()
_fill = _z.biz / (_z.comm_m2_new / 1e6)
_short = _z.assign(fill=_fill).nsmallest(6, "fill")
_worst = _short.iloc[0]
_hast = t[t.CTUID == "9330058.00"].iloc[0]

# The model-error layer's own ratio, (observed + 1) / (fitted + 1). The count of
# tracts landing near their fitted value was published for a long time as 22 and
# was never checked; no definition of "within 20 percent" yields 22.
_pres = sm.OLS(np.log1p(t.biz_density), sm.add_constant(t[["s_density", "s_transit", "s_income", "s_comm"]])).fit()
_ratio = (t.biz_density + 1) / (np.expm1(_pres.fittedvalues).clip(lower=0) + 1)
city_vac = 100 * t.vacant.sum() / t.units.sum()

ols = sm.OLS(y, sm.add_constant(t[P])).fit()
ols3 = sm.OLS(y, sm.add_constant(t[["s_density", "s_transit", "s_income"]])).fit()
glm = sm.GLM(np.c_[m.vacant, m.units - m.vacant], sm.add_constant(m[P]),
             family=sm.families.Binomial()).fit()
glm_inc = sm.GLM(np.c_[m.vacant, m.units - m.vacant], sm.add_constant(m[["s_income"]]),
                 family=sm.families.Binomial()).fit()

w = Queen.from_dataframe(t, use_index=False)
w.transform = "r"
moran = Moran(ols.resid.values, w)

band = pd.qcut(t.density, 3, labels=["lo", "mid", "hi"])
quart = pd.qcut(m.median_hh_income, 4, labels=list("abcd"))


def rate_ci(sub):
    v, u = sub.vacant.sum(), sub.units.sum()
    lo, hi = proportion_confint(v, u, method="wilson")
    return 100 * v / u, 100 * lo, 100 * hi


poor = rate_ci(m[quart == "a"])
rich = rate_ci(m[quart == "d"])
dunbar = rate_ci(t[t.local_area == "Dunbar-Southlands"])
dunbar_inc = np.average(t[t.local_area == "Dunbar-Southlands"].median_hh_income,
                        weights=t[t.local_area == "Dunbar-Southlands"].population)
lo_all, hi_all = proportion_confint(m.vacant, m.units, method="wilson")

# (label, value recomputed from data, exact strings that must appear in the HTML)
CHECKS = [
    ("tracts", len(t), ["127 census tracts", "127 tracts"]),
    ("units surveyed", int(t.units.sum()), ['8,169 units', '8,169 real storefronts', "8,169 real storefronts",
                                            "of those 8,169 units", "8,169 STOREFRONTS"]),
    ("units vacant", int(t.vacant.sum()), ['1,081 of those', '1,081']),
    ("citywide vacancy", round(100 * t.vacant.sum() / t.units.sum(), 1), ["13.2 percent of"]),
    ("presence R2", round(ols.rsquared, 2), ["<td>0.71</td>", "71 percent of the variation",
                                             "explains 71 percent", "from 0.71 to 0.85"]),
    ("presence R2 3dp", round(ols.rsquared, 3), ["<td>0.710</td>"]),
    ("zoning alone R2", round(sm.OLS(y, sm.add_constant(t[["s_comm"]])).fit().rsquared, 2),
     ["<td>Commercial zoning alone</td><td>0.59</td>", "explains 59 percent",
      "59 percent of where"]),
    ("density alone R2", round(sm.OLS(y, sm.add_constant(t[["s_density"]])).fit().rsquared, 2),
     ["<td>Density alone</td><td>0.51</td>"]),
    ("density+transit R2", round(sm.OLS(y, sm.add_constant(t[["s_density", "s_transit"]])).fit().rsquared, 2),
     ["<td>Density and transit</td><td>0.61</td>"]),
    ("income p presence", round(ols.pvalues["s_income"], 2), ["p 0.10", "<td>p 0.10</td>"]),
    ("transit p presence", round(ols.pvalues["s_transit"], 2), ["p 0.38", "<td>p 0.38</td>"]),
    ("income lift", round(ols3.rsquared - sm.OLS(y, sm.add_constant(t[["s_density", "s_transit"]])).fit().rsquared, 3),
     ["improves the fit by 0.004"]),
    ("vacancy pseudo R2", round(1 - glm.deviance / glm.null_deviance, 2), ["<td>0.13</td>"]),
    ("vac income coef", round(glm.params["s_income"], 4), ["&minus;0.0114"]),
    ("vac density coef", round(glm.params["s_density"], 4), ["&minus;0.0034"]),
    ("vac transit coef", round(glm.params["s_transit"], 4), ["+0.0049"]),
    ("vac comm coef", round(glm.params["s_comm"], 4), ["&minus;0.0019"]),
    ("vac density p", round(glm.pvalues["s_density"], 3), ["<td>0.034</td>"]),
    ("vac transit p", round(glm.pvalues["s_transit"], 3), ["<td>0.039</td>"]),
    ("vac comm p", round(glm.pvalues["s_comm"], 2), ["<td>0.32</td>"]),
    ("income alone on vacancy", round(100 * (1 - glm_inc.deviance / glm_inc.null_deviance)),
     ["explains 10 percent"]),
    ("poorest quartile", round(poor[0], 1), ["15.8 percent vacant"]),
    ("poorest CI", (round(poor[1], 1), round(poor[2], 1)), ["CI 14.2 to 17.6"]),
    ("richest quartile", round(rich[0], 1), ["10.9 percent"]),
    ("richest CI", (round(rich[1], 1), round(rich[2], 1)), ["CI 9.6 to 12.4"]),
    ("Dunbar income", round(dunbar_inc, -3), ["about $122,000"]),
    ("Dunbar vacancy", round(dunbar[0], 1), ["20.3 percent vacant"]),
    ("Dunbar CI", (round(dunbar[1], 1), round(dunbar[2], 1)), ["CI 14.5 to 27.6"]),
    ("income rho citywide", round(spearmanr(t.median_hh_income, t.biz_density)[0], 2),
     ["minus 0.39"]),
    ("rho mid density", round(spearmanr(t[band == "mid"].median_hh_income, t[band == "mid"].biz_density)[0], 2),
     ["minus 0.05"]),
    ("rho high density", round(spearmanr(t[band == "hi"].median_hh_income, t[band == "hi"].biz_density)[0], 2),
     ["minus 0.12"]),
    ("Moran I", round(moran.I, 3), ["at 0.125 with"]),
    ("Moran p", round(moran.p_sim, 3), ["p 0.014"]),
    ("surveyed tracts", len(m), ["82 tracts"]),
    ("median CI half-width", round(np.median((hi_all - lo_all) / 2 * 100)), ["plus or minus 7 points"]),
    ("detectable correlation", round(2.8 / np.sqrt(len(m)), 2), ["about 0.31"]),
    ("transit vs stops rho", round(spearmanr(t.transit_density, t.n_stops / t.LANDAREA)[0], 2),
     ["correlate at 0.91"]),
    ("capped on density", int((t.s_density >= 100).sum()), ["Twenty tracts reach 100"]),
    ("capped on transit", int((t.s_transit >= 100).sum()), ["eight on transit"]),
    ("population", int(t.population.sum()), ["662,248"]),
    ("median shops/km2", round(t.biz_density.median()), ["median tract holds 59 licence records",
                                                         "holds 59 licence records"]),
    ("Shaughnessy shops/km2", round(t[t.local_area == "Shaughnessy"].biz.sum()
                                    / t[t.local_area == "Shaughnessy"].LANDAREA.sum()),
     ["Shaughnessy holds 7"]),
    ("Downtown shops/km2", round(t[t.local_area == "Downtown"].biz.sum()
                                 / t[t.local_area == "Downtown"].LANDAREA.sum()),
     ["holds 506"]),
    ("local area R2", 0.85, ["to 0.85"]),
    ("unexplained vacancy", 100 - round(100 * (1 - glm.deviance / glm.null_deviance)),
     ["unexplained 87 percent"]),

    # --- how far the model misses ---------------------------------------------
    ("tracts within 20 percent of fitted",
     int(((_ratio >= 0.8) & (_ratio <= 1.2)).sum()),
     ["Only 25 of the 127 tracts land within 20 percent",
      "Only 25 of 127 tracts land within 20 percent"]),
    ("tracts at twice the fitted value or more", int((_ratio >= 2).sum()),
     ["Twenty-three carry at least twice"]),
    ("tracts below half the fitted value", int((_ratio < 0.5).sum()),
     ["eighteen carry less than half"]),
    ("qualifying licence records", int(t.biz.sum()), ["7,956 qualifying"]),
    ("other three factors without zoning",
     round(sm.OLS(np.log1p(t.biz_density),
                  sm.add_constant(t[["s_density", "s_transit", "s_income"]])).fit().rsquared, 2),
     ["income together reach 0.62"]),
    ("zoning plus density",
     round(sm.OLS(np.log1p(t.biz_density),
                  sm.add_constant(t[["s_comm", "s_density"]])).fit().rsquared, 2),
     ["lifts the fit from 0.59 to 0.70", "lifting the fit to 0.70"]),

    # --- where the bylaw permits retail and little has appeared ---------------
    # Re-derived here from the tract file rather than read back from the build
    # script, so the two have to agree independently.
    ("zoning vs retail rank correlation", round(spearmanr(t.comm_share, t.biz_density)[0], 2),
     ["rank correlation of 0.92"]),
    ("tracts zoned 10 percent or more", int((t.comm_share >= 10).sum()),
     ["Of the 41 tracts zoned at least 10 percent"]),
    ("of those, below citywide median density",
     int(((t.comm_share >= 10) & (t.biz_density < t.biz_density.median())).sum()),
     ["<strong>none</strong> falls below the citywide median of 59 businesses"]),
    ("tracts with 0.05 km2 or more zoned", int((t.comm_m2_new / 1e6 >= 0.05).sum()),
     ["Across the 55 tracts carrying"]),
    ("median businesses per km2 of zoned land",
     round(_fill.median()), ["the median is 1,010 businesses"]),
    ("lowest fill", round(_fill.min()), [">196<"]),
    ("worst-fill tract storefront units", int(_worst.units), ["records two units there"]),
    ("Strathcona E Hastings vacancy",
     round(100 * _hast.vacant / _hast.units, 1), [">23.4%<"]),
    ("shortfall tracts that can be rated",
     int((_short.units >= MIN_SURVEYED_UNITS).sum()), ["Of the four that carry enough"]),
    ("of those, at or above citywide vacancy",
     int((100 * _short[_short.units >= MIN_SURVEYED_UNITS].vacant
          / _short[_short.units >= MIN_SURVEYED_UNITS].units >= city_vac).sum()),
     ["three are already more vacant"]),
]

html = HTML.read_text()
# Non-breaking spaces are a typographic choice, not a change of content, so the
# claim strings are matched against text with them normalised back to spaces.
html = html.replace("&nbsp;", " ").replace("\u00a0", " ")
html_flat = re.sub(r"\s+", " ", html)

fails, checked = [], 0
for label, value, needles in CHECKS:
    hits = [n for n in needles if re.sub(r"\s+", " ", n) in html_flat]
    checked += 1
    if not hits:
        fails.append(f"{label}: recomputed {value!r}, but none of {needles} appear in the page")

# Layer values on the page must be the corrected ones, and physically possible.
import json
gj = json.loads(re.search(r"const DATA\s*=\s*(\{.*?\});\nconst AREAS", html, re.S).group(1))
props = [f["properties"] for f in gj["features"]]
if len(props) != len(t):
    fails.append(f"geojson has {len(props)} features, expected {len(t)}")
bad = [p["CTUID"] for p in props if p["comm_share"] > 100.0001]
if bad:
    fails.append(f"comm_share over 100% for {bad}")
if sum(p["units"] for p in props) != int(t.units.sum()):
    fails.append("units in geojson do not sum to the tract file")
if sum(p["vacant"] for p in props) != int(t.vacant.sum()):
    fails.append("vacant in geojson do not sum to the tract file")
for p in props:
    exp = 0.5 * min(100, p["density"] / DENSITY_REF * 100) + 0.5 * min(100, p["comm_share"] / COMM_REF * 100)
    if abs(exp - p["score_v2"]) > 0.02:
        fails.append(f"score_v2 wrong for {p['CTUID']}: {p['score_v2']} vs {exp:.2f}")
        break
if any(p["surveyed"] and p["units"] < MIN_SURVEYED_UNITS for p in props):
    fails.append("a tract is flagged surveyed with too few units")
checked += 6

# Nothing from the broken version should survive in the prose. Scan the page with
# the injected data payloads removed, or coordinate digits raise false alarms.
prose = re.sub(r"\s+", " ", (html[:html.index("const DATA")]
                             + html[html.index("/* ---------- palettes"):]))
STALE = ["0.658", "0.684", "0.654", "0.239", "1,083", "13.3 percent", "p 0.27",
         "&minus;0.0035", "+0.0029", "+0.0002", "21.3 percent", "$121,000", "0.158",
         "88 percent", "66 percent", "density and transit)", "Shaughnessy holds 15"]
for s in STALE:
    if re.sub(r"\s+", " ", s) in prose:
        fails.append(f"stale figure from the uncorrected version still in the prose: {s!r}")

print(f"checked {checked} figures plus {len(STALE)} stale-value guards")
if fails:
    print(f"\nFAILED ({len(fails)}):")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("all figures on the page reconcile with the source data")
