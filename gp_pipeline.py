"""One call that runs the whole intake check (used by the app and the tests)."""
from __future__ import annotations

from dataclasses import dataclass

import geopandas as gpd

from gp_compare import CompareResult, compare
from gp_crs import apply_crs
from gp_mapping import apply_mapping
from gp_qa import run_qa, summarise


@dataclass
class CheckResult:
    std: gpd.GeoDataFrame
    errors: gpd.GeoDataFrame
    cmp: CompareResult
    summary: dict
    aoi: object


def run_check(raw: gpd.GeoDataFrame, ref, rulebook: dict, epsg: int, column_map: dict,
              value_overrides: dict | None = None, full_coverage: bool = True) -> CheckResult:
    std = apply_mapping(raw, column_map, rulebook, value_overrides)
    std = apply_crs(std, epsg, int(rulebook.get("target_crs", 3006)))
    if ref.crs is not None and std.crs != ref.crs:
        std = std.to_crs(ref.crs)
    return check_std(std, ref, rulebook, full_coverage)


def check_std(std: gpd.GeoDataFrame, ref, rulebook: dict, full_coverage: bool = True, aoi=None) -> CheckResult:
    """Run checks + comparison on an already harmonised delivery (also used after corrections)."""
    aoi = aoi if aoi is not None else std.union_all().convex_hull
    errors = run_qa(std, rulebook, aoi)
    cmp = compare(std, ref, rulebook, full_coverage=full_coverage, aoi=aoi)
    return CheckResult(std=std, errors=errors, cmp=cmp, summary=summarise(errors), aoi=aoi)
