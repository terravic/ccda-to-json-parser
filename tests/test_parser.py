"""
Unit tests for C-CDA XML to JSON parser components.
"""

from html.parser import HTMLParser
import os
import sys
import unittest
import xml.etree.ElementTree as ET

# Ensure src directory is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from ccda_parser import CCDAParser, parse_ccda
from ccda_parser.utils.code_utils import parse_code, parse_value_element
from ccda_parser.utils.date_utils import format_period, parse_hl7_date
from ccda_parser.utils.narrative_utils import extract_narrative_text, parse_narrative_tables


class _ThemeControlsHTMLParser(HTMLParser):
    """Extract the segmented theme group and its icon-only button metadata."""

    def __init__(self):
        super().__init__()
        self.group_attrs = None
        self.buttons = {}
        self._active_btn = None

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == "div" and "theme-segmented" in (attr_map.get("class") or "").split():
            self.group_attrs = attr_map
        elif tag == "button" and (attr_map.get("id") or "").startswith("theme-btn-"):
            self._active_btn = attr_map["id"]
            self.buttons[self._active_btn] = {"attrs": attr_map, "svgs": [], "text": []}
        elif tag == "svg" and self._active_btn is not None:
            self.buttons[self._active_btn]["svgs"].append(attr_map)

    def handle_endtag(self, tag):
        if tag == "button" and self._active_btn is not None:
            self._active_btn = None

    def handle_data(self, data):
        if self._active_btn is not None:
            self.buttons[self._active_btn]["text"].append(data)


class TestDateUtils(unittest.TestCase):
    def test_parse_hl7_date(self):
        self.assertEqual(parse_hl7_date("20230514"), "2023-05-14")
        self.assertEqual(parse_hl7_date("20230514153022"), "2023-05-14T15:30:22")
        self.assertEqual(parse_hl7_date("202305141530"), "2023-05-14T15:30:00")
        self.assertEqual(parse_hl7_date("202305"), "2023-05")
        self.assertEqual(parse_hl7_date("2023"), "2023")
        self.assertEqual(parse_hl7_date("20230514153022-0400"), "2023-05-14T15:30:22-04:00")
        self.assertEqual(parse_hl7_date("20230514153022+0000"), "2023-05-14T15:30:22Z")
        self.assertIsNone(parse_hl7_date(None))
        self.assertIsNone(parse_hl7_date(""))

    def test_format_period(self):
        self.assertEqual(format_period("12", "h"), "Twice daily (q12h)")
        self.assertEqual(format_period("24", "h"), "Daily")
        self.assertEqual(format_period("8", "h"), "Three times daily (q8h)")
        self.assertEqual(format_period("6", "h"), "Four times daily (q6h)")
        self.assertEqual(format_period("1", "d"), "Every day")


class TestCodeUtils(unittest.TestCase):
    def test_parse_code_basic(self):
        xml_str = '<code code="44054006" codeSystem="2.16.840.1.113883.6.96" displayName="Type 2 diabetes mellitus"/>'
        el = ET.fromstring(xml_str)
        res = parse_code(el)
        self.assertEqual(res["code"], "44054006")
        self.assertEqual(res["code_system_name"], "SNOMED CT")
        self.assertEqual(res["display_name"], "Type 2 diabetes mellitus")

    def test_parse_value_pq(self):
        xml_str = '<value value="128" unit="mm[Hg]"/>'
        el = ET.fromstring(xml_str)
        res = parse_value_element(el)
        self.assertEqual(res["type"], "PQ")
        self.assertEqual(res["value"], 128.0)
        self.assertEqual(res["unit"], "mm[Hg]")


class TestNarrativeUtils(unittest.TestCase):
    def test_extract_narrative_text(self):
        xml_str = """
        <text>
            <paragraph>Patient presented with chest pain.</paragraph>
            <list>
                <item>Item 1</item>
                <item>Item 2</item>
            </list>
        </text>
        """
        el = ET.fromstring(xml_str)
        text = extract_narrative_text(el)
        self.assertIn("Patient presented with chest pain.", text)
        self.assertIn("- Item 1", text)
        self.assertIn("- Item 2", text)

    def test_parse_narrative_tables(self):
        xml_str = """
        <text>
            <table>
                <thead><tr><th>Med</th><th>Dose</th></tr></thead>
                <tbody><tr><td>Aspirin</td><td>81mg</td></tr></tbody>
            </table>
        </text>
        """
        el = ET.fromstring(xml_str)
        tables = parse_narrative_tables(el)
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0]["headers"], ["Med", "Dose"])
        self.assertEqual(tables[0]["rows"][0], {"Med": "Aspirin", "Dose": "81mg"})


