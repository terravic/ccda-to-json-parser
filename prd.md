# Product Requirements Document: HL7 C-CDA to JSON Parser

## 1. Document Metadata

| Field | Value |
|---|---|
| **Product Name** | HL7 C-CDA to JSON Parser (`ccda-to-json-parser`) |
| **Version** | `1.0.0` |
| **License** | Apache License 2.0 (`LICENSE`) |
| **Runtime** | Python 3.8+ Standard Library (zero mandatory external dependencies) |
| **Related Specifications** | `DESIGN.md` (Dashboard Design Specification), `SKILL.md` (AI Skill Integration Manual) |

---

## 2. Problem Statement and Product Scope

Healthcare organizations exchange patient clinical summaries using HL7 Consolidated Clinical Document Architecture (C-CDA) R1.1, R2.0, and R2.1 XML documents. Raw C-CDA XML payloads rely on deeply nested HL7 Reference Information Model (RIM) acts, Object Identifier (OID) code systems, narrative cross-references (`<originalText><reference value="#..."/></originalText>`), HL7 timestamp strings (`YYYYMMDDHHMMSS-ZZZZ`), and `nullFlavor` exception markers that complicate downstream analytics, Electronic Health Record (EHR) ingestion, clinical review, and automated summarization.

This project provides a deterministic, dependency-free Python library, command-line tool, AI skill specification, conformance validator, and standalone HTML5 clinical visualization dashboard that transforms C-CDA XML documents into structured, normalized JSON, tabular CSV files, plain-text summaries, and interactive visual reports.

---

## 3. Target Users and Operational Workflows

1. **Clinical Data Engineers and Backend Developers**:
   - Ingest single C-CDA files or batch directories into data warehouses, FHIR transformation pipelines, or clinical analytics databases via `ccda_parser` (`src/ccda_parser/parser.py`) or `parse.py`.
2. **AI Agent and Tooling Integrators**:
   - Load `SKILL.md` to expose deterministic C-CDA XML parsing, section filtering, and summary extraction to automated reasoning workflows without sending raw multi-thousand-line XML trees into model context windows.
3. **Clinical Operations and Informatics Analysts**:
   - Inspect patient records, conformance checks, terminology coverage, and XPath-to-JSON conversion rules offline in a web browser via `dashboard.html` or `docs/sample_1_patient_dashboard.html`, or export clinical tables to CSV via `--csv-export`.

---

## 4. Functional Requirements

### FR-1: XML Ingestion and Syntax Normalization
- **Supported Standards**: Parse HL7 C-CDA R1.1, R2.0, and R2.1 XML documents across Continuity of Care Documents (CCD), Discharge Summaries, Consultation and Referral Notes, Care Plans, Progress Notes, and History and Physical (H&P) Notes.
- **Namespace Resolution**: Strip or normalize default (`urn:hl7-org:v3`), extension (`urn:hl7-org:sdtc`), and prefixed (`sdtc:`, `xsi:`, `voc:`, `v3:`) XML namespaces (`src/ccda_parser/utils/xml_utils.py`).
- **Narrative Reference Lookup**: Index all `ID` and `id` attributes within each `<section><text>` narrative block (`src/ccda_parser/utils/narrative_utils.py`) and resolve `<originalText><reference value="#refId"/></originalText>` pointers when coded entries omit `displayName`.
- **NullFlavor Handling**: Preserve HL7 `nullFlavor` codes (`UNK`, `NA`, `NI`, `ASKU`, `NASK`, `MSK`, `OTH`, `NAV`, `NP`, `PINF`, `NINF`) alongside human-readable descriptions without raising runtime errors (`src/ccda_parser/utils/code_utils.py`).
- **Timestamp and Frequency Normalization**: Convert HL7 `TS`, `IVL_TS`, and `PIVL_TS` elements (`YYYYMMDD`, `YYYYMMDDHHMMSS`, `YYYYMMDDHHMMSS-ZZZZ`) into ISO-8601 strings and readable dosing intervals (`src/ccda_parser/utils/date_utils.py`). Preserve malformed timestamp strings verbatim when `strict=False`.
- **Resilience Modes**: Support `strict=False` (default) to recover from missing templates, malformed dates, non-numeric physical quantities, and uncoded observations, and `strict=True` to raise `ValueError` on malformed XML syntax.

### FR-2: Clinical Section Classification and Extraction
The section router (`src/ccda_parser/sections/__init__.py`) classifies `<section>` elements by LOINC code, C-CDA `templateId` root, and title fallback across 12 modular extractors:

