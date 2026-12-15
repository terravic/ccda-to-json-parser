"""
Core C-CDA (Consolidated Clinical Document Architecture) to JSON Parser Engine.
"""

from collections import ChainMap
import logging
import os
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union
import xml.etree.ElementTree as ET

from .sections import KNOWN_SECTION_TYPES, identify_section_type, parse_header, parse_section
from .utils.narrative_utils import build_id_reference_map
from .utils.xml_utils import (
    find_child,
    find_children,
    find_descendant,
    parse_xml,
)

logger = logging.getLogger(__name__)

MEDICATION_SECTION_KEYS: Tuple[str, ...] = (
    "medications",
    "discharge_medications",
    "medications_administered",
)
PROBLEM_SECTION_KEYS: Tuple[str, ...] = (
    "problems",
    "discharge_diagnoses",
    "admission_diagnoses",
)


def iter_section_dicts(sections: Dict[str, Any], section_keys: Iterable[str]) -> List[Dict[str, Any]]:
    """Return a flat list of section dicts for one or more canonical section keys (handling duplicates)."""
    out: List[Dict[str, Any]] = []
    for key in section_keys:
        sec = sections.get(key)
        if not sec:
            continue
        if isinstance(sec, list):
            out.extend(s for s in sec if isinstance(s, dict))
        elif isinstance(sec, dict):
            out.append(sec)
    return out


def collect_section_items(
    sections: Dict[str, Any],
    section_keys: Tuple[str, ...],
    item_key: str = "entries",
) -> List[Dict[str, Any]]:
    """Collect entries/measurements/results across one or more section keys, supporting duplicate sections."""
    items: List[Dict[str, Any]] = []
    for sec in iter_section_dicts(sections, section_keys):
        items.extend(sec.get(item_key) or [])
    return items


def collect_panel_items(
    sections: Dict[str, Any],
    section_keys: Tuple[str, ...],
    item_key: str,
) -> List[Dict[str, Any]]:
    """Collect flat observations from panel-based sections, falling back to panel children if flat list is empty."""
    items: List[Dict[str, Any]] = []
    for sec in iter_section_dicts(sections, section_keys):
        flat = sec.get(item_key) or []
        if flat:
            items.extend(flat)
        else:
            for panel in sec.get("panels") or []:
                items.extend(panel.get(item_key) or [])
    return items


def _count_section_items(
    sections: Dict[str, Any],
    section_keys: Tuple[str, ...],
    item_key: str = "entries",
) -> int:
    return sum(len(sec.get(item_key) or ()) for sec in iter_section_dicts(sections, section_keys))


def _append_section(sections_dict: Dict[str, Any], sec_type: str, parsed_section: Dict[str, Any]) -> None:
    if sec_type not in sections_dict:
        sections_dict[sec_type] = parsed_section
    elif isinstance(sections_dict[sec_type], list):
        sections_dict[sec_type].append(parsed_section)
    else:
        sections_dict[sec_type] = [sections_dict[sec_type], parsed_section]


def _collect_nested_sections(container: ET.Element) -> List[ET.Element]:
    """Collect top-level and recursively nested HL7 CDA <component>/<section> elements."""
    found: List[ET.Element] = []
    for comp in find_children(container, "component"):
        sec = find_child(comp, "section")
        if sec is not None:
            found.append(sec)
            found.extend(_collect_nested_sections(sec))
    return found


