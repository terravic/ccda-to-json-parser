# HL7 C-CDA to JSON Parser

A Python library, command-line tool, and AI skill that converts HL7 C-CDA (Consolidated Clinical Document Architecture) R1.1, R2.0, and R2.1 XML clinical documents into structured, standardized JSON, CSV tables, plain-text summaries, and standalone HTML5 visual dashboards.

Built exclusively on the Python 3.8+ standard library with zero mandatory external dependencies.

---

## Using This Skill: Practical Guide and Examples

### Overview for Non-Technical Users
When hospitals, outpatient clinics, and specialist practices share patient medical records, they commonly export files in the **HL7 C-CDA** XML format. Raw C-CDA XML files contain nested clinical schemas, numeric object identifiers, and medical terminology codes that are difficult to read directly without clinical informatics software.

This tool translates C-CDA XML medical records into four accessible formats:
1. **Interactive Web Dashboards (`.html`)**: Visual patient summaries and terminology matrices that open offline in any standard web browser.
2. **Spreadsheet Tables (`.csv`)**: Separate tables for medications, allergies, diagnoses, vital signs, and laboratory results that open in standard spreadsheet software.
3. **Plain-Text Summaries**: Concise patient overviews printed directly in a terminal window or chat response.
4. **Structured JSON (`.json`)**: Standardized machine-readable data for clinical databases and software pipelines.

---

### Real-World Examples

#### Scenario 1: Asking Questions Through an AI Assistant
When this skill (`SKILL.md`) is connected to an AI assistant, clinical coordinators, medical record reviewers, and care managers can inspect C-CDA XML files using plain-language requests:

- **Reviewing Active Prescriptions**:
  - *Request*: "List all medications this patient is currently taking, including the dose and how often each medication is taken."
  - *Result*: The skill parses `samples/sample_1_continuity_of_care_document.xml` and returns a structured table listing Metformin 500 mg (twice daily, oral), Lisinopril 10 mg (daily, oral), and Atorvastatin 20 mg (daily, oral) alongside the clinical condition each medication treats.
- **Checking Drug and Food Allergies Before an Appointment**:
  - *Request*: "Does this patient have any documented allergies, and how severe are the reactions?"
  - *Result*: The skill extracts documented intolerances from the Allergies section -- such as Penicillin G (moderate hives) and Peanut (severe anaphylaxis) -- along with onset dates and status codes.
- **Summarizing a Hospital Stay After Discharge**:
  - *Request*: "Summarize why this patient was hospitalized, what procedure was performed, and what follow-up steps are required."
  - *Result*: Using `samples/sample_2_discharge_summary.xml`, the skill extracts the admission diagnosis (acute appendicitis), surgical procedure (laparoscopic appendectomy), hospital course narrative, discharge medications, and post-operative care instructions.
- **Flagging Incomplete or Non-Standard Records**:
  - *Request*: "Check whether this incoming referral XML file is complete or missing required clinical fields."
  - *Result*: Using the parser and conformance validator on `samples/sample_4_non_conforming_ccda.xml`, the skill identifies missing header templates, invalid dates, and uncoded entries without failing to read the rest of the record.

---

#### Scenario 2: Opening an Interactive Patient Dashboard in a Web Browser
To review a patient's record visually without reading XML or JSON code, run the following command from the project root directory:

```bash
python3 parse.py samples/sample_1_continuity_of_care_document.xml --html-report docs/sample_1_patient_dashboard.html
```

- **What this command creates**: A standalone file at `docs/sample_1_patient_dashboard.html`.
- **How to open it**: Double-click `docs/sample_1_patient_dashboard.html` in your file manager or open it in any web browser. No internet connection or local server is required.
- **What it displays**:
  - Patient name, medical record identifier, date of birth, and document conformance status.
  - Charts comparing vital signs and laboratory results (such as Hemoglobin A1c and blood pressure) against reference intervals.
  - Interactive relationship maps linking diagnoses, prescribed medications, allergies, and procedures.
  - Organized tabs for Medications, Allergies, Problems, Vital Signs and Labs, and Procedures and Immunizations, with Light, Dark, and System display modes.

---

