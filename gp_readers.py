"""NVDB intake: immutable source inventory and separate legacy 2D road view.
Driver-decoded source data are retained in memory; the original upload is the
lossless archive. This is not a certified NVDB exchange-schema reader.
"""
from __future__ import annotations

import hashlib
import re
import stat
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely import force_2d

LINE_TYPES = {"LineString", "MultiLineString", "LineString Z", "MultiLineString Z"}
FORMATS = {".gpkg": "GeoPackage", ".gml": "GML", ".xml": "GML/XML", ".geojson": "GeoJSON",
           ".json": "GeoJSON", ".shp": "Shapefile", ".dxf": "DXF"}
# Application resource safeguards, not Trafikverket specifications.
MAX_ARCHIVE_MEMBERS = 10000
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024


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
    source_layers: dict[str, pd.DataFrame] = field(default_factory=dict)
    inventory: list[dict] = field(default_factory=list)
    source_sha256: str = ""
    source_member: str = ""
    working_lineage: dict[str, pd.DataFrame] = field(default_factory=dict)

    def _selection(self, chosen: list[str] | None = None) -> list[str]:
        names = list(self.layers) if chosen is None else list(chosen)
        if not names or len(set(names)) != len(names) or any(n not in self.layers for n in names):
            raise DeliveryError("Select one or more eligible road-line layers.")
        crs = self.layers[names[0]].crs
        if len(names) > 1 and (crs is None or any(self.layers[n].crs != crs for n in names)):
            raise DeliveryError("Selected road layers have different or missing CRS declarations. Process separately; no CRS is silently assigned.")
        schema = self.layers[names[0]].dtypes.astype(str).to_dict()
        if any(self.layers[n].dtypes.astype(str).to_dict() != schema for n in names[1:]):
            raise DeliveryError("Selected road layers have different decoded schemas. Process separately; cross-layer attribute harmonisation is not yet implemented.")
        return names

    def combined(self, chosen: list[str] | None = None) -> gpd.GeoDataFrame:
        names = self._selection(chosen)
        frames = []
        crs = self.layers[names[0]].crs
        for n in names:
            g = self.layers[n].copy()
            # Never overwrite a supplier column with a legacy helper.
            if "KALLA_LAGER" not in g.columns:
                g["KALLA_LAGER"] = n
            frames.append(g)
        return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=crs)

    def lineage(self, chosen: list[str], raw: gpd.GeoDataFrame | None = None) -> pd.DataFrame:
        """Source-to-working-view crosswalk before any correction or geometry split."""
        from gp_mapping import find_id_column, working_object_ids
        names = self._selection(chosen)
        raw = self.combined(names) if raw is None else raw
        frames = []
        for n in names:
            frame = self.working_lineage[n].assign(source_layer=n)
            idc = find_id_column(self.layers[n])
            frame["source_id_field"] = idc or ""
            frame["source_id_value"] = self.layers[n][idc].astype(str).values if idc else ""
            frames.append(frame)
        crosswalk = pd.concat(frames, ignore_index=True)
        if len(crosswalk) != len(raw):
            raise DeliveryError("Working row lineage does not match the selected source rows.")
        crosswalk["working_row"] = range(len(crosswalk))
        crosswalk["working_object_id"] = working_object_ids(raw)
        return crosswalk[["working_row", "working_object_id", "source_layer", "source_row", "source_fid", "source_part", "source_id_field", "source_id_value"]]

    def manifest(self, chosen: list[str]) -> dict:
        """Auditable intake scope; never presents inventory as validated features."""
        self._selection(chosen)
        rows = [dict(r, selected_for_road_checks=r["layer"] in chosen) for r in self.inventory]
        total = sum(r["source_rows"] or 0 for r in rows)
        selected = sum(r["eligible_line_rows"] for r in rows if r["selected_for_road_checks"])
        incomplete = any(r["read_status"] != "read" for r in rows) or selected != total or any(not r["selected_for_road_checks"] for r in rows)
        return {"intake_version": "3.4.2", "source_filename": self.filename, "source_member": self.source_member,
                "source_sha256": self.source_sha256, "format": self.fmt, "selected_road_layers": list(chosen),
                "source_rows_read": total, "selected_source_line_rows": selected,
                "road_working_rows": sum(len(self.layers[n]) for n in chosen),
                "partial_road_scope": incomplete, "source_has_z": self.has_z,
                "working_geometry": "legacy_2d_lines_multipart_exploded",
                "validation_scope": "selected road lines only; other records and original Z retained at intake, not validated",
                "official_nvdb_acceptance": False, "unreadable_layers": sum(r["read_status"] != "read" for r in rows),
                "lineage_scope": "source-to-intake working rows only; not post-correction lineage", "layers": rows}


