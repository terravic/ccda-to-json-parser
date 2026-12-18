"""
Self-Contained Interactive HTML5 Dashboard Generator for HL7 C-CDA to JSON Parser.

Implements the visual, structural, typographic, theme, and visualization
specifications defined in DESIGN.md:
- Typography: DM Sans (UI), Instrument Serif (display), IBM Plex Mono (tabular-nums)
- Light, Dark, and System theme tokens with segmented theme selector
  (#theme-btn-light, #theme-btn-dark, #theme-btn-system) and host environment fallback
- Single-level bento-style grid layout partitioned by 1px solid borders (zero nested cards,
  zero multi-stop CSS surface gradients)
- Semantic Data Visualization Palette (#0D9488, #D97706, #4F46E5, #059669, #E11D48)
- 2D Quantitative Clinical Biomarker Plot, Section x Terminology Concentration Heatmap,
  Interactive Relationship Node Map (SVG pan/zoom), and Structural Data Diagram
  (interactive 3D molecular and C-CDA schema topology viewer)
- Live incremental state updates and optional Server-Sent Events (SSE) without resetting
  scroll position, active tabs, SVG pan/zoom, or 3D camera orientation.
"""

from dataclasses import dataclass
import html
import itertools
import json
import math
import os
import re
import subprocess
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .dashboard_spec import MAPPING_SECTIONS, MOLECULAR_LIBRARY, VOCABULARY_REGISTRY
from .parser import (
    MEDICATION_SECTION_KEYS,
    PROBLEM_SECTION_KEYS,
    collect_panel_items,
    collect_section_items,
    parse_ccda,
)
from .utils.code_utils import (
    PLACEHOLDER_DOC_CODE,
    SNOMED_CT_OID,
    US_REALM_HEADER_OID,
    parse_finite_float,
)
from .utils.date_utils import is_valid_iso_date_or_ts as _is_iso_date_or_ts
from .utils.xml_utils import CCDA_FILE_EXTENSIONS, decode_xml_bytes, has_template_id

# Standard adult physiological reference intervals used when C-CDA Vital Signs omit <referenceRange>
DEFAULT_VITAL_RANGES: Dict[str, Tuple[float, float]] = {
    "8480-6": (90.0, 120.0),   # Systolic BP mm[Hg]
    "8462-4": (60.0, 80.0),    # Diastolic BP mm[Hg]
    "8867-4": (60.0, 100.0),   # Heart rate /min
    "9279-1": (12.0, 20.0),    # Respiratory rate /min
    "8310-5": (36.1, 37.2),    # Body temperature Cel (or 97-99 degF adjusted below)
    "2708-6": (95.0, 100.0),   # Oxygen saturation %
    "59408-5": (95.0, 100.0),  # SpO2 Pulse oximetry %
    "39156-5": (18.5, 24.9),   # BMI kg/m2
}

# Semantic Data Visualization Palette (DESIGN.md Section 5)
_COLOR_TEAL = "#0D9488"
_COLOR_AMBER = "#D97706"
_COLOR_INDIGO = "#4F46E5"
_COLOR_EMERALD = "#059669"
_COLOR_CRIMSON = "#E11D48"

_ABNORMAL_INTERP_CODES = frozenset({"H", "HH", "L", "LL", "A", "AA"})
_HEATMAP_ROWS: Tuple[str, ...] = (
    "Header",
    "Allergies",
    "Medications",
    "Problems",
    "Vital Signs",
    "Lab Results",
    "Immunizations",
    "Procedures & Visits",
)
_VOCAB_KEYS: Tuple[str, ...] = tuple(reg["key"] for reg in VOCABULARY_REGISTRY)
_RX_MOL_ALIAS: Dict[str, str] = {"259255": "617314"}  # Atorvastatin RxNorm variant -> canonical 3D structure
_HUB_PROBLEMS = "hub_problems"
_HUB_MEDS = "hub_meds"
_HUB_ALLERGIES = "hub_allergies"
_HUB_VITALS_LABS = "hub_vitals_labs"
_HUB_PROCS_IMM = "hub_procs_imm"

_CLINICAL_LABEL_STRIP_RE = re.compile(r"\s*\[.*?\]|\s+in\s+(Blood|Serum|Plasma|Arterial blood).*$")
_CLINICAL_LABEL_REPLACEMENTS: Tuple[Tuple[str, str], ...] = (
    ("systolic blood pressure", "Systolic BP"),
    ("diastolic blood pressure", "Diastolic BP"),
    ("body mass index (bmi)", "Body Mass Index"),
    ("natriuretic peptide.b prohormone n-terminal", "NT-proBNP"),
    ("troponin t.cardiac", "Cardiac Troponin T"),
    ("hematocrit of blood", "Hematocrit"),
    ("hemoglobin a1c/hemoglobin.total", "Hemoglobin A1c"),
    ("sulfonamide antibacterial", "Sulfonamides"),
    ("outpatient consultation, moderate-high complexity", "Outpatient Consult"),
    ("electrocardiogram, routine ecg with at least 12 leads", "12-Lead ECG"),
    ("external electrocardiographic recording", "Ambulatory ECG"),
    ("computed tomography, abdomen and pelvis", "CT Abdomen/Pelvis"),
    ("introduction of needle or intracatheter, vein", "IV Catheterization"),
    ("laparoscopy, abdomen, peritoneum, and omentum", "Diagnostic Laparoscopy"),
    ("influenza, seasonal, injectable, preservative free", "Influenza Vaccine"),
    ("influenza, injectable, madin darby canine kidney", "Influenza Vaccine"),
)

_GSETTINGS_THEME_CACHE: Dict[Tuple[str, str, str], Tuple[float, Optional[str]]] = {}
_GSETTINGS_CACHE_TTL_SEC = 30.0
_GSETTINGS_CACHE_MAX_SIZE = 16
_GSETTINGS_THEME_CMDS: Tuple[List[str], ...] = (
    ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
    ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
)


def _parse_theme_keyword(text: str) -> Optional[str]:
    low = text.lower()
    if "dark" in low:
        return "dark"
    if "light" in low:
        return "light"
    return None


def _detect_kde_theme() -> Optional[str]:
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    kde_cfg = os.path.join(config_home, "kdeglobals")
    try:
        with open(kde_cfg, "r", encoding="utf-8", errors="ignore") as kf:
            for line in kf:
                stripped = line.strip()
                if not stripped.startswith("ColorScheme="):
                    continue
                detected = _parse_theme_keyword(stripped.split("=", 1)[1])
                if detected:
                    return detected
    except OSError:
        return None
    return None


def _detect_gsettings_theme() -> Optional[str]:
    session_key = (
        os.environ.get("DISPLAY", ""),
        os.environ.get("WAYLAND_DISPLAY", ""),
        os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""),
    )
    if not any(session_key):
        return None

    now = time.monotonic()
    cached = _GSETTINGS_THEME_CACHE.get(session_key)
    if cached and (now - cached[0]) < _GSETTINGS_CACHE_TTL_SEC:
        return cached[1]

    detected: Optional[str] = None
    for cmd in _GSETTINGS_THEME_CMDS:
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=1.5,
            )
        except Exception:
            continue
        if res.returncode == 0:
            detected = _parse_theme_keyword(res.stdout)
            if detected:
                break

    if len(_GSETTINGS_THEME_CACHE) >= _GSETTINGS_CACHE_MAX_SIZE:
        expired = [k for k, (ts, _) in _GSETTINGS_THEME_CACHE.items() if (now - ts) >= _GSETTINGS_CACHE_TTL_SEC]
        for k in expired:
            _GSETTINGS_THEME_CACHE.pop(k, None)
        if len(_GSETTINGS_THEME_CACHE) >= _GSETTINGS_CACHE_MAX_SIZE:
            _GSETTINGS_THEME_CACHE.clear()
    _GSETTINGS_THEME_CACHE[session_key] = (now, detected)
    return detected


def detect_host_system_theme() -> str:
    """
    Detect host desktop appearance preference ('light' or 'dark') from
    standard environment and desktop settings as a fallback for headless webviews.
    Honors explicit light/dark env overrides, XDG_CONFIG_HOME, and guards/caches gsettings.
    """
    try:
        gtk_theme = _parse_theme_keyword(os.environ.get("GTK_THEME", "").strip())
        if gtk_theme:
            return gtk_theme

        colorfgbg = os.environ.get("COLORFGBG", "").strip()
        if ";" in colorfgbg:
            bg_code = colorfgbg.rsplit(";", 1)[-1].strip()
            if bg_code.isascii() and bg_code.isdigit():
                bg_num = int(bg_code)
                return "dark" if (bg_num == 8 or 0 <= bg_num <= 6) else "light"

        if sys.platform.startswith("linux"):
            kde_theme = _detect_kde_theme()
            if kde_theme:
                return kde_theme
            gsettings_theme = _detect_gsettings_theme()
            if gsettings_theme:
                return gsettings_theme
    except Exception:
        pass

    return "light"


def _dedup(items: List[str]) -> List[str]:
    return list(dict.fromkeys(item for item in items if item))


def _extract_problem_concept(p: Dict[str, Any]) -> Dict[str, Any]:
    prob = p.get("problem")
    if isinstance(prob, dict) and (prob.get("code") or prob.get("display_name")):
        return prob
    for rel in p.get("relationships") or []:
        val = rel.get("value")
        if isinstance(val, dict) and (val.get("code") or val.get("display_name")):
            return val
    return prob if isinstance(prob, dict) else {}


def _extract_encounter_concept(en: Dict[str, Any]) -> Dict[str, Any]:
    ec = en.get("encounter_type") or en.get("encounter")
    return ec if isinstance(ec, dict) else {}


def _format_mrn_badge(mrn: str) -> str:
    m = (mrn or "").strip()
    if not m or m.lower() == "unspecified":
        return "ID Unspecified"
    if m.upper().startswith("MRN"):
        return m
    return f"ID {m}"


def _clean_clinical_label(label: str, max_len: int = 24) -> str:
    s = _CLINICAL_LABEL_STRIP_RE.sub("", label or "").strip()
    s_low = s.lower()
    for src, dst in _CLINICAL_LABEL_REPLACEMENTS:
        if s_low.startswith(src):
            s = dst
            break
    if len(s) <= max_len:
        return s
    # Truncate cleanly on a word boundary if still exceeding max_len
    cut = s[: max_len - 3].rsplit(" ", 1)[0]
    if len(cut) >= max_len // 2:
        return cut.rstrip(",;:") + "..."
    return s[: max_len - 3].rstrip() + "..."


def _format_observation_value(val_d: Any, missing_label: str) -> str:
    if isinstance(val_d, dict):
        raw_val = val_d.get("value")
        return (
            val_d.get("formatted")
            or val_d.get("display_name")
            or (str(raw_val) if raw_val is not None else None)
            or val_d.get("null_flavor")
            or missing_label
        )
    if val_d is not None:
        return str(val_d)
    return missing_label


def _extract_date_point(eff_time: Any, default: str = "-") -> str:
    if isinstance(eff_time, dict):
        for key in ("low", "center", "high"):
            bound = eff_time.get(key)
            if isinstance(bound, str) and bound.strip():
                return bound
        nf = eff_time.get("null_flavor")
        if nf:
            return str(nf)
        return default
    return str(eff_time) if eff_time else default


def _extract_allergy_summary(allergy: Dict[str, Any]) -> Tuple[List[str], List[str], str]:
    sub = allergy.get("substance") or {}
    nf = sub.get("null_flavor")
    rxs = allergy.get("reactions") or []
    rx_names = [
        name
        for r in rxs
        if (name := (r.get("reaction") or {}).get("display_name"))
    ]
    sev_names = [
        name
        for r in rxs
        if (name := (r.get("severity") or {}).get("display_name"))
    ]
    top_sev = allergy.get("severity")
    if not sev_names and isinstance(top_sev, dict) and top_sev.get("display_name"):
        sev_names.append(top_sev["display_name"])

    sev_low = ", ".join(sev_names).lower()
    if "severe" in sev_low or any("anaphylaxis" in name.lower() for name in rx_names):
        state = "critical"
    elif "moderate" in sev_low or nf:
        state = "warning"
    else:
        state = "nominal"
    return rx_names, sev_names, state


@dataclass(frozen=True)
class _DocumentContext:
    meta: Dict[str, Any]
    patient: Dict[str, Any]
    summary: Dict[str, Any]
    sections: Dict[str, Any]
    filename: str
    patient_name: str
    dob: str
    gender: str
    primary_mrn: str
    doc_title: str
    doc_date: str
    doc_id_obj: Dict[str, Any]
    doc_id: str
    doc_type: Dict[str, Any]
    doc_loinc: str
    doc_loinc_name: str
    template_ids: List[str]
    allergies: List[Dict[str, Any]]
    medications: List[Dict[str, Any]]
    problems: List[Dict[str, Any]]
    vitals: List[Dict[str, Any]]
    labs: List[Dict[str, Any]]
    immunizations: List[Dict[str, Any]]
    encounters: List[Dict[str, Any]]
    procedures: List[Dict[str, Any]]
    social_history: List[Dict[str, Any]]


def _build_terminology_heatmap(ctx: _DocumentContext) -> Tuple[List[Dict[str, Any]], Dict[str, Any], int, List[str]]:
    matrix_codes: Dict[str, Dict[str, List[str]]] = {
        row: {vk: [] for vk in _VOCAB_KEYS} for row in _HEATMAP_ROWS
    }
    null_flavor_events: List[str] = []

    def record_code(row_label: str, vkey: str, code_val: Optional[str], disp: Optional[str]) -> None:
        if not code_val:
            return
        matrix_codes[row_label][vkey].append(f"{code_val} ({disp})" if disp else str(code_val))

    if ctx.doc_type.get("code") and ctx.doc_type.get("code") != PLACEHOLDER_DOC_CODE:
        record_code("Header", "loinc", ctx.doc_type.get("code"), ctx.doc_type.get("display_name") or "Document Type")

    for allergy in ctx.allergies:
        sub = allergy.get("substance") or {}
        if sub.get("null_flavor"):
            null_flavor_events.append(f"Allergy substance nullFlavor={sub.get('null_flavor')}")
        sc = sub.get("code")
        if sc:
            cs = (sub.get("code_system_name") or "").upper()
            vkey = "rxnorm" if ("RXNORM" in cs or (not cs and str(sc).isdigit() and len(str(sc)) <= 7)) else "snomed"
            record_code("Allergies", vkey, sc, sub.get("display_name") or "Substance")

        atype = allergy.get("allergy_type") or {}
        if atype.get("code") and atype.get("code") != "ASSERTION":
            atype_cs = (atype.get("code_system_name") or "").upper()
            atype_oid = atype.get("code_system") or ""
            if "SNOMED" in atype_cs or atype_oid == SNOMED_CT_OID or not (atype_cs or atype_oid):
                record_code("Allergies", "snomed", atype.get("code"), atype.get("display_name") or "Allergy Type")

        sev_top = allergy.get("severity")
        if isinstance(sev_top, dict) and sev_top.get("code"):
            record_code("Allergies", "snomed", sev_top.get("code"), sev_top.get("display_name") or "Severity")

        for rx in allergy.get("reactions") or []:
            rx_obj = rx.get("reaction") or {}
            record_code("Allergies", "snomed", rx_obj.get("code"), rx_obj.get("display_name") or "Reaction")
            sev = rx.get("severity") or {}
            record_code("Allergies", "snomed", sev.get("code"), sev.get("display_name") or "Severity")

    for med_entry in ctx.medications:
        med = med_entry.get("medication") or {}
        if med.get("null_flavor"):
            null_flavor_events.append(f"Medication code nullFlavor={med.get('null_flavor')}")
        record_code("Medications", "rxnorm", med.get("code"), med.get("display_name") or "Medication")

        dose = med_entry.get("dose") or {}
        dose_val = dose.get("value")
        if dose_val is not None and parse_finite_float(dose_val) is None:
            null_flavor_events.append(f"Non-numeric doseQuantity coerced safely: '{dose.get('formatted')}'")
        if dose.get("unit"):
            record_code("Medications", "ucum", str(dose.get("unit")), "Dose Unit")

        ind = med_entry.get("indication") or {}
        record_code("Medications", "snomed", ind.get("code"), ind.get("display_name") or "Indication")

    for prob_entry in ctx.problems:
        prob = _extract_problem_concept(prob_entry)
        record_code("Problems", "snomed", prob.get("code"), prob.get("display_name") or "Condition")
        for tr in prob.get("translations") or []:
            record_code("Problems", "icd10", tr.get("code"), tr.get("display_name") or "Diagnosis Crosswalk")

    for vital in ctx.vitals:
        vs = vital.get("vital_sign") or {}
        if not vs.get("code"):
            null_flavor_events.append("Vital sign observation missing LOINC code")
        else:
            record_code("Vital Signs", "loinc", vs.get("code"), vs.get("display_name") or "Vital Sign")
        val_obj = vital.get("value")
        if isinstance(val_obj, dict) and val_obj.get("unit"):
            record_code("Vital Signs", "ucum", str(val_obj.get("unit")), "Vital Unit")

    for lab in ctx.labs:
        test = lab.get("test") or {}
        record_code("Lab Results", "loinc", test.get("code"), test.get("display_name") or "Lab Assay")
        val_obj = lab.get("value")
        if not val_obj:
            null_flavor_events.append(f"Lab result '{test.get('display_name') or 'Test'}' missing <value> element")
        elif isinstance(val_obj, dict) and val_obj.get("unit"):
            record_code("Lab Results", "ucum", str(val_obj.get("unit")), "Assay Unit")

    for imm in ctx.immunizations:
        vax = imm.get("vaccine") or imm.get("medication") or {}
        record_code("Immunizations", "cvx", vax.get("code"), vax.get("display_name") or "Vaccine")

    for proc_entry in ctx.procedures:
        proc = proc_entry.get("procedure") or {}
        pcode = proc.get("code")
        if pcode:
            cs = (proc.get("code_system_name") or "").upper()
            vkey = "snomed" if "SNOMED" in cs else "cpt"
            record_code("Procedures & Visits", vkey, pcode, proc.get("display_name") or "Procedure")
        tsite = proc_entry.get("target_site") or {}
        record_code("Procedures & Visits", "snomed", tsite.get("code"), tsite.get("display_name") or "Target Site")

    for enc in ctx.encounters:
        ec = _extract_encounter_concept(enc)
        record_code("Procedures & Visits", "cpt", ec.get("code"), ec.get("display_name") or "Encounter")

    for social in ctx.social_history:
        obs = social.get("observation") or {}
        record_code("Header", "loinc", obs.get("code"), obs.get("display_name") or "Social Observation")
        sval = social.get("value") or {}
        if isinstance(sval, dict):
            record_code("Problems", "snomed", sval.get("code"), sval.get("display_name") or "Social Finding")

    global_vocab: Dict[str, List[str]] = {vk: [] for vk in _VOCAB_KEYS}
    heatmap_cells: List[List[Dict[str, Any]]] = []
    for r_label in _HEATMAP_ROWS:
        row_cells = []
        for vk in _VOCAB_KEYS:
            deduped = _dedup(matrix_codes[r_label][vk])
            global_vocab[vk].extend(deduped)
            row_cells.append({"count": len(deduped), "examples": deduped[:5]})
        heatmap_cells.append(row_cells)

    code_systems_summary = []
    total_resolved_codes = 0
    for reg in VOCABULARY_REGISTRY:
        codes = _dedup(global_vocab[reg["key"]])
        total_resolved_codes += len(codes)
        code_systems_summary.append({
            "key": reg["key"],
            "name": reg["name"],
            "oid": reg["oid"],
            "category": reg["category"],
            "color_role": reg["color_role"],
            "hex": reg["hex"],
            "desc": reg["desc"],
            "codes": codes,
        })

    heatmap = {
        "rows": list(_HEATMAP_ROWS),
        "cols": [r["name"] for r in VOCABULARY_REGISTRY],
        "cells": heatmap_cells,
    }
    return code_systems_summary, heatmap, total_resolved_codes, null_flavor_events


