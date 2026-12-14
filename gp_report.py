"""Outputs: completion-request letter (Swedish), QA report and export package."""
from __future__ import annotations

import io
import json
import tempfile
import zipfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

from gp_i18n import qa_message, translate_note

GROUP_TITLES = {
    "glapp": "Ändpunkter som inte är anslutna till nätet (glapp)",
    "overshoot": "Linjer som fortsätter förbi korsningar (overshoot)",
    "dubblett": "Dubbla eller överlappande linjer",
    "kort_lank": "Länkar kortare än minsta tillåtna länklängd",
    "spik": "Felaktiga brytpunkter (spikar) i geometrin",
    "sjalvkorsning": "Linjer som korsar sig själva",
    "tom_geometri": "Objekt utan geometri",
    "saknat_attribut": "Obligatoriska uppgifter saknas",
    "saknat_attribut_helt": "Obligatoriska uppgifter saknas i hela leveransen",
    "ogiltigt_varde": "Värden som inte är tillåtna enligt dataproduktspecifikationen",
    "korsning_utan_nod": "Korsningar utan gemensam nod",
    "crs": "Koordinatsystem",
}


def _xy(geom) -> str:
    if geom is None or not hasattr(geom, "is_empty") or geom.is_empty:
        return ""
    p = geom if geom.geom_type == "Point" else geom.representative_point()
    return f"N {p.y:,.0f}, E {p.x:,.0f}".replace(",", " ")


def completion_letter(case, errors: gpd.GeoDataFrame, crs_note: str | None, changes: dict,
                      removed: gpd.GeoDataFrame | None = None, reference_name: str = "", *, lang: str = "sv", rulebook=None) -> str:
    if lang == "en":
        return _english_completion(case, errors, crs_note, changes, removed, reference_name, rulebook)
    fel = errors[errors["niva"] == "fel"] if len(errors) else errors
    varn = errors[errors["niva"] == "varning"] if len(errors) else errors
    today = date.today().isoformat()
    lines = [
        f"Ärende: {case.arende_id} – Leveranskontroll av vägdata",
        f"Datum: {today}",
        f"Till: {case.leverantor or 'Dataleverantör'}",
        "",
        "Hej,",
        "",
        f"Tack för er leverans \"{case.filnamn}\". Vi har gjort en leveranskontroll enligt tillämpade "
        f"kontrollregler i GeometicPulse och mot referensnätet från NVDB ({reference_name}). Detta är ett granskningsunderlag, inte ett besked från Trafikverket.",
        "",
    ]
    if len(fel) == 0 and not crs_note:
        lines += [
            "Inga blockerande fel har identifierats enligt prototypens kontrollregler. Underlaget kan granskas inför eventuell registrering.",
            "",
        ]
    else:
        lines += ["Innan leveransen kan registreras behöver följande rättas eller kompletteras:", ""]
        n = 1
        if crs_note:
            lines += [f"{n}. {GROUP_TITLES['crs']}", f"   - {crs_note}", ""]
            n += 1
        for check, grp in fel.groupby("kontroll", sort=False):
            lines.append(f"{n}. {GROUP_TITLES.get(check, check)} ({len(grp)} st)")
            for _, r in grp.iterrows():
                where = _xy(r.geometry)
                lines.append(f"   - Objekt {r['objekt']}: {r['meddelande']}" + (f" [{where}]" if where else ""))
            lines.append("")
            n += 1
    if len(varn):
        lines += ["Följande noteringar kräver inte nödvändigtvis åtgärd, men vi ber er bekräfta dem:", ""]
        for check, grp in varn.groupby("kontroll", sort=False):
            lines.append(f"- {GROUP_TITLES.get(check, check)} ({len(grp)} st)")
            for _, r in grp.head(15).iterrows():
                where = _xy(r.geometry)
                lines.append(f"   - Objekt {r['objekt']}: {r['meddelande']}" + (f" [{where}]" if where else ""))
            if len(grp) > 15:
                lines.append(f"   - … ytterligare {len(grp) - 15} objekt, se bifogad felfil")
        lines.append("")
    if removed is not None and len(removed):
        lines += ["Vägar som finns i NVDB men saknas i leveransen – bekräfta att de har tagits bort:", ""]
        for _, r in removed.iterrows():
            name = r.get("gatunamn") or "namnlös länk"
            lines.append(f"   - {name} (referenslänk {r['ELEMENT_ID']}, {r['m0']:.3f}–{r['m1']:.3f}) [{_xy(r.geometry)}]")
        lines.append("")
    lines += [
        "Sammanfattning av förändringar i leveransen jämfört med NVDB:",
        f"   - Nya vägar: {changes.get('ny', 0)}",
        f"   - Ändrad geometri: {changes.get('andrad_geometri', 0)}",
        f"   - Ändrade egenskaper: {changes.get('andrade_egenskaper', 0)}",
        f"   - Möjligt borttagna: {changes.get('mojligt_borttagen', 0)}",
        "",
        "Felen finns även som GeoPackage (lager \"fel\") så att ni kan se dem i ert GIS-program.",
        (f"Skicka en kompletterad leverans och ange ärendenummer {case.arende_id}." if len(fel) or crs_note else f"Ange ärendenummer {case.arende_id} vid eventuell återkoppling."),
        "",
        "Med vänlig hälsning",
        case.handlaggare or "Handläggare",
    ]
    return "\n".join(lines)


