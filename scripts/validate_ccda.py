#!/usr/bin/env python3
"""
C-CDA XML Structural and Conformance Validation Utility.
Checks C-CDA XML files for required HL7 CDA R2 / US Realm C-CDA header elements,
templateIds, patient demographics, and section structures.
"""

import argparse
import os
import sys
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

# Ensure src is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from ccda_parser.utils.code_utils import PLACEHOLDER_DOC_CODE, US_REALM_HEADER_OID
from ccda_parser.utils.date_utils import is_valid_iso_date_or_ts, parse_hl7_date
from ccda_parser.utils.xml_utils import (
    find_child,
    find_children,
    find_descendant,
    get_attr,
    get_template_ids,
    get_text,
    has_template_id,
    parse_xml,
)


def _validate_patient(root: ET.Element, errors: List[str], warnings: List[str]) -> None:
    patient_role = find_descendant(root, "recordTarget/patientRole")
    if patient_role is None:
        errors.append("Missing required <recordTarget>/<patientRole> element")
        return

    patient_el = find_child(patient_role, "patient")
    if patient_el is None:
        errors.append("Missing <patient> element inside patientRole")
        return

    name_el = find_child(patient_el, "name")
    if name_el is None or not get_text(name_el):
        warnings.append("Missing patient <name> element")

    gender_el = find_child(patient_el, "administrativeGenderCode")
    if gender_el is None or not get_attr(gender_el, "code"):
        warnings.append("Missing patient <administrativeGenderCode>")

    birth_val = get_attr(find_child(patient_el, "birthTime"), "value")
    if not birth_val:
        warnings.append("Missing patient <birthTime>")
    elif not is_valid_iso_date_or_ts(parse_hl7_date(birth_val)):
        errors.append(f"Malformed patient <birthTime value='{birth_val}'/>")


def _validate_sections(root: ET.Element, warnings: List[str], info: List[str]) -> None:
    structured_body = find_descendant(root, "component/structuredBody")
    if structured_body is None:
        warnings.append("Missing <structuredBody> in document body (might be non-XML body or narrative-only)")
        return

    sections = list(structured_body.iter("section"))
    info.append(f"Found {len(sections)} clinical sections in structuredBody")
    for idx, section in enumerate(sections, 1):
        title = get_text(find_child(section, "title"))
        sec_code = get_attr(find_child(section, "code"), "code")
        entries = find_children(section, "entry")
        if not title:
            warnings.append(f"Section {idx} is missing a <title> element")
        if not sec_code:
            warnings.append(f"Section {idx} ('{title or 'Untitled'}') is missing a LOINC <code> element")
        info.append(
            f"  Section {idx}: '{title or '(No Title)'}' [Code: {sec_code or 'No Code'}] ({len(entries)} structured entries)"
        )


def validate_ccda_file(xml_path: str) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    info: List[str] = []

    if os.path.isdir(xml_path):
        return {"valid": False, "errors": [f"File not found (path is a directory): {xml_path}"], "warnings": [], "info": []}

    try:
        root = parse_xml(xml_path, strip_ns=True, is_file=True)
    except (FileNotFoundError, IsADirectoryError):
        return {"valid": False, "errors": [f"File not found: {xml_path}"], "warnings": [], "info": []}
    except OSError as e:
        return {"valid": False, "errors": [f"File access error: {e}"], "warnings": [], "info": []}
    except Exception as e:
        return {"valid": False, "errors": [f"XML Parsing Error: {e}"], "warnings": [], "info": []}

    if root.tag.lower() != "clinicaldocument":
        errors.append(f"Root tag must be 'ClinicalDocument', found '{root.tag}'")

    # Check US Realm Header Template ID (exact root OID match)
    if not has_template_id(get_template_ids(root), US_REALM_HEADER_OID):
        warnings.append(f"Missing standard US Realm Header templateId ({US_REALM_HEADER_OID})")
    else:
        info.append("Found US Realm Header templateId")

    # Document Type Code (LOINC)
    code_el = find_child(root, "code")
    doc_code = get_attr(code_el, "code")
    if not doc_code:
        warnings.append("Missing or empty document type <code code='...'/> element in header")
    elif doc_code.strip() == PLACEHOLDER_DOC_CODE:
        errors.append(f"Invalid placeholder document type code '{PLACEHOLDER_DOC_CODE}' in header")
    else:
        disp_name = get_attr(code_el, "displayName") or ""
        info.append(f"Document Code: {doc_code} ({disp_name})")

    # Effective Time (must be valid HL7/ISO-8601 timestamp; matches visualizer CRITICAL rule)
    eff_val = get_attr(find_child(root, "effectiveTime"), "value")
    if not eff_val:
        errors.append("Missing or empty document <effectiveTime value='...'/> in header")
    elif not is_valid_iso_date_or_ts(parse_hl7_date(eff_val)):
        errors.append(f"Malformed document <effectiveTime value='{eff_val}'/> in header")

    _validate_patient(root, errors, warnings)
    _validate_sections(root, warnings, info)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "info": info,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate C-CDA XML file conformance and structure.")
    parser.add_argument("files", nargs="+", help="Path(s) to C-CDA XML file(s).")
    args = parser.parse_args(argv)

    all_valid = True
    for file_path in args.files:
        report = validate_ccda_file(file_path)
        if not report["valid"]:
            all_valid = False
        print("\n" + "=" * 60)
        print(f" C-CDA VALIDATION REPORT: {file_path}")
        print("=" * 60)
        print(f" Status: {'VALID C-CDA' if report['valid'] else 'INVALID / ERRORS FOUND'}\n")

        for key, heading, tag in (
            ("errors", "ERRORS", "[ERROR]"),
            ("warnings", "WARNINGS", "[WARN] "),
            ("info", "DETAILS", "[INFO] "),
        ):
            if report[key]:
                print(f" {heading}:")
                for item in report[key]:
                    print(f"  {tag} {item}")
                print()

        print("=" * 60 + "\n")

    return 0 if all_valid else 1


if __name__ == "__main__":
    sys.exit(main())
