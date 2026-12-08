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
from scipy.stats import spearmanr
from statsmodels.stats.proportion import proportion_confint

from models import (X_COLS, binomial_dispersion, fit_presence, fit_vacancy, moran_on,
                    prepare, presence_fit_stats, presence_fitted_density,
                    presence_pearson_resid, surveyed, vacancy_pearson_resid,
                    vacancy_predicted_rate, vacancy_table)

warnings.filterwarnings("ignore")

HERE = Path(__file__).parent
HTML = HERE / "index.html"
TRACTS = HERE / "data" / "tracts_v6.gpkg"
MAUP = HERE / "data" / "maup_results.csv"

DENSITY_REF, TRANSIT_REF, INCOME_REF, COMM_REF = 15000.0, 40000.0, 120000.0, 50.0
MIN_SURVEYED_UNITS = 20

t = prepare(gpd.read_file(TRACTS))
t["s_density"] = (t.density / DENSITY_REF * 100).clip(upper=100)
t["s_comm"] = (t.comm_share / COMM_REF * 100).clip(upper=100)
m = surveyed(t)

# Take-up of commercial zoning: businesses per km2 of commercially zoned land,
# over tracts carrying a real amount of zoning. Derived here independently of
# the build script, which computes the same quantity for the published table.
_z = t[t.comm_m2 / 1e6 >= 0.05].copy()
_fill = _z.biz / (_z.comm_m2 / 1e6)
_short = _z.assign(fill=_fill).nsmallest(6, "fill")
_worst = _short.iloc[0]
_hast = t[t.CTUID == "9330058.00"].iloc[0]
city_vac = 100 * t.vacant.sum() / t.units.sum()

# ---- presence: negative binomial on counts, area offset, clustered by local area
pres = fit_presence(t, groups=t.local_area)
pres_plain = fit_presence(t)
dev = lambda cols: presence_fit_stats(fit_presence(t, cols), t)["deviance_explained"]
fitted = presence_fitted_density(pres_plain, t)
_ratio = (t.biz_density + 1) / (fitted + 1)
t["_fitted"], t["_ratio"] = fitted, _ratio
_top5 = t.nlargest(5, "_ratio")
pres_moran = moran_on(presence_pearson_resid(pres_plain, t), t)
t["log_stops"] = np.log(t.n_stops / t.LANDAREA)
pres_stops = fit_presence(t, ["log_density", "log_stops", "log_income", "zoning_10pt"],
                          groups=t.local_area)
_nd = t[t.local_area != "Downtown"]
pres_nodt = fit_presence(_nd, groups=_nd.local_area)
irr2 = lambda c: 100 * (2 ** pres_plain.params[c] - 1)

# ---- vacancy: beta-binomial
vac = vacancy_table(fit_vacancy(m))
vac_fit = fit_vacancy(m)
vac_inc = vacancy_table(fit_vacancy(m, ["log_income"]))
vac_inc_nostrath = vacancy_table(fit_vacancy(m[m.local_area != "Strathcona"], ["log_income"]))
vac_moran = moran_on(vacancy_pearson_resid(vac_fit, m), m)
rho_vac = spearmanr(vacancy_predicted_rate(vac_fit, m), m.vac_rate)[0]
rho_pres = spearmanr(t.biz_density, fitted)[0]

# leave-one-local-area-out: which drops move the income coefficient far
_base_inc = vac.loc["log_income", "coef"]
_loo_t = {a: vacancy_table(fit_vacancy(m[m.local_area != a])).loc["log_income"]
          for a in sorted(m.local_area.unique())}
_loo = {a: r.coef for a, r in _loo_t.items()}
_loo_p = {a: r.p for a, r in _loo_t.items()}
_far = sorted(a for a, c in _loo.items() if abs(c - _base_inc) > 0.5 * abs(_base_inc))

DS = ["Downtown", "Strathcona"]
ds, rest = t[t.local_area.isin(DS)], t[~t.local_area.isin(DS)]
quart = pd.qcut(m.median_hh_income, 4, labels=list("abcd"))
_mr = m[~m.local_area.isin(DS)]
quart_r = pd.qcut(_mr.median_hh_income, 4, labels=list("abcd"))
q_rest = [round(100 * _mr[quart_r == k].vacant.sum() / _mr[quart_r == k].units.sum(), 1) for k in "abcd"]

