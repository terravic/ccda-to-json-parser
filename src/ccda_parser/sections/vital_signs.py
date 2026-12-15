"""
Vital Signs Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.4, 2.16.840.1.113883.10.20.22.2.4.1
LOINC: 8716-3
"""

from typing import Any, Dict, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import parse_panel_observation, parse_panel_section


def parse_vital_signs_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Vital Signs Section."""
    return parse_panel_section(
        section_el,
        default_title="Vital Signs",
        default_panel_name="Vital Signs Panel",
        items_key="measurements",
        concept_key="vital_sign",
        ref_map=ref_map,
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )


def parse_vital_sign_observation(
    obs: ET.Element,
    default_time: Optional[Any] = None,
    ref_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Parse single Vital Sign observation element."""
    return parse_panel_observation(obs, "vital_sign", default_time, ref_map)
