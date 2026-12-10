#!/usr/bin/env python3
"""
Batch converter script for sample C-CDA files.
Demonstrates end-to-end conversion and outputs pretty JSON files.
"""

import json
import os
import sys

# Ensure src is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from ccda_parser import generate_patient_dashboard_html, parse_ccda_file
from ccda_parser.cli import print_summary


def _safe_relpath(path: str, start: str) -> str:
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return path


def main() -> int:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    samples_dir = os.path.join(base_dir, "samples")
    output_dir = os.path.join(samples_dir, "converted_json")
    docs_dir = os.path.join(base_dir, "docs")
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(docs_dir, exist_ok=True)

    sample_files = [
        f for f in os.listdir(samples_dir)
        if f.lower().endswith((".xml", ".ccda", ".cda"))
    ]

    print("=" * 70)
    print(" C-CDA TO JSON PARSER - BATCH SAMPLE CONVERTER & DASHBOARDS")
    print("=" * 70)

    failed = 0
    for sf in sorted(sample_files):
        xml_path = os.path.join(samples_dir, sf)
        base_name = os.path.splitext(sf)[0]
        json_path = os.path.join(output_dir, f"{base_name}.json")

        print(f"\nProcessing: {sf} ...")
        try:
            with open(xml_path, "r", encoding="utf-8", errors="replace") as xf:
                raw_xml = xf.read()

            parsed_data = parse_ccda_file(xml_path)

            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(parsed_data, f, indent=2, ensure_ascii=False, default=str)

            rel_json_path = _safe_relpath(json_path, base_dir)
            print(f"[OK] Generated JSON: {rel_json_path}")

            # Generate dashboard for sample 1
            if "sample_1" in sf.lower():
                dash_path = os.path.join(docs_dir, "sample_1_patient_dashboard.html")
                dash_html = generate_patient_dashboard_html(parsed_data, raw_input=raw_xml, input_filename=sf)
                with open(dash_path, "w", encoding="utf-8") as df:
                    df.write(dash_html)
                print(f"[OK] Generated Dashboard: {_safe_relpath(dash_path, base_dir)}")

            print_summary(parsed_data)

        except Exception as e:
            failed += 1
            print(f"[ERROR] Failed to convert {sf}: {e}", file=sys.stderr)

    rel_output_dir = _safe_relpath(output_dir, base_dir)
    if failed:
        print(f"\nCompleted with {failed} error(s).", file=sys.stderr)
        return 1
    print("\nAll samples converted.")
    print(f"JSON outputs saved in: {rel_output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
