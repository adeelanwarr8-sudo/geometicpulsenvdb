"""Attribute mapping: supplier columns/values -> canonical delivery schema.

Deterministic first (normalised alias match, then fuzzy match, then a check of the
column's values against the allowed domain). The user confirms the result, and
the confirmed mapping can be saved as a supplier profile (JSON) for next time.
"""
from __future__ import annotations

import difflib
import json

import geopandas as gpd
import pandas as pd

from gp_rules import is_blank, norm, tokens

ID_ALIASES = ["objekt_id", "objektid", "id", "fid", "objectid", "object_id", "gid", "lopnr", "entityhandle"]


def _value_matches(attr_cfg: dict, raw) -> str | None:
    """Map one raw value to an allowed canonical value, or None."""
    if is_blank(raw):
        return None
    domain = attr_cfg.get("domain")
    if domain is None:
        return str(raw).strip()
    n = norm(raw)
    for val in domain:
        if norm(val) == n:
            return val
    va = attr_cfg.get("value_aliases", {}) or {}
    for val, aliases in va.items():
        if n in {norm(a) for a in aliases}:
            return val
    # token fallback (e.g. CAD layer 'VAG_GC' -> token 'gc')
    toks = set(tokens(raw))
    hits = []
    for val, aliases in va.items():
        al = {norm(a) for a in aliases if len(norm(a)) >= 2}
        if toks & al:
            hits.append(val)
    if len(hits) == 1:
        return hits[0]
    return None


def _domain_share(attr_cfg: dict, series: pd.Series) -> float:
    vals = [v for v in series.dropna().astype(str).unique() if not is_blank(v)]
    if not vals or attr_cfg.get("domain") is None:
        return 0.0
    ok = sum(1 for v in vals if _value_matches(attr_cfg, v) is not None)
    return ok / len(vals)


def suggest_mapping(gdf: gpd.GeoDataFrame, rulebook: dict) -> dict:
    """Return {canonical_attr: {'column': str|None, 'score': float, 'method': str}}."""
    cols = [c for c in gdf.columns if c not in ("geometry", "KALLA_LAGER")]
    ncols = {c: norm(c) for c in cols}
    result: dict = {}
    used: set[str] = set()
    for attr, cfg in rulebook["attributes"].items():
        aliases = [norm(a) for a in cfg.get("aliases", [])] + [norm(attr)]
        best, score, method = None, 0.0, ""
        for c, nc in ncols.items():
            if c in used:
                continue
            if nc in aliases:
                s, m = 1.0, "alias"
            else:
                s = max(difflib.SequenceMatcher(None, nc, a).ratio() for a in aliases)
                m = "likhet"
            if cfg.get("domain") is not None and s >= 0.5:
                ds = _domain_share(cfg, gdf[c])
                if ds >= 0.5:
                    s = max(s, 0.6 + 0.4 * ds)
                    m = m + "+värden"
            if s > score:
                best, score, method = c, s, m
        # value-only detection for CAD layer columns
        if (best is None or score < 0.75) and cfg.get("domain") is not None:
            for c in cols:
                if c in used:
                    continue
                ds = _domain_share(cfg, gdf[c])
                if ds >= 0.9 and 0.6 + 0.4 * ds > score:
                    best, score, method = c, 0.6 + 0.4 * ds, "värden"
        if best is not None and score >= 0.75:
            result[attr] = {"column": best, "score": round(score, 2), "method": method}
            used.add(best)
        else:
            result[attr] = {"column": None, "score": round(score, 2), "method": ""}
    return result


def find_id_column(gdf: gpd.GeoDataFrame) -> str | None:
    for c in gdf.columns:
        if norm(c) in {norm(a) for a in ID_ALIASES}:
            return c
    return None


def working_object_ids(gdf: gpd.GeoDataFrame) -> list[str]:
    """Unique local row identifiers, not persistent NVDB OIDs.

    Keep unambiguous supplier IDs unchanged. Disambiguate missing or repeated
    IDs (including multipart working rows) without rewriting source attributes.
    """
    idc = find_id_column(gdf)
    if idc is None:
        return [f"L{i+1:04d}" for i in range(len(gdf))]
    raw = gdf[idc]
    ids = raw.astype(str)
    valid = ~raw.map(is_blank) & ~ids.duplicated(keep=False)
    reserved = set(ids)
    out = []
    for i, (value, keep) in enumerate(zip(ids, valid)):
        if keep:
            out.append(value)
            continue
        candidate = f"GP-ROW-{i+1:06d}"
        while candidate in reserved:
            candidate += "-LOCAL"
        reserved.add(candidate)
        out.append(candidate)
    return out


def apply_mapping(gdf: gpd.GeoDataFrame, column_map: dict[str, str | None], rulebook: dict,
                  value_overrides: dict | None = None) -> gpd.GeoDataFrame:
    """Build the standardised delivery: canonical columns + <attr>__raw + OBJEKT."""
    value_overrides = value_overrides or {}
    out = gpd.GeoDataFrame(geometry=gdf.geometry.values, crs=gdf.crs)
    out["OBJEKT"] = working_object_ids(gdf)
    for attr, cfg in rulebook["attributes"].items():
        col = column_map.get(attr)
        if not col or col not in gdf.columns:
            out[attr] = None
            out[f"{attr}__raw"] = None
            continue
        raw = gdf[col]
        ov = value_overrides.get(attr, {})
        mapped = []
        for v in raw:
            if not is_blank(v) and str(v) in ov:
                mapped.append(ov[str(v)])
            else:
                mapped.append(_value_matches(cfg, v))
        out[attr] = mapped
        out[f"{attr}__raw"] = [None if is_blank(v) else str(v) for v in raw]
    return out


def unmapped_values(std: gpd.GeoDataFrame, rulebook: dict) -> dict[str, list[str]]:
    """Raw values that could not be mapped to the allowed domain, per attribute."""
    res = {}
    for attr, cfg in rulebook["attributes"].items():
        if cfg.get("domain") is None or f"{attr}__raw" not in std:
            continue
        bad = std[(std[f"{attr}__raw"].notna()) & (std[attr].isna())][f"{attr}__raw"].unique().tolist()
        if bad:
            res[attr] = sorted(map(str, bad))
    return res


def profile_to_json(name: str, column_map: dict, value_overrides: dict) -> str:
    return json.dumps({"leverantorsprofil": name, "kolumner": column_map, "vardeoversattning": value_overrides},
                      ensure_ascii=False, indent=2)


def profile_from_json(text: str) -> tuple[str, dict, dict]:
    d = json.loads(text)
    return d.get("leverantorsprofil", ""), d.get("kolumner", {}), d.get("vardeoversattning", {})
