"""Delivery QA: geometry, topology and attribute checks.

Check names follow the quality model in "NVDB – Översiktlig informationsmodell"
(KvalitetVägnät: minLänkLängd, minVektorLängd, maxVektorLängd, maxVinkel,
logisk konsistens/topologi; KvalitetFöreteelseAttribut: fullständighet, domän).
Each finding has a level: fel (blocks registration), varning, info.
"""
from __future__ import annotations

import math
import re

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, MultiPoint, Point

from gp_rules import is_blank

LEVEL_ORDER = {"fel": 0, "varning": 1, "info": 2}

MSG = {
    "tom_geometri": ("Tom geometri", "Empty geometry"),
    "sjalvkorsning": ("Linjen korsar sig själv", "Line intersects itself"),
    "kort_lank": ("Länken är kortare än minsta länklängd ({v:.2f} m < {t} m)",
                  "Link shorter than minimum link length ({v:.2f} m < {t} m)"),
    "dubbla_brytpunkter": ("{n} brytpunkter ligger närmare än {t} m (dubbla brytpunkter)",
                           "{n} vertices closer than {t} m (duplicate vertices)"),
    "lang_vektor": ("Avstånd mellan brytpunkter {v:.0f} m > {t} m", "Vertex spacing {v:.0f} m > {t} m"),
    "spik": ("Spik i geometrin (vinkeländring {v:.0f}°)", "Spike in geometry (turn of {v:.0f}°)"),
    "glapp": ("Ändpunkten är inte ansluten – {v:.2f} m till närmaste linje (glapp)",
              "End point not connected – {v:.2f} m to nearest line (gap/undershoot)"),
    "overshoot": ("Linjen fortsätter {v:.2f} m förbi korsningen (overshoot)",
                  "Line runs {v:.2f} m past the junction (overshoot)"),
    "korsning_utan_nod": ("Korsar {o} utan gemensam nod – kontrollera om planskild (bro/tunnel)",
                          "Crosses {o} without a shared node – check if grade-separated"),
    "dubblett": ("Överlappar {o} längs {v:.1f} m (dubblett/överlapp)",
                 "Overlaps {o} for {v:.1f} m (duplicate/overlap)"),
    "saknat_attribut": ("Obligatoriskt attribut saknas: {a}", "Mandatory attribute missing: {a}"),
    "saknat_attribut_helt": ("Obligatoriskt attribut {a} saknas helt i leveransen ({n} objekt berörs)",
                             "Mandatory attribute {a} is missing from the whole delivery ({n} features affected)"),
    "ogiltigt_varde": ("Ogiltigt värde för {a}: '{r}'", "Invalid value for {a}: '{r}'"),
    "hastighet_info": ("Hastighet anges på {n} objekt. Hastighetsgräns registreras från trafikföreskrifter "
                       "(RDT/STFS), inte från leveransen – värdena används bara för jämförelse.",
                       "Speed given on {n} features. Speed limits are registered from traffic regulations "
                       "(RDT/STFS), not from deliveries – values are used for comparison only."),
}


def _row(check, level, obj, geom, **kw):
    sv, en = MSG[check]
    sv_txt = re.sub(r"(\d)\.(\d)", r"\1,\2", sv.format(**kw))  # Swedish decimal comma
    return {"kontroll": check, "niva": level, "objekt": obj,
            "meddelande": sv_txt, "message": en.format(**kw), "geometry": geom}


def _turn_angles(coords: np.ndarray) -> np.ndarray:
    if len(coords) < 3:
        return np.array([])
    v1 = coords[1:-1] - coords[:-2]
    v2 = coords[2:] - coords[1:-1]
    n1 = np.linalg.norm(v1, axis=1)
    n2 = np.linalg.norm(v2, axis=1)
    ok = (n1 > 1e-9) & (n2 > 1e-9)
    cos = np.full(len(v1), 1.0)
    cos[ok] = np.einsum("ij,ij->i", v1[ok], v2[ok]) / (n1[ok] * n2[ok])
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def geometry_checks(std: gpd.GeoDataFrame, q: dict) -> list[dict]:
    out = []
    for _, r in std.iterrows():
        g, obj = r.geometry, r["OBJEKT"]
        if g is None or g.is_empty:
            out.append(_row("tom_geometri", "fel", obj, None))
            continue
        L = g.length
        if L < q["min_lank_langd_m"]:
            out.append(_row("kort_lank", "fel", obj, g.interpolate(0.5, normalized=True),
                            v=L, t=q["min_lank_langd_m"]))
        c = np.asarray(g.coords)[:, :2]
        seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
        short = int((seg < q["min_vektor_langd_m"]).sum())
        if short:
            i = int(np.argmax(seg < q["min_vektor_langd_m"]))
            out.append(_row("dubbla_brytpunkter", "info", obj, Point(c[i]), n=short, t=q["min_vektor_langd_m"]))
        if len(seg) and seg.max() > q["max_vektor_langd_m"]:
            i = int(np.argmax(seg))
            out.append(_row("lang_vektor", "info", obj, Point((c[i] + c[i + 1]) / 2), v=float(seg.max()),
                            t=q["max_vektor_langd_m"]))
        # spikes: ignore micro-segments when computing angles
        keep = np.concatenate([[True], seg >= q["min_vektor_langd_m"]])
        cc = c[keep]
        ang = _turn_angles(cc)
        if len(ang) and ang.max() > q["max_vinkel_grader"]:
            i = int(np.argmax(ang)) + 1
            out.append(_row("spik", "fel", obj, Point(cc[i]), v=float(ang.max())))
        if L >= q["min_lank_langd_m"] and not g.is_simple:
            out.append(_row("sjalvkorsning", "fel", obj, g.interpolate(0.5, normalized=True)))
    return out


