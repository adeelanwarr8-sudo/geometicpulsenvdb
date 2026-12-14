"""UI strings in Swedish (default) and English."""

S = {
    "app_sub": ("Geospatial datakvalitet och validering", "Geospatial Data Quality & Validation"),
    "brand_sub": ("Geospatial plattform", "Geospatial Platform"),
    "country_head": ("Land", "Country"),
    "country_help": ("Välj landet som datamängden gäller. Sverige är fullt utvecklat; övriga länder är förhandsvisningar.",
                     "Choose the country the dataset belongs to. Sweden is fully developed; the other countries are previews."),
    "ref_source": ("Referensdata", "Reference data"),
    "mock_badge": ("Förhandsvisning – exempelresultat", "Preview – example results"),
    "mock_intro": ("Stödet för {db} är under utveckling. Resultaten nedan är exempel som visar hur kontrollen "
                   "kommer att se ut – de bygger inte på verkliga data. Välj Sverige för att köra en riktig kontroll.",
                   "Support for {db} is under development. The results below are examples showing what the check "
                   "will look like – they are not based on real data. Choose Sweden to run a real check."),
    "mock_example": ("Exempel", "Example"),
    "mock_map_note": ("Exempelpunkter och -linjer kring {city} – inte verkliga fel.",
                      "Example points and lines around {city} – not real errors."),
    "mock_findings": ("Exempel på kontrollresultat", "Example check results"),
    "mock_roadmap": ("Återstår för den här profilen", "Still to do for this profile"),
    "mock_switch": ("Fullt stöd finns i dag för Sverige.", "Full support is currently available for Sweden."),
    "lang": ("Språk", "Language"),
    "ref_head": ("Demoreferensdata", "Demo reference data"),
    "ref_demo": ("Demodata", "Demo data"),
    "ref_upload": ("Ladda upp data", "Upload the data"),
    "ref_upload_help": ("Beställ ett eget kartuttag på Lastkajen (minst Vägtrafiknät) och ladda upp .gpkg-filen.",
                        "Order a map extract from Lastkajen (at least Vägtrafiknät) and upload the .gpkg file."),
    "ref_info": ("{n} länkdelar, {k} km väg", "{n} link pieces, {k} km of road"),
    "case_head": ("Ärende", "Case"),
    "supplier": ("Dataleverantör", "Data supplier"),
    "supplier_ph": ("t.ex. Botkyrka kommun", "e.g. Botkyrka kommun"),
    "officer": ("Handläggare", "Case officer"),
    "officer_ph": ("t.ex. handläggarens namn", "e.g. case officer's name"),
    "full_cov": ("Datamängden är heltäckande för området", "Dataset covers the whole area"),
    "full_cov_help": ("Om ja: vägar i NVDB som saknas i datamängden markeras som möjligt borttagna.",
                      "If yes: roads in NVDB missing from the dataset are flagged as possibly removed."),
    "upload": ("Ladda upp datamängd", "Upload dataset"),
    "upload_help": ("GeoPackage, zippad filgeodatabas (.gdb), GML/XML, DXF, GeoJSON eller zippad Shape.",
                    "GeoPackage, zipped file geodatabase (.gdb), GML/XML, DXF, GeoJSON or zipped Shapefile."),
    "demo_gpkg": ("Prova exempeldata (GeoPackage)", "Try sample dataset (GeoPackage)"),
    "demo_dxf": ("Prova exempeldata (DXF)", "Try sample dataset (DXF)"),
    "start_hint": ("Ladda upp en datamängd eller prova exempeldata för att starta ett ärende.",
                   "Upload a dataset or try the sample dataset to start a case."),
    "tabs": (["1 · Datamängd", "2 · Koordinatsystem", "3 · Attribut", "4 · Kontroll", "5 · Rätta",
              "6 · Förändringar", "7 · Registrering & besked"],
             ["1 · Dataset", "2 · Coordinate system", "3 · Attributes", "4 · Checks", "5 · Fix",
              "6 · Changes", "7 · Registration & message"]),
    "fix_intro": ("Rätta felen och ta fram en registreringsklar datamängd. Varje ändring loggas och ska meddelas "
                  "leverantören så att källdatat också rättas. Själva registreringen i NVDB görs i Trafikverkets "
                  "system (utcheckning/incheckning) – GeometicPulse tar fram underlaget.",
                  "Fix the errors and produce a registration-ready dataset. Every change is logged and should be "
                  "sent to the supplier so the source data is corrected too. Registration in NVDB itself happens in "
                  "Trafikverket's systems (check-out/check-in) – GeometicPulse prepares the package."),
    "fix_auto": ("Automatiska rättningar", "Automatic fixes"),
    "fix_crs": ("Sätt koordinatsystem {name} (EPSG:{epsg}) och transformera till SWEREF 99 TM",
                "Assign {name} (EPSG:{epsg}) and transform to SWEREF 99 TM"),
    "fix_clean": ("Ta bort dubbla brytpunkter och spikar", "Remove duplicate vertices and spikes"),
    "fix_dup": ("Ta bort dubbletter (identiska linjer – den mest kompletta behålls)",
                "Remove duplicates (identical lines – the most complete is kept)"),
    "fix_over": ("Kapa overshoots i korsningen", "Trim overshoots at the junction"),
    "fix_gap": ("Anslut glapp till närmaste linje", "Connect gaps to the nearest line"),
    "fix_short": ("Ta bort länkar kortare än minsta länklängd", "Remove links shorter than the minimum length"),
    "fix_node": ("Skapa nod i korsningar utan nod (endast om korsningen är i plan – inte bro/tunnel)",
                 "Create nodes at crossings without node (only if at-grade – not bridge/tunnel)"),
    "fix_nvdb": ("Fyll saknade/ogiltiga värden från NVDB där geometrin är befintlig",
                 "Fill missing/invalid values from NVDB where the geometry already exists"),
    "fix_inherit": ("Ärv väghållare och slitlager från ansluten väg för nya vägar (antagande)",
                    "Inherit road owner and surface from the connected road for new roads (assumption)"),
    "fix_manual": ("Manuella värden", "Manual values"),
    "fix_manual_help": ("Fel som kräver uppgift från leverantören eller handläggaren. Skriv in värdet i kolumnen "
                        "'Nytt värde (redigera)' och klicka Tillämpa rättningar för att spara.",
                        "Errors that need information from the supplier or case officer. Enter the value in "
                        "'New value (edit)' and click Apply fixes to save."),
    "fix_allowed": ("Tillåtna värden", "Allowed values"),
    "fix_apply": ("Tillämpa rättningar", "Apply fixes"),
    "fix_reset": ("Återställ till originaldatamängden", "Reset to the original dataset"),
    "fix_before": ("Före", "Before"), "fix_after": ("Efter", "After"),
    "fix_log": ("Rättningslogg", "Correction log"),
    "fix_none_yet": ("Välj rättningar och klicka Tillämpa.", "Choose fixes and click Apply."),
    "fix_remaining": ("Kvarstående efter rättning", "Remaining after fixes"),
    "fix_all_clear": ("Inga fel kvar – datamängden är registreringsklar.", "No errors left – the dataset is ready for registration."),
    "fix_download": ("Ladda ner rättad datamängd (.zip)", "Download corrected dataset (.zip)"),
    "fix_download_help": ("GeoPackage i SWEREF 99 TM (lager leverans_rattad och rattningslogg), rättningslogg (CSV), "
                          "registreringsförslag (CSV), meddelande till leverantören och kontrollrapport (JSON).",
                          "GeoPackage in SWEREF 99 TM (layers leverans_rattad and rattningslogg), correction log (CSV), "
                          "registration proposal (CSV), message to the supplier and check report (JSON)."),
    "fix_active": ("Visar rättad datamängd", "Showing corrected dataset"),
    "fix_map_note": ("Grön punkt = rättat automatiskt · blå = från NVDB · lila = manuellt/antagande",
                     "Green = fixed automatically · blue = from NVDB · purple = manual/assumption"),
    "letter_fix_head": ("Meddelande om rättningar", "Notice of corrections"),
    "layers": ("Lager med linjer", "Line layers"),
    "features": ("objekt", "features"),
    "format": ("Format", "Format"),
    "declared_crs": ("Angivet koordinatsystem", "Declared CRS"),
    "none": ("saknas", "missing"),
    "has_z": ("Höjd (Z)", "Height (Z)"),
    "yes": ("ja", "yes"), "no": ("nej", "no"),
    "crs_missing": ("Filen saknar koordinatsystem. GeometicPulse har testat {n} svenska system och valt det där datamängden "
                    "hamnar på vägnätet.",
                    "The file has no coordinate system. GeometicPulse tested {n} Swedish systems and picked the one where "
                    "the dataset lands on the road network."),
    "crs_suspect": ("Angivet koordinatsystem verkar fel – datamängden hamnar på vägnätet först i {best}.",
                    "Declared CRS looks wrong – the dataset only lands on the network in {best}."),
    "crs_ok": ("Angivet koordinatsystem stämmer med referensnätet.", "Declared CRS matches the reference network."),
    "crs_nooverlap": ("Datamängden överlappar inte referensnätet. Kontrollera att rätt referensområde är valt.",
                      "The dataset does not overlap the reference network. Check that the right reference area is selected."),
    "crs_choose": ("Koordinatsystem att använda", "Coordinate system to use"),
    "crs_table": ("Test av kandidater (andel brytpunkter inom 5 m från vägnätet)",
                  "Candidate test (share of vertices within 5 m of the road network)"),
    "map_head": ("Karta", "Map"),
    "map_ref": ("NVDB-referens", "NVDB reference"),
    "map_del": ("Datamängd", "Dataset"),
    "map_note": ("Grått = NVDB-referens, blått = datamängd.", "Grey = NVDB reference, blue = dataset."),
    "map_cmp_note": ("Grön = ny väg · orange = ändrad geometri · lila = ändrade egenskaper · röd streckad = möjligt borttagen · grå = oförändrad",
                     "Green = new road · orange = changed geometry · purple = changed attributes · red dashed = possibly removed · grey = unchanged"),
    "map_qa_note": ("Röd = fel · orange = varning. Klicka på en punkt för beskrivning.",
                    "Red = error · orange = warning. Click a point for details."),
    "map_detail": ("Karta (visas inom datamängdens område)", "Map (shown within the dataset area)"),
    "map_toggle": ("Visa karta", "Show map"),
    "attr_intro": ("Leverantörens kolumner har matchats mot målschemat. Kontrollera och ändra vid behov.",
                   "Supplier columns have been matched to the target schema. Check and adjust if needed."),
    "attr_target": ("Målattribut", "Target attribute"),
    "attr_source": ("Kolumn i datamängden", "Column in dataset"),
    "attr_none": ("— ingen —", "— none —"),
    "attr_conf": ("säkerhet", "confidence"),
    "attr_info_speed": ("Hastighet används bara för jämförelse – den registreras från trafikföreskrifter (RDT/STFS).",
                        "Speed is used for comparison only – it is registered from traffic regulations (RDT/STFS)."),
    "attr_unmapped": ("Värden som inte kunde översättas till tillåtna värden", "Values that could not be translated to allowed values"),
    "attr_unmapped_help": ("Välj ett tillåtet värde för att översätta, eller låt stå – då rapporteras det som fel.",
                           "Pick an allowed value to translate, or leave it – then it is reported as an error."),
    "attr_keep": ("(rapportera som fel)", "(report as error)"),
    "profile_head": ("Leverantörsprofil", "Supplier profile"),
    "profile_save": ("Spara profil (JSON)", "Save profile (JSON)"),
    "profile_load": ("Ladda profil", "Load profile"),
    "profile_help": ("Nästa datamängd från samma leverantör mappas automatiskt.",
                     "The next dataset from the same supplier is mapped automatically."),
    "preview": ("Förhandsvisning av harmoniserade data", "Preview of harmonised data"),
    "qa_errors": ("Fel", "Errors"), "qa_warn": ("Varningar", "Warnings"), "qa_info": ("Info", "Info"),
    "qa_none": ("Inga fel hittades.", "No errors found."),
    "qa_filter": ("Visa nivå", "Show level"),
    "qa_rules": ("Kontrollerna och gränsvärdena styrs av regelboken (regelbok.yaml).",
                 "Checks and thresholds are driven by the rulebook (regelbok.yaml)."),
    "chg_new": ("Nya vägar", "New roads"), "chg_geom": ("Ändrad geometri", "Changed geometry"),
    "chg_attr": ("Ändrade egenskaper", "Changed attributes"), "chg_removed": ("Möjligt borttagna", "Possibly removed"),
    "chg_same": ("Oförändrade", "Unchanged"),
    "chg_table": ("Objekt som skiljer sig från NVDB", "Features that differ from NVDB"),
    "chg_removed_table": ("Länkdelar i NVDB som saknas i datamängden", "NVDB link pieces missing from the dataset"),
    "reg_intro": ("Så här skulle datamängden registreras: varje uppgift uttryckt som NVDB-företeelse på en referenslänk "
                  "(ELEMENT_ID + start/slut-mått 0–1 + riktning).",
                  "How the dataset would be registered: each value expressed as an NVDB feature on a reference link "
                  "(ELEMENT_ID + start/end measure 0–1 + direction)."),
    "reg_hide_same": ("Dölj oförändrade rader", "Hide unchanged rows"),
    "letter_head": ("Begäran om komplettering", "Completion request"),
    "letter_ok_head": ("Besked till leverantören", "Message to the supplier"),
    "letter_help": ("Texten är genererad från kontrollresultatet och kan redigeras innan den skickas.",
                    "Generated from the check results; edit before sending."),
    "dl_letter": ("Ladda ner brev (.txt)", "Download letter (.txt)"),
    "dl_package": ("Ladda ner ärendepaket (.zip)", "Download case package (.zip)"),
    "dl_package_help": ("GeoPackage med lagren leverans_harmoniserad, fel, forandringar, mojligt_borttagna och "
                        "linjar_referering + registreringsförslag (CSV), brev och kontrollrapport (JSON).",
                        "GeoPackage with layers leverans_harmoniserad, fel, forandringar, mojligt_borttagna and "
                        "linjar_referering + registration proposal (CSV), letter and check report (JSON)."),
    "approve": ("Godkänn lokalt", "Approve locally"),
    "warning_one": ("1 varning", "1 warning"),
    "warning_count": ("{n} varningar", "{n} warnings"),
    "validation_status": ("Automatisk kontroll", "Automated validation"),
    "validation_done": ("Genomförd", "Completed"),
    "readiness_status": ("Registreringsberedskap", "Registration readiness"),
    "ready_yes": ("Klar", "Ready"),
    "ready_no": ("Ej klar", "Not ready"),
    "officer_status": ("Lokalt godkännande", "Local officer approval"),
    "approval_yes": ("Godkänd", "Approved"),
    "approval_no": ("Inväntar beslut", "Pending"),
    "local_status_note": ("Status gäller endast prototypen. Ingen registrering eller incheckning i NVDB utförs.", "Statuses apply only to this prototype. No registration or check-in to NVDB is performed."),
    "approve_blocked": ("Kan inte markeras som kontrollerad: {n} fel kvarstår.", "Cannot be marked as checked: {n} errors remain."),
    "approved": ("Datamängden är lokalt godkänd. Ingen incheckning har utförts.",
                 "The dataset is locally approved. No check-in has been performed."),
    "status_head": ("Ärendestatus", "Case status"),
    "checked_flag": ("dataKontrollerat", "dataKontrollerat"),
    "compl_flag": ("Komplettering begärd", "Completion requested"),
    "about": ("Om GeometicPulse", "About GeometicPulse"),
    "about_text": (
        "GeometicPulse är ett generellt verktyg för att kontrollera och rätta vägdata mot ett lands "
        "nationella vägdata. Varje land har en egen profil med datamodell, koordinatsystem och regler.\n\n"
        "**Sverige** är fullt utvecklat: här används NVDB-data från Trafikverket (öppna data via Lastkajen, CC0) "
        "och Trafikverkets standarder – NVDB:s informationsmodell och dataproduktspecifikationer. "
        "Övriga länder visas som förhandsvisningar.\n\n"
        "Geometri och koordinater hanteras helt deterministiskt.",
        "GeometicPulse is a general tool for checking and correcting road datasets against a country's "
        "national road data. Each country has its own profile with data model, coordinate systems and rules.\n\n"
        "**Sweden** is fully developed: it uses NVDB data from Trafikverket (open data via Lastkajen, CC0) and "
        "Trafikverket's standards – the NVDB information model and data product specifications. "
        "The other countries are shown as previews.\n\n"
        "Geometry and coordinates are handled fully deterministically."),
    "country_basis": ("Data och standarder: NVDB (Trafikverket)", "Data and standards: NVDB (Trafikverket)"),
    "read_error": ("Kunde inte läsa datamängden", "Could not read the dataset"),
    "notes": ("Noteringar vid inläsning", "Notes on reading"),
}

