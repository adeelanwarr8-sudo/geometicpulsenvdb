"""Corrections: turn a delivery with errors into a registration-ready delivery.

Every change is written to a correction log (rättningslogg) with the method used:
  automatisk  – rule-based geometry fix (snap, trim, remove duplicate, …)
  från NVDB   – attribute value taken from the current NVDB reference at the same place
  antagande   – assumption, e.g. road owner inherited from the connected road (opt-in)
  manuell     – value entered by the case officer
The log is exported with the corrected delivery and should be sent to the supplier,
so the source data is corrected too.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, substring

from gp_mapping import _value_matches
from gp_qa import _turn_angles
from gp_rules import is_blank

FILL_ATTRS = ["nattyp", "gatunamn", "vaghallartyp", "gcm_typ", "slitlager", "hastighet"]
INHERIT_ATTRS = ["vaghallartyp", "slitlager"]


@dataclass
class FixOptions:
    clean_vertices: bool = True        # duplicate vertices + spikes
    remove_duplicates: bool = True
    trim_overshoots: bool = True
    snap_gaps: bool = True
    remove_short: bool = True
    node_crossings: bool = False       # only correct for at-grade crossings
    fill_from_nvdb: bool = True        # missing/invalid attributes on existing geometry
    inherit_from_neighbour: bool = False
    manual: dict = field(default_factory=dict)   # {(objekt, attr): value}


class Log:
    def __init__(self):
        self.rows: list[dict] = []

    def add(self, obj, action, desc, before, after, method, geom):
        self.rows.append({"objekt": obj, "atgard": action, "beskrivning": desc,
                          "fore": "" if before is None else str(before),
                          "efter": "" if after is None else str(after),
                          "metod": method, "geometry": geom})

    def frame(self, crs) -> gpd.GeoDataFrame:
        cols = ["objekt", "atgard", "beskrivning", "fore", "efter", "metod", "geometry"]
        if not self.rows:
            return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs=crs)
        return gpd.GeoDataFrame(self.rows, geometry="geometry", crs=crs)


# ----------------------------------------------------------------- geometry
def _clean_line(g: LineString, q: dict):
    """Remove duplicate vertices and spikes. Returns (new_line, n_dup, n_spike)."""
    c = np.asarray(g.coords)[:, :2]
    keep = [0]
    for i in range(1, len(c)):
        if np.linalg.norm(c[i] - c[keep[-1]]) >= q["min_vektor_langd_m"]:
            keep.append(i)
    if keep[-1] != len(c) - 1 and len(keep) > 1:
        keep[-1] = len(c) - 1        # always keep the true end point
    n_dup = len(c) - len(keep)
    c = c[keep]
    n_spike = 0
    changed = True
    while changed and len(c) > 2:
        changed = False
        ang = _turn_angles(c)
        if len(ang) and ang.max() > q["max_vinkel_grader"]:
            i = int(np.argmax(ang)) + 1
            c = np.delete(c, i, axis=0)
            n_spike += 1
            changed = True
    if len(c) < 2:
        return g, 0, 0
    return LineString(c), n_dup, n_spike


def _is_same_line(a: LineString, b: LineString, tol: float = 0.1) -> bool:
    return a.hausdorff_distance(b) <= tol


def _completeness(row) -> int:
    return sum(0 if is_blank(row.get(a)) else 1 for a in FILL_ATTRS)



def _connected(p: Point, geoms, sidx, skip: int, tol: float) -> bool:
    for j in sidx.query(p.buffer(tol)):
        if j != skip and geoms[j] is not None and geoms[j].distance(p) <= tol:
            return True
    return False


def apply_fixes(std: gpd.GeoDataFrame, ref, cmp, rulebook: dict, opts: FixOptions, aoi=None):
    """Return (fixed GeoDataFrame, log GeoDataFrame)."""
    q = rulebook["qa"]
    attrs = rulebook["attributes"]
    log = Log()
    df = std.copy().reset_index(drop=True)

    # 1. duplicate vertices and spikes ------------------------------------
    if opts.clean_vertices:
        dup_objs, dup_total = [], 0
        for i, r in df.iterrows():
            g = r.geometry
            if g is None or g.is_empty or len(g.coords) < 2:
                continue
            new, n_dup, n_spike = _clean_line(g, q)
            if n_dup or n_spike:
                df.at[i, "geometry"] = new
                if n_spike:
                    log.add(r.OBJEKT, "spik borttagen", f"{n_spike} felaktig(a) brytpunkt(er) borttagna",
                            f"{len(g.coords)} brytpunkter", f"{len(new.coords)} brytpunkter", "automatisk",
                            g.interpolate(0.5, normalized=True))
                if n_dup:
                    dup_objs.append(r.OBJEKT)
                    dup_total += n_dup
        if dup_objs:
            log.add("(%d objekt)" % len(dup_objs), "dubbla brytpunkter",
                    f"{dup_total} brytpunkter närmare än {q['min_vektor_langd_m']} m borttagna",
                    None, None, "automatisk", None)

    # 2. duplicates (near-identical lines) ---------------------------------
    if opts.remove_duplicates:
        drop = set()
        sidx = df.sindex
        for i, r in df.iterrows():
            if i in drop:
                continue
            for j in sidx.query(r.geometry):
                if j <= i or j in drop:
                    continue
                if _is_same_line(r.geometry, df.geometry.iloc[j]):
                    loser = j if _completeness(r) >= _completeness(df.iloc[j]) else i
                    keeper = i if loser == j else j
                    drop.add(loser)
                    log.add(df.at[loser, "OBJEKT"], "dubblett borttagen",
                            f"Identisk med {df.at[keeper, 'OBJEKT']} – den mest kompletta behölls",
                            df.at[loser, "OBJEKT"], "borttagen", "automatisk",
                            df.geometry.iloc[loser].interpolate(0.5, normalized=True))
                    if loser == i:
                        break
        if drop:
            df = df.drop(index=list(drop)).reset_index(drop=True)

    # 3. overshoots: trim at the junction ----------------------------------
    if opts.trim_overshoots:
        df = _trim_overshoots(df, q, log, aoi)

    # 4. gaps: extend the free end to the nearest line ---------------------
    if opts.snap_gaps:
        df = _snap_gaps(df, q, log, aoi)

    # 5. very short links ----------------------------------------------------
    if opts.remove_short:
        short = df[df.geometry.length < q["min_lank_langd_m"]]
        for i, r in short.iterrows():
            log.add(r.OBJEKT, "kort länk borttagen", f"Länken var {r.geometry.length:.2f} m (< {q['min_lank_langd_m']} m)",
                    f"{r.geometry.length:.2f} m", "borttagen", "automatisk", r.geometry.interpolate(0.5, normalized=True))
        df = df.drop(index=short.index).reset_index(drop=True)

    # 6. node crossings (split both lines) – opt-in -------------------------
    if opts.node_crossings:
        df = _node_crossings(df, q, log)

    # 7. attributes from NVDB (existing geometry) ----------------------------
    if opts.fill_from_nvdb and cmp is not None and len(cmp.segments):
        seg = cmp.segments.copy()
        seg["_len"] = seg["langd_m"].astype(float)
        best = seg.sort_values("_len", ascending=False).drop_duplicates("OBJEKT").set_index("OBJEKT")
        status = cmp.features.set_index("OBJEKT")["status"].to_dict()
        for i, r in df.iterrows():
            obj = r.OBJEKT
            if obj not in best.index or status.get(obj) == "ny":
                continue
            for a in FILL_ATTRS:
                cur, raw = r.get(a), r.get(f"{a}__raw")
                nv = best.at[obj, f"nvdb_{a}"] if f"nvdb_{a}" in best.columns else None
                if is_blank(nv):
                    continue
                if a == "gcm_typ" and (r.get("nattyp") == "bilnät"):
                    continue
                invalid = not is_blank(raw) and is_blank(cur)
                missing = is_blank(cur) and is_blank(raw) and not attrs[a].get("info_only")
                if invalid or missing:
                    df.at[i, a] = nv
                    df.at[i, f"{a}__raw"] = nv
                    log.add(obj, "värde från NVDB",
                            f"{attrs[a]['label_sv']}: {'ogiltigt värde ersatt' if invalid else 'saknat värde ifyllt'} "
                            f"med gällande NVDB-värde (länk {best.at[obj, 'ELEMENT_ID']})",
                            raw if invalid else "(saknas)", nv, "från NVDB", r.geometry.interpolate(0.5, normalized=True))

    # 8. inherit from connected road (assumption) – opt-in --------------------
    if opts.inherit_from_neighbour:
        sidx = df.sindex
        for i, r in df.iterrows():
            for a in INHERIT_ATTRS:
                if not is_blank(r.get(a)):
                    continue
                for end in (r.geometry.coords[0], r.geometry.coords[-1]):
                    p = Point(end[:2])
                    cands = [j for j in sidx.query(p.buffer(q["nod_tolerans_m"] * 5)) if j != i]
                    vals = [df.at[j, a] for j in cands if not is_blank(df.at[j, a])
                            and df.geometry.iloc[j].distance(p) <= q["nod_tolerans_m"] * 5]
                    if vals:
                        v = max(set(vals), key=vals.count)
                        df.at[i, a] = v
                        df.at[i, f"{a}__raw"] = v
                        log.add(r.OBJEKT, "värde från ansluten väg", f"{attrs[a]['label_sv']} ärvt från ansluten väg",
                                "(saknas)", v, "antagande", p)
                        break

    # 9. manual values -----------------------------------------------------------
    for (obj, a), v in (opts.manual or {}).items():
        if is_blank(v) or a not in attrs:
            continue
        idx = df.index[df.OBJEKT == obj]
        if not len(idx):
            continue
        mapped = _value_matches(attrs[a], v)
        if mapped is None:
            continue
        for i in idx:
            before = df.at[i, f"{a}__raw"] if not is_blank(df.at[i, f"{a}__raw"]) else "(saknas)"
            df.at[i, a] = mapped
            df.at[i, f"{a}__raw"] = mapped
            log.add(obj, "manuellt värde", f"{attrs[a]['label_sv']} angivet av handläggare", before, mapped,
                    "manuell", df.geometry.iloc[i].interpolate(0.5, normalized=True))

    df = gpd.GeoDataFrame(df, geometry="geometry", crs=std.crs)
    return df, log.frame(std.crs)


def _trim_overshoots(df, q, log, aoi):
    geoms = list(df.geometry)
    sidx = df.sindex
    over = q["overshoot_tolerans_m"]
    tol = q["nod_tolerans_m"]
    for i, g in enumerate(geoms):
        if g is None or g.length < q["min_lank_langd_m"]:
            continue
        for end_idx in (0, -1):
            g = geoms[i]
            p = Point(g.coords[end_idx][:2])
            if aoi is not None and aoi.boundary.distance(p) < 2.0:
                continue
            if _connected(p, geoms, sidx, i, tol):
                continue
            best = None
            other_end = Point(g.coords[-1 if end_idx == 0 else 0][:2])
            for j in sidx.query(p.buffer(over + 1)):
                if j == i or geoms[j].distance(other_end) <= tol and geoms[j].distance(p) >= 0.9 * g.length:
                    continue
                inter = g.intersection(geoms[j])
                parts = [inter] if inter.geom_type in ("Point", "LineString") else list(getattr(inter, "geoms", []))
                for part in parts:
                    if part.geom_type == "Point":
                        d_along = abs(g.project(p) - g.project(part))
                        if tol < d_along <= over and (best is None or d_along < best[0]):
                            best = (d_along, part)
                    elif part.geom_type == "LineString" and part.length > 0:
                        # the free end runs along another line: cut where the overlap ends
                        ends = [Point(part.coords[0]), Point(part.coords[-1])]
                        far = max(ends, key=lambda e: abs(g.project(p) - g.project(e)))
                        d_along = abs(g.project(p) - g.project(far))
                        if tol < d_along <= over and (best is None or d_along < best[0]):
                            best = (d_along, far)
            if best:
                t = g.project(best[1])
                new = substring(g, t, g.length) if end_idx == 0 else substring(g, 0, t)
                if new.length > 0:
                    geoms[i] = new
                    log.add(df.at[i, "OBJEKT"], "overshoot kapad", f"Linjen kapad i korsningen ({best[0]:.2f} m borttaget)",
                            f"{g.length:.2f} m", f"{new.length:.2f} m", "automatisk", best[1])
    df = df.copy()
    df["geometry"] = geoms
    return df


def _snap_gaps(df, q, log, aoi):
    geoms = list(df.geometry)
    gap = q["glapp_tolerans_m"]
    tol = q["nod_tolerans_m"]
    for i in range(len(geoms)):
        for end_idx in (0, -1):
            g = geoms[i]
            if g is None or g.length < q["min_lank_langd_m"]:
                continue
            p = Point(g.coords[end_idx][:2])
            if aoi is not None and aoi.boundary.distance(p) < 2.0:
                continue
            tmp = gpd.GeoSeries(geoms)
            sidx = tmp.sindex
            if _connected(p, geoms, sidx, i, tol):
                continue
            best = None
            other_end = Point(g.coords[-1 if end_idx == 0 else 0][:2])
            for j in sidx.query(p.buffer(gap)):
                if j == i:
                    continue
                d = geoms[j].distance(p)
                if geoms[j].distance(other_end) <= tol and d >= 0.9 * g.length:
                    continue  # short stub, not a gap
                if d <= gap and (best is None or d < best[0]):
                    best = (d, j)
            if best is None:
                continue
            d, j = best
            target = nearest_points(p, geoms[j])[1]
            # prefer the other line's end point if it is close (node-to-node)
            for e in (geoms[j].coords[0], geoms[j].coords[-1]):
                if Point(e[:2]).distance(target) <= gap / 2:
                    target = Point(e[:2])
                    break
            coords = [c[:2] for c in g.coords]
            coords = [(target.x, target.y)] + coords if end_idx == 0 else coords + [(target.x, target.y)]
            cand = LineString(coords)
            ang = _turn_angles(np.asarray(cand.coords))
            if not cand.is_simple or (len(ang) and ang.max() > q["max_vinkel_grader"]):
                log.add(df.at[i, "OBJEKT"], "glapp ej rättat",
                        "Automatisk anslutning skulle ge felaktig geometri – kräver manuell rättning",
                        f"{d:.2f} m glapp", "oförändrad", "kräver manuell åtgärd", p)
                continue
            geoms[i] = cand
            log.add(df.at[i, "OBJEKT"], "glapp anslutet",
                    f"Ändpunkten förlängd {d:.2f} m och ansluten till {df.at[j, 'OBJEKT']}",
                    f"{d:.2f} m glapp", "ansluten", "automatisk", target)
    df = df.copy()
    df["geometry"] = geoms
    return df


def _node_crossings(df, q, log):
    geoms = list(df.geometry)
    sidx = gpd.GeoSeries(geoms).sindex
    tol = q["nod_tolerans_m"]
    cuts = {i: [] for i in range(len(geoms))}
    for i, g in enumerate(geoms):
        for j in sidx.query(g):
            if j <= i:
                continue
            h = geoms[j]
            inter = g.intersection(h)
            pts = [inter] if inter.geom_type == "Point" else [x for x in getattr(inter, "geoms", []) if x.geom_type == "Point"]
            for ip in pts:
                ends = [Point(c[:2]) for c in (g.coords[0], g.coords[-1], h.coords[0], h.coords[-1])]
                if min(e.distance(ip) for e in ends) <= tol:
                    continue
                cuts[i].append(g.project(ip))
                cuts[j].append(h.project(ip))
                log.add(df.at[i, "OBJEKT"], "nod skapad", f"Korsning med {df.at[j, 'OBJEKT']} delad till gemensam nod",
                        None, None, "automatisk", ip)
    rows = []
    for i, r in df.iterrows():
        g = r.geometry
        c = sorted(x for x in cuts[i] if tol < x < g.length - tol)
        if not c:
            rows.append(r.to_dict())
            continue
        b = [0.0] + c + [g.length]
        for k, (a, e) in enumerate(zip(b[:-1], b[1:])):
            d = r.to_dict()
            d["geometry"] = substring(g, a, e)
            d["OBJEKT"] = f"{r.OBJEKT}-{chr(97 + k)}"
            rows.append(d)
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=df.crs)


def manual_candidates(errors: gpd.GeoDataFrame, std: gpd.GeoDataFrame, rulebook: dict) -> pd.DataFrame:
    """Attribute errors still left that need a value from the case officer."""
    attrs = rulebook["attributes"]
    label_to_attr = {cfg["label_sv"]: a for a, cfg in attrs.items()}
    rows = []
    if errors is None or not len(errors):
        return pd.DataFrame(columns=["objekt", "attribut", "problem", "nuvarande", "nytt_varde"])
    sub = errors[errors.kontroll.isin(["saknat_attribut", "ogiltigt_varde"]) & (errors.objekt != "(hela leveransen)")]
    for _, e in sub.iterrows():
        attr = next((a for lab, a in label_to_attr.items() if lab in e.meddelande), None)
        if attr is None:
            continue
        cur = std.loc[std.OBJEKT == e.objekt, f"{attr}__raw"]
        rows.append({"objekt": e.objekt, "attribut": attr, "problem": e.meddelande,
                     "nuvarande": "" if not len(cur) or is_blank(cur.iloc[0]) else str(cur.iloc[0]),
                     "nytt_varde": ""})
    return pd.DataFrame(rows).drop_duplicates(["objekt", "attribut"])
