"""GeometicPulse – intake check for road-data deliveries (NVDB-compatible).

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import hashlib
from html import escape
import json
import tempfile
import zipfile
from datetime import date
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit.components.v1 import html as component_html

from gp_case import STATUS_EN, STATUSES, Arende, invalidate_intake_processing
from gp_crs import detect
from gp_i18n import LEVEL_SV_EN, STATUS_LABEL, t, translate_log, translate_note, display_fix_log, registration_view, qa_message
from gp_mapping import (profile_from_json, profile_to_json, suggest_mapping, unmapped_values,
                               apply_mapping)
from gp_fix import FixOptions, apply_fixes, manual_candidates
from gp_mapping import _value_matches
from gp_pipeline import check_std, run_check
from gp_profiles import (MOCK_CHANGES, MOCK_FINDINGS, PROFILES, ROADMAP_EN, ROADMAP_SV,
                         VALIDATION_PROFILES, DEFAULT_VALIDATION_PROFILE, reset_profile_state)
from gp_general_ui import render_general
from gp_readers import DeliveryError, read_delivery
from gp_reference import build_from_lastkajen, load_compact
from gp_report import (completion_letter, corrected_package, correction_notice, export_package,
                       qa_json)
from gp_rules import load_rulebook


ROOT = Path(__file__).parent
DATA = ROOT

st.set_page_config(page_title="GeometicPulse", page_icon="🛣️", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
:root {--gp-navy:#0f2f4f; --gp-blue:#1f4e79; --gp-teal:#1d8a99; --gp-line:#e3e7ee; --gp-soft:#f5f7fa; --gp-text:#1d232b;}

/* ---------- page frame ---------- */
[data-testid="stHeader"] {background: #fbfcfd;}
[data-testid="stToolbar"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] {display: none !important;}
.block-container, [data-testid="stMainBlockContainer"] {padding: 3.5rem 2rem 3rem 2rem !important; max-width: none !important;}
[data-testid="stMain"] {background: #fbfcfd;}

/* ---------- banner ---------- */
.gp-banner {display:flex; align-items:center; justify-content:space-between; gap:24px; flex-wrap:wrap;
    background: linear-gradient(115deg, var(--gp-navy) 0%, var(--gp-blue) 58%, var(--gp-teal) 100%);
    color:#fff; border-radius:16px; padding:22px 28px; margin-bottom:18px;
    box-shadow: 0 6px 22px rgba(15,47,79,.18);}
.gp-brand {display:flex; align-items:center; gap:18px;}
.gp-logo {width:58px; height:58px; flex:0 0 58px;}
.gp-h1 {font-size:2.05rem; font-weight:750; letter-spacing:-.5px; line-height:1.1; margin:0; color:#fff;}
.gp-tag {font-size:1.02rem; opacity:.92; margin-top:6px; max-width:760px; line-height:1.4; color:#fff;}
.gp-chip {background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.28); color:#fff;
    padding:8px 14px; border-radius:999px; font-size:.9rem; font-weight:600; white-space:nowrap;}
.gp-chip small {font-weight:400; opacity:.85; margin-left:6px;}
.gp-chip.mock {background:rgba(255,213,79,.22); border-color:rgba(255,213,79,.6);}

/* ---------- sidebar: native responsive sizing and controls ---------- */
[data-testid="stSidebar"] {background: linear-gradient(180deg, #f3f6fa 0%, #eef2f7 100%); border-right:1px solid var(--gp-line);}
[data-testid="stSidebarUserContent"] {padding:1.2rem 1.6rem 2rem 1.6rem;}
[data-testid="stSidebar"] h3 {font-size:.78rem !important; text-transform:uppercase; letter-spacing:.09em;
    color:var(--gp-blue) !important; font-weight:700 !important; border-bottom:2px solid #d5dde8;
    padding-bottom:6px !important; margin:1.1rem 0 .6rem 0 !important;}
.gp-side-brand {display:flex; align-items:center; gap:10px; padding:4px 2px 12px 2px; border-bottom:1px solid #d5dde8;}
.gp-side-brand b {font-size:1.05rem; color:var(--gp-navy);}
.gp-side-brand span {font-size:.78rem; color:#6b7480;}
[data-testid="stSidebar"] [data-testid="stTextInputRootElement"], [data-testid="stSidebar"] [data-baseweb="select"] > div
    {background:#fff; border-radius:8px;}
[data-testid="stSidebar"] [data-testid="stExpander"] {background:#fff; border-radius:10px; border:1px solid var(--gp-line);}

/* ---------- main panel components ---------- */
[data-testid="stMetric"] {background:#fff; border:1px solid var(--gp-line); border-radius:12px; padding:14px 16px;
    box-shadow:0 1px 3px rgba(16,24,40,.05);}
[data-testid="stMetricLabel"] p {font-size:.86rem !important; color:#5b6470; font-weight:600;}
[data-testid="stMetricValue"] {font-size:1.9rem; color:var(--gp-navy); font-weight:700;}
[data-testid="stDataFrame"] {border:1px solid var(--gp-line); border-radius:10px; overflow:hidden;}
[data-testid="stFileUploaderDropzone"] {background:#fff; border:1.5px dashed #b9c6d6; border-radius:12px;}
[data-testid="stAlert"] {border-radius:10px;}
[data-testid="stCustomComponentV1"] {border:1px solid var(--gp-line); border-radius:12px; box-shadow:0 1px 4px rgba(16,24,40,.06);}
[data-testid="stBaseButton-primary"] {background:var(--gp-blue) !important; border-color:var(--gp-blue) !important; border-radius:8px;}
[data-testid="stBaseButton-primary"]:hover {background:var(--gp-navy) !important;}
[data-testid="stBaseButton-secondary"] {border-radius:8px; border-color:#c5d0dd;}
[data-testid="stBaseButton-secondary"]:hover {border-color:var(--gp-blue); color:var(--gp-blue);}
/* result-coloured metric cards (light tints) */
[class*="st-key-tone-red"] [data-testid="stMetric"]    {background:#fdeeee; border-color:#f4c7c7;}
[class*="st-key-tone-amber"] [data-testid="stMetric"]  {background:#fff7e6; border-color:#f5dca6;}
[class*="st-key-tone-green"] [data-testid="stMetric"]  {background:#ebf7ef; border-color:#bfe3cb;}
[class*="st-key-tone-orange"] [data-testid="stMetric"] {background:#fff1e7; border-color:#f6cfb4;}
[class*="st-key-tone-purple"] [data-testid="stMetric"] {background:#f4eefb; border-color:#dccdf0;}
[class*="st-key-tone-rose"] [data-testid="stMetric"]   {background:#fcf0f4; border-color:#efc8d6;}
[class*="st-key-tone-blue"] [data-testid="stMetric"]   {background:#eaf2fb; border-color:#c4d8ee;}
[class*="st-key-tone-grey"] [data-testid="stMetric"]   {background:#f4f6f9; border-color:#e1e6ed;}
[class*="st-key-tone-red"] [data-testid="stMetricValue"]    {color:#b42318;}
[class*="st-key-tone-amber"] [data-testid="stMetricValue"]  {color:#a15c00;}
[class*="st-key-tone-green"] [data-testid="stMetricValue"]  {color:#17713a;}
[class*="st-key-tone-orange"] [data-testid="stMetricValue"] {color:#b54708;}
[class*="st-key-tone-purple"] [data-testid="stMetricValue"] {color:#6e3fa6;}
[class*="st-key-tone-rose"] [data-testid="stMetricValue"]   {color:#a3275a;}
[class*="st-key-tone-blue"] [data-testid="stMetricValue"]   {color:#1f4e79;}
[class*="st-key-tone-grey"] [data-testid="stMetricValue"]   {color:#6b7480;}
/* demo buttons: stacked, same height as the upload box */
.st-key-demo-buttons {gap:8px;}
.st-key-demo-buttons button {min-height:42px; justify-content:flex-start; padding-left:16px; background:#fff;
    border:1px solid #c5d0dd; border-radius:10px; font-weight:600; color:var(--gp-blue);}
.st-key-demo-buttons button:hover {background:#eaf2fb; border-color:var(--gp-blue);}
.gp-case {background:#fff; border:1px solid var(--gp-line); border-radius:12px; padding:12px 16px; margin:6px 0 12px 0;}
.gp-footer {margin-top:2.5rem; padding-top:12px; border-top:1px solid var(--gp-line); color:#8a939e; font-size:.8rem;}

/* ---------- status chips ---------- */
.gp-steps {display:flex; gap:6px; flex-wrap:wrap; margin: 0.5rem 0 0.1rem 0;}
.gp-step {padding:4px 10px; border-radius:14px; font-size:0.82rem; background:#eef1f5; color:#6b7480;}
.gp-step.done {background:#dbe9f7; color:#1f4e79;}
.gp-step.now {background:#1f4e79; color:white; font-weight:600;}
.gp-flag {padding:4px 10px; border-radius:14px; font-size:0.82rem; font-weight:600;}
.gp-ok {background:#d9f2e3; color:#17623a;}
.gp-bad {background:#fde2e1; color:#9b1c1c;}
.gp-mock {background:#fff3cd; color:#7a5a00;}
.gp-muted {color:#6b7480; font-size:0.88rem;}

/* ---------- tabs ---------- */
[role="tablist"] {gap: 6px; flex-wrap: wrap; border-bottom: 2px solid var(--gp-line); margin-top: 0.6rem;}
[data-testid="stTab"], button[data-baseweb="tab"] {background:#eef1f5; border-radius:8px 8px 0 0;
    padding:10px 16px !important; cursor:pointer;}
[data-testid="stTab"] p, button[data-baseweb="tab"] p {font-size:1.0rem !important; font-weight:600; color:var(--gp-text);}
[data-testid="stTab"][aria-selected="true"], button[data-baseweb="tab"][aria-selected="true"] {background:var(--gp-blue);}
[data-testid="stTab"][aria-selected="true"] p, button[data-baseweb="tab"][aria-selected="true"] p {color:white !important;}

/* ---------- responsive map frame ---------- */
iframe {max-width:100%;}
@media (max-width: 900px) {
  .block-container, [data-testid="stMainBlockContainer"] {padding:3.5rem 1rem 2rem !important;}
  .gp-banner {padding:16px; gap:12px;}
  .gp-brand {min-width:0; gap:10px;}
  .gp-h1 {font-size:1.55rem;}
  .gp-tag {font-size:.9rem;}
  .gp-chip {white-space:normal;}
  [data-testid="stMetricLabel"] p {white-space:normal !important;}
}

/* ---------- case title ---------- */
.gp-title {display:flex; flex-wrap:wrap; align-items:center; gap:14px; margin:4px 0 12px 0;}
.gp-title h2 {margin:0 !important; padding:0 !important; font-size:1.55rem !important; color:var(--gp-navy);}
.gp-title .sub {color:#5a6876; font-size:.95rem;}
.gp-title .pill {margin-left:auto; padding:6px 14px; border-radius:999px; font-weight:700; font-size:.9rem;}
.gp-title .pill.bad {background:#fdecea; color:#b42318;} .gp-title .pill.ok {background:#e6f4ec; color:#1e7b47;}

/* ---------- stepper (navigation) ---------- */
[class*="st-key-stp-"] button {width:100%; min-height:62px; border-radius:10px; background:#fff; border:1px solid var(--gp-line);
    border-top-width:6px; justify-content:center; text-align:center; padding:8px 10px;}
[class*="st-key-stp-"] button p {font-size:.95rem !important; font-weight:600; color:var(--gp-text); line-height:1.25;}
[class*="st-key-stp-"] button:hover {border-color:var(--gp-blue);}

/* Hide obsolete stage elements while Streamlit reconciles a rerun. */
[class*="st-key-gp-stage-"] [data-stale="true"], [class*="st-key-gp-stage-"][data-stale="true"],
[data-stale="true"]:has(> [class*="st-key-gp-stage-"]) {visibility:hidden !important;}
[class*="st-key-stp-"] button:focus-visible {outline:3px solid #1d8a99 !important; outline-offset:2px;}

/* ---------- next step card ---------- */
.st-key-nextcard {background:#0f2f4f; border-radius:14px; padding:20px 22px; color:#fff; gap:10px;}
.st-key-nextcard .lbl {font-size:.78rem; font-weight:700; letter-spacing:.08em; color:#7fe3d6;}
.st-key-nextcard .hd {font-size:1.35rem; font-weight:700; line-height:1.25; color:#fff; margin-top:4px;}
.st-key-nextcard .tx {font-size:.95rem; color:#c9d7e3; line-height:1.45; margin-top:6px;}
.st-key-nextcard .last {margin-top:10px; font-size:.85rem; color:#c9d7e3;} .st-key-nextcard .last b {color:#fff;}
.st-key-nextcard {margin:14px 0 4px 0;}
.st-key-nextcard [data-testid="stButton"] button {min-height:46px;}
[data-testid="stMetric"] {min-height:112px;}
[data-testid="stMetricLabel"] p {white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.st-key-nextcard [data-testid="stBaseButton-primary"] {background:#2ba3ac !important; border-color:#2ba3ac !important;}
.st-key-nextcard [data-testid="stBaseButton-primary"] p {color:#0f2f4f !important; font-weight:700;}
.st-key-nextcard [data-testid="stBaseButton-secondary"] {background:transparent; border-color:#4b6680;}
.st-key-nextcard [data-testid="stBaseButton-secondary"] p {color:#fff;}

/* ---------- issue inspector ---------- */
.st-key-inspector {background:#fff; border:1px solid var(--gp-line); border-radius:12px; padding:14px 16px;
    box-shadow:0 4px 16px rgba(15,47,79,.08);}
.gp-chip2 {display:inline-block; padding:2px 10px; border-radius:999px; font-size:.8rem; font-weight:700;}
.gp-chip2.fel {background:#fdecea; color:#b42318;} .gp-chip2.varning {background:#fff4de; color:#8a5100;}
.gp-chip2.info {background:#e8f0fa; color:#1d5fa8;} .gp-chip2.ny {background:#e8f0fa; color:#1d5fa8;}
.gp-chip2.open {background:#e7f3f4; color:#14666e;}
.gp-insp-h {font-size:1.12rem; font-weight:700; margin:8px 0 4px 0; color:var(--gp-text);}
.gp-insp-t {font-size:.93rem; color:#34414e; line-height:1.45;}
.gp-insp-fix {background:#f4f7f9; border-radius:8px; padding:10px 12px; margin-top:10px; font-size:.9rem; line-height:1.4;}

/* ---------- dataset queue ---------- */
.st-key-queue {background:#fff; border:1px solid var(--gp-line); border-radius:14px; padding:6px 16px 10px 16px;}
.gp-qh {font-size:.8rem; font-weight:700; color:#5a6876; text-transform:uppercase; letter-spacing:.05em;}
.gp-qf b {font-size:.98rem;} .gp-qf span {display:block; font-size:.82rem; color:#5a6876;}
.gp-qhead {display:flex; align-items:flex-end; gap:12px; margin:6px 0 10px 0;}
.gp-qhead .h {font-size:1.35rem; font-weight:700; color:var(--gp-navy);}
.gp-qhead span {color:#5a6876; font-size:.9rem;}

/* V3: compact enterprise workbench */
:root {--gp-navy:#133650; --gp-blue:#133650; --gp-teal:#1D8A99; --gp-soft:#F5F7FA;}
[data-testid="stMain"] {background:var(--gp-soft);}
.block-container, [data-testid="stMainBlockContainer"] {padding:3rem 1.25rem 2rem !important;}
.gp-banner {background:#133650; border-radius:5px; padding:9px 14px; margin-bottom:4px; box-shadow:none; gap:10px;}
.gp-logo {width:36px;height:36px;flex:0 0 36px;} .gp-brand {gap:10px;}
.gp-h1 {font-size:1.35rem;} .gp-tag {font-size:.77rem;margin-top:2px;}
.gp-chip {font-size:.78rem; padding:4px 8px; border-radius:4px;}
[data-testid="stSidebar"] {background:#f1f4f7;}
[data-testid="stSidebarUserContent"] {padding:1rem 1rem 1.5rem;}
/* V3.1: permanent, wider desktop sidebar; retain native mobile navigation. */
@media (min-width: 901px) {
    [data-testid="stSidebar"] {
        width:340px !important; min-width:340px !important; max-width:340px !important;
        flex:0 0 340px !important; margin-left:0 !important; transform:none !important;
        visibility:visible !important;
    }
    [data-testid="stSidebar"][aria-expanded="false"] {margin-left:0 !important; transform:none !important;}
    [data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapsedControl"],
    [data-testid="collapsedControl"], [data-testid="stSidebarResizer"],
    [data-testid="stSidebarResizeHandle"],
    [data-testid="stSidebar"] button[aria-label="Close sidebar"],
    [data-testid="stSidebar"] button[aria-label="Collapse sidebar"],
    button[aria-label="Open sidebar"] {display:none !important;}
}

.st-key-workflow-nav {gap:3px;} .st-key-active-case {gap:2px; padding:8px 0; border-bottom:1px solid #d5dde8;}
[class*="st-key-stp-"] button {min-height:38px; border:1px solid #dce2e8; border-left-width:4px; border-radius:4px; justify-content:flex-start; text-align:left; padding:5px 9px;}
[class*="st-key-stp-"] button p {font-size:.86rem !important; text-align:left;}
[data-testid="stMetric"] {background:#fff !important; border:1px solid #dce2e8 !important; border-radius:5px; padding:8px 10px; min-height:76px; box-shadow:none;}
[data-testid="stMetricValue"] {font-size:1.55rem;} [data-testid="stMetricLabel"] p {font-size:.74rem !important; white-space:normal;}
[class*="st-key-tone-orange"] [data-testid="stMetricValue"], [class*="st-key-tone-purple"] [data-testid="stMetricValue"], [class*="st-key-tone-rose"] [data-testid="stMetricValue"] {color:#133650;}
.st-key-nextcard {background:#fff; border:1px solid #dce2e8; border-left:4px solid #1D8A99; border-radius:5px; padding:8px 12px; margin:4px 0; gap:4px;}
.st-key-nextcard .lbl {color:#526579;font-size:.68rem;} .st-key-nextcard .hd {color:#133650;font-size:1rem;}
.st-key-nextcard .tx,.st-key-nextcard .last,.st-key-nextcard .last b {color:#475569;font-size:.78rem;margin-top:3px;}
.st-key-nextcard [data-testid="stButton"] button {min-height:32px;}
.st-key-nextcard [data-testid="stBaseButton-secondary"] p {color:#133650;}
.gp-title {margin:2px 0 4px;gap:8px;} .gp-title h2 {font-size:1.15rem !important;}
.gp-title .sub {font-size:.8rem;} .gp-step {font-size:.7rem; padding:2px 6px; border-radius:4px;}
.st-key-inspector {border-radius:5px; box-shadow:none; padding:12px;}
[data-testid="stDataFrame"], [data-testid="stCustomComponentV1"], .st-key-queue {border-radius:5px;box-shadow:none;}
@media(max-width:900px){.block-container,[data-testid="stMainBlockContainer"]{padding:3rem .75rem 1rem !important;}}
</style>
""", unsafe_allow_html=True)

