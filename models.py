#!/usr/bin/env python3
"""
The two models the published piece rests on, defined once.

make_web.py, verify_published_figures.py, vacancy_zoning_spatial.py and
maup_reaggregation.py all import from here, so the page, the verifier and the
analysis cannot fit different models by accident.

PRESENCE: where licence records are
-----------------------------------
Negative binomial regression on the COUNT of qualifying licence records per
tract, with log land area as an offset.

Why a count model and not OLS on licence density. The earlier model regressed
log(licences per km2) on population per km2 and departures per km2. All three
share the same denominator, tract area, and census tracts are drawn to hold a
similar number of people, so population density is mostly 1 / area. Area alone
then "explains" 41 percent of licence density before any real input is added.
Modelling counts with an area offset removes that shared denominator.

Inputs enter on their natural scales, uncapped:
  log population density   (people per km2)
  log transit service      (scheduled weekly departures per km2)
  log household income     (tract median)
  commercial zoning        (percent of tract area, per 10 points)
The earlier model capped each input at a fixed reference (20 tracts were cut
off at the density cap). Capping a regressor throws away exactly the variation
at the top end that carries the signal.

Standard errors are clustered by the City's 22 local areas, because adjacent
tracts are not independent.

VACANCY: which storefronts sit empty
------------------------------------
Beta-binomial regression of vacant units out of units surveyed, on the same
four inputs, over tracts with at least 20 surveyed units.

Why beta-binomial and not binomial. A binomial model assumes every surveyed
unit is an independent coin flip at the tract's rate. Units on one street are
not independent: a dead block empties together. The binomial fit here has a
Pearson dispersion of about 3.2, three times what it assumes, which makes its
p-values far too small. The beta-binomial estimates that extra spread.
"""
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import special as sp
from statsmodels.base.model import GenericLikelihoodModel

warnings.filterwarnings("ignore")

MIN_SURVEYED_UNITS = 20
X_COLS = ["log_density", "log_transit", "log_income", "zoning_10pt"]
LABELS = {"log_density": "population density", "log_transit": "transit service",
          "log_income": "household income", "zoning_10pt": "commercial zoning"}


def prepare(t: pd.DataFrame) -> pd.DataFrame:
    """Add the model inputs. Uses the corrected areal zoning fields."""
    t = t.copy()
    t["comm_share"] = t["comm_share_new"]
    t["comm_m2"] = t["comm_m2_new"]
    t["log_density"] = np.log(t.density)
    t["log_transit"] = np.log(t.transit_density)
    t["log_income"] = np.log(t.median_hh_income)
    t["zoning_10pt"] = t.comm_share / 10.0
    t["log_area"] = np.log(t.LANDAREA)
    return t


# ---------------------------------------------------------------- presence ----
def fit_presence(t: pd.DataFrame, cols=None, groups=None):
    """NB2 count model with log-area offset. Clustered SEs when groups given."""
    cols = X_COLS if cols is None else cols
    X = sm.add_constant(t[cols], has_constant="add")
    mod = sm.NegativeBinomial(t.biz.values, X, offset=t.log_area.values,
                              loglike_method="nb2")
    if groups is None:
        return mod.fit(disp=0, maxiter=500)
    return mod.fit(disp=0, maxiter=500, cov_type="cluster",
                   cov_kwds={"groups": pd.factorize(groups)[0]})


def presence_fit_stats(res, t: pd.DataFrame) -> dict:
    """Plain-language fit measures for the count model.

    deviance_explained: share of the null model's deviance removed, holding the
      dispersion at its fitted value. The count-model analogue of R2.
    """
    mu = res.predict()
    y = t.biz.values
    alpha = res.params["alpha"]
    def dev(m):
        with np.errstate(divide="ignore", invalid="ignore"):
            a = np.where(y > 0, y * np.log(y / m), 0.0)
        b = (y + 1 / alpha) * np.log((y + 1 / alpha) / (m + 1 / alpha))
        return 2 * np.sum(a - b)
    null_mu = np.exp(np.log(y.sum() / t.LANDAREA.sum()) + t.log_area.values)
    return {"deviance_explained": 1 - dev(mu) / dev(null_mu),
            "alpha": alpha}


