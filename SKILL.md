---
name: ccda-to-json-parser
description: Accepts HL7 C-CDA (Consolidated Clinical Document Architecture) XML files, parses header metadata and clinical sections (Allergies, Medications, Problems, Vitals, Labs, Encounters, Procedures, Immunizations, Social History, Plan of Care), resolves XML syntax variations (namespaces, null flavors, narrative references), and outputs structured, standardized JSON.
author: clinical-data-engineering
version: 1.0.0
tags:
  - healthcare
  - ccda
  - hl7
  - clinical-data
  - json-converter
  - ehr
  - emr
---

# C-CDA to JSON Parser Skill

This skill provides automated parsing and transformation of **HL7 C-CDA (Consolidated Clinical Document Architecture) R1.1 / R2.0 / R2.1 XML documents** into structured, standardized **JSON**.

It processes common clinical document templates -- including **Continuity of Care Documents (CCD)**, **Discharge Summaries**, **Consultation and Referral Notes**, **Care Plans**, **Progress Notes**, and **History and Physical (H&P) Notes** -- while resolving XML namespaces, null flavors, narrative text references, and coded clinical terminology (LOINC, SNOMED CT, RxNorm, ICD-10-CM, CPT-4, CVX, UCUM).

---

## When to Use This Skill

Use this skill to:
1. **Ingest and convert clinical XML files** (`.xml`, `.ccda`, `.cda`) into structured JSON for automated summarization, Electronic Health Record (EHR) analytics, FHIR pipeline ingestion, or database storage.
2. **Extract structured clinical domains**:
   - **Patient Demographics** (Names, Date of Birth, Administrative Gender, Race, Ethnicity, Addresses, Telecoms, Guardians, MRN/IDs)
   - **Allergies and Intolerances** (Substance, Reaction manifestations, Severity, Clinical Status, Onset)
   - **Medications** (Medication names, RxNorm codes, Dosage, Route, Timing/Frequency intervals, Status, Indications, Instructions)
   - **Problems and Conditions** (Problem description, SNOMED CT / ICD-10-CM codes, Status, Onset date, Age at onset)
   - **Vital Signs** (Systolic/Diastolic Blood Pressure, Heart Rate, Respiratory Rate, Body Temperature, SpO2, Height, Weight, BMI)
   - **Diagnostic Results and Labs** (Lab Panels, Test Names, LOINC codes, Result values and units, Reference ranges, Interpretations)
   - **Immunizations** (Vaccines, CVX codes, Administration date, Lot numbers, Refusal reasons)
   - **Encounters and Visits** (Encounter types, Dates, Providers, Locations, Encounter diagnoses)
   - **Procedures** (Surgical and diagnostic procedures, CPT-4 / SNOMED CT codes, Dates, Performers, Target sites)
   - **Social History** (Smoking status, Tobacco use, Alcohol intake, Social determinants)
   - **Plan of Care, Hospital Course, Assessment and Plan, and Discharge Instructions**
3. **Normalize HL7 timestamp formats** (`YYYYMMDDHHMMSS-ZZZZ`, `YYYYMMDD`) into standard ISO-8601 strings.
4. **Generate clinical text summaries, CSV exports, or standalone HTML5 dashboards** from C-CDA XML files.

---

## Quick Execution Guide

### Option 1: Python CLI Command
Run the bundled CLI entry point from the project root directory:

```bash
# Convert a single file to formatted JSON
python3 parse.py samples/sample_1_continuity_of_care_document.xml -o output.json --pretty

# Batch convert a directory of XML files
python3 parse.py samples/ -o json_output/ --pretty

# Output clinical summary to standard output
python3 parse.py samples/sample_1_continuity_of_care_document.xml --summary

# Extract specific sections only
python3 parse.py samples/sample_1_continuity_of_care_document.xml --sections allergies,medications,problems -o filtered.json

# Export clinical tables to CSV files
python3 parse.py samples/sample_1_continuity_of_care_document.xml --csv-export csv_tables/

# Generate a standalone HTML5 patient dashboard
python3 parse.py samples/sample_1_continuity_of_care_document.xml --html-report docs/sample_1_patient_dashboard.html

# Generate the C-CDA to JSON Mapping Matrix HTML5 dashboard
python3 parse.py --mapping-dashboard docs/ccda_mapping_dashboard.html
```

