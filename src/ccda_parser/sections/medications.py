"""
Medications Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.1, 2.16.840.1.113883.10.20.22.2.1.1, 2.16.840.1.113883.10.20.22.2.38
LOINC: 10160-0, 29549-3, 10183-2
"""

from typing import Any, Dict, List, Mapping, Optional, Tuple
import xml.etree.ElementTree as ET

from ._common import (
    extract_consumable,
    extract_primary_performer,
    parse_quantity,
    parse_section_base,
    resolve_text_reference,
)
from ..utils.code_utils import parse_code, parse_value_element
from ..utils.date_utils import parse_effective_time
from ..utils.xml_utils import (
    find_child,
    find_children,
    get_attr,
    get_ids,
    get_template_ids,
    has_template_id,
)

_INDICATION_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.19"
_INSTRUCTION_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.20"


def _parse_medication_timing(sub_adm: ET.Element) -> Tuple[Optional[Any], Optional[Any], Optional[List[Any]]]:
    """Split multiple <effectiveTime> children into (schedule, date_range, other_times)."""
    effective_times: List[Any] = []
    schedule = None
    date_range = None
    for eff_time in find_children(sub_adm, "effectiveTime"):
        parsed_eff = parse_effective_time(eff_time)
        if not parsed_eff:
            continue
        xsi_type = get_attr(eff_time, "type") or ""
        if "pivl" in xsi_type.lower() or (isinstance(parsed_eff, dict) and "period" in parsed_eff):
            schedule = parsed_eff
        elif isinstance(parsed_eff, dict) and ("low" in parsed_eff or "high" in parsed_eff):
            date_range = parsed_eff
        else:
            effective_times.append(parsed_eff)
    return schedule, date_range, effective_times or None


def _extract_precondition(
    sub_adm: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> Optional[Dict[str, Any]]:
    precondition = None
    for pre in find_children(sub_adm, "precondition"):
        crit = find_child(pre, "criterion")
        if crit is not None:
            precondition = {
                "code": parse_code(find_child(crit, "code")),
                "value": parse_value_element(find_child(crit, "value"), ref_map=ref_map),
                "is_prn": True,
            }
    return precondition


def _extract_indication_and_instructions(
    sub_adm: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> Tuple[Optional[Any], Optional[str]]:
    indication = None
    instructions = None
    for rel in find_children(sub_adm, "entryRelationship"):
        rel_type = get_attr(rel, "typeCode")

        if indication is None:
            obs = find_child(rel, "observation")
            if obs is not None and (has_template_id(get_template_ids(obs), _INDICATION_TEMPLATE_OID) or rel_type == "RSON"):
                indication = parse_value_element(find_child(obs, "value"), ref_map=ref_map) or None

        if instructions is None:
            act = find_child(rel, "act")
            if act is not None and (has_template_id(get_template_ids(act), _INSTRUCTION_TEMPLATE_OID) or rel_type == "SUBJ"):
                instructions = resolve_text_reference(find_child(act, "text"), ref_map) or None

    return indication, instructions


def parse_medications_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Medications Section (including Active, Administered, Discharge medications)."""
    base = parse_section_base(
        section_el,
        "Medications",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        sub_adm = find_child(entry_el, "substanceAdministration")
        if sub_adm is None:
            continue

        schedule, date_range, effective_times = _parse_medication_timing(sub_adm)
        medication, lot_number, manufacturer = extract_consumable(sub_adm, ref_map)
        indication, instructions = _extract_indication_and_instructions(sub_adm, ref_map)

        entries.append({
            "medication": medication,
            "status": get_attr(find_child(sub_adm, "statusCode"), "code"),
            "dose": parse_quantity(find_child(sub_adm, "doseQuantity")),
            "rate": parse_quantity(find_child(sub_adm, "rateQuantity")),
            "route": parse_code(find_child(sub_adm, "routeCode")),
            "schedule": schedule,
            "date_range": date_range,
            "effective_times": effective_times,
            "indication": indication,
            "instructions": instructions,
            "precondition": _extract_precondition(sub_adm, ref_map),
            "performer": extract_primary_performer(sub_adm),
            "lot_number": lot_number,
            "manufacturer": manufacturer,
            "ids": get_ids(sub_adm),
        })

    base["entries"] = entries
    return base
