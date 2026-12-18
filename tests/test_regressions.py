"""
Regression tests covering security, clinical parsing, conformance parity,
CLI fail-closed behavior, Python 3.8 typing compatibility, and browser JS isolation.
"""

import ast
import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
SAMPLES_DIR = os.path.join(REPO_ROOT, "samples")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ccda_parser import (
    ParsedCCDA,
    generate_patient_dashboard_html,
    generate_workspace_dashboard_html,
    parse_ccda,
    parse_ccda_file,
)
from ccda_parser import cli
from ccda_parser import visualizer as viz
from ccda_parser.utils.code_utils import KNOWN_CODE_SYSTEMS, is_number, parse_code, parse_value_element
from ccda_parser.utils.date_utils import is_valid_iso_date_or_ts, parse_effective_time, parse_hl7_date
from ccda_parser.utils.narrative_utils import extract_narrative_text, parse_narrative_tables
from ccda_parser.utils.xml_utils import parse_xml


def _load_script_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS_DIR, filename))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class TestPython38TypingCompatibility(unittest.TestCase):
    def test_no_pep585_or_pep604_runtime_annotations(self):
        builtin_generics = {"tuple", "list", "dict", "set", "frozenset", "type"}
        py_files = []
        for root_dir in (SRC_DIR, SCRIPTS_DIR):
            for dirpath, _, filenames in os.walk(root_dir):
                for fn in filenames:
                    if fn.endswith(".py"):
                        py_files.append(os.path.join(dirpath, fn))

        self.assertTrue(py_files)
        for path in py_files:
            with open(path, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=path)

            has_future_annotations = any(
                isinstance(n, ast.ImportFrom)
                and n.module == "__future__"
                and any(alias.name == "annotations" for alias in n.names)
                for n in tree.body
            )
            if has_future_annotations:
                continue

            for node in ast.walk(tree):
                annotations = []
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.returns is not None:
                        annotations.append(node.returns)
                    for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
                        if arg.annotation is not None:
                            annotations.append(arg.annotation)
                    if node.args.vararg and node.args.vararg.annotation:
                        annotations.append(node.args.vararg.annotation)
                    if node.args.kwarg and node.args.kwarg.annotation:
                        annotations.append(node.args.kwarg.annotation)
                elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
                    annotations.append(node.annotation)

                for ann in annotations:
                    for sub in ast.walk(ann):
                        if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name):
                            self.assertNotIn(
                                sub.value.id,
                                builtin_generics,
                                f"PEP 585 annotation {sub.value.id}[...] in {path}:{sub.lineno}",
                            )
                        if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                            self.fail(f"PEP 604 '|' union annotation in {path}:{sub.lineno}")