LOGO_SVG = (
    '<svg class="gp-logo" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">'
    '<rect x="1" y="1" width="62" height="62" rx="16" fill="rgba(255,255,255,.12)" stroke="rgba(255,255,255,.35)"/>'
    '<path d="M14 50 L26 14 M50 50 L38 14" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".55"/>'
    '<polyline points="8,36 20,36 25,26 31,44 37,20 42,36 56,36" fill="none" stroke="#7fe3d6" '
    'stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>'
    '<circle cx="37" cy="20" r="3" fill="#fff"/></svg>')


def banner(lang, prof, mock=False):
    country = prof["label_sv" if lang == "sv" else "label_en"]
    extra = (" · 🧪 " + t("mock_badge", lang)) if mock else ""
    st.markdown(
        f'<div class="gp-banner"><div class="gp-brand">{LOGO_SVG}<div>'
        f'<div class="gp-h1">GeometicPulse</div><div class="gp-tag">{t("app_sub", lang)}</div></div></div>'
        f'<div class="gp-chip{" mock" if mock else ""}">{prof["flag"]} {country} · {escape(prof["database"].split(" – ")[0])}{extra}'
        f'<small>{prof["crs"]} · {"SV" if lang == "sv" else "EN"}</small></div></div>', unsafe_allow_html=True)


def card(col, tone, label, value, **kw):
    """Metric card with a light background colour that reflects the result."""
    with col:
        with st.container(key=f"tone-{tone}-{abs(hash((label, tone))) % 10**8}"):
            st.metric(label, value, **kw)


def err_tone(n):
    return "red" if n else "green"


def warn_tone(n):
    return "amber" if n else "green"


def chg_tone(n, tone):
    return tone if n else "grey"


def footer(lang):
    st.markdown(f'<div class="gp-footer">GeometicPulse · {t("app_sub", lang)}</div>', unsafe_allow_html=True)

MAP_H = 480


# ------------------------------------------------------------------ helpers
@st.cache_resource(show_spinner=False)
def demo_reference():
    return load_compact(DATA / "referens_tumba.gpkg")


@st.cache_data(show_spinner=False, max_entries=4)
def uploaded_reference(digest: str, data: bytes, name: str):
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder) / Path(name).name
        tmp.write_bytes(data)
        return build_from_lastkajen(tmp, name=Path(name).stem)


def read_bytes(data: bytes, name: str):
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder) / Path(name).name
        tmp.write_bytes(data)
        return read_delivery(tmp, original_name=name)


def to4326(gdf):
    return gdf.to_crs(4326) if gdf is not None and len(gdf) else gdf


def _view_for(bounds_3006, crs, height_px=560, width_px=1000):
    """Centre (lat, lon) and zoom that fit the bounds – computed here, not in the browser,
    because a map inside a hidden tab has no size when Leaflet would fit the bounds."""
    import math
    x0, y0, x1, y1 = bounds_3006
    c = gpd.GeoSeries.from_xy([(x0 + x1) / 2], [(y0 + y1) / 2], crs=crs).to_crs(4326).iloc[0]
    ext = max(x1 - x0, 50.0), max(y1 - y0, 50.0)          # metres (SWEREF 99 TM)
    mpp0 = 156543.03 * math.cos(math.radians(c.y))         # metres per pixel at zoom 0
    z = math.log2(min(mpp0 * width_px * 0.9 / ext[0], mpp0 * height_px * 0.9 / ext[1]))
    return (c.y, c.x), int(max(3, min(18, math.floor(z))))


def base_map(bounds_3006, ref_links, height=520):
    center, zoom = _view_for(bounds_3006, ref_links.crs, MAP_H)
    m = folium.Map(location=center, zoom_start=zoom, tiles="OpenStreetMap", control_scale=True, scroll_wheel_zoom=False)
    m._gp_view = (center, zoom)
    pad = 150
    sub = ref_links.cx[bounds_3006[0] - pad:bounds_3006[2] + pad, bounds_3006[1] - pad:bounds_3006[3] + pad]
    if len(sub):
        folium.GeoJson(to4326(sub[["ELEMENT_ID", "nattyp", "geometry"]]), name=t("map_ref", L),
                       style_function=lambda f: {"color": "#9aa3ad", "weight": 5, "opacity": 0.55},
                       tooltip=folium.GeoJsonTooltip(["ELEMENT_ID", "nattyp"])).add_to(m)
    return m


