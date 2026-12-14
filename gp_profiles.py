"""Country profiles. GeometicPulse is a general road-data delivery checker;
each country plugs in its own national road database, coordinate systems and rules.

In this version only Sweden (NVDB, Trafikverket) is fully implemented.
The other profiles are previews that show mock-up results.
"""
from __future__ import annotations

PROFILES = {
    "SE": {
        "label_sv": "Sverige",
        "label_en": "Sweden",
        "database": "NVDB – Nationell vägdatabas",
        "authority": "Trafikverket",
        "status": "aktiv", "flag": "🇸🇪", "basis": True,
        "crs": "SWEREF 99 TM (EPSG:3006)",
        "reference_source": "Lastkajen (CC0)",
    },
    "NO": {
        "label_sv": "Norge",
        "label_en": "Norway",
        "database": "NVDB – Nasjonal vegdatabank",
        "authority": "Statens vegvesen",
        "status": "mockup",
        "crs": "EUREF89 UTM 33 (EPSG:25833)",
        "flag": "🇳🇴", "center": (59.9139, 10.7522), "city": "Oslo",
        "prefix": "OSL",
    },
    "DK": {
        "label_sv": "Danmark",
        "label_en": "Denmark",
        "database": "Nationella vägdata",
        "authority": "Vejdirektoratet",
        "status": "mockup",
        "crs": "ETRS89 UTM 32 (EPSG:25832)",
        "flag": "🇩🇰", "center": (55.6761, 12.5683), "city": "København",
        "prefix": "KBH",
    },
    "FI": {
        "label_sv": "Finland",
        "label_en": "Finland",
        "database": "Digiroad",
        "authority": "Trafikledsverket / Väylävirasto",
        "status": "mockup",
        "crs": "ETRS-TM35FIN (EPSG:3067)",
        "flag": "🇫🇮", "center": (60.1699, 24.9384), "city": "Helsingfors / Helsinki",
        "prefix": "HEL",
    },
}

# Illustrative findings used by every preview profile (clearly labelled as examples)
MOCK_FINDINGS = [
    ("fel", "glapp", "Ändpunkten är inte ansluten – 1,8 m till närmaste linje", (0.0012, -0.0021)),
    ("fel", "dubblett", "Överlappar {p}-0042 längs 35,0 m", (-0.0018, 0.0009)),
    ("fel", "saknat_attribut", "Obligatoriskt attribut saknas: väghållare", (0.0026, 0.0017)),
    ("fel", "ogiltigt_varde", "Ogiltigt värde för vägtyp: 'Gang/sykkel'", (-0.0009, -0.0031)),
    ("varning", "korsning_utan_nod", "Korsar {p}-0107 utan gemensam nod – kontrollera om planskild", (0.0005, 0.0034)),
    ("varning", "saknat_attribut", "Obligatoriskt attribut saknas: gatunamn", (-0.0027, 0.0022)),
]

MOCK_CHANGES = [
    ("ny", "Ny gata, ansluten i båda ändar", (0.0031, -0.0006)),
    ("andrad_geometri", "Mittpartiet flyttat ca 5 m", (-0.0014, -0.0016)),
    ("andrade_egenskaper", "Väghållare: kommunal → enskild", (0.0019, 0.0028)),
    ("mojligt_borttagen", "Länk saknas i leveransen", (-0.0031, 0.0005)),
]

ROADMAP_SV = [
    "Nationell datamodell och objekttyper",
    "Tillåtna värden och obligatoriska attribut enligt nationell specifikation",
    "Referensnät från den nationella öppna datatjänsten",
    "Leveransbrev på landets språk",
]
ROADMAP_EN = [
    "National data model and feature types",
    "Allowed values and mandatory attributes from the national specification",
    "Reference network from the national open-data service",
    "Supplier letters in the country's language",
]

# Validation profile is independent of geographic jurisdiction.
VALIDATION_PROFILES = {
    "general": {"sv": "Allmän GIS-validering", "en": "General GIS Validation",
                "rulebook": "general-gis-0.1", "reference_required": False},
    "nvdb": {"sv": "NVDB – Sverige", "en": "NVDB — Sweden",
             "rulebook": "legacy-nvdb-prototype", "reference_required": True},
}
DEFAULT_VALIDATION_PROFILE = "general"


def reset_profile_state(state):
    """Discard all case/widget results on profile change; retain only global settings."""
    keep = {"ui_language", "ui_country", "ui_validation_profile"}
    for key in list(state.keys()):
        if key not in keep:
            del state[key]
