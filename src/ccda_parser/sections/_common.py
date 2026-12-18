"""
Shared internal helpers for C-CDA section parsers.
"""

from typing import Any, Dict, List, Mapping, Optional, Tuple
import xml.etree.ElementTree as ET

from .header import parse_name
from ..utils.code_utils import parse_code, parse_finite_float, parse_value_element
from ..utils.date_utils import parse_effective_time
from ..utils.narrative_utils import extract_narrative_and_tables
from ..utils.xml_utils import (
    find_child,
    find_children,
    find_descendant,
    get_attr,
    get_ids,
    get_null_flavor,
    get_template_ids,
    get_text,
)


def parse_section_base(
    section_el: ET.Element,
    default_title: str,
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Extract standard header/narrative envelope shared by all C-CDA sections."""
    base: Dict[str, Any] = {
        "title": get_text(find_child(section_el, "title")) or default_title,
        "code": parse_code(find_child(section_el, "code")),
        "template_ids": get_template_ids(section_el),
    }
    if include_narrative or include_raw_tables:
        narrative, tables = extract_narrative_and_tables(
            find_child(section_el, "text"),
            include_narrative=include_narrative,
            include_raw_tables=include_raw_tables,
        )
        if include_narrative:
            base["narrative"] = narrative
        if include_raw_tables:
            base["tables"] = tables
    return base


def parse_quantity(elem: Optional[ET.Element]) -> Optional[Dict[str, Any]]:
    """Parse an HL7 PQ or IVL_PQ element such as <doseQuantity> or <rateQuantity>."""
    if elem is None:
        return None
    val = get_attr(elem, "value")
    unit = get_attr(elem, "unit")
    null_flavor = get_null_flavor(elem)

    if val is None:
        low_el = find_child(elem, "low")
        high_el = find_child(elem, "high")
        if low_el is not None or high_el is not None:
            low_val = get_attr(low_el, "value")
            high_val = get_attr(high_el, "value")
            low_unit = get_attr(low_el, "unit")
            high_unit = get_attr(high_el, "unit")
            low_parsed = parse_finite_float(low_val)
            high_parsed = parse_finite_float(high_val)
            bound_unit = low_unit or high_unit or unit
            low_obj = (
                {"value": low_parsed if low_parsed is not None else low_val, "unit": low_unit}
                if low_val is not None
                else None
            )
            high_obj = (
                {"value": high_parsed if high_parsed is not None else high_val, "unit": high_unit}
                if high_val is not None
                else None
            )
            if low_val is not None and high_val is not None:
                formatted_ivl = f"{low_val} - {high_val} {bound_unit}".strip() if bound_unit else f"{low_val} - {high_val}"
            elif low_val is not None:
                formatted_ivl = f">= {low_val} {bound_unit}".strip() if bound_unit else f">= {low_val}"
            elif high_val is not None:
                formatted_ivl = f"<= {high_val} {bound_unit}".strip() if bound_unit else f"<= {high_val}"
            else:
                formatted_ivl = None
            ivl_res: Dict[str, Any] = {
                "type": "IVL_PQ",
                "low": low_obj,
                "high": high_obj,
                "unit": bound_unit,
                "formatted": formatted_ivl,
            }
            if null_flavor:
                ivl_res["null_flavor"] = null_flavor
            return ivl_res

    parsed_val = parse_finite_float(val)
    formatted = None
    if val:
        formatted = f"{val} {unit}".strip() if unit else val
    res: Dict[str, Any] = {
        "value": parsed_val if parsed_val is not None else val,
        "unit": unit,
        "formatted": formatted,
    }
    if null_flavor:
        res["null_flavor"] = null_flavor
    return res


def extract_consumable(
    sub_adm: ET.Element,
    ref_map: Optional[Mapping[str, str]] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    """Extract (product_code, lot_number, manufacturer) from <consumable>/<manufacturedProduct>."""
    manuf_prod = find_descendant(sub_adm, "consumable/manufacturedProduct")
    if manuf_prod is None:
        return None, None, None

    product = None
    lot_number = None
    manuf_mat = find_child(manuf_prod, "manufacturedMaterial")
    if manuf_mat is not None:
        product = parse_code(find_child(manuf_mat, "code"), ref_map=ref_map)
        lot_el = find_child(manuf_mat, "lotNumberText")
        if lot_el is not None:
            lot_number = get_text(lot_el)

    manuf_org = find_child(manuf_prod, "manufacturerOrganization")
    manufacturer = get_text(find_child(manuf_org, "name")) if manuf_org is not None else None
    return product, lot_number, manufacturer


def extract_primary_performer(elem: ET.Element) -> Optional[Dict[str, str]]:
    """Extract first performer's full name as {'name': ...} if present."""
    name_el = find_descendant(elem, "performer/assignedEntity/assignedPerson/name")
    if name_el is None:
        return None
    full_name = parse_name(name_el).get("full_name")
    return {"name": full_name} if full_name else None


def extract_performers(elem: ET.Element) -> List[Dict[str, Any]]:
    """Extract all performer entries with name and role code."""
    performers: List[Dict[str, Any]] = []
    for perf in find_children(elem, "performer"):
        assign_el = find_child(perf, "assignedEntity")
        if assign_el is None:
            continue
        person = find_child(assign_el, "assignedPerson")
        full_name = None
        if person is not None:
            full_name = parse_name(find_child(person, "name")).get("full_name") or None
        performers.append({
            "name": full_name,
            "role": parse_code(find_child(assign_el, "code")),
        })
    return performers


def resolve_text_reference(
    text_el: Optional[ET.Element],
    ref_map: Optional[Mapping[str, str]] = None,
) -> Optional[str]:
    """Extract text from <text>, resolving a nested <reference value='#id'/> via ref_map when present."""
    if text_el is None:
        return None
    text = get_text(text_el)
    if ref_map:
        ref_val = get_attr(find_child(text_el, "reference"), "value")
        if ref_val:
            ref_id = ref_val.lstrip("#")
            if ref_id in ref_map:
                text = ref_map[ref_id]
    return text


def extract_concern_observations(
    entry_el: ET.Element,
) -> Tuple[List[ET.Element], List[Dict[str, str]], Optional[str], Optional[Any]]:
    """Unwrap either a Concern Act containing nested observations or a direct observation."""
    act_el = find_child(entry_el, "act")
    if act_el is not None:
        obs_elements = []
        for rel in find_children(act_el, "entryRelationship"):
            obs = find_child(rel, "observation")
            if obs is not None:
                obs_elements.append(obs)
        return (
            obs_elements,
            get_ids(act_el),
            get_attr(find_child(act_el, "statusCode"), "code"),
            parse_effective_time(find_child(act_el, "effectiveTime")),
        )

    obs = find_child(entry_el, "observation")
    return ([obs] if obs is not None else []), [], None, None


def extract_status_display(obs_el: ET.Element) -> Optional[str]:
    """Extract clinical status display_name (falling back to code) from a status observation."""
    val = parse_value_element(find_child(obs_el, "value"))
    if isinstance(val, dict):
        return val.get("display_name") or val.get("code")
    return None


def parse_panel_observation(
    obs: ET.Element,
    concept_key: str,
    default_time: Optional[Any] = None,
    ref_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Parse a single Vital Sign or Laboratory Result observation element."""
    obs_range = find_descendant(obs, "referenceRange/observationRange")
    reference_range = None
    if obs_range is not None:
        reference_range = parse_value_element(find_child(obs_range, "value")) or get_text(find_child(obs_range, "text"))

    return {
        concept_key: parse_code(find_child(obs, "code"), ref_map=ref_map),
        "value": parse_value_element(find_child(obs, "value"), ref_map=ref_map),
        "interpretation": parse_code(find_child(obs, "interpretationCode")),
        "reference_range": reference_range,
        "date": parse_effective_time(find_child(obs, "effectiveTime")) or default_time,
        "status": get_attr(find_child(obs, "statusCode"), "code"),
        "ids": get_ids(obs),
    }


def parse_panel_section(
    section_el: ET.Element,
    *,
    default_title: str,
    default_panel_name: str,
    items_key: str,
    concept_key: str,
    ref_map: Optional[Mapping[str, str]] = None,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Dict[str, Any]:
    """Parse an organizer-based panel section (Vital Signs or Diagnostic Results)."""
    base = parse_section_base(
        section_el,
        default_title,
        include_narrative=include_narrative,
        include_raw_tables=include_raw_tables,
    )
    panels: List[Dict[str, Any]] = []
    flat_items: List[Dict[str, Any]] = []

    for entry_el in find_children(section_el, "entry"):
        organizer_el = find_child(entry_el, "organizer")
        if organizer_el is None:
            obs = find_child(entry_el, "observation")
            if obs is not None:
                flat_items.append(parse_panel_observation(obs, concept_key, None, ref_map))
            continue

        org_code = parse_code(find_child(organizer_el, "code"), ref_map=ref_map)
        org_time = parse_effective_time(find_child(organizer_el, "effectiveTime"))
        panel_items: List[Dict[str, Any]] = []
        for comp in find_children(organizer_el, "component"):
            obs = find_child(comp, "observation")
            if obs is None:
                continue
            item = parse_panel_observation(obs, concept_key, org_time, ref_map)
            panel_items.append(item)
            flat_items.append(item)

        panels.append({
            "panel_name": (org_code.get("display_name") if org_code else None) or default_panel_name,
            "panel_code": org_code,
            "date": org_time,
            "status": get_attr(find_child(organizer_el, "statusCode"), "code"),
            items_key: panel_items,
            "ids": get_ids(organizer_el),
        })

    base["panels"] = panels
    base[items_key] = flat_items
    return base
