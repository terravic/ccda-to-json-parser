"""
Command-line interface (CLI) for C-CDA to JSON Converter.
"""

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# Support standalone execution (`python3 src/ccda_parser/cli.py`)
if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ccda_parser.parser import (
    MEDICATION_SECTION_KEYS,
    PROBLEM_SECTION_KEYS,
    collect_panel_items,
    collect_section_items,
    parse_ccda,
    parse_ccda_file,
)
from ccda_parser.utils.xml_utils import CCDA_FILE_EXTENSIONS, decode_xml_bytes, safe_relpath
from ccda_parser.visualizer import generate_patient_dashboard_html, generate_workspace_dashboard_html


def _resolve_batch_html_path(html_report_arg: str, base_name: str, total_files: int) -> str:
    target = os.path.abspath(html_report_arg)
    is_html_file = target.lower().endswith((".html", ".htm"))
    if is_html_file and total_files == 1:
        return target
    report_dir = os.path.dirname(target) if is_html_file else target
    return os.path.join(report_dir, f"{base_name}_dashboard.html")


def _build_arg_parser() -> argparse.ArgumentParser:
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
    return parser


def _parse_input_file(
    xml_path: str,
    parse_kwargs: Dict[str, Any],
    *,
    capture_raw_xml: bool,
) -> Tuple[Dict[str, Any], Optional[str]]:
    if not capture_raw_xml:
        return parse_ccda_file(xml_path, **parse_kwargs), None
    with open(xml_path, "rb") as xf:
        raw_bytes = xf.read()
    data = parse_ccda(raw_bytes, **parse_kwargs)
    return data, decode_xml_bytes(raw_bytes)


