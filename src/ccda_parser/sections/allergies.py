"""
Allergies and Adverse Reactions Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.6, 2.16.840.1.113883.10.20.22.2.6.1
LOINC: 48765-2
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import (
    extract_concern_observations,
    extract_status_display,
    parse_section_base,
)
from ..utils.code_utils import parse_code, parse_value_element
from ..utils.date_utils import parse_effective_time
from ..utils.xml_utils import (
    find_child,
    find_children,
    find_descendant,
    get_attr,
    get_ids,
    get_template_ids,
    get_text,
    has_template_id,
)

_CRITICALITY_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.145"
_SEVERITY_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.8"
_STATUS_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.28"
_REACTION_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.9"
_CRITICALITY_LOINC = "82606-5"
_STATUS_LOINC = "33999-4"
_SEVERITY_CODES = frozenset({"SEV", "severity"})
_REACTION_FALLBACK_CODES = frozenset({"DX", "ASSERTION", "282191000"})


def _is_severity_observation(tids: List[str], code_val: str, *, allow_untemplated: bool = False) -> bool:
    return (
        has_template_id(tids, _SEVERITY_TEMPLATE_OID)
        or code_val in _SEVERITY_CODES
        or (allow_untemplated and not tids)
    )


def _extract_substance(
    obs: ET.Element,
    obs_value: Optional[Any],
    ref_map: Optional[Mapping[str, str]],
) -> Optional[Dict[str, Any]]:
    substance = None
    for part in find_children(obs, "participant"):
        if get_attr(part, "typeCode") not in (None, "CSM"):
            continue
        playing_entity = find_descendant(part, "participantRole/playingEntity")
        if playing_entity is None:
            continue
        cand = parse_code(find_child(playing_entity, "code"), ref_map=ref_map)
        if not cand:
            sub_name = get_text(find_child(playing_entity, "name"))
            if sub_name:
                cand = {"display_name": sub_name}
        if cand:
            substance = cand

    if not substance and isinstance(obs_value, dict) and obs_value.get("display_name"):
        substance = obs_value
    return substance


def _parse_reaction_observation(
    rel_obs: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> Dict[str, Any]:
    rx_severity = None
    for rx_rel in find_children(rel_obs, "entryRelationship"):
        rx_sev_obs = find_child(rx_rel, "observation")
        if rx_sev_obs is None:
            continue
        rx_sev_tids = get_template_ids(rx_sev_obs)
        rx_sev_cv = get_attr(find_child(rx_sev_obs, "code"), "code") or ""
        if _is_severity_observation(rx_sev_tids, rx_sev_cv, allow_untemplated=True):
            sev_val = parse_value_element(find_child(rx_sev_obs, "value"), ref_map=ref_map)
            if sev_val:
                rx_severity = sev_val

    return {
        "reaction": parse_value_element(find_child(rel_obs, "value"), ref_map=ref_map),
        "time": parse_effective_time(find_child(rel_obs, "effectiveTime")),
        "severity": rx_severity,
    }


def _parse_allergy_observation(
    obs: ET.Element,
    act_ids: List[Dict[str, str]],
    status_code: Optional[str],
    concern_effective_time: Optional[Any],
    ref_map: Optional[Mapping[str, str]],
) -> Dict[str, Any]:
    obs_ids = get_ids(obs)
    obs_type = parse_code(find_child(obs, "code"))
    obs_value = parse_value_element(find_child(obs, "value"), ref_map=ref_map)
    obs_time = parse_effective_time(find_child(obs, "effectiveTime"))
    obs_status = get_attr(find_child(obs, "statusCode"), "code")

    substance = _extract_substance(obs, obs_value, ref_map)

    reactions: List[Dict[str, Any]] = []
    severity = None
    criticality = None
    clinical_status = status_code or obs_status

    for rel in find_children(obs, "entryRelationship"):
        rel_obs = find_child(rel, "observation")
        if rel_obs is None:
            continue

        rel_tids = get_template_ids(rel_obs)
        rel_type_code = get_attr(rel, "typeCode")
        code_val = get_attr(find_child(rel_obs, "code"), "code") or ""

        if has_template_id(rel_tids, _CRITICALITY_TEMPLATE_OID) or code_val == _CRITICALITY_LOINC:
            crit_val = parse_value_element(find_child(rel_obs, "value"), ref_map=ref_map)
            if crit_val:
                criticality = crit_val
        elif _is_severity_observation(rel_tids, code_val):
            sev_val = parse_value_element(find_child(rel_obs, "value"), ref_map=ref_map)
            if sev_val:
                severity = sev_val
        elif has_template_id(rel_tids, _STATUS_TEMPLATE_OID) or code_val == _STATUS_LOINC:
            status_display = extract_status_display(rel_obs)
            if status_display:
                clinical_status = status_display
        elif (
            has_template_id(rel_tids, _REACTION_TEMPLATE_OID)
            or rel_type_code == "MFST"
            or (not rel_tids and code_val in _REACTION_FALLBACK_CODES)
        ):
            reactions.append(_parse_reaction_observation(rel_obs, ref_map))

    # In C-CDA Allergy Intolerance Observation, <value> carries the SNOMED allergy type
    # while <code> is boilerplate ASSERTION.
    if isinstance(obs_value, dict):
        allergy_type = obs_value
    elif obs_type and obs_type.get("code") != "ASSERTION":
        allergy_type = obs_type
    else:
        allergy_type = None

    return {
        "substance": substance,
        "allergy_type": allergy_type,
        "status": clinical_status,
        "effective_time": obs_time or concern_effective_time,
        "severity": severity,
        "criticality": criticality,
        "reactions": reactions,
        "ids": obs_ids or act_ids,
    }


def parse_allergies_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Allergies & Intolerances Section."""
    base = parse_section_base(
        section_el,
        "Allergies and Adverse Reactions",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        obs_elements, act_ids, status_code, concern_effective_time = extract_concern_observations(entry_el)
        for obs in obs_elements:
            entries.append(
                _parse_allergy_observation(obs, act_ids, status_code, concern_effective_time, ref_map)
            )

    base["entries"] = entries
    return base