#### Scenario 3: Exporting Clinical Records to Spreadsheet Files (CSV)
To review or filter clinical entries in a spreadsheet application:

```bash
python3 parse.py samples/sample_1_continuity_of_care_document.xml --csv-export csv_exports/
```

- **What this command creates**: Five CSV files inside `csv_exports/`:
  - `csv_exports/medications.csv`: Medication names, RxNorm codes, dosages, routes, schedules, and indications.
  - `csv_exports/allergies.csv`: Allergen substances, reaction descriptions, severity levels, and statuses.
  - `csv_exports/problems.csv`: Diagnoses, SNOMED CT codes, ICD-10-CM codes, and onset dates.
  - `csv_exports/vital_signs.csv`: Blood pressure, heart rate, respiratory rate, temperature, oxygen saturation, height, weight, and BMI.
  - `csv_exports/lab_results.csv`: Laboratory test names, LOINC codes, numeric values, units, reference ranges, and interpretation flags.
- **How to open them**: Open any `.csv` file in your preferred desktop or web spreadsheet program.

---

#### Scenario 4: Printing a Quick Text Summary
To view a concise overview of a patient record directly in the terminal without creating output files:

```bash
python3 parse.py samples/sample_1_continuity_of_care_document.xml --summary
```

- **What this command displays**: Document title, effective date, patient name, date of birth, gender, entry counts per clinical domain, and the list of sections present in the file.

---

#### Scenario 5: Converting Single or Multiple Files to JSON
To convert one XML file or an entire folder of XML files into formatted JSON:

```bash
# Single file conversion
python3 parse.py samples/sample_1_continuity_of_care_document.xml -o output.json --pretty

# Batch folder conversion
python3 parse.py samples/ -o samples/converted_json/ --pretty
```

---

## Technical Capabilities

- **Clinical Section Coverage**:
  - **Header and Patient Demographics** (`src/ccda_parser/sections/header.py`): Document identifiers, LOINC document type, authors, legal custodian, encompassing encounter, patient MRNs/IDs, structured names, birth date, administrative gender, marital status, race, ethnicity, addresses, telecoms, languages, and guardians.
  - **Allergies and Intolerances** (`src/ccda_parser/sections/allergies.py`): Substance codes (RxNorm, UNII, SNOMED CT), allergy types, reaction manifestations, severity levels, criticality, clinical status, and effective dates.
  - **Medications** (`src/ccda_parser/sections/medications.py`): Active and historical prescriptions, discharge medications, RxNorm codes, numeric and formatted dosages (`PQ`, `IVL_PQ`), routes, periodic schedules (`PIVL_TS`), prescribers, indications, and patient instructions.
  - **Problems and Diagnoses** (`src/ccda_parser/sections/problems.py`): Problem lists and hospital discharge diagnoses with SNOMED CT primary concepts, ICD-10-CM translation crosswalks, clinical status, onset/resolution dates, and age at onset.
  - **Vital Signs** (`src/ccda_parser/sections/vital_signs.py`): Vital sign organizer panels and flattened measurements with LOINC codes, UCUM units, interpretations, and reference intervals.
  - **Diagnostic Results and Labs** (`src/ccda_parser/sections/results.py`): Laboratory panels and assay observations (`PQ`, `CD`, `ST`, `IVL_PQ`) with LOINC codes, reference ranges, and abnormal flags.
  - **Immunizations** (`src/ccda_parser/sections/immunizations.py`): CVX vaccine codes, administration dates, lot numbers, manufacturers, routes, and refusal indicators.
  - **Encounters and Procedures** (`src/ccda_parser/sections/encounters.py`, `src/ccda_parser/sections/procedures.py`): Clinical visits, CPT-4 / SNOMED CT / ICD-10-PCS procedures, performers, facility locations, target anatomical sites, and implanted devices.
  - **Social History, Care Plans, and Narrative Sections** (`src/ccda_parser/sections/social_history.py`, `src/ccda_parser/sections/generic_section.py`): Smoking/tobacco status, alcohol use, planned care activities, hospital course narratives, discharge instructions, and fallback extraction for custom unregistered sections.
