"""
Command-line interface (CLI) for C-CDA to JSON Converter.
"""

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, List, Optional

# Support standalone execution
if __package__ is None or __package__ == "":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from ccda_parser.parser import collect_section_items, iter_section_dicts, parse_ccda_file
    from ccda_parser.visualizer import generate_patient_dashboard_html, generate_workspace_dashboard_html
else:
    from .parser import collect_section_items, iter_section_dicts, parse_ccda_file
    from .visualizer import generate_patient_dashboard_html, generate_workspace_dashboard_html


def _safe_relpath(path: str, start: str) -> str:
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return path


def _resolve_batch_html_path(html_report_arg: str, base_name: str, total_files: int) -> str:
    target = os.path.abspath(html_report_arg)
    is_html_file = target.lower().endswith((".html", ".htm"))
    if is_html_file and total_files == 1:
        return target
    report_dir = os.path.dirname(target) if is_html_file else target
    return os.path.join(report_dir, f"{base_name}_dashboard.html")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert HL7 C-CDA XML clinical documents to structured JSON format.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  ccda-parser input.xml
  ccda-parser input.xml -o output.json --pretty
  ccda-parser ./samples/ -o ./json_output/ --pretty
  ccda-parser input.xml --sections allergies,medications,problems
  ccda-parser input.xml --summary
  ccda-parser input.xml --csv-export ./csv_tables/
  ccda-parser input.xml --html-report patient_report.html
  ccda-parser --mapping-dashboard docs/mapping_dashboard.html
        """,
    )

    parser.add_argument(
        "input",
        nargs="?",
        default=None,
        help="Path to C-CDA XML file or directory containing XML files.",
    )
    parser.add_argument(
        "-o", "--output",
        help="Path to output JSON file (or output directory if input is a directory). Default: stdout",
    )
    parser.add_argument(
        "-p", "--pretty",
        action="store_true",
        default=True,
        help="Pretty-print JSON with 2-space indentation (default: True).",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Output compact JSON without indentation.",
    )
    parser.add_argument(
        "-s", "--sections",
        help="Comma-separated list of sections to include in output (e.g., allergies,medications,problems).",
    )
    parser.add_argument(
        "--no-narrative",
        action="store_true",
        help="Omit plain-text narrative blocks from parsed sections.",
    )
    parser.add_argument(
        "--no-tables",
        action="store_true",
        help="Omit parsed narrative HTML tables from parsed sections.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print a human-readable clinical summary to stdout.",
    )
    parser.add_argument(
        "--csv-export",
        metavar="DIR",
        help="Export parsed clinical sections (allergies, meds, vitals, labs, problems) to CSV files in DIR.",
    )
    parser.add_argument(
        "--html-report",
        metavar="FILE",
        help="Generate an interactive HTML patient report dashboard (file path or directory in batch mode).",
    )
    parser.add_argument(
        "--mapping-dashboard",
        metavar="FILE",
        help="Export the comprehensive C-CDA to JSON mapping matrix interactive dashboard HTML to FILE.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Enable strict mode (fail on non-ClinicalDocument root or malformed XML section).",
    )

    args = parser.parse_args(argv)

    input_path = args.input
    indent = None if args.compact else 2

    # Validate --sections fail-closed at CLI boundary
    filter_sections: Optional[List[str]] = None
    if args.sections is not None:
        filter_sections = [s.strip().lower() for s in args.sections.split(",") if s.strip()]
        if not filter_sections:
            print("Error: --sections must specify at least one section name.", file=sys.stderr)
            return 1

    parse_kwargs = {
        "strict": args.strict,
        "include_narrative": not args.no_narrative,
        "include_raw_tables": not args.no_tables,
        "sections_filter": filter_sections,
    }

    # Handle --mapping-dashboard if requested
    if args.mapping_dashboard:
        out_dash = os.path.abspath(args.mapping_dashboard)
        out_dir = os.path.dirname(out_dash)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        html_out = generate_workspace_dashboard_html()
        with open(out_dash, "w", encoding="utf-8") as f:
            f.write(html_out)
        display_dash = _safe_relpath(out_dash, os.getcwd())
        print(f"[OK] C-CDA to JSON Mapping Matrix Dashboard generated at: {display_dash}")
        if not input_path:
            return 0

    if not input_path:
        parser.print_help()
        return 1

    # Handle Directory or Single File
    if os.path.isdir(input_path):
        xml_files = sorted(
            os.path.join(input_path, f)
            for f in os.listdir(input_path)
            if f.lower().endswith((".xml", ".ccda", ".cda"))
        )
        if not xml_files:
            print(f"No XML files found in directory: {input_path}", file=sys.stderr)
            return 1

        out_dir = args.output or "./parsed_json_output"
        os.makedirs(out_dir, exist_ok=True)

        failed = 0
        for xml_file in xml_files:
            try:
                data = parse_ccda_file(xml_file, **parse_kwargs)

                base_name = os.path.splitext(os.path.basename(xml_file))[0]
                out_file = os.path.join(out_dir, f"{base_name}.json")
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
                print(f"[OK] Converted: {xml_file} -> {out_file}")

                if args.html_report:
                    try:
                        with open(xml_file, "r", encoding="utf-8", errors="replace") as xf:
                            raw_xml_content = xf.read()
                    except Exception:
                        raw_xml_content = None
                    report_html = generate_patient_dashboard_html(
                        data,
                        raw_input=raw_xml_content,
                        input_filename=os.path.basename(xml_file),
                    )
                    report_file = _resolve_batch_html_path(args.html_report, base_name, len(xml_files))
                    os.makedirs(os.path.dirname(report_file), exist_ok=True)
                    with open(report_file, "w", encoding="utf-8") as f:
                        f.write(report_html)
                    print(f"[OK] Visual Report: {report_file}")
            except Exception as e:
                failed += 1
                print(f"[ERROR] Failed to convert {xml_file}: {e}", file=sys.stderr)

        succeeded = len(xml_files) - failed
        print(f"\nProcessed {succeeded}/{len(xml_files)} files into {out_dir}")
        return 1 if failed else 0

    elif os.path.isfile(input_path):
        try:
            data = parse_ccda_file(input_path, **parse_kwargs)

            if args.summary:
                print_summary(data)

            if args.csv_export:
                export_to_csv(data, args.csv_export)
                print(f"[OK] Exported CSV tables to {args.csv_export}")

            if args.html_report:
                try:
                    with open(input_path, "r", encoding="utf-8", errors="replace") as xf:
                        raw_input_content = xf.read()
                except Exception:
                    raw_input_content = None
                report_html = generate_patient_dashboard_html(
                    data,
                    raw_input=raw_input_content,
                    input_filename=os.path.basename(input_path),
                )
                os.makedirs(os.path.dirname(os.path.abspath(args.html_report)), exist_ok=True)
                with open(args.html_report, "w", encoding="utf-8") as f:
                    f.write(report_html)
                print(f"[OK] Visual Dashboard saved to {args.html_report}")

            json_str = json.dumps(data, indent=indent, ensure_ascii=False, default=str)

            if args.output:
                os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(json_str)
                print(f"[OK] JSON saved to {args.output}")
            elif not args.summary and not args.html_report and not args.csv_export:
                print(json_str)

            return 0

        except Exception as e:
            print(f"Error parsing C-CDA document: {e}", file=sys.stderr)
            return 1
    else:
        print(f"File or directory not found: {input_path}", file=sys.stderr)
        return 1


def print_summary(data: Dict[str, Any]) -> None:
    """Print high-level clinical summary of the document."""
    meta = data.get("document_meta", {})
    summary = data.get("summary", {})

    print("\n" + "=" * 60)
    print(f" CLINICAL DOCUMENT SUMMARY: {meta.get('title', 'Clinical Document')}")
    print("=" * 60)
    print(f" Patient Name : {summary.get('patient_name', 'Unknown')}")
    print(f" Date of Birth: {summary.get('date_of_birth', 'Unknown')}")
    print(f" Gender       : {summary.get('gender', 'Unknown')}")
    print(f" Document Date: {meta.get('effective_time', 'Unknown')}")
    print("-" * 60)
    print(" Clinical Data Counts:")
    counts = summary.get("counts", {})
    for k, v in counts.items():
        print(f"   - {k.replace('_', ' ').capitalize():<18}: {v}")
    print("-" * 60)
    print(f" Available Sections: {', '.join(summary.get('available_sections', []))}")
    print("=" * 60 + "\n")


def export_to_csv(data: Dict[str, Any], output_dir: str) -> None:
    """Export clinical entries from sections into CSV files (supporting duplicate canonical sections)."""
    os.makedirs(output_dir, exist_ok=True)
    sections = data.get("sections", {})

    # Allergies CSV
    allergies = collect_section_items(sections, ("allergies",), "entries")
    if allergies:
        with open(os.path.join(output_dir, "allergies.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Substance", "Code", "CodeSystem", "Status", "Severity", "Reactions"])
            for a in allergies:
                sub = a.get("substance") or {}
                sub_name = sub.get("display_name") or sub.get("original_text", "")
                sub_code = sub.get("code", "")
                sub_sys = sub.get("code_system_name", "")
                stat = a.get("status", "")
                sev = a.get("severity")
                sev_str = sev.get("display_name") or sev.get("code", "") if isinstance(sev, dict) else str(sev or "")
                rx_list = []
                rx_sevs = []
                for rx in a.get("reactions") or []:
                    r_val = rx.get("reaction") or {}
                    rx_name = r_val.get("display_name") if isinstance(r_val, dict) else str(r_val)
                    if rx_name:
                        rx_list.append(rx_name)
                    r_sev = rx.get("severity")
                    r_sev_str = r_sev.get("display_name") or r_sev.get("code", "") if isinstance(r_sev, dict) else str(r_sev or "")
                    if r_sev_str and r_sev_str not in rx_sevs:
                        rx_sevs.append(r_sev_str)
                if not sev_str and rx_sevs:
                    sev_str = "; ".join(rx_sevs)
                writer.writerow([sub_name, sub_code, sub_sys, stat, sev_str, "; ".join(rx_list)])

    # Medications CSV (active, discharge, and administered)
    medications = collect_section_items(
        sections,
        ("medications", "discharge_medications", "medications_administered"),
        "entries",
    )
    if medications:
        with open(os.path.join(output_dir, "medications.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Medication", "Code", "CodeSystem", "Status", "Dose", "Route", "Schedule", "Start Date", "End Date"])
            for m in medications:
                med = m.get("medication") or {}
                med_name = med.get("display_name") or med.get("original_text", "")
                med_code = med.get("code", "")
                med_sys = med.get("code_system_name", "")
                stat = m.get("status", "")
                dose = (m.get("dose") or {}).get("formatted", "")
                route = (m.get("route") or {}).get("display_name", "")
                sched = (m.get("schedule") or {}).get("period", {}).get("human_readable", "")
                dr = m.get("date_range") or {}
                start_date = dr.get("low", "") if isinstance(dr, dict) else ""
                end_date = dr.get("high", "") if isinstance(dr, dict) else ""
                writer.writerow([med_name, med_code, med_sys, stat, dose, route, sched, start_date, end_date])

    # Problems CSV (problems, discharge diagnoses, admission diagnoses)
    problems = collect_section_items(
        sections,
        ("problems", "discharge_diagnoses", "admission_diagnoses"),
        "entries",
    )
    if problems:
        with open(os.path.join(output_dir, "problems.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Condition/Problem", "Code", "CodeSystem", "Status", "Onset Date", "Age At Onset"])
            for p in problems:
                prob = p.get("problem") or {}
                p_name = prob.get("display_name") or prob.get("original_text", "")
                p_code = prob.get("code", "")
                p_sys = prob.get("code_system_name", "")
                stat = p.get("status", "")
                eff_time = p.get("effective_time")
                onset = eff_time.get("low") if isinstance(eff_time, dict) else str(eff_time or "")
                age = (p.get("age_at_onset") or {}).get("formatted", "")
                writer.writerow([p_name, p_code, p_sys, stat, onset, age])

    # Vital Signs CSV
    vitals: List[Dict[str, Any]] = []
    for vs_sec in iter_section_dicts(sections, ("vital_signs",)):
        sec_m = vs_sec.get("measurements") or []
        if sec_m:
            vitals.extend(sec_m)
        else:
            for panel in vs_sec.get("panels") or []:
                vitals.extend(panel.get("measurements") or [])
    if vitals:
        with open(os.path.join(output_dir, "vital_signs.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Vital Sign", "Code", "Value", "Unit", "Interpretation", "Date"])
            for v in vitals:
                vital_code = v.get("vital_sign") or {}
                name = vital_code.get("display_name", "")
                code = vital_code.get("code", "")
                val_dict = v.get("value") or {}
                val = val_dict.get("value", "") if isinstance(val_dict, dict) else val_dict
                unit = val_dict.get("unit", "") if isinstance(val_dict, dict) else ""
                interp = (v.get("interpretation") or {}).get("display_name", "")
                date = v.get("date", "")
                writer.writerow([name, code, val, unit, interp, date])

    # Results CSV
    results: List[Dict[str, Any]] = []
    for res_sec in iter_section_dicts(sections, ("results",)):
        sec_r = res_sec.get("results") or []
        if sec_r:
            results.extend(sec_r)
        else:
            for panel in res_sec.get("panels") or []:
                results.extend(panel.get("results") or [])
    if results:
        with open(os.path.join(output_dir, "lab_results.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Test Name", "LOINC Code", "Result Value", "Unit", "Interpretation", "Reference Range", "Date"])
            for r in results:
                test = r.get("test") or {}
                name = test.get("display_name", "")
                code = test.get("code", "")
                val_dict = r.get("value") or {}
                val = val_dict.get("value", "") if isinstance(val_dict, dict) else val_dict
                unit = val_dict.get("unit", "") if isinstance(val_dict, dict) else ""
                interp = (r.get("interpretation") or {}).get("display_name", "")
                ref_range = r.get("reference_range", "")
                date = r.get("date", "")
                writer.writerow([name, code, val, unit, interp, ref_range, date])


if __name__ == "__main__":
    sys.exit(main())