def _build_validation_records(
    ctx: _DocumentContext,
    null_flavor_events: List[str],
) -> Tuple[List[Dict[str, str]], int, int, str]:
    has_us_realm = has_template_id(ctx.template_ids, US_REALM_HEADER_OID)
    valid_doc_code = bool(ctx.doc_loinc and ctx.doc_loinc not in ("Unspecified", PLACEHOLDER_DOC_CODE))
    valid_eff_time = _is_iso_date_or_ts(ctx.doc_date)
    valid_dob = _is_iso_date_or_ts(ctx.dob)
    valid_gender = bool((ctx.patient.get("gender") or {}).get("code") or (ctx.summary.get("gender") or "").strip())

    validation_records = [
        {
            "check": "US Realm Header Template",
            "xpath": f"/ClinicalDocument/templateId[@root='{US_REALM_HEADER_OID}']",
            "status": "PASS" if has_us_realm else "WARN",
            "detail": (
                f"Verified ({', '.join(ctx.template_ids[:2])})"
                if has_us_realm
                else f"Non-standard template ({', '.join(ctx.template_ids) or 'None'})"
            ),
        },
        {
            "check": "LOINC Document Type Code",
            "xpath": "/ClinicalDocument/code/@code",
            "status": "PASS" if valid_doc_code else "WARN",
            "detail": f"{ctx.doc_loinc} - {ctx.doc_loinc_name}" if valid_doc_code else f"Unregistered code '{ctx.doc_loinc}'",
        },
        {
            "check": "Effective Timestamp (ISO-8601)",
            "xpath": "/ClinicalDocument/effectiveTime/@value",
            "status": "PASS" if valid_eff_time else "CRITICAL",
            "detail": ctx.doc_date if valid_eff_time else f"Malformed HL7 TS preserved: {ctx.doc_date}",
        },
        {
            "check": "Patient Identity & Birth Date",
            "xpath": "/ClinicalDocument/recordTarget/patientRole/patient",
            "status": "PASS" if (valid_dob and valid_gender) else "WARN",
            "detail": f"{ctx.patient_name} | DOB: {ctx.dob} | Gender: {ctx.gender}",
        },
        {
            "check": "NullFlavor & Coercion Guards",
            "xpath": "//structuredBody/component/section/entry",
            "status": "PASS" if not null_flavor_events else "WARN",
            "detail": (
                f"0 nullFlavor exceptions across {len(ctx.sections)} sections"
                if not null_flavor_events
                else f"{len(null_flavor_events)} fallback(s): {'; '.join(null_flavor_events[:2])}"
            ),
        },
    ]

    warn_count = sum(1 for r in validation_records if r["status"] == "WARN")
    crit_count = sum(1 for r in validation_records if r["status"] == "CRITICAL")
    if crit_count > 0:
        overall = "CRITICAL"
    elif warn_count > 0:
        overall = "WARN"
    else:
        overall = "PASS"
    return validation_records, warn_count, crit_count, overall


def _build_provenance_records(ctx: _DocumentContext) -> List[Dict[str, str]]:
    provenance_records: List[Dict[str, str]] = [
        {
            "role": "Document Instance",
            "actor": ctx.doc_title,
            "identifier": f"{ctx.doc_id_obj.get('root', 'OID')} :: {ctx.doc_id}",
            "timestamp": ctx.doc_date,
            "xpath": "ClinicalDocument/id",
        }
    ]
    for idx, auth in enumerate(ctx.meta.get("authors") or []):
        person_name = (auth.get("person") or {}).get("full_name") or "Assigned Author"
        org_name = (auth.get("organization") or {}).get("name") or ""
        npi = next(
            (f"NPI {aid['extension']}" for aid in (auth.get("ids") or []) if aid.get("extension")),
            "Unspecified",
        )
        provenance_records.append({
            "role": f"Author #{idx + 1}",
            "actor": f"{person_name} ({org_name})" if org_name else person_name,
            "identifier": npi,
            "timestamp": auth.get("time") or ctx.doc_date,
            "xpath": f"ClinicalDocument/author[{idx + 1}]/assignedAuthor",
        })

    cust = ctx.meta.get("custodian") or {}
    if cust.get("name"):
        cust_ids = cust.get("ids") or []
        cust_id = (cust_ids[0].get("root") if cust_ids else None) or "Custodian OID"
        provenance_records.append({
            "role": "Legal Custodian",
            "actor": cust.get("name", ""),
            "identifier": cust_id,
            "timestamp": ctx.doc_date,
            "xpath": "ClinicalDocument/custodian/assignedCustodian",
        })

    enc_hdr = ctx.meta.get("encompassing_encounter") or {}
    if enc_hdr.get("location_name") or enc_hdr.get("code"):
        enc_time = _extract_date_point(enc_hdr.get("effective_time"), default=ctx.doc_date)
        enc_ids = enc_hdr.get("ids") or []
        enc_ext = (
            (enc_ids[0].get("extension") if enc_ids else None)
            or (enc_hdr.get("code") or {}).get("code")
            or "ENC"
        )
        provenance_records.append({
            "role": "Encompassing Encounter",
            "actor": enc_hdr.get("location_name") or (enc_hdr.get("code") or {}).get("display_name") or "Clinical Facility",
            "identifier": str(enc_ext),
            "timestamp": enc_time,
            "xpath": "ClinicalDocument/componentOf/encompassingEncounter",
        })
    return provenance_records


def _build_quantitative_metrics(ctx: _DocumentContext) -> List[Dict[str, Any]]:
    quantitative_metrics: List[Dict[str, Any]] = []

    def add_quant_item(
        label: str,
        code: str,
        val_obj: Any,
        interp_obj: Any,
        ref_obj: Any,
        date_str: Optional[str],
        domain: str,
    ) -> None:
        if not isinstance(val_obj, dict):
            return
        raw_v = val_obj.get("value")
        num_v = parse_finite_float(raw_v) if not isinstance(raw_v, str) else None
        if num_v is None:
            return
        unit = str(val_obj.get("unit") or "")

        ref_low: Optional[float] = None
        ref_high: Optional[float] = None
        if isinstance(ref_obj, dict):
            low_d = ref_obj.get("low")
            high_d = ref_obj.get("high")
            if isinstance(low_d, dict) and not isinstance(low_d.get("value"), str):
                ref_low = parse_finite_float(low_d.get("value"))
            if isinstance(high_d, dict) and not isinstance(high_d.get("value"), str):
                ref_high = parse_finite_float(high_d.get("value"))

        if ref_low is None and ref_high is None and code in DEFAULT_VITAL_RANGES:
            lo, hi = DEFAULT_VITAL_RANGES[code]
            if code == "8310-5" and ("degf" in unit.lower() or num_v > 50):
                lo, hi = 97.0, 99.0
            ref_low, ref_high = lo, hi

        interp_code = ((interp_obj or {}).get("code") or "").upper() if isinstance(interp_obj, dict) else ""
        if interp_code in _ABNORMAL_INTERP_CODES:
            state = "critical"
        elif ref_high is not None and num_v > ref_high:
            state = "critical" if num_v > ref_high * 1.08 else "warning"
        elif ref_low is not None and num_v < ref_low:
            state = "critical" if num_v < ref_low * 0.92 else "warning"
        elif ref_high is not None or ref_low is not None:
            state = "passing"
        else:
            state = "nominal"

        # Normalized ratio vs upper reference bound (100% = upper reference limit)
        norm_pct = 72.0
        if ref_high and ref_high > 0:
            norm_pct = round(min(165.0, max(12.0, (num_v / ref_high) * 100.0)), 1)

        quantitative_metrics.append({
            "label": _clean_clinical_label(label, max_len=24),
            "full_label": label,
            "code": code or "UNSPEC",
            "domain": domain,
            "value": num_v,
            "unit": unit,
            "ref_low": ref_low,
            "ref_high": ref_high,
            "ref_text": ref_obj.strip() if isinstance(ref_obj, str) and ref_obj.strip() else None,
            "state": state,
            "norm_pct": norm_pct,
            "date": _extract_date_point(date_str, default=ctx.doc_date),
        })

    for vital in ctx.vitals:
        vs = vital.get("vital_sign") or {}
        vcode = vs.get("code") or ""
        # Skip raw height/weight if many vitals exist so physiological ratios remain comparable, unless sparse
        if vcode in ("8302-2", "29463-7") and len(ctx.vitals) > 5:
            continue
        add_quant_item(
            vs.get("display_name") or "Vital Sign (Uncoded)",
            vcode,
            vital.get("value"),
            vital.get("interpretation"),
            vital.get("reference_range"),
            vital.get("date"),
            "Vital",
        )

    for lab in ctx.labs:
        test = lab.get("test") or {}
        add_quant_item(
            test.get("display_name") or "Lab Assay",
            test.get("code") or "",
            lab.get("value"),
            lab.get("interpretation"),
            lab.get("reference_range"),
            lab.get("date"),
            "Lab",
        )
    return quantitative_metrics


def _make_graph_leaf_node(
    nid: str,
    label: str,
    sublabel: str,
    category: str,
    state: str,
    color: str,
    cx: float,
    cy: float,
    detail: str,
) -> Dict[str, Any]:
    return {
        "id": nid,
        "label": label,
        "sublabel": sublabel,
        "category": category,
        "state": state,
        "color": color,
        "ring": 2,
        "x": cx,
        "y": cy,
        "detail": detail,
    }


def _leaf_problem(
    hid: str, nid: str, cx: float, cy: float, item: Dict[str, Any],
    doc_date: str, problem_node_by_code: Dict[str, str],
    nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
) -> None:
    prob = _extract_problem_concept(item)
    lbl = prob.get("display_name") or "Condition"
    pcode = prob.get("code") or "Uncoded"
    trs = prob.get("translations") or []
    icd = trs[0].get("code") if trs else None
    if prob.get("code"):
        problem_node_by_code[str(prob["code"])] = nid
    nodes.append(_make_graph_leaf_node(
        nid,
        _clean_clinical_label(lbl, max_len=24),
        f"ICD-10 {icd}" if icd else f"SNOMED {pcode}",
        "problem",
        "specialized",
        _COLOR_INDIGO,
        cx,
        cy,
        f"Condition: {lbl} | SNOMED: {pcode}" + (f" | ICD-10-CM: {icd}" if icd else ""),
    ))
    edges.append({"source": hid, "target": nid, "color": _COLOR_INDIGO, "kind": "DIAGNOSIS"})


def _leaf_medication(
    hid: str, nid: str, cx: float, cy: float, item: Dict[str, Any],
    doc_date: str, problem_node_by_code: Dict[str, str],
    nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
) -> None:
    med = item.get("medication") or {}
    nf = med.get("null_flavor")
    lbl = med.get("display_name") or (f"Uncoded ({nf})" if nf else "Medication Entry")
    mcode = med.get("code") or nf or "N/A"
    dose_fmt = (item.get("dose") or {}).get("formatted") or ""
    state = "warning" if nf else "nominal"
    col = _COLOR_AMBER if nf else _COLOR_TEAL
    short_lbl = _clean_clinical_label(lbl, max_len=22) if nf else lbl.split(" ")[0][:20]
    nodes.append(_make_graph_leaf_node(
        nid,
        short_lbl,
        f"RxNorm {mcode}" if med.get("code") else f"nullFlavor {mcode}",
        "medication",
        state,
        col,
        cx,
        cy,
        f"Medication: {lbl} | Dose: {dose_fmt or 'Unspecified'} | Code: {mcode}",
    ))
    edges.append({"source": hid, "target": nid, "color": col, "kind": "PRESCRIBED"})
    ind_code = str((item.get("indication") or {}).get("code") or "")
    if ind_code and ind_code in problem_node_by_code:
        edges.append({
            "source": nid,
            "target": problem_node_by_code[ind_code],
            "color": _COLOR_EMERALD,
            "kind": "INDICATED_FOR",
        })


def _leaf_allergy(
    hid: str, nid: str, cx: float, cy: float, item: Dict[str, Any],
    doc_date: str, problem_node_by_code: Dict[str, str],
    nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
) -> None:
    sub = item.get("substance") or {}
    nf = sub.get("null_flavor")
    lbl = sub.get("display_name") or (f"nullFlavor {nf}" if nf else "Allergen")
    rx_names, sev_names, allergy_state = _extract_allergy_summary(item)
    rx_txt = rx_names[0] if rx_names else ""
    sev_txt = sev_names[0] if sev_names else ""
    if allergy_state == "critical":
        state, col = "critical", _COLOR_CRIMSON
    elif allergy_state == "warning":
        state, col = "warning", _COLOR_AMBER
    else:
        state, col = "warning", _COLOR_TEAL
    nodes.append(_make_graph_leaf_node(
        nid,
        _clean_clinical_label(lbl, max_len=22),
        sev_txt or rx_txt or "Active Alert",
        "allergy",
        state,
        col,
        cx,
        cy,
        f"Allergen: {lbl} | Reaction: {rx_txt or 'N/A'} | Severity: {sev_txt or 'Unspecified'}",
    ))
    edges.append({"source": hid, "target": nid, "color": col, "kind": "INTOLERANCE"})


def _leaf_vital_or_lab(
    hid: str, nid: str, cx: float, cy: float, item: Dict[str, Any],
    doc_date: str, problem_node_by_code: Dict[str, str],
    nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
) -> None:
    is_lab = "test" in item
    concept = (item.get("test") if is_lab else item.get("vital_sign")) or {}
    lbl = concept.get("display_name") or ("Lab Result" if is_lab else "Vital Sign")
    val_raw = item.get("value")
    v_fmt = _format_observation_value(val_raw, "null value")
    interp = ((item.get("interpretation") or {}).get("code") or "").upper()
    if interp in _ABNORMAL_INTERP_CODES:
        state, col = "critical", _COLOR_CRIMSON
    elif not val_raw:
        state, col = "warning", _COLOR_AMBER
    else:
        state, col = "passing", _COLOR_EMERALD
    val_detail = "No value" if v_fmt == "null value" else v_fmt
    nodes.append(_make_graph_leaf_node(
        nid,
        _clean_clinical_label(lbl, max_len=22),
        v_fmt,
        "observation",
        state,
        col,
        cx,
        cy,
        f"{lbl} ({concept.get('code') or 'Uncoded'}): {val_detail} [{interp or 'Nominal'}]",
    ))
    edges.append({"source": hid, "target": nid, "color": col, "kind": "OBSERVED"})


def _leaf_proc_or_imm(
    hid: str, nid: str, cx: float, cy: float, item: Dict[str, Any],
    doc_date: str, problem_node_by_code: Dict[str, str],
    nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
) -> None:
    concept = (
        item.get("procedure")
        or item.get("vaccine")
        or item.get("medication")
        or _extract_encounter_concept(item)
    )
    lbl = concept.get("display_name") or "Clinical Visit"
    ccode = concept.get("code") or "-"
    csys = concept.get("code_system_name") or "CPT"
    col = _COLOR_EMERALD if "vaccine" in item else _COLOR_INDIGO
    nodes.append(_make_graph_leaf_node(
        nid,
        _clean_clinical_label(lbl, max_len=22),
        f"{csys} {ccode}",
        "procedure",
        "passing",
        col,
        cx,
        cy,
        f"{lbl} | {csys}: {ccode} | Date: {_extract_date_point(item.get('date'), default=doc_date)}",
    ))
    edges.append({"source": hid, "target": nid, "color": col, "kind": "PERFORMED"})


_GRAPH_LEAF_BUILDERS: Dict[str, Callable[..., None]] = {
    _HUB_PROBLEMS: _leaf_problem,
    _HUB_MEDS: _leaf_medication,
    _HUB_ALLERGIES: _leaf_allergy,
    _HUB_VITALS_LABS: _leaf_vital_or_lab,
    _HUB_PROCS_IMM: _leaf_proc_or_imm,
}


def _build_relationship_graph(ctx: _DocumentContext) -> Dict[str, List[Dict[str, Any]]]:
    nodes: List[Dict[str, Any]] = [{
        "id": "patient_root",
        "label": ctx.patient_name,
        "sublabel": _format_mrn_badge(ctx.primary_mrn),
        "category": "patient",
        "state": "nominal",
        "color": _COLOR_TEAL,
        "ring": 0,
        "x": 0.0,
        "y": 0.0,
        "detail": f"{ctx.patient_name} | DOB: {ctx.dob} | Sex: {ctx.gender} | Source: {ctx.filename}",
    }]
    edges: List[Dict[str, Any]] = []

    domain_defs = (
        (_HUB_PROBLEMS, "Problems", (ctx.problems,), _COLOR_INDIGO),
        (_HUB_MEDS, "Medications", (ctx.medications,), _COLOR_TEAL),
        (_HUB_ALLERGIES, "Allergies", (ctx.allergies,), _COLOR_CRIMSON),
        (_HUB_VITALS_LABS, "Vitals & Labs", (ctx.vitals, ctx.labs), _COLOR_EMERALD),
        (_HUB_PROCS_IMM, "Procedures & Vaccines", (ctx.procedures, ctx.immunizations, ctx.encounters), _COLOR_INDIGO),
    )
    active_hubs = [
        (hid, hlabel, groups, total, hcol)
        for (hid, hlabel, groups, hcol) in domain_defs
        if (total := sum(len(g) for g in groups)) > 0
    ]

    problem_node_by_code: Dict[str, str] = {}
    for h_idx, (hid, hlabel, groups, total, hcol) in enumerate(active_hubs):
        angle = (2.0 * math.pi * h_idx / max(1, len(active_hubs))) - (math.pi / 2.0)
        nodes.append({
            "id": hid,
            "label": hlabel,
            "sublabel": f"{total} item{'s' if total != 1 else ''}",
            "category": "section",
            "state": "nominal",
            "color": hcol,
            "ring": 1,
            "x": round(155.0 * math.cos(angle), 1),
            "y": round(130.0 * math.sin(angle), 1),
            "detail": f"{hlabel} ({total} structured entries)",
        })
        edges.append({"source": "patient_root", "target": hid, "color": hcol, "kind": "HAS_SECTION"})

        # Add up to 4 leaf nodes around each hub deterministically
        subset = list(itertools.islice(itertools.chain.from_iterable(groups), 4))
        spread = min(1.05, 0.34 * max(1, len(subset) - 1))
        leaf_builder = _GRAPH_LEAF_BUILDERS[hid]
        for c_idx, item in enumerate(subset):
            offset = 0.0 if len(subset) == 1 else (-spread / 2.0 + (spread * c_idx / (len(subset) - 1)))
            c_angle = angle + offset
            cx = round(295.0 * math.cos(c_angle), 1)
            cy = round(242.0 * math.sin(c_angle), 1)
            leaf_builder(hid, f"{hid}_{c_idx}", cx, cy, item, ctx.doc_date, problem_node_by_code, nodes, edges)

    return {"nodes": nodes, "edges": edges}


def _match_active_molecules(ctx: _DocumentContext) -> List[str]:
    candidates: List[str] = []
    for concept in itertools.chain(
        (m.get("medication") or {} for m in ctx.medications),
        (a.get("substance") or {} for a in ctx.allergies),
    ):
        code = str(concept.get("code") or "")
        mapped = _RX_MOL_ALIAS.get(code, code)
        if mapped in MOLECULAR_LIBRARY:
            candidates.append(mapped)
    candidates.append("ccda_schema_topology")
    return _dedup(candidates)


