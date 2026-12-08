#!/usr/bin/env python3
"""Build the web payload (tract GeoJSON + neighbourhood aggregates) from the
corrected tract file, and inject it into the template."""
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from models import fit_presence, prepare, presence_fitted_density

HERE = Path(__file__).parent
MIN_SURVEYED_UNITS = 20

# Fixed references, so scores stay comparable across reruns and cities.
DENSITY_REF, TRANSIT_REF, INCOME_REF, COMM_REF = 15000.0, 40000.0, 120000.0, 50.0

t = prepare(gpd.read_file(HERE / "data" / "tracts_v6.gpkg"))   # corrected areal zoning

t["s_density"] = (t.density / DENSITY_REF * 100).clip(upper=100)
t["s_transit"] = (t.transit_density / TRANSIT_REF * 100).clip(upper=100)
t["s_income"] = (t.median_hh_income / INCOME_REF * 100).clip(upper=100)
t["s_comm"] = (t.comm_share / COMM_REF * 100).clip(upper=100)

# A descriptive screening index, not the model: the two inputs that are public
# and simplest to screen on, each against a fixed reference. The model itself is
# in models.py.
t["score_v2"] = 0.5 * t.s_density + 0.5 * t.s_comm

# Model residual: how many licence records a tract actually has against how many
# the presence model (negative binomial, area offset; models.py) expects. The
# ratio is what the map shows, because "twice as many shops as predicted" reads
# where a log residual does not.
_fit = fit_presence(t)
t["fitted"] = presence_fitted_density(_fit, t)
t["ratio"] = (t.biz_density + 1) / (t.fitted + 1)

t["surveyed"] = (t.units >= MIN_SURVEYED_UNITS).astype(int)
lo, hi = proportion_confint(t.vacant.fillna(0), t.units.replace(0, np.nan), method="wilson")
t["vac_lo"], t["vac_hi"] = (lo * 100).fillna(0), (hi * 100).fillna(0)
t["vac_rate"] = np.where(t.units > 0, 100 * t.vacant / t.units, 0.0)

WEB = ["CTUID", "local_area", "main_street", "population", "LANDAREA", "density",
       "median_hh_income", "transit_density", "comm_share", "biz", "biz_density",
       "food", "retail", "personal", "financial", "health", "units", "vacant",
       "vac_rate", "vac_lo", "vac_hi", "surveyed", "score_v2", "fitted", "ratio",
       "sample_names"]

w = t[WEB + ["geometry"]].copy()
for c in ["population", "biz", "food", "retail", "personal", "financial", "health",
          "units", "vacant", "surveyed"]:
    w[c] = w[c].fillna(0).astype(int)
for c in ["LANDAREA", "density", "median_hh_income", "transit_density", "comm_share",
          "biz_density", "vac_rate", "vac_lo", "vac_hi", "score_v2", "fitted", "ratio"]:
    w[c] = w[c].astype(float).round(4)
w["main_street"] = w.main_street.fillna("")
w["sample_names"] = w.sample_names.fillna("")
w["geometry"] = w.geometry.simplify(0.00008, preserve_topology=True)

gj = json.loads(w.to_json())
for i, f in enumerate(gj["features"]):
    f["id"] = i
    f.pop("bbox", None)

# ---- neighbourhood aggregates -------------------------------------------------
rows = []
for name, g in t.groupby("local_area"):
    area, pop = g.LANDAREA.sum(), g.population.sum()
    u, v = g.units.sum(), g.vacant.sum()
    if u >= MIN_SURVEYED_UNITS:
        l, h = proportion_confint(v, u, method="wilson")
        vac, vl, vh = 100 * v / u, 100 * l, 100 * h
    else:
        vac = vl = vh = None
    dens = pop / area
    comm = 100 * g.comm_m2.sum() / (area * 1e6)
    rows.append(dict(
        local_area=name, population=int(pop), density=round(dens, 1),
        income=round(np.average(g.median_hh_income, weights=np.maximum(pop and g.population, 1)), 0),
        transit=round(np.average(g.transit_density, weights=g.LANDAREA), 1),
        comm=round(comm, 2),
        shops_km2=round(g.biz.sum() / area, 1),
        vac=None if vac is None else round(vac, 2),
        vac_lo=None if vl is None else round(vl, 2),
        vac_hi=None if vh is None else round(vh, 2),
        score=round(0.5 * min(100, dens / DENSITY_REF * 100)
                    + 0.5 * min(100, comm / COMM_REF * 100), 1)))
areas = sorted(rows, key=lambda r: -r["score"])


# ---- map annotations -----------------------------------------------------------
# Two notes per primary layer, anchored on a real tract and captioned with a figure
# recomputed here. Nothing in a note is typed by hand except the wording.
_c = t.geometry.centroid
t["_cx"], t["_cy"] = _c.x, _c.y
_sh = t[t.local_area == "Shaughnessy"]

def _tr(ctuid):
    return t[t.CTUID == ctuid].iloc[0]