def render_leaflet(m, key, height=520, revision=None):
    """One-way Leaflet iframe: pan/zoom/popups do not trigger Streamlit reruns.
    Reuse the same HTML for unchanged content within this session.
    """
    cache = st.session_state.setdefault("map_html_cache", {})
    token = digest(key, revision)
    if token not in cache:
        map_obj = m() if callable(m) else m
        cache[token] = map_obj.get_root().render()
        while len(cache) > 6:
            cache.pop(next(iter(cache)))
    component_html(cache[token], height=height, scrolling=False)


def show_map(m, key, height=520):
    def build():
        map_obj = m() if callable(m) else m
        folium.LayerControl(collapsed=True).add_to(map_obj)
        return map_obj
    revision = (run_key, L, ss.get("fix_revision", 0) if key != "map1" else 0)
    render_leaflet(build, key, height, revision)


def tt(sv, en):
    return sv if L == "sv" else en


# title, suggested fix and method for every check (sv, en)
CHECK_INFO = {
    "koordinatsystem": (("Koordinatsystem", "Coordinate system"),
                        ("Sätt rätt koordinatsystem och transformera till SWEREF 99 TM.",
                         "Set the right coordinate system and transform to SWEREF 99 TM."), "auto"),
    "tom_geometri": (("Tom geometri", "Empty geometry"),
                     ("Objektet saknar geometri och måste kompletteras av leverantören.",
                      "The feature has no geometry and must be supplied again."), "manual"),
    "sjalvkorsning": (("Självkorsning", "Self-intersection"),
                      ("Rita om linjen så att den inte korsar sig själv.", "Redraw the line so it does not cross itself."),
                      "manual"),
    "kort_lank": (("Kort länk", "Short link"),
                  ("Ta bort länken och slå ihop ändnoderna.", "Remove the link and merge its end nodes."), "auto"),
    "dubbla_brytpunkter": (("Dubbla brytpunkter", "Duplicate vertices"),
                           ("Rensa brytpunkter som ligger för tätt.", "Clean vertices that are too close."), "auto"),
    "lang_vektor": (("Långt avstånd mellan brytpunkter", "Long vertex spacing"),
                    ("Förtäta linjen eller begär bättre geometri.", "Densify the line or ask for better geometry."),
                    "manual"),
    "spik": (("Spik i geometrin", "Spike in geometry"),
             ("Ta bort spiken (brytpunkten med skarp vinkel).", "Remove the spike (the sharp-angle vertex)."), "auto"),
    "glapp": (("Glapp mellan länkar", "Gap between links"),
              ("Anslut ändpunkten till närmaste linje.", "Snap the end point to the nearest line."), "auto"),
    "overshoot": (("Överskjutande linje", "Overshoot"),
                  ("Klipp linjen vid korsningen.", "Trim the line at the junction."), "auto"),
    "korsning_utan_nod": (("Korsning utan nod", "Crossing without node"),
                          ("Kontrollera om korsningen är planskild (bro/tunnel); annars lägg till nod.",
                           "Check if grade-separated (bridge/tunnel); otherwise add a node."), "manual"),
    "dubblett": (("Dubblett / överlapp", "Duplicate / overlap"),
                 ("Behåll en linje och ta bort dubbletten.", "Keep one line and remove the duplicate."), "auto"),
    "saknat_attribut": (("Saknat attribut", "Missing attribute"),
                        ("Hämta värdet från referensnätet eller ange det manuellt.",
                         "Take the value from the reference network or enter it manually."), "ref"),
    "saknat_attribut_helt": (("Attribut saknas i hela datamängden", "Attribute missing from dataset"),
                             ("Hämta värdena från referensnätet eller koppla rätt kolumn i steg 3.",
                              "Take values from the reference network or map the right column in step 3."), "ref"),
    "ogiltigt_varde": (("Ogiltigt värde", "Invalid value"),
                       ("Ersätt med tillåtet värde från referensnätet eller ange manuellt.",
                        "Replace with an allowed value from the reference network or enter manually."), "ref"),
    "hastighet_info": (("Hastighet (endast jämförelse)", "Speed (comparison only)"),
                       ("Ingen åtgärd – hastighet registreras från trafikföreskrifter.",
                        "No action – speed is registered from traffic regulations."), "none"),
}
METHOD = {"auto": ("Automatisk rättning", "Automatic fix"), "ref": ("Från referensnätet", "From reference network"),
          "manual": ("Manuell granskning", "Manual review"), "none": ("Ingen åtgärd", "No action")}


def check_title(code):
    return CHECK_INFO.get(code, ((code, code),))[0][0 if L == "sv" else 1]


def log_text(txt):
    """Case-log entries in interface wording."""
    return translate_log(txt, L)


def go(i):
    st.session_state.page = int(i)

def preserve_page_on_language_change():
    st.session_state.page = int(st.session_state.get("page", 0))


def approve_case():
    ss.case.approve()


def store_letter_draft(lang, token, widget_key):
    st.session_state.setdefault("letter_drafts", {})[lang] = (token, st.session_state[widget_key])


def cached_export(kind, identity, build):
    """One current export per kind per session; never reuse across changed inputs."""
    cache = ss.setdefault("export_cache", {})
    token = digest(identity)
    entry = cache.get(kind)
    if entry is None or entry[0] != token:
        cache[kind] = (token, build())
    return cache[kind][1]


def set_crs_from_widget(key):
    st.session_state.crs_choice = st.session_state[key]


def set_mapping_from_widget(attr, key):
    st.session_state.colmap[attr] = st.session_state[key]


def set_override_from_widget(attr, value, key):
    overrides = st.session_state.overrides
    selected = st.session_state[key]
    if selected is None:
        overrides.get(attr, {}).pop(value, None)
    else:
        overrides.setdefault(attr, {})[value] = selected



def lvl(x):
    return LEVEL_SV_EN.get(x, (x, x))[0 if L == "sv" else 1]


def digest(*parts) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(p if isinstance(p, bytes) else json.dumps(p, sort_keys=True, default=str).encode())
    return h.hexdigest()


# ------------------------------------------------------------------ sidebar
ss = st.session_state

def reset_for_profile():
    reset_profile_state(st.session_state)

with st.sidebar:
    st.markdown(f'<div class="gp-side-brand"><b>GeometicPulse</b><br><span>{t("brand_sub", "en" if ss.get("ui_language") == "English" else "sv")}</span></div>', unsafe_allow_html=True)
    case_slot = st.container(key="active-case")
    settings = st.expander("Projektinställningar / Project settings", expanded=False)
    nav_slot = st.container(key="workflow-nav")
with settings:
    L = "sv" if st.radio("Språk / Language", ["Svenska", "English"], horizontal=True, key="ui_language", on_change=preserve_page_on_language_change) == "Svenska" else "en"
    st.subheader(t("country_head", L))
    COUNTRY = st.selectbox(t("country_head", L), list(PROFILES), label_visibility="collapsed",
                           format_func=lambda c: PROFILES[c]["label_sv" if L == "sv" else "label_en"],
                           help=tt("Geografisk jurisdiktion, separat från valideringsprofilen.", "Geographic jurisdiction, independent of validation profile."), key="ui_country",
                           on_change=reset_for_profile)
    validation_profile = st.selectbox(tt("Valideringsprofil", "Validation profile"),
        list(VALIDATION_PROFILES), index=list(VALIDATION_PROFILES).index(DEFAULT_VALIDATION_PROFILE),
        format_func=lambda p: VALIDATION_PROFILES[p][L], key="ui_validation_profile",
        on_change=reset_for_profile)
    st.caption(VALIDATION_PROFILES[validation_profile]["rulebook"])
    st.caption(tt("Byte av profil eller land återställer det aktiva ärendet.", "Changing profile or country resets the active case."))
    if validation_profile == "nvdb" and PROFILES[COUNTRY].get("basis"):
        st.caption(t("country_basis", L))
PROF = PROFILES[COUNTRY]
if validation_profile == "general":
    general_banner = dict(PROF, database="GIS", crs=tt("Obunden CRS", "CRS independent"))
    banner(L, general_banner)
    render_general(L, case_slot, nav_slot)
    footer(L)
    st.stop()
if COUNTRY != "SE":
    st.warning(tt("NVDB-profilen gäller Sverige. Välj Sverige för befintligt NVDB-arbetsflöde.",
                  "The NVDB profile applies to Sweden. Select Sweden for the existing NVDB workflow."))
    st.caption(tt("Nedan visas endast den tidigare landsförhandsvisningen.", "The legacy country preview below is illustrative only."))


def render_mockup():
    """Preview for countries not yet implemented – clearly labelled example results."""
    banner(L, PROF, mock=True)
    country = PROF["label_sv" if L == "sv" else "label_en"]
    st.warning(t("mock_intro", L, db=country))
    lat, lon = PROF["center"]
    k = st.columns(6)
    card(k[0], "red", t("qa_errors", L), 4)
    card(k[1], "amber", t("qa_warn", L), 2)
    card(k[2], "green", t("chg_new", L), 1)
    card(k[3], "orange", t("chg_geom", L), 1)
    card(k[4], "purple", t("chg_attr", L), 1)
    card(k[5], "rose", t("chg_removed", L), 1)
    m = folium.Map(location=[lat, lon], zoom_start=15, tiles="OpenStreetMap", control_scale=True, scroll_wheel_zoom=False)
    for lvl_, code, msg, (dy, dx) in MOCK_FINDINGS:
        col = "#d62728" if lvl_ == "fel" else "#ff9f1c"
        folium.CircleMarker([lat + dy, lon + dx], radius=8, color=col, fill=True, fill_opacity=0.85,
                            tooltip=f"{t('mock_example', L)} · {code}",
                            popup=msg.format(p=PROF["prefix"])).add_to(m)
    ch_col = {"ny": "#2ca02c", "andrad_geometri": "#ff7f0e", "andrade_egenskaper": "#8e44ad",
              "mojligt_borttagen": "#d62728"}
    for code, msg, (dy, dx) in MOCK_CHANGES:
        folium.PolyLine([[lat + dy, lon + dx], [lat + dy + 0.0006, lon + dx + 0.0011]], color=ch_col[code],
                        weight=6, tooltip=f"{t('mock_example', L)} · {msg}").add_to(m)
    render_leaflet(m, f"mock_{COUNTRY}", MAP_H, L)
    st.caption(t("mock_map_note", L, city=PROF["city"]))
    st.markdown(f"**{t('mock_findings', L)}**")
    st.dataframe(pd.DataFrame([{("Nivå" if L == "sv" else "Level"): lvl(lv), ("Kontroll" if L == "sv" else "Check"): c,
                                ("Objekt" if L == "sv" else "Feature"): f"{PROF['prefix']}-{i + 1:04d}",
                                ("Beskrivning" if L == "sv" else "Description"): msg.format(p=PROF["prefix"])}
                               for i, (lv, c, msg, _) in enumerate(MOCK_FINDINGS)]),
                 width="stretch", hide_index=True)
    st.markdown(f"**{t('mock_roadmap', L)}**")
    for item in (ROADMAP_SV if L == "sv" else ROADMAP_EN):
        st.markdown(f"- ⏳ {item}")
    st.info(t("mock_switch", L))
    footer(L)


if PROF["status"] != "aktiv":
    with st.sidebar:
        with st.expander(t("about", L)):
            st.markdown(t("about_text", L))
    render_mockup()
    st.stop()

