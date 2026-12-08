#!/usr/bin/env python3
"""
build.py - Vancouver retail analysis, end to end
================================================
One command rebuilds every number and the map, from the five source files listed
in SOURCES below.

    pip install -r requirements.txt
    python3 build.py --check     # tell me which source files are missing
    python3 build.py             # run everything
    python3 build.py --raw fixtures/raw --out fixtures/out   # the fixture suite

Nothing here reaches the network. Statistics Canada and the City of Vancouver
both require a browser to get their bulk files, so the sources are downloaded
once by hand and the pipeline runs offline against them. `--check` prints the
exact URL for anything missing.

STAGES
------
  1. tracts      census tract geometry for the Vancouver CMA, clipped to the city
  2. census      population, income, dwellings from the 2021 Census Profile
  3. transit     weekly scheduled departures per tract from TransLink GTFS
  4. storefronts the City's door to door ground floor survey, with vacancy,
                 and the 2021 storefront business licences (where shops are)
  5. zoning      share of each tract zoned commercial
  6. model       presence and vacancy models, spatial diagnostics, MAUP tests
  7. web         tracts.geojson and local-areas.csv for the map

OUTPUTS land in ./out/.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import re
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
RAW = HERE / "raw"
OUT = HERE / "out"

# --------------------------------------------------------------------------
# Source files. Download each once into ./raw/ and the pipeline is reproducible.
# --------------------------------------------------------------------------
SOURCES = {
    "lct_000b21a_e.zip": (
        "2021 census tract cartographic boundary file (shapefile, ~13 MB). "
        "https://www12.statcan.gc.ca/census-recensement/2021/geo/sip-pis/"
        "boundary-limites/index2021-eng.cfm?year=21 "
        "-> Cartographic, Census tracts, Shapefile"),
    "lcsd000b21a_e.zip": (
        "2021 census subdivision cartographic boundary file (~156 MB). Same "
        "page, choose Census subdivisions. Used to clip tracts to the city."),
    "98-401-X2021007_eng_CSV.zip": (
        "2021 Census Profile, CMA/CA/CT level, CSV (~238 MB). "
        "https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/details/"
        "download-telecharger.cfm?Lang=E -> Comprehensive download files"),
    "google_transit.zip": (
        "TransLink static GTFS (~16 MB). https://gtfs-static.translink.ca/gtfs/"
        "google_transit.zip  Attribution required, see README."),
    "storefronts-inventory.csv": (
        "City of Vancouver storefront inventory, all years. "
        "https://opendata.vancouver.ca/explore/dataset/storefronts-inventory/export/"),
    "storefront-licences-2021.csv": (
        "City of Vancouver business licences issued in 2021 for the storefront "
        "types in STOREFRONT_TYPES. Export from "
        "https://opendata.vancouver.ca/explore/dataset/business-licences-2013-to-2024/ "
        "with folderyear=21, status=Issued, city=Vancouver, geo_point_2d not "
        "null, businesstype in STOREFRONT_TYPES; columns licencersn, "
        "businessname, businesstradename, businesstype, businesssubtype, house, "
        "street, geo_point_2d. The published run used the copy committed at "
        "data/storefront_licences_2021.csv."),
    "zoning-districts-and-labels.geojson": (
        "City of Vancouver zoning districts. "
        "https://opendata.vancouver.ca/explore/dataset/zoning-districts-and-labels/export/"),
    "local-area-boundary.geojson": (
        "City of Vancouver local area boundaries. "
        "https://opendata.vancouver.ca/explore/dataset/local-area-boundary/export/"),
}

VANCOUVER_CMA = "933"
VANCOUVER_CSD = "5915022"
SURVEY_YEAR = "2021"
GTFS_SAMPLE_WEEK = dt.date(2026, 6, 15)   # a week with no statutory holiday

# 2021 Census Profile characteristic ids
CHARACTERISTICS = {1: "population", 4: "dwellings", 7: "land_area_statcan",
                   243: "median_hh_income"}

# Storefront categories a person walks into. "Vacant" and "Vacant UC" are the
# vacancy numerator and are handled separately.
CONSUMER = {"Food & Beverage", "Comparison Goods", "Convenience Goods",
            "Service Commercial", "Entertainment and Leisure",
            "Automotive Goods & Services"}
VACANT = {"Vacant", "Vacant UC"}

# Licence types a person physically walks into, by category. "Where shops are"
# counts every category except health: a physiotherapy clinic is not a shop in
# the sense the piece means. Health is kept as its own column. This mapping is
# the one the published figures were built with (it reproduces 7,956 licences
# and every tract's count exactly).
STOREFRONT_TYPES = {
    "Restaurant Class 1 *Historic*": "food",
    "Restaurant Class 2 *Historic*": "food",
    "Ltd Service Food Establishment *Historic*": "food",
    "Liquor Retail Store *Historic*": "food",
    "Liquor Establishment Extended  *Historic*": "food",
    "Liquor Establishment Standard *Historic*": "food",
    "Retail Dealer *Historic*": "retail",
    "Retail Dealer - Food *Historic*": "retail",
    "Retail Dealer - Grocery *Historic*": "retail",
    "Secondhand Dealer *Historic*": "retail",
    "Jeweller *Historic*": "retail",
    "Gasoline Station *Historic*": "retail",
    "Auto Dealer *Historic*": "retail",
    "Health and Beauty *Historic*": "personal",
    "Beauty Services *Historic*": "personal",
    "Cosmetologist *Historic*": "personal",
    "Tattoo Parlour *Historic*": "personal",
    "Fitness Centre": "personal",
    "Health Services *Historic*": "health",
    "Massage Therapist *Historic*": "health",
    "Physical Therapist *Historic*": "health",
    "Financial Institution *Historic*": "financial",
    "Money Services *Historic*": "financial",
}
SHOP_CATEGORIES = ["food", "retail", "personal", "financial"]   # health excluded

# Zoning districts whose primary purpose is commercial. CD (Comprehensive
# Development) is excluded: it is site specific and often residential.
COMMERCIAL_ZONES = {"C", "DD", "HA", "FC", "FCCDD", "IC", "MC", "CWD", "DEOD"}

# Fixed reference values, so scores stay comparable across reruns and cities.
DENSITY_REF, TRANSIT_REF, INCOME_REF, COMM_REF = 15000.0, 40000.0, 120000.0, 50.0
MIN_SURVEYED_UNITS = 20


def check_sources() -> bool:
    missing = [n for n in SOURCES if not (RAW / n).exists()]
    for name, how in SOURCES.items():
        mark = " " if (RAW / name).exists() else "MISSING"
        print(f"  [{mark:^7}] {name}")
        if mark.strip():
            print(f"            {how}")
    if missing:
        print(f"\n{len(missing)} file(s) missing. Put them in {RAW}/ and rerun.")
    return not missing


# --------------------------------------------------------------------------
# 1 + 2. Tracts and census
# --------------------------------------------------------------------------
def load_tracts() -> gpd.GeoDataFrame:
    tracts = gpd.read_file(f"zip://{RAW/'lct_000b21a_e.zip'}")
    tracts = tracts[tracts.CTUID.str[:3] == VANCOUVER_CMA].copy()
    tracts["LANDAREA"] = tracts.LANDAREA.astype(float)

    csd = gpd.read_file(f"zip://{RAW/'lcsd000b21a_e.zip'}")
    csd = csd[csd.CSDUID == VANCOUVER_CSD][["CSDNAME", "geometry"]].to_crs(tracts.crs)
    pt = tracts.copy()
    pt["geometry"] = pt.geometry.representative_point()
    keep = gpd.sjoin(pt, csd, how="inner", predicate="within").CTUID
    return tracts[tracts.CTUID.isin(keep)].reset_index(drop=True)


def load_census(tracts: gpd.GeoDataFrame) -> pd.DataFrame:
    """Stream the 2.6 GB profile rather than extracting it."""
    z = zipfile.ZipFile(RAW / "98-401-X2021007_eng_CSV.zip")
    data = next(n for n in z.namelist() if n.endswith("_data.csv"))
    geo = next(n for n in z.namelist() if "Geo_starting_row" in n)
    prefix = f"2021S0507{VANCOUVER_CMA}"

    with z.open(geo) as f:
        rdr = csv.reader(io.TextIOWrapper(f, "latin-1"))
        next(rdr)
        last = max(int(line) for code, _, line in rdr if code.startswith(prefix))

    rows = []
    with z.open(data) as f:
        rdr = csv.reader(io.TextIOWrapper(f, "latin-1", newline=""))
        hdr = next(rdr)
        i_dg, i_alt = hdr.index("DGUID"), hdr.index("ALT_GEO_CODE")
        i_lvl, i_cid = hdr.index("GEO_LEVEL"), hdr.index("CHARACTERISTIC_ID")
        i_val = hdr.index("C1_COUNT_TOTAL")
        for n, row in enumerate(rdr, start=2):
            if n > last + 2700:          # ~2,631 characteristics per geography
                break
            if row[i_lvl] == "Census tract" and row[i_dg].startswith(prefix):
                cid = int(row[i_cid])
                if cid in CHARACTERISTICS:
                    rows.append((row[i_alt], cid, row[i_val]))

    # CTUID must stay a string. Parsed as a float, "9330005.00" becomes
    # "9330005.0" and silently fails to join against the boundary file.
    long = pd.DataFrame(rows, columns=["CTUID", "CID", "VALUE"]).astype({"CTUID": str})
    wide = (long.pivot(index="CTUID", columns="CID", values="VALUE")
                .rename(columns=CHARACTERISTICS).reset_index())
    for col in CHARACTERISTICS.values():
        wide[col] = pd.to_numeric(wide[col], errors="coerce")
    return wide


# --------------------------------------------------------------------------
# 3. Transit
# --------------------------------------------------------------------------
def transit_departures(tracts: gpd.GeoDataFrame) -> pd.DataFrame:
    z = zipfile.ZipFile(RAW / "google_transit.zip")
    read = lambda n, **kw: pd.read_csv(z.open(n), **kw)

    week = [GTFS_SAMPLE_WEEK + dt.timedelta(days=i) for i in range(7)]
    days = ["monday", "tuesday", "wednesday", "thursday", "friday",
            "saturday", "sunday"]

    cal = read("calendar.txt", dtype={"service_id": str})
    cal["start"] = pd.to_datetime(cal.start_date, format="%Y%m%d").dt.date
    cal["end"] = pd.to_datetime(cal.end_date, format="%Y%m%d").dt.date
    cd = read("calendar_dates.txt", dtype={"service_id": str})
    cd["d"] = pd.to_datetime(cd.date, format="%Y%m%d").dt.date
    add = cd[cd.exception_type == 1].groupby("service_id").d.apply(set).to_dict()
    rem = cd[cd.exception_type == 2].groupby("service_id").d.apply(set).to_dict()

    svc = {}
    base = {r.service_id: sum(1 for d in week
                              if r.start <= d <= r.end and getattr(r, days[d.weekday()]) == 1)
            for r in cal.itertuples()}
    for sid in set(list(base) + list(add) + list(rem)):
        n = base.get(sid, 0)
        n += sum(1 for d in add.get(sid, ()) if d in week)
        n -= sum(1 for d in rem.get(sid, ()) if d in week)
        svc[sid] = max(n, 0)

    routes = read("routes.txt", dtype={"route_id": str})
    fixed = set(routes.loc[routes.route_type != 715, "route_id"])   # 715 = HandyDART
    trips = read("trips.txt", usecols=["trip_id", "service_id", "route_id"],
                 dtype=str)
    trips = trips[trips.route_id.isin(fixed)].copy()
    trips["dpw"] = trips.service_id.map(svc).fillna(0)

    times = read("stop_times.txt", usecols=["trip_id", "stop_id", "pickup_type"],
                 dtype={"trip_id": str, "stop_id": str})
    times = times[times.pickup_type != 1].merge(trips[["trip_id", "dpw"]],
                                                on="trip_id", how="inner")
    weekly = times.groupby("stop_id").dpw.sum().rename("departures").reset_index()

    stops = read("stops.txt", usecols=["stop_id", "stop_lat", "stop_lon",
                                       "location_type"], dtype={"stop_id": str})
    stops = stops[stops.location_type.fillna(0) == 0].merge(weekly, on="stop_id",
                                                            how="left").fillna(0)
    pts = gpd.GeoDataFrame(stops, geometry=gpd.points_from_xy(stops.stop_lon,
                           stops.stop_lat), crs=4326).to_crs(tracts.crs)
    j = gpd.sjoin(pts, tracts[["CTUID", "geometry"]], how="inner", predicate="within")
    return j.groupby("CTUID").agg(departures=("departures", "sum"),
                                  n_stops=("stop_id", "count")).reset_index()


# --------------------------------------------------------------------------
# 4 + 5. Storefronts and zoning
# --------------------------------------------------------------------------
def storefronts(tracts: gpd.GeoDataFrame) -> pd.DataFrame:
    df = pd.read_csv(RAW / "storefronts-inventory.csv", sep=None, engine="python")
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    df = df[df.year_recorded.astype(str) == SURVEY_YEAR].copy()
    ll = df.geo_point_2d.astype(str).str.split(",", expand=True).astype(float)
    df["lat"], df["lon"] = ll[0], ll[1]
    df = df.dropna(subset=["lat", "lon"])

    pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat),
                           crs=4326).to_crs(tracts.crs)
    pts["_row"] = range(len(pts))

    # sjoin_nearest, not predicate="within". A storefront sitting exactly on a
    # shared tract boundary matches both tracts under "within" and is counted
    # twice; one sitting a fraction of a metre outside every polygon matches
    # none and is dropped. Both happen in this dataset. Nearest plus a dedupe
    # puts every record in exactly one tract and loses nothing.
    j = gpd.sjoin_nearest(pts, tracts[["CTUID", "geometry"]], how="left",
                          distance_col="_dist")
    j = j.sort_values(["_row", "_dist"]).drop_duplicates("_row", keep="first")
    if len(j) != len(pts):
        raise AssertionError(f"storefront join changed the row count: "
                             f"{len(pts)} in, {len(j)} out")
    if j._dist.max() > 250:
        raise AssertionError(f"a storefront sits {j._dist.max():.0f} m from the "
                             f"nearest tract, which means the geometry is wrong")

    j["is_vacant"] = j.general_business_category.isin(VACANT)
    j["is_shop"] = j.general_business_category.isin(CONSUMER)

    # shop_units is occupied consumer units in the SURVEY. It is not the "where
    # shops are" measure: that is the licence count in licences() below, which
    # covers the whole city rather than only the surveyed corridors.
    out = j.groupby("CTUID").agg(units=("store_id", "count"),
                                 vacant=("is_vacant", "sum"),
                                 shop_units=("is_shop", "sum")).reset_index()
    # a street label and a few real names, taken from the survey itself
    j["street_nice"] = j.street.astype(str).str.title()
    top = (j.groupby(["CTUID", "street_nice"]).size().rename("n").reset_index()
            .sort_values("n").groupby("CTUID").tail(1))
    out = out.merge(top[["CTUID", "street_nice"]].rename(
        columns={"street_nice": "main_street"}), on="CTUID", how="left")
    names = (j[j.is_shop & j.business_name.notna()]
             .groupby("CTUID").business_name
             .apply(lambda s: " · ".join(s.head(6))).rename("sample_names").reset_index())
    return out.merge(names, on="CTUID", how="left")


def licences(tracts: gpd.GeoDataFrame) -> pd.DataFrame:
    """Storefront business licences per tract: biz (every category but health)
    and a column per category. One licence is one row. A business holding two
    licence types (a gas station that also sells food) counts twice, so the
    page calls these licences, not businesses."""
    df = pd.read_csv(RAW / "storefront-licences-2021.csv", encoding="utf-8-sig")
    df["category"] = df.businesstype.map(STOREFRONT_TYPES)
    unmapped = df[df.category.isna()]
    if len(unmapped):
        raise AssertionError(f"{len(unmapped)} licences have a type outside "
                             f"STOREFRONT_TYPES, e.g. {unmapped.businesstype.iloc[0]!r}")
    ll = df.geo_point_2d.astype(str).str.split(",", expand=True).astype(float)
    pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(ll[1], ll[0]),
                           crs=4326).to_crs(tracts.crs)
    j = gpd.sjoin(pts, tracts[["CTUID", "geometry"]], how="inner", predicate="within")
    if j.index.duplicated().any():
        raise AssertionError("a licence matched two tracts")
    inside = len(j) / len(pts)
    print(f"  {len(j):,} of {len(pts):,} licences inside a tract ({100 * inside:.1f}%)")
    if len(pts) >= 100 and inside < 0.99:
        raise AssertionError("fewer than 99% of licences fell inside a tract")
    by_cat = (j.pivot_table(index="CTUID", columns="category", values="licencersn",
                            aggfunc="count", fill_value=0)
               .reindex(columns=SHOP_CATEGORIES + ["health"], fill_value=0))
    by_cat["biz"] = by_cat[SHOP_CATEGORIES].sum(axis=1)
    return by_cat.reset_index()


def commercial_zoning(tracts: gpd.GeoDataFrame) -> pd.DataFrame:
    z = gpd.read_file(RAW / "zoning-districts-and-labels.geojson").to_crs(tracts.crs)
    cat = next(c for c in z.columns if "categ" in c.lower())
    z = z[z[cat].isin(COMMERCIAL_ZONES)]
    # A true areal intersection. Do NOT assign a polygon to the tract holding its
    # centroid: the Downtown District alone is 1.28 km2 and spans most of the
    # peninsula, so centroid assignment puts all of it in one 0.86 km2 tract and
    # leaves its neighbours reading zero.
    z = z[["geometry"]].copy()
    z["geometry"] = z.geometry.buffer(0)            # heal self-intersections
    inter = gpd.overlay(tracts[["CTUID", "geometry"]], z, how="intersection")
    inter["m2"] = inter.area
    out = inter.groupby("CTUID").m2.sum().rename("comm_m2").reset_index()

    # Zoned area inside a tract cannot exceed the tract. If it does, the join is
    # wrong, and clipping the share at 100 would hide it.
    chk = out.merge(tracts[["CTUID", "LANDAREA"]], on="CTUID")
    over = chk[chk.comm_m2 > chk.LANDAREA * 1e6 * 1.02]
    if len(over):
        raise AssertionError(
            "commercial zoning exceeds tract area for "
            + ", ".join(f"{r.CTUID} ({100*r.comm_m2/(r.LANDAREA*1e6):.0f}%)"
                        for r in over.itertuples()))
    return out


# --------------------------------------------------------------------------
# 6. Models
# --------------------------------------------------------------------------
def score(t: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    t["density"] = t.population / t.LANDAREA
    t["transit_density"] = t.departures / t.LANDAREA
    t["biz_density"] = t.biz / t.LANDAREA
    # No clip here on purpose. commercial_zoning() already refuses to return an
    # impossible value, so a clip could only hide a bug rather than fix one.
    t["comm_share"] = t.comm_m2 / 1e6 / t.LANDAREA * 100
    # models.py reads the corrected zoning under these names
    t["comm_m2_new"], t["comm_share_new"] = t.comm_m2, t.comm_share
    t["vac_rate"] = np.where(t.units > 0, t.vacant / t.units * 100, np.nan)
    t["surveyed"] = (t.units >= MIN_SURVEYED_UNITS).astype(int)
    t["s_density"] = (t.density / DENSITY_REF * 100).clip(upper=100)
    t["s_transit"] = (t.transit_density / TRANSIT_REF * 100).clip(upper=100)
    t["s_income"] = (t.median_hh_income / INCOME_REF * 100).clip(upper=100)
    t["s_comm"] = (t.comm_share / COMM_REF * 100).clip(upper=100)
    # A descriptive screening index for the map, not the model (models.py).
    t["score_v2"] = (0.5 * t.s_density + 0.5 * t.s_comm).round(1)
    return t


def report(t: gpd.GeoDataFrame) -> None:
    """The two published models, from models.py, so the pipeline and the page
    cannot fit different models."""
    from statsmodels.stats.proportion import proportion_confint
    sys.path.insert(0, str(HERE))
    from models import X_COLS, fit_presence, fit_vacancy, prepare, presence_fit_stats, surveyed, vacancy_table

    if len(t) < len(X_COLS) + 3:
        print(f"  too few tracts ({len(t)}) to fit; skipping models")
        return
    p = prepare(t)
    pres = fit_presence(p, groups=p.local_area)
    dev = presence_fit_stats(fit_presence(p), p)["deviance_explained"]
    print(f"\n  presence (negative binomial)  deviance explained {dev:.3f}   "
          + "  ".join(f"{c} p {pres.pvalues[c]:.4f}" for c in X_COLS))

    m = surveyed(p)
    if len(m) < len(X_COLS) + 3:
        print(f"  vacancy model skipped, only {len(m)} tract(s) with enough surveyed units")
        return
    vac = vacancy_table(fit_vacancy(m))
    print("  vacancy (beta-binomial)       "
          + "  ".join(f"{c} p {vac.loc[c, 'p']:.4f}" for c in X_COLS))
    lo, hi = proportion_confint(m.vacant, m.units, method="wilson")
    print(f"  median 95% CI half-width on a tract vacancy rate: "
          f"+/-{np.median((hi - lo) / 2 * 100):.1f} points")


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="list source files and exit")
    ap.add_argument("--raw", type=Path, help="source folder (default ./raw)")
    ap.add_argument("--out", type=Path, help="output folder (default ./out)")
    args = ap.parse_args()
    global RAW, OUT
    RAW = args.raw.resolve() if args.raw else RAW
    OUT = args.out.resolve() if args.out else OUT

    RAW.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    print(f"sources in {RAW}/")
    ok = check_sources()
    if args.check or not ok:
        sys.exit(0 if ok else 1)

    print("\n1/7 tracts");      t = load_tracts()
    print("2/7 census");        t = t.merge(load_census(t), on="CTUID", how="left")
    print("3/7 transit");       t = t.merge(transit_departures(t), on="CTUID", how="left")
    print("4/7 storefronts");   t = t.merge(storefronts(t), on="CTUID", how="left")
    t = t.merge(licences(t), on="CTUID", how="left")
    print("5/7 zoning");        t = t.merge(commercial_zoning(t), on="CTUID", how="left")
    for c in ["departures", "n_stops", "units", "vacant", "shop_units", "biz",
              *SHOP_CATEGORIES, "health", "comm_m2"]:
        t[c] = t[c].fillna(0)

    la = gpd.read_file(RAW / "local-area-boundary.geojson").to_crs(t.crs)[["name", "geometry"]]
    ov = gpd.overlay(t[["CTUID", "geometry"]], la, how="intersection")
    ov["a"] = ov.area
    t = t.merge(ov.sort_values("a").groupby("CTUID").tail(1)[["CTUID", "name"]]
                  .rename(columns={"name": "local_area"}), on="CTUID", how="left")

    print("6/7 models");        t = score(t); report(t)

    print("7/7 writing out/")
    t.to_file(OUT / "tracts.gpkg", driver="GPKG")
    t.drop(columns="geometry").to_csv(OUT / "tracts.csv", index=False)
    web = t.to_crs(4326).copy()
    web["geometry"] = web.geometry.simplify(0.00012, preserve_topology=True)
    web.to_file(OUT / "tracts.geojson", driver="GeoJSON")

    expected = 662248
    got = int(t.population.sum())
    if len(t) < 100:
        print(f"\nvalidation: skipped, {len(t)} tracts looks like a fixture run "
              f"(population {got:,})")
    else:
        flag = "OK" if got == expected else f"MISMATCH, expected {expected:,}"
        print(f"\nvalidation: tract populations sum to {got:,}  {flag}")
        for col, want in (("units", 8169), ("vacant", 1081), ("biz", 7956)):
            n = int(t[col].sum())
            print(f"validation: {col} sums to {n:,}  "
                  + ("OK" if n == want else f"MISMATCH, expected {want:,}"))


if __name__ == "__main__":
    main()