def _lines_only(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, int, pd.DataFrame]:
    keep = gdf.geometry.notna() & ~gdf.geometry.is_empty & gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])
    dropped = int((~keep).sum())
    fids = gdf.index.to_numpy(copy=True)
    selected = gdf.reset_index(drop=True).loc[keep.to_numpy()].explode(index_parts=True)
    positions = selected.index.get_level_values(0).to_numpy(dtype=int)
    lineage = pd.DataFrame({"source_row": positions, "source_fid": fids[positions],
                            "source_part": selected.index.get_level_values(1).to_numpy(dtype=int)})
    return selected.reset_index(drop=True), dropped, lineage


def _read_vector(path: Path, fmt: str) -> Delivery:
    notes, inventory = [], []
    try:
        layer_info = pyogrio.list_layers(str(path))
    except Exception as exc:
        raise DeliveryError(f"Could not open {fmt}: {exc}") from exc
    layers, originals, lineage = {}, {}, {}
    declared, has_z = None, False
    for name, gtype in layer_info:
        name = str(name)
        row = dict(layer=name, declared_geometry=None if gtype is None else str(gtype), read_status="read",
                   source_rows=None, eligible_line_rows=0, working_line_rows=0, missing_geometry_rows=0,
                   empty_geometry_rows=0, nonline_rows=0, z_rows=0, multipart_rows=0, crs=None, fields=[], source_fid_index=False)
        try:
            # Driver FIDs are preserved in the source index; they are NOT assumed to be NVDB OIDs.
            g = pyogrio.read_dataframe(str(path), layer=name, fid_as_index=True)
        except Exception as exc:
            row.update(read_status="unreadable", error=str(exc))
            inventory.append(row)
            notes.append(f"Layer '{name}' could not be read: {exc}")
            continue
        originals[name] = g.copy(deep=True)
        row.update(source_rows=len(g), fields=[{"name": str(c), "dtype": str(g[c].dtype)} for c in g.columns],
                   source_fid_index=True)
        if not isinstance(g, gpd.GeoDataFrame):
            inventory.append(row)
            continue
        row["crs"] = g.crs.to_string() if g.crs is not None else None
        geom = g.geometry
        missing, empty = geom.isna(), geom.is_empty
        line = geom.geom_type.isin(["LineString", "MultiLineString"]) & ~missing & ~empty
        row.update(missing_geometry_rows=int(missing.sum()), empty_geometry_rows=int(empty.sum()),
                   nonline_rows=int((~line & ~missing & ~empty).sum()), eligible_line_rows=int(line.sum()),
                   z_rows=int(g.has_z.sum()), multipart_rows=int(geom.geom_type.str.startswith("Multi", na=False).sum()))
        has_z = has_z or bool(row["z_rows"])
        if fmt == "DXF" and "Layer" in g.columns:
            g = g.rename(columns={"Layer": "CAD_LAGER"})
            g = g[[c for c in ["CAD_LAGER", "EntityHandle", "Text", "geometry"] if c in g.columns]]
        g, dropped, crosswalk = _lines_only(g)
        if dropped:
            notes.append(f"Layer '{name}': {dropped} source records retained in intake inventory but excluded from legacy road-line checks.")
        if not g.empty:
            # The existing road algorithm operates in 2D. Never mutate the source frame.
            if g.crs is not None and declared is None:
                declared = g.crs.to_string()
            g["geometry"] = force_2d(g.geometry.values)
            layers[name] = g
            lineage[name] = crosswalk
            row["working_line_rows"] = len(g)
        inventory.append(row)
    return Delivery(path.name, fmt, layers, notes, declared, has_z, originals, inventory, working_lineage=lineage)