RB = load_rulebook()
with settings:
    st.subheader(t("ref_head", L))
    ref_mode = st.radio(" ", ["demo", "upload"], format_func=lambda v: t("ref_" + v, L), key="ui_ref_mode", label_visibility="collapsed")
    REF = demo_reference()
    ref_identity = "bundled-demo"
    if ref_mode == "upload":
        up_ref = st.file_uploader(t("ref_upload", L), type=["gpkg"], help=t("ref_upload_help", L), key="refup")
        if up_ref is not None:
            data = up_ref.getvalue()
            with st.spinner("…"):
                try:
                    ref_identity = digest(data, up_ref.name)
                    REF = uploaded_reference(ref_identity, data, up_ref.name)
                except Exception as exc:
                    st.error(tt("Referensfilen kunde inte läsas", "Could not read reference file") + f": {exc}")
                    st.stop()
        else:
            st.info(tt("Ladda upp referensfilen för att fortsätta.", "Upload a reference file to continue."))
            st.stop()

    st.subheader(t("case_head", L))
    supplier = st.text_input(t("supplier", L), value=ss.get("supplier", ""), placeholder=t("supplier_ph", L), key="ui_supplier")
    officer = st.text_input(t("officer", L), value=ss.get("officer", ""), placeholder=t("officer_ph", L), key="ui_officer")
    ss.supplier, ss.officer = supplier, officer
    full_cov = st.checkbox(t("full_cov", L), value=True, help=t("full_cov_help", L), key="ui_full_cov")
    st.caption(t("about_text", L))

# ------------------------------------------------------------------ header
banner(L, PROF)

with st.expander(tt("Ladda upp dataleverans", "Upload road-data delivery"), expanded="src" not in ss):
    up = st.file_uploader(t("upload", L), help=t("upload_help", L),
                          type=["gpkg", "zip", "gml", "xml", "geojson", "json", "dxf", "dwg"], key="ui_delivery")
if up is not None:
    upload_data = up.getvalue()
    upload_id = digest(upload_data, up.name)
    if ss.get("up_id") != upload_id:
        ss.up_id = upload_id
        ss.upload_src = ("upload", up.name, upload_data)
        ss.src = ss.upload_src
elif ss.get("upload_src") is not None:
    ss.pop("upload_src", None)
    ss.pop("up_id", None)
    if ss.get("src", ("",))[0] == "upload":
        ss.pop("src", None)


QUEUE = [("demo_leverans_botkyrka.gpkg", "GeoPackage"), ("demo_leverans_botkyrka.dxf", "DXF")]


def _open_demo(fname):
    ss.src = ("demo", fname)


def render_queue():
    """Incoming datasets – the user's own upload plus the sample datasets."""
    cur = ss.get("src")
    rows = []
    uploaded = ss.get("upload_src")
    if uploaded:
        rows.append((uploaded[1], Path(uploaded[1]).suffix.upper().lstrip("."), len(uploaded[2]), None))
    for fn, fmt in QUEUE:
        rows.append((fn, fmt, (DATA / fn).stat().st_size, fn))
    with st.container(key="queue"):
        w = [3.2, 2.2, 1.3, 1.1, 1.4, 1.3]
        h = st.columns(w, vertical_alignment="center")
        for c_, lab in zip(h, [tt("Datamängd", "Dataset"), tt("Leverantör", "Supplier"), "Format",
                              tt("Storlek", "Size"), "Status", ""]):
            c_.markdown(f'<div class="gp-qh">{lab}</div>', unsafe_allow_html=True)
        for i, (fn, fmt, size, demo) in enumerate(rows):
            is_open = cur is not None and ((cur[0] == "demo" and cur[1] == fn) or (cur[0] == "upload" and demo is None))
            c = st.columns(w, vertical_alignment="center")
            area = tt("Exempeldata · Tumba/Rönninge", "Sample dataset · Tumba/Rönninge") if demo else \
                tt("Uppladdad datamängd", "Uploaded dataset")
            c[0].markdown(f'<div class="gp-qf"><b>{escape(fn)}</b><span>{area}</span></div>', unsafe_allow_html=True)
            c[1].markdown(ss.get("supplier") or tt("Exempelleverantör", "Sample supplier"))
            c[2].markdown(fmt)
            c[3].markdown(f"{size / 1024:.0f} kB")
            chip = (f'<span class="gp-chip2 open">{tt("Öppet ärende", "Open case")}</span>' if is_open else
                    f'<span class="gp-chip2 ny">{tt("Ny", "New")}</span>')
            c[4].markdown(chip, unsafe_allow_html=True)
            if demo:
                c[5].button(tt("Öppna", "Open"), key=f"q_open_{demo}", width="stretch", disabled=is_open,
                            type="secondary" if is_open else "primary", on_click=_open_demo, args=(demo,))
            else:
                c[5].button(tt("Öppna", "Open"), key="q_open_upload", width="stretch", disabled=is_open,
                            on_click=lambda: ss.update(src=ss.upload_src))


n_q = len(QUEUE) + int(ss.get("upload_src") is not None)
if "src" not in ss:
    with case_slot:
        st.caption(tt("AKTIVT ÄRENDE", "ACTIVE CASE"))
        st.write(tt("Ingen leverans vald", "No delivery selected"))
    with nav_slot:
        st.caption(tt("ARBETSFLÖDE", "WORKFLOW"))
        for idx, label in enumerate(t("tabs", L)):
            st.button(label, disabled=True, key=f"empty_step_{idx}", width="stretch")
    st.markdown(f'<div class="gp-qhead"><div class="h">{tt("Inkomna datamängder", "Incoming datasets")}</div>'
                f'<span>{n_q} {tt("väntar på kontroll", "waiting for check")}</span></div>', unsafe_allow_html=True)
    render_queue()
    st.caption(t("start_hint", L))
    footer(L)
    st.stop()
with st.expander(f'{tt("Inkomna datamängder", "Incoming datasets")} · {n_q}'):
    render_queue()

src = ss.src
if src[0] == "demo":
    fname = src[1]
    fbytes = (DATA / fname).read_bytes()
else:
    fname, fbytes = src[1], src[2]
file_key = digest(src[0], fbytes, fname)

if ss.get("file_key") != file_key:
    invalidate_intake_processing(ss)
    try:
        delivery = read_bytes(fbytes, fname)
    except (DeliveryError, ValueError, OSError, zipfile.BadZipFile) as exc:
        st.error(f"{t('read_error', L)}: {exc}")
        st.stop()
    ss.file_key = file_key
    ss.pop("intake_scope_key", None)
    ss.delivery = delivery
    ss.case = Arende.new(ss.supplier, fname, ss.officer)
    ss.pop("intake_confirm_" + file_key, None)
    ss.pop("intake_coverage_" + file_key, None)

delivery = ss.delivery
case: Arende = ss.case
if (case.leverantor, case.handlaggare) != (ss.supplier, ss.officer):
    case.revoke_approval()

case.leverantor, case.handlaggare = ss.supplier, ss.officer
# Source inventory and explicit road-network scope (NVDB route only).
confirm_key = "intake_confirm_" + file_key
coverage_key = "intake_coverage_" + file_key

def pending_intake():
    with case_slot:
        st.caption(tt("AKTIVT ÄRENDE", "ACTIVE CASE"))
        st.markdown(f"**{case.arende_id}**")
        st.caption(tt("Inväntar leveransomfattning", "Awaiting intake scope"))
    with nav_slot:
        st.caption(tt("ARBETSFLÖDE", "WORKFLOW"))
        for idx, label in enumerate(t("tabs", L)):
            st.button(label, disabled=True, key=f"pending_intake_step_{idx}", width="stretch")
    footer(L)
    st.stop()

def on_intake_layer_change():
    # Callback runs before the next render. Never keep confirmation/approval
    # when layer membership changes, even if the user later returns to it.
    ss[confirm_key] = False
    ss[coverage_key] = False
    invalidate_intake_processing(ss)

with st.expander(tt("Leveransomfattning och källinventering", "Delivery scope and source inventory"),
                 expanded=src[0] != "demo" and not ss.get(confirm_key, False)):
    st.caption(tt("Källobjekt bevaras separat. Välj endast lager som representerar vägnätet, inte linjeformiga företeelser.",
                  "Source records are retained separately. Select only layers representing the road network, not linear road features (företeelser)."))
    st.caption(f"SHA-256: {delivery.source_sha256}")
    inventory_rows = [{tt("Lager", "Layer"): r["layer"], tt("Källobjekt", "Source rows"): r["source_rows"],
                       tt("Linjer", "Eligible lines"): r["eligible_line_rows"],
                       tt("Tom/saknad geometri", "Empty/missing geometry"): r["empty_geometry_rows"] + r["missing_geometry_rows"],
                       tt("Övriga geometrier", "Other geometries"): r["nonline_rows"],
                       tt("Z-objekt", "Z rows"): r["z_rows"], "CRS": r["crs"],
                       tt("Lässtatus", "Read status"): r["read_status"]} for r in delivery.inventory]
    st.dataframe(pd.DataFrame(inventory_rows), hide_index=True, width="stretch")
    st.download_button(tt("Hämta ursprunglig leverans", "Download original delivery"), fbytes,
                       file_name=Path(fname).name, mime="application/octet-stream", on_click="ignore",
                       key="intake_original_" + file_key)
    if not delivery.layers:
        st.warning(tt("Inga läsbara, icke-tomma linjeobjekt för vägnätskontrollen. Källinventeringen kan granskas; ingen validering har utförts.",
                      "No readable non-empty line objects for road-network checks. Review the source inventory; no validation has been performed."))
        st.download_button(tt("Hämta källinventering", "Download source inventory"),
                           json.dumps({"source_sha256": delivery.source_sha256, "source_filename": fname, "layers": delivery.inventory}, ensure_ascii=False, indent=2),
                           file_name="source_inventory.json", mime="application/json", on_click="ignore")
        invalidate_intake_processing(ss)
        pending_intake()
    eligible = list(delivery.layers)
    if src[0] == "demo":
        chosen = eligible
    else:
        chosen = st.multiselect(tt("Vägnätslager för kontroll", "Road-network layers to check"), eligible,
                                default=eligible if len(eligible) == 1 else [], key="intake_layers_" + file_key,
                                on_change=on_intake_layer_change)
    scope_key = digest(file_key, chosen)
    if ss.get("intake_scope_key") != scope_key:
        invalidate_intake_processing(ss)
        ss.intake_scope_key = scope_key
    if not chosen:
        st.info(tt("Välj minst ett vägnätslager.", "Select at least one road-network layer."))
        pending_intake()
    try:
        manifest = delivery.manifest(chosen)
        raw = delivery.combined(chosen)
    except DeliveryError as exc:
        invalidate_intake_processing(ss)
        st.error(str(exc))
        pending_intake()
    if src[0] != "demo":
        confirmed = st.checkbox(tt("Jag bekräftar att valda lager är vägnät och att kontrollen gäller endast den valda 2D-vyn.",
                                   "I confirm that the selected layers are road network and that checks cover only the selected 2D view."),
                                key=confirm_key)
        complete_area = st.checkbox(tt("Bekräfta fullständig vägnätstäckning i leveransområdet för jämförelse av möjliga borttagningar.",
                                       "Confirm complete road-network coverage of the delivery area for possible-removal comparison."),
                                    key=coverage_key, disabled=manifest["partial_road_scope"])
        full_cov = bool(full_cov and complete_area and not manifest["partial_road_scope"])
    else:
        confirmed = True
    manifest["possible_removal_detection_enabled"] = bool(full_cov and confirmed)
    manifest["road_scope_confirmed"] = bool(confirmed)
    st.download_button(tt("Hämta leveransmanifest", "Download intake manifest"),
                       json.dumps(manifest, ensure_ascii=False, indent=2), file_name="intake_manifest.json",
                       mime="application/json", on_click="ignore", key="intake_manifest_" + file_key)
    st.download_button(tt("Hämta spårbarhet för arbetsrader", "Download intake row crosswalk"),
                       delivery.lineage(chosen, raw).to_csv(index=False).encode("utf-8-sig"),
                       file_name="intake_row_crosswalk.csv", mime="text/csv", on_click="ignore", key="intake_lineage_" + file_key)
    st.caption(tt("Spårbarheten gäller arbetsrader före rättning. Lokala arbets-ID är inte NVDB-OID.",
                  "The crosswalk covers working rows before correction. Local working IDs are not NVDB OIDs."))
    if not confirmed:
        invalidate_intake_processing(ss)
        pending_intake()
