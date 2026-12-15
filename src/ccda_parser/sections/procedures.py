"""
Procedures Section Parser.
TemplateIds: 2.16.840.1.113883.10.20.22.2.7, 2.16.840.1.113883.10.20.22.2.7.1
LOINC: 47519-4
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import extract_performers, parse_section_base
from ..utils.code_utils import parse_code
from ..utils.date_utils import parse_effective_time
from ..utils.xml_utils import (
    find_child,
    find_children,
    find_descendant,
    get_attr,
    get_ids,
)


def _find_procedure_statement(entry_el: ET.Element) -> Optional[ET.Element]:
    for tag in ("procedure", "observation", "act"):
        elem = find_child(entry_el, tag)
        if elem is not None:
            return elem
    return None


def parse_procedures_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse C-CDA Procedures Section."""
    base = parse_section_base(
        section_el,
        "Procedures",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        proc_el = _find_procedure_statement(entry_el)
        if proc_el is None:
            continue

        devices: List[Optional[Dict[str, Any]]] = []
        for part in find_children(proc_el, "participant"):
            device = find_descendant(part, "participantRole/playingDevice")
            if device is not None:
                devices.append(parse_code(find_child(device, "code")))

        entries.append({
            "procedure": parse_code(find_child(proc_el, "code"), ref_map=ref_map),
            "status": get_attr(find_child(proc_el, "statusCode"), "code"),
            "date": parse_effective_time(find_child(proc_el, "effectiveTime")),
            "target_site": parse_code(find_child(proc_el, "targetSiteCode")),
            "performers": extract_performers(proc_el),
            "devices": devices or None,
            "ids": get_ids(proc_el),
        })

    base["entries"] = entries
    return base
