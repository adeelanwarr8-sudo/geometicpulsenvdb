"""Read supplier deliveries in the formats Trafikverket's road-data unit sees most:
GeoPackage, file geodatabase (zipped), XML/GML, DXF – plus GeoJSON and Shapefile.
DWG is proprietary: we explain how to convert it rather than fail silently.
"""
from __future__ import annotations

import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely import force_2d

LINE_TYPES = {"LineString", "MultiLineString", "LineString Z", "MultiLineString Z"}


class DeliveryError(Exception):
    pass


@dataclass
class Delivery:
    filename: str
    fmt: str
    layers: dict[str, gpd.GeoDataFrame]
    notes: list[str] = field(default_factory=list)
    declared_crs: str | None = None
    has_z: bool = False

    def combined(self, chosen: list[str] | None = None) -> gpd.GeoDataFrame:
        names = chosen or list(self.layers)
        frames = []
        for n in names:
            g = self.layers[n].copy()
            g["KALLA_LAGER"] = n
            frames.append(g)
        out = pd.concat(frames, ignore_index=True)
        return gpd.GeoDataFrame(out, geometry="geometry", crs=frames[0].crs)


def _lines_only(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, int]:
    gdf = gdf[gdf.geometry.notna()]
    keep = gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])
    dropped = int((~keep).sum())
    gdf = gdf[keep].explode(index_parts=False).reset_index(drop=True)
    return gdf, dropped


def _read_vector(path: Path, fmt: str) -> Delivery:
    notes: list[str] = []
    try:
        layer_info = pyogrio.list_layers(str(path))
    except Exception as exc:  # noqa: BLE001
        raise DeliveryError(f"Kunde inte läsa filen ({fmt}): {exc}") from exc
    layers: dict[str, gpd.GeoDataFrame] = {}
    declared = None
    has_z = False
    for name, _gtype in layer_info:
        try:
            g = gpd.read_file(str(path), layer=name)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"Lager '{name}' kunde inte läsas: {exc}")
            continue
        if g.geometry is None or g.empty:
            continue
        if fmt == "DXF" and "Layer" in g.columns:
            g = g.rename(columns={"Layer": "CAD_LAGER"})
            g = g[[c for c in ["CAD_LAGER", "EntityHandle", "Text", "geometry"] if c in g.columns]]
        g, dropped = _lines_only(g)
        if dropped:
            notes.append(f"Lager '{name}': {dropped} objekt som inte är linjer ignorerades (punkter/ytor/text).")
        if g.empty:
            continue
        has_z = has_z or bool(g.has_z.any())
        if g.crs is not None and declared is None:
            declared = g.crs.to_string()
        g["geometry"] = force_2d(g.geometry.values)
        layers[name] = g
    if not layers:
        raise DeliveryError("Filen innehåller inga linjeobjekt.")
    return Delivery(path.name, fmt, layers, notes, declared, has_z)


def read_delivery(path: str | Path, original_name: str | None = None) -> Delivery:
    path = Path(path)
    name = original_name or path.name
    suffix = Path(name).suffix.lower()
    if suffix == ".dwg":
        raise DeliveryError(
            "DWG är ett slutet format. Konvertera till DXF med ODA File Converter "
            "(gratis) eller exportera DXF från CAD-programmet och ladda upp igen."
        )
    if suffix == ".zip":
        tmp = Path(tempfile.mkdtemp(prefix="gp_zip_"))
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp)
        gdbs = [p for p in tmp.rglob("*.gdb") if p.is_dir()]
        if gdbs:
            d = _read_vector(gdbs[0], "FileGDB")
        else:
            for ext, fmt in ((".gpkg", "GeoPackage"), (".gml", "GML"), (".xml", "GML/XML"),
                             (".shp", "Shapefile"), (".geojson", "GeoJSON"), (".dxf", "DXF")):
                hits = list(tmp.rglob(f"*{ext}"))
                if hits:
                    d = _read_vector(hits[0], fmt)
                    break
            else:
                raise DeliveryError("Zip-filen innehåller ingen läsbar geodatafil (.gdb, .gpkg, .gml, .shp, .dxf).")
        d.filename = name
        return d
    fmt = {
        ".gpkg": "GeoPackage", ".gml": "GML", ".xml": "GML/XML", ".geojson": "GeoJSON",
        ".json": "GeoJSON", ".shp": "Shapefile", ".dxf": "DXF",
    }.get(suffix)
    if fmt is None:
        raise DeliveryError(f"Filformatet '{suffix}' stöds inte.")
    d = _read_vector(path, fmt)
    d.filename = name
    if fmt == "DXF":
        d.notes.append("DXF saknar attribut – nättyp hämtas från CAD-lagrens namn (t.ex. VAG_BIL, VAG_GC).")
    return d