### Option 2: Python Library API
Import and invoke the parser directly in Python modules:

```python
from ccda_parser import parse_ccda, parse_ccda_file

# Parse from a relative file path
clinical_data = parse_ccda_file("samples/sample_1_continuity_of_care_document.xml")

# Or parse raw XML string content
with open("samples/sample_1_continuity_of_care_document.xml", "r", encoding="utf-8") as handle:
    xml_content = handle.read()
clinical_data = parse_ccda(xml_content)

# Access patient demographics
print(clinical_data["patient"]["name"]["full_name"])
print(clinical_data["patient"]["birth_time"])

# Access structured sections
for med in clinical_data["sections"]["medications"]["entries"]:
    print(f"Medication: {med['medication']['display_name']} - Dose: {med['dose']['formatted']}")

# Access clinical summary counts
print(clinical_data["summary"]["counts"])
```

---

## JSON Output Structure Specification

The output JSON follows a consistent hierarchical schema:

```json
{
  "document_meta": {
    "document_id": {
      "root": "2.16.840.1.113883.19.5",
      "extension": "CCD-2023-009182"
    },
    "document_type": {
      "code": "34133-9",
      "code_system": "2.16.840.1.113883.6.1",
      "code_system_name": "LOINC",
      "display_name": "Summarization of Episode Note"
    },
    "title": "Continuity of Care Document (CCD)",
    "effective_time": "2023-05-14T14:30:00-05:00",
    "confidentiality": {
      "code": "N",
      "code_system": "2.16.840.1.113883.5.25",
      "display_name": "Normal"
    },
    "language": "en-US",
    "template_ids": [
      "2.16.840.1.113883.10.20.22.1.1:2015-08-01",
      "2.16.840.1.113883.10.20.22.1.2:2015-08-01"
    ],
    "authors": [
      {
        "time": "2023-05-14T14:30:00-05:00",
        "person": {
          "full_name": "Dr. Robert Sterling MD",
          "first_name": "Robert",
          "last_name": "Sterling"
        },
        "organization": {
          "name": "Metropolitan Health Outpatient Clinic"
        }
      }
    ],
    "custodian": {
      "name": "Metropolitan Health System"
    }
  },
  "patient": {
    "ids": [
      {
        "root": "2.16.840.1.113883.19.5",
        "extension": "MRN-8849201",
        "assigningAuthorityName": "Metropolitan Health System"
      }
    ],
    "name": {
      "full_name": "Ms. Eleanor Marie Vance",
      "first_name": "Eleanor",
      "middle_names": ["Marie"],
      "last_name": "Vance",
      "prefixes": ["Ms."]
    },
    "gender": {
      "code": "F",
      "code_system": "2.16.840.1.113883.5.1",
      "display_name": "Female"
    },
    "birth_time": "1975-08-22",
    "marital_status": {
      "code": "M",
      "display_name": "Married"
    },
    "race": {
      "code": "2106-3",
      "display_name": "White"
    },
    "ethnicity": {
      "code": "2186-5",
      "display_name": "Not Hispanic or Latino"
    },
    "addresses": [
      {
        "street_address_lines": ["742 Evergreen Terrace"],
        "city": "Springfield",
        "state": "IL",
        "postal_code": "62704",
        "country": "US",
        "formatted": "742 Evergreen Terrace, Springfield, IL 62704, US"
      }
    ],
    "telecoms": [
      {"system": "tel", "value": "+1-555-733-4001", "use": "HP"},
      {"system": "mailto", "value": "eleanor.vance@example.org", "use": "HP"}
    ]
  },
  "summary": {
    "patient_name": "Ms. Eleanor Marie Vance",
    "date_of_birth": "1975-08-22",
    "gender": "Female",
    "counts": {
      "allergies": 2,
      "medications": 3,
      "problems": 2,
      "immunizations": 1,
      "vital_signs": 3,
      "lab_results": 1,
      "encounters": 0,
      "procedures": 0
    },
    "available_sections": [
      "allergies",
      "medications",
      "problems",
      "vital_signs",
      "results",
      "immunizations",
      "social_history",
      "plan_of_care"
    ]
  },
  "sections": {
    "allergies": {
      "title": "Allergies, Adverse Reactions & Alerts",
      "code": {"code": "48765-2", "code_system_name": "LOINC", "display_name": "Allergies and adverse reactions Document"},
      "narrative": "...",
      "tables": [],
      "entries": [
        {
          "substance": {
            "code": "70618",
            "code_system": "2.16.840.1.113883.6.88",
            "code_system_name": "RxNorm",
            "display_name": "Penicillin G"
          },
          "allergy_type": {"code": "419199007", "display_name": "Allergy to substance"},
          "status": "active",
          "effective_time": {"low": "2010-06-15"},
          "reactions": [
            {
              "reaction": {"code": "247472004", "display_name": "Hives"},
              "severity": {"code": "6736007", "display_name": "Moderate"}
            }
          ]
        }
      ]
    },
    "medications": {
      "title": "Medications",
      "entries": [
        {
          "medication": {
            "code": "860975",
            "code_system_name": "RxNorm",
            "display_name": "Metformin hydrochloride 500 MG Oral Tablet"
          },
          "status": "active",
          "dose": {"value": 500.0, "unit": "mg", "formatted": "500 mg"},
          "route": {"code": "C38288", "display_name": "Oral"},
          "schedule": {"period": {"value": "12", "unit": "h", "human_readable": "Twice daily (q12h)"}},
          "date_range": {"low": "2020-01-15"},
          "indication": {"code": "44054006", "display_name": "Type 2 Diabetes Mellitus"}
        }
      ]
    },
    "problems": {
      "title": "Problems & Health Conditions",
      "entries": [
        {
          "problem": {
            "code": "44054006",
            "code_system_name": "SNOMED CT",
            "display_name": "Type 2 Diabetes Mellitus",
            "translations": [
              {"code": "E11.9", "code_system_name": "ICD-10-CM", "display_name": "Type 2 diabetes mellitus without complications"}
            ]
          },
          "status": "active",
          "effective_time": {"low": "2020-01-15"}
        }
      ]
    },
    "vital_signs": {
      "title": "Vital Signs",
      "panels": [
        {
          "panel_name": "Vital signs",
          "date": "2023-05-14T14:00:00-05:00",
          "measurements": [
            {
              "vital_sign": {"code": "8480-6", "display_name": "Systolic blood pressure"},
              "value": {"type": "PQ", "value": 128.0, "unit": "mm[Hg]"}
            },
            {
              "vital_sign": {"code": "8462-4", "display_name": "Diastolic blood pressure"},
              "value": {"type": "PQ", "value": 82.0, "unit": "mm[Hg]"}
            }
          ]
        }
      ]
    },
    "results": {
      "title": "Diagnostic Results & Laboratory Data",
      "results": [
        {
          "test": {"code": "4548-4", "display_name": "Hemoglobin A1c"},
          "value": {"type": "PQ", "value": 6.8, "unit": "%"},
          "interpretation": {"code": "H", "display_name": "High"},
          "reference_range": {"type": "IVL_PQ", "low": {"value": 4.0, "unit": "%"}, "high": {"value": 5.6, "unit": "%"}}
        }
      ]
    }
  }
}
```