- **XML Syntax and Terminology Normalization**:
  - Strips or resolves XML namespaces (`urn:hl7-org:v3`, `urn:hl7-org:sdtc`, `sdtc:`, `xsi:`, `voc:`).
  - Resolves `<originalText><reference value="#..."/></originalText>` pointers against section narrative `ID` attributes when coded elements omit `displayName`.
  - Preserves HL7 `nullFlavor` markers (`UNK`, `NA`, `NI`, `ASKU`, `NASK`, `MSK`, `OTH`) without raising exceptions.
  - Converts HL7 timestamps (`YYYYMMDDHHMMSS-ZZZZ`, `YYYYMMDD`) into ISO-8601 dates and timestamps.
  - Extracts narrative HTML `<table>` structures into header-keyed row dictionaries.

---

## Project Structure and File Tree

All paths below are relative to the project root directory (`.`):

```text
.
|-- .gitignore                                         # Git ignore rules for build, cache, and temporary outputs
|-- DESIGN.md                                          # Dashboard visual, layout, theme, and color specification
|-- LICENSE                                            # Apache License 2.0 text
|-- README.md                                          # Project documentation and user guide
|-- SKILL.md                                           # AI skill definition and integration reference
|-- dashboard.html                                     # Standalone workspace C-CDA mapping and telemetry dashboard
|-- parse.py                                           # Command-line entry script
|-- prd.md                                             # Product Requirements Document
|-- pyproject.toml                                     # Python package build metadata (PEP 621)
|-- requirements.txt                                   # Runtime and optional development dependencies
|-- setup.py                                           # Setuptools installation script
|-- docs/
|   |-- ccda_mapping_dashboard.html                    # Standalone C-CDA to JSON mapping matrix dashboard
|   `-- sample_1_patient_dashboard.html                # Standalone patient clinical dashboard for sample 1
|-- samples/
|   |-- sample_1_continuity_of_care_document.xml       # Synthetic outpatient Continuity of Care Document (CCD)
|   |-- sample_2_discharge_summary.xml                 # Synthetic inpatient hospital discharge summary
|   |-- sample_3_cardiology_referral_note.xml          # Synthetic specialist cardiology referral note
|   |-- sample_4_non_conforming_ccda.xml               # Synthetic non-conforming XML test document
|   `-- converted_json/
|       |-- sample_1_continuity_of_care_document.json  # Converted JSON output for sample 1
|       |-- sample_2_discharge_summary.json            # Converted JSON output for sample 2
|       |-- sample_3_cardiology_referral_note.json     # Converted JSON output for sample 3
|       `-- sample_4_non_conforming_ccda.json          # Converted JSON output for sample 4
|-- scripts/
|   |-- convert_all_samples.py                         # Batch converter for samples/ and HTML report generator
|   |-- generate_mapping_dashboard.py                  # Generator and optional SSE server for mapping dashboards
|   `-- validate_ccda.py                               # Structural conformance validator for C-CDA XML files
|-- src/
|   `-- ccda_parser/
|       |-- __init__.py                                # Public package exports (CCDAParser, parse_ccda, parse_ccda_file)
|       |-- __main__.py                                # Module execution entry point (python3 -m ccda_parser)
|       |-- cli.py                                     # CLI argument parser, summary formatter, and CSV/HTML exporters
|       |-- dashboard_spec.py                          # XPath-to-JSON mapping rules, OID registry, and 3D structures
|       |-- models.py                                  # Dataclass models for clinical concepts and sections
|       |-- parser.py                                  # Core C-CDA XML orchestration and document parser
|       |-- visualizer.py                              # Self-contained HTML5 clinical dashboard renderer
|       |-- sections/
|       |   |-- __init__.py                            # Section LOINC/template classifier and dispatch router
|       |   |-- allergies.py                           # Allergies and adverse reactions section parser
|       |   |-- encounters.py                          # Encounters and clinical visits section parser
|       |   |-- generic_section.py                     # Plan of care, clinical notes, and generic section parser
|       |   |-- header.py                              # US Realm header and patient demographics parser
|       |   |-- immunizations.py                       # Immunizations and vaccine history section parser
|       |   |-- medications.py                         # Medications and prescription section parser
|       |   |-- problems.py                            # Problems, conditions, and diagnoses section parser
|       |   |-- procedures.py                          # Surgical and diagnostic procedures section parser
|       |   |-- results.py                             # Laboratory panels and diagnostic results section parser
|       |   |-- social_history.py                      # Social history and smoking status section parser
|       |   `-- vital_signs.py                         # Vital signs organizer and measurement section parser
|       `-- utils/
|           |-- __init__.py                            # Utility package exports
|           |-- code_utils.py                          # OID registry, coded concept, and PQ/IVL value parsers
|           |-- date_utils.py                          # HL7 timestamp and frequency interval converters
|           |-- narrative_utils.py                     # Narrative text, HTML table, and ID reference resolvers
|           `-- xml_utils.py                           # XML namespace stripping and element lookup helpers
`-- tests/
    |-- __init__.py                                    # Test package marker
    |-- test_parser.py                                 # Unit tests for utilities, parser resilience, and DESIGN.md rules
    `-- test_samples.py                                # End-to-end verification tests across synthetic sample files
```

