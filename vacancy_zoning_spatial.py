#!/usr/bin/env python3
"""
Vancouver retail: does location predict survival, or only presence?
===================================================================
Third and final stage of the analysis. The earlier scripts tested whether a
density/transit/income index predicts where storefronts are. This one asks the
harder question, adds the two controls a reviewer would ask for, and corrects
the regression for spatial dependence.

WHAT THIS STAGE ADDED
---------------------
1. A better dependent variable. The City of Vancouver physically surveys every
   ground floor unit on its commercial streets. The 2021 wave holds 8,169 units
   and, critically, records which ones are VACANT. That is a direct measure of
   retail survival, not a proxy.
2. Commercial zoning as a control. You cannot open a shop where retail use is
   not permitted, so some of the apparent density effect could be regulation.
3. Spatial regression. Adjacent tracts are not independent observations, so OLS
   standard errors are understated.

THE RESULT
----------
  Predicting where storefronts ARE        R2 0.710
  Predicting whether they STAY OPEN       pseudo R2 0.127

Location explains more than five times as much about where shops open than about
whether they last. But the remainder is not noise, and the interesting part is
which variable carries it.

  Binomial GLM on vacancy (vacant successes out of units surveyed):
    income             -0.0114   p <0.0001   <- strongest term
    transit            +0.0049   p  0.039
    density            -0.0034   p  0.034
    commercial zoning  -0.0019   p  0.32

Income is the weakest input for predicting where storefronts ARE (p 0.098, lifts
the fit by 0.004) and the strongest for predicting whether they SURVIVE. And the
reverse holds for zoning: the best predictor of presence, no use against vacancy.
The two questions want different variables.

A CORRECTION THAT CHANGED THE ANSWER
------------------------------------
An earlier run of this analysis assigned each commercial zoning polygon whole to
the tract containing its centroid. That is fine for the 181 small C-zone strips
and badly wrong for the large district polygons: the 1.28 km2 Downtown District
landed entirely in one 0.86 km2 tract, producing a tract at 404 percent
commercial (hidden by a clip at 100) and leaving several downtown tracts reading
zero. Measuring zoning by true areal intersection moves the presence fit from
0.658 to 0.710, raises zoning-alone from 0.239 to 0.587, and drops transit from
p 0.0012 to p 0.38. Commercial zoning follows the arterials the buses run on, so
a bad zoning measurement shows up as a transit effect.

A NOTE ON WHY THE MODEL MATTERS HERE
------------------------------------
Fitting vacancy with unweighted OLS on the rate gives R2 0.080 and income at
p 0.35, which reads as "nothing predicts vacancy." That is an artefact. A vacancy
rate is a proportion: 26% off 38 units carries far more uncertainty than 26% off
400, and unweighted OLS treats them as equally informative. Weighting by units
raises the fit to 0.135, and the binomial GLM to a pseudo R2 of 0.127 with income
at p <0.0001. Always weight a proportion by its denominator.

ZONING
------
Commercial zoning is the single strongest predictor of storefront presence. Alone
it reaches R2 0.587, nearly the 0.710 of all four inputs together. Adding it to
density, transit and income lifts the fit from 0.618 to 0.710 and collapses the
transit coefficient, because commercial zoning follows the arterials the buses
run on and absorbs the variance transit was standing in for.

SPATIAL DEPENDENCE
------------------
  Moran's I on OLS residuals  +0.125  p 0.014   -> OLS p-values are optimistic

                      OLS      spatial lag   spatial error
    comm zoning     p<0.001     p<0.001        p<0.001
    density         p<0.001     p<0.001        p<0.001
    income          p 0.098     p 0.10         p 0.047
    transit         p 0.38      p 0.42         p 0.19
    fit              0.710       0.716          0.709

Zoning and density hold everywhere and transit fails everywhere. Income is the
one term that moves, reaching the edge of significance only under the spatial
error specification. The defensible claim is that income is never a positive
predictor of storefront density; depending on specification it is either null or
weakly negative.

INPUTS
------
  tracts_v6.gpkg   tracts with census, transit, licence, survey and corrected
                   areal zoning fields
Produced by the earlier stage scripts plus the storefront/zoning joins.

USAGE
-----
  python3 2026-11-30-vacancy-zoning-spatial.py
"""

