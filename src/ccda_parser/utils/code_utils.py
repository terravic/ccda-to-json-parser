"""
HL7 Coded Concept extraction and Code System OID mapping utilities.

Supports standard terminologies:
- SNOMED CT (2.16.840.1.113883.6.96)
- LOINC (2.16.840.1.113883.6.1)
- RxNorm (2.16.840.1.113883.6.88)
- ICD-10-CM (2.16.840.1.113883.6.90)
- ICD-9-CM (2.16.840.1.113883.6.103)
- CPT-4 (2.16.840.1.113883.6.12)
- CVX (2.16.840.1.113883.12.292)
- NDC (2.16.840.1.113883.6.69)
- NDF-RT (2.16.840.1.113883.6.89)
- UNII (2.16.840.1.113883.4.9)
- HL7 Administrative Gender (2.16.840.1.113883.5.1)
- HL7 ActCode / Confidentiality / NullFlavor
"""

import math
from typing import Any, Dict, List, Mapping, Optional
import xml.etree.ElementTree as ET

from .xml_utils import find_child, find_children, get_attr, get_null_flavor, get_text


US_REALM_HEADER_OID = "2.16.840.1.113883.10.20.22.1.1"
PLACEHOLDER_DOC_CODE = "00000-0"
SNOMED_CT_OID = "2.16.840.1.113883.6.96"

# Standard OID to Code System Name mappings
KNOWN_CODE_SYSTEMS: Dict[str, str] = {
    "2.16.840.1.113883.6.96": "SNOMED CT",
    "2.16.840.1.113883.6.1": "LOINC",
    "2.16.840.1.113883.6.88": "RxNorm",
    "2.16.840.1.113883.6.90": "ICD-10-CM",
    "2.16.840.1.113883.6.4": "ICD-10-PCS",
    "2.16.840.1.113883.6.103": "ICD-9-CM",
    "2.16.840.1.113883.6.104": "ICD-9-PCS",
    "2.16.840.1.113883.6.12": "CPT-4",
    "2.16.840.1.113883.12.292": "CVX",
    "2.16.840.1.113883.6.69": "NDC",
    "2.16.840.1.113883.6.89": "NDF-RT",
    "2.16.840.1.113883.4.9": "UNII",
    "2.16.840.1.113883.6.8": "UCUM",
    "2.16.840.1.113883.3.26.1.1": "NCI Thesaurus",
    "2.16.840.1.113883.5.1": "AdministrativeGender",
    "2.16.840.1.113883.5.25": "Confidentiality",
    "2.16.840.1.113883.5.83": "ObservationInterpretation",
    "2.16.840.1.113883.5.4": "ActCode",
    "2.16.840.1.113883.5.1008": "NullFlavor",
    "2.16.840.1.113883.6.238": "Race & Ethnicity - CDC",
    "2.16.840.1.113883.5.2": "MaritalStatus",
    "2.16.840.1.113883.5.60": "LanguageAbilityMode",
    "2.16.840.1.113883.5.61": "LanguageAbilityProficiency",
    "2.16.840.1.113883.5.111": "RoleCode",
    "2.16.840.1.113883.5.8": "ActReason",
    "2.16.840.1.113883.5.14": "ActStatus",
}


def _extract_base_code_fields(elem: ET.Element, *, allow_empty_code: bool) -> Dict[str, Any]:
    code = get_attr(elem, "code")
    display_name = get_attr(elem, "displayName")
    code_system = get_attr(elem, "codeSystem")
    code_system_name = get_attr(elem, "codeSystemName") or (
        KNOWN_CODE_SYSTEMS.get(code_system) if code_system else None
    )

    result: Dict[str, Any] = {}
    if code is not None if allow_empty_code else bool(code):
        result["code"] = code
    if display_name:
        result["display_name"] = display_name
    if code_system:
        result["code_system"] = code_system
    if code_system_name:
        result["code_system_name"] = code_system_name
    return result


