"""Update case (uppdateringsärende), modelled on NVDB's own case statuses:
Registrerad → Utcheckad → Levererad → Under verkställning → Incheckad,
plus a local officer-approval flag (not a production NVDB flag).
GeometicPulse covers the intake part: Levererad → kontroll → komplettering or approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

STATUSES = ["Registrerad", "Utcheckad", "Levererad", "Under verkställning", "Incheckad"]
STATUS_EN = {"Registrerad": "Registered", "Utcheckad": "Checked out", "Levererad": "Delivered",
             "Under verkställning": "Being executed", "Incheckad": "Checked in"}


@dataclass
class Arende:
    arende_id: str
    leverantor: str
    filnamn: str
    status: str = "Levererad"
    data_kontrollerat: bool = False
    komplettering_begard: bool = False
    handlaggare: str = ""
    logg: list[tuple[str, str]] = field(default_factory=list)
    intake_manifest: dict = field(default_factory=dict)

    @classmethod
    def new(cls, leverantor: str, filnamn: str, handlaggare: str = "") -> "Arende":
        now = datetime.now()
        a = cls(arende_id=f"GP-{now:%Y%m%d-%H%M}", leverantor=leverantor, filnamn=filnamn, handlaggare=handlaggare)
        a.log(f"Leverans mottagen: {filnamn}")
        return a

    def log(self, text: str) -> None:
        self.logg.append((datetime.now().strftime("%Y-%m-%d %H:%M"), text))

    validation_completed: bool = False
    blocking_errors: int | None = None

    @property
    def ready_for_registration(self) -> bool:
        return self.validation_completed and self.blocking_errors == 0

    def approve(self) -> bool:
        if not self.ready_for_registration or self.data_kontrollerat:
            return False
        self.data_kontrollerat = True
        self.status = "Under verkställning"
        self.log("Markerad som kontrollerad av handläggare")
        return True

    def revoke_approval(self) -> None:
        if self.data_kontrollerat:
            self.log("Lokalt godkännande återkallat – ny granskning krävs")
        self.data_kontrollerat = False
        self.status = "Levererad"

    def set_checked(self, n_errors: int) -> None:
        """Record automated validation; never grant officer approval."""
        self.revoke_approval()
        self.validation_completed = True
        self.blocking_errors = n_errors
        if n_errors == 0:
            self.komplettering_begard = False
            self.log("Automatisk kontroll genomförd – inga blockerande fel")
        else:
            self.data_kontrollerat = False
            self.log(f"Leveranskontroll: {n_errors} fel som kräver komplettering")


def invalidate_intake_processing(state) -> None:
    """Clear all technical results and local approval when intake scope changes.

    This is also used while a new selection is pending confirmation, so returning
    to a previous selection cannot resurrect an approved result.
    """
    case = state.get("case")
    if case is not None:
        case.revoke_approval()
        case.validation_completed = False
        case.blocking_errors = None
        case.intake_manifest = {}
        case.komplettering_begard = False
    for key in ("result", "crs", "colmap", "overrides", "suggest", "crs_choice", "manual",
                "bad_manual", "fix", "prof_loaded", "run_key", "crs_key", "map_html_cache",
                "export_cache", "letter_drafts", "fix_revision", "prof", "qa_flt"):
        state.pop(key, None)
    for key in list(state.keys()):
        if isinstance(key, str) and key.startswith(("map_", "ov_", "ed_", "qa_list", "fixopt_", "letter_", "crs_widget_")):
            del state[key]
    state["page"] = 0