def build_clinical_summary(patient: Dict[str, Any], sections: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a high-level summary overview of the clinical document."""
    patient_name = ""
    if patient.get("name"):
        patient_name = patient["name"].get("full_name", "")

    dob = patient.get("birth_time")
    gender = ""
    if patient.get("gender"):
        gender = patient["gender"].get("display_name") or patient["gender"].get("code") or ""

    return {
        "patient_name": patient_name,
        "date_of_birth": dob,
        "gender": gender,
        "counts": {
            "allergies": _count_section_items(sections, ("allergies",), "entries"),
            "medications": _count_section_items(sections, MEDICATION_SECTION_KEYS, "entries"),
            "problems": _count_section_items(sections, PROBLEM_SECTION_KEYS, "entries"),
            "immunizations": _count_section_items(sections, ("immunizations",), "entries"),
            "vital_signs": _count_section_items(sections, ("vital_signs",), "measurements"),
            "lab_results": _count_section_items(sections, ("results",), "results"),
            "encounters": _count_section_items(sections, ("encounters",), "entries"),
            "procedures": _count_section_items(sections, ("procedures",), "entries"),
        },
        "available_sections": list(sections.keys()),
    }


def _normalize_sections_filter(
    sections_filter: Optional[Iterable[str]],
    available_keys: Iterable[str],
) -> Optional[List[str]]:
    if sections_filter is None:
        return None
    normalized = [str(s).strip().lower() for s in sections_filter if str(s).strip()]
    if not normalized:
        raise ValueError("sections_filter cannot be empty")
    allowed = KNOWN_SECTION_TYPES | {k.lower() for k in available_keys}
    unknown = [s for s in normalized if s not in allowed]
    if unknown:
        raise ValueError(f"Unknown section filter(s): {', '.join(unknown)}")
    return normalized


class CCDAParser:
    """
    Parser engine that converts HL7 C-CDA XML documents into structured JSON format.
    Handles all C-CDA document types (CCD, Discharge Summary, Referral Note, Care Plan, etc.)
    and handles XML syntax variations (namespaces, null flavors, narrative references).
    """

    def __init__(self, strict: bool = False):
        """
        Args:
            strict: If True, raises exceptions on non-ClinicalDocument roots or malformed sections;
                    if False, catches and logs.
        """
        self.strict = strict

    def parse(
        self,
        xml_source: Union[str, bytes, os.PathLike, ET.Element],
        *,
        is_file: Optional[bool] = None,
        include_narrative: bool = True,
        include_raw_tables: bool = True,
        include_all_sections_list: bool = True,
        sections_filter: Optional[Iterable[str]] = None,
    ) -> Dict[str, Any]:
        """
        Parses a C-CDA XML source (file path, raw XML string/bytes, or ElementTree root)
        into a structured dictionary matching the C-CDA JSON schema.
        """
        root = parse_xml(xml_source, strip_ns=True, is_file=is_file)

        # Ensure it's a ClinicalDocument
        if root.tag.lower() != "clinicaldocument":
            found_doc = root.find(".//ClinicalDocument") or root.find(".//clinicaldocument")
            if found_doc is not None:
                root = found_doc
            elif self.strict:
                raise ValueError(f"Root element '{root.tag}' is not 'ClinicalDocument'")
            else:
                logger.warning(f"Root element '{root.tag}' is not 'ClinicalDocument'. Attempting best-effort parse.")

        # Build document-wide reference lookup map; per-section maps override duplicate local IDs
        doc_ref_map = build_id_reference_map(root)

        # 1. Parse Header (Document Metadata & Patient Demographics)
        header_data = parse_header(root)
        patient_data = header_data.pop("patient", {})

        # 2. Locate Sections (including nested subsections under structuredBody)
        sections_dict: Dict[str, Any] = {}
        all_sections_list: List[Dict[str, Any]] = []

        structured_body = find_descendant(root, "component/structuredBody")
        if structured_body is not None:
            section_elements = _collect_nested_sections(structured_body)
        else:
            section_elements = list(root.iter("section"))

        # Identify section types and validate sections_filter before parsing excluded sections
        identified_sections = [(sec_el, identify_section_type(sec_el)) for sec_el in section_elements]
        allowed_sections = _normalize_sections_filter(
            sections_filter,
            (sec_type for _, sec_type in identified_sections),
        )
        allowed_set = set(allowed_sections) if allowed_sections is not None else None

        # 3. Parse each included section with section-scoped reference priority (zero-copy ChainMap)
        for sec_el, sec_type in identified_sections:
            if allowed_set is not None and sec_type.lower() not in allowed_set:
                continue
            try:
                sec_ref_map = build_id_reference_map(sec_el)
                effective_ref_map: Mapping[str, str] = (
                    ChainMap(sec_ref_map, doc_ref_map) if sec_ref_map else doc_ref_map
                )
                sec_type, parsed_section = parse_section(
                    sec_el,
                    effective_ref_map,
                    include_narrative=include_narrative,
                    include_raw_tables=include_raw_tables,
                    section_type=sec_type,
                )

                parsed_section["section_type"] = sec_type
                all_sections_list.append(parsed_section)
                _append_section(sections_dict, sec_type, parsed_section)

            except Exception as e:
                logger.error(f"Error parsing section: {e}", exc_info=True)
                if self.strict:
                    raise
                error_sec = {
                    "section_type": "error",
                    "error": str(e),
                    "title": "Error Section",
                }
                all_sections_list.append(error_sec)

        # 4. Build Quick Clinical Summary
        summary = build_clinical_summary(patient_data, sections_dict)

        result: Dict[str, Any] = {
            "document_meta": header_data,
            "patient": patient_data,
            "summary": summary,
            "sections": sections_dict,
        }
        if include_all_sections_list:
            result["all_sections"] = all_sections_list

        return result


def parse_ccda(
    xml_source: Union[str, bytes, ET.Element],
    include_narrative: bool = True,
    include_raw_tables: bool = True,
    include_all_sections_list: bool = True,
    sections_filter: Optional[Iterable[str]] = None,
    strict: bool = False,
) -> Dict[str, Any]:
    """Convenience function to parse inline C-CDA XML string, bytes, or Element (never opens files)."""
    parser = CCDAParser(strict=strict)
    return parser.parse(
        xml_source,
        is_file=False,
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
        include_all_sections_list=include_all_sections_list,
        sections_filter=sections_filter,
    )


def parse_ccda_file(
    file_path: Union[str, os.PathLike],
    include_narrative: bool = True,
    include_raw_tables: bool = True,
    include_all_sections_list: bool = True,
    sections_filter: Optional[Iterable[str]] = None,
    strict: bool = False,
) -> Dict[str, Any]:
    """Convenience function to parse a C-CDA XML file from disk (rejects inline XML strings)."""
    parser = CCDAParser(strict=strict)
    return parser.parse(
        file_path,
        is_file=True,
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
        include_all_sections_list=include_all_sections_list,
        sections_filter=sections_filter,
    )