case.intake_manifest = manifest
intake_scope_notice = (tt("Omfattning: valda vägnätslinjer i en 2D-arbetsvy; övriga källobjekt och Z-värden är inte validerade.\n",
                          "Scope: selected road lines in a 2D working view; other source records and Z values have not been validated.\n")
                       + ", ".join(chosen) + "\n\n")
if src[0] != "demo":
    st.caption(tt("Kontrollen omfattar endast valda vägnätslinjer. Ursprunglig geometri, övriga lager och Z-värden ingår inte i den tekniska 2D-kontrollen.",
                  "Checks cover selected road lines only. Original geometry, other layers and Z values are not part of the technical 2D checks."))
    if not full_cov:
        st.caption(tt("Kontroll av möjliga borttagningar är avstängd: fullständig täckning är inte bekräftad eller omfattningen är begränsad.",
                      "Possible-removal detection is disabled: complete coverage is not confirmed or the scope is partial."))
file_key = scope_key

# ------------------------------------------------------------------ CRS + mapping (computed up-front)
crs_key = digest(file_key, ref_identity)
if ss.get("crs_key") != crs_key:
    ss.crs = detect(raw, REF.links, RB["crs_candidates"])
    ss.crs_key = crs_key
    ss.crs_choice = ss.crs["best"]
crs_info = ss.crs
if "colmap" not in ss:
    sugg = suggest_mapping(raw, RB)
    ss.suggest = sugg
    ss.colmap = {k: v["column"] for k, v in sugg.items()}
    ss.overrides = {}

run_key = digest(file_key, ref_identity, ss.crs_choice, ss.colmap, ss.overrides, full_cov)
if ss.get("run_key") != run_key:
    with st.spinner("Kontrollerar datamängden…" if L == "sv" else "Checking dataset…"):
        ss.result = run_check(raw, REF, RB, int(ss.crs_choice), ss.colmap, ss.overrides, full_cov)
    ss.run_key = run_key
    crs_problem = crs_info["status"] in ("saknas", "misstankt", "saknas_ingen_overlapp")
    case.set_checked(ss.result.summary["fel"] + (1 if crs_problem else 0))
    if len(case.logg) >= 2 and case.logg[-1][1] == case.logg[-2][1]:
        case.logg.pop()                      # same result again – keep the log clean

    ss.pop("bad_manual", None)
res = ss.result
counts = res.cmp.counts()

crs_note = None
best_name = crs_info["scores"].set_index("epsg")["namn"].get(int(ss.crs_choice), f"EPSG:{ss.crs_choice}")
if crs_info["status"] == "saknas":
    crs_note = (f"Filen saknar angivet koordinatsystem. Koordinaterna stämmer med {best_name} "
                f"(EPSG:{ss.crs_choice}). Ange koordinatsystem i datamängden.")
elif crs_info["status"] == "misstankt":
    crs_note = (f"Angivet koordinatsystem (EPSG:{crs_info['declared']}) stämmer inte med vägnätet; "
                f"koordinaterna motsvarar {best_name} (EPSG:{ss.crs_choice}).")
elif crs_info["status"] == "saknas_ingen_overlapp":
    crs_note = "Koordinatsystem saknas och referensnätet ger ingen tillförlitlig matchning. Kontrollera referensdata och koordinatsystem manuellt."
crs_note_en = None
if crs_info["status"] == "saknas":
    crs_note_en = (f"The file has no declared coordinate system. The coordinates match {best_name} "
                   f"(EPSG:{ss.crs_choice}). Declare the coordinate system in the dataset.")
elif crs_info["status"] == "misstankt":
    crs_note_en = (f"Declared coordinate system (EPSG:{crs_info['declared']}) does not match the road network; "
                   f"the coordinates correspond to {best_name} (EPSG:{ss.crs_choice}).")

elif crs_info["status"] == "saknas_ingen_overlapp":
    crs_note_en = "No declared CRS and no reliable reference-network match. Verify the reference data and CRS manually."

# ------------------------------------------------------------------ corrections state
fix = ss.get("fix")
if fix and fix["base"] != run_key:
    ss.fix = fix = None
    ss.manual = {}
active = fix["result"] if fix else res
crs_fix_text = (f"Koordinatsystem satt till {best_name} (EPSG:{ss.crs_choice}) och transformerat till "
                f"SWEREF 99 TM (EPSG:3006)") if crs_note else None
crs_open = crs_note if crs_info["status"] == "saknas_ingen_overlapp" or not (fix and fix["opts"].get("crs")) else None
n_err_orig = res.summary["fel"] + (1 if crs_note else 0)
counts = active.cmp.counts()

# ------------------------------------------------------------------ case header
n_err = active.summary["fel"] + (1 if crs_open else 0)
n_warn = active.summary["varning"]
# Include the blocking CRS diagnostic in exported QA totals, without modifying engine results.
report_errors = active.errors
if crs_open:
    report_errors = gpd.GeoDataFrame(pd.concat([active.errors, pd.DataFrame([{
        "kontroll": "koordinatsystem", "niva": "fel", "objekt": "(hela datamängden)",
        "meddelande": crs_open, "message": crs_note_en or crs_open, "geometry": None,
    }])], ignore_index=True), geometry="geometry", crs=active.errors.crs)
# Reconcile against the actual displayed result, including unresolved CRS diagnostics.
if not case.validation_completed or case.blocking_errors != n_err:
    case.set_checked(n_err)
approved = case.data_kontrollerat and n_err == 0

current = case.status
warning_label = t("warning_count", L, n=n_warn) if n_warn != 1 else t("warning_one", L)
chips = "".join(
    f'<span class="gp-step {"now" if s_ == current else ("done" if STATUSES.index(s_) < STATUSES.index(current) else "")}">'
    f'{s_ if L == "sv" else STATUS_EN[s_]}</span>' for s_ in STATUSES)
pill = (f'<span class="pill ok">✔ {tt("Registreringsklar", "Ready for registration")}{f" · {warning_label}" if n_warn else ""}</span>' if n_err == 0 else
        f'<span class="pill bad">✖ {tt("Ej registreringsklar", "Not ready")} · {n_err} {t("qa_errors", L).lower()}</span>')
sub = " · ".join(x for x in [case.leverantor, case.filnamn,
                              tt("handläggare ", "officer ") + case.handlaggare if case.handlaggare else ""] if x)
st.markdown(f'<div class="gp-title"><div><h2>{tt("Ärende", "Case")} {case.arende_id}</h2>'
            f'<div class="sub">{escape(sub)}</div><div class="gp-steps">{chips}</div></div>{pill}</div>',
            unsafe_allow_html=True)

# ------------------------------------------------------------------ stepper = navigation
if "page" not in ss:
    ss.page = 0
PAGE = ss.page
mand = {r["attr"] for rules in RB.get("mandatory", {}).values() for r in rules if r.get("level") == "fel"}
attr_ok = all(ss.colmap.get(a) for a in mand if a in RB["attributes"])
state = ["done",
         "done" if not crs_open else "warn",
         "done" if attr_ok else ("resolved" if fix and n_err == 0 else "warn"),
         "done",
         "done" if n_err == 0 else "now",
         "done" if n_err == 0 else "todo",
         "done" if approved else ("now" if n_err == 0 else "todo")]
icon = {"done": "✓\u00a0", "now": "●\u00a0", "warn": "!\u00a0", "resolved": "✓\u00a0", "todo": ""}
names = t("tabs", L)
short = (["Datamängd", "Koordinater", "Attribut", "Kontroll", "Rätta", "Förändringar", "Besked"] if L == "sv" else
         ["Dataset", "Coordinates", "Attributes", "Checks", "Fix", "Changes", "Message"])
# Stable keys (stp-0 … stp-6) so the buttons are never re-created; their look comes from CSS written here.
_top = {"done": "#1e7b47", "now": "#1d8a99", "warn": "#b54708", "resolved": "#1d8a99", "todo": "#d5dde8"}
_css = []
for i_ in range(7):
    k_ = f".st-key-stp-{i_} button"
    if i_ == PAGE:
        _css.append(f"{k_}, {k_}:hover, {k_}:focus, {k_}:focus-visible, {k_}:active "
                    f"{{background:#0f2f4f !important; color:#fff !important; border-color:#0f2f4f !important; border-left-color:{_top[state[i_]]} !important;}}"
                    f"{k_} p, {k_} span {{color:#fff !important;}}")
    else:
        _css.append(f"{k_} {{background:#fff !important; color:#1d232b !important; border-left-color:{_top[state[i_]]} !important;}}"
                    f"{k_}:hover, {k_}:focus, {k_}:focus-visible, {k_}:active {{background:#eaf2fb !important; color:#0f2f4f !important;}}"
                    f"{k_} p, {k_} span {{color:#1d232b !important;}}")
st.markdown("<style>" + "".join(_css) + "</style>", unsafe_allow_html=True)
with case_slot:
    st.caption(tt("AKTIVT ÄRENDE", "ACTIVE CASE"))
    st.markdown(f"**{case.arende_id}**")
    st.caption(case.filnamn)
    if case.leverantor:
        st.caption(case.leverantor)
with nav_slot:
    st.caption(tt("ARBETSFLÖDE", "WORKFLOW"))
    for i_, nm in enumerate(names):
        with st.container(key=f"stp-{i_}"):
            st.button(f"{icon[state[i_]]}{i_ + 1} · {short[i_]}", key=f"stepbtn_{i_}", on_click=go, args=(i_,),
                      width="stretch")
st.caption(tt(f"Arbetsflöde · Steg {PAGE + 1} av 7", f"Workflow · Step {PAGE + 1} of 7"))

# ------------------------------------------------------------------ next step + key figures
if n_err and not fix:
    nx = (tt(f"{n_err} fel hittades. De flesta kan rättas automatiskt.",
             f"{n_err} errors found. Most can be fixed automatically."),
          tt("Granska avvikelserna på kartan och tillämpa rättningarna. Varje rättning loggas med metod och källa.",
             "Review the issues on the map and apply the fixes. Every fix is logged with method and source."),
          (tt("Gå till Rätta", "Go to Fix"), 4), (tt("Visa på karta", "Show on map"), 3))
elif n_err:
    nx = (tt(f"{n_err} fel återstår efter rättning.", f"{n_err} errors remain after fixing."),
          tt("Ange värden manuellt i Rätta eller begär komplettering från leverantören.",
             "Enter values manually under Fix or ask the supplier for a completion."),
          (tt("Gå till Rätta", "Go to Fix"), 4), (tt("Skriv besked", "Write message"), 6))
elif not approved:
    nx = (tt("Inga fel kvar. Granska förändringarna och godkänn.", "No errors left. Review the changes and approve."),
          tt("Granska varningar samt nya, ändrade och möjligt borttagna vägar innan datamängden markeras som kontrollerad.",
             "Review warnings and new, changed and possibly removed roads before marking the dataset as checked."),
          (tt("Godkänn datamängden", "Approve dataset"), 6), (tt("Visa förändringar", "Show changes"), 5))
else:
    nx = (tt("Datamängden är lokalt godkänd för registreringsförslag.", "The dataset is locally approved for registration proposals."),
          tt("Ladda ned ärendepaketet och besked till leverantören.",
             "Download the case package and the message to the supplier."),
          (tt("Gå till besked", "Go to message"), 6), (tt("Visa förändringar", "Show changes"), 5))

