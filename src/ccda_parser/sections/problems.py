"""
Problems / Conditions / Health Concerns Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.5, 2.16.840.1.113883.10.20.22.2.5.1
LOINC: 11450-4, 18776-5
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
    get_attr,
    get_ids,
    get_template_ids,
    has_template_id,
)

_STATUS_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.6"
_AGE_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.31"
_HEALTH_STATUS_TEMPLATE_OID = "2.16.840.1.113883.10.20.22.4.5"


def parse_problems_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Problems Section."""
    base = parse_section_base(
        section_el,
        "Problems and Conditions",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        obs_elements, act_ids, concern_status, concern_time = extract_concern_observations(entry_el)

        for obs in obs_elements:
            obs_ids = get_ids(obs)
            obs_type = parse_code(find_child(obs, "code"))
            obs_value = parse_value_element(find_child(obs, "value"), ref_map=ref_map)
            obs_time = parse_effective_time(find_child(obs, "effectiveTime"))
            obs_status = get_attr(find_child(obs, "statusCode"), "code")

            if isinstance(obs_value, dict):
                problem = obs_value
            else:
                problem = {"display_name": str(obs_value) if obs_value else None}

            clinical_status = concern_status or obs_status
            age_at_onset = None
            health_status = None

            for rel in find_children(obs, "entryRelationship"):
                rel_obs = find_child(rel, "observation")
                if rel_obs is None:
                    continue

                rel_tids = get_template_ids(rel_obs)
                rel_code = parse_code(find_child(rel_obs, "code"))
                code_val = rel_code.get("code") if rel_code else ""

                if code_val == "33999-4" or has_template_id(rel_tids, _STATUS_TEMPLATE_OID):
                    status_display = extract_status_display(rel_obs)
                    if status_display:
                        clinical_status = status_display
                elif has_template_id(rel_tids, _AGE_TEMPLATE_OID) or code_val == "445518008":
                    age_at_onset = parse_value_element(find_child(rel_obs, "value"))
                elif code_val == "11323-3" or has_template_id(rel_tids, _HEALTH_STATUS_TEMPLATE_OID):
                    health_status = parse_value_element(find_child(rel_obs, "value"))

            entries.append({
                "problem": problem,
                "problem_type": obs_type,
                "status": clinical_status,
                "effective_time": obs_time or concern_time,
                "age_at_onset": age_at_onset,
                "health_status": health_status,
                "ids": obs_ids or act_ids,
            })

    base["entries"] = entries
    return base