| Domain Key | LOINC / Template Scope | Extractor Module | Extracted Structured Content |
|---|---|---|---|
| `document_meta` & `patient` | US Realm Header (`2.16.840.1.113883.10.20.22.1.1`) | `src/ccda_parser/sections/header.py` | Document ID, type, effective time, confidentiality, authors, custodian, encompassing encounter, patient IDs/MRN, names, DOB, gender, marital status, race, ethnicity, addresses, telecoms, languages, guardians, provider organization. |
| `allergies` | `48765-2` (`2.16.840.1.113883.10.20.22.2.6`) | `src/ccda_parser/sections/allergies.py` | Substance code, allergy/intolerance type, clinical status, effective dates, reaction manifestations, severity levels, criticality. |
| `medications` / `discharge_medications` | `10160-0`, `10183-2`, `29549-3` | `src/ccda_parser/sections/medications.py` | RxNorm medication concept, translation codes, status, numeric/formatted dose (`PQ`/`IVL_PQ`), route, administration unit, schedule period (`PIVL_TS`), date range, prescriber, indication, instructions. |
| `problems` / `discharge_diagnoses` | `11450-4`, `11535-2`, `46241-6` | `src/ccda_parser/sections/problems.py` | SNOMED CT condition code, ICD-10-CM/ICD-9-CM translation crosswalks, concern/problem status, onset/abatement dates, age at onset. |
| `vital_signs` | `8716-3` (`2.16.840.1.113883.10.20.22.2.4`) | `src/ccda_parser/sections/vital_signs.py` | Organizer panels and flattened vital sign measurements (BP, HR, RR, temperature, SpO2, height, weight, BMI) with LOINC codes, UCUM units, interpretations, and reference ranges. |
| `results` | `30954-2` (`2.16.840.1.113883.10.20.22.2.3`) | `src/ccda_parser/sections/results.py` | Laboratory battery panels and individual assay results (`PQ`, `CD`, `ST`, `IVL_PQ`), LOINC codes, units, reference intervals, and abnormal interpretation flags. |
| `immunizations` | `11369-6` (`2.16.840.1.113883.10.20.22.2.2`) | `src/ccda_parser/sections/immunizations.py` | CVX vaccine concept, administration date, status, negation/refusal indicator, lot number, manufacturer, route, dose, performer. |
| `encounters` | `46240-8` (`2.16.840.1.113883.10.20.22.2.22`) | `src/ccda_parser/sections/encounters.py` | Encounter CPT-4/SNOMED code, effective date range, performers, facility locations, discharge disposition, encounter diagnoses. |
| `procedures` | `47519-4` (`2.16.840.1.113883.10.20.22.2.7`) | `src/ccda_parser/sections/procedures.py` | Procedure `act`, `procedure`, and `observation` statements, CPT-4/SNOMED/ICD-10-PCS codes, status, date, target anatomical site, performers, implanted devices. |
| `social_history` | `29762-2` (`2.16.840.1.113883.10.20.22.2.17`) | `src/ccda_parser/sections/social_history.py` | Smoking status, tobacco history, alcohol use, and social determinant observations with LOINC/SNOMED codes and effective periods. |
| `plan_of_care` & Clinical Notes | `18776-5`, `8648-8`, `51847-2`, `8653-8`, `42349-1` | `src/ccda_parser/sections/generic_section.py` | Planned acts/encounters/observations/supplies, narrative paragraphs/lists, and structured HTML narrative tables. |
| Unregistered Sections | Custom or vendor-defined `<section>` nodes | `src/ccda_parser/sections/generic_section.py` | Sanitized snake_case section key, LOINC/local code metadata, plain-text narrative, parsed HTML tables, and generic clinical entries. |

### FR-3: Clinical Terminology and OID Resolution
- Maintain an internal OID registry (`src/ccda_parser/utils/code_utils.py` and `src/ccda_parser/dashboard_spec.py`) resolving OIDs to canonical vocabulary names across LOINC (`2.16.840.1.113883.6.1`), SNOMED CT (`2.16.840.1.113883.6.96`), RxNorm (`2.16.840.1.113883.6.88`), ICD-10-CM (`2.16.840.1.113883.6.90`), ICD-10-PCS (`2.16.840.1.113883.6.4`), CPT-4 (`2.16.840.1.113883.6.12`), CVX (`2.16.840.1.113883.12.292`), UCUM (`2.16.840.1.113883.6.8`), NCI Thesaurus, UNII, NDC, HL7 AdministrativeGender, MaritalStatus, Confidentiality, ActStatus, RoleCode, ObservationInterpretation, Race & Ethnicity, and NullFlavor.

