"""
Encounters Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.22, 2.16.840.1.113883.10.20.22.2.22.1
LOINC: 46240-8
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import extract_performers, parse_section_base
from ..utils.code_utils import parse_code, parse_value_element
from ..utils.date_utils import parse_effective_time
from ..utils.xml_utils import (
    find_child,
    find_children,
    get_ids,
    get_text,
)


def _parse_diagnosis_element(
    elem: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> Dict[str, Any]:
    return {
        "code": parse_code(find_child(elem, "code")),
        "value": parse_value_element(find_child(elem, "value"), ref_map=ref_map),
    }


def _extract_locations(enc_el: ET.Element) -> List[Dict[str, Any]]:
    locations: List[Dict[str, Any]] = []
    for part in find_children(enc_el, "participant"):
        part_role = find_child(part, "participantRole")
        if part_role is None:
            continue
        play_entity = find_child(part_role, "playingEntity")
        loc_name = get_text(find_child(play_entity, "name")) if play_entity is not None else None
        loc_code = parse_code(find_child(part_role, "code"))
        if loc_name or loc_code:
            locations.append({
                "name": loc_name,
                "type": loc_code,
            })
    return locations


def _extract_diagnoses(
    enc_el: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> List[Dict[str, Any]]:
    diagnoses: List[Dict[str, Any]] = []
    for rel in find_children(enc_el, "entryRelationship"):
        obs = find_child(rel, "observation")
        if obs is not None:
            diagnoses.append(_parse_diagnosis_element(obs, ref_map))
            continue

        act = find_child(rel, "act")
        if act is None:
            continue

        # R2.1 Encounter Diagnosis wraps diagnosis observations inside an <act>
        nested_obs = []
        for sub_rel in find_children(act, "entryRelationship"):
            sub_obs = find_child(sub_rel, "observation")
            if sub_obs is not None:
                nested_obs.append(sub_obs)

        if nested_obs:
            for sub_obs in nested_obs:
                diagnoses.append(_parse_diagnosis_element(sub_obs, ref_map))
        else:
            diagnoses.append(_parse_diagnosis_element(act, ref_map))
    return diagnoses


def parse_encounters_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Encounters Section."""
    base = parse_section_base(
        section_el,
        "Encounters",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        enc_el = find_child(entry_el, "encounter")
        if enc_el is None:
            continue

        entries.append({
            "encounter_type": parse_code(find_child(enc_el, "code"), ref_map=ref_map),
            "date": parse_effective_time(find_child(enc_el, "effectiveTime")),
            "discharge_disposition": parse_code(find_child(enc_el, "dischargeDispositionCode")),
            "performers": extract_performers(enc_el),
            "locations": _extract_locations(enc_el),
            "diagnoses": _extract_diagnoses(enc_el, ref_map),
            "ids": get_ids(enc_el),
        })

    base["entries"] = entries
    return base