def qa_json(case, errors, changes, crs_info, mapping) -> str:
    payload = {
        "arende": case.arende_id, "fil": case.filnamn, "leverantor": case.leverantor,
        "data_kontrollerat": case.data_kontrollerat,
        "validation_completed": case.validation_completed,
        "ready_for_registration": case.ready_for_registration,
        "local_officer_approved": case.data_kontrollerat,
        "approval_scope": "local_prototype_only",
        "intake_scope": getattr(case, "intake_manifest", {}),
        "koordinatsystem": crs_info, "attributmappning": mapping,
        "sammanfattning": {k: int((errors["niva"] == k).sum()) if len(errors) else 0 for k in ("fel", "varning", "info")},
        "forandringar": changes,
        "fel": [] if not len(errors) else [
            {k: (v if k != "geometry" else (None if v is None else v.wkt)) for k, v in r.items()}
            for r in errors.to_dict("records")
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)


def export_package(case, std, errors, cmp, letter: str, qa_text: str) -> bytes:
    """Zip: resultat.gpkg (several layers) + registreringsforslag.csv + letter + JSON."""
    with tempfile.TemporaryDirectory(prefix="gp_out_") as folder:
        tmp = Path(folder)
        gpkg = tmp / f"{case.arende_id}_resultat.gpkg"
        keep = [c for c in std.columns if not c.endswith("__raw")]
        std[keep].to_file(gpkg, layer="leverans_harmoniserad", driver="GPKG")
        if len(errors):
            e = errors[errors.geometry.notna()]
            if len(e):
                e.to_file(gpkg, layer="fel", driver="GPKG")
        if cmp is not None:
            if len(cmp.features):
                cmp.features.to_file(gpkg, layer="forandringar", driver="GPKG")
            if len(cmp.removed):
                cmp.removed.to_file(gpkg, layer="mojligt_borttagna", driver="GPKG")
            if len(cmp.segments):
                seg = cmp.segments.drop(columns=[c for c in ("piece_id",) if c in cmp.segments.columns])
                seg.to_file(gpkg, layer="linjar_referering", driver="GPKG")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(gpkg, gpkg.name)
            if cmp is not None and len(cmp.registration):
                z.writestr(f"{case.arende_id}_registreringsforslag.csv",
                           cmp.registration.to_csv(index=False, sep=";").encode("utf-8-sig"))
            z.writestr(f"{case.arende_id}_komplettering.txt", letter.encode("utf-8"))
            z.writestr(f"{case.arende_id}_kontrollrapport.json", qa_text.encode("utf-8"))
        return buf.getvalue()


METHOD_TEXT = {"automatisk": "rättat automatiskt", "från NVDB": "hämtat från NVDB", "antagande": "antagande",
               "manuell": "angivet av handläggare", "kräver manuell åtgärd": "kunde inte rättas automatiskt"}


def correction_notice(case, log: gpd.GeoDataFrame, remaining: gpd.GeoDataFrame, crs_fix: str | None,
                      reference_name: str = "", *, lang: str = "sv", rulebook=None, crs_open: str | None = None) -> str:
    """Draft letter describing corrections; no production NVDB actions are implied."""
    if lang == "en":
        return _english_correction(case, log, remaining, crs_fix, reference_name, rulebook, crs_open)
    rem_fel = remaining[remaining["niva"] == "fel"] if len(remaining) else remaining
    lines = [
        f"Ärende: {case.arende_id} – Rättningar i leverans av vägdata",
        f"Datum: {date.today().isoformat()}",
        f"Till: {case.leverantor or 'Dataleverantör'}",
        "",
        "Hej,",
        "",
        f"Vi har kontrollerat er leverans \"{case.filnamn}\" enligt prototypens kontrollregler och mot "
        f"vägnätet i NVDB ({reference_name}). För att leveransen ska kunna registreras har vi gjort "
        "följande rättningar. Vi ber er föra in samma ändringar i ert källdata, så att nästa leverans "
        "blir rätt från början.",
        "",
    ]
    n = 1
    if crs_fix:
        lines += [f"{n}. Koordinatsystem", f"   - {crs_fix}", ""]
        n += 1
    if len(log):
        for action, grp in log.groupby("atgard", sort=False):
            lines.append(f"{n}. {action[0].upper() + action[1:]} ({len(grp)} st)")
            for _, r in grp.head(25).iterrows():
                where = _xy(r.geometry)
                change = f" ({r['fore']} → {r['efter']})" if r["fore"] or r["efter"] else ""
                lines.append(f"   - Objekt {r['objekt']}: {r['beskrivning']}{change}, "
                             f"{METHOD_TEXT.get(r['metod'], r['metod'])}" + (f" [{where}]" if where else ""))
            if len(grp) > 25:
                lines.append(f"   - … ytterligare {len(grp) - 25} objekt, se bifogad rättningslogg")
            lines.append("")
            n += 1
    if len(rem_fel) or crs_open:
        lines += ["Följande kunde inte rättas och behöver kompletteras eller granskas:", ""]
        if crs_open:
            lines.append(f"   - Koordinatsystem: {crs_open}")
        for _, r in rem_fel.iterrows():
            where = _xy(r.geometry)
            lines.append(f"   - Objekt {r['objekt']}: {r['meddelande']}" + (f" [{where}]" if where else ""))
        lines.append("")
    else:
        lines += ["Efter rättningarna har leveransen inga kvarstående blockerande fel enligt prototypens regler. Underlaget kan granskas inför eventuell registrering.", ""]
    rem_warn = remaining[remaining["niva"] == "varning"] if len(remaining) else remaining
    if len(rem_warn):
        lines += [f"{len(rem_warn)} varningar kvarstår och ska granskas:", ""]
        for _, r in rem_warn.head(25).iterrows():
            lines.append(f"   - Objekt {r['objekt']}: {r['meddelande']}")
        if len(rem_warn) > 25:
            lines.append(f"   - … ytterligare {len(rem_warn) - 25} varningar, se kontrollrapporten.")
        lines.append("")
    lines += [
        "Detta är ett granskningsunderlag; ingen incheckning i NVDB har utförts.",
        "Rättningsloggen bifogas som CSV och GeoPackage (lager \"rattningslogg\").",
        f"Hör gärna av er om något inte stämmer och ange ärendenummer {case.arende_id}.",
        "",
        "Med vänlig hälsning",
        case.handlaggare or "Handläggare",
    ]
    return "\n".join(lines)


def corrected_package(case, fixed: gpd.GeoDataFrame, log: gpd.GeoDataFrame, cmp, notice: str,
                      qa_text: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix="gp_fix_") as folder:
        tmp = Path(folder)
        gpkg = tmp / f"{case.arende_id}_rattad_leverans.gpkg"
        keep = [c for c in fixed.columns if not c.endswith("__raw")]
        fixed[keep].to_file(gpkg, layer="leverans_rattad", driver="GPKG")
        lg = log[log.geometry.notna()] if len(log) else log
        if len(lg):
            lg.to_file(gpkg, layer="rattningslogg", driver="GPKG")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(gpkg, gpkg.name)
            z.writestr(f"{case.arende_id}_rattningslogg.csv",
                       log.drop(columns="geometry").to_csv(index=False, sep=";").encode("utf-8-sig"))
            if cmp is not None and len(cmp.registration):
                z.writestr(f"{case.arende_id}_registreringsforslag.csv",
                           cmp.registration.to_csv(index=False, sep=";").encode("utf-8-sig"))
            z.writestr(f"{case.arende_id}_meddelande_till_leverantor.txt", notice.encode("utf-8"))
            z.writestr(f"{case.arende_id}_kontrollrapport.json", qa_text.encode("utf-8"))
        return buf.getvalue()


# English supplier drafts use the same structured records as the Swedish
# reports. Canonical field names, values, object IDs and measurements are kept.
def _english_header(case, subject, reference_name):
    return [f"Case: {case.arende_id} – {subject}", f"Date: {date.today().isoformat()}",
            f"To: {case.leverantor or 'Data supplier'}", "", "Hello,", "",
            f'We have reviewed your delivery "{case.filnamn}" using the GeometicPulse prototype rules and NVDB reference network ({reference_name}).',
            "This is a draft for review; no production NVDB check-in has been performed.", ""]


def _english_issues(lines, errors, level, title, rulebook, limit=None):
    subset = errors[errors["niva"] == level] if len(errors) else errors
    if not len(subset):
        return
    lines.extend([f"{title} ({len(subset)}):", ""])
    for _, row in (subset if limit is None else subset.head(limit)).iterrows():
        where = _xy(row.geometry)
        lines.append(f"   - Feature {row['objekt']}: {qa_message(row['message'], 'en', rulebook)}" + (f" [{where}]" if where else ""))
    if limit is not None and len(subset) > limit:
        lines.append(f"   - … {len(subset) - limit} further findings; see the attached QA report.")
    lines.append("")


def _english_completion(case, errors, crs_note, changes, removed, reference_name, rulebook):
    lines = _english_header(case, "Road-data delivery check", reference_name)
    n_err = int((errors["niva"] == "fel").sum()) if len(errors) else 0
    if crs_note:
        lines += [f"Coordinate reference system: {crs_note}", ""]
    if n_err == 0 and not crs_note:
        lines += ["No blocking errors identified under the prototype rules. The proposal is ready for officer review.", ""]
    _english_issues(lines, errors, "fel", "Blocking errors requiring correction or completion", rulebook)
    _english_issues(lines, errors, "varning", "Warnings requiring review", rulebook, 25)
    if removed is not None and len(removed):
        lines += ["Possible removals – confirm these with the supplier:", ""]
        for _, row in removed.iterrows():
            lines.append(f"   - {row.get('gatunamn') or 'Unnamed link'} (reference link {row['ELEMENT_ID']}, {row['m0']:.3f}–{row['m1']:.3f}) [{_xy(row.geometry)}]")
        lines.append("")
    lines += ["Changes compared with the reference network:",
              f"   - New roads: {changes.get('ny', 0)}", f"   - Changed geometry: {changes.get('andrad_geometri', 0)}",
              f"   - Changed attributes: {changes.get('andrade_egenskaper', 0)}", f"   - Possible removals: {changes.get('mojligt_borttagen', 0)}", "",
              "See the attached QA report and GeoPackage for details.",
              (f"Please supply the required corrections, quoting case {case.arende_id}." if n_err or crs_note else f"Please quote case {case.arende_id} in any response."),
              "", "Kind regards,", case.handlaggare or "Case officer"]
    return "\n".join(lines)


def _english_correction(case, log, remaining, crs_fix, reference_name, rulebook, crs_open):
    lines = _english_header(case, "Road-data correction notice", reference_name)
    lines += ["Please review the following corrections and apply confirmed changes to your source data.", ""]
    if crs_fix:
        lines += [f"Coordinate reference system: {translate_note(crs_fix, 'en', rulebook)}", ""]
    for action, grp in (log.groupby("atgard", sort=False) if len(log) else []):
        lines.append(f"{translate_note(action, 'en', rulebook)} ({len(grp)}):")
        for _, row in grp.head(25).iterrows():
            where = _xy(row.geometry)
            change = f" ({row['fore']} → {row['efter']})" if row['fore'] or row['efter'] else ""
            lines.append(f"   - Feature {row['objekt']}: {translate_note(row['beskrivning'], 'en', rulebook)}{change}; {translate_note(row['metod'], 'en', rulebook)}" + (f" [{where}]" if where else ""))
        if len(grp) > 25:
            lines.append(f"   - … {len(grp) - 25} further entries; see the full correction log.")
        lines.append("")
    if crs_open:
        lines += [f"Unresolved coordinate reference system: {crs_open}", ""]
    if not crs_open and (not len(remaining) or not (remaining["niva"] == "fel").any()):
        lines += ["No blocking errors remain under the prototype rules. The proposal is ready for officer review.", ""]
    _english_issues(lines, remaining, "fel", "Remaining blocking errors", rulebook)
    _english_issues(lines, remaining, "varning", "Remaining warnings requiring review", rulebook, 25)
    lines += ["See the full correction log and QA report for details.",
              f"Please quote case {case.arende_id} in any response.", "", "Kind regards,", case.handlaggare or "Case officer"]
    return "\n".join(lines)