LEVEL_SV_EN = {"fel": ("Fel", "Error"), "varning": ("Varning", "Warning"), "info": ("Info", "Info")}
STATUS_LABEL = {
    "befintlig": ("Befintlig geometri", "Existing geometry"), "andrad_geometri": ("Ändrad geometri", "Changed geometry"),
    "ny": ("Ny väg", "New road"),
}


def t(key: str, lang: str = "sv", **kw):
    sv, en = S[key]
    val = sv if lang == "sv" else en
    return val.format(**kw) if kw and isinstance(val, str) else val

# UI-only translations. Canonical NVDB field names, supplier values and exports
# are deliberately not rewritten.
import re as _re


def translate_log(text, lang):
    if lang == "sv":
        return text.replace("Leveranskontroll", "Kontroll").replace("Leverans mottagen", "Datamängd mottagen")
    exact = {
        "Automatisk kontroll genomförd – inga blockerande fel": "Automated validation completed – no blocking errors",
        "Lokalt godkännande återkallat – ny granskning krävs": "Local approval revoked – renewed review required",
        "Leveranskontroll utan anmärkning – dataKontrollerat = sant": "Delivery check: no blocking errors; dataKontrollerat = true",
        "Markerad som kontrollerad av handläggare": "Marked as checked by the case officer",
        "Rättningar återställda": "Corrections reset",
    }
    if text in exact:
        return exact[text]
    for pattern, replacement in [
        (r"^Leverans mottagen: (.*)$", r"Dataset received: \1"),
        (r"^Leveranskontroll: (\d+) fel som kräver komplettering$", r"Delivery check: \1 blocking errors requiring completion"),
        (r"^Rättningar tillämpade: (\d+) ändringar, (\d+) fel kvar$", r"Corrections applied: \1 log entries, \2 errors remaining"),
    ]:
        if _re.fullmatch(pattern, text):
            return _re.sub(pattern, replacement, text)
    return text