def presence_fitted_density(res, t: pd.DataFrame) -> np.ndarray:
    """Fitted licence records per km2, for the model-error layer."""
    return res.predict() / t.LANDAREA.values


# ----------------------------------------------------------------- vacancy ----
class BetaBinomial(GenericLikelihoodModel):
    """Beta-binomial regression with a logit mean and a constant
    over-dispersion parameter rho = 1 / (1 + a + b), estimated on log-odds."""

    def __init__(self, endog, exog, n_trials, **kw):
        self.n_trials = np.asarray(n_trials, float)
        super().__init__(endog, exog, **kw)

    def nloglikeobs(self, params):
        beta, logit_rho = params[:-1], params[-1]
        mu = 1 / (1 + np.exp(-(self.exog @ beta)))
        rho = 1 / (1 + np.exp(-logit_rho))
        s = (1 - rho) / rho
        a, b = mu * s, (1 - mu) * s
        k, n = self.endog, self.n_trials
        ll = (sp.gammaln(n + 1) - sp.gammaln(k + 1) - sp.gammaln(n - k + 1)
              + sp.betaln(k + a, n - k + b) - sp.betaln(a, b))
        return -ll

    def fit(self, start_params=None, **kw):
        if start_params is None:
            glm = sm.GLM(np.c_[self.endog, self.n_trials - self.endog], self.exog,
                         family=sm.families.Binomial()).fit()
            start_params = np.r_[glm.params, -3.0]
        return super().fit(start_params=start_params, method="bfgs", maxiter=2000,
                           disp=0, **kw)


def surveyed(t: pd.DataFrame) -> pd.DataFrame:
    return t[t.units >= MIN_SURVEYED_UNITS].copy()


def fit_vacancy(m: pd.DataFrame, cols=None):
    cols = X_COLS if cols is None else cols
    X = sm.add_constant(m[cols], has_constant="add")
    names = list(X.columns) + ["logit_rho"]
    res = BetaBinomial(m.vacant.values.astype(float), X.values,
                       m.units.values, extra_params_names=["logit_rho"]).fit()
    res.names = names
    return res


def vacancy_table(res) -> pd.DataFrame:
    return pd.DataFrame({"coef": res.params, "se": res.bse, "p": res.pvalues},
                        index=res.names)


def binomial_dispersion(m: pd.DataFrame, cols=None) -> float:
    cols = X_COLS if cols is None else cols
    g = sm.GLM(np.c_[m.vacant, m.units - m.vacant],
               sm.add_constant(m[cols], has_constant="add"),
               family=sm.families.Binomial()).fit()
    return g.pearson_chi2 / g.df_resid


# ------------------------------------------------------- spatial dependence ----
MORAN_SEED, MORAN_PERMUTATIONS = 20261206, 9999


def moran_on(resid, gdf):
    """Moran's I on residuals with queen weights, row-standardised. Seeded so
    the permutation p-value is identical on every run."""
    from esda.moran import Moran
    from libpysal.weights import Queen
    w = Queen.from_dataframe(gdf.reset_index(drop=True), use_index=False,
                             silence_warnings=True)
    w.transform = "r"
    np.random.seed(MORAN_SEED)
    return Moran(np.asarray(resid), w, permutations=MORAN_PERMUTATIONS)


def presence_pearson_resid(res, t):
    mu = res.predict()
    return (t.biz.values - mu) / np.sqrt(mu + res.params["alpha"] * mu ** 2)


def vacancy_pearson_resid(res, m):
    X = sm.add_constant(m[X_COLS], has_constant="add").values
    mu = 1 / (1 + np.exp(-(X @ res.params[:-1])))
    rho = 1 / (1 + np.exp(-res.params[-1]))
    n = m.units.values
    var = n * mu * (1 - mu) * (1 + (n - 1) * rho)
    return (m.vacant.values - n * mu) / np.sqrt(var)


def vacancy_predicted_rate(res, m):
    X = sm.add_constant(m[X_COLS], has_constant="add").values
    return 100 / (1 + np.exp(-(X @ res.params[:-1])))