with st.container(key="nextcard"):
    last = case.logg[-1] if case.logg else None
    nc1, nc2 = st.columns([3, 1.2], vertical_alignment="center", gap="large")
    with nc1:
        st.markdown(f'<div class="lbl">{tt("NÄSTA STEG", "NEXT STEP")}</div><div class="hd">{nx[0]}</div>'
                    f'<div class="tx">{nx[1]}</div>'
                    + (f'<div class="last">{tt("Senast", "Latest")}: <b>{last[0][-5:]}</b> &nbsp;{escape(log_text(last[1]))}</div>'
                       if last else ""), unsafe_allow_html=True)
    with nc2:
        st.button(nx[2][0], type="primary", width="stretch", on_click=go, args=(nx[2][1],), key="nx_a")
        st.button(nx[3][0], width="stretch", on_click=go, args=(nx[3][1],), key="nx_b")

kp = st.columns(6)
card(kp[0], err_tone(n_err), t("qa_errors", L), n_err, delta=(n_err - n_err_orig) if fix else None,
     delta_color="inverse")
card(kp[1], warn_tone(n_warn), t("qa_warn", L), n_warn,
     delta=(n_warn - res.summary["varning"]) if fix else None, delta_color="inverse")
card(kp[2], chg_tone(counts["ny"], "green"), t("chg_new", L), counts["ny"])
card(kp[3], chg_tone(counts["andrad_geometri"], "orange"), t("chg_geom", L), counts["andrad_geometri"])
card(kp[4], chg_tone(counts["andrade_egenskaper"], "purple"), t("chg_attr", L), counts["andrade_egenskaper"])
card(kp[5], chg_tone(counts["mojligt_borttagen"], "rose"), t("chg_removed", L), counts["mojligt_borttagen"])

if n_err == 0 and n_warn:
    st.info(tt(f"Inga blockerande fel enligt prototypens regler. {warning_label}. " + ("Varningarna kvarstår efter lokalt godkännande." if approved else "Granska varningarna före lokalt godkännande.") + " Ingen NVDB-incheckning har utförts.",
               f"No blocking errors under the prototype rules. {warning_label}. " + ("Warnings remain after local approval." if approved else "Review warnings before local approval.") + " No NVDB check-in has been performed."))
bounds = res.std.total_bounds

# ------------------------------------------------------------------ 4 QA
@st.fragment
def qa_page():
    """Map on top, issue list and issue card below. Runs as a fragment, so selecting a row
    only refreshes this section instead of the whole page."""
    errs = res.errors.copy()
    if crs_note:
        extra = pd.DataFrame([{"kontroll": "koordinatsystem", "niva": "fel", "objekt": tt("(hela datamängden)", "(whole dataset)"),
                               "meddelande": crs_note, "message": crs_note_en or crs_note, "geometry": None}])
        errs = pd.concat([extra, errs], ignore_index=True)
        errs = gpd.GeoDataFrame(errs, geometry="geometry", crs=res.errors.crs)
    if fix:
        st.caption("ℹ️ " + tt("Visar originaldatamängden. Läget efter rättning finns i steg 5.",
                              "Showing the original dataset. The state after fixing is in step 5."))
    if not len(errs):
        st.success(t("qa_none", L))
        return
    msgcol = "meddelande" if L == "sv" else "message"
    nf, nw = int((errs.niva == "fel").sum()), int((errs.niva == "varning").sum())
    ni = int((errs.niva == "info").sum())
    flt_lbl = {"alla": f'{tt("Fel och varningar", "Errors and warnings")} {nf + nw}', "fel": f'{t("qa_errors", L)} {nf}',
               "varning": f'{t("qa_warn", L)} {nw}', "info": f"Info {ni}"}
    flt = st.segmented_control(tt("Visa", "Show"), list(flt_lbl), format_func=lambda k: flt_lbl[k],
                               default="alla", key="qa_flt", label_visibility="collapsed") or "alla"
    view = (errs[errs.niva.isin(["fel", "varning"])] if flt == "alla" else errs[errs.niva == flt]).reset_index(drop=True)

    # selection from the previous run of this fragment (the table is drawn below the map)
    tkey = f"qa_list_{flt}_{run_key[:8]}"
    prev = ss.get(tkey)
    try:
        rows_ = list((prev or {}).get("selection", {}).get("rows", []))
    except Exception:
        rows_ = []
    sel_i = rows_[0] if rows_ and rows_[0] < len(view) else None

    # ---- map (stable key: the base map stays the same, only the highlight and the view change)
    def build_qa_map():
        m = base_map(bounds, REF.links)
        folium.GeoJson(to4326(res.std[["OBJEKT", "geometry"]]), name=t("map_del", L),
                       style_function=lambda f: {"color": "#1f6fd1", "weight": 2}).add_to(m)
        pts = view[view.geometry.notna() & ~view.geometry.is_empty]
        if len(pts):
            for _, r_ in to4326(pts).iterrows():
                g = r_.geometry if r_.geometry.geom_type == "Point" else r_.geometry.representative_point()
                col = {"fel": "#d62728", "varning": "#ff9f1c", "info": "#6c757d"}[r_.niva]
                folium.CircleMarker([g.y, g.x], radius=7, color=col, fill=True, fill_opacity=0.85,
                                    popup=folium.Popup(f"<b>{escape(str(r_.objekt))}</b><br>{escape(qa_message(str(r_[msgcol]), L, RB))}", max_width=280),
                                    tooltip=f"{lvl(r_.niva)}: {check_title(r_.kontroll)}").add_to(m)
        fg = folium.FeatureGroup(name=tt("Vald avvikelse", "Selected issue"))
        center, zoom = m._gp_view
        if sel_i is not None and view.iloc[sel_i].geometry is not None and not view.iloc[sel_i].geometry.is_empty:
            gsel = to4326(view.iloc[[sel_i]]).geometry.iloc[0]
            gsel = gsel if gsel.geom_type == "Point" else gsel.representative_point()
            folium.CircleMarker([gsel.y, gsel.x], radius=18, color="#0f2f4f", weight=3, fill=False).add_to(fg)
            center, zoom = (gsel.y, gsel.x), 17
        fg.add_to(m)
        folium.LayerControl(collapsed=True).add_to(m)
        m.location = list(center)
        m.options["zoom"] = zoom
        return m
    map_col, inspector_col = st.columns([2.2, 1], gap="small")
    with map_col:
        render_leaflet(build_qa_map, f"map4_{flt}", MAP_H, (run_key, L, sel_i))
        st.caption(t("map_qa_note", L))
    with inspector_col:
        if len(view):
            r = view.iloc[sel_i if sel_i is not None else 0]
            (ti_sv, ti_en), (fx_sv, fx_en), meth = CHECK_INFO.get(
                r.kontroll, ((r.kontroll, r.kontroll), ("", ""), "manual"))
            with st.container(key="inspector", height=MAP_H):
                st.markdown(
                    f'<span class="gp-chip2 {r.niva}">{lvl(r.niva)}</span> &nbsp;'
                    f'<span class="gp-muted">{escape(str(r.objekt))}</span>'
                    f'<div class="gp-insp-h">{ti_sv if L == "sv" else ti_en}</div>'
                    f'<div class="gp-insp-t">{escape(qa_message(str(r[msgcol]), L, RB))}</div>'
                    f'<div class="gp-insp-fix"><b>{tt("Föreslagen rättning", "Suggested fix")}</b><br>'
                    f'{fx_sv if L == "sv" else fx_en}<br><span class="gp-muted">{tt("Metod", "Method")}: '
                    f'{METHOD[meth][0 if L == "sv" else 1]}</span></div>', unsafe_allow_html=True)
                if meth != "none" and st.button(tt("Rätta i steg 5", "Fix in step 5"), type="primary",
                                                width="stretch", key="insp_fix"):
                    ss.page = 4
                    st.rerun()

    st.markdown(f"**{tt('Kontrollresultat', 'Validation findings')}**")
    st.caption(tt("Välj en rad för att visa avvikelsen på kartan och i inspektören.", "Select a row to show the issue on the map and in the inspector."))
    box_h = 280
    disp = pd.DataFrame({tt("Nivå", "Level"): view.niva.map(lvl),
                         tt("Avvikelse", "Issue"): view.kontroll.map(check_title),
                         tt("Objekt", "Feature"): view.objekt.astype(str)})
    st.dataframe(disp, on_select="rerun", selection_mode="single-row", hide_index=True, width="stretch",
                 height=box_h, key=tkey)