def _build_clinical_tables(
    ctx: _DocumentContext,
    quantitative_metrics: List[Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    meds_rows = []
    for med_entry in ctx.medications:
        med = med_entry.get("medication") or {}
        nf = med.get("null_flavor")
        sched = med_entry.get("schedule")
        period = sched.get("period") if isinstance(sched, dict) else None
        sched_label = (
            period.get("human_readable")
            if isinstance(period, dict)
            else (sched if isinstance(sched, str) else None)
        )
        meds_rows.append({
            "name": med.get("display_name") or (f"Uncoded Medication (nullFlavor={nf})" if nf else "Unspecified Entry"),
            "code": med.get("code") or nf or "-",
            "system": med.get("code_system_name") or ("HL7 NullFlavor" if nf else "-"),
            "dose": (med_entry.get("dose") or {}).get("formatted") or "-",
            "route": (med_entry.get("route") or {}).get("display_name") or "-",
            "schedule": sched_label or "-",
            "status": med_entry.get("status") or "unknown",
            "state": "warning" if (nf or not med.get("code")) else "passing",
        })

    allergy_rows = []
    for allergy in ctx.allergies:
        sub = allergy.get("substance") or {}
        nf = sub.get("null_flavor")
        rx_names, sev_names, allergy_state = _extract_allergy_summary(allergy)
        allergy_rows.append({
            "substance": sub.get("display_name") or (f"NullFlavor ({nf})" if nf else "Unspecified"),
            "code": sub.get("code") or nf or "-",
            "system": sub.get("code_system_name") or ("NullFlavor" if nf else "-"),
            "reaction": ", ".join(rx_names) or "-",
            "severity": ", ".join(sev_names) or "Unspecified",
            "onset": _extract_date_point(allergy.get("effective_time")),
            "status": allergy.get("status") or "active",
            "state": allergy_state,
        })

    problem_rows = []
    for prob_entry in ctx.problems:
        prob = _extract_problem_concept(prob_entry)
        icd_codes = [
            f"{t.get('code')} ({t.get('code_system_name') or 'ICD-10'})"
            for t in (prob.get("translations") or [])
            if t.get("code")
        ]
        problem_rows.append({
            "condition": prob.get("display_name") or "Condition",
            "snomed": prob.get("code") or "-",
            "crosswalk": ", ".join(icd_codes) or "-",
            "onset": _extract_date_point(prob_entry.get("effective_time") or prob_entry.get("date")),
            "status": prob_entry.get("status") or "active",
            "state": "passing" if (prob_entry.get("status") or "").lower() in ("active", "completed", "resolved") else "nominal",
        })

    obs_rows = []
    for qm in quantitative_metrics:
        if qm["ref_low"] is not None and qm["ref_high"] is not None:
            ref_str = f"{qm['ref_low']} - {qm['ref_high']} {qm['unit']}".strip()
        elif qm["ref_high"] is not None:
            ref_str = f"<= {qm['ref_high']} {qm['unit']}".strip()
        elif qm["ref_low"] is not None:
            ref_str = f">= {qm['ref_low']} {qm['unit']}".strip()
        elif qm.get("ref_text"):
            ref_str = str(qm["ref_text"])
        else:
            ref_str = "-"
        obs_rows.append({
            "domain": qm["domain"],
            "name": qm["full_label"],
            "loinc": qm["code"],
            "value": f"{qm['value']} {qm['unit']}".strip(),
            "range": ref_str,
            "date": qm["date"],
            "state": qm["state"],
        })

    # Also surface qualitative/boolean/non-numeric/missing-value vitals and labs so sample_4 anomalies stay visible
    for vital in ctx.vitals:
        val_d = vital.get("value")
        raw_val = val_d.get("value") if isinstance(val_d, dict) else None
        if not isinstance(raw_val, str) and parse_finite_float(raw_val) is not None:
            continue
        vs = vital.get("vital_sign") or {}
        v_raw = _format_observation_value(val_d, "MISSING <value>")
        obs_rows.append({
            "domain": "Vital",
            "name": vs.get("display_name") or "Vital Sign (Uncoded)",
            "loinc": vs.get("code") or "-",
            "value": str(v_raw),
            "range": "-",
            "date": _extract_date_point(vital.get("date"), default=ctx.doc_date),
            "state": "warning" if (v_raw == "MISSING <value>" or str(v_raw).strip().lower() == "nan") else "nominal",
        })

    for lab in ctx.labs:
        val_d = lab.get("value")
        raw_val = val_d.get("value") if isinstance(val_d, dict) else None
        if not isinstance(raw_val, str) and parse_finite_float(raw_val) is not None:
            continue
        test = lab.get("test") or {}
        v_raw = _format_observation_value(val_d, "MISSING <value>")
        obs_rows.append({
            "domain": "Lab",
            "name": test.get("display_name") or "Laboratory Observation",
            "loinc": test.get("code") or "-",
            "value": str(v_raw),
            "range": "-",
            "date": _extract_date_point(lab.get("date"), default=ctx.doc_date),
            "state": "warning" if v_raw == "MISSING <value>" else "nominal",
        })

    proc_imm_rows = []
    for proc_entry in ctx.procedures:
        pc = proc_entry.get("procedure") or {}
        proc_imm_rows.append({
            "kind": "Procedure",
            "name": pc.get("display_name") or "Procedure",
            "code": f"{pc.get('code_system_name') or 'CPT'} {pc.get('code') or ''}".strip(),
            "detail": (proc_entry.get("target_site") or {}).get("display_name") or "Surgical / Diagnostic",
            "date": _extract_date_point(proc_entry.get("date")),
            "state": "passing",
        })
    for imm in ctx.immunizations:
        vx = imm.get("vaccine") or imm.get("medication") or {}
        proc_imm_rows.append({
            "kind": "Immunization",
            "name": vx.get("display_name") or "Vaccine",
            "code": f"CVX {vx.get('code') or ''}".strip(),
            "detail": f"Lot: {imm.get('lot_number') or '-'}",
            "date": _extract_date_point(imm.get("date") or imm.get("administration_date")),
            "state": "passing",
        })
    for enc in ctx.encounters:
        ec = _extract_encounter_concept(enc)
        locations = enc.get("locations") or []
        performers = enc.get("performers") or []
        if locations:
            loc_detail = locations[0].get("name")
        elif performers:
            loc_detail = performers[0].get("name")
        else:
            loc_detail = "Clinical Visit"
        proc_imm_rows.append({
            "kind": "Encounter",
            "name": ec.get("display_name") or "Clinical Visit",
            "code": f"{ec.get('code_system_name') or 'CPT'} {ec.get('code') or ''}".strip(),
            "detail": loc_detail or "Clinical Visit",
            "date": _extract_date_point(enc.get("effective_time") or enc.get("date")),
            "state": "nominal",
        })

    return {
        "medications": meds_rows,
        "allergies": allergy_rows,
        "problems": problem_rows,
        "observations": obs_rows,
        "activities": proc_imm_rows,
    }


def _extract_document_context(data: Dict[str, Any], filename: str) -> _DocumentContext:
    meta = data.get("document_meta") or {}
    patient = data.get("patient") or {}
    summary = data.get("summary") or {}
    sections = data.get("sections") or {}

    doc_title = meta.get("title") or "Clinical Document"
    doc_id_obj = meta.get("document_id") or {}
    doc_type = meta.get("document_type") or {}
    primary_mrn = next(
        (str(pid["extension"]) for pid in (patient.get("ids") or []) if pid.get("extension")),
        "Unspecified",
    )
    return _DocumentContext(
        meta=meta,
        patient=patient,
        summary=summary,
        sections=sections,
        filename=filename,
        patient_name=(patient.get("name") or {}).get("full_name") or summary.get("patient_name") or "Unidentified Patient",
        dob=patient.get("birth_time") or summary.get("date_of_birth") or "Unspecified",
        gender=(patient.get("gender") or {}).get("display_name") or summary.get("gender") or "Unspecified",
        primary_mrn=primary_mrn,
        doc_title=doc_title,
        doc_date=meta.get("effective_time") or "Unspecified",
        doc_id_obj=doc_id_obj,
        doc_id=doc_id_obj.get("extension") or doc_id_obj.get("root") or "Unspecified",
        doc_type=doc_type,
        doc_loinc=doc_type.get("code") or "Unspecified",
        doc_loinc_name=doc_type.get("display_name") or doc_title,
        template_ids=meta.get("template_ids") or [],
        allergies=collect_section_items(sections, ("allergies",), "entries"),
        medications=collect_section_items(sections, MEDICATION_SECTION_KEYS, "entries"),
        problems=collect_section_items(sections, PROBLEM_SECTION_KEYS, "entries"),
        vitals=collect_panel_items(sections, ("vital_signs",), "measurements"),
        labs=collect_panel_items(sections, ("results",), "results"),
        immunizations=collect_section_items(sections, ("immunizations",), "entries"),
        encounters=collect_section_items(sections, ("encounters",), "entries"),
        procedures=collect_section_items(sections, ("procedures",), "entries"),
        social_history=collect_section_items(sections, ("social_history",), "entries"),
    )


def build_document_record(
    data: Dict[str, Any],
    raw_xml: str,
    filename: str,
    doc_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compute empirical clinical dataset, provenance citations, validation ledger,
    Section x Vocabulary heatmap counts, quantitative biomarker series,
    deterministic entity relationship graph, and active 3D molecular structures.
    """
    ctx = _extract_document_context(data, filename)
    code_systems_summary, heatmap, total_resolved_codes, null_flavor_events = _build_terminology_heatmap(ctx)
    validation_records, warn_count, crit_count, overall_conformance = _build_validation_records(ctx, null_flavor_events)
    provenance_records = _build_provenance_records(ctx)
    quantitative_metrics = _build_quantitative_metrics(ctx)
    relationship_graph = _build_relationship_graph(ctx)
    matched_mol_ids = _match_active_molecules(ctx)
    clinical_tables = _build_clinical_tables(ctx, quantitative_metrics)

    return {
        "key": doc_key or filename,
        "filename": filename,
        "doc_title": ctx.doc_title,
        "doc_loinc": ctx.doc_loinc,
        "doc_loinc_name": ctx.doc_loinc_name,
        "doc_id": ctx.doc_id,
        "doc_date": ctx.doc_date,
        "patient_name": ctx.patient_name,
        "dob": ctx.dob,
        "gender": ctx.gender,
        "mrn": ctx.primary_mrn,
        "conformance": overall_conformance,
        "warn_count": warn_count,
        "crit_count": crit_count,
        "null_flavor_count": len(null_flavor_events),
        "section_count": len(ctx.sections),
        "total_resolved_codes": total_resolved_codes,
        "counts": {
            "allergies": len(ctx.allergies),
            "medications": len(ctx.medications),
            "problems": len(ctx.problems),
            "vitals": len(ctx.vitals),
            "labs": len(ctx.labs),
            "procedures": len(ctx.procedures),
            "immunizations": len(ctx.immunizations),
            "encounters": len(ctx.encounters),
        },
        "code_systems": code_systems_summary,
        "heatmap": heatmap,
        "validation_records": validation_records,
        "provenance_records": provenance_records,
        "quantitative_metrics": quantitative_metrics,
        "relationship_graph": relationship_graph,
        "active_molecules": matched_mol_ids,
        "clinical_tables": clinical_tables,
        "raw_xml": raw_xml,
        "parsed_data": {k: v for k, v in data.items() if k != "all_sections"},
    }


def collect_workspace_documents(project_root: str) -> List[Dict[str, Any]]:
    """Read and parse all C-CDA sample documents under project_root/samples in a single disk pass."""
    samples_dir = os.path.join(project_root, "samples")
    docs: List[Dict[str, Any]] = []
    if not os.path.isdir(samples_dir):
        return docs

    for fname in sorted(os.listdir(samples_dir)):
        if not fname.lower().endswith(CCDA_FILE_EXTENSIONS):
            continue
        fpath = os.path.join(samples_dir, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "rb") as xf:
                raw_bytes = xf.read()
            raw_xml = decode_xml_bytes(raw_bytes)
            parsed = parse_ccda(raw_bytes, include_all_sections_list=False, strict=False)
            docs.append(build_document_record(parsed, raw_xml, fname, doc_key=fname))
        except Exception:
            continue
    return docs


def generate_workspace_dashboard_html(
    project_root: Optional[str] = None,
    *,
    documents: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Build the standalone self-contained dashboard.html populated with all empirical
    C-CDA workspace documents, validation records, provenance citations, and 3D structures.
    """
    if documents is not None:
        docs = list(documents)
    else:
        if not project_root:
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        docs = collect_workspace_documents(project_root)

    if not docs:
        fallback_data = {
            "document_meta": {"title": "Continuity of Care Document"},
            "patient": {"name": {"full_name": "Workspace Patient"}},
            "sections": {},
        }
        docs = [build_document_record(fallback_data, "<ClinicalDocument/>", "clinical_document.xml")]

    return _render_dashboard_html(
        documents=docs,
        active_doc_key=docs[0]["key"],
        page_title="HL7 C-CDA to JSON Mapping Matrix & Clinical Telemetry Dashboard",
    )


def generate_patient_dashboard_html(
    data: Dict[str, Any],
    title: Optional[str] = None,
    raw_input: Optional[str] = None,
    input_filename: Optional[str] = None,
) -> str:
    """
    Generate a self-contained DESIGN.md-compliant HTML5 dashboard strictly scoped
    to the caller's parsed C-CDA document (no implicit workspace sample attachment).
    """
    raw_xml = raw_input if raw_input is not None else "<ClinicalDocument/>"
    filename = input_filename or "clinical_document.xml"

    primary_doc = build_document_record(data, raw_xml, filename, doc_key=filename)
    page_title = title or f"{primary_doc['patient_name']} - {primary_doc['doc_title']} | HL7 C-CDA to JSON Mapping Matrix"
    return _render_dashboard_html(
        documents=[primary_doc],
        active_doc_key=primary_doc["key"],
        page_title=page_title,
    )


def _render_dashboard_html(
    documents: List[Dict[str, Any]],
    active_doc_key: str,
    page_title: str,
) -> str:
    host_theme = detect_host_system_theme()
    bundle = {
        "system_theme": host_theme,
        "active_doc_key": active_doc_key,
        "documents": documents,
        "mapping_sections": MAPPING_SECTIONS,
        "vocabulary_registry": VOCABULARY_REGISTRY,
        "molecules": MOLECULAR_LIBRARY,
    }

    # Escape HTML/JS-sensitive sequences inside <script type="application/json">
    bundle_json = (
        json.dumps(bundle, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    escaped_title = html.escape(page_title)

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escaped_title}</title>
  <meta name="description" content="Interactive HL7 C-CDA R2.1 to JSON clinical transformation dashboard with empirical telemetry, terminology concentration matrices, relationship node maps, and 3D pharmacotherapy structures.">
  <style>
    /* ==========================================================================
       1. DESIGN SYSTEM TOKENS (DESIGN.md Section 1, 3, 5)
       ========================================================================== */
    :root,
    [data-theme="light"] {{
      --bg: #FAFAF9;
      --surface: #FFFFFF;
      --border: #E7E5E4;
      --text-primary: #1C1917;
      --text-secondary: #787774;
      --surface-subtle: #F5F5F4;
      --code-surface: #FAFAF9;
    }}

    [data-theme="dark"] {{
      --bg: #0D0E11;
      --surface: #16171D;
      --border: #292A30;
      --text-primary: #ECE8E2;
      --text-secondary: #9A9895;
      --surface-subtle: #1D1F27;
      --code-surface: #0D0E11;
    }}

    :root {{
      /* Semantic Data Visualization Palette (DESIGN.md Section 5) */
      --viz-teal: #0D9488;
      --viz-amber: #D97706;
      --viz-indigo: #4F46E5;
      --viz-emerald: #059669;
      --viz-rose: #E11D48;

      /* Typography Hierarchy (DESIGN.md Section 1) */
      --font-sans: 'DM Sans', ui-sans-serif, system-ui, sans-serif;
      --font-serif: 'Instrument Serif', serif;
      --font-mono: 'IBM Plex Mono', ui-monospace, monospace;

      /* Structural Geometry */
      --radius-pane: 8px;
      --radius-ctrl: 6px;
    }}

    *, *::before, *::after {{
      box-sizing: border-box;
    }}

    html, body {{
      margin: 0;
      padding: 0;
      background-color: var(--bg);
      color: var(--text-primary);
      font-family: var(--font-sans);
      font-size: 14px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }}

    /* Tabular numerals across all monospaced & numerical surfaces */
    code, pre, .mono {{
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
    }}

    /* ==========================================================================
       2. TOP NAVIGATION BAR & SEGMENTED THEME SELECTOR
       ========================================================================== */
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 40;
      background-color: var(--surface);
      border-bottom: 1px solid var(--border);
    }}

    .topbar-inner {{
      max-width: 1480px;
      margin: 0 auto;
      padding: 12px 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
    }}

    .brand-group {{
      display: flex;
      flex-direction: column;
      gap: 2px;
    }}

    .brand-title {{
      margin: 0;
      font-family: var(--font-serif);
      font-weight: 400;
      font-size: 1.7rem;
      line-height: 1.1;
      letter-spacing: -0.015em;
      color: var(--text-primary);
    }}

    .toolbar-controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}

    .ctrl-select,
    .ctrl-input,
    .ctrl-btn {{
      height: 32px;
      background-color: var(--bg);
      color: var(--text-primary);
      border: 1px solid var(--border);
      border-radius: var(--radius-ctrl);
      font-family: var(--font-sans);
      font-size: 12px;
      padding: 0 10px;
      transition: border-color 0.15s ease, background-color 0.15s ease;
    }}

    .ctrl-select {{
      font-weight: 500;
      cursor: pointer;
      max-width: 280px;
    }}

    .ctrl-input {{
      width: 230px;
    }}

    .ctrl-select:focus,
    .ctrl-input:focus,
    .ctrl-btn:focus-visible,
    .theme-btn:focus-visible,
    .tab-btn:focus-visible {{
      outline: 2px solid var(--viz-teal);
      outline-offset: -2px;
      border-color: var(--viz-teal);
    }}

    .ctrl-btn {{
      cursor: pointer;
      font-weight: 500;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      white-space: nowrap;
    }}

    .ctrl-btn:hover,
    .ctrl-select:hover {{
      background-color: var(--surface-subtle);
    }}

    .ctrl-btn.active {{
      background-color: var(--surface);
      border-color: var(--viz-teal);
      color: var(--viz-teal);
    }}

    .search-wrap {{
      position: relative;
      display: inline-flex;
      align-items: center;
    }}

    .search-badge {{
      position: absolute;
      right: 6px;
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 10px;
      padding: 1px 5px;
      border-radius: 4px;
      border: 1px solid var(--border);
      background-color: var(--surface);
      color: var(--text-secondary);
      pointer-events: none;
    }}

    .search-badge.has-hits {{
      color: var(--viz-emerald);
      border-color: var(--viz-emerald);
    }}

    .search-badge.no-hits {{
      color: var(--viz-rose);
      border-color: var(--viz-rose);
    }}

    .stream-indicator {{
      font-family: var(--font-mono);
      font-size: 11px;
      padding: 0 8px;
      height: 32px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: 1px solid var(--border);
      border-radius: var(--radius-ctrl);
      background-color: var(--bg);
      color: var(--text-secondary);
    }}

    .stream-dot {{
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background-color: var(--viz-teal);
      display: inline-block;
    }}

    .stream-dot.live {{
      background-color: var(--viz-emerald);
    }}

    /* Segmented Theme Switcher (DESIGN.md Section 3) */
    .theme-segmented {{
      display: inline-flex;
      align-items: center;
      background-color: var(--bg);
      border: 1px solid var(--border);
      border-radius: var(--radius-ctrl);
      padding: 2px;
      gap: 2px;
    }}

    .theme-btn {{
      width: 28px;
      height: 26px;
      padding: 0;
      border: 1px solid transparent;
      border-radius: 4px;
      background: transparent;
      color: var(--text-secondary);
      line-height: 0;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
    }}

    .theme-btn svg {{
      display: block;
      pointer-events: none;
    }}

    .theme-btn:hover {{
      color: var(--text-primary);
    }}

    .theme-btn.active {{
      background-color: var(--surface);
      color: var(--text-primary);
      border-color: var(--border);
    }}

    /* ==========================================================================
       3. SINGLE-LEVEL BENTO GRID ARCHITECTURE (DESIGN.md Section 1 & 4)
       ========================================================================== */
    .workspace-container {{
      max-width: 1480px;
      margin: 0 auto;
      padding: 18px 20px 36px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}

    .bento-row {{
      display: grid;
      gap: 16px;
    }}

    .bento-telemetry {{
      grid-template-columns: minmax(280px, 1.55fr) repeat(3, minmax(0, 1fr)) minmax(260px, 1.45fr);
      align-items: stretch;
    }}

    .bento-analytics {{
      grid-template-columns: 7fr 5fr;
    }}

    .bento-spatial {{
      grid-template-columns: 6fr 6fr;
    }}

    .bento-ledger {{
      grid-template-columns: 7fr 5fr;
    }}

    .bento-full {{
      grid-template-columns: minmax(0, 1fr);
    }}

    @media (max-width: 1340px) {{
      .bento-telemetry {{
        grid-template-columns: repeat(6, minmax(0, 1fr));
      }}
      .patient-subject-pane,
      .provenance-custody-pane {{
        grid-column: span 3;
      }}
      .kpi-compact-pane {{
        grid-column: span 2;
      }}
    }}

    @media (max-width: 1180px) {{
      .bento-analytics,
      .bento-spatial,
      .bento-ledger {{
        grid-template-columns: minmax(0, 1fr);
      }}
    }}

    @media (max-width: 760px) {{
      .bento-telemetry {{
        grid-template-columns: minmax(0, 1fr);
      }}
      .patient-subject-pane,
      .provenance-custody-pane,
      .kpi-compact-pane {{
        grid-column: 1 / -1;
      }}
      .ctrl-input {{
        width: 100%;
      }}
    }}

    /* Flat solid surface cell - no multi-stop gradients or nested cards */
    .bento-pane {{
      background-color: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-pane);
      display: flex;
      flex-direction: column;
      min-width: 0;
      overflow: hidden;
    }}

    .kpi-pane {{
      padding: 14px 16px;
      justify-content: space-between;
      gap: 6px;
    }}

    .patient-subject-pane,
    .provenance-custody-pane {{
      gap: 8px;
    }}

    .patient-subject-name {{
      font-family: var(--font-sans);
      font-size: 18.5px;
      font-weight: 600;
      line-height: 1.3;
      letter-spacing: -0.015em;
      color: var(--text-primary);
      white-space: normal;
      overflow: visible;
      overflow-wrap: break-word;
      word-break: break-word;
    }}

    .provenance-author-name {{
      font-family: var(--font-sans);
      font-size: 16px;
      font-weight: 600;
      line-height: 1.32;
      letter-spacing: -0.01em;
      color: var(--text-primary);
      white-space: normal;
      overflow: visible;
      overflow-wrap: break-word;
      word-break: break-word;
    }}

    .patient-subject-details {{
      padding-top: 8px;
      border-top: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 14px;
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 11px;
      line-height: 1.4;
      color: var(--text-secondary);
    }}

    .subject-fact {{
      display: inline-flex;
      align-items: baseline;
      gap: 5px;
      min-width: 0;
    }}

    .subject-fact-key {{
      font-size: 10px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-secondary);
      flex-shrink: 0;
    }}

    .subject-fact-val {{
      color: var(--text-primary);
      overflow-wrap: anywhere;
    }}

    .kpi-label {{
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-secondary);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 4px 8px;
    }}

    .kpi-primary {{
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 16.5px;
      font-weight: 600;
      line-height: 1.3;
      color: var(--text-primary);
      white-space: normal;
      overflow-wrap: break-word;
      word-break: break-word;
    }}

    .kpi-meta {{
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 11px;
      line-height: 1.4;
      color: var(--text-secondary);
      white-space: normal;
      overflow-wrap: break-word;
      word-break: break-word;
    }}

    /* Concise Text-First Pane Headers */
    .pane-header {{
      padding: 12px 16px;
      border-bottom: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}

    .pane-title {{
      margin: 0;
      font-family: var(--font-sans);
      font-size: 14px;
      font-weight: 600;
      letter-spacing: -0.01em;
      color: var(--text-primary);
    }}

    .pane-actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }}

    .pane-footer {{
      padding: 9px 16px;
      border-top: 1px solid var(--border);
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 11px;
      line-height: 1.4;
      color: var(--text-secondary);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px 12px;
      min-height: 36px;
    }}

    /* High-Signal Status Indicators (DESIGN.md Section 1 & 5) */
    .status-token {{
      display: inline-flex;
      align-items: center;
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 11px;
      font-weight: 500;
      padding: 1px 7px;
      border-radius: 4px;
      border: 1px solid var(--border);
      color: var(--text-secondary);
      background-color: transparent;
      white-space: nowrap;
    }}

    .status-token.passing {{
      color: var(--viz-emerald);
      border-color: var(--viz-emerald);
    }}

    .status-token.warning {{
      color: var(--viz-amber);
      border-color: var(--viz-amber);
    }}

    .status-token.critical {{
      color: var(--viz-rose);
      border-color: var(--viz-rose);
    }}

    .status-token.nominal {{
      color: var(--viz-teal);
      border-color: var(--viz-teal);
    }}

    .status-token.specialized {{
      color: var(--viz-indigo);
      border-color: var(--viz-indigo);
    }}

    /* ==========================================================================
       4. CHARTS, HEATMAP, SVG NODE MAP, AND 3D STRUCTURAL VIEWPORTS
       ========================================================================== */
    .viz-viewport {{
      position: relative;
      width: 100%;
      flex: 1;
      min-height: 300px;
      background-color: transparent; /* Uncluttered viewport inheriting surface */
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }}

    .viz-svg {{
      width: 100%;
      height: 100%;
      display: block;
      user-select: none;
    }}

    #relationship-map-svg {{
      cursor: grab;
    }}

    #relationship-map-svg:active {{
      cursor: grabbing;
    }}

    #structural-3d-svg {{
      width: 100%;
      height: 310px;
      display: block;
      cursor: grab;
      background: transparent;
    }}

    #structural-3d-svg:active {{
      cursor: grabbing;
    }}

    .legend-row {{
      padding: 8px 16px;
      border-bottom: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 14px;
      font-size: 11px;
      color: var(--text-secondary);
    }}

    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: var(--font-mono);
      font-size: 11px;
    }}

    .legend-swatch {{
      width: 8px;
      height: 8px;
      border-radius: 2px;
      display: inline-block;
    }}

    /* ==========================================================================
       5. FLAT TAB STRIPS & MONOSPACED DATA TABLES (DESIGN.md Section 4)
       ========================================================================== */
    .tab-strip {{
      display: flex;
      align-items: center;
      gap: 2px;
      padding: 0 12px;
      border-bottom: 1px solid var(--border);
      overflow-x: auto;
      background-color: var(--surface);
    }}

    .tab-btn {{
      background: transparent;
      border: none;
      border-bottom: 2px solid transparent;
      padding: 9px 11px;
      font-family: var(--font-sans);
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      cursor: pointer;
      white-space: nowrap;
      transition: color 0.15s ease, border-color 0.15s ease;
    }}

    .tab-btn:hover {{
      color: var(--text-primary);
    }}

    .tab-btn.active {{
      color: var(--text-primary);
      border-bottom-color: var(--viz-teal);
      font-weight: 600;
    }}

    .table-scroll {{
      width: 100%;
      overflow-x: auto;
      max-height: 365px;
      overflow-y: auto;
    }}

    .table-scroll-tall {{
      max-height: 480px;
    }}

    .data-table {{
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 12px;
    }}

    .data-table th {{
      position: sticky;
      top: 0;
      z-index: 2;
      background-color: var(--surface);
      color: var(--text-secondary);
      font-family: var(--font-sans);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      padding: 9px 14px;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}

    .data-table td {{
      padding: 9px 14px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
      color: var(--text-primary);
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 12px;
      overflow-wrap: break-word;
    }}

    .data-table td.prose-cell {{
      font-family: var(--font-sans);
      font-size: 12px;
      overflow-wrap: break-word;
    }}

    .data-table tbody tr:last-child td {{
      border-bottom: none;
    }}

    .data-table tbody tr:hover {{
      background-color: var(--surface-subtle);
    }}

    .section-divider-title {{
      padding: 8px 16px;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-secondary);
      border-top: 1px solid var(--border);
      border-bottom: 1px solid var(--border);
      background-color: var(--bg);
    }}

    /* ==========================================================================
       6. SIDE-BY-SIDE HL7 C-CDA XML & NORMALIZED JSON WORKSPACE
       ========================================================================== */
    .domain-meta-bar {{
      padding: 10px 16px;
      border-bottom: 1px solid var(--border);
      background-color: var(--bg);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 12px;
    }}

    .code-split {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      border-bottom: 1px solid var(--border);
    }}

    @media (max-width: 980px) {{
      .code-split {{
        grid-template-columns: minmax(0, 1fr);
      }}
      .code-pane-left {{
        border-right: none !important;
        border-bottom: 1px solid var(--border);
      }}
    }}

    .code-pane-left {{
      border-right: 1px solid var(--border);
      min-width: 0;
    }}

    .code-pane-right {{
      min-width: 0;
    }}

    .code-pane-bar {{
      padding: 8px 14px;
      border-bottom: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px 10px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--text-secondary);
      background-color: var(--surface);
    }}

    .code-pre {{
      margin: 0;
      padding: 14px;
      max-height: 410px;
      overflow: auto;
      background-color: var(--code-surface);
      color: var(--text-primary);
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 11.5px;
      line-height: 1.55;
      white-space: pre;
    }}

    mark.search-hit {{
      background-color: var(--viz-amber);
      color: #FFFFFF;
      padding: 0 2px;
      border-radius: 2px;
    }}

    .upload-error-banner {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 14px;
      margin-bottom: 12px;
      border: 1px solid var(--viz-rose);
      border-radius: var(--radius-ctrl);
      background-color: var(--surface);
      color: var(--viz-rose);
      font-size: 13px;
      font-weight: 500;
    }}

    .hidden {{
      display: none !important;
    }}
  </style>