def _note(ctuid, dx, dy, title, value):
    r = _tr(ctuid)
    return dict(ctuid=ctuid, lon=round(r._cx, 5), lat=round(r._cy, 5),
                dx=dx, dy=dy, title=title, value=value)

ANNOTATIONS = {
    "comm_share": [
        # Granville St, the most heavily zoned tract that is a real shopping street.
        # The one above it, Johnston St on Granville Island, is a measurement
        # artefact the report itself flags, so it is not used as an example here.
        _note("9330059.10", -95, -125, "Granville St",
              f"{_tr('9330059.10').comm_share:.0f}% of this tract in selected commercial districts"),
        _note("9330028.00", 24, 128, "Shaughnessy",
              f"{_tr('9330028.00').comm_share:.1f}% of this tract, almost entirely single-family"),
    ],
    "biz_density": [
        _note("9330066.01", -170, -70, "Robson St",
              f"{_tr('9330066.01').biz_density:,.0f} licence records per km\u00b2 in this tract, the city's densest"),
        _note("9330028.00", 24, 128, "Shaughnessy",
              f"{_sh.biz.sum() / _sh.LANDAREA.sum():.0f} licence records per km\u00b2 across the neighbourhood"),
    ],
    "ratio": [
        _note("9330056.02", 44, -118, "Commercial Drive",
              f"{_tr('9330056.02').biz_density:.0f} observed against "
              f"{_tr('9330056.02').fitted:.0f} fitted records per km\u00b2"),
        _note("9330001.01", -158, 66, "Champlain Crescent",
              f"{1 / _tr('9330001.01').ratio:.0f}\u00d7 below its fitted licence density"),
    ],
    "vac_rate": [
        _note("9330053.02", -128, -86, "East Hastings",
              f"{int(_tr('9330053.02').vacant)} of {int(_tr('9330053.02').units)} inventoried units "
              f"recorded vacant ({_tr('9330053.02').vac_rate:.0f}%)"),
        _note("9330024.00", -150, 54, "Dunbar St",
              f"{int(_tr('9330024.00').vacant)} of {int(_tr('9330024.00').units)} recorded vacant "
              f"({_tr('9330024.00').vac_rate:.0f}%), at a ${_tr('9330024.00').median_hh_income:,.0f} median income"),
    ],
}

# ---- where the bylaw permits retail and little has appeared ---------------------
# Measured against ZONED land, not tract land. Shops per km2 of tract is a
# density measure and answers a different question; shops per km2 of
# commercially zoned land asks whether the permission has been taken up.
# Restricted to tracts carrying a real amount of zoning, because the ratio is
# unstable when the denominator is a rounding error.
MIN_ZONED_KM2 = 0.05
t["comm_km2"] = t.comm_m2 / 1e6
_z = t[t.comm_km2 >= MIN_ZONED_KM2].copy()
_z["fill"] = _z.biz / _z.comm_km2
FILL_MEDIAN = _z.fill.median()
_short = _z.nsmallest(6, "fill")

CITY_VAC = 100 * t.vacant.sum() / t.units.sum()


def _vac_cell(r):
    """The vacancy cell: a rate, flagged when it is at or above the citywide
    figure, or 'not rated' where the survey count is under the threshold. The
    flag is on the cell, not the row, because it is the vacancy that is
    notable and not the tract as a whole."""
    if r.units < MIN_SURVEYED_UNITS:
        return '<td class="na">not rated</td>'
    v = 100 * r.vacant / r.units
    cls = " hi" if v >= CITY_VAC else ""
    return f'<td class="vac{cls}">{v:.1f}%</td>'


SHORTFALL_ROWS = "".join(
    f"<tr><td>{r.local_area} &middot; {r.main_street}</td>"
    f"<td>{r.comm_share:.0f}%</td>"
    f"<td>{r.comm_km2:.2f}</td>"
    f"<td>{int(r.biz)}</td>"
    f"<td>{r.fill:,.0f}</td>"
    f"{_vac_cell(r)}</tr>"
    for _, r in _short.iterrows())

_WORDS = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
          6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}

_n_below = int((t[t.comm_share >= 10].biz_density < t.biz_density.median()).sum())
_below_clause = ("<strong>none</strong> falls" if _n_below == 0 else
                 "<strong>one</strong> falls" if _n_below == 1 else
                 f"<strong>{_WORDS.get(_n_below, _n_below)}</strong> fall")

# Figures quoted in the prose around the table, all recomputed here.
_zoned10 = t[t.comm_share >= 10]
_rho = t.comm_share.corr(t.biz_density, method="spearman")
_ratable = _short[_short.units >= MIN_SURVEYED_UNITS]
_above = int((100 * _ratable.vacant / _ratable.units >= CITY_VAC).sum())
SHORTFALL_FACTS = {
    "rho": f"{_rho:.2f}",
    "n_zoned10": str(len(_zoned10)),
    # written as a whole clause so the sentence stays grammatical whatever the
    # count is, and so the page text changes if the count ever stops being zero
    "zoned10_below_clause": _below_clause,
    "median_biz_density": f"{t.biz_density.median():.0f}",
    "n_eligible": str(len(_z)),
    "fill_median": f"{FILL_MEDIAN:,.0f}",
    "worst_fill": f"{_short.fill.min():,.0f}",
    "worst_factor": f"{FILL_MEDIAN / _short.fill.min():.1f}",
    # spelled out, because the piece writes small counts as words elsewhere
    "n_ratable": _WORDS[len(_ratable)],
    "n_above_city_vac": _WORDS[_above],
    "city_vac": f"{CITY_VAC:.1f}",
}