maup = pd.read_csv(MAUP)

# Neighbourhood figures for the plain summary
_g = t.groupby("local_area")
la_density = (_g.biz.sum() / _g.LANDAREA.sum()).round().astype(int)
la_zoned = 100 * _g.comm_m2.sum() / (_g.LANDAREA.sum() * 1e6)
la_income = _g.apply(lambda g: np.average(g.median_hh_income, weights=g.population))
la_income_rank = la_income.rank(ascending=False)

# Vacancy by survey year, from the City API (data/storefront_vacancy_by_year.csv)
by_year = pd.read_csv(HERE / "data" / "storefront_vacancy_by_year.csv", comment="#")
by_year["vacant_all"] = by_year.vacant + by_year.vacant_uc
by_year["rate"] = 100 * by_year.vacant_all / by_year.units

# Licences counted once per business (name + address): one business can hold two
# licence types. The page says this changes no finding, so refit and check.
sys.path.insert(0, str(HERE))
from build import STOREFRONT_TYPES, SHOP_CATEGORIES   # the pipeline's own mapping
_lic = pd.read_csv(HERE / "data" / "storefront_licences_2021.csv", encoding="utf-8-sig")
_lic = _lic[_lic.businesstype.map(STOREFRONT_TYPES).isin(SHOP_CATEGORIES)]
_lic = _lic.drop_duplicates(["businessname", "house", "street"])
_ll = _lic.geo_point_2d.str.split(",", expand=True).astype(float)
_pts = gpd.GeoDataFrame(_lic, geometry=gpd.points_from_xy(_ll[1], _ll[0]), crs=4326).to_crs(t.crs)
_dd = gpd.sjoin(_pts, t[["CTUID", "geometry"]], predicate="within").groupby("CTUID").size()
t_dd = t.copy()
t_dd["biz"] = t_dd.CTUID.map(_dd).fillna(0).astype(int)
n_dedup = int(t_dd.biz.sum())
pres_dd = fit_presence(t_dd, groups=t_dd.local_area)

# Spaces the City recorded as "Vacant UC" (under construction), from the City API.
_uc = pd.read_csv(HERE / "data" / "vacant_uc_2021.csv", comment="#")
_ucp = gpd.GeoDataFrame(geometry=gpd.points_from_xy(_uc.lon, _uc.lat), crs=4326).to_crs(t.crs)
_ucj = gpd.sjoin_nearest(_ucp, t[["CTUID", "geometry"]])
_ucj = _ucj[~_ucj.index.duplicated()]
n_uc = len(_uc)
t_nouc = t.copy()
t_nouc["vacant"] = t_nouc.vacant - t_nouc.CTUID.map(_ucj.groupby("CTUID").size()).fillna(0)
vac_nouc = vacancy_table(fit_vacancy(surveyed(t_nouc)))


def rate_ci(sub):
    v, u = sub.vacant.sum(), sub.units.sum()
    lo, hi = proportion_confint(v, u, method="wilson")
    return 100 * v / u, 100 * lo, 100 * hi


def maup_row(k):
    s = maup[maup.scheme == f"random_{k}"]
    q = s.deviance_explained.quantile([.5, .05, .95]).round(2).values
    sig = {c: round(100 * (s[f"p_{c}"] < .05).mean()) for c in X_COLS}
    return (f"<td>{k} zones</td><td>{q[0]:.2f}</td><td>{q[1]:.2f} to {q[2]:.2f}</td>"
            f"<td>{sig['log_density']}%</td><td>{sig['zoning_10pt']}%</td>"
            f"<td>{sig['log_transit']}%</td><td>{sig['log_income']}%</td>")


poor = rate_ci(m[quart == "a"])
rich = rate_ci(m[quart == "d"])
dunbar = rate_ci(t[t.local_area == "Dunbar-Southlands"])
dunbar_inc = np.average(t[t.local_area == "Dunbar-Southlands"].median_hh_income,
                        weights=t[t.local_area == "Dunbar-Southlands"].population)
lo_all, hi_all = proportion_confint(m.vacant, m.units, method="wilson")
dsr, rr = rate_ci(ds), rate_ci(rest)
band = pd.qcut(t.density, 3, labels=["lo", "mid", "hi"])
P = lambda res, c: res.pvalues[c]

