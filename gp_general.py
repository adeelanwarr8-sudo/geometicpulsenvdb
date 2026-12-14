"""Independent, deliberately limited general GIS profile for V3.4.1.
No external reference or road schema is used. Full ingestion/correction comes later.
"""
from __future__ import annotations

from dataclasses import dataclass
import geopandas as gpd
from pathlib import Path
from tempfile import TemporaryDirectory
import pyogrio

RULES = {
    'GEN-001': ('CRS saknas', 'Missing coordinate reference system'),
    'GEN-002': ('Geometri saknas', 'Missing geometry'),
    'GEN-003': ('Tom geometri', 'Empty geometry'),
    'GEN-004': ('Ogiltig geometri', 'Invalid geometry'),
    'GEN-005': ('Inga objekt i lagret', 'Layer contains no features'),
}

@dataclass
class GeneralResult:
    findings: list[dict]

    @property
    def blocking_errors(self):
        return len(self.findings)


def check_general(frame: gpd.GeoDataFrame) -> GeneralResult:
    """Read-only structural checks. No implicit reprojection, mutation or repair."""
    findings = []
    def add(rule, row=None):
        findings.append({'rule_id': rule, 'row': row, 'severity': 'error'})
    if frame.crs is None:
        add('GEN-001')
    if frame.empty:
        add('GEN-005')
    for pos, geom in enumerate(frame.geometry):
        if geom is None:
            add('GEN-002', pos)
        elif geom.is_empty:
            add('GEN-003', pos)
        elif not geom.is_valid:
            add('GEN-004', pos)
    return GeneralResult(findings)


def _suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".gpkg", ".geojson", ".json"}:
        raise ValueError("Unsupported format in the initial general GIS profile")
    return suffix


def list_general_layers(data: bytes, filename: str) -> list[str]:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / ("delivery" + _suffix(filename))
        path.write_bytes(data)
        return [str(name) for name, geom_type in pyogrio.list_layers(path) if geom_type is not None]


def read_general_layer(data: bytes, filename: str, layer: str) -> gpd.GeoDataFrame:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / ("delivery" + _suffix(filename))
        path.write_bytes(data)
        return gpd.read_file(path, layer=layer)