from pathlib import Path
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.api as sm
from esda.moran import Moran
from libpysal.weights import Queen
from scipy.stats import spearmanr
from statsmodels.stats.proportion import proportion_confint
from spreg import ML_Error, ML_Lag

warnings.filterwarnings("ignore")

HERE = Path(__file__).parent
TRACTS = HERE / "data" / "tracts_v6.gpkg"

# Fixed reference values, so scores stay comparable across reruns and cities.
DENSITY_REF, TRANSIT_REF, INCOME_REF, COMM_REF = 15000.0, 40000.0, 120000.0, 50.0
MIN_SURVEYED_UNITS = 20   # tracts below this have too few units for a vacancy rate

PREDICTORS = ["s_density", "s_transit", "s_income", "s_comm"]
LABELS = {"s_density": "density", "s_transit": "transit",
          "s_income": "income", "s_comm": "comm zoning"}


def load() -> gpd.GeoDataFrame:
    t = gpd.read_file(TRACTS)
    t["s_density"] = (t.density / DENSITY_REF * 100).clip(upper=100)
    t["s_transit"] = (t.transit_density / TRANSIT_REF * 100).clip(upper=100)
    t["s_income"] = (t.median_hh_income / INCOME_REF * 100).clip(upper=100)
    t["s_comm"] = (t.comm_share / COMM_REF * 100).clip(upper=100)
    return t


def presence_models(t: gpd.GeoDataFrame) -> None:
    """Does each added control change how well we predict where shops are?"""
    y = np.log1p(t.biz_density)
    print("1. PREDICTING WHERE STOREFRONTS ARE")
    specs = {
        "income .45 / density .40 / transit .15": None,   # the original index
        "density + transit": ["s_density", "s_transit"],
        "+ income": ["s_density", "s_transit", "s_income"],
        "+ commercial zoning": PREDICTORS,
        "zoning alone": ["s_comm"],
    }
    for label, cols in specs.items():
        if cols is None:
            idx = .45 * t.s_income + .40 * t.s_density + .15 * t.s_transit
            r2 = np.corrcoef(idx, y)[0, 1] ** 2
            print(f"   {label:<40} R2 {r2:.3f}")
            continue
        fit = sm.OLS(y, sm.add_constant(t[cols])).fit()
        print(f"   {label:<40} R2 {fit.rsquared:.3f}")


def vacancy_models(t: gpd.GeoDataFrame) -> None:
    """The same inputs, against survival instead of presence."""
    m = t[t.units >= MIN_SURVEYED_UNITS]
    print(f"\n2. PREDICTING WHETHER THEY STAY OPEN  ({len(m)} tracts with "
          f">={MIN_SURVEYED_UNITS} surveyed units)")
    for col in PREDICTORS:
        rho, p = spearmanr(m[col], m.vac_rate)
        print(f"   {LABELS[col]:<13} vs vacancy rate   rho {rho:+.3f}   p {p:.3f}")
    ols = sm.OLS(m.vac_rate, sm.add_constant(m[PREDICTORS])).fit()
    glm = sm.GLM(np.c_[m.vacant, m.units - m.vacant],
                 sm.add_constant(m[PREDICTORS]),
                 family=sm.families.Binomial()).fit()
    pseudo = 1 - glm.deviance / glm.null_deviance
    print(f"\n   unweighted OLS on the rate   R2 {ols.rsquared:.3f}   (misleading, see docstring)")
    print(f"   binomial GLM on vacant/units  pseudo R2 {pseudo:.3f}   (correct for a proportion)")
    for col in PREDICTORS:
        print(f"      {LABELS[col]:<11}{glm.params[col]:+.4f}   p {glm.pvalues[col]:.4f}")
    print("   -> income is the strongest term here and the weakest in the presence model.")

    lo, hi = proportion_confint(m.vacant, m.units, method="wilson")
    half = ((hi - lo) / 2 * 100)
    print(f"\n   median 95% CI half-width on a tract rate: +/-{np.median(half):.1f} points")
    print(f"   detectable correlation at 80% power with n={len(m)}: about "
          f"{2.8 / np.sqrt(len(m)):.2f}")
    print("   -> a null here rules out moderate effects, not weak ones.")

    print("\n   highest vacancy:")
    for _, r in m.nlargest(4, "vac_rate").iterrows():
        print(f"     {r.local_area:<20} {str(r.main_street):<16} "
              f"{int(r.vacant):>3} of {int(r.units):>3} empty  {r.vac_rate:>5.1f}%")
    print("   lowest vacancy:")
    for _, r in m.nsmallest(4, "vac_rate").iterrows():
        print(f"     {r.local_area:<20} {str(r.main_street):<16} "
              f"{int(r.vacant):>3} of {int(r.units):>3} empty  {r.vac_rate:>5.1f}%")


