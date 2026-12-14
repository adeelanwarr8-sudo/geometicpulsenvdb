"""Reference network built from a Lastkajen (NVDB) GeoPackage extract.

NVDB stores every feature type in its own layer, positioned on reference links
by ELEMENT_ID + START_MEASURE/END_MEASURE (relative 0–1) + DIRECTION.
Vägtrafiknät covers the whole network, so its pieces give us the reference
link geometry. Other feature types are kept as a compact "events" table
(linear-referenced attribute values) for attribute comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely import force_2d

# Lastkajen layer-name fragment -> (canonical attribute, field in that layer)
EVENT_LAYERS = {
    "Vagtrafiknat": ("nattyp", "Nattyp"),
    "Gatunamn": ("gatunamn", "Namn"),
    "Vaghallare": ("vaghallartyp", "Vaghallartyp"),
    "GCM_vagtyp": ("gcm_typ", "Gcm_typ"),
    "Slitlager": ("slitlager", "Slitlagertyp"),
    "Hastighetsgrans": ("hastighet", "Hogsta_tillatna_hastighet"),
    "FunkVagklass": ("funktionell_vagklass", "Klass"),
}
NETWORK_LAYER_KEY = "Vagtrafiknat"


@dataclass
class Reference:
    links: gpd.GeoDataFrame      # one row per reference-link piece (ELEMENT_ID, m0, m1, nattyp, geometry)
    events: pd.DataFrame         # ELEMENT_ID, m0, m1, direction, attr, value
    name: str = "Referens"

    @property
    def crs(self):
        return self.links.crs

    def attr_at(self, element_id: str, measure: float) -> dict:
        """Attribute values valid on a reference link at a given relative measure."""
        ev = self.events[self.events["ELEMENT_ID"] == element_id]
        hit = ev[(ev["m0"] <= measure + 1e-9) & (ev["m1"] >= measure - 1e-9)]
        out: dict = {}
        for _, r in hit.iterrows():
            out.setdefault(r["attr"], r["value"])
        return out


def _find_layer(layers: list[str], key: str) -> str | None:
    for name in layers:
        if key.lower() in name.lower():
            return name
    return None


def build_from_lastkajen(path: str | Path, name: str | None = None) -> Reference:
    """Build a Reference from a raw Lastkajen GeoPackage (one layer per feature type)."""
    path = str(path)
    layers = [l[0] for l in pyogrio.list_layers(path)]
    net_layer = _find_layer(layers, NETWORK_LAYER_KEY)
    if net_layer is None:
        raise ValueError(
            "Hittar inget Vägtrafiknät-lager i referensfilen. "
            "Beställ dataprodukten 'Vägtrafiknät' från Lastkajen."
        )
    net = gpd.read_file(path, layer=net_layer)
    net["geometry"] = force_2d(net.geometry.values)
    links = gpd.GeoDataFrame(
        {
            "ELEMENT_ID": net["ELEMENT_ID"].astype(str),
            "m0": net["START_MEASURE"].astype(float),
            "m1": net["END_MEASURE"].astype(float),
            "nattyp": net["Nattyp"].astype(str),
            "VALID_FROM": net.get("VALID_FROM"),
        },
        geometry=net.geometry,
        crs=net.crs,
    )
    links = links[~links.geometry.is_empty & links.geometry.notna()].reset_index(drop=True)
    links["piece_id"] = links.index.astype(int)

    rows = []
    for key, (attr, field) in EVENT_LAYERS.items():
        lname = _find_layer(layers, key)
        if lname is None:
            continue
        df = pyogrio.read_dataframe(path, layer=lname, read_geometry=False)
        if field not in df.columns or "START_MEASURE" not in df.columns:
            continue
        sub = pd.DataFrame(
            {
                "ELEMENT_ID": df["ELEMENT_ID"].astype(str),
                "m0": df["START_MEASURE"].astype(float),
                "m1": df["END_MEASURE"].astype(float),
                "direction": df["DIRECTION"] if "DIRECTION" in df.columns else None,
                "attr": attr,
                "value": df[field].astype(str),
            }
        )
        rows.append(sub[sub["value"].notna() & (sub["value"] != "None") & (sub["value"] != "nan")])
    events = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(
        columns=["ELEMENT_ID", "m0", "m1", "direction", "attr", "value"]
    )
    return Reference(links=links, events=events, name=name or Path(path).stem)


def save_compact(ref: Reference, path: str | Path) -> None:
    """Write a small, app-ready reference GeoPackage (two layers)."""
    path = str(path)
    ref.links.to_file(path, layer="referenslankar", driver="GPKG")
    ev = gpd.GeoDataFrame(ref.events.copy(), geometry=None)
    pyogrio.write_dataframe(ev, path, layer="egenskaper", driver="GPKG", append=False)
    meta = pd.DataFrame({"key": ["name"], "value": [ref.name]})
    pyogrio.write_dataframe(gpd.GeoDataFrame(meta, geometry=None), path, layer="meta", driver="GPKG")


def load_compact(path: str | Path) -> Reference:
    path = str(path)
    layers = [l[0] for l in pyogrio.list_layers(path)]
    if "referenslankar" not in layers:
        return build_from_lastkajen(path)
    links = gpd.read_file(path, layer="referenslankar")
    events = pyogrio.read_dataframe(path, layer="egenskaper", read_geometry=False)
    name = "Referens"
    if "meta" in layers:
        meta = pyogrio.read_dataframe(path, layer="meta", read_geometry=False)
        if len(meta):
            name = str(meta["value"].iloc[0])
    links["ELEMENT_ID"] = links["ELEMENT_ID"].astype(str)
    events["ELEMENT_ID"] = events["ELEMENT_ID"].astype(str)
    return Reference(links=links, events=events, name=name)
