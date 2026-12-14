# GeometicPulse V3.4.1 — Validation Profile Manager

Base: accepted GitHub V3.4.0 flat package. No deployment or repository modified by this patch.

## Upload into existing GitHub repository root
- Replace `app.py` and `gp_profiles.py`.
- Add `gp_general.py`, `gp_general_ui.py`, `test_validation_profiles.py`.
- Optional: retain this release note in the repository.
- Keep all other files and dependency versions unchanged.

## Scope
General GIS Validation is the default profile and is independent of country and NVDB reference data. In this initial route, GeoPackage and GeoJSON/JSON vector layers can be selected individually. Original imported attributes and geometries (including multipart and Z where supported by the driver) are retained in memory. Five structural checks: missing CRS, null geometry, empty geometry, invalid geometry, empty layer. No automatic CRS inference, transformation, domain/topology checks, correction, optional reference comparison or corrected dataset export are implemented for the general profile yet. A JSON findings report and local approval of structural checks only are provided; no delivery readiness or official acceptance is claimed. Stage 5 and 6 display explicit unavailable messages. The legacy NVDB route is unchanged, and non-Swedish legacy country previews are still illustrative only. Profile/country switches clear case, results, approvals, uploads and case-specific settings; language selection persists. The existing NVDB demo queue is accessed by selecting Sweden and NVDB in Project Settings.

## Verification
Python syntax and 16 pytest tests passed (9 legacy, 7 new) in local Python 3.13 with GeoPandas 1.1.2, Shapely 2.1.2, Pyogrio 0.12.1. Streamlit was not installed locally; live UI/host dependency checks are pending. Direct NVDB benchmark execution reproduced the original engine results: GPKG 7 initial engine errors plus one UI CRS diagnostic, 3 warnings; after auto correction 0 errors, 1 warning, 10 engine log entries plus one UI CRS correction, 3 new roads, 1 changed geometry, 2 attribute changes, 1 possible removal. DXF 7 engine errors plus one UI CRS diagnostic, 3 warnings; after automatic 4 errors, 3 warnings, 1363 engine entries plus one UI CRS correction; after manual 0 errors, 3 warnings, 1369 engine entries plus one UI CRS correction. UI counts are inferred from unchanged UI CRS handling, not live verified.

## Live acceptance checklist
1. Start new session: default General GIS. No NVDB reference required or loaded by profile route.
2. Upload separate General GIS test GeoPackage: valid_mixed layer (4 features, 0 findings), invalid_examples layer (2 features, 2 findings: GEN-002 and GEN-004). Verify report and local approval for valid layer only; changing layer revokes approval.
3. Switch to NVDB, Sweden; run both existing demos and compare numerical results with baseline.
4. Approve a corrected NVDB case; switch profiles and back. Verify no stale case, correction or approval survives. Repeat country switch and bilingual navigation.
5. Verify existing desktop sidebar and seven stages; ensure no new errors or rerun instability.

## Remaining work
Universal ingestion and fidelity verification (V3.4.2), CRS/geometry (V3.4.3), topology and attributes (V3.4.4), correction (V3.4.5), export/audit (V3.4.6), final release verification (V3.4.7). Existing D1-D3 remain in backlog. No official NVDB/DPS conformance claim. Frozen Hugging Face V3.3 remains unchanged.
