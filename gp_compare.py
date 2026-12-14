"""Change detection against the reference network and a registration proposal.

Status per delivered line:
  befintlig        – runs along existing reference links (geometry unchanged)
  andrad_geometri  – partly along existing links, partly off them (realigned)
  ny               – no existing link underneath (new road)
Reference pieces inside a full-coverage delivery that nothing runs along are
reported as "mojligt_borttagen" (possibly removed).
"""
from __future__ import annotations

from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import pandas as pd

from gp_linref import endpoint_connections, match_line, resolve_overlaps
from gp_rules import is_blank, norm

COMPARE_ATTRS = ["nattyp", "gatunamn", "vaghallartyp", "gcm_typ", "slitlager", "hastighet"]
REGISTER_ATTRS = ["nattyp", "gatunamn", "vaghallartyp", "gcm_typ", "slitlager"]


@dataclass
class CompareResult:
    features: gpd.GeoDataFrame
    segments: gpd.GeoDataFrame
    removed: gpd.GeoDataFrame
    registration: pd.DataFrame

    def counts(self) -> dict:
        vc = self.features["status"].value_counts().to_dict() if len(self.features) else {}
        return {
            "befintlig": int(vc.get("befintlig", 0)),
            "andrad_geometri": int(vc.get("andrad_geometri", 0)),
            "ny": int(vc.get("ny", 0)),
            "andrade_egenskaper": int((self.features["n_andringar"] > 0).sum()) if len(self.features) else 0,
            "mojligt_borttagen": int(len(self.removed)),
        }


def _interval_union_length(intervals: list[tuple[float, float]]) -> float:
    if not intervals:
        return 0.0
    iv = sorted(intervals)
    total, (s, e) = 0.0, iv[0]
    for a, b in iv[1:]:
        if a <= e:
            e = max(e, b)
        else:
            total += e - s
            s, e = a, b
    return total + (e - s)


def _same(a, b) -> bool:
    return norm(a) == norm(b)