# ---- words for the general reader -------------------------------------------
# The title and the short version are the top layer of the page, written with no
# jargon for any adult reader. Every number in them is checked by
# verify_published_figures.py against the data, so edit the words freely but
# keep the numbers or update the verifier with them.
TITLE = "Mapping Vancouver’s Shops: What Location Explains and What It Misses"
SHORT_VERSION = """\
    <p>I expected household income to decide where Vancouver&rsquo;s shops do well. It turned out
    to matter least.</p>
    <p>Shops cluster where many people live, where buses run often, and where the City allows
    shops. Downtown has about half its land zoned for shops and 506&nbsp;shop licences per square
    kilometre. Shaughnessy has about 1&nbsp;percent zoned and 7&nbsp;licences. Those three things,
    together with income, explain about three-quarters of the difference between areas. Income
    adds nothing once the other three are known.</p>
    <p>Empty storefronts are harder to explain. In 2021, about 1&nbsp;in&nbsp;8 street-level shop spaces
    stood empty, and none of the four could predict which ones. Dunbar is one of the two
    highest-income neighbourhoods in the city, with median household incomes around $122,000.
    About 1&nbsp;in&nbsp;5 of its storefronts was empty.</p>
    <p>The emptiest stretches were in Downtown and Strathcona, with about 16&nbsp;empty spaces in
    every 100. Across the rest of the city it was about 12.</p>
    <p>What keeps a storefront filled is mostly not on this map. Rent, lease terms and how long a
    business has been open all matter, and none of them are in this data.</p>
    <p>All figures are from 2021, a pandemic year. Its vacancy, 13.2&nbsp;percent, is the highest of
    any year in the City&rsquo;s published storefront data, which runs from 2020 to 2026. In 2026 it
    was 10.5&nbsp;percent.</p>"""

tpl = (HERE / 'template.html').read_text()
tpl = tpl.replace("__TITLE__", TITLE).replace("__SHORT_VERSION__", SHORT_VERSION)
for k, v in SHORTFALL_FACTS.items():
    tpl = tpl.replace("__SF_" + k.upper() + "__", v)
out = (tpl.replace("__SHORTFALL_ROWS__", SHORTFALL_ROWS)
          .replace("__GEOJSON__", json.dumps(gj, separators=(",", ":")))
          .replace("__AREAS__", json.dumps(areas, separators=(",", ":")))
          .replace("__ANNOTATIONS__", json.dumps(ANNOTATIONS, separators=(",", ":"))))
dest = HERE / "index.html"
dest.write_text(out)

if "__SF_" in out or "__SHORTFALL_ROWS__" in out:
    raise SystemExit("a shortfall placeholder was left unfilled in the template")

print(f"{sum(len(v) for v in ANNOTATIONS.values())} annotations across "
      f"{len(ANNOTATIONS)} layers")
print(f"shortfall: {len(_z)} tracts with >={MIN_ZONED_KM2} km2 zoned, "
      f"median {FILL_MEDIAN:,.0f} businesses per km2 of zoned land; "
      f"lowest {_short.fill.min():,.0f}; {_above} of {len(_ratable)} ratable above "
      f"citywide vacancy {CITY_VAC:.1f}%")
print(f"{len(gj['features'])} tracts, {len(areas)} neighbourhoods -> {dest.name} "
      f"({dest.stat().st_size/1024:.0f} KB)")
print(f"presence model converged {_fit.mle_retvals['converged']} | ratio {t.ratio.min():.2f} to {t.ratio.max():.2f}, "
      f"median {t.ratio.median():.2f}")
print(f"score range {t.score_v2.min():.1f} to {t.score_v2.max():.1f}, "
      f"median {t.score_v2.median():.1f}")
print(f"quintile breaks: {[round(q,1) for q in t.score_v2.quantile([.2,.4,.6,.8]).tolist()]}")
print(f"median shops/km2 {t.biz_density.median():.0f} | "
      f"Downtown {t[t.local_area=='Downtown'].biz.sum()/t[t.local_area=='Downtown'].LANDAREA.sum():.0f} | "
      f"Shaughnessy {t[t.local_area=='Shaughnessy'].biz.sum()/t[t.local_area=='Shaughnessy'].LANDAREA.sum():.0f}")
print(f"surveyed tracts {t.surveyed.sum()} | units {int(t.units.sum()):,} | vacant {int(t.vacant.sum()):,}")
print("top 5 by score:")
for _, r in t.nlargest(5, "score_v2").iterrows():
    print(f"   {r.local_area:<24}{r.score_v2:>6.1f}  dens {r.density:>7.0f}  comm {r.comm_share:>5.1f}%")