---

## XML Syntax Variation Handling

1. **Namespaces**: Strips or resolves default (`urn:hl7-org:v3`), extension (`urn:hl7-org:sdtc`), and prefix variations (`sdtc:`, `xsi:`, `voc:`, `v3:`).
2. **Missing Coded Display Names**: When a code's `displayName` attribute is omitted in the XML entry, the parser:
   - Resolves `<originalText><reference value="#refId"/></originalText>` pointers against the section's narrative content and `ID` attributes.
   - Falls back to internal OID and code lookup tables for standard clinical vocabularies.
3. **Null Flavors**: Preserves HL7 `nullFlavor` attributes (`UNK`, `NA`, `NI`, `ASKU`, `NASK`, `MSK`, `OTH`) without raising runtime exceptions.
4. **Data Types**: Parses physical quantities (`PQ`), coded descriptors (`CD`, `CE`, `CV`, `CS`), strings (`ST`), booleans (`BL`), intervals (`IVL_TS`, `IVL_PQ`), and periodic frequencies (`PIVL_TS`).
5. **Unregistered Sections**: Captures unrecognized sections in the C-CDA body via the `generic_section` parser, extracting narrative text, HTML tables, and embedded clinical statements.

---

## Bundled Sample Files

The repository includes 4 synthetic C-CDA XML files under `samples/` for testing standard parsing and error resilience:

1. `samples/sample_1_continuity_of_care_document.xml`: Outpatient Continuity of Care Document (CCD) for a patient with Type 2 Diabetes, Hypertension, Hyperlipidemia, active medications, allergies, laboratory results (HbA1c, Lipid panel), vital signs, immunizations, and care plan.
2. `samples/sample_2_discharge_summary.xml`: Inpatient hospital discharge summary following laparoscopic appendectomy, including hospital course narrative, admission and discharge diagnoses, discharge medications, post-operative instructions, and allergies.
3. `samples/sample_3_cardiology_referral_note.xml`: Specialist cardiology referral note with reason for referral, cardiovascular physical exam, vital signs, outpatient consultation billing encounter, and diagnostic orders (Holter monitor, Echocardiogram).
4. `samples/sample_4_non_conforming_ccda.xml`: Non-conforming test document containing schema deviations (missing US Realm header `templateId`, invalid timestamps, unstructured patient name, non-numeric dosages, unresolved narrative references, and custom unregistered sections) used to verify conformance checks and parser resilience.

---

## Interactive HTML5 Dashboards

This skill generates standalone HTML5 dashboards aligned with `DESIGN.md`:

### Runtime Architecture
- **Self-Contained Execution**: Dashboards embed all CSS custom properties, SVG vector graphics, JavaScript logic, and parsed clinical datasets in a single HTML file with no external stylesheet or script dependencies.
- **Theme Modes**: Segmented `Light`, `Dark`, and `System` theme selector with `prefers-color-scheme` synchronization and `localStorage` state persistence.
- **Incremental Updates**: Supports local XML/JSON file loading in the browser and optional live Server-Sent Events (SSE) streaming via `scripts/generate_mapping_dashboard.py --serve`.

### Dashboard Outputs

#### 1. C-CDA to JSON Mapping Matrix Dashboard (`dashboard.html` and `docs/ccda_mapping_dashboard.html`)
An interactive mapping and clinical telemetry workspace providing:
- **Clinical Section Specifications**: XPath-to-JSON rules across Header/Demographics, Allergies, Medications, Problems, Vital Signs, Diagnostic Results, Immunizations, Encounters, Procedures, Social History, Plan of Care, and Generic Sections.
- **Side-by-Side XML and JSON Code Panes**: Synchronized comparison between source HL7 C-CDA XML and normalized JSON output.
- **Quantitative and Spatial Views**: Quantitative biomarker threshold plot, Section-by-Terminology concentration heatmap, interactive SVG relationship node map, and 3D molecular and schema topology diagram.
- **Search and Terminology Matrix**: Live keyword filtering across XPath rules, JSON keys, LOINC codes, and the 7-system OID terminology registry.

```bash
python3 scripts/generate_mapping_dashboard.py dashboard.html
python3 parse.py --mapping-dashboard docs/ccda_mapping_dashboard.html
```

#### 2. Patient Clinical Dashboard (`parse.py --html-report`)
Transforms a parsed patient XML document into a standalone HTML5 clinical report containing telemetry counters, conformance validation checks, provenance citations, quantitative biomarker charts, relationship node maps, clinical domain tables, and dual XML/JSON inspection panes:

```bash
python3 parse.py samples/sample_1_continuity_of_care_document.xml --html-report docs/sample_1_patient_dashboard.html
```

---

## Verification and Testing

Run the verification suite from the project root directory:

```bash
# Run unit and integration tests
python3 -m unittest discover -s tests -p "test_*.py" -v

# Batch convert all sample XML files and generate sample HTML report
python3 scripts/convert_all_samples.py

# Validate C-CDA XML structural conformance
python3 scripts/validate_ccda.py samples/sample_1_continuity_of_care_document.xml

# Generate standalone Mapping Matrix dashboards
python3 scripts/generate_mapping_dashboard.py dashboard.html
python3 scripts/generate_mapping_dashboard.py docs/ccda_mapping_dashboard.html
```
