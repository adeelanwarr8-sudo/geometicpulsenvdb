"""Create a synthetic supplier delivery ("leverans") from the NVDB reference,
with deliberately planted errors and changes, so the demo shows every check.

Output (same folder):
  demo_leverans_botkyrka.gpkg   – lines, NO CRS, coordinates in SWEREF 99 18 00 (EPSG:3011)
  demo_leverans_botkyrka.dxf    – same geometry as CAD layers (VAG_BIL, VAG_GC, VAG_GANG)
  demo_facit.csv                – answer key: what was planted where (used by tests)

Run:  python make_demo_data.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import ezdxf
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point, box
from shapely.ops import linemerge, substring

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from gp_reference import load_compact  # noqa: E402

BOX = box(658900, 6565400, 659600, 6566000)   # demo area, SWEREF 99 TM
SUPPLIER_CRS = 3011                            # SWEREF 99 18 00 – a typical municipal local zone
rng = np.random.default_rng(42)

OWNER_WORD = {"kommunal": "Kommun", "enskild": "Enskild", "statlig": "Stat"}
TYPE_WORD = {"bilnät": "Bilväg", "cykelnät": "GC-väg", "gångnät": "Gångväg"}
SURF_WORD = {"belagd": "Asfalt", "grus": "Grus"}


def streets_from_reference(ref):
    links = ref.links[ref.links.geometry.centroid.within(BOX)].copy()
    recs = []
    ev = ref.events
    for _, r in links.iterrows():
        # split the piece wherever any attribute event starts/ends (homogeneous segments)
        e = ev[(ev.ELEMENT_ID == r.ELEMENT_ID)]
        span = r.m1 - r.m0
        L = r.geometry.length
        raw = sorted({float(x) for x in pd.concat([e.m0, e.m1]) if r.m0 < x < r.m1})
        pos = _clean_cuts([(x - r.m0) / span * L for x in raw], L)
        cuts = [r.m0 + p_ / L * span for p_ in pos]
        bounds = [r.m0] + cuts + [r.m1]
        geom = r.geometry
        for a_, b_ in zip(bounds[:-1], bounds[1:]):
            fa, fb = (a_ - r.m0) / span, (b_ - r.m0) / span
            part = substring(geom, fa, fb, normalized=True)
            if part.is_empty or part.length < 0.01 or part.geom_type != "LineString":
                continue
            part = part.intersection(BOX)
            if part.is_empty or part.length < 0.01:
                continue
            a = ref.attr_at(r.ELEMENT_ID, (a_ + b_) / 2)
            recs.append({
                "nattyp": a.get("nattyp", r.nattyp),
                "gatunamn": a.get("gatunamn", ""),
                "vaghallartyp": a.get("vaghallartyp", ""),
                "gcm_typ": a.get("gcm_typ", ""),
                "slitlager": a.get("slitlager", ""),
                "hastighet": a.get("hastighet", ""),
                "geometry": part,
            })
    df = gpd.GeoDataFrame(recs, crs=ref.crs)
    keys = ["nattyp", "gatunamn", "vaghallartyp", "gcm_typ", "slitlager", "hastighet"]
    # junction nodes = endpoints shared by 3+ pieces; streets are split there so the
    # delivery is noded like a real network delivery
    from collections import Counter
    ends = Counter()
    for geom in df.geometry.explode():
        for c in (geom.coords[0], geom.coords[-1]):
            ends[(round(c[0], 2), round(c[1], 2))] += 1
    junctions = [Point(xy) for xy, n in ends.items() if n >= 3]
    jgeom = gpd.GeoSeries(junctions)
    out = []
    for k, g in df.groupby(keys, dropna=False):
        merged = linemerge(list(g.geometry.explode()))
        parts = list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
        for p in parts:
            near = [pt for pt in jgeom.iloc[list(jgeom.sindex.query(p.buffer(0.01)))] if
                    pt.distance(Point(p.coords[0])) > 0.01 and pt.distance(Point(p.coords[-1])) > 0.01]
            pieces = [p]
            if near:
                cuts = _clean_cuts([p.project(pt) for pt in near], p.length)
                bounds = [0.0] + cuts + [p.length]
                pieces = [substring(p, a, b) for a, b in zip(bounds[:-1], bounds[1:])]
            for piece in pieces:
                out.append(dict(zip(keys, k)) | {"geometry": piece})
    res = gpd.GeoDataFrame(out, crs=ref.crs)
    # also node at crossings (NVDB links run through junctions via ports, so
    # crossings are not always link ends) – keeps the demo delivery fully noded
    geoms = list(res.geometry)
    sidx = res.sindex
    cuts = {i: [] for i in range(len(geoms))}
    for i, g in enumerate(geoms):
        for j in sidx.query(g):
            if j <= i:
                continue
            inter = g.intersection(geoms[j])
            pts = [inter] if inter.geom_type == "Point" else [x for x in getattr(inter, "geoms", []) if x.geom_type == "Point"]
            for pt in pts:
                for k_, gg in ((i, g), (j, geoms[j])):
                    if pt.distance(Point(gg.coords[0])) > 0.05 and pt.distance(Point(gg.coords[-1])) > 0.05:
                        cuts[k_].append(gg.project(pt))
    rows = []
    for i, r in res.iterrows():
        g = r.geometry
        b = [0.0] + _clean_cuts(cuts[i], g.length) + [g.length]
        for a, c in zip(b[:-1], b[1:]):
            rows.append(r.drop("geometry").to_dict() | {"geometry": substring(g, a, c)})
    return gpd.GeoDataFrame(rows, crs=ref.crs)


def _clean_cuts(cuts, length, min_gap=1.0):
    """Cut positions at least min_gap from the ends and from each other."""
    out = []
    for c in sorted(cuts):
        if c < min_gap or c > length - min_gap:
            continue
        if out and c - out[-1] < min_gap:
            continue
        out.append(c)
    return out


def to_supplier(df):
    """Rename/re-code to how a municipality might deliver it."""
    s = pd.DataFrame({
        "OBJEKT_ID": [f"BOT-{i:04d}" for i in range(len(df))],
        "TYP": df["nattyp"].map(TYPE_WORD).fillna(""),
        "GATA": df["gatunamn"].fillna(""),
        "HUVUDMAN": df["vaghallartyp"].map(OWNER_WORD).fillna(""),
        "GCM_TYP": df["gcm_typ"].fillna(""),
        "BELAGGNING": df["slitlager"].map(SURF_WORD).fillna(""),
        "HAST_KMH": df["hastighet"].fillna(""),
        "PROJEKT": "Relationshandling 2026-11, Tumba",
    })
    return gpd.GeoDataFrame(s, geometry=df.geometry.values, crs=df.crs)


def clear_spot(lines, start, direction, length, other_buffer=12):
    """Return a straight line from start along direction if it doesn't come near other lines."""
    end = Point(start.x + direction[0] * length, start.y + direction[1] * length)
    cand = LineString([start, end])
    probe = substring(cand, other_buffer + 2, length)
    if lines.distance(probe).min() > other_buffer and BOX.buffer(-20).contains(end):
        return cand
    return None


