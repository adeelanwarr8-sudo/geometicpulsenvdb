"""Load the rulebook (regelbok.yaml) and small text helpers."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

RULEBOOK_PATH = Path(__file__).with_name("regelbok.yaml")


@lru_cache(maxsize=4)
def load_rulebook(path: str | None = None) -> dict:
    with open(path or RULEBOOK_PATH, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def norm(text) -> str:
    """Lower-case, strip accents (å/ä/ö -> a/a/o) and drop non-alphanumerics."""
    if text is None:
        return ""
    s = str(text).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s)


def tokens(text) -> list[str]:
    if text is None:
        return []
    s = unicodedata.normalize("NFKD", str(text).lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return [t for t in re.split(r"[^a-z0-9]+", s) if t]


def is_blank(v) -> bool:
    if v is None:
        return True
    try:
        if v != v:  # NaN
            return True
    except Exception:
        pass
    return str(v).strip() in ("", "None", "nan", "NaN", "<NA>")