class TestXmlIngestionAndStrictMode(unittest.TestCase):
    def test_bom_string_and_bytes_parsed(self):
        bom_str = "\ufeff<ClinicalDocument><title>BOM Doc</title></ClinicalDocument>"
        data = parse_ccda(bom_str)
        self.assertEqual(data["document_meta"]["title"], "BOM Doc")

        bom_bytes = b"\xef\xbb\xbf<ClinicalDocument><title>BOM Bytes</title></ClinicalDocument>"
        data_b = parse_ccda(bom_bytes)
        self.assertEqual(data_b["document_meta"]["title"], "BOM Bytes")

    def test_path_vs_inline_xml_boundary_separation(self):
        sample_1 = os.path.join(SAMPLES_DIR, "sample_1_continuity_of_care_document.xml")

        # parse_ccda() must NOT open filesystem paths
        with self.assertRaises(ET.ParseError):
            parse_ccda(sample_1)
        with self.assertRaises(ValueError):
            parse_ccda(Path(sample_1))

        # parse_ccda_file() must accept pathlib.Path and reject inline XML
        data = parse_ccda_file(Path(sample_1))
        self.assertEqual(data["patient"]["name"]["first_name"], "Eleanor")
        with self.assertRaises(OSError):
            parse_ccda_file("<ClinicalDocument><title>Inline</title></ClinicalDocument>")

    def test_dtd_entity_expansion_rejected(self):
        from ccda_parser.utils import xml_utils

        xxe_xml = (
            '<?xml version="1.0"?>'
            '<!DOCTYPE foo [<!ENTITY lol "expanded">]>'
            "<ClinicalDocument><title>&lol;</title></ClinicalDocument>"
        )
        with self.assertRaises(Exception):
            parse_xml(xxe_xml, is_file=False)

        # UTF-16LE / UTF-16BE / UTF-16-with-BOM DTD payloads must be rejected even without defusedxml
        with mock.patch.object(xml_utils, "_SafeET", None):
            for encoding in ("utf-16", "utf-16-le", "utf-16-be"):
                xxe_bytes = (
                    f'<?xml version="1.0" encoding="{encoding.upper()}"?>'
                    '<!DOCTYPE foo [<!ENTITY lol "expanded">]>'
                    "<ClinicalDocument><title>&lol;</title></ClinicalDocument>"
                ).encode(encoding)
                with self.subTest(encoding=encoding), self.assertRaises(ValueError):
                    parse_xml(xxe_bytes, is_file=False)

            # Valid UTF-16 XML and comments mentioning <!DOCTYPE must still parse
            valid_utf16 = (
                '<?xml version="1.0" encoding="UTF-16"?>'
                "<!-- <!DOCTYPE not_real> -->"
                "<ClinicalDocument><title>UTF16 OK</title></ClinicalDocument>"
            ).encode("utf-16")
            root = parse_xml(valid_utf16, is_file=False)
            self.assertEqual(root.find("title").text, "UTF16 OK")

        # When defusedxml is present, forbid_dtd=True must be enforced for parity
        fake_safe = mock.Mock()
        fake_safe.fromstring.return_value = ET.Element("ClinicalDocument")
        with mock.patch.object(xml_utils, "_SafeET", fake_safe):
            parse_xml("<ClinicalDocument/>", is_file=False)
        fake_safe.fromstring.assert_called_once_with(
            "<ClinicalDocument/>",
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )

    def test_strip_namespaces_no_mutation_and_no_attr_clobber(self):
        raw = '<ns:ClinicalDocument xmlns:ns="urn:hl7-org:v3" xmlns:a="urn:a" type="local" a:type="namespaced"/>'
        elem = ET.fromstring(raw)
        orig_tag = elem.tag
        parsed = parse_xml(elem, strip_ns=True)
        # Caller element must remain untouched
        self.assertEqual(elem.tag, orig_tag)
        self.assertEqual(parsed.tag, "ClinicalDocument")
        # Existing unprefixed attribute must win over namespaced collision
        self.assertEqual(parsed.attrib["type"], "local")

    def test_strict_mode_rejects_non_clinical_document_root(self):
        with self.assertRaises(ValueError):
            parse_ccda("<note>hello</note>", strict=True)
        # Strict mode must also reject wrapped ClinicalDocument (parity with validate_ccda.py)
        with self.assertRaises(ValueError):
            parse_ccda("<envelope><ClinicalDocument/></envelope>", strict=True)
        # Non-strict mode must unwrap even an empty <ClinicalDocument/> (ET empty-element truthiness trap)
        unwrapped = parse_ccda("<envelope><ClinicalDocument/></envelope>", strict=False)
        self.assertEqual(unwrapped["document_meta"]["title"], "Clinical Document")

    def test_et_element_with_comments_and_pis_no_crash(self):
        root = ET.Element("{urn:hl7-org:v3}ClinicalDocument")
        root.append(ET.Comment("header comment"))
        root.append(ET.ProcessingInstruction("pi", "data"))
        title = ET.SubElement(root, "{urn:hl7-org:v3}title")
        title.text = "Commented Doc"
        body = ET.SubElement(ET.SubElement(root, "{urn:hl7-org:v3}component"), "{urn:hl7-org:v3}structuredBody")
        sec = ET.SubElement(ET.SubElement(body, "{urn:hl7-org:v3}component"), "{urn:hl7-org:v3}section")
        stitle = ET.SubElement(sec, "{urn:hl7-org:v3}title")
        stitle.text = "Custom Notes"
        text_el = ET.SubElement(sec, "{urn:hl7-org:v3}text")
        text_el.append(ET.Comment("narrative comment"))
        p = ET.SubElement(text_el, "{urn:hl7-org:v3}paragraph")
        p.text = "Visible text"
        tbl = ET.SubElement(text_el, "{urn:hl7-org:v3}table")
        tbl.append(ET.Comment("table comment"))
        tr = ET.SubElement(ET.SubElement(tbl, "{urn:hl7-org:v3}tbody"), "{urn:hl7-org:v3}tr")
        tr.append(ET.Comment("cell comment"))
        td = ET.SubElement(tr, "{urn:hl7-org:v3}td")
        td.text = "Cell"
        entry = ET.SubElement(sec, "{urn:hl7-org:v3}entry")
        entry.append(ET.Comment("entry comment"))
        act = ET.SubElement(entry, "{urn:hl7-org:v3}act")
        rel = ET.SubElement(act, "{urn:hl7-org:v3}entryRelationship", {"typeCode": "COMP"})
        rel.append(ET.Comment("rel comment"))

        data = parse_ccda(root)
        self.assertEqual(data["document_meta"]["title"], "Commented Doc")
        sec_out = data["sections"]["custom_notes"]
        self.assertIn("Visible text", sec_out["narrative"])
        self.assertEqual(len(sec_out["entries"]), 1)
        self.assertEqual(sec_out["entries"][0]["statement_type"], "act")

    def test_sections_filter_rejects_bare_string_fail_closed(self):
        with self.assertRaises(ValueError) as ctx:
            parse_ccda("<ClinicalDocument/>", sections_filter="allergies")
        self.assertIn("not a string", str(ctx.exception))

    def test_header_and_panel_fallback_names_and_ivl_pq_dose(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <code code="34133-9"/>
          <component><structuredBody>
            <component><section>
              <code code="10160-0"/>
              <title>Medications</title>
              <entry><substanceAdministration>
                <doseQuantity><low value="1" unit="tablet"/><high value="2" unit="tablet"/></doseQuantity>
                <rateQuantity nullFlavor="UNK"/>
                <consumable><manufacturedProduct><manufacturedMaterial>
                  <code code="860975" displayName="Metformin"/>
                </manufacturedMaterial></manufacturedProduct></consumable>
              </substanceAdministration></entry>
            </section></component>
            <component><section>
              <code code="30954-2"/>
              <title>Results</title>
              <entry><organizer>
                <code code="24323-8"/>
                <component><observation>
                  <code code="2345-7" displayName="Glucose"/>
                  <value xsi:type="PQ" value="95" unit="mg/dL"/>
                </observation></component>
              </organizer></entry>
            </section></component>
          </structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        self.assertEqual(data["document_meta"]["title"], "Clinical Document")
        self.assertEqual(data["sections"]["results"]["panels"][0]["panel_name"], "Laboratory Panel")
        med = data["sections"]["medications"]["entries"][0]
        self.assertEqual(med["dose"]["type"], "IVL_PQ")
        self.assertEqual(med["dose"]["formatted"], "1 - 2 tablet")
        self.assertEqual(med["rate"]["null_flavor"], "UNK")


class TestDateUtilsBoundaries(unittest.TestCase):
    def test_iso_passthrough_and_tz_and_bounds(self):
        self.assertEqual(parse_hl7_date("2023-05-14"), "2023-05-14")
        self.assertEqual(parse_hl7_date("2023-05-14T15:30:22+02:00"), "2023-05-14T15:30:22+02:00")
        self.assertEqual(parse_hl7_date("2023-05"), "2023-05")
        self.assertEqual(parse_hl7_date("20230514-0500"), "2023-05-14T00:00:00-05:00")

        # Invalid calendar / trailing garbage preserved verbatim, not corrupted to ISO
        for bad in ("20239999", "20230230", "20230514GARBAGE", "2023051415302299999", "20230514250000"):
            self.assertEqual(parse_hl7_date(bad), bad)

    def test_is_valid_iso_date_or_ts_bounds(self):
        self.assertTrue(is_valid_iso_date_or_ts("2023-05-14"))
        self.assertTrue(is_valid_iso_date_or_ts("2024-02-29"))
        self.assertTrue(is_valid_iso_date_or_ts("2023-05-14T00:00:00-05:00"))
        self.assertFalse(is_valid_iso_date_or_ts("2023-99-99"))
        self.assertFalse(is_valid_iso_date_or_ts("2023-02-30"))
        self.assertFalse(is_valid_iso_date_or_ts("2023-05-14T25:00:00"))
        self.assertFalse(is_valid_iso_date_or_ts("INVALID_TS_20239999"))

    def test_effective_time_center_null_flavor(self):
        el = ET.fromstring('<effectiveTime><center nullFlavor="UNK"/></effectiveTime>')
        self.assertEqual(parse_effective_time(el), {"center": {"null_flavor": "UNK"}})


class TestCodeNarrativeAndModels(unittest.TestCase):
    def test_null_flavor_oth_preserves_metadata(self):
        code_el = ET.fromstring(
            '<code nullFlavor="OTH">'
            '  <originalText>Local Drug<reference value="#med9"/></originalText>'
            '  <translation code="123" codeSystem="2.16.840.1.113883.6.88" displayName="Mapped Drug"/>'
            "</code>"
        )
        res = parse_code(code_el)
        self.assertEqual(res["null_flavor"], "OTH")
        self.assertEqual(res["reference_id"], "med9")
        self.assertEqual(res["original_text"], "Local Drug")
        self.assertEqual(res["translations"][0]["code"], "123")

        val_el = ET.fromstring(
            '<value nullFlavor="OTH">'
            '  <originalText><reference value="#val1"/></originalText>'
            "</value>"
        )
        vres = parse_value_element(val_el)
        self.assertEqual(vres["null_flavor"], "OTH")
        self.assertEqual(vres["reference_id"], "val1")

    def test_is_number_and_scientific_notation_and_oids(self):
        self.assertFalse(is_number(True))
        self.assertFalse(is_number(False))
        self.assertFalse(is_number("²"))
        self.assertTrue(is_number(" 500 "))
        self.assertTrue(is_number("1e5"))

        sci = parse_value_element(ET.fromstring('<value value="1e5"/>'))
        self.assertEqual(sci, {"type": "NUM", "value": 100000.0})
        self.assertEqual(KNOWN_CODE_SYSTEMS["2.16.840.1.113883.6.8"], "UCUM")
        self.assertEqual(KNOWN_CODE_SYSTEMS["2.16.840.1.113883.3.26.1.1"], "NCI Thesaurus")

    def test_narrative_mixed_text_and_tbody_th_row_headers(self):
        mixed = ET.fromstring('<text>Intro <content ID="c1">key finding</content> outro</text>')
        self.assertEqual(extract_narrative_text(mixed), "Intro key finding outro")

        mixed_block = ET.fromstring("<text>Lead text<paragraph>Para body</paragraph>Tail text</text>")
        txt = extract_narrative_text(mixed_block)
        self.assertIn("Lead text", txt)
        self.assertIn("Para body", txt)
        self.assertIn("Tail text", txt)

        tbl_el = ET.fromstring(
            "<text><table>"
            "<thead><tr><th>Metric</th><th>Value</th></tr></thead>"
            "<tbody><tr><th>BP</th><td>120/80</td></tr></tbody>"
            "</table></text>"
        )
        tables = parse_narrative_tables(tbl_el)
        self.assertEqual(tables[0]["headers"], ["Metric", "Value"])
        self.assertEqual(tables[0]["rows"], [{"Metric": "BP", "Value": "120/80"}])

    def test_parsed_ccda_model_includes_summary(self):
        model = ParsedCCDA(
            document_meta={"title": "Doc"},
            patient={"name": {"full_name": "Jane"}},
            summary={"patient_name": "Jane", "counts": {"allergies": 0}},
            sections={},
            all_sections=[],
        )
        d = model.to_dict()
        self.assertIn("summary", d)
        self.assertEqual(json.loads(model.to_json())["summary"]["patient_name"], "Jane")


class TestClinicalExtractorFixes(unittest.TestCase):
    def test_allergies_type_csm_oid_and_criticality(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <setId root="2.16.840.1.113883.19.5" extension="SET-1"/>
          <recordTarget><patientRole><patient>
            <name><given>Test</given><family>Patient</family></name>
            <languageCommunication><languageCode code="en"/><preferenceInd value="TRUE"/></languageCommunication>
          </patient></patientRole></recordTarget>
          <component><structuredBody><component><section>
            <code code="48765-2" codeSystem="2.16.840.1.113883.6.1"/>
            <title>Allergies</title>
            <entry><act><statusCode code="active"/>
              <entryRelationship typeCode="SUBJ"><observation>
                <code code="ASSERTION" codeSystem="2.16.840.1.113883.5.4"/>
                <value xsi:type="CD" code="419199007" codeSystem="2.16.840.1.113883.6.96" displayName="Allergy to substance"/>
                <participant typeCode="CSM"><participantRole><playingEntity>
                  <code code="70618" codeSystem="2.16.840.1.113883.6.88" displayName="Penicillin G"/>
                </playingEntity></participantRole></participant>
                <participant typeCode="AUT"><participantRole><playingEntity>
                  <name>Dr. Trailing Author</name>
                </playingEntity></participantRole></participant>
                <!-- Template .4.80 must NOT collide with Severity .4.8 -->
                <entryRelationship typeCode="SUBJ"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.80"/>
                  <code code="29308-4"/>
                  <value xsi:type="CD" code="999" displayName="Encounter Dx Colliding OID"/>
                </observation></entryRelationship>
                <!-- Template .4.90 must NOT collide with Reaction .4.9 -->
                <entryRelationship typeCode="SUBJ"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.90"/>
                  <code code="OTHER"/>
                  <value xsi:type="CD" code="888" displayName="Non-reaction Colliding OID"/>
                </observation></entryRelationship>
                <!-- Criticality .4.145 -->
                <entryRelationship typeCode="SUBJ"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.145"/>
                  <code code="82606-5" codeSystem="2.16.840.1.113883.6.1" displayName="Criticality"/>
                  <value xsi:type="CD" code="CRITH" displayName="High Criticality"/>
                </observation></entryRelationship>
              </observation></entryRelationship>
            </act></entry>
          </section></component></structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        self.assertEqual(data["document_meta"]["set_id"], {"root": "2.16.840.1.113883.19.5", "extension": "SET-1"})
        self.assertTrue(data["patient"]["languages"][0]["preferred"])
        entry = data["sections"]["allergies"]["entries"][0]
        self.assertEqual(entry["substance"]["display_name"], "Penicillin G")
        self.assertEqual(entry["allergy_type"]["code"], "419199007")
        self.assertIsNone(entry["severity"])
        self.assertEqual(entry["reactions"], [])
        self.assertEqual(entry["criticality"]["code"], "CRITH")

    def test_medications_immunizations_encounters_procedures_social_and_problems(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <component><structuredBody>
            <component><section>
              <code code="29549-3" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Medications Administered</title>
              <entry><substanceAdministration>
                <statusCode code="completed"/>
                <effectiveTime value="20230514120000"/>
                <effectiveTime xsi:type="IVL_TS"><low value="20230514"/></effectiveTime>
                <effectiveTime xsi:type="pivl_ts"><period value="12" unit="h"/></effectiveTime>
                <doseQuantity value="2"/>
                <rateQuantity value="²"/>
                <consumable><manufacturedProduct><manufacturedMaterial>
                  <code code="860975" codeSystem="2.16.840.1.113883.6.88" displayName="Metformin"/>
                </manufacturedMaterial></manufacturedProduct></consumable>
                <performer><assignedEntity><assignedPerson>
                  <name><prefix>Dr.</prefix><given>Robert</given><family>Sterling</family><suffix>MD</suffix></name>
                </assignedPerson></assignedEntity></performer>
                <entryRelationship typeCode="RSON"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.19"/>
                  <value xsi:type="CD" code="44054006" displayName="Diabetes"/>
                </observation></entryRelationship>
                <entryRelationship typeCode="COMP"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.99"/>
                  <value xsi:type="CD" code="000" displayName="Unrelated Observation"/>
                </observation></entryRelationship>
              </substanceAdministration></entry>
            </section></component>
            <component><section>
              <code code="11369-6" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Immunizations</title>
              <entry><substanceAdministration negationInd="TRUE">
                <statusCode code="completed"/>
                <doseQuantity value="0.5"/>
                <consumable><manufacturedProduct><manufacturedMaterial>
                  <code code="140" codeSystem="2.16.840.1.113883.12.292" displayName="Influenza"/>
                </manufacturedMaterial></manufacturedProduct></consumable>
                <performer><assignedEntity><assignedPerson>
                  <name><prefix>Dr.</prefix><given>Robert</given><family>Sterling</family><suffix>MD</suffix></name>
                </assignedPerson></assignedEntity></performer>
                <entryRelationship typeCode="RSON"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.53"/>
                  <code code="PATOBJ" codeSystem="2.16.840.1.113883.5.8" displayName="Patient Objection"/>
                </observation></entryRelationship>
              </substanceAdministration></entry>
            </section></component>
            <component><section>
              <code code="46240-8" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Encounters</title>
              <entry><encounter>
                <code code="99213" codeSystem="2.16.840.1.113883.6.12" displayName="Office Visit"/>
                <dischargeDispositionCode code="01" displayName="Home"/>
                <performer><assignedEntity><assignedPerson>
                  <name><prefix>Dr.</prefix><given>Robert</given><family>Sterling</family><suffix>MD</suffix></name>
                </assignedPerson></assignedEntity></performer>
                <entryRelationship typeCode="SUBJ"><act>
                  <templateId root="2.16.840.1.113883.10.20.22.4.80"/>
                  <code code="29308-4" codeSystem="2.16.840.1.113883.6.1" displayName="Diagnosis"/>
                  <entryRelationship typeCode="SUBJ"><observation>
                    <templateId root="2.16.840.1.113883.10.20.22.4.4"/>
                    <code code="282291009" displayName="Diagnosis"/>
                    <value xsi:type="CD" code="44054006" displayName="Type 2 Diabetes"/>
                  </observation></entryRelationship>
                </act></entryRelationship>
              </encounter></entry>
            </section></component>
            <component><section>
              <code code="47519-4" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Procedures</title>
              <entry><procedure>
                <code code="44970" codeSystem="2.16.840.1.113883.6.12" displayName="Appendectomy"/>
                <performer><assignedEntity><assignedPerson>
                  <name><prefix>Dr.</prefix><given>Robert</given><family>Sterling</family><suffix>MD</suffix></name>
                </assignedPerson></assignedEntity></performer>
              </procedure></entry>
            </section></component>
            <component><section>
              <code code="29762-2" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Social History</title>
              <entry><observation>
                <templateId root="2.16.840.1.113883.10.20.22.4.78"/>
                <code code="72166-2" displayName="Tobacco smoking status"/>
                <value xsi:type="CD" code="266919005" displayName="Never smoker"/>
              </observation></entry>
              <entry><observation>
                <code code="ASSERTION" codeSystem="2.16.840.1.113883.5.4"/>
                <value xsi:type="CD" code="228273003" displayName="Alcohol intake"/>
              </observation></entry>
            </section></component>
            <component><section>
              <code code="11450-4" codeSystem="2.16.840.1.113883.6.1"/>
              <title>Problems</title>
              <entry><observation>
                <statusCode code="active"/>
                <value xsi:type="CD" code="59621000" displayName="Hypertension"/>
                <entryRelationship typeCode="REFR"><observation>
                  <templateId root="2.16.840.1.113883.10.20.22.4.60"/>
                  <code code="OTHER"/>
                  <value xsi:type="CD" code="RESOLVED_WRONG" displayName="Wrong Status OID"/>
                </observation></entryRelationship>
              </observation></entry>
            </section></component>
          </structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)

        # medications_administered included in summary
        self.assertEqual(data["summary"]["counts"]["medications"], 1)
        med = data["sections"]["medications_administered"]["entries"][0]
        self.assertEqual(med["dose"]["formatted"], "2")
        self.assertEqual(med["rate"]["value"], "²")
        self.assertIsNotNone(med["schedule"])
        self.assertEqual(med["effective_times"], ["2023-05-14T12:00:00"])
        self.assertEqual(med["indication"]["display_name"], "Diabetes")
        self.assertEqual(med["performer"]["name"], "Dr. Robert Sterling MD")

        # immunizations
        imm = data["sections"]["immunizations"]["entries"][0]
        self.assertTrue(imm["negated"])
        self.assertEqual(imm["dose"]["formatted"], "0.5")
        self.assertEqual(imm["refusal_reason"]["code"], "PATOBJ")
        self.assertEqual(imm["performer"]["name"], "Dr. Robert Sterling MD")

        # encounters
        enc = data["sections"]["encounters"]["entries"][0]
        self.assertEqual(enc["discharge_disposition"]["code"], "01")
        self.assertEqual(enc["performers"][0]["name"], "Dr. Robert Sterling MD")
        self.assertEqual(enc["diagnoses"][0]["value"]["display_name"], "Type 2 Diabetes")

        # procedures
        proc = data["sections"]["procedures"]["entries"][0]
        self.assertEqual(proc["performers"][0]["name"], "Dr. Robert Sterling MD")

        # social history smoking_status not overwritten by unrelated ASSERTION
        self.assertEqual(data["sections"]["social_history"]["smoking_status"]["status"]["display_name"], "Never smoker")

        # problems .4.60 did not collide with Problem Status .4.6
        self.assertEqual(data["sections"]["problems"]["entries"][0]["status"], "active")

    def test_nested_subsections_and_per_section_ref_scoping_and_api_kwargs(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <component><structuredBody>
            <component><section>
              <code code="11450-4"/>
              <title>Problems</title>
              <text><paragraph ID="ref1">First Section Ref</paragraph></text>
              <entry><observation><value xsi:type="CD" nullFlavor="OTH"><originalText><reference value="#ref1"/></originalText></value></observation></entry>
              <component><section>
                <code code="48765-2"/>
                <title>Nested Allergies</title>
                <text><paragraph ID="ref1">Second Section Ref</paragraph></text>
                <entry><observation>
                  <participant typeCode="CSM"><participantRole><playingEntity>
                    <code nullFlavor="OTH"><originalText><reference value="#ref1"/></originalText></code>
                  </playingEntity></participantRole></participant>
                </observation></entry>
              </section></component>
            </section></component>
          </structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        self.assertEqual(data["sections"]["problems"]["entries"][0]["problem"]["display_name"], "First Section Ref")
        self.assertEqual(data["sections"]["allergies"]["entries"][0]["substance"]["display_name"], "Second Section Ref")

        filtered = parse_ccda(
            xml,
            include_narrative=False,
            include_raw_tables=False,
            include_all_sections_list=False,
            sections_filter=["allergies"],
        )
        self.assertNotIn("all_sections", filtered)
        self.assertEqual(list(filtered["sections"].keys()), ["allergies"])
        self.assertNotIn("narrative", filtered["sections"]["allergies"])
        self.assertNotIn("tables", filtered["sections"]["allergies"])
        self.assertEqual(filtered["summary"]["counts"]["problems"], 0)
        self.assertEqual(filtered["summary"]["counts"]["allergies"], 1)


class TestDuplicateSectionsAndVisualizer(unittest.TestCase):
    def test_duplicate_canonical_sections_csv_and_visualizer(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <title>Dup Sections</title>
          <effectiveTime value="20230514"/>
          <componentOf><encompassingEncounter>
            <code code="IMP" displayName="Inpatient"/>
            <effectiveTime value="20230514"/>
          </encompassingEncounter></componentOf>
          <component><structuredBody>
            <component><section>
              <code code="11450-4"/>
              <title>Problems 1</title>
              <entry><observation><value xsi:type="CD" code="44054006" displayName="Diabetes"/></observation></entry>
            </section></component>
            <component><section>
              <code code="11450-4"/>
              <title>Problems 2</title>
              <entry><observation><value xsi:type="CD" code="59621000" displayName="Hypertension"/></observation></entry>
            </section></component>
            <component><section>
              <code code="30954-2"/>
              <title>Results</title>
              <entry><observation>
                <code code="94500-6" displayName="SARS-CoV-2 PCR"/>
                <value xsi:type="BL" value="true"/>
              </observation></entry>
              <entry><observation>
                <code code="5778-6" displayName="Urine Color"/>
                <value xsi:type="ST">Yellow</value>
              </observation></entry>
            </section></component>
          </structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        self.assertIsInstance(data["sections"]["problems"], list)
        self.assertEqual(data["summary"]["counts"]["problems"], 2)

        with tempfile.TemporaryDirectory() as td:
            cli.export_to_csv(data, td)
            with open(os.path.join(td, "problems.csv"), "r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)

        rec = viz.build_document_record(data, xml, "dup.xml")
        self.assertEqual(rec["counts"]["problems"], 2)
        # Point encompassingEncounter.effective_time string works cleanly
        enc_prov = [p for p in rec["provenance_records"] if p["role"] == "Encompassing Encounter"]
        self.assertEqual(enc_prov[0]["timestamp"], "2023-05-14")
        # Boolean lab must NOT be plotted as numeric biomarker
        self.assertEqual(rec["quantitative_metrics"], [])
        # Qualitative / boolean labs must NOT render as "None"
        obs_vals = {r["name"]: r["value"] for r in rec["clinical_tables"]["observations"]}
        self.assertEqual(obs_vals["SARS-CoV-2 PCR"], "True")
        self.assertEqual(obs_vals["Urine Color"], "Yellow")

    def test_medication_pivl_point_value_and_non_dict_schedule_no_crash(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <title>PIVL Edge</title>
          <effectiveTime value="20230514"/>
          <component><structuredBody><component><section>
            <code code="10160-0"/>
            <title>Medications</title>
            <entry><substanceAdministration>
              <statusCode code="active"/>
              <effectiveTime xsi:type="PIVL_TS" value="20230514"/>
              <consumable><manufacturedProduct><manufacturedMaterial>
                <code code="860975" displayName="Metformin"/>
              </manufacturedMaterial></manufacturedProduct></consumable>
            </substanceAdministration></entry>
          </section></component></structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        med_entry = data["sections"]["medications"]["entries"][0]
        self.assertIsNone(med_entry["schedule"])
        self.assertEqual(med_entry["effective_times"], ["2023-05-14"])

        # Downstream CSV export and visualizer must also tolerate non-dict schedule / period: None
        external_data = {
            "document_meta": {"title": "External JSON"},
            "patient": {"name": {"full_name": "Test"}},
            "sections": {
                "medications": {
                    "entries": [
                        {"medication": {"display_name": "Med A"}, "schedule": "q12h"},
                        {"medication": {"display_name": "Med B"}, "schedule": {"period": None}},
                    ]
                }
            },
        }
        with tempfile.TemporaryDirectory() as td:
            cli.export_to_csv(external_data, td)
            with open(os.path.join(td, "medications.csv"), "r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["Schedule"] for r in rows], ["q12h", ""])

        rec = viz.build_document_record(external_data, xml, "ext.xml")
        self.assertEqual([r["schedule"] for r in rec["clinical_tables"]["medications"]], ["q12h", "-"])

    def test_patient_dashboard_isolation_title_and_script_escaping(self):
        data = {
            "document_meta": {
                "title": "Isolated Doc",
                "effective_time": "2023-05-14",
                "template_ids": ["2.16.840.1.113883.10.20.22.1.15"],  # Care Plan, NOT .1.1
            },
            "patient": {"name": {"full_name": "Bob <!-- <script> --> \u2028\u2029"}},
            "sections": {},
        }
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True):
            html_out = generate_patient_dashboard_html(data, title="Custom Report Title")

        self.assertIn("<title>Custom Report Title</title>", html_out)
        # Must NOT embed Eleanor Vance / sample_1 when raw_input omitted
        self.assertNotIn("Eleanor Vance", html_out)
        self.assertNotIn("sample_1_continuity_of_care_document.xml", html_out)
        # Script bundle must escape <!--, -->, U+2028, U+2029
        m = re.search(r'<script id="ccda-data-bundle"[^>]*>(.*?)</script>', html_out, re.S)
        self.assertIsNotNone(m)
        bundle_raw = m.group(1)
        self.assertNotIn("<!--", bundle_raw)
        self.assertNotIn("-->", bundle_raw)
        self.assertNotIn("\u2028", bundle_raw)
        self.assertNotIn("\u2029", bundle_raw)
        bundle = json.loads(bundle_raw)
        self.assertEqual(len(bundle["documents"]), 1)
        # OID .1.15 must NOT satisfy US Realm Header .1.1
        us_realm = bundle["documents"][0]["validation_records"][0]
        self.assertEqual(us_realm["status"], "WARN")

    def test_detect_host_system_theme_env_isolation(self):
        viz._GSETTINGS_THEME_CACHE.clear()
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as empty_home:
            with open(os.path.join(td, "kdeglobals"), "w", encoding="utf-8") as kf:
                kf.write("[General]\nColorScheme=BreezeDark\n")

            cases = (
                ({"GTK_THEME": "Adwaita:light"}, "light"),
                ({"COLORFGBG": "0;15"}, "light"),
                ({"COLORFGBG": "15;0"}, "dark"),
                # Non-ASCII digit in COLORFGBG must not crash and must fall through to KDE config
                ({"COLORFGBG": "0;²", "XDG_CONFIG_HOME": td}, "dark"),
                ({"XDG_CONFIG_HOME": td}, "dark"),
                # Headless Linux (no DISPLAY/WAYLAND_DISPLAY/DBUS, isolated HOME) must not spawn gsettings
                ({"HOME": empty_home}, "light"),
            )
            for env_vars, expected in cases:
                with self.subTest(env=env_vars), mock.patch.object(
                    viz.sys, "platform", "linux"
                ), mock.patch.dict(os.environ, env_vars, clear=True), mock.patch.object(
                    viz.subprocess, "run", side_effect=AssertionError("gsettings must not be called")
                ):
                    self.assertEqual(viz.detect_host_system_theme(), expected)

    def test_visualizer_interval_dates_and_non_numeric_vitals_and_one_sided_refs(self):
        xml = """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
          <title>Edge Dates</title>
          <effectiveTime value="20230514"/>
          <component><structuredBody>
            <component><section>
              <code code="8716-3"/>
              <title>Vital Signs</title>
              <entry><observation>
                <code code="8867-4" displayName="Heart Rate"/>
                <effectiveTime><low value="20230514"/><high nullFlavor="UNK"/></effectiveTime>
                <value xsi:type="PQ" value="NaN"/>
              </observation></entry>
            </section></component>
            <component><section>
              <code code="30954-2"/>
              <title>Results</title>
              <entry><observation>
                <code code="2093-3" displayName="Cholesterol"/>
                <effectiveTime><low nullFlavor="UNK"/><high value="20230514"/></effectiveTime>
                <value xsi:type="PQ" value="180" unit="mg/dL"/>
                <referenceRange><observationRange>
                  <value xsi:type="IVL_PQ"><high value="200" unit="mg/dL"/></value>
                </observationRange></referenceRange>
              </observation></entry>
            </section></component>
            <component><section>
              <code code="47519-4"/>
              <title>Procedures</title>
              <entry><procedure>
                <code code="44970" displayName="Appendectomy"/>
                <effectiveTime><low value="20230510"/><high value="20230511"/></effectiveTime>
              </procedure></entry>
            </section></component>
            <component><section>
              <code code="11369-6"/>
              <title>Immunizations</title>
              <entry><substanceAdministration>
                <effectiveTime nullFlavor="UNK"/>
                <consumable><manufacturedProduct><manufacturedMaterial>
                  <code code="140" displayName="Influenza"/>
                </manufacturedMaterial></manufacturedProduct></consumable>
              </substanceAdministration></entry>
            </section></component>
          </structuredBody></component>
        </ClinicalDocument>"""
        data = parse_ccda(xml)
        rec = viz.build_document_record(data, xml, "edge.xml")

        # All table dates & graph node details must be clean strings, never dicts or Python dict reprs
        for tab_rows in rec["clinical_tables"].values():
            for row in tab_rows:
                for val in row.values():
                    self.assertNotIsInstance(val, dict)
                    self.assertNotIn("{'", str(val))
        for node in rec["relationship_graph"]["nodes"]:
            self.assertNotIn("{'", node["detail"])

        obs_by_name = {r["name"]: r for r in rec["clinical_tables"]["observations"]}
        self.assertIn("Heart Rate", obs_by_name)
        self.assertEqual(obs_by_name["Heart Rate"]["value"], "NaN")
        self.assertEqual(obs_by_name["Heart Rate"]["date"], "2023-05-14")
        self.assertEqual(obs_by_name["Cholesterol"]["range"], "<= 200.0 mg/dL")
        self.assertEqual(obs_by_name["Cholesterol"]["date"], "2023-05-14")
        act_by_name = {r["name"]: r for r in rec["clinical_tables"]["activities"]}
        self.assertEqual(act_by_name["Appendectomy"]["date"], "2023-05-10")
        self.assertEqual(act_by_name["Influenza"]["date"], "UNK")

        # Also verify CSV export produces clean formatted reference range and dates (no dict reprs)
        with tempfile.TemporaryDirectory() as td:
            cli.export_to_csv(data, td)
            with open(os.path.join(td, "lab_results.csv"), "r", encoding="utf-8") as f:
                lab_rows = list(csv.DictReader(f))
            self.assertEqual(lab_rows[0]["Reference Range"], "<= 200.0 mg/dL")
            self.assertEqual(lab_rows[0]["Date"], "2023-05-14")
            with open(os.path.join(td, "vital_signs.csv"), "r", encoding="utf-8") as f:
                vital_rows = list(csv.DictReader(f))
            self.assertEqual(vital_rows[0]["Date"], "2023-05-14")


@unittest.skipUnless(shutil.which("node"), "Node.js required for browser JS regression checks")
class TestDashboardBrowserJS(unittest.TestCase):
    def test_client_upload_isolation_highlight_and_svg_xss(self):
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True):
            html_out = generate_workspace_dashboard_html(REPO_ROOT)

        m_bundle = re.search(r'<script id="ccda-data-bundle"[^>]*>(.*?)</script>', html_out, re.S)
        scripts = re.findall(r"<script>(.*?)</script>", html_out, re.S)
        self.assertIsNotNone(m_bundle)
        self.assertTrue(scripts)

        bundle_json = m_bundle.group(1)
        engine_js = scripts[-1]

        # Run real dashboard JS inside a lightweight DOM harness in Node.js
        node_harness = r"""
const fs = require("fs");
const vm = require("vm");
const bundleText = fs.readFileSync(process.argv[2], "utf8");
const engineCode = fs.readFileSync(process.argv[3], "utf8");

const elements = {};
function makeEl(id) {
  const classes = new Set();
  const listeners = {};
  const el = {
    id: id || "",
    textContent: "",
    innerHTML: "",
    value: "",
    style: {},
    attrs: {},
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
      toggle: (c, force) => { if (force === undefined) { classes.has(c) ? classes.delete(c) : classes.add(c); } else if (force) classes.add(c); else classes.delete(c); }
    },
    setAttribute: (k, v) => { el.attrs[k] = String(v); },
    getAttribute: (k) => el.attrs[k] || null,
    removeAttribute: (k) => { delete el.attrs[k]; },
    addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
    dispatch: (ev, obj) => { (listeners[ev] || []).forEach(fn => fn(obj)); },
    querySelector: () => makeEl(),
    querySelectorAll: () => [],
    getBoundingClientRect: () => ({ left: 0, right: 680, top: 0, bottom: 310, width: 680, height: 310 }),
    click: () => {}
  };
  return el;
}
function getEl(id) {
  if (!elements[id]) elements[id] = makeEl(id);
  return elements[id];
}
getEl("ccda-data-bundle").textContent = bundleText;
getEl("theme-btn-light").setAttribute("data-theme-mode", "light");
getEl("theme-btn-dark").setAttribute("data-theme-mode", "dark");
getEl("theme-btn-system").setAttribute("data-theme-mode", "system");
const xmlCodeEl = makeEl("xml-code");
const jsonCodeEl = makeEl("json-code");

const docListeners = {};
const storedPrefs = {};
let throwStorage = false;
const mqlListeners = [];
const mqlMock = {
  matches: false,
  media: "(prefers-color-scheme: dark)",
  addEventListener: (ev, fn) => { if (ev === "change") mqlListeners.push(fn); }
};
const sandbox = {
  console,
  setTimeout: () => 0,
  clearTimeout: () => {},
  requestAnimationFrame: () => 0,
  URL,
  URLSearchParams,
  localStorage: {
    getItem: (k) => { if (throwStorage) throw new Error("blocked"); return Object.prototype.hasOwnProperty.call(storedPrefs, k) ? storedPrefs[k] : null; },
    setItem: (k, v) => { if (throwStorage) throw new Error("blocked"); storedPrefs[k] = String(v); }
  },
  navigator: { clipboard: { writeText: () => Promise.reject(new Error("denied")) } },
  window: {
    location: { protocol: "file:", href: "file:///dashboard.html", origin: "null", search: "" },
    addEventListener: () => {},
    matchMedia: () => mqlMock
  },
  document: {
    documentElement: makeEl("html"),
    getElementById: getEl,
    querySelector: (sel) => {
      if (sel === "#xml-code-pre code") return xmlCodeEl;
      if (sel === "#json-code-pre code") return jsonCodeEl;
      return makeEl(sel);
    },
    querySelectorAll: () => [],
    addEventListener: (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); }
  },
  DOMParser: class {
    parseFromString(str) {
      const malformed = str.includes("<broken");
      return {
        documentElement: { localName: malformed ? "parsererror" : "ClinicalDocument", tagName: malformed ? "parsererror" : "ClinicalDocument" },
        getElementsByTagName: (tag) => {
          if (tag === "parsererror") return malformed ? [{}] : [];
          if (tag === "title") return [{ textContent: "Patient B XML Title" }];
          if (tag === "given") return [{ textContent: "Alice" }];
          if (tag === "family") return [{ textContent: "Beta" }];
          if (tag === "name") return [{
            textContent: "Alice Beta",
            getElementsByTagName: (t) => t === "given" ? [{ textContent: "Alice" }] : (t === "family" ? [{ textContent: "Beta" }] : [])
          }];
          if (tag === "patient" || tag === "patientRole") {
            return [{
              getElementsByTagName: (t) => {
                if (t === "patient") return [{ getElementsByTagName: (x) => x === "name" ? [{ textContent: "Alice Beta", getElementsByTagName: () => [] }] : [] }];
                if (t === "name") return [{ textContent: "Alice Beta", getElementsByTagName: () => [] }];
                if (t === "birthTime") return [{ getAttribute: () => "19900101" }];
                if (t === "administrativeGenderCode") return [{ getAttribute: (a) => a === "displayName" ? "Female" : "F" }];
                if (t === "id") return [{ getAttribute: () => "MRN-BETA" }];
                return [];
              }
            }];
          }
          if (tag === "code") return [{ getAttribute: (a) => a === "code" ? "34133-9" : "CCD" }];
          if (tag === "effectiveTime") return [];
          if (tag === "section") return [];
          return [];
        },
        getElementsByTagNameNS: (_ns, tag) => (tag === "parsererror" && malformed) ? [{}] : []
      };
    }
  },
  FileReader: class {
    readAsText(file) {
      this.onload({ target: { result: file._content } });
    }
  }
};
sandbox.window.document = sandbox.document;
vm.createContext(sandbox);
// Expose internal helpers only via test hooks
const instrumented = engineCode.replace(
  'document.addEventListener("DOMContentLoaded"',
  'window.__TEST__ = { parseUploadedFile, highlightRawText, getActiveDoc, isAllowedSseEndpoint, state, renderMappingInspector }; document.addEventListener("DOMContentLoaded"'
);
vm.runInContext(instrumented, sandbox);
(docListeners["DOMContentLoaded"] || []).forEach(fn => fn());

const initialDoc = sandbox.window.__TEST__.getActiveDoc();
if (initialDoc.clinical_tables.medications.length === 0) {
  throw new Error("Expected initial sample_1 doc to have medications");
}

// 1. Upload Patient B JSON -> must NOT inherit Patient A medications/allergies/validation/charts
sandbox.window.__TEST__.parseUploadedFile("patient_b.json", JSON.stringify({
  document_meta: { title: "Patient B Summary" },
  patient: { name: { full_name: "Patient B" }, birth_time: "1991-02-02" },
  sections: {}
}));
const docB = sandbox.window.__TEST__.getActiveDoc();
if (docB.patient_name !== "Patient B") throw new Error("Wrong patient_name");
if (docB.clinical_tables.medications.length !== 0) throw new Error("Cross-patient medication leak in JSON upload");
if (docB.clinical_tables.allergies.length !== 0) throw new Error("Cross-patient allergy leak in JSON upload");
if (docB.quantitative_metrics.length !== 0) throw new Error("Cross-patient chart leak in JSON upload");
if (docB.validation_records.length !== 0) throw new Error("Cross-patient validation leak in JSON upload");

// 2. Upload Patient C XML -> must NOT inherit Patient A data or doc_date
sandbox.window.__TEST__.parseUploadedFile("patient_c.xml", "<ClinicalDocument><title>Patient B XML Title</title></ClinicalDocument>");
const docC = sandbox.window.__TEST__.getActiveDoc();
if (docC.clinical_tables.medications.length !== 0) throw new Error("Cross-patient medication leak in XML upload");
if (docC.doc_date !== "Unspecified") throw new Error("Doc date leaked: " + docC.doc_date);

// 3. Malformed XML & non-object JSON via fileInput must show upload error banner instead of silent swallow
const fileInput = getEl("local-file-input");
fileInput.dispatch("change", { target: { files: [{ name: "bad.xml", _content: "<broken" }], value: "bad.xml" } });
const banner = getEl("upload-error-banner");
if (banner.classList.contains("hidden") || !banner.textContent.includes("Malformed XML")) {
  throw new Error("Expected visible error banner for malformed XML, got: " + banner.textContent);
}
fileInput.dispatch("change", { target: { files: [{ name: "bad.json", _content: "[]" }], value: "bad.json" } });
if (banner.classList.contains("hidden") || !banner.textContent.includes("C-CDA object")) {
  throw new Error("Expected visible error banner for array JSON, got: " + banner.textContent);
}

// 4. highlightRawText must NOT corrupt HTML entities on query="lt" or "amp"
const hl = sandbox.window.__TEST__.highlightRawText("<ClinicalDocument>salt &amp; lt</ClinicalDocument>", "lt");
if (hl.includes("&<mark") || !hl.startsWith("&lt;ClinicalDocument&gt;sa<mark class=\"search-hit\">lt</mark>")) {
  throw new Error("Entity corruption in highlightRawText: " + hl);
}

// 5. renderRelationshipNodeMap SVG XSS sanitization via applyLiveDashboardUpdate
sandbox.window.applyLiveDashboardUpdate({
  key: "xss_doc",
  filename: "xss.xml",
  patient_name: "XSS Test",
  doc_title: "XSS",
  doc_loinc: "34133-9",
  doc_loinc_name: "CCD",
  conformance: "PASS",
  warn_count: 0,
  crit_count: 0,
  null_flavor_count: 0,
  section_count: 0,
  total_resolved_codes: 0,
  counts: { allergies: 0, medications: 0, problems: 0, vitals: 0, labs: 0, procedures: 0, immunizations: 0, encounters: 0 },
  code_systems: [],
  heatmap: { rows: [], cols: [], cells: [] },
  validation_records: [],
  provenance_records: [],
  quantitative_metrics: [],
  active_molecules: ["ccda_schema_topology"],
  clinical_tables: { medications: [], allergies: [], problems: [], observations: [], activities: [] },
  relationship_graph: {
    nodes: [{ id: "n1", label: "<img src=x onerror=alert(1)>", sublabel: "sub", ring: 0, x: "0\" onload=\"alert(1)", y: 0, color: "\" onload=\"alert(1)", detail: "ok" }],
    edges: [{ source: "n1", target: "n1", color: "\" onclick=\"alert(1)", kind: "X" }]
  }
});
const svgHtml = getEl("relationship-map-svg").innerHTML;
if (svgHtml.includes("onload=") || svgHtml.includes("onclick=") || svgHtml.includes("<img")) {
  throw new Error("SVG XSS vector escaped sanitization: " + svgHtml);
}

// 6. Theme selector switching, aria-pressed, .active class, localStorage guard, and live matchMedia change listener
const assert = require("assert");
const rootEl = sandbox.document.documentElement;
assert.strictEqual(rootEl.getAttribute("data-theme"), "light");
assert.strictEqual(getEl("theme-btn-system").getAttribute("aria-pressed"), "true");
assert.strictEqual(getEl("theme-btn-system").classList.contains("active"), true);
mqlMock.matches = true;
mqlListeners.forEach(fn => fn({ matches: true }));
assert.strictEqual(rootEl.getAttribute("data-theme"), "dark");

getEl("theme-btn-light").dispatch("click");
assert.strictEqual(rootEl.getAttribute("data-theme"), "light");
assert.strictEqual(getEl("theme-btn-light").getAttribute("aria-pressed"), "true");
assert.strictEqual(getEl("theme-btn-light").classList.contains("active"), true);
assert.strictEqual(getEl("theme-btn-system").getAttribute("aria-pressed"), "false");
assert.strictEqual(getEl("theme-btn-system").classList.contains("active"), false);
assert.strictEqual(storedPrefs["ccda-dashboard-theme-mode"], "light");

// Live OS matchMedia change must be ignored while an explicit theme mode is selected
mqlMock.matches = true;
mqlListeners.forEach(fn => fn({ matches: true }));
assert.strictEqual(rootEl.getAttribute("data-theme"), "light");

throwStorage = true;
getEl("theme-btn-dark").dispatch("click");
assert.strictEqual(rootEl.getAttribute("data-theme"), "dark");
assert.strictEqual(getEl("theme-btn-dark").getAttribute("aria-pressed"), "true");
assert.strictEqual(getEl("theme-btn-dark").classList.contains("active"), true);
assert.strictEqual(getEl("theme-btn-light").getAttribute("aria-pressed"), "false");
assert.strictEqual(getEl("theme-btn-light").classList.contains("active"), false);

getEl("theme-btn-system").dispatch("click");
mqlMock.matches = false;
mqlListeners.forEach(fn => fn({ matches: false }));
assert.strictEqual(rootEl.getAttribute("data-theme"), "light");
assert.strictEqual(getEl("theme-btn-system").getAttribute("aria-pressed"), "true");
assert.strictEqual(getEl("theme-btn-system").classList.contains("active"), true);

// 7. SSE endpoint allowlist must reject cross-origin/non-http URLs and allow same-origin/loopback
const isAllowedSse = sandbox.window.__TEST__.isAllowedSseEndpoint;
assert.strictEqual(isAllowedSse("https://evil.attacker/events", false), false);
assert.strictEqual(isAllowedSse("javascript:alert(1)", false), false);
assert.strictEqual(isAllowedSse("/events", false), false);
assert.strictEqual(isAllowedSse("http://127.0.0.1:8765/events", false), true);
assert.strictEqual(isAllowedSse("http://localhost:8765/events", false), true);
sandbox.window.location = { protocol: "https:", href: "https://app.example/dashboard.html", origin: "https://app.example", search: "" };
assert.strictEqual(isAllowedSse("/events", true), true);
assert.strictEqual(isAllowedSse("https://app.example/custom-events", true), true);
assert.strictEqual(isAllowedSse("https://evil.attacker/events", true), false);

// 8. Uploaded JSON with procedures/encounters & interval dates populates activities without [object Object]
sandbox.window.__TEST__.parseUploadedFile("patient_d.json", JSON.stringify({
  document_meta: { title: "Patient D" },
  patient: { name: { full_name: "Patient D" } },
  sections: {
    procedures: { entries: [{ procedure: { display_name: "Appendectomy", code: "44970" }, date: { low: "2023-09-10" } }] },
    vital_signs: { panels: [{ measurements: [{ vital_sign: { display_name: "HR", code: "8867-4" }, value: { value: 72, unit: "/min", formatted: "72 /min" }, date: { low: "2023-09-10" } }] }] }
  }
}));
const docD = sandbox.window.__TEST__.getActiveDoc();
assert.strictEqual(docD.clinical_tables.activities.length, 1);
assert.strictEqual(docD.clinical_tables.activities[0].date, "2023-09-10");
assert.strictEqual(docD.clinical_tables.observations.length, 1);
assert.strictEqual(docD.clinical_tables.observations[0].date, "2023-09-10");

// 9. applyLiveDashboardUpdate reconciles activeDocKey when current doc is removed & resets chart readouts
getEl("quant-chart-readout").textContent = "Stale Patient A Value";
getEl("heatmap-readout").textContent = "Stale Heatmap Cell";
sandbox.window.applyLiveDashboardUpdate({ documents: [initialDoc] });
assert.strictEqual(sandbox.window.__TEST__.state.activeDocKey, initialDoc.key);
assert.ok(!getEl("quant-chart-readout").textContent.includes("Stale Patient A"));
assert.ok(!getEl("heatmap-readout").textContent.includes("Stale Heatmap"));

// 10. Terminology Matrix tab updates and clears search-hit-badge
sandbox.window.__TEST__.state.mapTab = "vocabulary_matrix";
sandbox.window.__TEST__.state.searchQuery = "LOINC";
sandbox.window.__TEST__.renderMappingInspector();
assert.strictEqual(getEl("search-hit-badge").classList.contains("hidden"), false);
sandbox.window.__TEST__.state.searchQuery = "";
sandbox.window.__TEST__.renderMappingInspector();
assert.strictEqual(getEl("search-hit-badge").classList.contains("hidden"), true);

console.log("NODE_JS_TESTS_OK");
"""
        with tempfile.TemporaryDirectory() as td:
            bpath = os.path.join(td, "bundle.json")
            epath = os.path.join(td, "engine.js")
            hpath = os.path.join(td, "harness.js")
            with open(bpath, "w", encoding="utf-8") as f:
                f.write(bundle_json)
            with open(epath, "w", encoding="utf-8") as f:
                f.write(engine_js)
            with open(hpath, "w", encoding="utf-8") as f:
                f.write(node_harness)

            proc = subprocess.run(
                ["node", hpath, bpath, epath],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node JS test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
            self.assertIn("NODE_JS_TESTS_OK", proc.stdout)


class TestCLIAndScripts(unittest.TestCase):
    def test_cli_fail_closed_sections_and_sync_and_csv_stdout(self):
        sample_1 = os.path.join(SAMPLES_DIR, "sample_1_continuity_of_care_document.xml")
        sample_2 = os.path.join(SAMPLES_DIR, "sample_2_discharge_summary.xml")

        # Empty/whitespace --sections fails closed
        self.assertEqual(cli.main([sample_1, "--sections", " , "]), 1)
        # Unknown --sections fails closed
        self.assertEqual(cli.main([sample_1, "--sections", "nonexistent_foo"]), 1)

        with tempfile.TemporaryDirectory() as td:
            out_json = os.path.join(td, "filtered.json")
            rc = cli.main([sample_1, "--sections", "allergies", "--no-narrative", "--no-tables", "-o", out_json])
            self.assertEqual(rc, 0)
            with open(out_json, "r", encoding="utf-8") as f:
                filtered = json.load(f)
            self.assertEqual(list(filtered["sections"].keys()), ["allergies"])
            self.assertEqual([s["section_type"] for s in filtered["all_sections"]], ["allergies"])
            self.assertEqual(filtered["summary"]["available_sections"], ["allergies"])
            self.assertEqual(filtered["summary"]["counts"]["medications"], 0)
            self.assertNotIn("narrative", filtered["sections"]["allergies"])
            self.assertNotIn("tables", filtered["sections"]["allergies"])

            # --csv-export must NOT dump raw JSON to stdout, and must populate Severity & sample_2 meds/problems
            csv_dir = os.path.join(td, "csv_out")
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                rc_csv = cli.main([sample_2, "--csv-export", csv_dir])
            self.assertEqual(rc_csv, 0)
            self.assertNotIn('"document_meta"', buf.getvalue())
            self.assertTrue(os.path.isfile(os.path.join(csv_dir, "medications.csv")))
            self.assertTrue(os.path.isfile(os.path.join(csv_dir, "problems.csv")))
            with open(os.path.join(csv_dir, "allergies.csv"), "r", encoding="utf-8") as f:
                allergy_rows = list(csv.DictReader(f))
            self.assertTrue(any(r["Severity"] for r in allergy_rows))
            with open(os.path.join(csv_dir, "lab_results.csv"), "r", encoding="utf-8") as f:
                lab_rows = list(csv.DictReader(f))
            self.assertEqual(lab_rows[0]["Reference Range"], "4.0 - 11.0 10*3/uL")
            self.assertFalse(any("{" in r["Reference Range"] for r in lab_rows))

            # --mapping-dashboard pointing at a directory fails cleanly with exit code 1
            self.assertEqual(cli.main(["--mapping-dashboard", td]), 1)

            # UTF-16 XML file decodes cleanly into HTML report (no replacement chars)
            utf16_xml = os.path.join(td, "utf16_doc.xml")
            with open(utf16_xml, "wb") as f:
                f.write('<?xml version="1.0" encoding="UTF-16"?><ClinicalDocument><title>UTF16 Report</title></ClinicalDocument>'.encode("utf-16"))
            utf16_html = os.path.join(td, "utf16_report.html")
            with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True):
                self.assertEqual(cli.main([utf16_xml, "--html-report", utf16_html]), 0)
            with open(utf16_html, "r", encoding="utf-8") as f:
                report_content = f.read()
            self.assertIn("UTF16 Report", report_content)
            self.assertNotIn("\\ufffd", report_content)

    def test_cli_batch_exit_code_and_html_report_target(self):
        with tempfile.TemporaryDirectory() as td:
            in_dir = os.path.join(td, "in")
            out_dir = os.path.join(td, "out")
            os.makedirs(in_dir)
            with open(os.path.join(in_dir, "broken.xml"), "w", encoding="utf-8") as f:
                f.write("<ClinicalDocument><unclosed>")

            # 100% failure in batch mode must exit non-zero
            rc = cli.main([in_dir, "-o", out_dir])
            self.assertEqual(rc, 1)

            # Single valid file in batch dir honors explicit --html-report path
            os.remove(os.path.join(in_dir, "broken.xml"))
            shutil.copy(os.path.join(SAMPLES_DIR, "sample_1_continuity_of_care_document.xml"), os.path.join(in_dir, "s1.xml"))
            custom_html = os.path.join(td, "custom_reports", "report.html")
            with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True):
                rc_ok = cli.main([in_dir, "-o", out_dir, "--html-report", custom_html])
            self.assertEqual(rc_ok, 0)
            self.assertTrue(os.path.isfile(custom_html))

    def test_validate_ccda_parity_and_exact_oid(self):
        validate_mod = _load_script_module("validate_ccda", "validate_ccda.py")
        for fn in (
            "sample_1_continuity_of_care_document.xml",
            "sample_2_discharge_summary.xml",
            "sample_3_cardiology_referral_note.xml",
        ):
            res = validate_mod.validate_ccda_file(os.path.join(SAMPLES_DIR, fn))
            self.assertTrue(res["valid"], f"Expected {fn} valid, errors={res['errors']}")
            self.assertEqual(res["errors"], [])

        res4 = validate_mod.validate_ccda_file(os.path.join(SAMPLES_DIR, "sample_4_non_conforming_ccda.xml"))
        self.assertFalse(res4["valid"])
        self.assertGreaterEqual(len(res4["errors"]), 3)
        self.assertEqual(validate_mod.main([os.path.join(SAMPLES_DIR, "sample_4_non_conforming_ccda.xml")]), 1)

        # Prefix-colliding templateId .1.15 must NOT satisfy US Realm Header .1.1
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "careplan.xml")
            with open(p, "w", encoding="utf-8") as f:
                f.write(
                    '<ClinicalDocument xmlns="urn:hl7-org:v3">'
                    '<templateId root="2.16.840.1.113883.10.20.22.1.15"/>'
                    '<code code="52521-2"/>'
                    '<effectiveTime value="20230514"/>'
                    "<recordTarget><patientRole><patient><name>Test</name><birthTime value='19800101'/></patient></patientRole></recordTarget>"
                    "</ClinicalDocument>"
                )
            res_cp = validate_mod.validate_ccda_file(p)
            self.assertTrue(any("US Realm Header" in w for w in res_cp["warnings"]))

            # Directory path must report file-not-found/directory error, not XML Parsing Error
            res_dir = validate_mod.validate_ccda_file(td)
            self.assertFalse(res_dir["valid"])
            self.assertFalse(any("XML Parsing Error" in e for e in res_dir["errors"]))

    def test_generate_mapping_dashboard_snapshot_and_relpath(self):
        import threading
        import time
        from urllib import error as urlerror, request as urlrequest

        gen_mod = _load_script_module("generate_mapping_dashboard", "generate_mapping_dashboard.py")
        with tempfile.TemporaryDirectory() as td:
            for fn in ("a.xml", "b.ccda", "c.CDA", "ignore.txt"):
                with open(os.path.join(td, fn), "w", encoding="utf-8"):
                    pass
            snap = gen_mod.snapshot_mtimes(td)
            self.assertEqual(sorted(snap.keys()), ["a.xml", "b.ccda", "c.CDA"])

            # TOCTOU FileNotFoundError during getmtime is safely ignored
            with mock.patch("os.listdir", return_value=["vanished.xml"]), mock.patch(
                "os.path.getmtime", side_effect=FileNotFoundError
            ):
                self.assertEqual(gen_mod.snapshot_mtimes(td), {})

            with mock.patch("os.path.relpath", side_effect=ValueError("different drives")):
                self.assertEqual(gen_mod._safe_relpath("D:\\out.html", "C:\\repo"), "D:\\out.html")

            # serve_dashboard_sse honors stop_event and serves /dashboard.html?sse=off while rejecting /events-bad
            stop_ev = threading.Event()
            bound_port = []
            orig_cls = gen_mod.ThreadingHTTPServer

            class _CapturePortServer(orig_cls):
                def __init__(self, addr, handler_cls):
                    super().__init__((addr[0], 0), handler_cls)
                    bound_port.append(self.server_address[1])

            out_html = os.path.join(td, "served.html")
            with mock.patch.object(gen_mod, "ThreadingHTTPServer", _CapturePortServer), mock.patch.dict(
                os.environ, {"GTK_THEME": "Adwaita:light"}, clear=True
            ):
                t = threading.Thread(
                    target=gen_mod.serve_dashboard_sse,
                    args=(out_html,),
                    kwargs={"host": "127.0.0.1", "port": 0, "stop_event": stop_ev},
                    daemon=True,
                )
                t.start()
                try:
                    deadline = time.monotonic() + 5.0
                    while not bound_port and time.monotonic() < deadline:
                        t.join(0.05)
                    self.assertTrue(bound_port, "Server failed to bind")
                    port = bound_port[0]
                    no_proxy_opener = urlrequest.build_opener(urlrequest.ProxyHandler({}))
                    with no_proxy_opener.open(f"http://127.0.0.1:{port}/dashboard.html?sse=off", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        body = resp.read().decode("utf-8")
                        self.assertIn("HL7 C-CDA to JSON Mapping Matrix", body)
                    with self.assertRaises(urlerror.HTTPError) as http_ctx:
                        no_proxy_opener.open(f"http://127.0.0.1:{port}/events-bad", timeout=5)
                    self.assertEqual(http_ctx.exception.code, 404)
                finally:
                    stop_ev.set()
                    t.join(timeout=3.0)
                self.assertFalse(t.is_alive(), "serve_dashboard_sse did not exit when stop_event was set")

    def test_convert_all_samples_fail_closed(self):
        conv_mod = _load_script_module("convert_all_samples", "convert_all_samples.py")
        with mock.patch.object(conv_mod, "parse_ccda_file", side_effect=RuntimeError("boom")):
            self.assertEqual(conv_mod.main(), 1)


if __name__ == "__main__":
    unittest.main()