</head>
<body>
  <!-- TOP STICKY NAVIGATION & CONTROL SURFACE -->
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand-group">
        <h1 class="brand-title">HL7 C-CDA to JSON Mapping Matrix</h1>
      </div>

      <div class="toolbar-controls">
        <label for="doc-selector" class="hidden">Active Workspace Document</label>
        <select id="doc-selector" class="ctrl-select" aria-label="Select workspace clinical document"></select>

        <input id="local-file-input" type="file" accept=".xml,.ccda,.cda,.json" class="hidden" />
        <button id="load-file-btn" type="button" class="ctrl-btn" title="Inspect local C-CDA XML or JSON file">Load File</button>

        <div class="search-wrap">
          <input
            id="search-input"
            type="search"
            class="ctrl-input"
            placeholder="Filter XPath, JSON, LOINC, RxNorm..."
            aria-label="Filter XPath, JSON, LOINC, RxNorm"
          />
          <span id="search-hit-badge" class="search-badge hidden">0</span>
        </div>

        <div id="stream-status" class="stream-indicator hidden" title="Live SSE workspace stream">
          <span id="stream-dot" class="stream-dot"></span>
          <span id="stream-label">LIVE SSE</span>
        </div>

        <!-- Segmented Theme Selector (DESIGN.md Section 3) -->
        <div class="theme-segmented" role="group" aria-label="Color theme">
          <button
            id="theme-btn-light"
            type="button"
            class="theme-btn"
            title="Light theme"
            aria-label="Light theme"
            data-theme-mode="light"
            aria-pressed="false"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="4"></circle>
              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>
            </svg>
          </button>
          <button
            id="theme-btn-dark"
            type="button"
            class="theme-btn"
            title="Dark theme"
            aria-label="Dark theme"
            data-theme-mode="dark"
            aria-pressed="false"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
            </svg>
          </button>
          <button
            id="theme-btn-system"
            type="button"
            class="theme-btn active"
            title="System theme"
            aria-label="System theme"
            data-theme-mode="system"
            aria-pressed="true"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <rect x="2" y="3" width="20" height="14" rx="2"></rect>
              <path d="M8 21h8M12 17v4"></path>
            </svg>
          </button>
        </div>
      </div>
    </div>
  </header>

  <!-- MAIN SINGLE-LEVEL BENTO WORKSPACE -->
  <main class="workspace-container">
    <div id="upload-error-banner" class="upload-error-banner hidden" role="alert"></div>

    <!-- ROW 1: EMPIRICAL TELEMETRY & CONFORMANCE STRIP -->
    <section class="bento-row bento-telemetry" aria-label="Document Telemetry Summary">
      <div class="bento-pane kpi-pane patient-subject-pane">
        <div class="kpi-label">
          <span>Patient Subject</span>
          <span id="kpi-patient-mrn" class="mono"></span>
        </div>
        <div id="kpi-patient-name" class="patient-subject-name"></div>
        <div class="patient-subject-details">
          <span class="subject-fact"><span class="subject-fact-key">DOB</span><span id="kpi-patient-dob" class="subject-fact-val"></span></span>
          <span class="subject-fact"><span class="subject-fact-key">Sex</span><span id="kpi-patient-gender" class="subject-fact-val"></span></span>
          <span class="subject-fact"><span class="subject-fact-key">Source</span><span id="kpi-patient-file" class="subject-fact-val"></span></span>
        </div>
      </div>

      <div class="bento-pane kpi-pane kpi-compact-pane">
        <div class="kpi-label">
          <span>Conformance</span>
          <span id="kpi-conformance-badge" class="status-token"></span>
        </div>
        <div id="kpi-doc-loinc" class="kpi-primary"></div>
        <div id="kpi-validation-summary" class="kpi-meta"></div>
      </div>

      <div class="bento-pane kpi-pane kpi-compact-pane">
        <div class="kpi-label">
          <span>Clinical Entries</span>
          <span id="kpi-section-count" class="mono"></span>
        </div>
        <div id="kpi-total-entries" class="kpi-primary"></div>
        <div id="kpi-entry-breakdown" class="kpi-meta"></div>
      </div>

      <div class="bento-pane kpi-pane kpi-compact-pane">
        <div class="kpi-label">
          <span>Terminology</span>
          <span id="kpi-active-vocabs" class="mono"></span>
        </div>
        <div id="kpi-resolved-codes" class="kpi-primary"></div>
        <div id="kpi-nullflavor-summary" class="kpi-meta"></div>
      </div>

      <div class="bento-pane kpi-pane provenance-custody-pane">
        <div class="kpi-label">
          <span>Provenance Custody</span>
        </div>
        <div id="kpi-author" class="provenance-author-name"></div>
        <div class="patient-subject-details">
          <span class="subject-fact"><span class="subject-fact-key">ID</span><span id="kpi-doc-id" class="subject-fact-val"></span></span>
          <span class="subject-fact"><span class="subject-fact-key">Date</span><span id="kpi-effective-time" class="subject-fact-val"></span></span>
        </div>
      </div>
    </section>

    <!-- ROW 2: 2D QUANTITATIVE PLOT & TERMINOLOGY CONCENTRATION HEATMAP -->
    <section class="bento-row bento-analytics" aria-label="Quantitative Plots and Terminology Matrix">
      <!-- Quantitative Biomarker & Cohort Plot -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Quantitative Clinical Biomarker &amp; Vital Signs Plot</h2>
          <div class="pane-actions">
            <button id="chart-mode-biomarkers" type="button" class="ctrl-btn active" aria-pressed="true">Biomarker Thresholds</button>
            <button id="chart-mode-cohort" type="button" class="ctrl-btn" aria-pressed="false">Workspace Cohort</button>
          </div>
        </div>
        <div class="legend-row">
          <span class="legend-item"><span class="legend-swatch" style="background:#059669"></span>In-Range</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#0D9488"></span>Nominal</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#4F46E5"></span>Cohort</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#D97706"></span>Borderline</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#E11D48"></span>Out-of-Range</span>
        </div>
        <div class="viz-viewport" style="min-height: 290px;">
          <svg id="quantitative-chart-svg" class="viz-svg" viewBox="0 0 720 280" role="img" aria-label="Quantitative Clinical Biomarker Chart"></svg>
        </div>
        <div class="pane-footer">
          <span id="quant-chart-readout">Hover a bar to inspect value, unit, reference interval, and LOINC code.</span>
        </div>
      </article>

      <!-- Section x Vocabulary Concentration Heatmap -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Terminology Concentration Matrix</h2>
        </div>
        <div class="legend-row">
          <span class="legend-item">0</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#0D9488"></span>Low</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#4F46E5"></span>Medium</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#E11D48"></span>High</span>
        </div>
        <div class="viz-viewport" style="min-height: 290px;">
          <svg id="heatmap-svg" class="viz-svg" viewBox="0 0 520 280" role="img" aria-label="Section by Terminology Concentration Heatmap"></svg>
        </div>
        <div class="pane-footer">
          <span id="heatmap-readout">Hover a matrix cell to inspect resolved codes.</span>
        </div>
      </article>
    </section>

    <!-- ROW 3: INTERACTIVE RELATIONSHIP NODE MAP & 3D STRUCTURAL DATA DIAGRAM -->
    <section class="bento-row bento-spatial" aria-label="Network Topology and 3D Structural Diagram">
      <!-- Interactive Relationship Node Map (DESIGN.md Section 4) -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Interactive Relationship Node Map</h2>
          <div class="pane-actions">
            <button id="graph-zoom-in" type="button" class="ctrl-btn" title="Zoom In" aria-label="Zoom in">+</button>
            <button id="graph-zoom-out" type="button" class="ctrl-btn" title="Zoom Out" aria-label="Zoom out">-</button>
            <button id="graph-reset-btn" type="button" class="ctrl-btn">Reset</button>
          </div>
        </div>
        <div class="viz-viewport" style="min-height: 310px;">
          <svg id="relationship-map-svg" class="viz-svg" viewBox="-430 -300 860 600" role="img" aria-label="Interactive Clinical Relationship Node Map"></svg>
        </div>
        <div class="pane-footer">
          <span id="node-map-readout">Drag to pan, scroll to zoom, or select a node to inspect clinical details.</span>
          <span id="node-map-stats"></span>
        </div>
      </article>

      <!-- Structural Data Diagram (3D Perspective & Orthographic Projection) (DESIGN.md Section 4) -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Structural Data Diagram</h2>
          <div class="pane-actions">
            <label for="molecule-selector" class="hidden">Select 3D Structure</label>
            <select id="molecule-selector" class="ctrl-select" style="max-width: 220px;" aria-label="Select 3D Molecular or Schema Structure"></select>
            <button id="toggle-spin-btn" type="button" class="ctrl-btn active" title="Toggle continuous 3D rotation" aria-pressed="true">Spin</button>
            <button id="toggle-renderer-btn" type="button" class="ctrl-btn" title="Switch between Perspective and Orthographic 3D projection">Perspective 3D</button>
          </div>
        </div>
        <div class="legend-row">
          <span class="legend-item"><span class="legend-swatch" style="background:#0D9488"></span>C / Backbone</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#4F46E5"></span>N / Ring</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#E11D48"></span>O / Carbonyl</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#D97706"></span>S / Heteroatom</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#059669"></span>Pharmacophore</span>
        </div>
        <div class="viz-viewport" style="min-height: 310px;">
          <svg id="structural-3d-svg" class="viz-svg" viewBox="0 0 680 310" role="img" aria-label="3D Structural Data Diagram"></svg>
        </div>
        <div class="pane-footer">
          <span id="molecule-readout"></span>
        </div>
      </article>
    </section>

    <!-- ROW 4: CLINICAL RECORDS & CONFORMANCE / PROVENANCE CITATIONS -->
    <section class="bento-row bento-ledger" aria-label="Clinical Records and Validation Ledger">
      <!-- Extracted Clinical Records Table -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Clinical Records</h2>
          <span id="clinical-ledger-count" class="status-token"></span>
        </div>
        <div class="tab-strip" role="tablist" aria-label="Clinical Record Domains">
          <button type="button" role="tab" aria-selected="true" class="tab-btn active" data-ledger-tab="medications">Medications</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-ledger-tab="allergies">Allergies</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-ledger-tab="problems">Problems &amp; ICD-10</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-ledger-tab="observations">Vitals &amp; Labs</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-ledger-tab="activities">Procedures &amp; Vaccines</button>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead id="clinical-ledger-head"></thead>
            <tbody id="clinical-ledger-body"></tbody>
          </table>
        </div>
      </article>

      <!-- Structural Validation & Provenance Citations -->
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">Conformance &amp; Provenance</h2>
          <span id="validation-overall-token" class="status-token"></span>
        </div>
        <div class="table-scroll" style="max-height: 195px;">
          <table class="data-table">
            <thead>
              <tr>
                <th>Rule</th>
                <th>State</th>
                <th>Finding</th>
              </tr>
            </thead>
            <tbody id="validation-table-body"></tbody>
          </table>
        </div>
        <div class="section-divider-title">Provenance Citations</div>
        <div class="table-scroll" style="max-height: 185px;">
          <table class="data-table">
            <thead>
              <tr>
                <th>Role</th>
                <th>Actor / Organization</th>
                <th>OID / NPI</th>
                <th>XPath</th>
              </tr>
            </thead>
            <tbody id="provenance-table-body"></tbody>
          </table>
        </div>
      </article>
    </section>

    <!-- ROW 5: COMPLETE C-CDA TO JSON MAPPING SPECIFICATION, DUAL CODE INSPECTOR & TERMINOLOGY MATRIX -->
    <section class="bento-row bento-full" aria-label="C-CDA to JSON Mapping Specification">
      <article class="bento-pane">
        <div class="pane-header">
          <h2 class="pane-title">XML-to-JSON Mapping Inspector</h2>
          <div class="pane-actions">
            <button id="slice-mode-live" type="button" class="ctrl-btn active" aria-pressed="true" title="Show live JSON extracted from the selected workspace document">Live Document JSON</button>
            <button id="slice-mode-spec" type="button" class="ctrl-btn" aria-pressed="false" title="Show canonical reference mapping snippet">Reference Snippet</button>
          </div>
        </div>

        <!-- Section Navigation Tabs -->
        <div id="mapping-tabs" class="tab-strip" role="tablist" aria-label="C-CDA Mapping Domains">
          <button type="button" role="tab" aria-selected="true" class="tab-btn active" data-map-tab="header_demographics">Header &amp; Demographics</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="allergies">Allergies &amp; Reactions</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="medications">Medications</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="problems">Problems &amp; Conditions</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="vital_signs">Vital Signs</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="results">Diagnostic Results / Labs</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="immunizations">Immunizations</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="encounters_procedures">Encounters &amp; Procedures</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="social_history_plan">Social History &amp; Care Plan</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="full_files">Full Document (XML &amp; JSON)</button>
          <button type="button" role="tab" aria-selected="false" class="tab-btn" data-map-tab="vocabulary_matrix">Terminology Matrix</button>
        </div>

        <!-- Domain Metadata Banner -->
        <div id="domain-meta-bar" class="domain-meta-bar"></div>

        <!-- Dual XML / JSON Code Panes -->
        <div id="dual-code-workspace" class="code-split">
          <div class="code-pane-left">
            <div class="code-pane-bar">
              <span>HL7 C-CDA XML</span>
              <button id="copy-xml-btn" type="button" class="ctrl-btn" style="height:24px; font-size:11px;">Copy XML</button>
            </div>
            <pre id="xml-code-pre" class="code-pre"><code></code></pre>
          </div>
          <div class="code-pane-right">
            <div class="code-pane-bar">
              <span id="json-pane-label">Parsed JSON</span>
              <button id="copy-json-btn" type="button" class="ctrl-btn" style="height:24px; font-size:11px;">Copy JSON</button>
            </div>
            <pre id="json-code-pre" class="code-pre"><code></code></pre>
          </div>
        </div>

        <!-- Field-by-Field Conversion & Transformation Rules Table -->
        <div id="mapping-rules-container">
          <div class="section-divider-title" style="display:flex; justify-content:space-between; align-items:center;">
            <span>XPath-to-JSON Mapping Rules</span>
            <span id="mapping-field-count" class="mono"></span>
          </div>
          <div class="table-scroll table-scroll-tall">
            <table class="data-table">
              <thead>
                <tr>
                  <th>C-CDA XML XPath</th>
                  <th>JSON Target Path</th>
                  <th>HL7 Type</th>
                  <th>Terminology</th>
                  <th>Transformation &amp; NullFlavor Fallback</th>
                </tr>
              </thead>
              <tbody id="mapping-rules-body"></tbody>
            </table>
          </div>
        </div>

        <!-- Terminology Matrix View (shown when Terminology Matrix tab is active) -->
        <div id="vocab-matrix-container" class="hidden">
          <div class="table-scroll table-scroll-tall">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Vocabulary</th>
                  <th>OID</th>
                  <th>Domain</th>
                  <th>Count</th>
                  <th>Resolved Codes</th>
                </tr>
              </thead>
              <tbody id="vocab-matrix-body"></tbody>
            </table>
          </div>
        </div>
      </article>
    </section>
  </main>

  <!-- EMBEDDED EMPIRICAL WORKSPACE DATA BUNDLE -->
  <script id="ccda-data-bundle" type="application/json">{bundle_json}</script>

  <!-- SELF-CONTAINED DASHBOARD ENGINE -->
  <script>
  (function () {{
    "use strict";

    // =========================================================================
    // 1. STATE & DATA BUNDLE INITIALIZATION
    // =========================================================================
    const rawBundleEl = document.getElementById("ccda-data-bundle");
    const BUNDLE = JSON.parse(rawBundleEl ? rawBundleEl.textContent : "{{}}");

    const PALETTE = {{
      teal: "#0D9488",
      amber: "#D97706",
      indigo: "#4F46E5",
      emerald: "#059669",
      rose: "#E11D48"
    }};

    const state = {{
      themeMode: "system",           // 'light' | 'dark' | 'system'
      resolvedTheme: "light",        // 'light' | 'dark'
      activeDocKey: BUNDLE.active_doc_key || (BUNDLE.documents && BUNDLE.documents[0] ? BUNDLE.documents[0].key : ""),
      chartMode: "biomarkers",       // 'biomarkers' | 'cohort'
      ledgerTab: "medications",
      mapTab: "header_demographics",
      useLiveJsonSlice: true,
      searchQuery: "",
      // Preserved SVG Node Map pan/zoom state (never reset on data or theme updates)
      graph: {{
        panX: 0,
        panY: 0,
        zoom: 1.0,
        dragging: false,
        lastX: 0,
        lastY: 0,
        selectedNodeId: "patient_root"
      }},
      // Preserved 3D Camera & Projection state (never reset on data or theme updates)
      mol3d: {{
        activeId: "",
        rotX: 0.38,
        rotY: -0.52,
        zoom: 1.0,
        autoSpin: true,
        orthographic: false,
        dragging: false,
        lastX: 0,
        lastY: 0,
        hoveredAtom: null,
        projectedAtoms: []
      }}
    }};

    function getActiveDoc() {{
      const docs = BUNDLE.documents || [];
      return docs.find(function (d) {{ return d.key === state.activeDocKey; }}) || docs[0];
    }}

    function escapeHtml(str) {{
      if (str === null || str === undefined) return "";
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }}

    function escapeRegExp(str) {{
      return str.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&");
    }}

    function safeNum(v, fallback) {{
      const n = Number(v);
      return Number.isFinite(n) ? n : (fallback || 0);
    }}

    function safeCssColor(c, fallback) {{
      const s = String(c || "").trim();
      if (/^#[0-9a-fA-F]{{3,8}}$/.test(s) || /^rgb\\(\\s*\\d+\\s*,\\s*\\d+\\s*,\\s*\\d+\\s*\\)$/.test(s)) {{
        return s;
      }}
      return fallback || PALETTE.teal;
    }}

    function highlightAndCount(rawStr, queryOrRe) {{
      const s = String(rawStr === null || rawStr === undefined ? "" : rawStr);
      if (!queryOrRe) return {{ html: escapeHtml(s), count: 0 }};
      const re = queryOrRe instanceof RegExp
        ? new RegExp(queryOrRe.source, queryOrRe.flags)
        : new RegExp(escapeRegExp(queryOrRe), "gi");
      const chunks = [];
      let last = 0;
      let count = 0;
      let m;
      while ((m = re.exec(s)) !== null) {{
        if (m[0].length === 0) break;
        chunks.push(escapeHtml(s.slice(last, m.index)), '<mark class="search-hit">', escapeHtml(m[0]), "</mark>");
        last = m.index + m[0].length;
        count += 1;
      }}
      chunks.push(escapeHtml(s.slice(last)));
      return {{ html: chunks.join(""), count: count }};
    }}

    function highlightRawText(rawStr, queryOrRe) {{
      return highlightAndCount(rawStr, queryOrRe).html;
    }}

    // =========================================================================
    // 2. LIGHT, DARK & CROSS-PLATFORM SYSTEM THEME ENGINE (DESIGN.md Section 3)
    // =========================================================================
    const THEME_STORAGE_KEY = "ccda-dashboard-theme-mode";
    const THEME_BUTTONS = [
      ["theme-btn-light", "light"],
      ["theme-btn-dark", "dark"],
      ["theme-btn-system", "system"]
    ];
    const mediaQueryDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

    function resolveSystemTheme() {{
      if (mediaQueryDark && typeof mediaQueryDark.matches === "boolean") {{
        // Check if browser exposes a valid media query; fall back to host OS bundle if unsupported
        if (mediaQueryDark.media && mediaQueryDark.media !== "not all") {{
          return mediaQueryDark.matches ? "dark" : "light";
        }}
      }}
      return BUNDLE.system_theme === "dark" ? "dark" : "light";
    }}

    function applyThemeMode(mode, persist, skipRender) {{
      if (mode !== "light" && mode !== "dark" && mode !== "system") {{
        mode = "system";
      }}
      const prevResolved = state.resolvedTheme;
      state.themeMode = mode;
      state.resolvedTheme = (mode === "system") ? resolveSystemTheme() : mode;

      document.documentElement.setAttribute("data-theme", state.resolvedTheme);

      THEME_BUTTONS.forEach(function (pair) {{
        const btn = document.getElementById(pair[0]);
        if (!btn) return;
        const isActive = (pair[1] === mode);
        btn.classList.toggle("active", isActive);
        btn.setAttribute("aria-pressed", isActive ? "true" : "false");
      }});

      if (persist) {{
        try {{
          localStorage.setItem(THEME_STORAGE_KEY, mode);
        }} catch (e) {{}}
      }}

      if (skipRender || prevResolved === state.resolvedTheme) return;

      // Cleanly re-render theme-aware visualizations without resetting camera or viewport
      renderQuantitativeChart();
      renderHeatmap();
      renderRelationshipNodeMap();
      draw3DScene();
    }}

    function initTheme() {{
      let saved = "system";
      try {{
        const stored = localStorage.getItem(THEME_STORAGE_KEY);
        if (stored === "light" || stored === "dark" || stored === "system") {{
          saved = stored;
        }}
      }} catch (e) {{}}
      applyThemeMode(saved, false, true);

      if (mediaQueryDark) {{
        const onSystemChange = function () {{
          if (state.themeMode === "system") {{
            applyThemeMode("system", false);
          }}
        }};
        if (typeof mediaQueryDark.addEventListener === "function") {{
          mediaQueryDark.addEventListener("change", onSystemChange);
        }} else if (typeof mediaQueryDark.addListener === "function") {{
          mediaQueryDark.addListener(onSystemChange);
        }}
      }}

      THEME_BUTTONS.forEach(function (pair) {{
        const btn = document.getElementById(pair[0]);
        if (btn) {{
          btn.addEventListener("click", function () {{
            applyThemeMode(btn.getAttribute("data-theme-mode") || pair[1], true);
          }});
        }}
      }});
    }}

    function getThemeColors() {{
      const isDark = state.resolvedTheme === "dark";
      return {{
        isDark: isDark,
        bg: isDark ? "#0D0E11" : "#FAFAF9",
        surface: isDark ? "#16171D" : "#FFFFFF",
        border: isDark ? "#292A30" : "#E7E5E4",
        grid: isDark ? "#292A30" : "#E7E5E4",
        textPrimary: isDark ? "#ECE8E2" : "#1C1917",
        textSecondary: isDark ? "#9A9895" : "#787774"
      }};
    }}

    // =========================================================================
    // 3. TOP TELEMETRY & KPI STRIP
    // =========================================================================
    function formatPatientIdBadge(mrn) {{
      const m = String(mrn || "").trim();
      if (!m || m.toLowerCase() === "unspecified") return "ID Unspecified";
      return /^mrn/i.test(m) ? m : ("ID " + m);
    }}

    function renderTelemetryStrip() {{
      const doc = getActiveDoc();
      if (!doc) return;

      document.getElementById("kpi-patient-name").textContent = doc.patient_name;
      document.getElementById("kpi-patient-mrn").textContent = formatPatientIdBadge(doc.mrn);
      document.getElementById("kpi-patient-dob").textContent = doc.dob || "Unspecified";
      document.getElementById("kpi-patient-gender").textContent = doc.gender || "Unspecified";
      document.getElementById("kpi-patient-file").textContent = doc.filename || "Unspecified";

      const confBadge = document.getElementById("kpi-conformance-badge");
      if (doc.conformance === "PASS") {{
        confBadge.className = "status-token passing";
        confBadge.textContent = "VALIDATED";
      }} else if (doc.conformance === "WARN") {{
        confBadge.className = "status-token warning";
        confBadge.textContent = doc.warn_count + " WARNING" + (doc.warn_count === 1 ? "" : "S");
      }} else {{
        confBadge.className = "status-token critical";
        confBadge.textContent = "NON-CONFORMING";
      }}
      document.getElementById("kpi-doc-loinc").textContent = "LOINC " + doc.doc_loinc;
      document.getElementById("kpi-validation-summary").textContent = doc.doc_loinc_name;

      const c = doc.counts || {{}};
      const totalEntries = (c.allergies || 0) + (c.medications || 0) + (c.problems || 0) +
        (c.vitals || 0) + (c.labs || 0) + (c.procedures || 0) + (c.immunizations || 0) + (c.encounters || 0);
      document.getElementById("kpi-section-count").textContent = doc.section_count + " Sections";
      document.getElementById("kpi-total-entries").textContent = totalEntries + " Entries";
      document.getElementById("kpi-entry-breakdown").textContent =
        "Meds " + (c.medications || 0) + " | Prob " + (c.problems || 0) + " | Aller " + (c.allergies || 0) + " | Obs " + ((c.vitals || 0) + (c.labs || 0));

      const totalSys = (doc.code_systems || []).length || 7;
      const activeSys = (doc.code_systems || []).filter(function (cs) {{ return (cs.codes || []).length > 0; }}).length;
      document.getElementById("kpi-active-vocabs").textContent = activeSys + " / " + totalSys + " Active";
      document.getElementById("kpi-resolved-codes").textContent = doc.total_resolved_codes + " Codes";
      document.getElementById("kpi-nullflavor-summary").textContent =
        doc.null_flavor_count === 0
          ? "0 nullFlavor fallbacks"
          : doc.null_flavor_count + " nullFlavor / coercion guard" + (doc.null_flavor_count === 1 ? "" : "s");

      const firstAuthor = (doc.provenance_records || []).find(function (p) {{ return p.role.indexOf("Author") === 0; }});
      document.getElementById("kpi-author").textContent = firstAuthor ? firstAuthor.actor.split("(")[0].trim() : doc.doc_title;
      document.getElementById("kpi-doc-id").textContent = doc.doc_id || "Unspecified";
      document.getElementById("kpi-effective-time").textContent = doc.doc_date || "Unspecified";
    }}

    // =========================================================================
    // 4. 2D QUANTITATIVE CLINICAL BIOMARKER & COHORT PLOT (DESIGN.md Section 5)
    // =========================================================================
    function stateColor(st) {{
      if (st === "critical") return PALETTE.rose;
      if (st === "warning") return PALETTE.amber;
      if (st === "passing") return PALETTE.emerald;
      if (st === "specialized") return PALETTE.indigo;
      return PALETTE.teal;
    }}

    const DEFAULT_QUANT_READOUT = "Hover a bar to inspect value, unit, reference interval, and LOINC code.";
    const DEFAULT_HEATMAP_READOUT = "Hover a matrix cell to inspect resolved codes.";
    const DEFAULT_NODE_MAP_READOUT = "Drag to pan, scroll to zoom, or select a node to inspect clinical details.";

    function renderQuantitativeChart() {{
      const svg = document.getElementById("quantitative-chart-svg");
      const doc = getActiveDoc();
      if (!svg || !doc) return;
      const quantReadout = document.getElementById("quant-chart-readout");
      if (quantReadout) quantReadout.textContent = DEFAULT_QUANT_READOUT;
      const tc = getThemeColors();

      const W = 720, H = 280;
      const padL = 160, padR = 96, padT = 20, padB = 34;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      if (state.chartMode === "cohort") {{
        // Multi-document comparison bar chart across workspace files
        const docs = BUNDLE.documents || [];
        const cats = [
          {{ key: "medications", label: "Medications" }},
          {{ key: "allergies", label: "Allergies" }},
          {{ key: "problems", label: "Problems / Dx" }},
          {{ key: "vitals", label: "Vital Signs" }},
          {{ key: "labs", label: "Lab Results" }},
          {{ key: "procedures", label: "Procedures" }},
          {{ key: "immunizations", label: "Immunizations" }}
        ];
        let maxVal = 6;
        docs.forEach(function (d) {{
          cats.forEach(function (cat) {{
            const v = (d.counts && d.counts[cat.key]) || 0;
            if (v > maxVal) maxVal = v;
          }});
        }});

        const seriesColors = [PALETTE.teal, PALETTE.indigo, PALETTE.emerald, PALETTE.amber];
        let parts = [];

        // Subtle quantitative axis gridlines (#E7E5E4 light / #292A30 dark)
        const ticks = 5;
        for (let i = 0; i <= ticks; i++) {{
          const val = Math.round((maxVal / ticks) * i);
          const x = padL + (val / maxVal) * plotW;
          parts.push('<line x1="' + x.toFixed(1) + '" y1="' + padT + '" x2="' + x.toFixed(1) + '" y2="' + (padT + plotH) + '" stroke="' + tc.grid + '" stroke-width="1"/>');
          parts.push('<text x="' + x.toFixed(1) + '" y="' + (H - 10) + '" fill="' + tc.textSecondary + '" font-family="IBM Plex Mono, monospace" font-size="10" text-anchor="middle">' + val + '</text>');
        }}

        const rowH = plotH / cats.length;
        const barGroupH = Math.min(24, rowH * 0.74);
        const singleBarH = Math.max(3.5, barGroupH / Math.max(1, docs.length));

        cats.forEach(function (cat, rIdx) {{
          const cy = padT + rIdx * rowH + rowH / 2;
          parts.push('<text x="' + (padL - 10) + '" y="' + (cy + 3.5).toFixed(1) + '" fill="' + tc.textPrimary + '" font-family="DM Sans, sans-serif" font-size="11.5" text-anchor="end">' + escapeHtml(cat.label) + '</text>');
          docs.forEach(function (d, dIdx) {{
            const val = (d.counts && d.counts[cat.key]) || 0;
            const bw = Math.max(2, (val / maxVal) * plotW);
            const by = cy - barGroupH / 2 + dIdx * singleBarH;
            const col = seriesColors[dIdx % seriesColors.length];
            const isSelectedDoc = d.key === doc.key;
            const opacity = isSelectedDoc ? "1" : "0.62";
            const tip = d.patient_name + " (" + d.filename + ") - " + cat.label + ": " + val + " entries";
            parts.push(
              '<rect class="quant-bar" data-tip="' + escapeHtml(tip) + '" x="' + padL + '" y="' + by.toFixed(1) +
              '" width="' + bw.toFixed(1) + '" height="' + Math.max(2.5, singleBarH - 1.2).toFixed(1) +
              '" rx="2" fill="' + col + '" fill-opacity="' + opacity + '"/>'
            );
          }});
        }});

        svg.innerHTML = parts.join("");
        bindChartHover(svg, "quant-chart-readout");
        return;
      }}

      // Default Mode: Empirical Biomarkers & Vital Signs vs Upper Reference Limit (100%)
      const items = (doc.quantitative_metrics || []).slice(0, 8);

      if (items.length === 0) {{
        svg.innerHTML = '<text x="360" y="140" fill="' + tc.textSecondary + '" font-family="IBM Plex Mono, monospace" font-size="12" text-anchor="middle">No numeric PQ observations in active document.</text>';
        return;
      }}

      const maxPct = 160;
      let parts = [];

      [0, 40, 80, 100, 120, 160].forEach(function (pct) {{
        const x = padL + (pct / maxPct) * plotW;
        const isThreshold = pct === 100;
        const stroke = isThreshold ? PALETTE.amber : tc.grid;
        const dash = isThreshold ? ' stroke-dasharray="4 3"' : "";
        parts.push('<line x1="' + x.toFixed(1) + '" y1="' + padT + '" x2="' + x.toFixed(1) + '" y2="' + (padT + plotH) + '" stroke="' + stroke + '" stroke-width="1"' + dash + '/>');
        parts.push('<text x="' + x.toFixed(1) + '" y="' + (H - 10) + '" fill="' + (isThreshold ? PALETTE.amber : tc.textSecondary) + '" font-family="IBM Plex Mono, monospace" font-size="10" text-anchor="middle">' + pct + '%</text>');
      }});

      const rowH = plotH / items.length;
      items.forEach(function (m, idx) {{
        const cy = padT + idx * rowH + rowH / 2;
        const barH = Math.min(15, rowH * 0.56);
        const normPct = Math.max(0, safeNum(m.norm_pct, 0));
        const bw = Math.max(4, (Math.min(maxPct, normPct) / maxPct) * plotW);
        const col = stateColor(m.state);

        // Reference interval band (if low & high bounds exist)
        if (m.ref_low !== null && m.ref_high !== null && safeNum(m.ref_high, 0) > 0) {{
          const rawRx1 = padL + ((safeNum(m.ref_low, 0) / safeNum(m.ref_high, 1)) * 100 / maxPct) * plotW;
          const rx2 = padL + (100 / maxPct) * plotW;
          const rx1 = Math.max(padL, Math.min(rx2, rawRx1));
          parts.push(
            '<rect x="' + rx1.toFixed(1) + '" y="' + (cy - barH * 0.72).toFixed(1) +
            '" width="' + Math.max(2, rx2 - rx1).toFixed(1) + '" height="' + (barH * 1.44).toFixed(1) +
            '" fill="' + PALETTE.teal + '" fill-opacity="0.10" rx="2"/>'
          );
        }}

        const refTxt = (m.ref_low !== null && m.ref_high !== null)
          ? " [Ref: " + m.ref_low + "-" + m.ref_high + " " + m.unit + "]"
          : "";
        const tip = m.full_label + " (LOINC " + m.code + "): " + m.value + " " + m.unit + refTxt + " | " + m.state.toUpperCase();

        parts.push('<text x="' + (padL - 10) + '" y="' + (cy + 3.5).toFixed(1) + '" fill="' + tc.textPrimary + '" font-family="DM Sans, sans-serif" font-size="11.5" text-anchor="end">' + escapeHtml(m.label) + '</text>');
        parts.push(
          '<rect class="quant-bar" data-tip="' + escapeHtml(tip) + '" x="' + padL + '" y="' + (cy - barH / 2).toFixed(1) +
          '" width="' + bw.toFixed(1) + '" height="' + barH.toFixed(1) + '" rx="3" fill="' + col + '"/>'
        );
        parts.push(
          '<text x="' + (padL + bw + 6).toFixed(1) + '" y="' + (cy + 3.5).toFixed(1) +
          '" fill="' + tc.textSecondary + '" font-family="IBM Plex Mono, monospace" font-size="10.5">' +
          escapeHtml(m.value + " " + m.unit) + '</text>'
        );
      }});

      svg.innerHTML = parts.join("");
      bindChartHover(svg, "quant-chart-readout");
    }}

    function bindChartHover(svg, readoutId) {{
      const readout = document.getElementById(readoutId);
      svg.querySelectorAll(".quant-bar").forEach(function (el) {{
        el.style.cursor = "pointer";
        el.addEventListener("mouseenter", function () {{
          if (readout) readout.textContent = el.getAttribute("data-tip") || "";
          el.setAttribute("stroke", getThemeColors().textPrimary);
          el.setAttribute("stroke-width", "1");
        }});
        el.addEventListener("mouseleave", function () {{
          el.removeAttribute("stroke");
        }});
      }});
    }}

    // =========================================================================
    // 5. SECTION x TERMINOLOGY CONCENTRATION HEATMAP (DESIGN.md Section 5)
    //    Smooth transition: Surface -> Vibrant Teal (#0D9488) -> Vivid Indigo (#4F46E5) -> Deep Rose (#E11D48)
    // =========================================================================
    function hexToRgb(hex) {{
      const clean = hex.replace("#", "");
      return [
        parseInt(clean.substring(0, 2), 16),
        parseInt(clean.substring(2, 4), 16),
        parseInt(clean.substring(4, 6), 16)
      ];
    }}

    function lerpRgb(a, b, t) {{
      const r = Math.round(a[0] + (b[0] - a[0]) * t);
      const g = Math.round(a[1] + (b[1] - a[1]) * t);
      const bl = Math.round(a[2] + (b[2] - a[2]) * t);
      return "rgb(" + r + "," + g + "," + bl + ")";
    }}

    const PALETTE_RGB = {{
      teal: hexToRgb(PALETTE.teal),
      indigo: hexToRgb(PALETTE.indigo),
      rose: hexToRgb(PALETTE.rose)
    }};
    const SHORT_COL_LABELS = {{ "SNOMED CT": "SNOMED", "ICD-10-CM": "ICD-10" }};

    function heatmapRampColor(t, surfaceHex, surfaceRgb) {{
      if (t <= 0) return surfaceHex;
      if (t <= 0.38) return lerpRgb(surfaceRgb, PALETTE_RGB.teal, Math.max(0.22, t / 0.38));
      if (t <= 0.72) return lerpRgb(PALETTE_RGB.teal, PALETTE_RGB.indigo, (t - 0.38) / 0.34);
      return lerpRgb(PALETTE_RGB.indigo, PALETTE_RGB.rose, Math.min(1, (t - 0.72) / 0.28));
    }}

    function renderHeatmap() {{
      const svg = document.getElementById("heatmap-svg");
      const doc = getActiveDoc();
      if (!svg || !doc || !doc.heatmap) return;
      const tc = getThemeColors();
      const surfaceRgb = hexToRgb(tc.surface);

      const rows = doc.heatmap.rows || [];
      const cols = doc.heatmap.cols || [];
      const cells = doc.heatmap.cells || [];

      let maxCount = 1;
      cells.forEach(function (r) {{
        r.forEach(function (c) {{
          if (c.count > maxCount) maxCount = c.count;
        }});
      }});

      const W = 520, H = 280;
      const padL = 118, padR = 14, padT = 32, padB = 12;
      const cellW = (W - padL - padR) / Math.max(1, cols.length);
      const cellH = (H - padT - padB) / Math.max(1, rows.length);

      let parts = [];
      cols.forEach(function (colName, cIdx) {{
        const cx = padL + cIdx * cellW + cellW / 2;
        const shortCol = SHORT_COL_LABELS[colName] || colName;
        parts.push(
          '<text x="' + cx.toFixed(1) + '" y="21" fill="' + tc.textSecondary +
          '" font-family="IBM Plex Mono, monospace" font-size="10" font-weight="500" text-anchor="middle">' +
          escapeHtml(shortCol) + '</text>'
        );
      }});

      rows.forEach(function (rowName, rIdx) {{
        const ry = padT + rIdx * cellH;
        parts.push(
          '<text x="' + (padL - 8) + '" y="' + (ry + cellH / 2 + 3.5).toFixed(1) +
          '" fill="' + tc.textPrimary + '" font-family="DM Sans, sans-serif" font-size="11" text-anchor="end">' +
          escapeHtml(rowName) + '</text>'
        );

        cols.forEach(function (colName, cIdx) {{
          const rawCell = (cells[rIdx] && cells[rIdx][cIdx]) || {{ count: 0, examples: [] }};
          const cellCount = safeNum(rawCell.count, 0);
          const cellExamples = Array.isArray(rawCell.examples) ? rawCell.examples : [];
          const norm = cellCount === 0 ? 0 : Math.min(1, cellCount / maxCount);
          const fill = heatmapRampColor(norm, tc.surface, surfaceRgb);
          const cx = padL + cIdx * cellW;
          const textFill = cellCount === 0 ? tc.textSecondary : (norm > 0.25 ? "#FFFFFF" : tc.textPrimary);
          const exStr = cellExamples.length
            ? cellExamples.join(" | ")
            : "0 codes in this section";
          const tip = rowName + " x " + colName + ": " + cellCount + " code(s) - " + exStr;

          parts.push(
            '<g class="hm-cell" data-tip="' + escapeHtml(tip) + '" style="cursor:pointer">' +
            '<rect x="' + (cx + 1.5).toFixed(1) + '" y="' + (ry + 1.5).toFixed(1) +
            '" width="' + Math.max(4, cellW - 3).toFixed(1) + '" height="' + Math.max(4, cellH - 3).toFixed(1) +
            '" rx="4" fill="' + fill + '" stroke="' + tc.border + '" stroke-width="1"/>' +
            '<text x="' + (cx + cellW / 2).toFixed(1) + '" y="' + (ry + cellH / 2 + 3.5).toFixed(1) +
            '" fill="' + textFill + '" font-family="IBM Plex Mono, monospace" font-size="10.5" font-weight="500" text-anchor="middle">' +
            cellCount + '</text></g>'
          );
        }});
      }});

      svg.innerHTML = parts.join("");
      const readout = document.getElementById("heatmap-readout");
      if (readout) readout.textContent = DEFAULT_HEATMAP_READOUT;
      svg.querySelectorAll(".hm-cell").forEach(function (g) {{
        g.addEventListener("mouseenter", function () {{
          if (readout) readout.textContent = g.getAttribute("data-tip") || "";
          const rect = g.querySelector("rect");
          if (rect) rect.setAttribute("stroke", tc.textPrimary);
        }});
        g.addEventListener("mouseleave", function () {{
          const rect = g.querySelector("rect");
          if (rect) rect.setAttribute("stroke", tc.border);
        }});
      }});
    }}

    // =========================================================================
    // 6. INTERACTIVE RELATIONSHIP NODE MAP (SVG PAN & ZOOM, UNCLUTTERED SURFACE)
    // =========================================================================
    function renderRelationshipNodeMap() {{
      const svg = document.getElementById("relationship-map-svg");
      const doc = getActiveDoc();
      if (!svg || !doc || !doc.relationship_graph) return;
      const tc = getThemeColors();

      const nodes = doc.relationship_graph.nodes || [];
      const edges = doc.relationship_graph.edges || [];
      const nodeMap = {{}};
      nodes.forEach(function (n) {{ nodeMap[n.id] = n; }});

      if (!nodeMap[state.graph.selectedNodeId] && nodes.length > 0) {{
        state.graph.selectedNodeId = nodes[0].id;
      }}

      let edgeParts = [];
      edges.forEach(function (e) {{
        const s = nodeMap[e.source];
        const t = nodeMap[e.target];
        if (!s || !t) return;
        const sx = safeNum(s.x, 0);
        const sy = safeNum(s.y, 0);
        const tx2 = safeNum(t.x, 0);
        const ty2 = safeNum(t.y, 0);
        const eCol = safeCssColor(e.color, PALETTE.teal);
        const dash = e.kind === "INDICATED_FOR" ? ' stroke-dasharray="4 3"' : "";
        const opacity = e.kind === "INDICATED_FOR" ? "0.75" : "0.38";
        edgeParts.push(
          '<line x1="' + sx + '" y1="' + sy + '" x2="' + tx2 + '" y2="' + ty2 +
          '" stroke="' + eCol + '" stroke-opacity="' + opacity + '" stroke-width="1.5"' + dash + '/>'
        );
      }});

      let nodeParts = [];
      nodes.forEach(function (n) {{
        const isRoot = n.ring === 0;
        const isHub = n.ring === 1;
        const r = isRoot ? 20 : (isHub ? 13 : 9);
        const nx = safeNum(n.x, 0);
        const ny = safeNum(n.y, 0);
        const nCol = safeCssColor(n.color, PALETTE.teal);
        const isSelected = n.id === state.graph.selectedNodeId;
        const outerRing = isSelected
          ? '<circle cx="' + nx + '" cy="' + ny + '" r="' + (r + 4) + '" fill="none" stroke="' + tc.textPrimary + '" stroke-width="1.25"/>'
          : "";
        const fontSize = isRoot ? "11.5" : (isHub ? "10.5" : "9.8");
        const labelY = ny + r + 12;
        const subY = labelY + 11;

        nodeParts.push(
          '<g class="graph-node" data-node-id="' + escapeHtml(n.id) + '" style="cursor:pointer">' +
          outerRing +
          '<circle cx="' + nx + '" cy="' + ny + '" r="' + r + '" fill="' + nCol + '" fill-opacity="' + (isRoot ? "0.95" : "0.88") + '" stroke="' + tc.surface + '" stroke-width="1.5"/>' +
          '<text x="' + nx + '" y="' + labelY + '" fill="' + tc.textPrimary + '" font-family="DM Sans, sans-serif" font-size="' + fontSize + '" font-weight="' + (isHub || isRoot ? "600" : "500") + '" text-anchor="middle">' + escapeHtml(n.label) + '</text>' +
          '<text x="' + nx + '" y="' + subY + '" fill="' + tc.textSecondary + '" font-family="IBM Plex Mono, monospace" font-size="9" text-anchor="middle">' + escapeHtml(n.sublabel || "") + '</text>' +
          '</g>'
        );
      }});

      const tx = state.graph.panX.toFixed(1);
      const ty = state.graph.panY.toFixed(1);
      const sc = state.graph.zoom.toFixed(3);
      svg.innerHTML = '<g id="graph-camera-group" transform="translate(' + tx + ',' + ty + ') scale(' + sc + ')">' +
        edgeParts.join("") + nodeParts.join("") + '</g>';
      graphCameraEl = document.getElementById("graph-camera-group");

      document.getElementById("node-map-stats").textContent = nodes.length + " Nodes | " + edges.length + " Edges";
      const selNode = nodeMap[state.graph.selectedNodeId];
      const nodeReadout = document.getElementById("node-map-readout");
      if (nodeReadout) {{
        nodeReadout.textContent = selNode ? selNode.detail : DEFAULT_NODE_MAP_READOUT;
      }}

      svg.querySelectorAll(".graph-node").forEach(function (g) {{
        g.addEventListener("click", function (ev) {{
          ev.stopPropagation();
          state.graph.selectedNodeId = g.getAttribute("data-node-id") || "patient_root";
          renderRelationshipNodeMap();
        }});
      }});
    }}

    let graphCameraEl = null;
    function updateGraphCameraTransform() {{
      const g = graphCameraEl || document.getElementById("graph-camera-group");
      if (g) {{
        g.setAttribute(
          "transform",
          "translate(" + state.graph.panX.toFixed(1) + "," + state.graph.panY.toFixed(1) + ") scale(" + state.graph.zoom.toFixed(3) + ")"
        );
      }}
    }}

    function initGraphInteractions() {{
      const svg = document.getElementById("relationship-map-svg");
      if (!svg) return;

      svg.addEventListener("mousedown", function (e) {{
        state.graph.dragging = true;
        state.graph.lastX = e.clientX;
        state.graph.lastY = e.clientY;
      }});
      window.addEventListener("mousemove", function (e) {{
        if (!state.graph.dragging) return;
        const dx = e.clientX - state.graph.lastX;
        const dy = e.clientY - state.graph.lastY;
        state.graph.lastX = e.clientX;
        state.graph.lastY = e.clientY;
        state.graph.panX += dx * 1.1;
        state.graph.panY += dy * 1.1;
        updateGraphCameraTransform();
      }});
      window.addEventListener("mouseup", function () {{
        state.graph.dragging = false;
      }});
      svg.addEventListener("wheel", function (e) {{
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.1 : 0.91;
        state.graph.zoom = Math.min(2.6, Math.max(0.45, state.graph.zoom * factor));
        updateGraphCameraTransform();
      }}, {{ passive: false }});

      document.getElementById("graph-zoom-in").addEventListener("click", function () {{
        state.graph.zoom = Math.min(2.6, state.graph.zoom * 1.18);
        updateGraphCameraTransform();
      }});
      document.getElementById("graph-zoom-out").addEventListener("click", function () {{
        state.graph.zoom = Math.max(0.45, state.graph.zoom * 0.84);
        updateGraphCameraTransform();
      }});
      document.getElementById("graph-reset-btn").addEventListener("click", function () {{
        state.graph.panX = 0;
        state.graph.panY = 0;
        state.graph.zoom = 1.0;
        updateGraphCameraTransform();
      }});
    }}

    // =========================================================================
    // 7. 3D STRUCTURAL DATA DIAGRAM (DEPTH-SORTED SVG PROJECTION ENGINE)
    // =========================================================================
    function atomRoleHex(role) {{
      if (role === "pharmacophore") return PALETTE.emerald;
      if (role === "nitrogen") return PALETTE.indigo;
      if (role === "oxygen") return PALETTE.rose;
      if (role === "amber") return PALETTE.amber;
      return PALETTE.teal;
    }}

    let svg3dEl = null;
    let svg3dRect = null;
    let mol3dVisible = true;

    function init3DRenderer() {{
      const svg3d = document.getElementById("structural-3d-svg");
      if (!svg3d) return;
      svg3dEl = svg3d;

      updateRendererButtons();

      // Mouse rotation, wheel zoom, and atom hover inspection
      svg3d.addEventListener("mousedown", function (e) {{
        state.mol3d.dragging = true;
        state.mol3d.lastX = e.clientX;
        state.mol3d.lastY = e.clientY;
      }});
      window.addEventListener("mousemove", function (e) {{
        if (!state.mol3d.dragging) return;
        const dx = e.clientX - state.mol3d.lastX;
        const dy = e.clientY - state.mol3d.lastY;
        state.mol3d.lastX = e.clientX;
        state.mol3d.lastY = e.clientY;
        state.mol3d.rotY += dx * 0.011;
        state.mol3d.rotX = Math.max(-1.45, Math.min(1.45, state.mol3d.rotX + dy * 0.011));
        draw3DScene();
      }});
      svg3d.addEventListener("mouseenter", function () {{
        svg3dRect = svg3d.getBoundingClientRect();
      }});
      window.addEventListener("resize", function () {{
        svg3dRect = null;
      }});
      svg3d.addEventListener("mousemove", function (e) {{
        if (state.mol3d.dragging) return;
        const rect = svg3dRect || (svg3dRect = svg3d.getBoundingClientRect());
        const mx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 680;
        const my = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 310;
        let hit = null;
        for (let i = state.mol3d.projectedAtoms.length - 1; i >= 0; i--) {{
          const pa = state.mol3d.projectedAtoms[i];
          const d2 = (mx - pa.sx) * (mx - pa.sx) + (my - pa.sy) * (my - pa.sy);
          if (d2 <= (pa.radius + 5) * (pa.radius + 5)) {{
            hit = pa;
            break;
          }}
        }}
        if (hit !== state.mol3d.hoveredAtom) {{
          state.mol3d.hoveredAtom = hit;
          updateMoleculeReadout();
        }}
      }});
      svg3d.addEventListener("mouseleave", function () {{
        svg3dRect = null;
        if (state.mol3d.hoveredAtom) {{
          state.mol3d.hoveredAtom = null;
          updateMoleculeReadout();
        }}
      }});
      window.addEventListener("mouseup", function () {{
        state.mol3d.dragging = false;
      }});
      svg3d.addEventListener("wheel", function (e) {{
        e.preventDefault();
        const f = e.deltaY < 0 ? 1.09 : 0.92;
        state.mol3d.zoom = Math.max(0.55, Math.min(2.2, state.mol3d.zoom * f));
        draw3DScene();
      }}, {{ passive: false }});

      document.getElementById("toggle-spin-btn").addEventListener("click", function (ev) {{
        state.mol3d.autoSpin = !state.mol3d.autoSpin;
        ev.currentTarget.classList.toggle("active", state.mol3d.autoSpin);
        ev.currentTarget.setAttribute("aria-pressed", state.mol3d.autoSpin ? "true" : "false");
        if (state.mol3d.autoSpin) schedule3DSpin();
      }});

      document.getElementById("toggle-renderer-btn").addEventListener("click", function () {{
        state.mol3d.orthographic = !state.mol3d.orthographic;
        updateRendererButtons();
        draw3DScene();
      }});

      document.addEventListener("visibilitychange", function () {{
        if (!document.hidden && state.mol3d.autoSpin && mol3dVisible) schedule3DSpin();
      }});

      if (typeof IntersectionObserver === "function") {{
        const observer = new IntersectionObserver(function (entries) {{
          mol3dVisible = entries.some(function (en) {{ return en.isIntersecting; }});
          if (mol3dVisible && state.mol3d.autoSpin) schedule3DSpin();
        }}, {{ threshold: 0.05 }});
        observer.observe(svg3d);
      }}

      schedule3DSpin();
    }}

    function updateRendererButtons() {{
      const btn = document.getElementById("toggle-renderer-btn");
      if (btn) {{
        btn.textContent = state.mol3d.orthographic ? "Orthographic 3D" : "Perspective 3D";
      }}
    }}

    function populateMoleculeSelector() {{
      const doc = getActiveDoc();
      const sel = document.getElementById("molecule-selector");
      if (!doc || !sel) return;
      const mols = BUNDLE.molecules || {{}};
      const ids = (doc.active_molecules && doc.active_molecules.length)
        ? doc.active_molecules
        : Object.keys(mols);

      // Preserve current activeId if still relevant, else switch to first active compound for this patient
      if (!state.mol3d.activeId || ids.indexOf(state.mol3d.activeId) === -1) {{
        state.mol3d.activeId = ids[0];
        state.mol3d.hoveredAtom = null;
      }}

      sel.innerHTML = ids.map(function (id) {{
        const m = mols[id];
        if (!m) return "";
        const selected = id === state.mol3d.activeId ? " selected" : "";
        return '<option value="' + escapeHtml(id) + '"' + selected + '>' +
          escapeHtml(m.name + " [" + m.rxnorm + "]") + '</option>';
      }}).join("");

      updateMoleculeReadout();
    }}

    function updateMoleculeReadout() {{
      const m = (BUNDLE.molecules || {{}})[state.mol3d.activeId];
      const readout = document.getElementById("molecule-readout");
      if (!m || !readout) return;
      if (state.mol3d.hoveredAtom) {{
        readout.textContent = m.name + " (" + m.formula + ") | Node: " + state.mol3d.hoveredAtom.label;
      }} else {{
        readout.textContent = m.name + " (" + m.formula + ") - " + m.clinical_role;
      }}
    }}

    function getMoleculeBounds(mol) {{
      if (mol._bounds) return mol._bounds;
      const atoms = mol.atoms || [];
      let cx = 0, cy = 0, cz = 0;
      atoms.forEach(function (a) {{ cx += a.x; cy += a.y; cz += a.z; }});
      const n = Math.max(1, atoms.length);
      cx /= n; cy /= n; cz /= n;

      let maxR = 1.5;
      atoms.forEach(function (a) {{
        const dx = a.x - cx, dy = a.y - cy, dz = a.z - cz;
        const r = Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (r > maxR) maxR = r;
      }});
      mol._bounds = {{ cx: cx, cy: cy, cz: cz, maxR: maxR }};
      return mol._bounds;
    }}

    function projectMolecule(mol, width, height) {{
      const atoms = mol.atoms || [];
      const bounds = getMoleculeBounds(mol);
      const cx = bounds.cx, cy = bounds.cy, cz = bounds.cz, maxR = bounds.maxR;

      const cosY = Math.cos(state.mol3d.rotY), sinY = Math.sin(state.mol3d.rotY);
      const cosX = Math.cos(state.mol3d.rotX), sinX = Math.sin(state.mol3d.rotX);
      const scale = (Math.min(width, height) * 0.36 * state.mol3d.zoom) / maxR;
      const fov = 5.5;

      return atoms.map(function (a, idx) {{
        const x0 = (a.x - cx) / maxR;
        const y0 = (a.y - cy) / maxR;
        const z0 = (a.z - cz) / maxR;

        // Rotate Y then X
        const x1 = x0 * cosY + z0 * sinY;
        const z1 = -x0 * sinY + z0 * cosY;
        const y2 = y0 * cosX - z1 * sinX;
        const z2 = y0 * sinX + z1 * cosX;

        const persp = state.mol3d.orthographic ? 1.0 : (fov / (fov - z2 * 1.35));
        const sx = width / 2 + x1 * maxR * scale * persp;
        const sy = height / 2 - y2 * maxR * scale * persp;
        const hex = atomRoleHex(a.role);
        const baseRad = a.el.length > 1 ? 10.5 : (a.el === "C" ? 8.2 : 9.4);

        return {{
          idx: idx,
          el: a.el,
          label: a.label,
          hex: hex,
          sx: sx,
          sy: sy,
          z: z2,
          radius: Math.max(5, baseRad * persp * Math.sqrt(state.mol3d.zoom))
        }};
      }});
    }}

    function draw3DScene() {{
      const svg3d = svg3dEl || document.getElementById("structural-3d-svg");
      const mol = (BUNDLE.molecules || {{}})[state.mol3d.activeId];
      if (!svg3d || !mol) return;

      const W = 680;
      const H = 310;
      const proj = projectMolecule(mol, W, H);
      state.mol3d.projectedAtoms = proj.slice().sort(function (a, b) {{ return a.z - b.z; }});

      const tc = getThemeColors();
      const parts = [];

      (mol.bonds || []).forEach(function (b) {{
        const pA = proj[b[0]];
        const pB = proj[b[1]];
        if (!pA || !pB) return;
        const dx = pB.sx - pA.sx, dy = pB.sy - pA.sy;
        const len = Math.max(1, Math.sqrt(dx * dx + dy * dy));
        const nx = (-dy / len) * 2.6, ny = (dx / len) * 2.6;
        const offsets = b[2] === 2 ? [-1, 1] : [0];
        offsets.forEach(function (k) {{
          parts.push(
            '<line x1="' + (pA.sx + nx * k).toFixed(1) + '" y1="' + (pA.sy + ny * k).toFixed(1) +
            '" x2="' + (pB.sx + nx * k).toFixed(1) + '" y2="' + (pB.sy + ny * k).toFixed(1) +
            '" stroke="' + pA.hex + '" stroke-opacity="0.54" stroke-width="2"/>'
          );
        }});
      }});

      state.mol3d.projectedAtoms.forEach(function (p) {{
        const depthOpacity = Math.max(0.76, Math.min(1.0, 0.88 + p.z * 0.14)).toFixed(2);
        parts.push(
          '<g>' +
          '<circle cx="' + p.sx.toFixed(1) + '" cy="' + p.sy.toFixed(1) + '" r="' + p.radius.toFixed(1) +
          '" fill="' + p.hex + '" fill-opacity="' + depthOpacity + '" stroke="' + tc.surface + '" stroke-width="1.25"/>' +
          '<text x="' + p.sx.toFixed(1) + '" y="' + (p.sy + 3.2).toFixed(1) +
          '" fill="#FFFFFF" font-family="IBM Plex Mono, monospace" font-size="9.5" font-weight="600" text-anchor="middle">' +
          escapeHtml(p.el) + '</text></g>'
        );
      }});

      svg3d.innerHTML = parts.join("");
    }}

    let mol3dSpinPending = false;
    function schedule3DSpin() {{
      if (mol3dSpinPending || !state.mol3d.autoSpin || !mol3dVisible || (typeof document !== "undefined" && document.hidden)) return;
      mol3dSpinPending = true;
      requestAnimationFrame(tick3DSpin);
    }}

    function tick3DSpin() {{
      mol3dSpinPending = false;
      if (!state.mol3d.autoSpin || !mol3dVisible || (typeof document !== "undefined" && document.hidden)) return;
      if (!state.mol3d.dragging) {{
        state.mol3d.rotY += 0.0065;
        draw3DScene();
      }}
      schedule3DSpin();
    }}

    // =========================================================================
    // 8. EMPIRICAL CLINICAL RECORDS, VALIDATION & PROVENANCE TABLES
    // =========================================================================
    function renderBadgeHtml(label, st) {{
      return '<span class="status-token ' + escapeHtml(st || "") + '">' + escapeHtml(label) + '</span>';
    }}

    const LEDGER_SCHEMAS = {{
      medications: {{
        head: "<tr><th>Medication</th><th>Code</th><th>Dose</th><th>Route &amp; Schedule</th><th>State</th></tr>",
        empty: "No structured medication entries in active document.",
        row: function (r) {{
          return "<tr>" +
            '<td class="prose-cell">' + escapeHtml(r.name) + "</td>" +
            "<td>" + escapeHtml(r.system + " " + r.code) + "</td>" +
            "<td>" + escapeHtml(r.dose) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(r.route + " | " + r.schedule) + "</td>" +
            "<td>" + renderBadgeHtml(r.status, r.state) + "</td></tr>";
        }}
      }},
      allergies: {{
        head: "<tr><th>Substance</th><th>Code</th><th>Reaction</th><th>Severity</th><th>Onset</th></tr>",
        empty: "No structured allergy entries in active document.",
        row: function (r) {{
          return "<tr>" +
            '<td class="prose-cell">' + escapeHtml(r.substance) + "</td>" +
            "<td>" + escapeHtml(r.system + " " + r.code) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(r.reaction) + "</td>" +
            "<td>" + renderBadgeHtml(r.severity, r.state) + "</td>" +
            "<td>" + escapeHtml(r.onset) + "</td></tr>";
        }}
      }},
      problems: {{
        head: "<tr><th>Condition / Diagnosis</th><th>SNOMED CT</th><th>ICD-10-CM Crosswalk</th><th>Onset</th><th>State</th></tr>",
        empty: "No structured problem entries in active document.",
        row: function (r) {{
          return "<tr>" +
            '<td class="prose-cell">' + escapeHtml(r.condition) + "</td>" +
            "<td>" + escapeHtml(r.snomed) + "</td>" +
            "<td>" + escapeHtml(r.crosswalk) + "</td>" +
            "<td>" + escapeHtml(r.onset) + "</td>" +
            "<td>" + renderBadgeHtml(r.status, r.state) + "</td></tr>";
        }}
      }},
      observations: {{
        head: "<tr><th>Type</th><th>Observation / Assay</th><th>LOINC</th><th>Result</th><th>Ref Interval</th></tr>",
        empty: "No vital sign or laboratory observations in active document.",
        row: function (r) {{
          return "<tr>" +
            "<td>" + renderBadgeHtml(r.domain, r.state) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(r.name) + "</td>" +
            "<td>" + escapeHtml(r.loinc) + "</td>" +
            "<td>" + escapeHtml(r.value) + "</td>" +
            "<td>" + escapeHtml(r.range) + "</td></tr>";
        }}
      }},
      activities: {{
        head: "<tr><th>Category</th><th>Clinical Activity</th><th>Terminology Code</th><th>Detail</th><th>Date</th></tr>",
        empty: "No procedures, immunizations, or encounters in active document.",
        row: function (r) {{
          return "<tr>" +
            "<td>" + renderBadgeHtml(r.kind, r.state) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(r.name) + "</td>" +
            "<td>" + escapeHtml(r.code) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(r.detail) + "</td>" +
            "<td>" + escapeHtml(r.date) + "</td></tr>";
        }}
      }}
    }};

    function renderClinicalLedger() {{
      const doc = getActiveDoc();
      if (!doc || !doc.clinical_tables) return;
      const head = document.getElementById("clinical-ledger-head");
      const body = document.getElementById("clinical-ledger-body");
      const countEl = document.getElementById("clinical-ledger-count");
      const tab = state.ledgerTab;
      const rows = doc.clinical_tables[tab] || [];
      const schema = LEDGER_SCHEMAS[tab] || LEDGER_SCHEMAS.activities;

      countEl.textContent = rows.length + " Record" + (rows.length === 1 ? "" : "s");
      countEl.className = "status-token " + (rows.length > 0 ? "nominal" : "");
      head.innerHTML = schema.head;
      body.innerHTML = rows.length
        ? rows.map(schema.row).join("")
        : '<tr><td colspan="5">' + schema.empty + "</td></tr>";
    }}

    const VALIDATION_STATUS_CLASS = {{ PASS: "passing", WARN: "warning", CRITICAL: "critical" }};

    function renderValidationAndProvenance() {{
      const doc = getActiveDoc();
      if (!doc) return;

      const vTok = document.getElementById("validation-overall-token");
      if (doc.conformance === "PASS") {{
        vTok.className = "status-token passing";
        vTok.textContent = "5 / 5 CHECKS PASSED";
      }} else if (doc.conformance === "WARN") {{
        vTok.className = "status-token warning";
        vTok.textContent = doc.warn_count + " CONFORMANCE WARNING(S)";
      }} else {{
        vTok.className = "status-token critical";
        vTok.textContent = doc.crit_count + " CRITICAL | " + doc.warn_count + " WARN";
      }}

      const vBody = document.getElementById("validation-table-body");
      vBody.innerHTML = (doc.validation_records || []).map(function (vr) {{
        const cls = VALIDATION_STATUS_CLASS[vr.status] || "critical";
        return "<tr>" +
          '<td class="prose-cell"><div>' + escapeHtml(vr.check) + '</div><div class="mono" style="font-size:10.5px;color:var(--text-secondary)">' + escapeHtml(vr.xpath) + "</div></td>" +
          "<td>" + renderBadgeHtml(vr.status, cls) + "</td>" +
          '<td class="prose-cell">' + escapeHtml(vr.detail) + "</td></tr>";
      }}).join("");

      const pBody = document.getElementById("provenance-table-body");
      pBody.innerHTML = (doc.provenance_records || []).map(function (pr) {{
        return "<tr>" +
          "<td>" + escapeHtml(pr.role) + "</td>" +
          '<td class="prose-cell">' + escapeHtml(pr.actor) + "</td>" +
          "<td>" + escapeHtml(pr.identifier) + "</td>" +
          "<td>" + escapeHtml(pr.xpath) + "</td></tr>";
      }}).join("");
    }}

    // =========================================================================
    // 9. C-CDA TO JSON MAPPING INSPECTOR, SEARCH & TERMINOLOGY MATRIX
    // =========================================================================
    const DEDICATED_SECTION_KEYS = {{
      allergies: true,
      medications: true,
      discharge_medications: true,
      medications_administered: true,
      problems: true,
      discharge_diagnoses: true,
      admission_diagnoses: true,
      vital_signs: true,
      results: true,
      immunizations: true,
      encounters: true,
      procedures: true
    }};

    (BUNDLE.mapping_sections || []).forEach(function (s) {{
      (s.fields || []).forEach(function (f) {{
        f._searchText = (f.xml_path + " " + f.json_path + " " + f.data_type + " " + f.code_system + " " + f.description + " " + f.rules).toLowerCase();
      }});
    }});

    function getLiveJsonForSection(d, secId) {{
      if (!d._liveJsonCache) d._liveJsonCache = {{}};
      if (Object.prototype.hasOwnProperty.call(d._liveJsonCache, secId)) {{
        return d._liveJsonCache[secId];
      }}
      const pd = d.parsed_data || {{}};
      const secs = pd.sections || {{}};
      let payload;
      if (secId === "full_files") payload = pd;
      else if (secId === "header_demographics") payload = {{ document_meta: pd.document_meta, patient: pd.patient }};
      else if (secId === "allergies") payload = secs.allergies || {{ info: "No allergies section in active document" }};
      else if (secId === "medications") payload = secs.medications || secs.discharge_medications || secs.medications_administered || {{ info: "No medications section" }};
      else if (secId === "problems") payload = secs.problems || secs.discharge_diagnoses || secs.admission_diagnoses || {{ info: "No problems section" }};
      else if (secId === "vital_signs") payload = secs.vital_signs || {{ info: "No vital signs section" }};
      else if (secId === "results") payload = secs.results || {{ info: "No lab results section" }};
      else if (secId === "immunizations") payload = secs.immunizations || {{ info: "No immunizations section" }};
      else if (secId === "encounters_procedures") payload = {{ encounters: secs.encounters || null, procedures: secs.procedures || null }};
      else if (secId === "social_history_plan") {{
        payload = {{}};
        Object.keys(secs).forEach(function (k) {{
          if (!DEDICATED_SECTION_KEYS[k] && secs[k]) payload[k] = secs[k];
        }});
      }} else {{
        payload = pd;
      }}
      const formatted = JSON.stringify(payload, null, 2);
      d._liveJsonCache[secId] = formatted;
      return formatted;
    }}

    function renderMappingInspector() {{
      const doc = getActiveDoc();
      const sections = BUNDLE.mapping_sections || [];
      if (!doc || !sections.length) return;

      const q = state.searchQuery.trim();
      const qLow = q.toLowerCase();
      const qRe = q ? new RegExp(escapeRegExp(q), "gi") : null;

      const dualCode = document.getElementById("dual-code-workspace");
      const rulesContainer = document.getElementById("mapping-rules-container");
      const vocabContainer = document.getElementById("vocab-matrix-container");
      const metaBar = document.getElementById("domain-meta-bar");

      if (state.mapTab === "vocabulary_matrix") {{
        dualCode.classList.add("hidden");
        rulesContainer.classList.add("hidden");
        vocabContainer.classList.remove("hidden");

        metaBar.innerHTML =
          '<div><strong>Standard Clinical Terminologies &amp; OID Registry</strong> - Live code counts extracted from <span class="mono">' +
          escapeHtml(doc.filename) + '</span></div>' +
          '<div class="mono">' + escapeHtml(doc.total_resolved_codes) + ' Total Resolved Concepts</div>';

        let vocabHits = 0;
        const vBody = document.getElementById("vocab-matrix-body");
        vBody.innerHTML = (doc.code_systems || []).map(function (cs) {{
          const cnt = (cs.codes || []).length;
          const stClass = cnt > 0 ? "passing" : "";
          const codeListHtml = cnt > 0
            ? cs.codes.map(function (c) {{
                const hl = highlightAndCount(c, qRe);
                vocabHits += hl.count;
                return '<span class="status-token" style="margin:2px 4px 2px 0;color:var(--text-primary)">' + hl.html + "</span>";
              }}).join("")
            : '<span style="color:var(--text-secondary)">0 occurrences in active file</span>';
          return "<tr>" +
            '<td style="font-weight:600">' + escapeHtml(cs.name) + "</td>" +
            "<td>" + escapeHtml(cs.oid) + "</td>" +
            '<td class="prose-cell">' + escapeHtml(cs.category) + "</td>" +
            "<td>" + renderBadgeHtml(cnt + " Resolved", stClass) + "</td>" +
            '<td class="prose-cell">' + codeListHtml + "</td></tr>";
        }}).join("");

        const vBadge = document.getElementById("search-hit-badge");
        if (vBadge) {{
          if (!q) {{
            vBadge.classList.add("hidden");
          }} else {{
            vBadge.classList.remove("hidden");
            vBadge.className = "search-badge " + (vocabHits > 0 ? "has-hits" : "no-hits");
            vBadge.textContent = String(vocabHits);
          }}
        }}
        return;
      }}

      dualCode.classList.remove("hidden");
      rulesContainer.classList.remove("hidden");
      vocabContainer.classList.add("hidden");

      const sec = sections.find(function (s) {{ return s.id === state.mapTab; }}) || sections[0];
      const isFull = sec.id === "full_files";

      const xmlSource = isFull ? doc.raw_xml : sec.xml_snippet;
      const jsonSource = (isFull || state.useLiveJsonSlice)
        ? getLiveJsonForSection(doc, sec.id)
        : sec.json_snippet;

      document.getElementById("json-pane-label").textContent =
        (isFull || state.useLiveJsonSlice)
          ? "Parsed JSON - " + doc.filename
          : "Reference JSON";

      metaBar.innerHTML =
        '<div><strong>' + escapeHtml(sec.title) + '</strong> - ' + escapeHtml(sec.description) + '</div>' +
        '<div class="mono">LOINC: ' + escapeHtml(isFull ? doc.doc_loinc : sec.loinc) +
        ' | Template: ' + escapeHtml(isFull ? doc.filename : sec.cda_template) + '</div>';

      const xmlHl = highlightAndCount(xmlSource, qRe);
      const jsonHl = highlightAndCount(jsonSource, qRe);
      document.querySelector("#xml-code-pre code").innerHTML = xmlHl.html;
      document.querySelector("#json-code-pre code").innerHTML = jsonHl.html;

      // Filter conversion rules across all sections if search query is active, otherwise show active section
      let fieldsToRender = sec.fields || [];
      if (qLow) {{
        fieldsToRender = [];
        sections.forEach(function (s) {{
          (s.fields || []).forEach(function (f) {{
            if ((f._searchText || "").indexOf(qLow) !== -1) {{
              fieldsToRender.push(f);
            }}
          }});
        }});
      }}

      document.getElementById("mapping-field-count").textContent =
        fieldsToRender.length + " Rule" + (fieldsToRender.length === 1 ? "" : "s");

      const rBody = document.getElementById("mapping-rules-body");
      if (fieldsToRender.length === 0) {{
        rBody.innerHTML = '<tr><td colspan="5" class="prose-cell">No XPath or JSON transformation rules matched query "' + escapeHtml(q) + '".</td></tr>';
      }} else {{
        rBody.innerHTML = fieldsToRender.map(function (f) {{
          return "<tr>" +
            '<td style="color:var(--viz-teal)">' + highlightRawText(f.xml_path, qRe) + "</td>" +
            '<td style="color:var(--viz-emerald)">' + highlightRawText(f.json_path, qRe) + "</td>" +
            "<td>" + escapeHtml(f.data_type) + "</td>" +
            "<td>" + highlightRawText(f.code_system, qRe) + "</td>" +
            '<td class="prose-cell"><div>' + highlightRawText(f.description, qRe) +
            '</div><div style="color:var(--text-secondary);font-size:11.5px;margin-top:2px">Rule: ' +
            highlightRawText(f.rules, qRe) + "</div></td></tr>";
        }}).join("");
      }}

      // Update search hit counter badge against raw source text (not escaped HTML entities)
      const badge = document.getElementById("search-hit-badge");
      if (!q) {{
        badge.classList.add("hidden");
      }} else {{
        const total = xmlHl.count + jsonHl.count + fieldsToRender.length;
        badge.classList.remove("hidden");
        badge.className = "search-badge " + (total > 0 ? "has-hits" : "no-hits");
        badge.textContent = String(total);
      }}
    }}

    // =========================================================================
    // 10. INCREMENTAL LIVE UPDATE ENGINE, CLIENT XML PARSER & SSE STREAMING
    //     Preserves scroll position, active tabs, SVG pan/zoom, and 3D camera
    // =========================================================================
    function refreshAllViewsPreserveViewport() {{
      renderTelemetryStrip();
      renderQuantitativeChart();
      renderHeatmap();
      renderRelationshipNodeMap();
      populateMoleculeSelector();
      draw3DScene();
      renderClinicalLedger();
      renderValidationAndProvenance();
      renderMappingInspector();
    }}

    function populateDocumentSelector() {{
      const sel = document.getElementById("doc-selector");
      if (!sel) return;
      const docs = BUNDLE.documents || [];
      sel.innerHTML = docs.map(function (d) {{
        const selected = d.key === state.activeDocKey ? " selected" : "";
        return '<option value="' + escapeHtml(d.key) + '"' + selected + '>' +
          escapeHtml(d.patient_name + " - " + d.filename) + '</option>';
      }}).join("");
    }}

    // Public incremental update hook for SSE or embedded webview host messaging
    window.applyLiveDashboardUpdate = function (payload) {{
      if (!payload || typeof payload !== "object") return;
      if (!Array.isArray(BUNDLE.documents)) BUNDLE.documents = [];
      if (Array.isArray(payload.documents) && payload.documents.length > 0) {{
        BUNDLE.documents = payload.documents;
        if (payload.active_doc_key) {{
          state.activeDocKey = payload.active_doc_key;
        }} else if (!BUNDLE.documents.some(function (d) {{ return d.key === state.activeDocKey; }})) {{
          state.activeDocKey = BUNDLE.documents[0].key;
        }}
      }} else if (payload.key && payload.patient_name) {{
        const idx = BUNDLE.documents.findIndex(function (d) {{ return d.key === payload.key; }});
        if (idx >= 0) BUNDLE.documents[idx] = payload;
        else BUNDLE.documents.unshift(payload);
        state.activeDocKey = payload.key;
      }}
      populateDocumentSelector();
      refreshAllViewsPreserveViewport();
    }};

    function showUploadErrorBanner(message) {{
      const banner = document.getElementById("upload-error-banner");
      if (!banner) return;
      banner.textContent = String(message || "Unable to load uploaded file.");
      banner.classList.remove("hidden");
    }}

    function clearUploadErrorBanner() {{
      const banner = document.getElementById("upload-error-banner");
      if (!banner) return;
      banner.textContent = "";
      banner.classList.add("hidden");
    }}

    function collectSectionItemsClient(sections, keys, itemKey) {{
      const out = [];
      if (!sections || typeof sections !== "object") return out;
      keys.forEach(function (k) {{
        const sec = sections[k];
        if (!sec) return;
        const arr = Array.isArray(sec) ? sec : [sec];
        arr.forEach(function (s) {{
          if (s && Array.isArray(s[itemKey])) {{
            s[itemKey].forEach(function (item) {{ out.push(item); }});
          }}
        }});
      }});
      return out;
    }}

    function collectPanelItemsClient(sections, keys, itemKey) {{
      const out = [];
      if (!sections || typeof sections !== "object") return out;
      keys.forEach(function (k) {{
        const sec = sections[k];
        if (!sec) return;
        const arr = Array.isArray(sec) ? sec : [sec];
        arr.forEach(function (s) {{
          if (!s || typeof s !== "object") return;
          if (Array.isArray(s[itemKey]) && s[itemKey].length > 0) {{
            s[itemKey].forEach(function (item) {{ out.push(item); }});
          }} else if (Array.isArray(s.panels)) {{
            s.panels.forEach(function (p) {{
              if (p && Array.isArray(p[itemKey])) {{
                p[itemKey].forEach(function (item) {{ out.push(item); }});
              }}
            }});
          }}
        }});
      }});
      return out;
    }}

    function extractDateStrClient(val, fallback) {{
      const fb = fallback !== undefined ? fallback : "-";
      if (!val) return fb;
      if (typeof val === "string") return val;
      if (typeof val === "object") {{
        if (typeof val.low === "string" && val.low) return val.low;
        if (typeof val.center === "string" && val.center) return val.center;
        if (typeof val.high === "string" && val.high) return val.high;
        if (val.null_flavor) return String(val.null_flavor);
      }}
      return fb;
    }}

    function getByLocalName(node, localName) {{
      if (!node) return [];
      const direct = typeof node.getElementsByTagName === "function" ? node.getElementsByTagName(localName) : [];
      if (direct && direct.length > 0) return direct;
      if (typeof node.getElementsByTagNameNS === "function") {{
        return node.getElementsByTagNameNS("*", localName);
      }}
      return direct || [];
    }}

    function buildEmptyClientDocRecord(overrides) {{
      const vocabReg = Array.isArray(BUNDLE.vocabulary_registry) ? BUNDLE.vocabulary_registry : [];
      const hmRows = ["Header", "Allergies", "Medications", "Problems", "Vital Signs", "Lab Results", "Immunizations", "Procedures & Visits"];
      const hmCols = vocabReg.map(function (r) {{ return r.name; }});
      const hmCells = hmRows.map(function () {{
        return hmCols.map(function () {{ return {{ count: 0, examples: [] }}; }});
      }});
      const emptyCodeSystems = vocabReg.map(function (reg) {{
        return {{
          key: reg.key,
          name: reg.name,
          oid: reg.oid,
          category: reg.category,
          color_role: reg.color_role,
          hex: reg.hex,
          desc: reg.desc,
          codes: []
        }};
      }});
      const rec = {{
        key: "uploaded_document",
        filename: "uploaded_document",
        doc_title: "Clinical Document",
        doc_loinc: "Unspecified",
        doc_loinc_name: "Clinical Document",
        doc_id: "Unspecified",
        doc_date: "Unspecified",
        patient_name: "Unidentified Patient",
        dob: "Unspecified",
        gender: "Unspecified",
        mrn: "Unspecified",
        conformance: "PASS",
        warn_count: 0,
        crit_count: 0,
        null_flavor_count: 0,
        section_count: 0,
        total_resolved_codes: 0,
        counts: {{
          allergies: 0,
          medications: 0,
          problems: 0,
          vitals: 0,
          labs: 0,
          procedures: 0,
          immunizations: 0,
          encounters: 0
        }},
        code_systems: emptyCodeSystems,
        heatmap: {{
          rows: hmRows,
          cols: hmCols,
          cells: hmCells
        }},
        validation_records: [],
        provenance_records: [],
        quantitative_metrics: [],
        relationship_graph: {{
          nodes: [],
          edges: []
        }},
        active_molecules: ["ccda_schema_topology"],
        clinical_tables: {{
          medications: [],
          allergies: [],
          problems: [],
          observations: [],
          activities: []
        }},
        raw_xml: "",
        parsed_data: {{}}
      }};
      Object.assign(rec, overrides || {{}});
      if (!rec.relationship_graph.nodes.length) {{
        rec.relationship_graph.nodes = [{{
          id: "patient_root",
          label: rec.patient_name,
          sublabel: formatPatientIdBadge(rec.mrn),
          category: "patient",
          state: "nominal",
          color: PALETTE.teal,
          ring: 0,
          x: 0,
          y: 0,
          detail: rec.patient_name + " | DOB: " + rec.dob + " | Sex: " + rec.gender + " | Source: " + rec.filename
        }}];
      }}
      return rec;
    }}

    // Client-side isolated C-CDA XML / JSON loader (never clones prior patient state)
    function parseUploadedFile(filename, content) {{
      if (filename.toLowerCase().endsWith(".json")) {{
        const parsed = JSON.parse(content);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {{
          throw new Error("Uploaded JSON must be a parsed C-CDA object.");
        }}
        const meta = parsed.document_meta && typeof parsed.document_meta === "object" ? parsed.document_meta : {{}};
        const pat = parsed.patient && typeof parsed.patient === "object" ? parsed.patient : {{}};
        const sum = parsed.summary && typeof parsed.summary === "object" ? parsed.summary : {{}};
        const secs = parsed.sections && typeof parsed.sections === "object" ? parsed.sections : {{}};

        const pName = (pat.name && pat.name.full_name) || sum.patient_name || "Loaded JSON Patient";
        const pDob = pat.birth_time || sum.date_of_birth || "Unspecified";
        const pGender = (pat.gender && (pat.gender.display_name || pat.gender.code)) || sum.gender || "Unspecified";
        const pIds = Array.isArray(pat.ids) ? pat.ids : [];
        const pMrn = (pIds[0] && pIds[0].extension) || "Unspecified";
        const docType = meta.document_type && typeof meta.document_type === "object" ? meta.document_type : {{}};
        const docIdObj = meta.document_id && typeof meta.document_id === "object" ? meta.document_id : {{}};

        const allergies = collectSectionItemsClient(secs, ["allergies"], "entries");
        const meds = collectSectionItemsClient(secs, ["medications", "discharge_medications", "medications_administered"], "entries");
        const probs = collectSectionItemsClient(secs, ["problems", "discharge_diagnoses", "admission_diagnoses"], "entries");
        const vitals = collectPanelItemsClient(secs, ["vital_signs"], "measurements");
        const labs = collectPanelItemsClient(secs, ["results"], "results");
        const procs = collectSectionItemsClient(secs, ["procedures"], "entries");
        const imms = collectSectionItemsClient(secs, ["immunizations"], "entries");
        const encs = collectSectionItemsClient(secs, ["encounters"], "entries");

        const medsRows = meds.map(function (m) {{
          const med = (m && m.medication) || {{}};
          return {{
            name: med.display_name || (med.null_flavor ? ("Uncoded Medication (nullFlavor=" + med.null_flavor + ")") : "Unspecified Entry"),
            code: med.code || med.null_flavor || "-",
            system: med.code_system_name || "-",
            dose: (m.dose && m.dose.formatted) || "-",
            route: (m.route && m.route.display_name) || "-",
            schedule: (m.schedule && m.schedule.period && m.schedule.period.human_readable) || (typeof m.schedule === "string" ? m.schedule : "-"),
            status: m.status || "unknown",
            state: med.code ? "passing" : "warning"
          }};
        }});
        const allergyRows = allergies.map(function (a) {{
          const sub = (a && a.substance) || {{}};
          const rxs = Array.isArray(a.reactions) ? a.reactions : [];
          const rxNames = rxs.map(function (r) {{ return (r.reaction && r.reaction.display_name) || ""; }}).filter(Boolean);
          const sevNames = rxs.map(function (r) {{ return (r.severity && r.severity.display_name) || ""; }}).filter(Boolean);
          if (!sevNames.length && a.severity && a.severity.display_name) sevNames.push(a.severity.display_name);
          return {{
            substance: sub.display_name || (sub.null_flavor ? ("NullFlavor (" + sub.null_flavor + ")") : "Unspecified"),
            code: sub.code || sub.null_flavor || "-",
            system: sub.code_system_name || "-",
            reaction: rxNames.join(", ") || "-",
            severity: sevNames.join(", ") || "Unspecified",
            onset: extractDateStrClient(a.effective_time, "-"),
            status: a.status || "active",
            state: "nominal"
          }};
        }});
        const probRows = probs.map(function (p) {{
          const pr = (p && p.problem) || {{}};
          const trs = Array.isArray(pr.translations) ? pr.translations : [];
          return {{
            condition: pr.display_name || "Condition",
            snomed: pr.code || "-",
            crosswalk: trs.map(function (t) {{ return t.code; }}).filter(Boolean).join(", ") || "-",
            onset: extractDateStrClient(p.effective_time || p.date, "-"),
            status: p.status || "active",
            state: "passing"
          }};
        }});
        const obsRows = vitals.map(function (v) {{
          const vs = (v && v.vital_sign) || {{}};
          const val = (v && v.value) || {{}};
          return {{
            domain: "Vital",
            name: vs.display_name || "Vital Sign",
            loinc: vs.code || "-",
            value: val.formatted || (val.value !== undefined && val.value !== null ? String(val.value) : "-"),
            range: "-",
            date: extractDateStrClient(v.date, "-"),
            state: "nominal"
          }};
        }}).concat(labs.map(function (l) {{
          const t = (l && l.test) || {{}};
          const val = (l && l.value) || {{}};
          return {{
            domain: "Lab",
            name: t.display_name || "Lab Assay",
            loinc: t.code || "-",
            value: val.formatted || val.display_name || (val.value !== undefined && val.value !== null ? String(val.value) : "MISSING <value>"),
            range: "-",
            date: extractDateStrClient(l.date, "-"),
            state: "nominal"
          }};
        }}));
        const activityRows = procs.map(function (p) {{
          const pc = (p && p.procedure) || {{}};
          return {{
            kind: "Procedure",
            name: pc.display_name || "Procedure",
            code: ((pc.code_system_name || "CPT") + " " + (pc.code || "")).trim(),
            detail: (p.target_site && p.target_site.display_name) || "Surgical / Diagnostic",
            date: extractDateStrClient(p.date, "-"),
            state: "passing"
          }};
        }}).concat(imms.map(function (im) {{
          const vx = (im && (im.vaccine || im.medication)) || {{}};
          return {{
            kind: "Immunization",
            name: vx.display_name || "Vaccine",
            code: ("CVX " + (vx.code || "")).trim(),
            detail: "Lot: " + (im.lot_number || "-"),
            date: extractDateStrClient(im.date || im.administration_date, "-"),
            state: "passing"
          }};
        }})).concat(encs.map(function (en) {{
          const ec = (en && (en.encounter_type || en.encounter)) || {{}};
          const locs = Array.isArray(en.locations) ? en.locations : [];
          const perfs = Array.isArray(en.performers) ? en.performers : [];
          const detail = (locs[0] && locs[0].name) || (perfs[0] && perfs[0].name) || "Clinical Visit";
          return {{
            kind: "Encounter",
            name: ec.display_name || "Clinical Visit",
            code: ((ec.code_system_name || "CPT") + " " + (ec.code || "")).trim(),
            detail: detail,
            date: extractDateStrClient(en.effective_time || en.date, "-"),
            state: "nominal"
          }};
        }}));

        const newDoc = buildEmptyClientDocRecord({{
          key: filename,
          filename: filename,
          patient_name: pName,
          dob: pDob,
          gender: pGender,
          mrn: pMrn,
          doc_title: meta.title || filename,
          doc_loinc: docType.code || "Unspecified",
          doc_loinc_name: docType.display_name || meta.title || filename,
          doc_id: docIdObj.extension || docIdObj.root || "Unspecified",
          doc_date: meta.effective_time || "Unspecified",
          section_count: Object.keys(secs).length,
          counts: {{
            allergies: allergies.length,
            medications: meds.length,
            problems: probs.length,
            vitals: vitals.length,
            labs: labs.length,
            procedures: procs.length,
            immunizations: imms.length,
            encounters: encs.length
          }},
          provenance_records: [{{
            role: "Uploaded JSON",
            actor: meta.title || filename,
            identifier: docIdObj.extension || docIdObj.root || "Client Upload",
            timestamp: meta.effective_time || "Unspecified",
            xpath: "document_meta"
          }}],
          clinical_tables: {{
            medications: medsRows,
            allergies: allergyRows,
            problems: probRows,
            observations: obsRows,
            activities: activityRows
          }},
          raw_xml: "<!-- Loaded directly from JSON payload: " + filename + " -->",
          parsed_data: parsed
        }});
        window.applyLiveDashboardUpdate(newDoc);
        return;
      }}

      // Parse C-CDA XML via browser DOMParser and fail closed on malformed XML
      const dom = new DOMParser().parseFromString(content, "application/xml");
      const hasParseErr = dom.getElementsByTagName("parsererror").length > 0 ||
        (typeof dom.getElementsByTagNameNS === "function" && dom.getElementsByTagNameNS("*", "parsererror").length > 0);
      if (hasParseErr) {{
        throw new Error("Malformed XML document: unable to parse.");
      }}

      const titleEl = getByLocalName(dom, "title")[0];
      const patRoleEl = getByLocalName(dom, "patientRole")[0];
      const patEl = patRoleEl ? getByLocalName(patRoleEl, "patient")[0] : getByLocalName(dom, "patient")[0];
      let pName = "";
      if (patEl) {{
        const nameEl = getByLocalName(patEl, "name")[0];
        if (nameEl) {{
          const parts = [];
          ["prefix", "given", "family", "suffix"].forEach(function (tag) {{
            const els = getByLocalName(nameEl, tag);
            for (let i = 0; i < els.length; i++) {{
              const txt = els[i].textContent.trim();
              if (txt) parts.push(txt);
            }}
          }});
          pName = parts.length > 0 ? parts.join(" ") : (nameEl.textContent || "").replace(/\\s+/g, " ").trim();
        }}
      }}
      if (!pName) pName = "Loaded XML Subject";

      const birthEl = patEl ? getByLocalName(patEl, "birthTime")[0] : null;
      const genderEl = patEl ? getByLocalName(patEl, "administrativeGenderCode")[0] : null;
      const roleIdEl = patRoleEl ? getByLocalName(patRoleEl, "id")[0] : null;
      const rootEl = dom.documentElement;
      const codeEl = getByLocalName(dom, "code")[0];
      const effEl = getByLocalName(dom, "effectiveTime")[0];
      const docCode = (codeEl && codeEl.getAttribute("code")) || "C-CDA";
      const docTitle = (titleEl && titleEl.textContent.trim()) || filename;
      const docDate = (effEl && effEl.getAttribute("value")) || "Unspecified";
      const secs = getByLocalName(dom, "section");
      const rootOk = !!(rootEl && rootEl.localName && rootEl.localName.toLowerCase() === "clinicaldocument");

      const freshDoc = buildEmptyClientDocRecord({{
        key: filename,
        filename: filename,
        patient_name: pName,
        dob: (birthEl && birthEl.getAttribute("value")) || "Unspecified",
        gender: (genderEl && (genderEl.getAttribute("displayName") || genderEl.getAttribute("code"))) || "Unspecified",
        mrn: (roleIdEl && roleIdEl.getAttribute("extension")) || "Unspecified",
        doc_title: docTitle,
        doc_loinc: docCode,
        doc_loinc_name: (codeEl && codeEl.getAttribute("displayName")) || docTitle,
        doc_date: docDate,
        conformance: rootOk ? "PASS" : "WARN",
        warn_count: rootOk ? 0 : 1,
        section_count: secs.length,
        validation_records: [{{
          check: "Client XML Root Element",
          xpath: "/ClinicalDocument",
          status: rootOk ? "PASS" : "WARN",
          detail: rootOk ? "ClinicalDocument root verified in browser" : ("Unexpected root: " + (rootEl ? rootEl.tagName : "none"))
        }}],
        provenance_records: [{{
          role: "Uploaded XML",
          actor: docTitle,
          identifier: filename,
          timestamp: docDate,
          xpath: "ClinicalDocument"
        }}],
        raw_xml: content,
        parsed_data: {{
          document_meta: {{ title: docTitle, document_type: {{ code: docCode }}, effective_time: docDate }},
          patient: {{ name: {{ full_name: pName }}, birth_time: (birthEl && birthEl.getAttribute("value")) || null, gender: {{ display_name: (genderEl && (genderEl.getAttribute("displayName") || genderEl.getAttribute("code"))) || null }} }},
          sections: {{ detected_sections: secs.length }}
        }}
      }});
      window.applyLiveDashboardUpdate(freshDoc);
    }}

    function isAllowedSseEndpoint(rawUrl, isHttp) {{
      if (!rawUrl || typeof rawUrl !== "string") return false;
      try {{
        const trimmed = rawUrl.trim();
        if (!trimmed) return false;
        if (!isHttp && !/^https?:\\/\\//i.test(trimmed)) return false;
        const parsed = new URL(trimmed, isHttp ? window.location.href : undefined);
        if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return false;
        const host = parsed.hostname.toLowerCase();
        if (host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "[::1]") {{
          return true;
        }}
        return isHttp && parsed.origin === window.location.origin;
      }} catch (e) {{
        return false;
      }}
    }}

    function initSSEIfConfigured() {{
      if (typeof EventSource === "undefined") return;
      const params = new URLSearchParams(window.location.search);
      if (params.get("sse") === "off") return;
      const isHttp = window.location.protocol === "http:" || window.location.protocol === "https:";
      const endpoint = params.get("sse") || window.__CCDA_SSE_ENDPOINT__ || (isHttp ? "/events" : "");
      if (!isAllowedSseEndpoint(endpoint, isHttp)) return;

      let openedOnce = false;
      const statusWrap = document.getElementById("stream-status");
      try {{
        const es = new EventSource(endpoint);
        es.onopen = function () {{
          openedOnce = true;
          if (statusWrap) statusWrap.classList.remove("hidden");
          document.getElementById("stream-dot").classList.add("live");
          document.getElementById("stream-label").textContent = "LIVE SSE";
        }};
        es.onmessage = function (ev) {{
          try {{
            const data = JSON.parse(ev.data);
            window.applyLiveDashboardUpdate(data);
          }} catch (err) {{}}
        }};
        es.onerror = function () {{
          document.getElementById("stream-dot").classList.remove("live");
          if (statusWrap) statusWrap.classList.add("hidden");
          if (!openedOnce && !params.get("sse") && !window.__CCDA_SSE_ENDPOINT__) {{
            es.close();
          }}
        }};
      }} catch (e) {{}}
    }}

    // =========================================================================
    // 11. EVENT BINDINGS & BOOTSTRAP
    // =========================================================================
    function bindControls() {{
      document.getElementById("doc-selector").addEventListener("change", function (e) {{
        state.activeDocKey = e.target.value;
        state.mol3d.activeId = ""; // Select primary medication of newly chosen patient while keeping camera angles
        state.graph.selectedNodeId = "patient_root";
        refreshAllViewsPreserveViewport();
      }});

      document.getElementById("molecule-selector").addEventListener("change", function (e) {{
        state.mol3d.activeId = e.target.value;
        state.mol3d.hoveredAtom = null;
        updateMoleculeReadout();
        draw3DScene();
      }});

      document.getElementById("chart-mode-biomarkers").addEventListener("click", function () {{
        state.chartMode = "biomarkers";
        const bioBtn = document.getElementById("chart-mode-biomarkers");
        const cohBtn = document.getElementById("chart-mode-cohort");
        bioBtn.classList.add("active");
        bioBtn.setAttribute("aria-pressed", "true");
        cohBtn.classList.remove("active");
        cohBtn.setAttribute("aria-pressed", "false");
        renderQuantitativeChart();
      }});

      document.getElementById("chart-mode-cohort").addEventListener("click", function () {{
        state.chartMode = "cohort";
        const bioBtn = document.getElementById("chart-mode-biomarkers");
        const cohBtn = document.getElementById("chart-mode-cohort");
        cohBtn.classList.add("active");
        cohBtn.setAttribute("aria-pressed", "true");
        bioBtn.classList.remove("active");
        bioBtn.setAttribute("aria-pressed", "false");
        renderQuantitativeChart();
      }});

      document.querySelectorAll("[data-ledger-tab]").forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          state.ledgerTab = btn.getAttribute("data-ledger-tab") || "medications";
          document.querySelectorAll("[data-ledger-tab]").forEach(function (b) {{
            const isActive = b === btn;
            b.classList.toggle("active", isActive);
            b.setAttribute("aria-selected", isActive ? "true" : "false");
          }});
          renderClinicalLedger();
        }});
      }});

      document.querySelectorAll("[data-map-tab]").forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          state.mapTab = btn.getAttribute("data-map-tab") || "header_demographics";
          document.querySelectorAll("[data-map-tab]").forEach(function (b) {{
            const isActive = b === btn;
            b.classList.toggle("active", isActive);
            b.setAttribute("aria-selected", isActive ? "true" : "false");
          }});
          renderMappingInspector();
        }});
      }});

      document.getElementById("slice-mode-live").addEventListener("click", function () {{
        state.useLiveJsonSlice = true;
        const liveBtn = document.getElementById("slice-mode-live");
        const specBtn = document.getElementById("slice-mode-spec");
        liveBtn.classList.add("active");
        liveBtn.setAttribute("aria-pressed", "true");
        specBtn.classList.remove("active");
        specBtn.setAttribute("aria-pressed", "false");
        renderMappingInspector();
      }});

      document.getElementById("slice-mode-spec").addEventListener("click", function () {{
        state.useLiveJsonSlice = false;
        const liveBtn = document.getElementById("slice-mode-live");
        const specBtn = document.getElementById("slice-mode-spec");
        specBtn.classList.add("active");
        specBtn.setAttribute("aria-pressed", "true");
        liveBtn.classList.remove("active");
        liveBtn.setAttribute("aria-pressed", "false");
        renderMappingInspector();
      }});

      let searchTimer = null;
      document.getElementById("search-input").addEventListener("input", function (e) {{
        state.searchQuery = e.target.value || "";
        clearTimeout(searchTimer);
        searchTimer = setTimeout(function () {{
          // Auto-switch mapping tab if query directly names a section
          const q = state.searchQuery.trim().toLowerCase();
          if (q) {{
            const hitSec = (BUNDLE.mapping_sections || []).find(function (s) {{
              return s.title.toLowerCase().indexOf(q) !== -1 || s.id.toLowerCase().indexOf(q) !== -1;
            }});
            if (hitSec && state.mapTab !== "vocabulary_matrix") {{
              state.mapTab = hitSec.id;
              document.querySelectorAll("[data-map-tab]").forEach(function (b) {{
                const isActive = b.getAttribute("data-map-tab") === state.mapTab;
                b.classList.toggle("active", isActive);
                b.setAttribute("aria-selected", isActive ? "true" : "false");
              }});
            }}
          }}
          renderMappingInspector();
        }}, 120);
      }});

      function bindCopy(btnId, preSelector) {{
        const btn = document.getElementById(btnId);
        if (!btn) return;
        const origLabel = btn.textContent;
        let resetTimer = null;
        function flashLabel(msg) {{
          btn.textContent = msg;
          clearTimeout(resetTimer);
          resetTimer = setTimeout(function () {{ btn.textContent = origLabel; }}, 1300);
        }}
        btn.addEventListener("click", function () {{
          const el = document.querySelector(preSelector);
          if (!el) return;
          if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") {{
            flashLabel("Copy unavailable");
            return;
          }}
          navigator.clipboard.writeText(el.textContent || "").then(function () {{
            flashLabel("Copied");
          }}).catch(function () {{
            flashLabel("Copy failed");
          }});
        }});
      }}
      bindCopy("copy-xml-btn", "#xml-code-pre code");
      bindCopy("copy-json-btn", "#json-code-pre code");

      const fileBtn = document.getElementById("load-file-btn");
      const fileInput = document.getElementById("local-file-input");
      fileBtn.addEventListener("click", function () {{ fileInput.click(); }});
      fileInput.addEventListener("change", function (ev) {{
        const file = ev.target.files && ev.target.files[0];
        if (!file) return;
        clearUploadErrorBanner();
        const reader = new FileReader();
        reader.onload = function (loadEv) {{
          try {{
            parseUploadedFile(file.name, String(loadEv.target.result || ""));
          }} catch (err) {{
            showUploadErrorBanner("Failed to load " + file.name + ": " + (err && err.message ? err.message : String(err)));
          }} finally {{
            ev.target.value = "";
          }}
        }};
        reader.onerror = function () {{
          showUploadErrorBanner("Failed to read file " + file.name + ".");
          ev.target.value = "";
        }};
        reader.readAsText(file);
      }});
    }}

    document.addEventListener("DOMContentLoaded", function () {{
      populateDocumentSelector();
      initGraphInteractions();
      init3DRenderer();
      bindControls();
      initTheme();
      refreshAllViewsPreserveViewport();
      initSSEIfConfigured();
    }});
  }})();
  </script>
</body>
</html>
"""