class TestMinimalCCDA(unittest.TestCase):
    def test_minimal_document(self):
        xml_str = """<?xml version="1.0"?>
        <ClinicalDocument xmlns="urn:hl7-org:v3">
            <title>Test CCDA Document</title>
            <effectiveTime value="20230514"/>
            <recordTarget>
                <patientRole>
                    <patient>
                        <name><given>John</given><family>Doe</family></name>
                        <administrativeGenderCode code="M" displayName="Male"/>
                        <birthTime value="19800101"/>
                    </patient>
                </patientRole>
            </recordTarget>
            <component>
                <structuredBody>
                    <component>
                        <section>
                            <code code="48765-2" displayName="Allergies"/>
                            <title>Allergies</title>
                            <text><paragraph>No Known Drug Allergies (NKDA)</paragraph></text>
                        </section>
                    </component>
                </structuredBody>
            </component>
        </ClinicalDocument>
        """
        data = parse_ccda(xml_str)
        self.assertEqual(data["document_meta"]["title"], "Test CCDA Document")
        self.assertEqual(data["patient"]["name"]["full_name"], "John Doe")
        self.assertEqual(data["patient"]["birth_time"], "1980-01-01")
        self.assertEqual(data["patient"]["gender"]["code"], "M")
        self.assertIn("allergies", data["sections"])
        self.assertIn("No Known Drug Allergies", data["sections"]["allergies"]["narrative"])


