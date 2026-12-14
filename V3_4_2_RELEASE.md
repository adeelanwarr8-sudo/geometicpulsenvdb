# GeometicPulse V3.4.2 — NVDB Data Ingestion Engine

## Scope and deployment
NVDB-first intake implementation on the V3.4.1 development baseline. Upload the seven files in the flat patch to the GitHub repository root. Replace the five existing Python modules and add `test_nvdb_ingestion.py` and this release note. Commit `V3.4.2 - NVDB loss-aware ingestion`. No dependency changes, no changes to the General GIS route, QA/correction/comparison/linear referencing algorithms, frozen Hugging Face deployment or rulebook. Local identifier construction is improved in `gp_mapping.py`; original unambiguous demonstration IDs remain unchanged.

## Intake design
- Read and retain driver-decoded source layers separately, including non-line geometries, null/empty geometry, original fields, multipart geometries, Z where supported and nonspatial tables. Preserve the exact original upload bytes via the existing session state; they are downloadable with SHA-256 verification. No source mutation. Decoded representations remain limited by GDAL/driver capabilities; original upload is the lossless reference.
- Inventory records per-layer schema, CRS, original rows, eligible lines, empty/missing geometry, other geometry, Z, multipart rows and read status. Unreadable layers are explicitly reported rather than silently considered valid.
- Explicit confirmation of selected road-network layers on external uploads; line geometry alone is not proof of network semantics. Existing bundled demos automatically select their known road layer. Reject combined layers with differing/missing CRS or incompatible decoded field schemas. Multiple source datasets inside one ZIP are rejected, not silently reduced to one. ZIP extraction is bounded (512 MiB expanded, 10,000 entries) and rejects unsafe paths, symlinks, duplicate paths and encrypted entries; temporary folders are cleaned up. These limits are implementation safeguards, not official NVDB requirements.
- Preserve source geometry and attributes separately from the legacy 2D exploded road-line work view. Source-to-intake crosswalk identifies working row, local object ID, source layer, driver FID, zero-based source row and part number, plus available supplier ID. Driver FIDs and local work IDs are not authoritative NVDB OIDs. Missing/repeated supplier IDs receive unique deterministic local IDs, with original values retained. Post-correction lineage is not yet implemented.
- Source and scope changes revoke local approval, reset technical results, mappings and corrections. External uploads require explicit confirmation of complete road-network coverage before enabling possible-removal detection; partial scopes cannot enable it. Exported QA JSON includes the intake manifest, and generated letters state their selected-road-view scope. These are local prototype results, not full delivery acceptance.

## Format coverage and remaining gates
| Format/requirement | Status |
| --- | --- |
| GeoPackage including multiple layers | Synthetic and existing demo tested |
| Zipped FileGDB | Synthetic multilayer tested with OpenFileGDB |
| DXF | Existing demo regression; original decoded CAD fields retained |
| GeoJSON, zipped Shapefile | Existing GDAL route retained, no new dedicated regression |
| Generic vector GML/XML | Synthetic GML tested; no certified native NVDB XML/XSD parsing; DTD/entity declarations rejected |
| Native DWG | Not supported; export DXF/GeoPackage and retain source |
| Multi-dataset delivery archives | Refused explicitly; upload each dataset separately |
| NVDB road-network vs företeelser semantics | Explicit user scope selection; non-road layers inventoried, not interpreted or validated |
| Official municipal delivery template compatibility | Pending actual official template acquisition and testing |
| Persistent OIDs, LRS object model, temporal feature semantics | Deferred to V4.x |
| Schema-preserving corrected output, end-to-end lineage | Deferred to V3.4.6 and later |

## Technical document register update
Official source: https://www.nvdb.se/sv/dataleverantor/dokumentation/ (portal reviewed 2026-06-17 per site; checked 2026-12-14).
- DOC-06 / TDOK 2021:0028, TDOK 2021:0029: official document center links located; JavaScript barrier prevented verification of current contents/version. Do not treat as acquired or implemented.
- DOC-07 / DPS: official catalogue located; requirement-level verification outstanding.
- DOC-12 / municipal GeoPackage, FileGDB and DWG delivery templates: located; binary archive retrieval failed. GeoPackage link: https://www.nvdb.se/globalassets/upload/styrande-och-vagledande-dokument/leveransmallar/mallar_kommun_qgis_gpkg_ver_2.zip ; FileGDB link: https://www.nvdb.se/globalassets/upload/dokumentation/specifikationer-och-stodjande-dokument/mallar_filgeodatabas_kommun_ver_10.zip .
- No new claim of DPS compliance. Full official requirements are pending acquisition/verification.

## Local verification and live acceptance
Run `python -m pytest -q`. Existing 16 tests plus 14 intake tests (30 total) in local test environment. Python syntax checked. Live Streamlit and deployed GDAL versions require acceptance testing. Streamlit unavailable in local environment.
1. Confirm General GIS still works and switch to NVDB — Sweden.
2. Run bundled GPKG and DXF demonstrations and compare V3.4.0/1 counts and approvals.
3. Upload the separate synthetic `GeometicPulse_NVDB_Intake_Test.gpkg` through the NVDB UI (do not upload to GitHub). Expected inventory: 3 layers, 6 source records (network 2; features 3 including one null; metadata 1). Network selection yields 2 source line records, 3 2D working rows, Z detected and partial scope; no possible-removal detection. It is an intake fixture, NOT an NVDB-compliant example or zero-error QA fixture. Its coordinates/attributes need not match the reference network. The feature layer contains point/polygon/null; metadata is a table. Select network, confirm scope; do not infer acceptance from the inventory.
4. Verify original download SHA-256 and manifest; row crosswalk lists R-1 once and R-2 twice with separate working IDs, common source FID and part indices 0/1. Source OID values remain in original data.
5. Confirm no stale approval/results after changing layer scope, unchecking scope confirmation, changing delivery, or switching profile. Inspect exported QA JSON `intake_scope` and check correspondence states selected-road view scope. Check English/Swedish labels and sidebar.
6. Later test official municipal templates and real deliveries. Large-dataset performance, unsupported formats, native XML conformance, 3D validation, official acceptance and production check-in are not certified.

Status: intake implementation ready for live development acceptance; full NVDB ingestion/specification verification remains open. Next phase after acceptance: V3.4.3 — NVDB Geometry and CRS Engine.
