---
title: GeometicPulse
emoji: 🛣️
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Check and correct road-data deliveries
---

# GeometicPulse – leveranskontroll och rättning av vägdata

**GeometicPulse** is a general tool for checking and correcting road-data deliveries against a country's national
road data: read the file, settle the coordinate system, map the supplier's attributes, run geometry/topology/attribute
checks, compare against the current national network, fix what can be fixed, propose how the delivery would be
registered, and write the message to the supplier.

**For Sweden, GeometicPulse uses NVDB data and Trafikverket's standards** (NVDB information model, data product
specifications, open data from Lastkajen). Other countries are previews.

> Not an official service of any road authority. GeometicPulse prepares the checked and corrected package;
> registration in the national road database itself happens in the road authority's own systems.

## Country profiles

GeometicPulse is a general tool: the user first picks a country and its national road database in the sidebar.

| Profile | Status |
|---|---|
| Sweden – NVDB (Trafikverket) | **Fully implemented** – everything below |
| Norway – NVDB (Statens vegvesen) | Preview with clearly labelled example results |
| Denmark – national road data (Vejdirektoratet) | Preview with clearly labelled example results |
| Finland – Digiroad (Finnish Transport Infrastructure Agency) | Preview with clearly labelled example results |

Profiles live in `gp_profiles.py`. Adding a country means adding its data model, rulebook and reference data.

## The seven steps

| Step | What happens |
|---|---|
| 1 · Leverans | Reads GeoPackage (all layers), zipped file geodatabase, GML/XML, DXF, GeoJSON, zipped Shapefile. DWG gets a clear conversion message (ODA File Converter). |
| 2 · Koordinatsystem | Never assumes SWEREF 99 TM. Tests 15 Swedish systems (SWEREF 99 TM, all 12 local zones, RT90, WGS 84) and picks the one where the delivery lands on the reference network. Flags missing or wrong declared CRS. |
| 3 · Attribut | Matches supplier columns to the target schema (alias → fuzzy → value-domain check), translates values (e.g. "Kommun" → `kommunal`, CAD layer `VAG_GC` → `cykelnät`), lets the user fix unmapped values, and saves a **supplier profile** (JSON) for the next delivery. |
| 4 · Kontroll | Geometry, topology and attribute checks named after the quality model in *NVDB – Översiktlig informationsmodell*: min link length, duplicate vertices, spikes, self-intersection, gaps (undershoot), overshoots, crossings without node, duplicates/overlaps, mandatory attributes per network type, allowed values. |
| 5 · Rätta | Fixes the errors and produces a **registration-ready delivery**: assigns the detected CRS and transforms to SWEREF 99 TM, removes duplicate vertices/spikes and identical duplicates, trims overshoots, connects gaps, removes too-short links, optionally nodes at-grade crossings, fills missing/invalid values from NVDB where the geometry already exists, optionally inherits road owner/surface from the connected road, and takes manual values from the case officer for the rest. Every change goes into a correction log (method: automatisk / från NVDB / antagande / manuell), and the delivery is re-checked. Download: corrected GeoPackage (EPSG:3006) + correction log + registration proposal + notice to the supplier. |
| 6 · Förändringar | Compares with NVDB: unchanged / changed geometry / new road / changed attributes / possibly removed (for full-coverage deliveries). |
| 7 · Registrering & besked | **Registration proposal**: every delivered value expressed as an NVDB feature on a reference link – `ELEMENT_ID` + `START_MEASURE`/`END_MEASURE` (0–1) + `DIRECTION` – with the action (new / change / unchanged / end link part). Generates the Swedish completion request – or, after corrections, a notice of corrections – and a case package (GeoPackage with error/change layers, CSV, JSON). The case follows NVDB's statuses and the `dataKontrollerat` flag. |

## Design choices

* **Deterministic.** No AI in the geometry or coordinate handling.
* **Rules as data.** Allowed values, aliases, mandatory attributes and thresholds live in
  `regelbok.yaml`, sourced from Trafikverket's data product specifications (ISA, Tillgänglighetsvägnät)
  and values observed in Lastkajen. A new rule or data product means editing the YAML, not the code – the same idea as NVDB's metamodel.
  Thresholds marked *demo* are GeometicPulse defaults, not official limits.
* **Speed limits are info only.** They come from traffic regulations (RDT/STFS), not from deliveries, so differences are reported for information.
* **Matching tolerance (2 m)** sits above the 0.7 m Douglas–Peucker simplification some NVDB products use.

## Demo data

* `referens_tumba.gpkg` – compact reference built from a Lastkajen GeoPackage extract (Tumba/Rönninge, Botkyrka & Salem, 2026-12-11): 2,143 link pieces, 124 km, plus street names, road owner, GCM type, surface, speed limit, functional class as linear-referenced events.
* `demo_leverans_botkyrka.gpkg` / `.dxf` – a synthetic municipal delivery derived from the reference, delivered **without a CRS in SWEREF 99 18 00**, with 19 planted issues (see `demo_facit.csv`): new streets, a realigned street, a removed street, renamed street, owner change, missing/invalid values, gap, overshoot, duplicate, spike, short link, crossing without node.
* With the default automatic fixes the GeoPackage demo goes from 8 errors to 0. The DXF demo (no attributes) is filled from NVDB for existing roads; the new roads need manual values.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
python -m pytest -q          # end-to-end tests: every planted error found, and fixed
```

Use your own area: order a map extract on Lastkajen (GeoPackage, at least *Vägtrafiknät*), then either upload it
in the sidebar or build a compact reference:

```bash
python prepare_reference.py lastkajen.gpkg referens_omrade.gpkg "Område"
python make_demo_data.py      # regenerate the demo delivery (uses referens_tumba.gpkg)
```

## Structure (flat – all files in one folder)

```
app.py                     Streamlit UI (Swedish / English)
regelbok.yaml              rules, domains, aliases, thresholds
gp_readers.py              delivery formats
gp_crs.py                  coordinate-system detection
gp_mapping.py              attribute + value mapping, supplier profiles
gp_qa.py                   geometry / topology / attribute checks
gp_reference.py            NVDB reference from Lastkajen
gp_linref.py               linear referencing onto reference links
gp_compare.py              change detection + registration proposal
gp_case.py                 update case (NVDB statuses, dataKontrollerat)
gp_fix.py                  corrections + correction log
gp_report.py               completion letter, correction notice, JSON report, export packages
gp_pipeline.py             one-call check used by app and tests
gp_profiles.py             country profiles (Sweden active, others preview)
gp_rules.py, gp_i18n.py    rulebook loader, Swedish/English texts
prepare_reference.py       build a compact reference from a Lastkajen GeoPackage
make_demo_data.py          regenerate the demo delivery and answer key
test_pipeline.py           end-to-end test against the planted answer key
referens_tumba.gpkg, demo_leverans_botkyrka.gpkg/.dxf, demo_facit.csv   demo data
Dockerfile                 Hugging Face Space (theme and upload settings are set here)
```

Author: Adeel Anwar · Quantum Geomatics, Stockholm