def spatial_models(t: gpd.GeoDataFrame) -> None:
    """Adjacent tracts are not independent, so OLS understates the errors."""
    y = np.log1p(t.biz_density)
    w = Queen.from_dataframe(t, use_index=False)
    w.transform = "r"

    ols = sm.OLS(y, sm.add_constant(t[PREDICTORS])).fit()
    mi = Moran(ols.resid.values, w)
    print(f"\n3. SPATIAL DEPENDENCE")
    print(f"   Moran's I on OLS residuals  {mi.I:+.3f}  p {mi.p_sim:.4f}")
    if mi.p_sim < 0.05:
        print("   Residuals are spatially clustered, so OLS p-values are optimistic.")

    yy, XX = y.values.reshape(-1, 1), t[PREDICTORS].values
    lag = ML_Lag(yy, XX, w=w, name_x=PREDICTORS)
    err = ML_Error(yy, XX, w=w, name_x=PREDICTORS)
    print(f"\n   {'':<13}{'OLS':>16}{'spatial lag':>16}{'spatial error':>16}")
    for i, col in enumerate(PREDICTORS):
        print(f"   {LABELS[col]:<13}"
              f"{ols.params[col]:+.3f} (p{ols.pvalues[col]:.2f}){'':>2}"
              f"{lag.betas[i+1][0]:+.3f} (p{lag.z_stat[i+1][1]:.2f}){'':>2}"
              f"{err.betas[i+1][0]:+.3f} (p{err.z_stat[i+1][1]:.2f})")
    print(f"   {'fit':<13}{ols.rsquared:>10.3f}{lag.pr2:>16.3f}{err.pr2:>16.3f}")
    print(f"   rho {lag.betas[-1][0]:+.3f}   lambda {err.betas[-1][0]:+.3f}")


def income_composition(t: gpd.GeoDataFrame) -> None:
    """The citywide income correlation is Simpson's paradox, not an effect."""
    print("\n4. THE INCOME CORRELATION IS COMPOSITION")
    band = pd.qcut(t.density, 3, labels=["low density", "mid density", "high density"])
    rho, _ = spearmanr(t.median_hh_income, t.biz_density)
    print(f"   {'all tracts':<16} rho {rho:+.3f}")
    for name, g in t.groupby(band, observed=True):
        rho, _ = spearmanr(g.median_hh_income, g.biz_density)
        print(f"   {name:<16} rho {rho:+.3f}")
    print("   Near zero inside comparable density. Wealthy tracts are low-density ones.")


def main() -> None:
    t = load()
    print(f"{len(t)} tracts | {int(t.units.sum()):,} surveyed storefront units | "
          f"{int(t.vacant.sum()):,} vacant "
          f"({100 * t.vacant.sum() / t.units.sum():.1f}%)\n")
    presence_models(t)
    vacancy_models(t)
    spatial_models(t)
    income_composition(t)


if __name__ == "__main__":
    main()