def _archive_dataset(path: Path, tmp: Path) -> tuple[Path, str]:
    """Extract a bounded, ordinary ZIP; refuse ambiguity instead of picking first file."""
    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_MEMBERS or sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
            raise DeliveryError("ZIP exceeds intake safety limits (10,000 entries / 512 MiB expanded).")
        seen = set()
        for i in infos:
            p = PurePosixPath(i.filename)
            if (not i.filename or p.is_absolute() or ".." in p.parts or "\\" in i.filename or ":" in i.filename
                    or not p.parts or stat.S_ISLNK(i.external_attr >> 16) or i.flag_bits & 1):
                raise DeliveryError("ZIP contains an unsafe path, link or encrypted entry.")
            key = str(p).casefold()
            if key in seen:
                raise DeliveryError("ZIP contains duplicate paths.")
            seen.add(key)
        zf.extractall(tmp)
    gdbs = [p for p in tmp.rglob("*") if p.is_dir() and p.suffix.lower() == ".gdb"]
    candidates = [(p, "FileGDB") for p in gdbs]
    for p in tmp.rglob("*"):
        if not p.is_file() or any(g in p.parents for g in gdbs):
            continue
        if p.suffix.lower() in FORMATS and not (p.suffix.lower() == ".xml" and p.with_suffix("").suffix.lower() in (".shp", ".gpkg", ".gml")):
            candidates.append((p, FORMATS[p.suffix.lower()]))
    if len(candidates) != 1:
        names = ", ".join(str(p.relative_to(tmp)) for p, _ in candidates)
        raise DeliveryError(f"ZIP must contain exactly one supported dataset (a multilayer GeoPackage or FileGDB is allowed). Found {len(candidates)}: {names}. Upload datasets separately.")
    return candidates[0]


def _read_checked(path: Path, fmt: str) -> Delivery:
    if fmt in {"GML", "GML/XML"}:
        # Generic GDAL vector import only. Reject DTD/entity declarations before parsing.
        data = path.read_bytes()
        if b"\x00" in data or re.search(br"<!\s*(DOCTYPE|ENTITY)\b", data, re.I):
            raise DeliveryError("XML with DTD/entities or non-UTF-8-compatible encoding is not supported in this preview.")
    return _read_vector(path, fmt)


def read_delivery(path: str | Path, original_name: str | None = None) -> Delivery:
    path = Path(path)
    name = original_name or path.name
    suffix = Path(name).suffix.lower()
    if suffix == ".dwg":
        raise DeliveryError("Native DWG is not supported. Export DXF or GeoPackage with source attributes preserved; retain the DWG original.")
    if suffix == ".zip":
        with tempfile.TemporaryDirectory(prefix="gp_zip_") as folder:
            root = Path(folder)
            member, fmt = _archive_dataset(path, root)
            d = _read_checked(member, fmt)
            d.source_member = str(member.relative_to(root))
    elif suffix in FORMATS:
        d = _read_checked(path, FORMATS[suffix])
        d.source_member = name
    else:
        raise DeliveryError(f"Unsupported file format: {suffix}")
    d.filename = name
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
        d.source_sha256 = h.hexdigest()
    if d.fmt == "DXF":
        d.notes.append("DXF road view uses CAD layer names and selected attributes. Original decoded CAD fields are retained separately.")
    return d
