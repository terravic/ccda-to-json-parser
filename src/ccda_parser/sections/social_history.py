"""
Social History Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.17
LOINC: 29762-2
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import parse_section_base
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

_SMOKING_STATUS_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.78"
_SMOKING_STATUS_LOINC = "72166-2"


def parse_social_history_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Social History Section."""
    base = parse_section_base(
        section_el,
        "Social History",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    smoking_status = None
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        obs = find_child(entry_el, "observation")
        if obs is None:
            continue

        obs_ids = get_ids(obs)
        obs_code = parse_code(find_child(obs, "code"), ref_map=ref_map)
        obs_val = parse_value_element(find_child(obs, "value"), ref_map=ref_map)
        obs_time = parse_effective_time(find_child(obs, "effectiveTime"))
        obs_status = get_attr(find_child(obs, "statusCode"), "code")
        obs_tids = get_template_ids(obs)

        code_val = obs_code.get("code") if obs_code else ""
        if code_val == _SMOKING_STATUS_LOINC or has_template_id(obs_tids, _SMOKING_STATUS_TEMPLATE_OID):
            smoking_status = {
                "status": obs_val,
                "date": obs_time,
                "ids": obs_ids,
            }

        entries.append({
            "observation": obs_code,
            "value": obs_val,
            "date": obs_time,
            "status": obs_status,
            "ids": obs_ids,
        })

    base["smoking_status"] = smoking_status
    base["entries"] = entries
    return base