# (label, value recomputed from data, exact strings that must appear in the HTML)
# Every needle carries the number as published, so a changed number fails here.
r2, r3, r4 = (lambda x: round(x, 2)), (lambda x: round(x, 3)), (lambda x: round(x, 4))
CHECKS = [
    ("tracts", len(t), ["127 census tracts", "127 tracts"]),
    ("units surveyed", int(t.units.sum()), ["of those 8,169 units"]),
    ("units vacant", int(t.vacant.sum()), ["1,081 of those"]),
    ("citywide vacancy", round(city_vac, 1), ["13.2 percent of"]),
    ("population", int(t.population.sum()), ["662,248"]),
    ("qualifying licence records", int(t.biz.sum()), ["7,956 qualifying"]),

    # --- the plain-language top layer: rounded words must match the data ------
    ("three-quarters, all four", 0.70 <= dev(X_COLS) < 0.78,
     ["explain about three-quarters of the difference between areas"]),
    ("three-quarters, the three location factors alone (tile 1)",
     0.70 <= dev(["log_density", "log_transit", "zoning_10pt"]) < 0.78,
     ["where shops are allowed explain about three-quarters of gaps like this"]),
    ("income matters least of the four on its own",
     dev(["log_income"]) < min(dev([c]) for c in X_COLS if c != "log_income"),
     ["It turned out to matter least"]),
    ("income adds nothing once the others are known", P(pres, "log_income") >= 0.05,
     ["Income adds nothing once the other three are known"]),
    ("Downtown licences per km2 (tile and summary)", la_density["Downtown"],
     ['<div class="n">506 vs 7</div>', "506 shop licences per square kilometre"]),
    ("Shaughnessy licences per km2", la_density["Shaughnessy"],
     ["about 1 percent zoned and 7 licences"]),
    ("Downtown about half zoned", 40 <= la_zoned["Downtown"] < 60,
     ["Downtown has about half its land zoned for shops"]),
    ("Shaughnessy about 1 percent zoned", 0.5 <= la_zoned["Shaughnessy"] < 1.5,
     ["Shaughnessy has about 1 percent zoned"]),
    ("about 1 in 8 spaces empty", 7.5 <= t.units.sum() / t.vacant.sum() < 8.5,
     ['<div class="n">1 in 8</div>', "about 1 in 8 street-level shop spaces stood empty"]),
    ("no factor predicts which (plain)", bool((vac.loc[X_COLS, "p"] >= 0.05).all()),
     ["Location could not predict which ones", "none of the four could predict which ones"]),
    ("Dunbar one of the two highest-income neighbourhoods", la_income_rank["Dunbar-Southlands"] <= 2,
     ["Dunbar is one of the two highest-income neighbourhoods in the city"]),
    ("Dunbar income around $122,000", round(la_income["Dunbar-Southlands"], -3),
     ["median household incomes around $122,000"]),
    ("Dunbar about 1 in 5 empty", 4.5 <= 100 / dunbar[0] < 5.5,
     ["About 1 in 5 of its storefronts was empty"]),
    ("16 vs 12 in 100", (round(dsr[0]), round(rr[0])),
     ['<div class="n">16 vs 12</div>', "with about 16 empty spaces in every 100",
      "Across the rest of the city it was about 12"]),
    ("2021 the highest-vacancy year on record", int(by_year.loc[by_year.rate.idxmax(), "year"]) == 2021,
     ["is the highest of any year in the City&rsquo;s published storefront data",
      "which runs from 2020 to 2026"]),
    ("2021 survey totals match the year file", (int(by_year.set_index("year").loc[2021, "units"]),
                                               int(by_year.set_index("year").loc[2021, "vacant_all"])) == (int(t.units.sum()), int(t.vacant.sum())),
     ["Its vacancy, 13.2 percent"]),
    ("2026 vacancy", round(by_year.set_index("year").loc[2026, "rate"], 1), ["In 2026 it was 10.5 percent"]),
    ("deduplicated licences", n_dedup, ["gives 7,615 instead"]),
    ("dedup changes no finding",
     bool(P(pres_dd, "log_density") < .05 and P(pres_dd, "log_transit") < .05
          and P(pres_dd, "zoning_10pt") < .05 and P(pres_dd, "log_income") >= .05),
     ["Counting each business once gives 7,615 instead and changes none of the findings"]),
    ("under-construction vacant", n_uc, ["92 of the 1,081"]),
    ("vacancy without under-construction", round(100 * (t.vacant.sum() - n_uc) / t.units.sum(), 1),
     ["from 13.2 to 12.1 percent"]),
    ("no finding changes without under-construction",
     bool((vac_nouc.loc[X_COLS, "p"] >= 0.05).all()),
     ["Leaving them out lowers citywide vacancy from 13.2 to 12.1 percent and changes none of the findings"]),

    # --- presence model -------------------------------------------------------
    ("presence deviance explained, all four", r2(dev(X_COLS)),
     ["account for 73 percent of the variation",
      '<td>All four inputs</td><td>0.73</td>', "A fit of 0.73", "rose from 0.73 to 0.88"]),
    ("income alone", r2(dev(["log_income"])), ["<td>Income alone</td><td>0.28</td>",
                                               "Income accounts for 28 percent alone"]),
    ("density alone", r2(dev(["log_density"])), ["<td>Density alone</td><td>0.53</td>",
                                                 "population density for 53 percent"]),
    ("zoning alone", r2(dev(["zoning_10pt"])), ["<td>Commercial zoning alone</td><td>0.58</td>",
                                                "variable accounts for 58 percent of the variation"]),
    ("transit alone", r2(dev(["log_transit"])), ["<td>Transit alone</td><td>0.58</td>",
                                                 "On its own each accounts for 58 percent"]),
    ("headline: 73 percent in fold summary", r2(dev(X_COLS)),
     ["together with income they account for 73 percent"]),
    ("guess and tour carry the single-factor figures", (r2(dev(["zoning_10pt"])), r2(dev(["log_density"]))),
     ["accounts for 58 percent of where licence records",
      "On its own it accounts for 53 percent", "accounts for 58 percent of the variation in licence records, tied with transit"]),
    ("tour and guess carry income p", r2(P(pres, "log_income")),
     ["income adds nothing detectable, at p 0.25", "It adds nothing detectable to where shops are, at p 0.25"]),
    ("density + transit", r2(dev(["log_density", "log_transit"])),
     ["<td>Density and transit</td><td>0.68</td>"]),
    ("density + zoning", r2(dev(["log_density", "zoning_10pt"])),
     ["<td>Density and zoning</td><td>0.70</td>"]),
    ("density p clustered < 0.001", P(pres, "log_density") < 0.001,
     ["<td>Population density</td><td>&lt;0.001</td>"]),
    ("transit p clustered", r4(P(pres, "log_transit")),
     ["transit at p 0.0004", "<td>Transit service</td><td>0.0004</td>", "<td>p 0.0004</td>"]),
    ("zoning p clustered", r3(P(pres, "zoning_10pt")),
     ["zoning at p 0.037", "<td>Commercial zoning</td><td>0.037</td>", "<td>p 0.037</td>"]),
    ("income p clustered", r2(P(pres, "log_income")),
     ["at p 0.25. An earlier", "<td>Household income</td><td>0.25</td>", "<td>p 0.25</td>",
      "adds nothing detectable, at p 0.25", "contributed nothing detectable to predicting where storefronts are, at p 0.25"]),
    ("doubling density", round(irr2("log_density")),
     ["twice the density, about 59% more records", "carries about 59 percent more licence records"]),
    ("doubling transit", round(irr2("log_transit")), ["twice the departures, about 42% more records"]),
    ("zoning +10 points", round(100 * (np.exp(pres_plain.params["zoning_10pt"]) - 1)),
     ["10 more points zoned, about 28% more records"]),
    ("presence Moran I", r3(pres_moran.I), ["came back at 0.118 with p 0.015"]),
    ("presence Moran p", r3(pres_moran.p_sim), ["0.118 with p 0.015"]),
    ("stops variant: transit p", r2(P(pres_stops, "log_stops")), ["<td>p 0.11</td>", "at p 0.11, so"]),
    ("stops variant: zoning p", r3(P(pres_stops, "zoning_10pt")), ["<td>p 0.018</td>"]),
    ("stops variant: income p", r3(P(pres_stops, "log_income")), ["<td>p 0.084</td>"]),
    ("stops variant: density", P(pres_stops, "log_density") < 0.001, ["<td>p &lt;0.001</td><td>p &lt;0.001</td><td>p &lt;0.001</td>"]),
    ("no Downtown: transit p", r3(P(pres_nodt, "log_transit")), ["<td>p 0.062</td>"]),
    ("no Downtown: zoning p", r2(P(pres_nodt, "zoning_10pt")), ["<td>p 0.14</td>"]),
    ("no Downtown: income p", r2(P(pres_nodt, "log_income")), ["<td>p 0.19</td>"]),
    ("no Downtown: density", P(pres_nodt, "log_density") < 0.001, ["<td>p &lt;0.001</td></tr>"]),
    ("presence rank correlation predicted vs actual", r2(rho_pres),
     ["at a rank correlation of 0.84", "<td>Predicting where shops are</td><td>0.84</td>"]),

    # --- vacancy model --------------------------------------------------------
    ("surveyed tracts", len(m), ["82 tracts"]),
    ("binomial dispersion", round(binomial_dispersion(m), 1), ["varies 3.1 times more"]),
    ("vacancy income p", r3(vac.loc["log_income", "p"]),
     ["<td>Household income</td><td>0.074</td>", "against vacancy either, at p 0.074"]),
    ("vacancy transit p", r3(vac.loc["log_transit", "p"]), ["<td>Transit service</td><td>0.075</td>"]),
    ("vacancy density p", r2(vac.loc["log_density", "p"]), ["<td>Population density</td><td>0.12</td>"]),
    ("vacancy zoning p", r2(vac.loc["zoning_10pt", "p"]), ["<td>Commercial zoning</td><td>0.62</td>"]),
    ("no vacancy input significant", bool((vac.loc[X_COLS, "p"] >= 0.05).all()),
     ["None of the four factors is a significant predictor of vacancy"]),
    ("income alone on vacancy p", r3(vac_inc.loc["log_income", "p"]),
     ["at p 0.021", "vacancy at p 0.021"]),
    ("income alone without Strathcona p", r2(vac_inc_nostrath.loc["log_income", "p"]),
     ["at p 0.46", "falls to p 0.46"]),
    ("Strathcona surveyed tracts", int((m.local_area == "Strathcona").sum()),
     ["Strathcona&rsquo;s four surveyed tracts"]),
    ("leave-one-out: only Strathcona moves income far", _far == ["Strathcona"],
     ["Dropping Strathcona shrinks the income effect by two-thirds"]),
    ("leave-one-out: Strathcona shrink about two-thirds", 0.62 <= 1 - _loo["Strathcona"] / _base_inc <= 0.71,
     ["shrinks the income effect by two-thirds"]),
    ("leave-one-out: Downtown shrink about a fifth", 0.17 <= 1 - _loo["Downtown"] / _base_inc <= 0.23,
     ["Dropping Downtown shrinks it by about a fifth"]),
    ("leave-one-out: Downtown p", r2(_loo_p["Downtown"]), ["about a fifth, to p 0.25"]),
    ("leave-one-out: neighbourhoods that tip income under 0.05",
     sum(p < 0.05 for p in _loo_p.values()), ["Dropping any one of four other neighbourhoods"]),
    ("leave-one-out runs", len(_loo), ["full model 20 times"]),
    ("vacancy rank correlation predicted vs actual", r2(rho_vac),
     ["weakly with recorded vacancy, at 0.24", "<td>Predicting whether they sit empty</td><td>0.24</td>"]),
    ("vacancy Moran I", r3(vac_moran.I), ["show no clustering, at 0.012 with p 0.37"]),
    ("vacancy Moran p", r2(vac_moran.p_sim), ["0.012 with p 0.37"]),
    ("Downtown+Strathcona vacancy", round(dsr[0], 1),
     ["at 15.9 percent vacant"]),
    ("rest of city vacancy", round(rr[0], 1), ["against 12.4 percent elsewhere"]),
    ("D+S share of units", round(100 * ds.units.sum() / t.units.sum(), 1), ["hold 24.6 percent of surveyed"]),
    ("D+S share of vacant", round(100 * ds.vacant.sum() / t.vacant.sum(), 1), ["29.5 percent of the empty"]),
    ("quartiles without D+S", q_rest, ["run 10.6, 12.3, 15.2 and 10.6 percent", "quartiles run 10.6,"]),
    ("poorest quartile D+S tracts", int(m[quart == "a"].local_area.isin(DS).sum()),
     ["Six of the 21 tracts in the poorest"]),
    ("poorest quartile size", int((quart == "a").sum()), ["of the 21 tracts in the poorest"]),
    ("poorest quartile", round(poor[0], 1), ["runs 15.8 percent"]),
    ("poorest CI", (round(poor[1], 1), round(poor[2], 1)), ["CI 14.2 to 17.6"]),
    ("richest quartile", round(rich[0], 1), ["10.9 percent (CI 9.6"]),
    ("richest CI", (round(rich[1], 1), round(rich[2], 1)), ["CI 9.6 to 12.4"]),
    ("Dunbar income", round(dunbar_inc, -3), ["about $122,000"]),
    ("Dunbar vacancy", round(dunbar[0], 1), ["20.3 percent vacant"]),
    ("Dunbar CI", (round(dunbar[1], 1), round(dunbar[2], 1)), ["CI 14.5 to 27.6"]),
    ("median CI half-width", round(np.median((hi_all - lo_all) / 2 * 100)), ["plus or minus 7 points"]),
    ("detectable correlation", round(2.8 / np.sqrt(len(m)), 2), ["about 0.31"]),

    # --- descriptive ----------------------------------------------------------
    ("income rho citywide", r2(spearmanr(t.median_hh_income, t.biz_density)[0]), ["minus 0.39"]),
    ("rho mid density", r2(spearmanr(t[band == "mid"].median_hh_income, t[band == "mid"].biz_density)[0]),
     ["minus 0.05"]),
    ("rho high density", r2(spearmanr(t[band == "hi"].median_hh_income, t[band == "hi"].biz_density)[0]),
     ["minus 0.12"]),
    ("transit vs stops rho", r2(spearmanr(t.transit_density, t.n_stops / t.LANDAREA)[0]),
     ["departure frequency at 0.91"]),
    ("index capped on density", int((t.s_density >= 100).sum()), ["Twenty tracts reach 100 on density"]),
    ("median shops/km2", round(t.biz_density.median()), ["holds 59 licence records"]),
    ("Shaughnessy shops/km2", round(t[t.local_area == "Shaughnessy"].biz.sum()
                                    / t[t.local_area == "Shaughnessy"].LANDAREA.sum()), ["Shaughnessy holds 7"]),
    ("Downtown shops/km2", round(t[t.local_area == "Downtown"].biz.sum()
                                 / t[t.local_area == "Downtown"].LANDAREA.sum()), ["holds 506"]),

    # --- how far the model misses ---------------------------------------------
    ("tracts within 20 percent of fitted", int(((_ratio >= 0.8) & (_ratio <= 1.2)).sum()),
     ["Only 29 of the 127 tracts land within 20 percent of their fitted licence density",
      "Only 29 of 127 tracts land within 20 percent of their fitted licence density",
      "Only 29 of 127 tracts land near their fitted value",
      "Only 29 of 127 tracts land within 20 percent of their fitted value"]),
    ("tracts at twice the fitted value or more", int((_ratio >= 2).sum()), ["Eight carry at least twice"]),
    ("tracts below half the fitted value", int((_ratio < 0.5).sum()), ["thirty-nine carry less than half"]),
    *[(f"model-error table row {i + 1}", (r.local_area, r.main_street, round(r._ratio, 1)),
       [f"<td>{r.local_area} &middot; {r.main_street}</td><td>{r.biz_density:.0f}</td>"
        f"<td>{r._fitted:.0f}</td><td>{r._ratio:.1f}&times;</td></tr>"])
      for i, (_, r) in enumerate(_top5.iterrows())],
    ("Commercial Drive fitted", round(t[t.CTUID == "9330056.02"]._fitted.iloc[0]), ["against a fitted 53"]),
    ("top-5 zoning vs city", (round(_top5.comm_share.mean(), 1), round(t.comm_share.mean(), 1)),
     ["13.3 against 12.9 percent"]),
    ("top-5 density vs city", (round(_top5.density.mean(), -2), round(t.density.mean(), -2)),
     ["8,400 people per square kilometre against 9,300"]),
    ("W Broadway and W 4th ratios", (round(_top5.iloc[0]._ratio, 1), round(_top5.iloc[2]._ratio, 1)),
     ["come in 5.9 and 3.3 times above"]),

    # --- MAUP, re-derived from the saved run --------------------------------------
    ("local areas fit", r2(maup[maup.scheme == "local_areas"].deviance_explained.iloc[0]),
     ["rose from 0.73 to 0.88"]),
    ("tract fit in MAUP file matches", r2(maup[maup.scheme == "tracts"].deviance_explained.iloc[0]),
     ["rose from 0.73 to"]),
    ("MAUP 90", maup_row(90), [maup_row(90)]),
    ("MAUP 60", maup_row(60), [maup_row(60)]),
    ("MAUP 40", maup_row(40), [maup_row(40)]),
    ("MAUP density ≥98% at 60 and 90", [round(100 * (maup[maup.scheme == f"random_{k}"].p_log_density < .05).mean())
                                        for k in (60, 90)], ["in 98 to 100 percent of random"]),
    ("MAUP density at 40, runs of 200", (int((maup[maup.scheme == "random_40"].p_log_density < .05).sum()),
                                         int((maup.scheme == "random_40").sum())),
     ["and in 177 of 200 at 40"]),
    ("density holds in both robustness variants",
     bool(P(pres_stops, "log_density") < .05 and P(pres_nodt, "log_density") < .05 and P(pres, "log_density") < .05),
     ["It is significant in the main model, without Downtown, and with stop counts",
      "the only factor that stays significant in every robustness check"]),
    ("zoning steadier than transit under redrawn boundaries",
     all((maup[maup.scheme == f"random_{k}"].p_zoning_10pt < .05).mean()
         > (maup[maup.scheme == f"random_{k}"].p_log_transit < .05).mean() for k in (40, 60, 90)),
     ["zoning is the steadier when the tract boundaries are redrawn"]),
    ("MAUP income range", sorted({round(100 * (maup[maup.scheme == f"random_{k}"].p_log_income < .05).mean())
                                  for k in (40, 60, 90)}), ["in 4 to 6 percent of runs"]),

    # --- where the bylaw permits retail and little has appeared ---------------
    ("zoning vs retail rank correlation", r2(spearmanr(t.comm_share, t.biz_density)[0]),
     ["rank correlation of 0.92"]),
    ("tracts zoned 10 percent or more", int((t.comm_share >= 10).sum()),
     ["Of the 41 tracts zoned at least 10 percent", "Of the 41 tracts with at least 10 percent"]),
    ("of those, below citywide median density",
     int(((t.comm_share >= 10) & (t.biz_density < t.biz_density.median())).sum()),
     ["<strong>none</strong> falls below the citywide median of 59 licences",
      "commercial, none falls below the citywide median of 59 records"]),
    ("tracts with 0.05 km2 or more zoned", int((t.comm_m2 / 1e6 >= 0.05).sum()), ["Across the 55 tracts carrying"]),
    ("median businesses per km2 of zoned land", round(_fill.median()), ["the median is 1,010 licences"]),
    ("lowest fill", round(_fill.min()), [">196<"]),
    ("worst-fill tract storefront units", int(_worst.units), ["records two units there"]),
    ("Strathcona E Hastings vacancy", round(100 * _hast.vacant / _hast.units, 1), [">23.4%<"]),
    ("shortfall tracts that can be rated", int((_short.units >= MIN_SURVEYED_UNITS).sum()),
     ["Of the four that carry enough"]),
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

WORDS = {2: "two", 3: "three", 4: "four", 6: "six", 8: "eight", 20: "twenty", 21: "21",
         39: "thirty-nine"}


def _tokens(v):
    """Flatten a recomputed value into the pieces that must appear in the page."""
    if isinstance(v, (list, tuple)):
        return [x for e in v for x in _tokens(e)]
    return [v]


def _forms(x):
    """Ways a recomputed number can legitimately be written in the page."""
    if isinstance(x, str):
        return [x.lower()]
    x = float(x)
    out = {f"{x:g}", f"{x:,.0f}" if x == round(x) else f"{x:g}"}
    if x < 0:
        out.add(f"minus {abs(x):g}")
    if x == 0:
        out.add("none")
    if 0 < abs(x) < 1:
        out |= {f"{x:.2f}", f"{x:.3f}", f"{x:.4f}", f"{x * 100:.0f}"}   # 0.73 also as 73%
    if x == round(x) and int(x) in WORDS:
        out.add(WORDS[int(x)])
    return [f.lower() for f in out]


fails, checked = [], 0
for label, value, needles in CHECKS:
    checked += 1
    if isinstance(value, (bool, np.bool_)):
        # A yes/no claim: the page states it, so the data must agree.
        if not value:
            fails.append(f"{label}: the page states this, but the data says otherwise")
            continue
        toks = []
    else:
        toks = _tokens(value)
    # Every listed phrase must be present: each is a place the page states this figure.
    hits = [n for n in needles if re.sub(r"\s+", " ", n) in html_flat]
    missing = [n for n in needles if n not in hits]
    if missing:
        fails.append(f"{label}: recomputed {value!r}, but {missing} not in the page")
        continue
    # The phrase found must carry the recomputed number, not a number typed once
    # and never compared again.
    for tok in toks:
        if not any(any(f in h.lower() for f in _forms(tok)) for h in hits):
            fails.append(f"{label}: page phrase {hits[0]!r} does not carry the recomputed {tok!r}")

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
# Claims retracted on 6 December 2026 when the models were corrected (models.py).
STALE += ["businesses per square", "What Zoning Reveals", "p below 0.0001", "&lt;0.0001", "&minus;0.0114", "5&nbsp;pts", "5 pts", "p 0.38",
          "p 0.10", "71 percent", "59 percent of", "to 0.85", "highest incomes",
          "Income tells you something", "strongest term in the model", "zoning leads at every"]
for s in STALE:
    if re.sub(r"\s+", " ", s) in prose:
        fails.append(f"stale figure from the uncorrected version still in the prose: {s!r}")

# The <head> carries the text link previews show (meta description, og tags).
# It sits outside the prose scan, which is how retracted claims survived there.
head = html[: html.index("<body")]
for s in STALE + ["Income decides", "Household income mattered", "strongest individual relationship"]:
    if s in head:
        fails.append(f"retracted claim in the page <head> (share preview): {s!r}")
checked += 1

# The map annotations are injected as data, outside the prose scanned above, which
# is how an overstated "the city's highest incomes" caption once got through. Check
# every annotation's numbers against the tract file directly.
ann = json.loads(re.search(r"const ANNOTATIONS\s*=\s*(\{.*?\});\n", html, re.S).group(1))
by_id = t.set_index("CTUID")
for layer, notes in ann.items():
    for n in notes:
        r = by_id.loc[n["ctuid"]]
        v = n["value"]
        checked += 1
        if "highest" in v or "lowest" in v:
            fails.append(f"annotation on {layer} makes a superlative claim: {v!r}")
        if "densest" in v and n["ctuid"] != t.loc[t.biz_density.idxmax(), "CTUID"]:
            fails.append(f"annotation {n['title']} says densest, but it is not the densest tract")
        if layer == "biz_density" and "licence records per km" in v and "in this tract" in v:
            if not v.startswith(f"{r.biz_density:,.0f} licence records"):
                fails.append(f"licence-density annotation {n['title']} wrong: {v!r}")
        if layer == "comm_share" and "% of this tract" in v:
            if not v.startswith(f"{r.comm_share:.0f}%") and not v.startswith(f"{r.comm_share:.1f}%"):
                fails.append(f"zoning annotation {n['title']} wrong: {v!r}")
        if layer == "vac_rate":
            want = f"{int(r.vacant)} of {int(r.units)}"
            if want not in v or f"({r.vac_rate:.0f}%)" not in v:
                fails.append(f"vacancy annotation {n['title']} wrong: {v!r}")
            if "median income" in v and f"${r.median_hh_income:,.0f}" not in v:
                fails.append(f"vacancy annotation {n['title']} income wrong: {v!r}")
        if layer == "ratio" and "fitted" in v and "observed against" in v:
            if f"{r.biz_density:.0f} observed against {by_id.loc[n['ctuid']]._fitted:.0f} fitted" not in v:
                fails.append(f"model-error annotation {n['title']} wrong: {v!r}")
        if n["ctuid"] == "9330049.02":
            fails.append("annotation points at the Granville Island zoning artefact")

print(f"checked {checked} figures plus {len(STALE)} stale-value guards")
if fails:
    print(f"\nFAILED ({len(fails)}):")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("all figures on the page reconcile with the source data")