with st.container(key=f"gp-stage-{PAGE}-{run_key[:10]}"):
    st.markdown(f"#### {names[PAGE]}")
    # ------------------------------------------------------------------ 1 delivery
    if PAGE == 0:
        def build_delivery_map():
            m = base_map(bounds, REF.links)
            folium.GeoJson(to4326(res.std[["OBJEKT", "nattyp", "gatunamn", "geometry"]]), name=t("map_del", L),
                           style_function=lambda f: {"color": "#1f6fd1", "weight": 2.5},
                           tooltip=folium.GeoJsonTooltip(["OBJEKT", "nattyp", "gatunamn"])).add_to(m)
            return m
        show_map(build_delivery_map, "map1", height=MAP_H)
        st.caption(t("map_note", L))
        i1, i2, i3, i4 = st.columns(4)
        i1.markdown(f"**{t('format', L)}**  \n{delivery.fmt}")
        i2.markdown(f"**{t('declared_crs', L)}**  \n{raw.crs.to_string() if raw.crs is not None else t('none', L)}")
        i3.markdown(f"**{t('has_z', L)}**  \n{t('yes', L) if delivery.has_z else t('no', L)}")
        i4.markdown(f"**{t('layers', L)}**  \n" + "  \n".join(f"`{n_}` – {len(g_)} {t('features', L)}"
                                                                 for n_, g_ in delivery.layers.items() if n_ in chosen))
        if delivery.notes:
            with st.expander(t("notes", L)):
                for n_ in delivery.notes:
                    st.write("• " + translate_note(n_, L, RB))
        st.dataframe(raw.drop(columns="geometry").head(500), height=360, width="stretch")

    # ------------------------------------------------------------------ 2 CRS
    if PAGE == 1:
        stt = crs_info["status"]
        if stt == "saknas":
            st.warning(t("crs_missing", L, n=len(RB["crs_candidates"])))
        elif stt == "misstankt":
            st.error(t("crs_suspect", L, best=best_name))
        elif stt == "saknas_ingen_overlapp":
            st.error(t("crs_nooverlap", L))
        else:
            st.success(t("crs_ok", L))
        sc = crs_info["scores"].copy()
        opts = [int(e) for e in sc["epsg"]]
        if int(ss.crs_choice) not in opts:
            opts.append(int(ss.crs_choice))
        labels = {int(r.epsg): f"EPSG:{int(r.epsg)} – {r.namn}" for r in sc.itertuples()}
        labels.setdefault(int(ss.crs_choice), f"EPSG:{ss.crs_choice}")
        choice = st.selectbox(t("crs_choose", L), opts, index=opts.index(int(ss.crs_choice)),
                              format_func=lambda e: labels[e], key=f"crs_widget_{crs_key}",
                              on_change=set_crs_from_widget, args=(f"crs_widget_{crs_key}",))
        st.markdown(f"**{t('crs_table', L)}**")
        sc["andel_nara_referens"] = (sc["andel_nara_referens"] * 100).round(1)
        st.dataframe(sc.rename(columns={"epsg": "EPSG", "namn": "System", "rimlig_i_sverige": tt("Rimlig i Sverige", "Plausible in Sweden"),
                                        "andel_nara_referens": tt("% nära vägnätet", "% near road network"), "median_avstand_m": tt("Median avstånd (m)", "Median distance (m)")}),
                     width="stretch", hide_index=True, height=300)

    # ------------------------------------------------------------------ 3 attributes
    if PAGE == 2:
        st.write(t("attr_intro", L))
        if not attr_ok and fix and n_err == 0:
            st.caption(tt("Vissa obligatoriska källkolumner saknas. Rättningssteget har kompletterat de blockerande attributfelen; källmappningen är oförändrad.",
                          "Some mandatory source columns are missing. Corrections resolved blocking attribute errors; source mapping remains unchanged."))
        cols = [c for c in raw.columns if c not in ("geometry", "KALLA_LAGER")]
        none_lbl = None
        grid = st.columns(2)
        for i, (attr, cfg) in enumerate(RB["attributes"].items()):
            cur = ss.colmap.get(attr)
            sug = ss.suggest.get(attr, {})
            conf = f" · {t('attr_conf', L)} {sug.get('score', 0):.0%}" if sug.get("column") else ""
            label = f"{cfg['label_sv'] if L == 'sv' else cfg['label_en']} → `{cfg['nvdb_layer']}.{cfg['nvdb_field']}`{conf}"
            with grid[i % 2]:
                sel = st.selectbox(label, [none_lbl] + cols, index=(cols.index(cur) + 1) if cur in cols else 0,
                                   key=f"map_{attr}", format_func=lambda v: t("attr_none", L) if v is None else v,
                                   on_change=set_mapping_from_widget, args=(attr, f"map_{attr}"))
        st.caption("ℹ️ " + t("attr_info_speed", L))

        std_preview = apply_mapping(raw, ss.colmap, RB, ss.overrides)
        bad = unmapped_values(apply_mapping(raw, ss.colmap, RB, {}), RB)
        if bad:
            st.markdown(f"**{t('attr_unmapped', L)}**")
            st.caption(t("attr_unmapped_help", L))
            ov = {k: dict(v) for k, v in ss.overrides.items()}
            for attr, vals in bad.items():
                dom = RB["attributes"][attr]["domain"]
                for v in vals:
                    cur = ov.get(attr, {}).get(v)
                    keep = None
                    sel = st.selectbox(f"{RB['attributes'][attr]['label_sv' if L == 'sv' else 'label_en']}: '{v}'", [keep] + dom,
                                       index=(dom.index(cur) + 1) if cur in dom else 0, key=f"ov_{attr}_{v}", format_func=lambda value: t("attr_keep", L) if value is None else str(value),
                                       on_change=set_override_from_widget, args=(attr, v, f"ov_{attr}_{v}"))

        st.markdown(f"**{t('profile_head', L)}** – {t('profile_help', L)}")
        p1, p2 = st.columns(2)
        with p1:
            st.download_button(t("profile_save", L), profile_to_json(case.leverantor, ss.colmap, ss.overrides),
                               file_name=f"profil_{case.leverantor.replace(' ', '_')}.json", mime="application/json", on_click="ignore")
        with p2:
            prof = st.file_uploader(t("profile_load", L), type=["json"], key="prof")
            if prof is not None and ss.get("prof_loaded") != digest(prof.getvalue(), prof.name):
                try:
                    _, cmap, ovr = profile_from_json(prof.getvalue().decode("utf-8"))
                    if not isinstance(cmap, dict) or not isinstance(ovr, dict) or not all(isinstance(v, dict) for v in ovr.values()):
                        raise ValueError("Invalid profile structure")
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    st.error(tt("Ogiltig profil", "Invalid profile") + f": {exc}")
                    st.stop()
                ss.colmap = {k: (cmap.get(k) if cmap.get(k) in cols else None) for k in RB["attributes"]}
                ss.overrides = ovr
                for k_ in [k_ for k_ in ss.keys() if isinstance(k_, str) and k_.startswith(("map_", "ov_"))]:
                    del ss[k_]
                ss.prof_loaded = digest(prof.getvalue(), prof.name)
                st.rerun()
        with st.expander(t("preview", L)):
            show_cols = ["OBJEKT"] + list(RB["attributes"].keys())
            st.dataframe(std_preview[show_cols].head(300), width="stretch", height=300)

    if PAGE == 3:
        qa_page()

    # ------------------------------------------------------------------ 5 fix
    if PAGE == 4:
        st.write(t("fix_intro", L))
        prev = (fix or {}).get("opts", {})
        cnt = res.errors["kontroll"].value_counts().to_dict() if len(res.errors) else {}

        def _lbl(key, *checks, **kw):
            n = sum(cnt.get(c, 0) for c in checks)
            return t(key, L, **kw) + (f"  ·  **{n}**" if n else "")

        with st.form(key="gp_correction_form_" + run_key[:12] + "_" + str(ss.get("fix_revision", 0)), clear_on_submit=False):
            st.markdown(f"**{t('fix_auto', L)}**")
            ca, cb = st.columns(2, gap="medium")
            with ca:
                o_crs = st.checkbox(t("fix_crs", L, name=best_name, epsg=ss.crs_choice) + ("  ·  **1**" if crs_note else ""),
                                    value=prev.get("crs", True) if crs_info["status"] != "saknas_ingen_overlapp" else False,
                                    disabled=crs_note is None or crs_info["status"] == "saknas_ingen_overlapp", key=f"fixopt_o_crs_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_clean = st.checkbox(_lbl("fix_clean", "spik", "dubbla_brytpunkter"), value=prev.get("clean_vertices", True), key=f"fixopt_o_clean_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_dup = st.checkbox(_lbl("fix_dup", "dubblett"), value=prev.get("remove_duplicates", True), key=f"fixopt_o_dup_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_over = st.checkbox(_lbl("fix_over", "overshoot"), value=prev.get("trim_overshoots", True), key=f"fixopt_o_over_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_gap = st.checkbox(_lbl("fix_gap", "glapp"), value=prev.get("snap_gaps", True), key=f"fixopt_o_gap_{run_key[:12]}_{ss.get('fix_revision', 0)}")
            with cb:
                o_short = st.checkbox(_lbl("fix_short", "kort_lank"), value=prev.get("remove_short", True), key=f"fixopt_o_short_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_node = st.checkbox(_lbl("fix_node", "korsning_utan_nod"), value=prev.get("node_crossings", False), key=f"fixopt_o_node_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_nvdb = st.checkbox(_lbl("fix_nvdb", "saknat_attribut", "ogiltigt_varde", "saknat_attribut_helt"),
                                     value=prev.get("fill_from_nvdb", True), key=f"fixopt_o_nvdb_{run_key[:12]}_{ss.get('fix_revision', 0)}")
                o_inh = st.checkbox(t("fix_inherit", L), value=prev.get("inherit_from_neighbour", False), key=f"fixopt_o_inh_{run_key[:12]}_{ss.get('fix_revision', 0)}")
            st.divider()
            st.markdown(f"**{t('fix_manual', L)}**")
            st.caption(t("fix_manual_help", L))
            base_for_manual = fix["result"] if fix else res
            cand = manual_candidates(base_for_manual.errors, base_for_manual.std, RB).reindex(columns=["objekt", "attribut", "problem", "nuvarande", "nytt_varde"])
            manual = ss.get("manual", {}) or {}
            for (o_, a_), v_ in manual.items():
                hit = (cand["objekt"] == o_) & (cand["attribut"] == a_) if len(cand) else None
                if hit is not None and hit.any():
                    cand.loc[hit, "nytt_varde"] = v_
                else:
                    cand = pd.concat([cand, pd.DataFrame([{"objekt": o_, "attribut": a_, "problem": "(manuellt angivet)",
                                                           "nuvarande": "", "nytt_varde": v_}])], ignore_index=True)
            if len(cand):
                cand["problem"] = cand["problem"].map(lambda v: qa_message(v, L, RB))
                edited = st.data_editor(cand, hide_index=True, width="stretch",
                                        column_order=["objekt", "attribut", "nytt_varde", "nuvarande", "problem"],
                                        column_config={
                                            "objekt": st.column_config.TextColumn(tt("Objekt", "Feature"), width="small"),
                                            "attribut": st.column_config.TextColumn(tt("Attribut", "Attribute"), width="medium"),
                                            "nytt_varde": st.column_config.TextColumn(tt("Nytt värde (redigera)", "New value (edit)"), width="medium"),
                                            "nuvarande": st.column_config.TextColumn(tt("Nuvarande", "Current"), width="small"),
                                            "problem": st.column_config.TextColumn(tt("Problem", "Issue"), width="large"),
                                        }, disabled=["objekt", "attribut", "problem", "nuvarande"],
                                        key="ed_" + digest(run_key, ss.get("fix_revision", 0), L, cand.to_json()))
                for a_ in sorted(set(cand["attribut"])):
                    dom = RB["attributes"][a_].get("domain")
                    if dom:
                        st.caption(f"{t('fix_allowed', L)} – {RB['attributes'][a_]['label_sv' if L == 'sv' else 'label_en']}: {', '.join(map(str, dom))}")
            else:
                edited = cand
                st.caption("—")

            apply_clicked = st.form_submit_button(t("fix_apply", L), type="primary", width="stretch")
        reset_clicked = st.button(t("fix_reset", L), width="content", disabled=fix is None, key="fix_reset_button")
        if reset_clicked:
            ss.fix = None
            ss.manual = {}
            ss.bad_manual = []

            case.set_checked(n_err_orig)
            ss.fix_revision = ss.get("fix_revision", 0) + 1
            case.log("Rättningar återställda")
            st.rerun()
        if apply_clicked:
            new_manual, bad_manual = {}, []
            for r_ in (edited.itertuples() if len(edited) else []):
                v_ = str(r_.nytt_varde).strip() if r_.nytt_varde is not None else ""
                if not v_ or v_ == "nan":
                    continue
                if _value_matches(RB["attributes"][r_.attribut], v_) is None:
                    bad_manual.append(f"{r_.objekt}: {RB['attributes'][r_.attribut]['label_sv' if L == 'sv' else 'label_en']} = '{v_}'")
                    continue
                new_manual[(r_.objekt, r_.attribut)] = v_
            opts = FixOptions(clean_vertices=o_clean, remove_duplicates=o_dup, trim_overshoots=o_over, snap_gaps=o_gap,
                              remove_short=o_short, node_crossings=o_node, fill_from_nvdb=o_nvdb,
                              inherit_from_neighbour=o_inh, manual=new_manual)
            with st.spinner("Rättar och kontrollerar igen…" if L == "sv" else "Fixing and re-checking…"):
                fixed_std, flog = apply_fixes(res.std, REF, res.cmp, RB, opts, res.aoi)
                if o_crs and crs_note:
                    crs_row = gpd.GeoDataFrame([{"objekt": "(hela datamängden)", "atgard": "koordinatsystem satt",
                                                 "beskrivning": crs_fix_text, "fore": "saknas" if crs_info["declared"] is None
                                                 else f"EPSG:{crs_info['declared']}", "efter": "EPSG:3006",
                                                 "metod": "automatisk", "geometry": None}], geometry="geometry", crs=flog.crs)
                    flog = gpd.GeoDataFrame(pd.concat([crs_row, flog], ignore_index=True), geometry="geometry", crs=flog.crs)
                fixed_res = check_std(fixed_std, REF, RB, full_cov, res.aoi)
            opt_dict = {"crs": o_crs, "clean_vertices": o_clean, "remove_duplicates": o_dup, "trim_overshoots": o_over,
                        "snap_gaps": o_gap, "remove_short": o_short, "node_crossings": o_node, "fill_from_nvdb": o_nvdb,
                        "inherit_from_neighbour": o_inh}
            ss.fix_revision = ss.get("fix_revision", 0) + 1
            ss.fix = {"base": run_key, "result": fixed_res, "log": flog, "opts": opt_dict}
            ss.manual = new_manual
            ss.bad_manual = bad_manual
            remaining = fixed_res.summary["fel"] + (1 if crs_note and (not o_crs or crs_info["status"] == "saknas_ingen_overlapp") else 0)
            case.log(f"Rättningar tillämpade: {len(flog)} ändringar, {remaining} fel kvar")
            case.set_checked(remaining)

            st.rerun()
        for bm in ss.get("bad_manual", []) or []:
            st.warning(("Ogiltigt manuellt värde, ignorerat: " if L == "sv" else "Invalid manual value, ignored: ") + bm)

        if not fix:
            st.info(t("fix_none_yet", L))
        else:
            st.divider()
            k1, k2, k3, k4 = st.columns(4)
            card(k1, err_tone(n_err_orig), f"{t('qa_errors', L)} – {t('fix_before', L)}", n_err_orig)
            card(k2, err_tone(n_err), f"{t('qa_errors', L)} – {t('fix_after', L)}", n_err, delta=n_err - n_err_orig,
                 delta_color="inverse")
            card(k3, "blue", t("fix_log", L), len(fix["log"]))
            card(k4, warn_tone(active.summary["varning"]), f"{t('qa_warn', L)} – {t('fix_after', L)}",
                 active.summary["varning"])
            if n_err == 0:
                st.success(tt("Inga blockerande fel enligt prototypens regler.", "No blocking errors under the prototype rules."))
            flog = fix["log"]
            def build_fix_map():
                m = base_map(active.std.total_bounds, REF.links)
                folium.GeoJson(to4326(active.std[["OBJEKT", "geometry"]]), name=t("map_del", L),
                               style_function=lambda f_: {"color": "#1f6fd1", "weight": 2}).add_to(m)
                colors = {"automatisk": "#2ca02c", "från NVDB": "#1f77b4", "manuell": "#8e44ad", "antagande": "#8e44ad",
                          "kräver manuell åtgärd": "#d62728"}
                pts = flog[flog.geometry.notna()]
                if len(pts):
                    for _, r_ in to4326(pts).iterrows():
                        g_ = r_.geometry if r_.geometry.geom_type == "Point" else r_.geometry.representative_point()
                        folium.CircleMarker([g_.y, g_.x], radius=7, color=colors.get(r_.metod, "#555"), fill=True,
                                            fill_opacity=0.85, tooltip=f"{escape(str(r_.objekt))}: {escape(translate_note(r_.atgard, L, RB))}",
                                            popup=folium.Popup(f"<b>{escape(str(r_.objekt))}</b><br>{escape(translate_note(r_.beskrivning, L, RB))}", max_width=280)).add_to(m)
                return m
            show_map(build_fix_map, "map_fix", height=MAP_H)
            st.caption(t("fix_map_note", L))
            if L == "en":
                st.caption("NVDB domain values and source identifiers retain their original Swedish wording; exported field names remain unchanged.")
            st.markdown(f"**{t('fix_log', L)}**")
            st.dataframe(display_fix_log(flog.drop(columns="geometry"), L, RB).rename(columns=(
                {"objekt": "Objekt", "atgard": "Åtgärd", "beskrivning": "Beskrivning", "fore": "Före",
                 "efter": "Efter", "metod": "Metod"} if L == "sv" else
                {"objekt": "Feature", "atgard": "Action", "beskrivning": "Description", "fore": "Before",
                 "efter": "After", "metod": "Method"})), width="stretch", hide_index=True, height=360)
            rem = report_errors[report_errors.niva != "info"] if len(report_errors) else report_errors
            if len(rem):
                st.markdown(f"**{t('fix_remaining', L)}**")
                msgcol = "meddelande" if L == "sv" else "message"
                st.dataframe(pd.DataFrame({tt("Nivå", "Level"): rem.niva.map(lvl),
                                           tt("Kontroll", "Check"): rem.kontroll.map(check_title),
                                           tt("Objekt", "Feature"): rem.objekt,
                                           tt("Beskrivning", "Description"): rem[msgcol].map(lambda v: qa_message(v, L, RB))}),
                             width="stretch", hide_index=True)
            notice = correction_notice(case, flog, active.errors, crs_fix_text if fix["opts"].get("crs") else None, REF.name,
                                       lang=L, rulebook=RB, crs_open=(crs_open if L == "sv" else crs_note_en if crs_open else None))
            notice = intake_scope_notice + notice
            qtext_fix = qa_json(case, report_errors, counts, {"angivet": crs_info["declared"], "valt": int(ss.crs_choice),
                                                              "status": "rattat" if fix["opts"].get("crs") and not crs_open else crs_info["status"]},
                                ss.colmap)
            st.download_button(t("fix_download", L), cached_export("corrected", (run_key, ss.get("fix_revision", 0), notice, qtext_fix),
                               lambda: corrected_package(case, active.std, flog, active.cmp, notice, qtext_fix)),
                               file_name=f"{case.arende_id}_rattad_leverans.zip", mime="application/zip",
                               help=t("fix_download_help", L), type="primary", on_click="ignore")

    # ------------------------------------------------------------------ 6 changes
    if PAGE == 5:
        if fix:
            st.caption("🛠 " + t("fix_active", L))
        f = active.cmp.features
        def build_changes_map():
            m = base_map(bounds, REF.links)
            same = f[(f.status == "befintlig") & (f.n_andringar == 0)]
            if len(same):
                folium.GeoJson(to4326(same[["OBJEKT", "geometry"]]), name=t("chg_same", L),
                               style_function=lambda x: {"color": "#7d8793", "weight": 2}).add_to(m)
            styles = {"ny": "#2ca02c", "andrad_geometri": "#ff7f0e"}
            for stt, colr in styles.items():
                sub = f[f.status == stt]
                if len(sub):
                    folium.GeoJson(to4326(sub[["OBJEKT", "status", "gatunamn", "geometry"]].fillna("")),
                                   name=STATUS_LABEL[stt][0 if L == "sv" else 1],
                                   style_function=lambda x, c=colr: {"color": c, "weight": 6},
                                   tooltip=folium.GeoJsonTooltip(["OBJEKT", "status", "gatunamn"])).add_to(m)
            attr = f[(f.status == "befintlig") & (f.n_andringar > 0)]
            if len(attr):
                folium.GeoJson(to4326(attr[["OBJEKT", "andringar", "geometry"]]), name=t("chg_attr", L),
                               style_function=lambda x: {"color": "#8e44ad", "weight": 6},
                               tooltip=folium.GeoJsonTooltip(["OBJEKT", "andringar"])).add_to(m)
            if len(active.cmp.removed):
                folium.GeoJson(to4326(active.cmp.removed[["ELEMENT_ID", "gatunamn", "geometry"]].fillna("")),
                               name=t("chg_removed", L),
                               style_function=lambda x: {"color": "#d62728", "weight": 6, "dashArray": "8 6"},
                               tooltip=folium.GeoJsonTooltip(["ELEMENT_ID", "gatunamn"])).add_to(m)
            return m
        show_map(build_changes_map, "map5", height=MAP_H)
        st.caption(t("map_cmp_note", L))
        st.markdown(f"**{t('chg_table', L)}**")
        diff = f[(f.status != "befintlig") | (f.n_andringar > 0) | f.andringar.str.contains("Hastighet")].copy()
        diff["status"] = diff.status.map(lambda s: STATUS_LABEL[s][0 if L == "sv" else 1])
        st.dataframe(diff[["OBJEKT", "status", "andel_matchad", "element_ids", "andringar"]].rename(columns=(
            {"OBJEKT": "Objekt", "status": "Status", "andel_matchad": "Andel på befintlig länk",
             "element_ids": "Referenslänkar (ELEMENT_ID)", "andringar": "Ändringar"} if L == "sv" else
            {"OBJEKT": "Feature", "status": "Status", "andel_matchad": "Share on existing link",
             "element_ids": "Reference links (ELEMENT_ID)", "andringar": "Changes"})),
                     width="stretch", hide_index=True)
        if len(active.cmp.removed):
            st.markdown(f"**{t('chg_removed_table', L)}**")
            st.dataframe(active.cmp.removed.drop(columns="geometry"), width="stretch", hide_index=True)

    # ------------------------------------------------------------------ 7 registration + message
    if PAGE == 6:
        if fix:
            st.caption("🛠 " + t("fix_active", L))
        st.write(t("reg_intro", L))
        status_cols = st.columns(3)
        status_cols[0].metric(t("validation_status", L), t("validation_done", L))
        status_cols[1].metric(t("readiness_status", L), t("ready_yes" if n_err == 0 else "ready_no", L))
        status_cols[2].metric(t("officer_status", L), t("approval_yes" if approved else "approval_no", L))
        st.caption(t("local_status_note", L))
        reg = active.cmp.registration
        hide = st.checkbox(t("reg_hide_same", L), value=True)
        view = reg[reg.atgard != "oförändrad"] if hide and len(reg) else reg
        view = registration_view(view, L, RB)
        st.caption(tt("Registreringsförslag – ingen anslutning till NVDB:s produktionssystem. Ärendestatus är simulerad.",
                      "Registration proposals only – no connection to NVDB production systems. Case statuses are simulated."))
        st.dataframe(view, width="stretch", hide_index=True, height=300)

        if fix:
            letter = correction_notice(case, fix["log"], active.errors, crs_fix_text if fix["opts"].get("crs") else None,
                                       REF.name, lang=L, rulebook=RB,
                                       crs_open=(crs_open if L == "sv" else crs_note_en if crs_open else None))
            st.markdown(f"**{t('letter_fix_head', L)}**")
        else:
            letter = completion_letter(case, res.errors, crs_note if L == "sv" else crs_note_en, counts, res.cmp.removed, REF.name,
                                       lang=L, rulebook=RB)
            st.markdown(f"**{t('letter_head', L) if n_err else t('letter_ok_head', L)}**")
        letter = intake_scope_notice + letter
        if L == "en":
            st.caption("English correspondence is a draft. Official NVDB product names, domain values and exported field names remain Swedish. Switch to Swedish for the Swedish supplier draft.")
        letter_token = digest(run_key, ss.get("fix_revision", 0), case.leverantor, case.handlaggare, date.today().isoformat(), L)
        letter_key = "letter_" + letter_token
        saved = ss.get("letter_drafts", {}).get(L)
        letter_edit = st.text_area(t("letter_help", L), value=saved[1] if saved and saved[0] == letter_token else letter,
                                   height=420, key=letter_key, on_change=store_letter_draft, args=(L, letter_token, letter_key))
        qtext = qa_json(case, report_errors, counts, {"angivet": crs_info["declared"], "valt": int(ss.crs_choice),
                                                    "status": "rattat" if fix and fix["opts"].get("crs") and not crs_open else crs_info["status"]}, ss.colmap)
        d1, d2, d3 = st.columns(3)
        with d1:
            st.download_button(t("dl_letter", L), letter_edit.encode("utf-8"),
                               file_name=f"{case.arende_id}_komplettering.txt", mime="text/plain",
                               width="stretch", on_click="ignore")
        with d2:
            pkg = cached_export("case", (run_key, ss.get("fix_revision", 0), letter_edit, qtext),
                                lambda: export_package(case, active.std, report_errors, active.cmp, letter_edit, qtext))
            st.download_button(t("dl_package", L), pkg, file_name=f"{case.arende_id}_arende.zip",
                               mime="application/zip", help=t("dl_package_help", L), width="stretch", on_click="ignore")
        with d3:
            st.button(t("approve", L), disabled=n_err > 0 or approved, width="stretch", on_click=approve_case, key="approve_case")
        if n_err > 0:
            st.caption("🔒 " + t("approve_blocked", L, n=n_err))
        if approved:
            st.success(tt("Markerad som kontrollerad lokalt i prototypen. Ingen NVDB-incheckning har utförts.",
                          "Marked as checked locally in the prototype. No NVDB check-in has been performed."))
        with st.expander("Logg" if L == "sv" else "Log"):
            for ts, txt in case.logg:
                st.write(f"`{ts}` {log_text(txt)}")

footer(L)