def topology_checks(std: gpd.GeoDataFrame, q: dict, aoi=None) -> list[dict]:
    out = []
    geoms = std.geometry.values
    objs = std["OBJEKT"].values
    sidx = std.sindex
    tol_node = q["nod_tolerans_m"]
    gap = q["glapp_tolerans_m"]
    over = q["overshoot_tolerans_m"]
    reported_crossings: set = set()
    overshoot_pts: list[Point] = []

    # --- dangling ends: gaps (undershoots) and overshoots --------------------
    for i, g in enumerate(geoms):
        if g is None or g.is_empty or g.length < q["min_lank_langd_m"]:
            continue
        for end_idx in (0, -1):
            p = Point(g.coords[end_idx][:2])
            if aoi is not None and aoi.boundary.distance(p) < 2.0:
                continue  # clipped at the delivery boundary – not an error
            cand = [j for j in sidx.query(p.buffer(gap + over)) if j != i]
            dists = [(geoms[j].distance(p), j) for j in cand if geoms[j] is not None]
            connected = any(d <= tol_node for d, _ in dists)
            # self-touch (loop) counts as connected
            if not connected and Point(g.coords[0 if end_idx == -1 else -1][:2]).distance(p) <= tol_node:
                connected = True
            if connected:
                continue
            # overshoot: this line crosses another line within `over` metres of the free end
            seg_len = min(over, g.length)
            frac = seg_len / g.length
            tail = _substring(g, 0, frac) if end_idx == 0 else _substring(g, 1 - frac, 1)
            hit = None
            other_end = Point(g.coords[-1 if end_idx == 0 else 0][:2])
            for j in cand:
                inter = tail.intersection(geoms[j])
                if not inter.is_empty:
                    ip = inter if inter.geom_type == "Point" else inter.centroid
                    if ip.distance(other_end) <= tol_node:
                        continue  # meets the other line at its own far end = short stub, not overshoot
                    dist_along = abs(g.project(p) - g.project(ip))
                    if dist_along > tol_node and (hit is None or dist_along < hit[0]):
                        hit = (dist_along, j, ip)
            if hit is not None:
                out.append(_row("overshoot", "fel", objs[i], p, v=hit[0]))
                reported_crossings.add(frozenset((i, hit[1])))
                overshoot_pts.append(hit[2])
                continue
            # ignore lines already joined at this line's other end when the "gap" is just
            # the stub folding back (a short dead end, e.g. a driveway stub)
            near = [(d, j) for d, j in dists if d <= gap and not (
                geoms[j].distance(other_end) <= tol_node and d >= 0.9 * g.length)]
            if near:
                d, j = min(near)
                out.append(_row("glapp", "fel", objs[i], p, v=d))

    # --- crossings without node and duplicates/overlaps ----------------------
    for i, g in enumerate(geoms):
        if g is None or g.is_empty:
            continue
        for j in sidx.query(g):
            if j <= i or geoms[j] is None:
                continue
            h = geoms[j]
            inter = g.intersection(h)
            if inter.is_empty:
                continue
            lin_len = _linear_length(inter)
            if lin_len > q["overlapp_min_m"]:
                out.append(_row("dubblett", "fel", objs[j], h.interpolate(0.5, normalized=True),
                                o=objs[i], v=lin_len))
                continue
            if frozenset((i, j)) in reported_crossings:
                continue
            ends = MultiPoint([g.coords[0][:2], g.coords[-1][:2], h.coords[0][:2], h.coords[-1][:2]])
            for pt in _points(inter):
                if ends.distance(pt) > tol_node and all(pt.distance(op) > over for op in overshoot_pts):
                    out.append(_row("korsning_utan_nod", "varning", objs[i], pt, o=objs[j]))
                    break
    return out