def compare(std: gpd.GeoDataFrame, ref, rulebook: dict, full_coverage: bool = True,
            aoi=None) -> CompareResult:
    cfg = rulebook["compare"]
    tol = cfg["match_tolerans_m"]
    attrs_cfg = rulebook["attributes"]
    links = ref.links
    feat_rows, seg_rows, reg_rows = [], [], []

    for _, r in std.iterrows():
        g, obj = r.geometry, r["OBJEKT"]
        if g is None or g.is_empty or g.length == 0:
            continue
        segs = resolve_overlaps(match_line(g, links, tol), r.get("nattyp"))
        matched = _interval_union_length([(s["lev_fran_m"], s["lev_till_m"]) for s in segs])
        share = min(1.0, matched / g.length)
        if share >= cfg["andel_befintlig"] or (share > cfg["andel_ny"] and g.length - matched < cfg.get("max_avvikande_langd_m", 5.0)):
            status = "befintlig"
        elif share <= cfg["andel_ny"]:
            status = "ny"
        else:
            status = "andrad_geometri"

        diffs = []
        for s in segs:
            mid = (s["START_MEASURE"] + s["END_MEASURE"]) / 2
            refv = ref.attr_at(s["ELEMENT_ID"], mid)
            s_out = dict(s) | {"OBJEKT": obj}
            for a in COMPARE_ATTRS:
                s_out[f"nvdb_{a}"] = refv.get(a)
            seg_rows.append(s_out)
            for a in COMPARE_ATTRS:
                v, rv = r.get(a), refv.get(a)
                if is_blank(v):
                    continue
                if is_blank(rv):
                    if a in REGISTER_ATTRS and a != "gcm_typ" or (a == "gcm_typ" and refv.get("nattyp") != "bilnät"):
                        diffs.append((a, None, v, s))
                elif not _same(v, rv):
                    diffs.append((a, rv, v, s))

        # one human-readable line per attribute change (dedupe across segments)
        seen, diff_txt = set(), []
        for a, rv, v, s in diffs:
            key = (a, str(rv), str(v))
            if key in seen:
                continue
            seen.add(key)
            lab = attrs_cfg[a]["label_sv"]
            if a == "hastighet":
                diff_txt.append(f"{lab}: NVDB {rv} km/h, leverans {v} (info – styrs av trafikföreskrift)")
            elif rv is None:
                diff_txt.append(f"{lab}: saknas i NVDB, leverans '{v}'")
            else:
                diff_txt.append(f"{lab}: NVDB '{rv}' → leverans '{v}'")
        n_changes = sum(1 for a, *_ in {(d[0], str(d[1]), str(d[2])) for d in diffs} if a != "hastighet")

        feat_rows.append({
            "OBJEKT": obj, "status": status, "andel_matchad": round(share, 3),
            "element_ids": ", ".join(sorted({s["ELEMENT_ID"] for s in segs})),
            "andringar": "; ".join(diff_txt), "n_andringar": n_changes,
            "nattyp": r.get("nattyp"), "gatunamn": r.get("gatunamn"), "geometry": g,
        })

        # ---- registration proposal --------------------------------------
        if status == "ny":
            new_id = obj if str(obj).upper().startswith("NY") else f"NY:{obj}"
            conns = endpoint_connections(g, links, tol=max(0.5, rulebook["qa"]["nod_tolerans_m"] * 5))
            ctext = "; ".join(f"{c['anda']} ansluter till {c['ELEMENT_ID']} vid {c['MEASURE']:.4f}" for c in conns) \
                or "ingen anslutning till befintligt nät"
            reg_rows.append(_reg(obj, "Vägnät", "referenslänk", f"ny ({g.length:.1f} m)", None,
                                 new_id, 0.0, 1.0, "Med", "skapa ny referenslänk", ctext))
            for a in REGISTER_ATTRS:
                v = r.get(a)
                if not is_blank(v):
                    reg_rows.append(_reg(obj, attrs_cfg[a]["nvdb_layer"], attrs_cfg[a]["nvdb_field"], v, None,
                                         new_id, 0.0, 1.0, "Med", "ny företeelse", ""))
            continue
        if status == "andrad_geometri":
            reg_rows.append(_reg(obj, "Vägnät", "referenslinje", f"{share:.0%} matchar befintlig länk", None,
                                 ", ".join(sorted({s['ELEMENT_ID'] for s in segs})), None, None, None,
                                 "justera geometri", "kontrollera kurvrätning/ombyggnad – ev. ny länkdel"))
        for s in segs:
            mid = (s["START_MEASURE"] + s["END_MEASURE"]) / 2
            refv = ref.attr_at(s["ELEMENT_ID"], mid)
            for a in REGISTER_ATTRS:
                v, rv = r.get(a), refv.get(a)
                if is_blank(v):
                    continue
                if a == "gcm_typ" and refv.get("nattyp") == "bilnät":
                    continue
                if is_blank(rv):
                    action = "ny företeelse"
                elif _same(v, rv):
                    action = "oförändrad"
                else:
                    action = "ändra värde"
                reg_rows.append(_reg(obj, attrs_cfg[a]["nvdb_layer"], attrs_cfg[a]["nvdb_field"], v, rv,
                                     s["ELEMENT_ID"], s["START_MEASURE"], s["END_MEASURE"], s["DIRECTION"],
                                     action, ""))

    features = gpd.GeoDataFrame(feat_rows, geometry="geometry", crs=std.crs) if feat_rows else \
        gpd.GeoDataFrame(columns=["OBJEKT", "status", "andel_matchad", "element_ids", "andringar",
                                  "n_andringar", "geometry"], geometry="geometry", crs=std.crs)
    segments = gpd.GeoDataFrame(seg_rows, geometry="geometry", crs=std.crs) if seg_rows else \
        gpd.GeoDataFrame(columns=["OBJEKT", "ELEMENT_ID", "geometry"], geometry="geometry", crs=std.crs)

    # ---- possibly removed reference pieces -----------------------------
    removed = gpd.GeoDataFrame(columns=["ELEMENT_ID", "m0", "m1", "nattyp", "andel_tackt", "gatunamn", "geometry"],
                               geometry="geometry", crs=links.crs)
    if full_coverage and len(std):
        area = (aoi if aoi is not None else std.union_all().convex_hull).buffer(-15)
        cover = std.union_all().buffer(tol, cap_style=2)
        cand = links.iloc[list(links.sindex.query(area))]
        rows = []
        for _, lk in cand.iterrows():
            L = lk.geometry.length
            if L < 2 or lk.geometry.intersection(area).length < 0.8 * L:
                continue
            covered = lk.geometry.intersection(cover).length / L
            if covered < cfg["borttagen_andel"]:
                mid = (lk.m0 + lk.m1) / 2
                refv = ref.attr_at(lk.ELEMENT_ID, mid)
                rows.append({"ELEMENT_ID": lk.ELEMENT_ID, "m0": lk.m0, "m1": lk.m1, "nattyp": lk.nattyp,
                             "andel_tackt": round(covered, 3), "gatunamn": refv.get("gatunamn"),
                             "geometry": lk.geometry})
                reg_rows.append(_reg("—", "Vägnät", "referenslänkdel", "saknas i leverans", None,
                                     lk.ELEMENT_ID, lk.m0, lk.m1, None, "avsluta länkdel (sätt till-datum)",
                                     "bekräfta med leverantören att vägen har tagits bort"))
        if rows:
            removed = gpd.GeoDataFrame(rows, geometry="geometry", crs=links.crs)

    registration = pd.DataFrame(reg_rows)
    return CompareResult(features, segments, removed, registration)


def _reg(obj, layer, field, value, previous, element, m0, m1, direction, action, note):
    return {"objekt": obj, "foreteelsetyp": layer, "attribut": field, "varde": value,
            "nvdb_idag": previous, "ELEMENT_ID": element,
            "START_MEASURE": None if m0 is None else round(float(m0), 6),
            "END_MEASURE": None if m1 is None else round(float(m1), 6),
            "DIRECTION": direction, "atgard": action, "kommentar": note}