### FR-4: Standardized JSON Output Schema
- Emit a top-level JSON object containing:
  - `document_meta`: Document identifiers, LOINC type, title, ISO-8601 effective timestamp, confidentiality, language, template OIDs, authors, custodian, informers, documentation_of service events, and encompassing encounter.
  - `patient`: Patient identifiers/MRNs, structured and formatted name, administrative gender, birth date, marital status, race, ethnicity, addresses, telecoms, languages, guardians, and provider organization.
  - `summary`: Patient identity fields, domain entry counts (`allergies`, `medications`, `problems`, `immunizations`, `vital_signs`, `lab_results`, `encounters`, `procedures`), and `available_sections` list.
  - `sections`: Keyed dictionary of parsed clinical domain objects (`title`, `code`, `template_ids`, `narrative`, `tables`, and domain-specific `entries`, `panels`, `measurements`, or `results`).

### FR-5: Interfaces and Export Modes
- **Python API (`src/ccda_parser/__init__.py`)**: Expose `CCDAParser`, `parse_ccda(xml_source, include_narrative=True, include_raw_tables=True, include_all_sections_list=True, sections_filter=None, strict=False)`, and `parse_ccda_file(file_path, **kwargs)`.
- **CLI (`parse.py`, `src/ccda_parser/cli.py`)**:
  - Single-file conversion to `stdout` or `-o <file.json>` with `--pretty` indentation.
  - Batch directory conversion (`parse.py samples/ -o json_out/ --pretty`).
  - Section filtering (`--sections allergies,medications,problems`), narrative exclusion (`--no-narrative`), and table exclusion (`--no-tables`).
  - Console clinical summary (`--summary`).
  - Multi-table CSV export (`--csv-export <dir>`) generating `allergies.csv`, `medications.csv`, `problems.csv`, `vital_signs.csv`, and `lab_results.csv`.
  - Standalone HTML5 patient dashboard (`--html-report <path.html>`) and workspace mapping dashboard (`--mapping-dashboard [path.html]`).
- **Conformance Validator (`scripts/validate_ccda.py`)**: Validate XML well-formedness, `<ClinicalDocument>` root, US Realm Header template OID, LOINC document code, `<effectiveTime>`, `<recordTarget>` patient name, and section code/title presence, returning exit code `0` for valid documents and `1` for structural errors.

---

## 5. Interactive Dashboard and Visualization Requirements

All HTML5 dashboards generated by `src/ccda_parser/visualizer.py` and `scripts/generate_mapping_dashboard.py` implement the specifications in `DESIGN.md`:

### VR-1: Self-Contained Runtime and Dynamic State Architecture
- Emit standalone HTML5 files (`dashboard.html`, `docs/ccda_mapping_dashboard.html`, `docs/sample_1_patient_dashboard.html`) containing all CSS custom properties, SVG graphics, JavaScript rendering logic, mapping rules, and empirical workspace data bundles with zero external stylesheet, font, or script network requests.
- Support client-side local `.xml`, `.ccda`, `.cda`, and `.json` file inspection via browser `FileReader` and `DOMParser`.
- Support incremental live updates via `window.applyLiveDashboardUpdate(payload)` and Server-Sent Events (`/events` via `scripts/generate_mapping_dashboard.py --serve`) without resetting scroll position, active tabs, SVG node map pan/zoom coordinates, or 3D rotation angles.

### VR-2: Typography, Surfaces, and Bento Grid Layout
- **Typography**: Pair `DM Sans` for UI labels and prose, `Instrument Serif` for the primary header display title, and `IBM Plex Mono` with `font-variant-numeric: tabular-nums` for clinical codes, XPath expressions, timestamps, and numerical metrics.
- **Layout**: Organize views in a single-level bento grid with flat solid surface panes, `1px solid` structural borders (`6px` to `8px` radius), non-truncating patient/author identity headers, and `1px solid` horizontal table row dividers.

### VR-3: Light, Dark, and System Theme Engine
- **Segmented Theme Selector**: Provide three icon-only inline SVG buttons (zero visible text) in the top navigation bar:
  - `#theme-btn-light` (sun icon, `title="Light theme"`, `aria-label="Light theme"`, `data-theme-mode="light"`)
  - `#theme-btn-dark` (moon icon, `title="Dark theme"`, `aria-label="Dark theme"`, `data-theme-mode="dark"`)
  - `#theme-btn-system` (monitor icon, `title="System theme"`, `aria-label="System theme"`, `data-theme-mode="system"`)
- **Theme Synchronization**: Persist user selection in `localStorage`, track OS theme changes in real time via `window.matchMedia('(prefers-color-scheme: dark)')`, and embed a host OS fallback (`detect_host_system_theme()`) for environments without media query support.
- **Surface and Text Tokens**:
  - **Light Mode**: Background `#FAFAF9`, Surface `#FFFFFF`, Border `#E7E5E4`, Text Primary `#1C1917`, Text Secondary `#787774`.
  - **Dark Mode**: Background `#0D0E11`, Surface `#16171D`, Border `#292A30`, Text Primary `#ECE8E2`, Text Secondary `#9A9895`.