def attribute_checks(std: gpd.GeoDataFrame, rulebook: dict) -> list[dict]:
    out = []
    attrs = rulebook["attributes"]
    mand = rulebook.get("mandatory", {})
    info_counts: dict[str, int] = {}
    # attributes missing from the whole delivery are reported once, not per object
    absent = {a: {"n": 0, "level": "info"} for a in attrs
              if f"{a}__raw" in std and std[f"{a}__raw"].isna().all() and std[a].isna().all()}
    for _, r in std.iterrows():
        obj = r["OBJEKT"]
        anchor = r.geometry.interpolate(0.5, normalized=True) if r.geometry is not None and not r.geometry.is_empty else None
        # invalid (unmappable) values
        for attr, cfg in attrs.items():
            raw = r.get(f"{attr}__raw")
            if cfg.get("domain") is not None and not is_blank(raw) and is_blank(r.get(attr)):
                # info-only attributes (speed) are not registered from the delivery: warning, not error
                out.append(_row("ogiltigt_varde", "varning" if cfg.get("info_only") else "fel", obj, anchor,
                                a=cfg["label_sv"], r=raw))
            elif cfg.get("info_only") and not is_blank(raw):
                info_counts[attr] = info_counts.get(attr, 0) + 1
        # mandatory per network type
        nt = r.get("nattyp")
        rules = list(mand.get("*", [])) + (list(mand.get(nt, [])) if not is_blank(nt) else [])
        for rule in rules:
            attr = rule["attr"]
            if attr in absent:
                absent[attr]["n"] += 1
                absent[attr]["level"] = min(absent[attr]["level"], rule["level"], key=lambda x: LEVEL_ORDER[x])
                continue
            cond = rule.get("when") or {}
            if any(r.get(k) != v for k, v in cond.items()):
                continue
            if is_blank(r.get(attr)) and is_blank(r.get(f"{attr}__raw")):
                out.append(_row("saknat_attribut", rule["level"], obj, anchor, a=attrs[attr]["label_sv"]))
    for attr, v in absent.items():
        if v["n"]:
            out.append(_row("saknat_attribut_helt", v["level"], "(hela leveransen)", None,
                            a=attrs[attr]["label_sv"], n=v["n"]))
    if info_counts.get("hastighet"):
        out.append(_row("hastighet_info", "info", "(hela leveransen)", None, n=info_counts["hastighet"]))
    return out


def run_qa(std: gpd.GeoDataFrame, rulebook: dict, aoi=None) -> gpd.GeoDataFrame:
    q = rulebook["qa"]
    rows = geometry_checks(std, q) + topology_checks(std, q, aoi) + attribute_checks(std, rulebook)
    df = gpd.GeoDataFrame(rows, geometry="geometry", crs=std.crs) if rows else gpd.GeoDataFrame(
        columns=["kontroll", "niva", "objekt", "meddelande", "message", "geometry"], geometry="geometry", crs=std.crs)
    if len(df):
        df["_o"] = df["niva"].map(LEVEL_ORDER)
        df = df.sort_values(["_o", "kontroll", "objekt"]).drop(columns="_o").reset_index(drop=True)
    return df


# ---------------------------------------------------------------- helpers
def _substring(line: LineString, f0: float, f1: float) -> LineString:
    from shapely.ops import substring
    return substring(line, f0, f1, normalized=True)


def _linear_length(geom) -> float:
    if geom.is_empty:
        return 0.0
    t = geom.geom_type
    if t in ("LineString", "MultiLineString"):
        return geom.length
    if t == "GeometryCollection":
        return sum(g.length for g in geom.geoms if g.geom_type in ("LineString", "MultiLineString"))
    return 0.0


def _points(geom) -> list[Point]:
    t = geom.geom_type
    if t == "Point":
        return [geom]
    if t == "MultiPoint":
        return list(geom.geoms)
    if t == "GeometryCollection":
        return [g for g in geom.geoms if g.geom_type == "Point"]
    return []


def summarise(errors: gpd.GeoDataFrame) -> dict:
    if errors is None or not len(errors):
        return {"fel": 0, "varning": 0, "info": 0}
    vc = errors["niva"].value_counts().to_dict()
    return {k: int(vc.get(k, 0)) for k in ("fel", "varning", "info")}