def main():
    ref = load_compact(ROOT / "referens_tumba.gpkg")
    base = streets_from_reference(ref)
    d = to_supplier(base)
    facit = []

    def note(kind, oid, text):
        facit.append({"typ": kind, "objekt_id": oid, "beskrivning": text})

    bil = d[(d.TYP == "Bilväg") & (d.GATA != "") & (d.length > 60)].sort_values("GATA")
    named = list(bil.index)

    # --- E9: removed street (left out of a full-coverage delivery) -------------
    i_removed = named[0]
    note("borttagen", d.at[i_removed, "OBJEKT_ID"], f"{d.at[i_removed,'GATA']} saknas i leveransen")
    removed_geom = d.at[i_removed, "geometry"]
    d = d.drop(index=i_removed)

    # --- E10: name changed (typo) ---------------------------------------------
    i = named[1]
    old = d.at[i, "GATA"]
    d.at[i, "GATA"] = old.replace("v", "vv", 1) if "v" in old else old + "s"
    note("andrat_namn", d.at[i, "OBJEKT_ID"], f"Gatunamn '{old}' -> '{d.at[i,'GATA']}'")

    # --- E11: missing name (warning) and missing owner (error) ----------------
    i = next(k for k in named[2:] if d.at[k, "HUVUDMAN"] == "Kommun" and k not in named[3:8])
    note("saknar_gatunamn", d.at[i, "OBJEKT_ID"], "Gatunamn saknas på kommunal gata"); d.at[i, "GATA"] = ""
    i = named[3]; note("saknar_vaghallare", d.at[i, "OBJEKT_ID"], "Huvudman saknas"); d.at[i, "HUVUDMAN"] = ""

    # --- E12: invalid domain values ---------------------------------------------
    i = named[4]; note("ogiltigt_varde", d.at[i, "OBJEKT_ID"], "HAST_KMH = 35 (ej tillåtet värde)"); d.at[i, "HAST_KMH"] = "35"
    gcm = d[(d.TYP != "Bilväg") & (d.length > 30)]
    j = gcm.index[0]; note("ogiltigt_varde", d.at[j, "OBJEKT_ID"], "GCM_TYP = 'Gångstråk' (ej tillåtet värde)"); d.at[j, "GCM_TYP"] = "Gångstråk"

    # --- E13: speed differs from NVDB (info only) --------------------------------
    i = named[5]
    if d.at[i, "HAST_KMH"] in ("30", "40", "50"):
        new = {"30": "40", "40": "50", "50": "30"}[d.at[i, "HAST_KMH"]]
        note("hastighet_info", d.at[i, "OBJEKT_ID"], f"HAST_KMH {d.at[i,'HAST_KMH']} -> {new} (avviker från trafikföreskrift)")
        d.at[i, "HAST_KMH"] = new

    # --- E14: owner changed kommunal <-> enskild ---------------------------------
    i = named[6]
    old = d.at[i, "HUVUDMAN"]
    d.at[i, "HUVUDMAN"] = "Enskild" if old == "Kommun" else "Kommun"
    note("andrad_vaghallare", d.at[i, "OBJEKT_ID"], f"Huvudman {old} -> {d.at[i,'HUVUDMAN']}")

    # --- E8: realigned geometry (middle part shifted ~6 m) ---------------------
    i = named[7]
    g = d.at[i, "geometry"]
    L = g.length
    pts = [g.interpolate(t) for t in np.linspace(0, L, 25)]
    shifted = []
    for k, p in enumerate(pts):
        w = np.sin(np.pi * k / (len(pts) - 1))
        shifted.append((p.x + 6 * w, p.y + 6 * w))
    d.at[i, "geometry"] = LineString(shifted)
    note("andrad_geometri", d.at[i, "OBJEKT_ID"], "Mittpartiet flyttat ca 6–8 m (kurvrätning)")

    # --- E1/E2: new streets (one connected, one with a gap) -------------------
    all_lines = d.geometry.union_all()
    new_rows = []
    made = 0
    tries = [(idx, t, sgn, ln) for ln in (70, 50) for idx in bil.index[8:] for t in (0.5, 0.3, 0.7) for sgn in (1, -1)]
    for idx, t, sgn, ln in tries:
        if idx not in d.index or made >= 2:
            continue
        g = d.at[idx, "geometry"]
        p = g.interpolate(t, normalized=True)
        q = g.interpolate(t * g.length + 1.0)
        tx, ty = q.x - p.x, q.y - p.y
        n = np.hypot(tx, ty)
        if n == 0:
            continue
        if True:
            nx, ny = -ty / n * sgn, tx / n * sgn
            cand = clear_spot(gpd.GeoSeries([all_lines]), p, (nx, ny), ln, other_buffer=8)
            if cand is None:
                continue
            made += 1
            if made == 1:
                oid = "NY-0001"
                new_rows.append({"OBJEKT_ID": oid, "TYP": "Bilväg", "GATA": "Nybyggesvägen", "HUVUDMAN": "Kommun",
                                 "GCM_TYP": "", "BELAGGNING": "Asfalt", "HAST_KMH": "30",
                                 "PROJEKT": "Relationshandling 2026-11, Tumba", "geometry": cand})
                note("ny_vag", oid, "Ny gata, korrekt ansluten")
            else:
                oid = "NY-0002"
                short = LineString([(p.x + nx * 1.5, p.y + ny * 1.5), cand.coords[-1]])
                new_rows.append({"OBJEKT_ID": oid, "TYP": "Bilväg", "GATA": "Glappvägen", "HUVUDMAN": "Kommun",
                                 "GCM_TYP": "", "BELAGGNING": "Asfalt", "HAST_KMH": "30",
                                 "PROJEKT": "Relationshandling 2026-11, Tumba", "geometry": short})
                note("ny_vag", oid, "Ny gata")
                note("glapp", oid, "Startpunkten ligger 1,5 m från befintlig gata (ej ansluten)")
            all_lines = all_lines.union(cand.buffer(15))
            continue

    # --- E7: new GCM path crossing a street without a node --------------------
    tgt = d.loc[bil.index[-1], "geometry"] if bil.index[-1] in d.index else d.loc[named[8], "geometry"]
    mid = tgt.interpolate(0.5, normalized=True)
    q = tgt.interpolate(0.5 * tgt.length + 1.0)
    tx, ty = q.x - mid.x, q.y - mid.y
    n = np.hypot(tx, ty)
    nx, ny = -ty / n, tx / n
    cross = LineString([(mid.x - nx * 8, mid.y - ny * 8), (mid.x + nx * 8, mid.y + ny * 8)])
    new_rows.append({"OBJEKT_ID": "NY-0003", "TYP": "GC-väg", "GATA": "", "HUVUDMAN": "Kommun",
                     "GCM_TYP": "Gång- och cykelbana", "BELAGGNING": "Asfalt", "HAST_KMH": "",
                     "PROJEKT": "Relationshandling 2026-11, Tumba", "geometry": cross})
    note("ny_vag", "NY-0003", "Ny GC-passage")
    note("korsning_utan_nod", "NY-0003", "Korsar gata utan gemensam nod")

    # --- E3: overshoot – extend a GCM line 2 m past its end node ----------------
    gl = d[(d.TYP != "Bilväg")]
    for j in gl.index[3:]:
        g = d.at[j, "geometry"]
        others = d.drop(index=j).geometry
        end = Point(g.coords[-1])
        if others.distance(end).min() < 0.05:
            a, b = np.array(g.coords[-2][:2]), np.array(g.coords[-1][:2])
            v = (b - a) / np.linalg.norm(b - a)
            d.at[j, "geometry"] = LineString(list(g.coords) + [tuple(b + v * 2.0)])
            note("overshoot", d.at[j, "OBJEKT_ID"], "Linjen fortsätter 2 m förbi korsningen")
            break

    # --- E4: duplicate line -----------------------------------------------------
    j = gl.index[1]
    dup = d.loc[[j]].copy()
    dup["OBJEKT_ID"] = d.at[j, "OBJEKT_ID"] + "-KOPIA"
    note("dubblett", dup["OBJEKT_ID"].iloc[0], f"Dubblett av {d.at[j,'OBJEKT_ID']}")

    # --- E5: spike vertex --------------------------------------------------------
    j = gl.index[5]
    g = d.at[j, "geometry"]
    cs = list(g.coords)
    if len(cs) >= 2:
        a, b = np.array(cs[0][:2]), np.array(cs[1][:2])
        m = (a + b) / 2
        v = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        spike = m + np.array([-v[1], v[0]]) * 7.0
        d.at[j, "geometry"] = LineString([tuple(a), tuple(m), tuple(spike), tuple(m + v * 0.3)] + cs[1:])
        note("spik", d.at[j, "OBJEKT_ID"], "Spik (fel brytpunkt) i geometrin")

    # --- E6: very short link (< min länklängd) ----------------------------------
    p0 = d.loc[bil.index[5], "geometry"].coords[0] if bil.index[5] in d.index else d.geometry.iloc[0].coords[0]
    new_rows.append({"OBJEKT_ID": "NY-0004", "TYP": "Gångväg", "GATA": "", "HUVUDMAN": "Kommun",
                     "GCM_TYP": "Gångbana", "BELAGGNING": "Asfalt", "HAST_KMH": "",
                     "PROJEKT": "Relationshandling 2026-11, Tumba",
                     "geometry": LineString([p0[:2], (p0[0] + 0.4, p0[1] + 0.2)])})
    note("kort_lank", "NY-0004", "Länk kortare än minsta länklängd (0,45 m)")

    d = pd.concat([d, dup, gpd.GeoDataFrame(new_rows, crs=d.crs)], ignore_index=True)
    d = gpd.GeoDataFrame(d, geometry="geometry", crs=ref.crs)

    # --- Coordinate system: deliver in local zone and drop the CRS -------------
    local = d.to_crs(SUPPLIER_CRS)
    out = ROOT / "demo_leverans_botkyrka.gpkg"
    if out.exists():
        out.unlink()
    nocrs = local.copy()
    nocrs = nocrs.set_crs(None, allow_override=True)
    nocrs.to_file(out, layer="vagar_leverans", driver="GPKG")
    note("crs", "-", "Filen saknar koordinatsystem; koordinaterna är i SWEREF 99 18 00 (EPSG:3011)")

    # --- DXF version (CAD layers by type) --------------------------------------
    doc = ezdxf.new("R2013")
    msp = doc.modelspace()
    layer_of = {"Bilväg": "VAG_BIL", "GC-väg": "VAG_GC", "Gångväg": "VAG_GANG"}
    for ln in layer_of.values():
        doc.layers.add(ln)
    for _, r in local.iterrows():
        msp.add_lwpolyline([c[:2] for c in r.geometry.coords], dxfattribs={"layer": layer_of.get(r.TYP, "VAG_OVRIGT")})
    doc.saveas(ROOT / "demo_leverans_botkyrka.dxf")

    pd.DataFrame(facit).to_csv(ROOT / "demo_facit.csv", index=False)
    print(f"Leverans: {len(d)} linjer, {len(facit)} planterade avvikelser")
    print(pd.DataFrame(facit).to_string())


if __name__ == "__main__":
    main()