def qa_message(text, lang, rulebook=None):
    if lang == "sv":
        return text
    text = str(text)
    for sv, en in [
        ("(manuellt angivet)", "(entered manually)"),
        ("Obligatoriskt attribut saknas:", "Mandatory attribute missing:"),
        ("Ogiltigt värde för", "Invalid value for"),
        ("Obligatoriskt attribut", "Mandatory attribute"),
        ("saknas helt i leveransen", "is missing from the whole delivery"),
        ("objekt berörs", "features affected"),
    ]:
        text = text.replace(sv, en)
    if rulebook:
        # Only translate the attribute label in the message prefix, not values
        # supplied by the user after a colon or inside quotes.
        prefix, sep, suffix = text.partition(": '")
        for cfg in rulebook.get("attributes", {}).values():
            prefix = prefix.replace(cfg["label_sv"], cfg["label_en"])
        text = prefix + sep + suffix
    return text


_NOTE_EXACT = {
    "spik borttagen": "Spike removed", "dubbla brytpunkter": "Duplicate vertices removed",
    "dubblett borttagen": "Duplicate removed", "kort länk borttagen": "Short link removed",
    "värde från NVDB": "Value from NVDB", "värde från ansluten väg": "Value from connected road",
    "manuellt värde": "Manual value", "overshoot kapad": "Overshoot trimmed",
    "glapp ej rättat": "Gap not corrected", "glapp anslutet": "Gap connected", "nod skapad": "Node created",
    "koordinatsystem satt": "CRS assigned", "automatisk": "Automatic", "från NVDB": "From NVDB",
    "antagande": "Assumption", "manuell": "Manual", "kräver manuell åtgärd": "Requires manual action",
    "skapa ny referenslänk": "Create reference link", "ny företeelse": "New feature",
    "justera geometri": "Adjust geometry", "oförändrad": "Unchanged", "ändra värde": "Change value",
    "avsluta länkdel (sätt till-datum)": "End link section (set end date)",
    "ingen anslutning till befintligt nät": "No connection to existing network",
    "kontrollera kurvrätning/ombyggnad – ev. ny länkdel": "Review realignment/reconstruction – possible new link section",
    "bekräfta med leverantören att vägen har tagits bort": "Confirm removal with the supplier",
    "Automatisk anslutning skulle ge felaktig geometri – kräver manuell rättning": "Automatic connection would create invalid geometry – manual correction required",
}