---

## Developer Quick Start

### 1. Python API Usage

```python
from ccda_parser import parse_ccda, parse_ccda_file

# Parse a C-CDA XML file from a relative path
data = parse_ccda_file("samples/sample_1_continuity_of_care_document.xml")

# Patient demographics
print(data["patient"]["name"]["full_name"])       # "Ms. Eleanor Marie Vance"
print(data["patient"]["birth_time"])              # "1975-08-22"
print(data["patient"]["gender"]["display_name"])  # "Female"

# Active medications
for med in data["sections"]["medications"]["entries"]:
    name = med["medication"]["display_name"]
    dose = med["dose"]["formatted"]
    status = med["status"]
    print(f"- {name} ({dose}) [{status}]")

# Laboratory results
for lab in data["sections"]["results"]["results"]:
    test = lab["test"]["display_name"]
    val = lab["value"]["value"]
    unit = lab["value"]["unit"]
    interp = lab.get("interpretation", {}).get("display_name", "Normal")
    print(f"- {test}: {val} {unit} ({interp})")
```

### 2. Command-Line Interface Reference

```bash
# Convert a single C-CDA XML file to standard output
python3 parse.py samples/sample_1_continuity_of_care_document.xml

# Save pretty-printed JSON to a relative file path
python3 parse.py samples/sample_1_continuity_of_care_document.xml -o output.json --pretty

# Batch convert a directory of XML files
python3 parse.py samples/ -o samples/converted_json/ --pretty

# Print a clinical summary to standard output
python3 parse.py samples/sample_1_continuity_of_care_document.xml --summary

# Filter output to specific clinical sections
python3 parse.py samples/sample_1_continuity_of_care_document.xml --sections allergies,medications,problems -o filtered.json

# Export structured clinical tables to CSV files
python3 parse.py samples/sample_1_continuity_of_care_document.xml --csv-export csv_out/

# Generate a standalone HTML5 patient clinical dashboard
python3 parse.py samples/sample_1_continuity_of_care_document.xml --html-report docs/sample_1_patient_dashboard.html

# Generate the standalone C-CDA to JSON Mapping Matrix dashboard
python3 parse.py --mapping-dashboard docs/ccda_mapping_dashboard.html
python3 scripts/generate_mapping_dashboard.py dashboard.html

# Serve the dashboard locally with live Server-Sent Events (SSE) file watching
python3 scripts/generate_mapping_dashboard.py dashboard.html --serve --port 8765
```

---

## Interactive HTML5 Dashboards

Generated dashboards (`dashboard.html`, `docs/ccda_mapping_dashboard.html`, and `docs/sample_1_patient_dashboard.html`) implement the architecture defined in `DESIGN.md`:

1. **Workspace Telemetry and Mapping Matrix (`dashboard.html`, `docs/ccda_mapping_dashboard.html`)**:
   - **Document Switcher and Local File Loader**: Inspect any bundled sample document or load a local `.xml`, `.ccda`, `.cda`, or `.json` file directly in the browser.
   - **Quantitative Biomarker and Cohort Plots**: Compare patient vital signs and laboratory values against upper reference limits, or switch to multi-document cohort comparison.
   - **Terminology Concentration Matrix**: Inspect resolved code counts across 8 clinical sections and 7 standard vocabularies (LOINC, SNOMED CT, RxNorm, ICD-10-CM, CVX, CPT-4, UCUM).
   - **Interactive Relationship Node Map and 3D Structural Diagram**: Pan and zoom across patient-to-entity clinical graphs and rotate 3D pharmacotherapy and C-CDA schema structures.
   - **Side-by-Side XML-to-JSON Inspector**: Compare raw C-CDA XML against normalized JSON with XPath field rules and live keyword filtering.
   - **Theme Selector**: Switch between `Light`, `Dark`, and `System` appearance modes.

2. **Patient Clinical Report (`--html-report`)**:
   - Produces the same self-contained HTML5 analytical workspace focused on a target patient C-CDA file (`docs/sample_1_patient_dashboard.html`).

---

## JSON Output Schema

```json
{
  "document_meta": {
    "title": "Continuity of Care Document (CCD)",
    "document_type": {
      "code": "34133-9",
      "code_system_name": "LOINC",
      "display_name": "Summarization of Episode Note"
    },
    "effective_time": "2023-05-14T14:30:00-05:00",
    "confidentiality": {"code": "N", "display_name": "Normal"},
    "authors": [],
    "custodian": {}
  },
  "patient": {
    "name": {
      "full_name": "Ms. Eleanor Marie Vance",
      "first_name": "Eleanor",
      "last_name": "Vance"
    },
    "birth_time": "1975-08-22",
    "gender": {"code": "F", "display_name": "Female"},
    "race": {"code": "2106-3", "display_name": "White"},
    "ethnicity": {"code": "2186-5", "display_name": "Not Hispanic or Latino"},
    "addresses": [],
    "telecoms": []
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
      "narrative": "...",
      "tables": [],
      "entries": []
    },
    "medications": {
      "title": "Medications",
      "narrative": "...",
      "tables": [],
      "entries": []
    },
    "problems": {
      "title": "Problems & Health Conditions",
      "entries": []
    },
    "vital_signs": {
      "title": "Vital Signs",
      "panels": [],
      "measurements": []
    },
    "results": {
      "title": "Diagnostic Results & Laboratory Data",
      "panels": [],
      "results": []
    }
  }
}
```

---

## Testing and Validation

Run the test suite and conformance checks from the project root directory:

```bash
# Run unit tests, sample cohort tests, and dashboard specification tests
python3 -m unittest discover -s tests -p "test_*.py" -v

# Convert all sample XML files and regenerate sample HTML output
python3 scripts/convert_all_samples.py

# Validate structural conformance of a C-CDA XML document
python3 scripts/validate_ccda.py samples/sample_1_continuity_of_care_document.xml
```

---

## Synthetic Sample Files

The `samples/` directory contains four synthetic C-CDA XML files:

1. `samples/sample_1_continuity_of_care_document.xml`: Outpatient Continuity of Care Document (CCD) for Eleanor Vance with Type 2 Diabetes, Hypertension, Hyperlipidemia, active medications, allergies (Penicillin G, Peanut), laboratory results (HbA1c 6.8%, Lipid panel), vital signs, immunizations, and care plan.
2. `samples/sample_2_discharge_summary.xml`: Inpatient hospital discharge summary for Marcus Thorne following laparoscopic appendectomy, including hospital course narrative, discharge medications, post-operative instructions, and sulfonamide allergy.
3. `samples/sample_3_cardiology_referral_note.xml`: Specialist cardiology referral note for Sophia Rodriguez presenting with palpitations and systolic murmur, including physical exam findings, vital signs, outpatient consultation billing codes, and diagnostic orders (Holter ECG, Echocardiogram).
4. `samples/sample_4_non_conforming_ccda.xml`: Non-conforming test document containing intentional schema deviations (missing US Realm header `templateId`, invalid timestamps, unstructured patient name, non-numeric dosages, unresolved narrative references, and unregistered sections) used to verify conformance reporting and parser resilience.

---

## License

Licensed under the **Apache License 2.0**. See `LICENSE` for full terms.
