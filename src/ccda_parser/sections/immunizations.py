"""
Immunizations Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.2, 2.16.840.1.113883.10.20.22.2.2.1
LOINC: 11369-6
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import (
    extract_consumable,
    extract_primary_performer,
    parse_quantity,
    parse_section_base,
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

_REFUSAL_REASON_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.53"
_REFUSAL_REASON_CODES = frozenset({
    "PATOBJ",
    "IMMUNIZ",
    "MEDPREC",
    "OSTOCK",
    "PHILISOP",
    "RELIG",
    "VACEFF",
    "VACSAF",
    "refusal",
})


def _extract_refusal_reason(
    sub_adm: ET.Element,
    ref_map: Optional[Mapping[str, str]],
) -> Optional[Any]:
    # C-CDA R2.1 2.16.840.1.113883.10.20.22.4.53 stores refusal reason in <code> when <value> is absent
    refusal_reason = None
    for rel in find_children(sub_adm, "entryRelationship"):
        obs = find_child(rel, "observation")
        if obs is None:
            continue
        obs_tids = get_template_ids(obs)
        obs_code = parse_code(find_child(obs, "code"), ref_map=ref_map)
        rel_type = get_attr(rel, "typeCode")
        if (
            has_template_id(obs_tids, _REFUSAL_REASON_TEMPLATE_OID)
            or rel_type == "RSON"
            or (obs_code and obs_code.get("code") in _REFUSAL_REASON_CODES)
        ):
            refusal_reason = parse_value_element(find_child(obs, "value"), ref_map=ref_map) or obs_code
    return refusal_reason


def parse_immunizations_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Immunizations Section."""
    base = parse_section_base(
        section_el,
        "Immunizations",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        sub_adm = find_child(entry_el, "substanceAdministration")
        if sub_adm is None:
            continue

        vaccine, lot_number, manufacturer = extract_consumable(sub_adm, ref_map)

        entries.append({
            "vaccine": vaccine,
            "date": parse_effective_time(find_child(sub_adm, "effectiveTime")),
            "status": get_attr(find_child(sub_adm, "statusCode"), "code"),
            "negated": (get_attr(sub_adm, "negationInd") or "").strip().lower() == "true",
            "refusal_reason": _extract_refusal_reason(sub_adm, ref_map),
            "dose": parse_quantity(find_child(sub_adm, "doseQuantity")),
            "route": parse_code(find_child(sub_adm, "routeCode")),
            "site": parse_code(find_child(sub_adm, "approachSiteCode")),
            "lot_number": lot_number,
            "manufacturer": manufacturer,
            "performer": extract_primary_performer(sub_adm),
            "ids": get_ids(sub_adm),
        })

    base["entries"] = entries
    return base
