"""
Generic Section Parser for any C-CDA section (Plan of Care, Hospital Course, Chief Complaint, etc.).
Extracts narrative text, structured tables, and any embedded clinical entries.
"""

from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from ._common import parse_section_base, resolve_text_reference
from ..utils.code_utils import parse_code, parse_value_element
from ..utils.date_utils import parse_effective_time
from ..utils.xml_utils import (
    find_child,
    find_children,
    get_attr,
    get_ids,
    get_template_ids,
)


def parse_generic_section(
    section_el: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """
    Parses any C-CDA section into a rich structured representation with narrative text,
    extracted tables, and generic entry extraction.
    """
    base = parse_section_base(
        section_el,
        "Clinical Section",
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    entries: List[Dict[str, Any]] = [
        parse_generic_entry(child, ref_map)
        for entry_el in find_children(section_el, "entry")
        for child in entry_el
        if isinstance(child.tag, str)
    ]
    base["entries"] = entries
    return base


def parse_generic_entry(elem: ET.Element, ref_map: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Generically parse a clinical statement entry (act, observation, procedure, etc.)."""
    relationships: List[Dict[str, Any]] = []
    for rel in find_children(elem, "entryRelationship"):
        type_code = get_attr(rel, "typeCode")
        for rel_child in rel:
            if not isinstance(rel_child.tag, str):
                continue
            rel_entry = parse_generic_entry(rel_child, ref_map)
            rel_entry["relationship_type"] = type_code
            relationships.append(rel_entry)

    return {
        "statement_type": elem.tag,
        "template_ids": get_template_ids(elem),
        "code": parse_code(find_child(elem, "code"), ref_map=ref_map),
        "value": parse_value_element(find_child(elem, "value"), ref_map=ref_map),
        "text": resolve_text_reference(find_child(elem, "text"), ref_map),
        "date": parse_effective_time(find_child(elem, "effectiveTime")),
        "status": get_attr(find_child(elem, "statusCode"), "code"),
        "relationships": relationships or None,
        "ids": get_ids(elem),
    }