def translate_note(text, lang, rulebook=None):
    if lang == "sv" or not isinstance(text, str):
        return text
    if text in _NOTE_EXACT:
        return _NOTE_EXACT[text]
    if text.startswith(("start ansluter till ", "slut ansluter till ")):
        return "; ".join(_re.sub(r"^(start|slut) ansluter till (.*) vid (.*)$", lambda m: ("Start" if m[1] == "start" else "End") + " connects to " + m[2] + " at " + m[3], part) for part in text.split("; "))
    if text == "DXF saknar attribut – nättyp hämtas från CAD-lagrens namn (t.ex. VAG_BIL, VAG_GC).":
        return "DXF lacks attributes – network type is inferred from CAD layer names (e.g. VAG_BIL, VAG_GC)."
    patterns = [
        (r"^Lager '(.*)' kunde inte läsas: (.*)$", r"Layer '\1' could not be read: \2"),
        (r"^Lager '(.*)': (\d+) objekt som inte är linjer ignorerades \(punkter/ytor/text\)\.$", r"Layer '\1': \2 non-line features ignored (points/areas/text)."),
        (r"^(\d+) felaktig\(a\) brytpunkt\(er\) borttagna$", r"\1 invalid vertices removed"),
        (r"^(\d+) brytpunkter närmare än (.*) m borttagna$", r"\1 vertices closer than \2 m removed"),
        (r"^Identisk med (.*) – den mest kompletta behölls$", r"Identical to \1 – the most complete feature was retained"),
        (r"^Länken var (.*)$", r"Link length was \1"),
        (r"^Linjen kapad i korsningen \((.*) m borttaget\)$", r"Line trimmed at junction (\1 m removed)"),
        (r"^Ändpunkten förlängd (.*) m och ansluten till (.*)$", r"Endpoint extended \1 m and connected to \2"),
        (r"^Korsning med (.*) delad till gemensam nod$", r"Crossing with \1 split at a shared node"),
        (r"^Koordinatsystem satt till (.*) och transformerat till (.*)$", r"CRS assigned to \1 and transformed to \2"),
    ]
    for pattern, replacement in patterns:
        if _re.fullmatch(pattern, text):
            return _re.sub(pattern, replacement, text)
    if rulebook:
        for cfg in rulebook.get("attributes", {}).values():
            label = cfg["label_sv"]
            if text.startswith(label):
                rest = text[len(label):]
                for sv, en in [("ogiltigt värde ersatt", "invalid value replaced"), ("saknat värde ifyllt", "missing value filled"),
                               ("med gällande NVDB-värde (länk ", "with current NVDB value (link "),
                               (" ärvt från ansluten väg", " inherited from connected road"),
                               (" angivet av handläggare", " entered by case officer")]:
                    rest = rest.replace(sv, en)
                return cfg["label_en"] + rest
    return text


def display_fix_log(frame, lang, rulebook):
    out = frame.copy()
    if lang == "en":
        for col in ("atgard", "beskrivning", "metod"):
            if col in out:
                out[col] = out[col].map(lambda v: translate_note(v, lang, rulebook))
    return out


def registration_view(frame, lang, rulebook):
    out = frame.copy()
    if lang == "en":
        for col in ("atgard", "kommentar"):
            if col in out:
                out[col] = out[col].map(lambda v: translate_note(v, lang, rulebook))
    sv = {"objekt": "Objekt", "foreteelsetyp": "Företeelsetyp", "attribut": "Attribut", "varde": "Värde",
          "nvdb_idag": "NVDB idag", "atgard": "Åtgärd", "kommentar": "Kommentar"}
    en = {"objekt": "Feature", "foreteelsetyp": "NVDB product", "attribut": "Attribute", "varde": "Value",
          "nvdb_idag": "Current NVDB value", "atgard": "Proposed action", "kommentar": "Comment"}
    return out.rename(columns=sv if lang == "sv" else en)
