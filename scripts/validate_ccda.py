#!/usr/bin/env python3
"""
C-CDA XML Structural and Conformance Validation Utility.
Checks C-CDA XML files for required HL7 CDA R2 / US Realm C-CDA header elements,
templateIds, patient demographics, and section structures.
"""

import argparse
import os
import sys
from typing import List, Optional

# Ensure src is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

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


def validate_ccda_file(xml_path: str) -> dict:
    errors = []
    warnings = []
    info = []

    if not os.path.isfile(xml_path):
        return {"valid": False, "errors": [f"File not found: {xml_path}"], "warnings": [], "info": []}

    try:
        root = parse_xml(xml_path, strip_ns=True, is_file=True)
    except Exception as e:
        return {"valid": False, "errors": [f"XML Parsing Error: {e}"], "warnings": [], "info": []}

    if root.tag.lower() != "clinicaldocument":
        errors.append(f"Root tag must be 'ClinicalDocument', found '{root.tag}'")

    # Check US Realm Header Template ID (exact root OID match)
    doc_tids = get_template_ids(root)
    if not has_template_id(doc_tids, "2.16.840.1.113883.10.20.22.1.1"):
        warnings.append("Missing standard US Realm Header templateId (2.16.840.1.113883.10.20.22.1.1)")
    else:
        info.append("Found US Realm Header templateId")

    # Document Type Code (LOINC)
    code_el = find_child(root, "code")
    doc_code = get_attr(code_el, "code") if code_el is not None else None
    if not doc_code:
        warnings.append("Missing or empty document type <code code='...'/> element in header")
    elif doc_code.strip() == "00000-0":
        errors.append("Invalid placeholder document type code '00000-0' in header")
    else:
        disp_name = get_attr(code_el, "displayName") or ""
        info.append(f"Document Code: {doc_code} ({disp_name})")

    # Effective Time (must be valid HL7/ISO-8601 timestamp; matches visualizer CRITICAL rule)
    eff_time = find_child(root, "effectiveTime")
    eff_val = get_attr(eff_time, "value") if eff_time is not None else None
    if not eff_val:
        errors.append("Missing or empty document <effectiveTime value='...'/> in header")
    else:
        parsed_eff = parse_hl7_date(eff_val)
        if not is_valid_iso_date_or_ts(parsed_eff):
            errors.append(f"Malformed document <effectiveTime value='{eff_val}'/> in header")

    # Patient demographics
    patient_role = find_descendant(root, "recordTarget/patientRole")
    if patient_role is None:
        errors.append("Missing required <recordTarget>/<patientRole> element")
    else:
        patient_el = find_child(patient_role, "patient")
        if patient_el is None:
            errors.append("Missing <patient> element inside patientRole")
        else:
            name_el = find_child(patient_el, "name")
            if name_el is None or not get_text(name_el):
                warnings.append("Missing patient <name> element")
            gender_el = find_child(patient_el, "administrativeGenderCode")
            if gender_el is None or not get_attr(gender_el, "code"):
                warnings.append("Missing patient <administrativeGenderCode>")
            birth_el = find_child(patient_el, "birthTime")
            birth_val = get_attr(birth_el, "value") if birth_el is not None else None
            if not birth_val:
                warnings.append("Missing patient <birthTime>")
            else:
                parsed_birth = parse_hl7_date(birth_val)
                if not is_valid_iso_date_or_ts(parsed_birth):
                    errors.append(f"Malformed patient <birthTime value='{birth_val}'/>")

    # Structured Body & Sections
    structured_body = find_descendant(root, "component/structuredBody")
    if structured_body is None:
        warnings.append("Missing <structuredBody> in document body (might be non-XML body or narrative-only)")
    else:
        sections = list(structured_body.iter("section"))
        info.append(f"Found {len(sections)} clinical sections in structuredBody")
        for i, s in enumerate(sections, 1):
            title = get_text(find_child(s, "title"))
            s_code = get_attr(find_child(s, "code"), "code")
            entries = find_children(s, "entry")
            if not title:
                warnings.append(f"Section {i} is missing a <title> element")
            if not s_code:
                warnings.append(f"Section {i} ('{title or 'Untitled'}') is missing a LOINC <code> element")
            info.append(f"  Section {i}: '{title or '(No Title)'}' [Code: {s_code or 'No Code'}] ({len(entries)} structured entries)")

    is_valid = len(errors) == 0
    return {
        "valid": is_valid,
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
        res = validate_ccda_file(file_path)
        if not res["valid"]:
            all_valid = False
        print("\n" + "=" * 60)
        print(f" C-CDA VALIDATION REPORT: {file_path}")
        print("=" * 60)
        print(f" Status: {'VALID C-CDA' if res['valid'] else 'INVALID / ERRORS FOUND'}\n")

        if res["errors"]:
            print(" ERRORS:")
            for e in res["errors"]:
                print(f"  [ERROR] {e}")
            print()

        if res["warnings"]:
            print(" WARNINGS:")
            for w in res["warnings"]:
                print(f"  [WARN]  {w}")
            print()

        if res["info"]:
            print(" DETAILS:")
            for inf in res["info"]:
                print(f"  [INFO]  {inf}")
            print()

        print("=" * 60 + "\n")

    return 0 if all_valid else 1


if __name__ == "__main__":
    sys.exit(main())
