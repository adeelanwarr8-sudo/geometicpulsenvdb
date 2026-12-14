"""Coordinate-system detection.

Instead of silently assuming SWEREF 99 TM, every candidate CRS is tested:
the delivery's vertices are transformed to the reference CRS and we measure
how many land within a few metres of the reference road network.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS
from shapely.geometry import MultiPoint, Point

SWEDEN_TM_BOUNDS = (180_000, 6_100_000, 1_000_000, 7_700_000)  # SWEREF 99 TM, generous


def _sample_points(gdf: gpd.GeoDataFrame, n: int = 400) -> np.ndarray:
    coords = []
    for geom in gdf.geometry:
        if geom is None or geom.is_empty:
            continue
        coords.extend(list(geom.coords))
    arr = np.asarray(coords, dtype=float)[:, :2] if coords else np.empty((0, 2))
    if len(arr) > n:
        idx = np.linspace(0, len(arr) - 1, n).astype(int)
        arr = arr[idx]
    return arr


def score_candidates(gdf: gpd.GeoDataFrame, ref_links: gpd.GeoDataFrame, candidates: list[dict],
                     tol: float = 5.0) -> pd.DataFrame:
    pts = _sample_points(gdf)
    ref_crs = ref_links.crs
    ref_union_bounds = ref_links.total_bounds
    rows = []
    sindex = ref_links.sindex
    for c in candidates:
        epsg = int(c["epsg"])
        row = {"epsg": epsg, "namn": c["name"], "rimlig_i_sverige": False, "andel_nara_referens": 0.0,
               "median_avstand_m": np.nan}
        if len(pts) == 0:
            rows.append(row)
            continue
        try:
            g = gpd.GeoSeries(gpd.points_from_xy(pts[:, 0], pts[:, 1]), crs=CRS.from_epsg(epsg)).to_crs(ref_crs)
        except Exception:  # noqa: BLE001
            rows.append(row)
            continue
        xs, ys = g.x.values, g.y.values
        if not (np.isfinite(xs).all() and np.isfinite(ys).all()):
            rows.append(row)
            continue
        xmin, ymin, xmax, ymax = SWEDEN_TM_BOUNDS
        inside = (xs > xmin) & (xs < xmax) & (ys > ymin) & (ys < ymax)
        row["rimlig_i_sverige"] = bool(inside.mean() > 0.95)
        bx = ref_union_bounds
        near_box = (xs > bx[0] - 1000) & (xs < bx[2] + 1000) & (ys > bx[1] - 1000) & (ys < bx[3] + 1000)
        if near_box.any():
            pg = g[near_box]
            idx_pts, idx_ref = sindex.nearest(pg.values, return_all=False, max_distance=50)
            dists = np.full(len(pg), np.inf)
            for ip, ir in zip(idx_pts, idx_ref):
                dists[ip] = pg.iloc[ip].distance(ref_links.geometry.iloc[ir])
            full = np.full(len(g), np.inf)
            full[np.where(near_box)[0]] = dists
            row["andel_nara_referens"] = float((full <= tol).mean())
            finite = full[np.isfinite(full)]
            row["median_avstand_m"] = float(np.median(finite)) if len(finite) else np.nan
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(["andel_nara_referens", "rimlig_i_sverige"], ascending=False)
    return df.reset_index(drop=True)


def detect(gdf: gpd.GeoDataFrame, ref_links: gpd.GeoDataFrame, candidates: list[dict]) -> dict:
    """Return {'declared': epsg|None, 'best': epsg, 'scores': DataFrame, 'status': str}."""
    declared = None
    if gdf.crs is not None:
        try:
            declared = gdf.crs.to_epsg()
        except Exception:  # noqa: BLE001
            declared = None
    scores = score_candidates(gdf, ref_links, candidates)
    best = int(scores.iloc[0]["epsg"])
    best_share = float(scores.iloc[0]["andel_nara_referens"])
    if declared is None:
        status = "saknas"
    elif declared == best or best_share < 0.2:
        status = "ok"
    else:
        dec = scores[scores.epsg == declared]
        dec_share = float(dec["andel_nara_referens"].iloc[0]) if len(dec) else 0.0
        status = "misstankt" if best_share - dec_share > 0.3 else "ok"
    if best_share < 0.2:
        # nothing overlaps the reference – fall back to plausibility only
        plaus = scores[scores.rimlig_i_sverige]
        if declared is not None:
            best = declared
        elif len(plaus):
            best = int(plaus.iloc[0]["epsg"])
        status = status if declared is not None else "saknas_ingen_overlapp"
    return {"declared": declared, "best": best, "scores": scores, "status": status}


def apply_crs(gdf: gpd.GeoDataFrame, epsg: int, target: int) -> gpd.GeoDataFrame:
    g = gdf.copy()
    g = g.set_crs(epsg=epsg, allow_override=True)
    return g.to_crs(epsg=target)
