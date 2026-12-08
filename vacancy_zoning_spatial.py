#!/usr/bin/env python3
"""
Vancouver retail: does location predict where shops are, and which sit empty?
============================================================================
Prints every model result the published page rests on. The models themselves
are defined once in models.py; this script, make_web.py and
verify_published_figures.py all import them from there.

PRESENCE  negative binomial on licence counts, log-area offset, standard errors
          clustered by the City's 22 local areas
VACANCY   beta-binomial on vacant units out of units surveyed, tracts with at
          least 20 surveyed units

HISTORY
-------
6 Dec 2026. Both models replaced. The earlier presence model was OLS on
log(licences per km2) with each input capped at a fixed reference. Licences,
population and departures were all divided by tract area, and tracts hold
similar populations by design, so area alone explained 41 percent of the
outcome. The earlier vacancy model was a plain binomial with a Pearson
dispersion of about 3.1, which made its p-values far too small. The headline it
supported, "income is the strongest predictor of vacancy, p < 0.0001", does not
survive: under the beta-binomial no input is significant, and the income signal
that does appear on its own comes from Strathcona and Downtown. See
docs/data-audit.md.

30 Nov 2026. Commercial zoning re-measured by true areal overlap rather than by
polygon centroid.

USAGE
-----
  python3 vacancy_zoning_spatial.py
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from models import (LABELS, X_COLS, binomial_dispersion, fit_presence, fit_vacancy,
                    moran_on, prepare, presence_fit_stats, presence_fitted_density,
                    presence_pearson_resid, surveyed, vacancy_pearson_resid,
                    vacancy_predicted_rate, vacancy_table)

HERE = Path(__file__).parent
TRACTS = HERE / "data" / "tracts_v6.gpkg"
SPLIT = ["Downtown", "Strathcona"]


def presence(t: pd.DataFrame) -> None:
    print("1. WHERE LICENCE RECORDS ARE  (negative binomial, area offset)")
    for cols in (["log_income"], ["log_density"], ["zoning_10pt"], ["log_transit"],
                 ["log_density", "log_transit"], ["log_density", "zoning_10pt"], X_COLS):
        dev = presence_fit_stats(fit_presence(t, cols), t)["deviance_explained"]
        print(f"   {' + '.join(LABELS[c] for c in cols):<70} deviance explained {dev:.3f}")
    res = fit_presence(t, groups=t.local_area)
    plain = fit_presence(t)
    print("\n   all four, p clustered by local area:")
    for c in X_COLS:
        print(f"     {LABELS[c]:<20} coef {res.params[c]:+.3f}   p {res.pvalues[c]:.4f}")
    print(f"   doubling density   -> {100 * (2 ** plain.params.log_density - 1):+.0f}% records")
    print(f"   doubling transit   -> {100 * (2 ** plain.params.log_transit - 1):+.0f}% records")
    print(f"   +10 points zoned   -> {100 * (np.exp(plain.params.zoning_10pt) - 1):+.0f}% records")
    mi = moran_on(presence_pearson_resid(plain, t), t)
    print(f"   Moran's I on residuals {mi.I:+.3f}  p {mi.p_sim:.4f}")
    fitted = presence_fitted_density(plain, t)
    print(f"   rank correlation, predicted vs actual licence density {spearmanr(t.biz_density, fitted)[0]:.3f}")

    print("\n   robustness (p, clustered):")
    t = t.copy()
    t["log_stops"] = np.log(t.n_stops / t.LANDAREA)
    stops = fit_presence(t, ["log_density", "log_stops", "log_income", "zoning_10pt"], groups=t.local_area)
    nd = t[t.local_area != "Downtown"]
    nodt = fit_presence(nd, groups=nd.local_area)
    print(f"     {'':<20}{'main':>10}{'stops':>10}{'no Downtown':>14}")
    for c, cs in zip(X_COLS, ["log_density", "log_stops", "log_income", "zoning_10pt"]):
        print(f"     {LABELS[c]:<20}{res.pvalues[c]:>10.4f}{stops.pvalues[cs]:>10.4f}{nodt.pvalues[c]:>14.4f}")


def vacancy(t: pd.DataFrame) -> None:
    m = surveyed(t)
    print(f"\n2. WHICH STOREFRONTS SIT EMPTY  ({len(m)} tracts with >=20 surveyed units)")
    print(f"   plain binomial Pearson dispersion {binomial_dispersion(m):.2f}  (1.0 if the binomial held)")
    res = fit_vacancy(m)
    tb = vacancy_table(res)
    print("   beta-binomial, all four:")
    for c in X_COLS:
        print(f"     {LABELS[c]:<20} coef {tb.loc[c, 'coef']:+.3f}   p {tb.loc[c, 'p']:.4f}")
    print(f"   rank correlation, predicted vs actual vacancy rate "
          f"{spearmanr(vacancy_predicted_rate(res, m), m.vac_rate)[0]:.3f}")
    mi = moran_on(vacancy_pearson_resid(res, m), m)
    print(f"   Moran's I on residuals {mi.I:+.3f}  p {mi.p_sim:.4f}")

    inc = vacancy_table(fit_vacancy(m, ["log_income"])).loc["log_income"]
    inc_ns = vacancy_table(fit_vacancy(m[m.local_area != "Strathcona"], ["log_income"])).loc["log_income"]
    print(f"\n   income alone            p {inc.p:.4f}")
    print(f"   income alone, no Strathcona  p {inc_ns.p:.4f}")
    print("   leave one local area out, income coefficient in the full model:")
    for a in sorted(m.local_area.unique()):
        r = vacancy_table(fit_vacancy(m[m.local_area != a])).loc["log_income"]
        print(f"     without {a:<26} {r.coef:+.3f}   p {r.p:.3f}")

    ds, rest = t[t.local_area.isin(SPLIT)], t[~t.local_area.isin(SPLIT)]
    print(f"\n   Downtown + Strathcona: {int(ds.vacant.sum())} of {int(ds.units.sum())} vacant "
          f"({100 * ds.vacant.sum() / ds.units.sum():.1f}%), "
          f"{100 * ds.vacant.sum() / t.vacant.sum():.1f}% of all vacant units")
    print(f"   rest of city:          {int(rest.vacant.sum())} of {int(rest.units.sum())} vacant "
          f"({100 * rest.vacant.sum() / rest.units.sum():.1f}%)")
    mr = m[~m.local_area.isin(SPLIT)]
    q = pd.qcut(mr.median_hh_income, 4, labels=list("abcd"))
    print("   income quartiles outside them, poorest to richest: " + ", ".join(
        f"{100 * mr[q == k].vacant.sum() / mr[q == k].units.sum():.1f}%" for k in "abcd"))


def income_composition(t: pd.DataFrame) -> None:
    print("\n3. THE CITYWIDE INCOME CORRELATION IS COMPOSITION")
    band = pd.qcut(t.density, 3, labels=["low density", "mid density", "high density"])
    print(f"   {'all tracts':<16} rho {spearmanr(t.median_hh_income, t.biz_density)[0]:+.3f}")
    for name, g in t.groupby(band, observed=True):
        print(f"   {name:<16} rho {spearmanr(g.median_hh_income, g.biz_density)[0]:+.3f}")


def main() -> None:
    t = prepare(gpd.read_file(TRACTS))
    print(f"{len(t)} tracts | {int(t.biz.sum()):,} licence records | "
          f"{int(t.units.sum()):,} surveyed units | {int(t.vacant.sum()):,} vacant\n")
    presence(t)
    vacancy(t)
    income_composition(t)
    print("\nBoundary (MAUP) test: python3 maup_reaggregation.py")


if __name__ == "__main__":
    main()
