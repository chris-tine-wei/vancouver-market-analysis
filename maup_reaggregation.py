#!/usr/bin/env python3
"""
MAUP check: do the presence findings survive a change of zones?

Census tracts are one arbitrary way to cut up the city. This script re-fits the
presence model (models.fit_presence, the negative binomial count model with an
area offset) on two other zonings:

1. The City's 22 local areas.
2. 200 random contiguous re-aggregations of the 127 tracts at each of 90, 60
   and 40 zones.

Random contiguous re-aggregation. Start with every tract as its own zone. Pick
a zone at random, merge it with a randomly chosen adjacent zone (queen
contiguity), and repeat until the target number of zones remains. Every zone is
contiguous by construction. The random seed is fixed, so the run is exactly
reproducible.

Aggregation rules, applied the same way at every resolution:
  licence records, population, land area, zoned m2, weekly departures   summed
  household income       population-weighted mean of tract medians
                         (not a median of anything; stated on the page)
Departures are recovered per tract as transit_density x land area before
summing, so transit service per km2 is recomputed for each zone, not averaged.

Output: data/maup_results.csv (one row per run) and a printed summary. The
published MAUP figures come from the summary and are re-derived from the CSV by
verify_published_figures.py.

  python3 maup_reaggregation.py
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from libpysal.weights import Queen

from models import X_COLS, fit_presence, prepare, presence_fit_stats

HERE = Path(__file__).parent
SEED = 20261206
RUNS = 200
RESOLUTIONS = (90, 60, 40)
OUT = HERE / "data" / "maup_results.csv"


def aggregate(t: pd.DataFrame, zone: np.ndarray) -> pd.DataFrame:
    d = pd.DataFrame({
        "zone": zone,
        "biz": t.biz.values,
        "population": t.population.values,
        "LANDAREA": t.LANDAREA.values,
        "comm_m2_new": t.comm_m2.values,
        "departures": (t.transit_density * t.LANDAREA).values,
        "inc_x_pop": (t.median_hh_income * t.population).values,
    })
    g = d.groupby("zone").sum()
    g["density"] = g.population / g.LANDAREA
    g["transit_density"] = g.departures / g.LANDAREA
    g["median_hh_income"] = g.inc_x_pop / g.population
    g["comm_share_new"] = 100 * g.comm_m2_new / (g.LANDAREA * 1e6)
    return prepare(g.reset_index())


def fit_summary(z: pd.DataFrame) -> dict:
    res = fit_presence(z)
    row = {"n_zones": len(z), "converged": bool(res.mle_retvals["converged"]),
           "deviance_explained": presence_fit_stats(res, z)["deviance_explained"]}
    for c in X_COLS:
        row[f"p_{c}"] = res.pvalues[c]
        row[f"coef_{c}"] = res.params[c]
    return row


def random_zoning(neighbors: dict, n_tracts: int, k: int, rng) -> np.ndarray:
    zone = np.arange(n_tracts)
    members = {i: {i} for i in range(n_tracts)}
    adj = {i: set(neighbors[i]) for i in range(n_tracts)}
    while len(members) > k:
        a = rng.choice(sorted(members))
        b = rng.choice(sorted(adj[a]))
        # merge b into a
        members[a] |= members.pop(b)
        for x in adj.pop(b):
            if x != a:
                adj[x].discard(b)
                adj[x].add(a)
                adj[a].add(x)
        adj[a].discard(a)
        adj[a].discard(b)
    for z, ms in members.items():
        zone[list(ms)] = z
    return zone


def main() -> None:
    t = prepare(gpd.read_file(HERE / "data" / "tracts_v6.gpkg"))
    w = Queen.from_dataframe(t, use_index=False)
    if w.n_components != 1:
        raise SystemExit("tract adjacency is not connected; random zoning would stall")

    rows = [dict(scheme="tracts", run=0, **fit_summary(t))]
    la = pd.factorize(t.local_area)[0]
    rows.append(dict(scheme="local_areas", run=0, **fit_summary(aggregate(t, la))))

    rng = np.random.default_rng(SEED)
    for k in RESOLUTIONS:
        for run in range(RUNS):
            z = random_zoning(w.neighbors, len(t), k, rng)
            rows.append(dict(scheme=f"random_{k}", run=run,
                             **fit_summary(aggregate(t, z))))

    df = pd.DataFrame(rows)
    if not df.converged.all():
        raise SystemExit(f"{(~df.converged).sum()} fits did not converge")
    df.to_csv(OUT, index=False)

    print(f"tracts       deviance explained {df.iloc[0].deviance_explained:.3f}")
    print(f"local areas  deviance explained {df.iloc[1].deviance_explained:.3f}")
    print(f"\n{'zones':<8}{'median':>8}{'5th':>7}{'95th':>7}   share of runs significant at p<0.05")
    for k in RESOLUTIONS:
        s = df[df.scheme == f"random_{k}"]
        q = s.deviance_explained.quantile([.5, .05, .95]).values
        sig = "  ".join(f"{c.replace('log_', '').replace('_10pt', '')} {100 * (s[f'p_{c}'] < .05).mean():.0f}%"
                        for c in X_COLS)
        print(f"{k:<8}{q[0]:>8.2f}{q[1]:>7.2f}{q[2]:>7.2f}   {sig}")
    print(f"\nwrote {OUT.name} ({len(df)} rows)")


if __name__ == "__main__":
    main()
