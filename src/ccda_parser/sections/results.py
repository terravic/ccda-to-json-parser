"""
Diagnostic Results / Laboratory Tests Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.3, 2.16.840.1.113883.10.20.22.2.3.1
LOINC: 30954-2
"""

from typing import Any, Dict, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import parse_panel_observation, parse_panel_section


def parse_results_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Diagnostic Results Section."""
    return parse_panel_section(
        section_el,
        default_title="Diagnostic Results",
        default_panel_name="Laboratory Panel",
        items_key="results",
        concept_key="test",
        ref_map=ref_map,
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )


def parse_result_observation(
    obs: ET.Element,
    default_time: Optional[Any] = None,
    ref_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Parse single Result observation element."""
    return parse_panel_observation(obs, "test", default_time, ref_map)
