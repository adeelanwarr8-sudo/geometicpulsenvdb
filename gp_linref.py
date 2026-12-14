"""Linear referencing: project delivered lines onto NVDB reference links.

For each delivered line we find the reference-link pieces it runs along
(same direction within a tolerance) and express the overlap the way NVDB
stores features: ELEMENT_ID + START_MEASURE/END_MEASURE (relative 0–1 along
the reference link) + DIRECTION (Med/Mot relative to the link).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import linemerge, substring


def _parts(geom):
    if geom.is_empty:
        return []
    t = geom.geom_type
    if t == "LineString":
        return [geom]
    if t == "MultiLineString":
        merged = linemerge(geom)
        return list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
    if t == "GeometryCollection":
        return [g for g in geom.geoms if g.geom_type == "LineString"]
    return []


def match_line(line: LineString, links, tol: float, min_cos: float = 0.85) -> list[dict]:
    """Return overlap segments between one delivered line and reference pieces."""
    out = []
    if line is None or line.is_empty or line.length == 0:
        return out
    buf = line.buffer(tol, cap_style=2)
    for pi in links.sindex.query(buf):
        piece = links.geometry.iloc[pi]
        inside = piece.intersection(buf)
        for part in _parts(inside):
            plen = part.length
            if plen < 0.5:
                continue
            a, b = Point(part.coords[0]), Point(part.coords[-1])
            ta, tb = line.project(a), line.project(b)
            # local direction agreement, measured around the middle of the part
            # (robust for closed loops where the two ends coincide)
            p1, p2 = part.interpolate(0.4, normalized=True), part.interpolate(0.6, normalized=True)
            t1, t2 = line.project(p1), line.project(p2)
            v_part = np.array(p2.coords[0]) - np.array(p1.coords[0])
            v_line = np.array(line.interpolate(t2).coords[0]) - np.array(line.interpolate(t1).coords[0])
            n1, n2 = np.linalg.norm(v_part), np.linalg.norm(v_line)
            if n1 < 1e-6 or n2 < 1e-6:
                continue
            cos = float(np.dot(v_part, v_line) / (n1 * n2))
            if abs(cos) < min_cos:
                continue  # crossing link, not running along
            if plen < min(3.0, 0.5 * piece.length, 0.5 * line.length):
                continue
            # mean offset between the piece part and the delivered line
            n_s = max(2, int(plen // 2) + 1)
            offs = [line.distance(part.interpolate(t, normalized=True)) for t in np.linspace(0, 1, n_s)]
            if part.is_closed or a.distance(b) < 1e-6:
                ta, tb = 0.0, line.length
            if part.is_closed or a.distance(b) < 1e-6:
                fa, fb = 0.0, 1.0
                same_dir = (piece.project(p2, normalized=True) - piece.project(p1, normalized=True)) * (t2 - t1) >= 0
            else:
                fa, fb = piece.project(a, normalized=True), piece.project(b, normalized=True)
                same_dir = None
            m0, m1 = float(links["m0"].iloc[pi]), float(links["m1"].iloc[pi])
            ma, mb = m0 + fa * (m1 - m0), m0 + fb * (m1 - m0)
            if same_dir is None:
                same_dir = (mb - ma) * (tb - ta) >= 0
            direction = "Med" if same_dir else "Mot"
            out.append({
                "ELEMENT_ID": links["ELEMENT_ID"].iloc[pi],
                "piece_id": int(links["piece_id"].iloc[pi]) if "piece_id" in links else int(pi),
                "START_MEASURE": round(min(ma, mb), 6),
                "END_MEASURE": round(max(ma, mb), 6),
                "DIRECTION": direction,
                "langd_m": round(plen, 2),
                "avvikelse_m": round(float(np.mean(offs)), 3),
                "nvdb_nattyp_lank": links["nattyp"].iloc[pi] if "nattyp" in links else None,
                "lev_fran_m": round(min(ta, tb), 2),
                "lev_till_m": round(max(ta, tb), 2),
                "geometry": part,
            })
    out.sort(key=lambda r: r["lev_fran_m"])
    return out


def resolve_overlaps(segs: list[dict], nattyp=None) -> list[dict]:
    """Where several reference pieces run along the same stretch (e.g. a sidewalk
    link right next to the street), keep the best: same network type first,
    then the smallest offset."""
    order = sorted(segs, key=lambda s: (0 if (nattyp and s.get("nvdb_nattyp_lank") == nattyp) else 1,
                                        s.get("avvikelse_m", 0)))
    kept: list[dict] = []
    for s in order:
        a, b = s["lev_fran_m"], s["lev_till_m"]
        L = max(b - a, 1e-6)
        ov = sum(max(0.0, min(b, k["lev_till_m"]) - max(a, k["lev_fran_m"])) for k in kept)
        if ov / L < 0.5:
            kept.append(s)
    kept.sort(key=lambda r: r["lev_fran_m"])
    return kept


def endpoint_connections(line: LineString, links, tol: float = 0.5) -> list[dict]:
    """Where a new line's end points attach to existing reference links (future ports)."""
    res = []
    for label, xy in (("start", line.coords[0]), ("slut", line.coords[-1])):
        p = Point(xy[:2])
        best = None
        for pi in links.sindex.query(p.buffer(tol)):
            piece = links.geometry.iloc[pi]
            d = piece.distance(p)
            if d <= tol and (best is None or d < best[0]):
                f = piece.project(p, normalized=True)
                m0, m1 = float(links["m0"].iloc[pi]), float(links["m1"].iloc[pi])
                best = (d, links["ELEMENT_ID"].iloc[pi], m0 + f * (m1 - m0))
        if best:
            res.append({"anda": label, "ELEMENT_ID": best[1], "MEASURE": round(best[2], 6),
                        "avstand_m": round(best[0], 3)})
    return res