class TestVisualizer(unittest.TestCase):
    def test_dashboard_generation_with_input_and_json(self):
        from ccda_parser.visualizer import generate_patient_dashboard_html

        sample_data = {
            "document_meta": {
                "title": "Continuity of Care Document",
                "effective_time": "2023-05-14",
                "document_id": {"extension": "TEST-12345"},
            },
            "patient": {
                "name": {"full_name": "Eleanor Vance"},
                "birth_time": "1975-08-22",
                "gender": {"display_name": "Female"},
            },
            "sections": {
                "medications": {
                    "entries": [
                        {
                            "medication": {"display_name": "Metformin 500 MG", "code": "860975"},
                            "dose": {"formatted": "500 mg"},
                            "status": "active",
                        }
                    ]
                },
                "allergies": {
                    "entries": [
                        {
                            "substance": {"display_name": "Penicillin G", "code": "70618"},
                            "status": "active",
                            "severity": {"display_name": "Moderate"},
                        }
                    ]
                },
            },
        }
        raw_xml = "<ClinicalDocument><title>Test Document</title></ClinicalDocument>"
        html_out = generate_patient_dashboard_html(
            sample_data,
            raw_input=raw_xml,
            input_filename="sample_test.xml",
        )

        # Ensure HTML structure contains mapping dashboard and terminology matrix components
        self.assertIn("Eleanor Vance", html_out)
        self.assertIn("HL7 C-CDA to JSON Mapping Matrix", html_out)
        self.assertIn("Terminology Matrix", html_out)
        self.assertIn("Medications", html_out)
        self.assertIn("Allergies", html_out)
        self.assertIn("sample_test.xml", html_out)
        self.assertIn("Metformin", html_out)

    def test_design_md_compliance_and_workspace_dashboard(self):
        from unittest import mock
        from ccda_parser import visualizer as viz

        viz._GSETTINGS_THEME_CACHE.clear()
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True), mock.patch.object(
            viz.subprocess, "run", side_effect=AssertionError("gsettings should not run when GTK_THEME is explicit")
        ):
            host_theme = viz.detect_host_system_theme()
            self.assertEqual(host_theme, "light")

            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            html_out = viz.generate_workspace_dashboard_html(project_root)

        # Typography: Instrument Serif, DM Sans, IBM Plex Mono, tabular-nums; self-contained offline assets
        self.assertIn("Instrument Serif", html_out)
        self.assertIn("DM Sans", html_out)
        self.assertIn("IBM Plex Mono", html_out)
        self.assertIn("tabular-nums", html_out)
        self.assertNotIn('<link rel="stylesheet"', html_out)
        self.assertNotIn('<script src="http', html_out)

        # Icon-only segmented theme selector (Light, Dark, System) with zero visible text
        theme_parser = _ThemeControlsHTMLParser()
        theme_parser.feed(html_out)
        self.assertIsNotNone(theme_parser.group_attrs, "Missing .theme-segmented control group")
        self.assertEqual(theme_parser.group_attrs.get("role"), "group")
        self.assertEqual(theme_parser.group_attrs.get("aria-label"), "Color theme")
        for btn_id, mode, label, expected_pressed in (
            ("theme-btn-light", "light", "Light theme", "false"),
            ("theme-btn-dark", "dark", "Dark theme", "false"),
            ("theme-btn-system", "system", "System theme", "true"),
        ):
            self.assertIn(btn_id, theme_parser.buttons, f"Missing theme button {btn_id}")
            btn = theme_parser.buttons[btn_id]
            self.assertEqual(btn["attrs"].get("data-theme-mode"), mode)
            self.assertEqual(btn["attrs"].get("title"), label)
            self.assertEqual(btn["attrs"].get("aria-label"), label)
            self.assertEqual(btn["attrs"].get("aria-pressed"), expected_pressed)
            self.assertEqual(len(btn["svgs"]), 1, f"Expected 1 inline SVG in {btn_id}")
            self.assertEqual(btn["svgs"][0].get("aria-hidden"), "true")
            visible_text = "".join(btn["text"]).strip()
            self.assertEqual(visible_text, "", f"Theme button {btn_id} must be icon-only, found text: {visible_text!r}")
        self.assertIn("prefers-color-scheme: dark", html_out)

        # Exact Light & Dark Mode tokens (DESIGN.md Section 3)
        for token in (
            "#FAFAF9", "#FFFFFF", "#E7E5E4", "#1C1917", "#787774",
            "#0D0E11", "#16171D", "#292A30", "#ECE8E2", "#9A9895",
        ):
            self.assertIn(token, html_out)

        # Semantic Visualization Palette & required interactive viewports (DESIGN.md Section 5)
        for accent in ("#0D9488", "#D97706", "#4F46E5", "#059669", "#E11D48"):
            self.assertIn(accent, html_out)
        self.assertIn("Interactive Relationship Node Map", html_out)
        self.assertIn("Structural Data Diagram", html_out)

        # Empirical workspace samples embedded & non-truncating Patient Subject pane
        self.assertIn('id="kpi-patient-name" class="patient-subject-name"', html_out)
        self.assertIn("patient-subject-pane", html_out)
        self.assertIn("sample_1_continuity_of_care_document.xml", html_out)
        self.assertIn("sample_2_discharge_summary.xml", html_out)
        self.assertIn("sample_3_cardiology_referral_note.xml", html_out)
        self.assertIn("sample_4_non_conforming_ccda.xml", html_out)


class TestNonConformingCCDA(unittest.TestCase):
    def test_sample_4_non_conforming_document(self):
        sample_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "samples",
            "sample_4_non_conforming_ccda.xml",
        )
        self.assertTrue(os.path.exists(sample_path), f"Sample 4 not found at {sample_path}")

        # Test parsing resilience
        parser = CCDAParser(strict=False)
        data = parser.parse(sample_path)

        self.assertIsNotNone(data)
        self.assertIn("document_meta", data)
        self.assertIn("patient", data)
        self.assertIn("sections", data)

        # Verify handling of unstructured name and corrupt date strings
        self.assertEqual(data["patient"]["name"]["full_name"], 'Jane "Anonymous" Doe (Unverified Identity)')
        self.assertEqual(data["patient"]["birth_time"], "NOT_A_VALID_DATE")
        self.assertEqual(data["document_meta"]["effective_time"], "INVALID_TS_20239999")

        # Verify sections parsed with fallbacks
        self.assertIn("medications", data["sections"])
        self.assertIn("allergies", data["sections"])
        self.assertIn("vital_signs", data["sections"])
        self.assertIn("results", data["sections"])

        # Verify non-numeric dose handling
        med_entries = data["sections"]["medications"].get("entries", [])
        self.assertTrue(len(med_entries) >= 1)
        self.assertEqual(med_entries[0]["dose"]["formatted"], "TWO_TABLETS tablets")

        # Verify custom unregistered section captured
        self.assertIn("custom_unregistered_telehealth_notes", data["sections"])


if __name__ == "__main__":
    unittest.main()