### VR-4: Data Visualization Views and Semantic Palette
All charts and diagrams apply the five-color semantic palette (`#0D9488` Vibrant Teal, `#D97706` Energetic Amber, `#4F46E5` Vivid Indigo, `#059669` Functional Emerald, `#E11D48` Deep Rose):
1. **Document Telemetry Strip**: Displays Patient Subject (name, MRN/ID, DOB, sex, source filename), Conformance status badge, Clinical Entries breakdown, Terminology resolution count and `nullFlavor` guard count, and Provenance Custody citations.
2. **Quantitative Clinical Biomarker & Vital Signs Plot**: Renders horizontal threshold bars normalized against upper reference intervals (`100%` dashed threshold) with reference range bands, plus a `Workspace Cohort` multi-document comparison mode.
3. **Terminology Concentration Matrix**: Renders an 8-section by 7-vocabulary SVG heatmap transitioning from the active surface color through `#0D9488` and `#4F46E5` to `#E11D48`.
4. **Interactive Relationship Node Map**: Renders a deterministic radial SVG network linking the patient root node to clinical section hubs and coded leaf entities (including medication-to-diagnosis `INDICATED_FOR` edges) with interactive drag-to-pan and zoom controls.
5. **Structural Data Diagram**: Renders interactive 3D molecular structures for active RxNorm medications/allergens (Metformin, Lisinopril, Atorvastatin, Amoxicillin/Penicillin) and a 3D C-CDA R2.1 RIM schema topology graph using depth-sorted SVG projection with drag rotation, scroll zoom, continuous spin toggle, and perspective/orthographic projection switching.
6. **Clinical Records, Conformance, and XML-to-JSON Mapping Inspector**: Provides tabbed clinical domain tables, 5-rule structural validation findings, XPath provenance citations, side-by-side XML/JSON code viewers with copy buttons, XPath-to-JSON field transformation rules, and a live cross-section search filter.

---

## 6. Non-Functional Requirements

- **Zero Mandatory External Dependencies**: Core parsing, CLI execution, conformance validation, CSV generation, and HTML5 dashboard generation rely exclusively on the Python 3.8+ standard library (`xml.etree.ElementTree`, `json`, `csv`, `re`, `math`, `html`, `http.server`, `argparse`, `os`, `sys`).
- **Deterministic Output**: Identical C-CDA XML inputs produce deterministic JSON keys, graph node coordinates, and conformance evaluations.
- **Relative Path Portability**: All CLI scripts, dashboard generators, and documentation operate using paths relative to the repository root without machine-specific path assumptions.
- **Offline Execution**: Both the Python parser and generated HTML5 dashboards operate in air-gapped or offline environments without network connectivity.

---

## 7. Repository Deliverables and Acceptance Verification

### Key Project Artifacts
- Entry point and package: `parse.py`, `pyproject.toml`, `setup.py`, `requirements.txt`, `src/ccda_parser/`
- Documentation and specifications: `README.md`, `DESIGN.md`, `SKILL.md`, `prd.md`, `LICENSE`
- Synthetic C-CDA test cohort and pre-converted outputs:
  - `samples/sample_1_continuity_of_care_document.xml` -> `samples/converted_json/sample_1_continuity_of_care_document.json`
  - `samples/sample_2_discharge_summary.xml` -> `samples/converted_json/sample_2_discharge_summary.json`
  - `samples/sample_3_cardiology_referral_note.xml` -> `samples/converted_json/sample_3_cardiology_referral_note.json`
  - `samples/sample_4_non_conforming_ccda.xml` -> `samples/converted_json/sample_4_non_conforming_ccda.json`
- Standalone HTML5 dashboards: `dashboard.html`, `docs/ccda_mapping_dashboard.html`, `docs/sample_1_patient_dashboard.html`
- Operational scripts and test suite: `scripts/convert_all_samples.py`, `scripts/generate_mapping_dashboard.py`, `scripts/validate_ccda.py`, `tests/test_parser.py`, `tests/test_samples.py`

### Acceptance Criteria
1. `python3 -m unittest discover -s tests -p "test_*.py" -v` passes all unit, sample cohort, non-conforming resilience, and `DESIGN.md` dashboard compliance tests.
2. `python3 scripts/convert_all_samples.py` converts all four XML files in `samples/` into `samples/converted_json/` and generates `docs/sample_1_patient_dashboard.html` without errors.
3. `python3 scripts/generate_mapping_dashboard.py dashboard.html` and `python3 scripts/generate_mapping_dashboard.py docs/ccda_mapping_dashboard.html` generate standalone offline HTML5 dashboards matching `DESIGN.md`.
4. `python3 scripts/validate_ccda.py samples/sample_1_continuity_of_care_document.xml` exits with status `0` and flags structural non-conformance on `samples/sample_4_non_conforming_ccda.xml`.