def parse_code(
    elem: Optional[ET.Element],
    ref_map: Optional[Mapping[str, str]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Parses an HL7 CD, CE, CV, CS, or SC coded element.
    Extracts code, displayName, codeSystem, codeSystemName, translations,
    originalText/reference, and nullFlavor without dropping metadata on nullFlavor='OTH'.
    """
    if elem is None:
        return None

    result = _extract_base_code_fields(elem, allow_empty_code=True)
    null_flavor = get_null_flavor(elem)
    code_system_version = get_attr(elem, "codeSystemVersion")

    orig_text_el = find_child(elem, "originalText")
    original_text = get_text(orig_text_el) if orig_text_el is not None else None
    ref_val = get_attr(find_child(orig_text_el, "reference"), "value")
    reference_id = ref_val.lstrip("#") if ref_val else None

    if "display_name" not in result:
        resolved = original_text or (ref_map.get(reference_id) if (reference_id and ref_map) else None)
        if resolved:
            result["display_name"] = resolved

    translations = [
        trans_dict
        for trans_el in find_children(elem, "translation")
        if (trans_dict := parse_single_code(trans_el))
    ]

    if code_system_version:
        result["code_system_version"] = code_system_version
    if original_text:
        result["original_text"] = original_text
    if reference_id:
        result["reference_id"] = reference_id
    if translations:
        result["translations"] = translations
    if null_flavor:
        result["null_flavor"] = null_flavor

    return result or None


def parse_single_code(elem: Optional[ET.Element]) -> Optional[Dict[str, Any]]:
    """Helper to parse a single code element without nested translations."""
    if elem is None:
        return None
    return _extract_base_code_fields(elem, allow_empty_code=False) or None


def parse_finite_float(s: Any) -> Optional[float]:
    """Parse s as a finite float (excluding bool/NaN/Inf), or return None."""
    if s is None or isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        fval = float(s)
        return fval if math.isfinite(fval) else None
    if not isinstance(s, str):
        return None
    s_str = s.strip()
    if not s_str:
        return None
    try:
        fval = float(s_str)
    except (ValueError, TypeError):
        return None
    return fval if math.isfinite(fval) else None


def _parse_pq_bound(bound_el: Optional[ET.Element]) -> Optional[Dict[str, Any]]:
    val = get_attr(bound_el, "value")
    if not val:
        return None
    parsed = parse_finite_float(val)
    return {
        "value": parsed if parsed is not None else val,
        "unit": get_attr(bound_el, "unit"),
    }


def parse_value_element(
    elem: Optional[ET.Element],
    ref_map: Optional[Mapping[str, str]] = None,
) -> Optional[Any]:
    """
    Parses an HL7 <value> element which can be:
    - PQ (Physical Quantity): value and unit (e.g. value="120" unit="mm[Hg]")
    - CD / CE (Coded): code, displayName, codeSystem (including nullFlavor='OTH' with translations/originalText)
    - ST (String): text content
    - BL (Boolean): value="true"/"false"
    - INT / REAL (Numeric): value="1" or "1e5"
    - IVL_PQ (Interval Physical Quantity): low, high
    """
    if elem is None:
        return None

    null_flavor = get_null_flavor(elem)
    xsi_type = get_attr(elem, "type") or elem.attrib.get("{http://www.w3.org/2001/XMLSchema-instance}type")
    xsi_local = xsi_type.lower().split(":")[-1] if xsi_type else ""

    val = get_attr(elem, "value")
    unit = get_attr(elem, "unit")
    if val is not None and (unit is not None or xsi_local == "pq"):
        parsed = parse_finite_float(val)
        quantity: Dict[str, Any] = {
            "type": "PQ",
            "value": parsed if parsed is not None else val,
            "unit": unit,
            "formatted": f"{val} {unit}".strip() if unit else str(val),
        }
        if null_flavor:
            quantity["null_flavor"] = null_flavor
        return quantity

    code = get_attr(elem, "code")
    if code is not None or xsi_local in ("cd", "ce", "cv", "cs", "sc"):
        cd_data = parse_code(elem, ref_map=ref_map)
        if cd_data:
            cd_data["type"] = "CD"
            return cd_data

    if val is not None:
        s_val = val.strip()
        s_low = s_val.lower()
        if s_low in ("true", "false"):
            return {"type": "BL", "value": s_low == "true"}
        parsed = parse_finite_float(s_val)
        if parsed is not None:
            if "." in s_val or "e" in s_low:
                return {"type": "NUM", "value": parsed}
            try:
                return {"type": "NUM", "value": int(s_val)}
            except ValueError:
                return {"type": "NUM", "value": parsed}
        return {"type": "ST", "value": val}

    low_el = find_child(elem, "low")
    high_el = find_child(elem, "high")
    if low_el is not None or high_el is not None:
        return {
            "type": "IVL_PQ",
            "low": _parse_pq_bound(low_el),
            "high": _parse_pq_bound(high_el),
        }

    # Preserve originalText / reference / translations when nullFlavor is present
    if null_flavor:
        return parse_code(elem, ref_map=ref_map)

    inner_text = get_text(elem)
    if inner_text:
        return {"type": "ST", "value": inner_text}

    return None


def is_number(s: Any) -> bool:
    """Check if value is a valid finite numeric value (int or float, excluding bool)."""
    return parse_finite_float(s) is not None