def _write_html_report(
    data: Dict[str, Any],
    raw_xml: Optional[str],
    source_path: str,
    report_path: str,
) -> None:
    report_html = generate_patient_dashboard_html(
        data,
        raw_input=raw_xml,
        input_filename=os.path.basename(source_path),
    )
    out_dir = os.path.dirname(os.path.abspath(report_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_html)


def _process_directory(
    input_dir: str,
    args: argparse.Namespace,
    parse_kwargs: Dict[str, Any],
    indent: Optional[int],
) -> int:
    xml_files = sorted(
        full_path
        for f in os.listdir(input_dir)
        if f.lower().endswith(CCDA_FILE_EXTENSIONS)
        and os.path.isfile(full_path := os.path.join(input_dir, f))
    )
    if not xml_files:
        print(f"No XML files found in directory: {input_dir}", file=sys.stderr)
        return 1

    out_dir = args.output or "./parsed_json_output"
    os.makedirs(out_dir, exist_ok=True)

    failed = 0
    for xml_file in xml_files:
        try:
            data, raw_xml = _parse_input_file(
                xml_file,
                parse_kwargs,
                capture_raw_xml=bool(args.html_report),
            )
            base_name = os.path.splitext(os.path.basename(xml_file))[0]
            out_file = os.path.join(out_dir, f"{base_name}.json")
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
            print(f"[OK] Converted: {xml_file} -> {out_file}")

            if args.html_report:
                report_file = _resolve_batch_html_path(args.html_report, base_name, len(xml_files))
                _write_html_report(data, raw_xml, xml_file, report_file)
                print(f"[OK] Visual Report: {report_file}")
        except Exception as e:
            failed += 1
            print(f"[ERROR] Failed to convert {xml_file}: {e}", file=sys.stderr)

    succeeded = len(xml_files) - failed
    print(f"\nProcessed {succeeded}/{len(xml_files)} files into {out_dir}")
    return 1 if failed else 0


def _process_single_file(
    input_path: str,
    args: argparse.Namespace,
    parse_kwargs: Dict[str, Any],
    indent: Optional[int],
) -> int:
    try:
        data, raw_xml = _parse_input_file(
            input_path,
            parse_kwargs,
            capture_raw_xml=bool(args.html_report),
        )

        if args.summary:
            print_summary(data)

        if args.csv_export:
            export_to_csv(data, args.csv_export)
            print(f"[OK] Exported CSV tables to {args.csv_export}")

        if args.html_report:
            _write_html_report(data, raw_xml, input_path, args.html_report)
            print(f"[OK] Visual Dashboard saved to {args.html_report}")

        if args.output:
            os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
            print(f"[OK] JSON saved to {args.output}")
        elif not args.summary and not args.html_report and not args.csv_export:
            print(json.dumps(data, indent=indent, ensure_ascii=False, default=str))

        return 0
    except Exception as e:
        print(f"Error parsing C-CDA document: {e}", file=sys.stderr)
        return 1


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_arg_parser()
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

    if args.mapping_dashboard:
        try:
            out_dash = os.path.abspath(args.mapping_dashboard)
            out_dir = os.path.dirname(out_dash)
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            html_out = generate_workspace_dashboard_html()
            with open(out_dash, "w", encoding="utf-8") as f:
                f.write(html_out)
            print(f"[OK] C-CDA to JSON Mapping Matrix Dashboard generated at: {safe_relpath(out_dash, os.getcwd())}")
        except OSError as e:
            print(f"Error writing mapping dashboard: {e}", file=sys.stderr)
            return 1
        if not input_path:
            return 0

    if not input_path:
        parser.print_help()
        return 1

    if os.path.isdir(input_path):
        return _process_directory(input_path, args, parse_kwargs, indent)
    if os.path.isfile(input_path):
        return _process_single_file(input_path, args, parse_kwargs, indent)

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


def _write_csv(path: str, headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def _coded_label(val: Any) -> str:
    if isinstance(val, dict):
        if val.get("display_name"):
            return str(val["display_name"])
        if val.get("code"):
            return str(val["code"])
        if val.get("value") is not None:
            return str(val["value"])
        if val.get("null_flavor"):
            return str(val["null_flavor"])
        return ""
    return str(val) if val is not None else ""


def _format_date_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        for key in ("low", "center", "high"):
            bound = val.get(key)
            if isinstance(bound, str) and bound:
                return bound
        if val.get("null_flavor"):
            return str(val["null_flavor"])
        return ""
    return str(val)


def _format_reference_range_cell(ref_range: Any) -> str:
    if ref_range is None:
        return ""
    if isinstance(ref_range, dict):
        low_d = ref_range.get("low")
        high_d = ref_range.get("high")
        low_v = low_d.get("value") if isinstance(low_d, dict) else low_d
        high_v = high_d.get("value") if isinstance(high_d, dict) else high_d
        unit = (
            (low_d.get("unit") if isinstance(low_d, dict) else None)
            or (high_d.get("unit") if isinstance(high_d, dict) else None)
            or ref_range.get("unit")
            or ""
        )
        if low_v is not None and high_v is not None:
            return f"{low_v} - {high_v} {unit}".strip()
        if low_v is not None:
            return f">= {low_v} {unit}".strip()
        if high_v is not None:
            return f"<= {high_v} {unit}".strip()
        if ref_range.get("formatted"):
            return str(ref_range["formatted"])
        if ref_range.get("value") is not None:
            return f"{ref_range['value']} {unit}".strip()
        return _coded_label(ref_range)
    return str(ref_range)


def _extract_value_and_unit(val_obj: Any) -> Tuple[Any, str]:
    if isinstance(val_obj, dict):
        if "value" in val_obj and val_obj["value"] is not None:
            return val_obj["value"], str(val_obj.get("unit") or "")
        return _coded_label(val_obj), str(val_obj.get("unit") or "")
    return (val_obj if val_obj is not None else ""), ""


def _format_allergy_row(entry: Dict[str, Any]) -> List[Any]:
    sub = entry.get("substance") or {}
    sev_str = _coded_label(entry.get("severity"))
    rx_list: List[str] = []
    rx_sevs: List[str] = []
    for rx in entry.get("reactions") or []:
        rx_name = _coded_label(rx.get("reaction"))
        if rx_name:
            rx_list.append(rx_name)
        r_sev_str = _coded_label(rx.get("severity"))
        if r_sev_str and r_sev_str not in rx_sevs:
            rx_sevs.append(r_sev_str)
    if not sev_str and rx_sevs:
        sev_str = "; ".join(rx_sevs)
    return [
        sub.get("display_name") or sub.get("original_text", ""),
        sub.get("code", ""),
        sub.get("code_system_name", ""),
        entry.get("status", ""),
        sev_str,
        "; ".join(rx_list),
    ]


def _format_medication_row(entry: Dict[str, Any]) -> List[Any]:
    med = entry.get("medication") or {}
    dr = entry.get("date_range")
    sched = entry.get("schedule")
    period = sched.get("period") if isinstance(sched, dict) else None
    sched_str = period.get("human_readable", "") if isinstance(period, dict) else (sched if isinstance(sched, str) else "")
    return [
        med.get("display_name") or med.get("original_text", ""),
        med.get("code", ""),
        med.get("code_system_name", ""),
        entry.get("status", ""),
        (entry.get("dose") or {}).get("formatted", ""),
        _coded_label(entry.get("route")),
        sched_str,
        _format_date_cell(dr.get("low")) if isinstance(dr, dict) else "",
        _format_date_cell(dr.get("high")) if isinstance(dr, dict) else "",
    ]


def _format_problem_row(entry: Dict[str, Any]) -> List[Any]:
    prob = entry.get("problem") or {}
    eff_time = entry.get("effective_time")
    age = entry.get("age_at_onset")
    if isinstance(age, dict):
        age_str = age.get("formatted") or (str(age["value"]) if age.get("value") is not None else "")
    else:
        age_str = str(age) if age is not None else ""
    return [
        prob.get("display_name") or prob.get("original_text", ""),
        prob.get("code", ""),
        prob.get("code_system_name", ""),
        entry.get("status", ""),
        _format_date_cell(eff_time),
        age_str,
    ]


def _format_vital_row(entry: Dict[str, Any]) -> List[Any]:
    vital_code = entry.get("vital_sign") or {}
    val, unit = _extract_value_and_unit(entry.get("value"))
    return [
        vital_code.get("display_name", ""),
        vital_code.get("code", ""),
        val,
        unit,
        _coded_label(entry.get("interpretation")),
        _format_date_cell(entry.get("date")),
    ]


def _format_result_row(entry: Dict[str, Any]) -> List[Any]:
    test = entry.get("test") or {}
    val, unit = _extract_value_and_unit(entry.get("value"))
    return [
        test.get("display_name", ""),
        test.get("code", ""),
        val,
        unit,
        _coded_label(entry.get("interpretation")),
        _format_reference_range_cell(entry.get("reference_range")),
        _format_date_cell(entry.get("date")),
    ]


def export_to_csv(data: Dict[str, Any], output_dir: str) -> None:
    """Export clinical entries from sections into CSV files (supporting duplicate canonical sections)."""
    os.makedirs(output_dir, exist_ok=True)
    sections = data.get("sections", {})

    csv_specs = (
        (
            "allergies.csv",
            ["Substance", "Code", "CodeSystem", "Status", "Severity", "Reactions"],
            collect_section_items(sections, ("allergies",), "entries"),
            _format_allergy_row,
        ),
        (
            "medications.csv",
            ["Medication", "Code", "CodeSystem", "Status", "Dose", "Route", "Schedule", "Start Date", "End Date"],
            collect_section_items(sections, MEDICATION_SECTION_KEYS, "entries"),
            _format_medication_row,
        ),
        (
            "problems.csv",
            ["Condition/Problem", "Code", "CodeSystem", "Status", "Onset Date", "Age At Onset"],
            collect_section_items(sections, PROBLEM_SECTION_KEYS, "entries"),
            _format_problem_row,
        ),
        (
            "vital_signs.csv",
            ["Vital Sign", "Code", "Value", "Unit", "Interpretation", "Date"],
            collect_panel_items(sections, ("vital_signs",), "measurements"),
            _format_vital_row,
        ),
        (
            "lab_results.csv",
            ["Test Name", "LOINC Code", "Result Value", "Unit", "Interpretation", "Reference Range", "Date"],
            collect_panel_items(sections, ("results",), "results"),
            _format_result_row,
        ),
    )
    for filename, headers, entries, formatter in csv_specs:
        if entries:
            _write_csv(
                os.path.join(output_dir, filename),
                headers,
                (formatter(entry) for entry in entries),
            )


if __name__ == "__main__":
    sys.exit(main())
