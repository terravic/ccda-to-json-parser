"""
Canonical HL7 C-CDA R2.1 to JSON Transformation Specification,
Clinical Terminology OID Registry, and Deterministic 3D Pharmacotherapy
Molecular & Schema Structural Geometry Definitions.
"""

from typing import Any, Dict, List

VOCABULARY_REGISTRY: List[Dict[str, str]] = [
    {
        "key": "loinc",
        "name": "LOINC",
        "oid": "2.16.840.1.113883.6.1",
        "category": "Observations & Sections",
        "color_role": "teal",
        "hex": "#0D9488",
        "desc": "Logical Observation Identifiers Names and Codes for laboratory tests, vital signs, clinical document types, and section headings.",
    },
    {
        "key": "snomed",
        "name": "SNOMED CT",
        "oid": "2.16.840.1.113883.6.96",
        "category": "Clinical Findings",
        "color_role": "indigo",
        "hex": "#4F46E5",
        "desc": "Systematized Nomenclature of Medicine - Clinical Terms for conditions, diagnoses, allergic reactions, severities, and anatomical sites.",
    },
    {
        "key": "rxnorm",
        "name": "RxNorm",
        "oid": "2.16.840.1.113883.6.88",
        "category": "Medications & Allergens",
        "color_role": "emerald",
        "hex": "#059669",
        "desc": "National Library of Medicine normalized clinical drug nomenclature for active ingredients, dose forms, and strengths.",
    },
    {
        "key": "icd10",
        "name": "ICD-10-CM",
        "oid": "2.16.840.1.113883.6.90",
        "category": "Diagnosis Crosswalks",
        "color_role": "amber",
        "hex": "#D97706",
        "desc": "International Classification of Diseases, Tenth Revision, Clinical Modification translated from primary SNOMED CT problem entries.",
    },
    {
        "key": "cvx",
        "name": "CVX",
        "oid": "2.16.840.1.113883.12.292",
        "category": "Immunizations",
        "color_role": "indigo",
        "hex": "#4F46E5",
        "desc": "CDC Vaccine Administered code set identifying active and historical immunization products.",
    },
    {
        "key": "cpt",
        "name": "CPT-4",
        "oid": "2.16.840.1.113883.6.12",
        "category": "Procedures & Encounters",
        "color_role": "rose",
        "hex": "#E11D48",
        "desc": "Current Procedural Terminology codes for surgical interventions, diagnostic studies, and evaluation visits.",
    },
    {
        "key": "ucum",
        "name": "UCUM",
        "oid": "2.16.840.1.113883.6.8",
        "category": "Physical Units",
        "color_role": "teal",
        "hex": "#0D9488",
        "desc": "Unified Code for Units of Measure governing quantitative laboratory, vital sign, and medication dose magnitudes.",
    },
]


# 3D Molecular & Structural Geometry Library
# Semantic color mapping (DESIGN.md Section 5):
# - C / Backbone: #0D9488 (Vibrant Teal)
# - N / Heterocycle: #4F46E5 (Vivid Indigo)
# - O / Carboxyl / Hydroxyl: #E11D48 (Deep Rose)
# - S / Cl / F / Heteroatom: #D97706 (Energetic Amber)
# - Pharmacophore / Active Anchor: #059669 (Functional Emerald)
MOLECULAR_LIBRARY: Dict[str, Dict[str, Any]] = {
    "860975": {
        "id": "860975",
        "name": "Metformin HCl",
        "rxnorm": "860975",
        "formula": "C4H11N5",
        "drug_class": "Biguanide Antihyperglycemic",
        "clinical_role": "First-line oral therapy for Type 2 Diabetes Mellitus (SNOMED 44054006)",
        "atoms": [
            {"el": "N", "label": "N1 (Central ImineBridge)", "x": 0.00, "y": 0.42, "z": 0.00, "role": "pharmacophore"},
            {"el": "C", "label": "C2 (Guanidine Core A)", "x": -1.18, "y": -0.22, "z": 0.14, "role": "backbone"},
            {"el": "C", "label": "C4 (Guanidine Core B)", "x": 1.18, "y": -0.22, "z": -0.14, "role": "backbone"},
            {"el": "N", "label": "N2 (Imino Group A)", "x": -1.24, "y": -1.52, "z": 0.36, "role": "nitrogen"},
            {"el": "N", "label": "N3 (Dimethylamino)", "x": -2.32, "y": 0.52, "z": 0.05, "role": "nitrogen"},
            {"el": "N", "label": "N4 (Imino Group B)", "x": 1.24, "y": -1.52, "z": -0.36, "role": "pharmacophore"},
            {"el": "N", "label": "N5 (Primary Amine)", "x": 2.34, "y": 0.48, "z": -0.06, "role": "nitrogen"},
            {"el": "C", "label": "C6 (N-Methyl A)", "x": -3.62, "y": -0.12, "z": 0.22, "role": "backbone"},
            {"el": "C", "label": "C7 (N-Methyl B)", "x": -2.28, "y": 1.96, "z": -0.18, "role": "backbone"},
        ],
        "bonds": [
            [0, 1, 1], [0, 2, 1], [1, 3, 2], [1, 4, 1],
            [2, 5, 2], [2, 6, 1], [4, 7, 1], [4, 8, 1],
        ],
    },
    "314076": {
        "id": "314076",
        "name": "Lisinopril",
        "rxnorm": "314076",
        "formula": "C21H31N3O5",
        "drug_class": "ACE Inhibitor",
        "clinical_role": "Zinc-chelating dicarboxylate ACE inhibitor for Essential Hypertension (SNOMED 59621000)",
        "atoms": [
            {"el": "C", "label": "Ph-C1 (Phenyl Ring)", "x": -4.20, "y": 0.60, "z": 0.30, "role": "backbone"},
            {"el": "C", "label": "Ph-C2", "x": -4.95, "y": -0.52, "z": 0.05, "role": "backbone"},
            {"el": "C", "label": "Ph-C3", "x": -4.32, "y": -1.74, "z": -0.22, "role": "backbone"},
            {"el": "C", "label": "Ph-C4", "x": -2.92, "y": -1.82, "z": -0.24, "role": "backbone"},
            {"el": "C", "label": "Ph-C5", "x": -2.18, "y": -0.68, "z": 0.02, "role": "backbone"},
            {"el": "C", "label": "Ph-C6", "x": -2.82, "y": 0.52, "z": 0.28, "role": "backbone"},
            {"el": "C", "label": "CH2-CH2 Linker", "x": -0.68, "y": -0.74, "z": 0.06, "role": "backbone"},
            {"el": "C", "label": "Chiral CH-COOH", "x": 0.12, "y": 0.52, "z": -0.18, "role": "pharmacophore"},
            {"el": "C", "label": "Carboxyl C (Zn Binder)", "x": -0.42, "y": 1.82, "z": -0.68, "role": "backbone"},
            {"el": "O", "label": "Carboxyl O1", "x": -1.62, "y": 1.98, "z": -0.92, "role": "oxygen"},
            {"el": "O", "label": "Carboxyl OH", "x": 0.42, "y": 2.76, "z": -0.84, "role": "oxygen"},
            {"el": "N", "label": "Secondary Amine NH", "x": 1.54, "y": 0.32, "z": 0.04, "role": "nitrogen"},
            {"el": "C", "label": "Lysyl Alpha-CH", "x": 2.42, "y": 1.24, "z": 0.68, "role": "backbone"},
            {"el": "C", "label": "Lysyl Sidechain C", "x": 2.18, "y": 2.68, "z": 0.32, "role": "backbone"},
            {"el": "N", "label": "Terminal Lysyl NH2", "x": 2.98, "y": 3.62, "z": 0.94, "role": "pharmacophore"},
            {"el": "C", "label": "Amide Carbonyl C", "x": 3.82, "y": 0.78, "z": 0.42, "role": "backbone"},
            {"el": "O", "label": "Amide Carbonyl O", "x": 4.18, "y": -0.36, "z": 0.68, "role": "oxygen"},
            {"el": "N", "label": "Proline Ring N", "x": 4.68, "y": 1.68, "z": -0.14, "role": "nitrogen"},
            {"el": "C", "label": "Proline C-alpha", "x": 6.04, "y": 1.28, "z": -0.38, "role": "backbone"},
            {"el": "C", "label": "Proline C-beta", "x": 6.52, "y": 2.38, "z": -1.28, "role": "backbone"},
            {"el": "C", "label": "Proline C-gamma", "x": 5.38, "y": 3.36, "z": -1.32, "role": "backbone"},
            {"el": "C", "label": "Proline C-delta", "x": 4.32, "y": 2.96, "z": -0.42, "role": "backbone"},
            {"el": "C", "label": "Terminal COOH", "x": 6.84, "y": 0.98, "z": 0.86, "role": "backbone"},
            {"el": "O", "label": "Terminal O", "x": 7.98, "y": 0.52, "z": 0.78, "role": "oxygen"},
        ],
        "bonds": [
            [0, 1, 2], [1, 2, 1], [2, 3, 2], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [4, 6, 1], [6, 7, 1], [7, 8, 1], [8, 9, 2], [8, 10, 1],
            [7, 11, 1], [11, 12, 1], [12, 13, 1], [13, 14, 1],
            [12, 15, 1], [15, 16, 2], [15, 17, 1],
            [17, 18, 1], [18, 19, 1], [19, 20, 1], [20, 21, 1], [21, 17, 1],
            [18, 22, 1], [22, 23, 2],
        ],
    },
    "617314": {
        "id": "617314",
        "name": "Atorvastatin",
        "rxnorm": "617314",
        "formula": "C33H35FN2O5",
        "drug_class": "HMG-CoA Reductase Inhibitor",
        "clinical_role": "Competitive statin lipid-lowering agent with central pyrrole & fluorophenyl pharmacophore",
        "atoms": [
            {"el": "N", "label": "Pyrrole N1", "x": 0.00, "y": 0.00, "z": 0.00, "role": "nitrogen"},
            {"el": "C", "label": "Pyrrole C2", "x": 1.16, "y": 0.72, "z": 0.08, "role": "backbone"},
            {"el": "C", "label": "Pyrrole C3", "x": 0.76, "y": 2.06, "z": 0.18, "role": "backbone"},
            {"el": "C", "label": "Pyrrole C4", "x": -0.66, "y": 2.06, "z": 0.14, "role": "backbone"},
            {"el": "C", "label": "Pyrrole C5", "x": -1.12, "y": 0.72, "z": 0.04, "role": "backbone"},
            {"el": "C", "label": "Fluorophenyl C1", "x": 2.52, "y": 0.18, "z": 0.12, "role": "backbone"},
            {"el": "C", "label": "Fluorophenyl C4", "x": 4.82, "y": -0.72, "z": 0.24, "role": "backbone"},
            {"el": "F", "label": "Para-Fluorine (F)", "x": 6.08, "y": -1.22, "z": 0.32, "role": "amber"},
            {"el": "C", "label": "Carboxamide C=O", "x": -1.52, "y": 3.24, "z": 0.34, "role": "backbone"},
            {"el": "O", "label": "Carboxamide O", "x": -1.04, "y": 4.38, "z": 0.52, "role": "oxygen"},
            {"el": "N", "label": "Anilide NH", "x": -2.86, "y": 3.02, "z": 0.28, "role": "nitrogen"},
            {"el": "C", "label": "Phenyl Ring Anchor", "x": -3.88, "y": 3.98, "z": 0.42, "role": "backbone"},
            {"el": "C", "label": "Isopropyl CH", "x": -2.52, "y": 0.22, "z": -0.12, "role": "backbone"},
            {"el": "C", "label": "Heptanoic Chain C1", "x": 0.02, "y": -1.46, "z": -0.14, "role": "backbone"},
            {"el": "C", "label": "Chiral C3-OH", "x": -0.92, "y": -2.42, "z": 0.56, "role": "pharmacophore"},
            {"el": "O", "label": "3-Hydroxyl OH", "x": -2.24, "y": -2.02, "z": 0.48, "role": "oxygen"},
            {"el": "C", "label": "Chain C4", "x": -0.74, "y": -3.84, "z": 0.04, "role": "backbone"},
            {"el": "C", "label": "Chiral C5-OH", "x": -1.68, "y": -4.82, "z": 0.72, "role": "pharmacophore"},
            {"el": "O", "label": "5-Hydroxyl OH", "x": -3.02, "y": -4.46, "z": 0.62, "role": "oxygen"},
            {"el": "C", "label": "Terminal Carboxylate", "x": -1.42, "y": -6.24, "z": 0.24, "role": "backbone"},
            {"el": "O", "label": "Carboxylate O1", "x": -0.28, "y": -6.68, "z": 0.02, "role": "oxygen"},
            {"el": "O", "label": "Carboxylate O2", "x": -2.46, "y": -6.96, "z": 0.14, "role": "oxygen"},
        ],
        "bonds": [
            [0, 1, 1], [1, 2, 2], [2, 3, 1], [3, 4, 2], [4, 0, 1],
            [1, 5, 1], [5, 6, 2], [6, 7, 1],
            [3, 8, 1], [8, 9, 2], [8, 10, 1], [10, 11, 1],
            [4, 12, 1], [0, 13, 1], [13, 14, 1], [14, 15, 1],
            [14, 16, 1], [16, 17, 1], [17, 18, 1], [17, 19, 1],
            [19, 20, 2], [19, 21, 1],
        ],
    },
    "70618": {
        "id": "70618",
        "name": "Penicillin G",
        "rxnorm": "70618",
        "formula": "C16H18N2O4S",
        "drug_class": "Beta-Lactam Allergen / Antibiotic",
        "clinical_role": "Strained 4-membered beta-lactam + thiazolidine bicyclic hapten (Allergy Alert: Hives)",
        "atoms": [
            {"el": "N", "label": "N4 (Beta-Lactam Bridgehead)", "x": 0.00, "y": 0.00, "z": 0.00, "role": "nitrogen"},
            {"el": "C", "label": "C7 (Beta-Lactam Carbonyl)", "x": -1.32, "y": 0.42, "z": 0.28, "role": "pharmacophore"},
            {"el": "O", "label": "O8 (Reactive Lactam O)", "x": -2.28, "y": 0.12, "z": 0.96, "role": "oxygen"},
            {"el": "C", "label": "C6 (Acylamino CH)", "x": -1.24, "y": 1.62, "z": -0.68, "role": "backbone"},
            {"el": "C", "label": "C5 (Bridgehead CH-S)", "x": 0.22, "y": 1.24, "z": -0.76, "role": "backbone"},
            {"el": "S", "label": "S1 (Thiazolidine Sulfur)", "x": 1.56, "y": 2.02, "z": 0.18, "role": "amber"},
            {"el": "C", "label": "C2 (Gem-Dimethyl C)", "x": 2.58, "y": 0.56, "z": 0.48, "role": "backbone"},
            {"el": "C", "label": "C3 (CH-COOH)", "x": 1.38, "y": -0.42, "z": 0.32, "role": "backbone"},
            {"el": "C", "label": "Carboxyl C", "x": 1.68, "y": -1.86, "z": 0.68, "role": "backbone"},
            {"el": "O", "label": "Carboxyl O1", "x": 2.82, "y": -2.26, "z": 0.84, "role": "oxygen"},
            {"el": "O", "label": "Carboxyl OH", "x": 0.62, "y": -2.68, "z": 0.78, "role": "oxygen"},
            {"el": "N", "label": "Sidechain Amide NH", "x": -2.18, "y": 2.68, "z": -0.42, "role": "nitrogen"},
            {"el": "C", "label": "Sidechain C=O", "x": -3.48, "y": 2.48, "z": -0.72, "role": "backbone"},
            {"el": "O", "label": "Sidechain O", "x": -3.92, "y": 1.38, "z": -1.08, "role": "oxygen"},
            {"el": "C", "label": "Benzyl CH2", "x": -4.38, "y": 3.68, "z": -0.52, "role": "backbone"},
            {"el": "C", "label": "Phenyl Ring C1", "x": -5.82, "y": 3.42, "z": -0.32, "role": "backbone"},
        ],
        "bonds": [
            [0, 1, 1], [1, 2, 2], [1, 3, 1], [3, 4, 1], [4, 0, 1],
            [4, 5, 1], [5, 6, 1], [6, 7, 1], [7, 0, 1],
            [7, 8, 1], [8, 9, 2], [8, 10, 1],
            [3, 11, 1], [11, 12, 1], [12, 13, 2], [12, 14, 1], [14, 15, 1],
        ],
    },
    "209459": {
        "id": "209459",
        "name": "Acetaminophen",
        "rxnorm": "209459",
        "formula": "C8H9NO2",
        "drug_class": "Para-Aminophenol Analgesic",
        "clinical_role": "Post-operative analgesia & antipyretic regimen (Discharge Medication)",
        "atoms": [
            {"el": "C", "label": "C1 (Para-OH Carbon)", "x": -1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "C2", "x": -0.70, "y": 1.21, "z": 0.05, "role": "backbone"},
            {"el": "C", "label": "C3", "x": 0.70, "y": 1.21, "z": 0.05, "role": "backbone"},
            {"el": "C", "label": "C4 (Amide Carbon)", "x": 1.40, "y": 0.00, "z": 0.00, "role": "pharmacophore"},
            {"el": "C", "label": "C5", "x": 0.70, "y": -1.21, "z": -0.05, "role": "backbone"},
            {"el": "C", "label": "C6", "x": -0.70, "y": -1.21, "z": -0.05, "role": "backbone"},
            {"el": "O", "label": "Phenolic OH", "x": -2.78, "y": 0.00, "z": 0.00, "role": "oxygen"},
            {"el": "N", "label": "Acetamide NH", "x": 2.82, "y": 0.00, "z": 0.04, "role": "nitrogen"},
            {"el": "C", "label": "Carbonyl C=O", "x": 3.64, "y": 1.08, "z": 0.22, "role": "backbone"},
            {"el": "O", "label": "Carbonyl O", "x": 3.18, "y": 2.22, "z": 0.34, "role": "oxygen"},
            {"el": "C", "label": "Acetyl CH3", "x": 5.12, "y": 0.82, "z": 0.24, "role": "backbone"},
        ],
        "bonds": [
            [0, 1, 2], [1, 2, 1], [2, 3, 2], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [0, 6, 1], [3, 7, 1], [7, 8, 1], [8, 9, 2], [8, 10, 1],
        ],
    },
    "197806": {
        "id": "197806",
        "name": "Ibuprofen",
        "rxnorm": "197806",
        "formula": "C13H18O2",
        "drug_class": "Propionic Acid NSAID",
        "clinical_role": "Cyclooxygenase (COX-1/COX-2) anti-inflammatory analgesic",
        "atoms": [
            {"el": "C", "label": "Ring C1", "x": -1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C2", "x": -0.70, "y": 1.21, "z": 0.06, "role": "backbone"},
            {"el": "C", "label": "Ring C3", "x": 0.70, "y": 1.21, "z": 0.06, "role": "backbone"},
            {"el": "C", "label": "Ring C4", "x": 1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C5", "x": 0.70, "y": -1.21, "z": -0.06, "role": "backbone"},
            {"el": "C", "label": "Ring C6", "x": -0.70, "y": -1.21, "z": -0.06, "role": "backbone"},
            {"el": "C", "label": "Isobutyl CH2", "x": -2.90, "y": 0.02, "z": 0.14, "role": "backbone"},
            {"el": "C", "label": "Isobutyl CH", "x": -3.68, "y": -1.16, "z": -0.38, "role": "backbone"},
            {"el": "C", "label": "Methyl A", "x": -5.16, "y": -1.04, "z": -0.12, "role": "backbone"},
            {"el": "C", "label": "Methyl B", "x": -3.38, "y": -2.46, "z": 0.34, "role": "backbone"},
            {"el": "C", "label": "Chiral Propionic CH", "x": 2.92, "y": 0.04, "z": 0.08, "role": "pharmacophore"},
            {"el": "C", "label": "Alpha-CH3", "x": 3.52, "y": -1.12, "z": 0.88, "role": "backbone"},
            {"el": "C", "label": "Carboxyl C", "x": 3.56, "y": 1.34, "z": 0.52, "role": "backbone"},
            {"el": "O", "label": "Carboxyl O1", "x": 3.02, "y": 2.42, "z": 0.34, "role": "oxygen"},
            {"el": "O", "label": "Carboxyl OH", "x": 4.78, "y": 1.24, "z": 1.04, "role": "oxygen"},
        ],
        "bonds": [
            [0, 1, 2], [1, 2, 1], [2, 3, 2], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [0, 6, 1], [6, 7, 1], [7, 8, 1], [7, 9, 1],
            [3, 10, 1], [10, 11, 1], [10, 12, 1], [12, 13, 2], [12, 14, 1],
        ],
    },
    "243670": {
        "id": "243670",
        "name": "Aspirin",
        "rxnorm": "243670",
        "formula": "C9H8O4",
        "drug_class": "Salicylate Antiplatelet",
        "clinical_role": "Irreversible platelet COX-1 acetylation cardioprotective therapy",
        "atoms": [
            {"el": "C", "label": "Ring C1 (Carboxyl)", "x": -0.70, "y": 1.21, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C2 (Acetoxy)", "x": 0.70, "y": 1.21, "z": 0.00, "role": "pharmacophore"},
            {"el": "C", "label": "Ring C3", "x": 1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C4", "x": 0.70, "y": -1.21, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C5", "x": -0.70, "y": -1.21, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Ring C6", "x": -1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Carboxyl C", "x": -1.48, "y": 2.48, "z": 0.12, "role": "backbone"},
            {"el": "O", "label": "Carboxyl O=C", "x": -2.70, "y": 2.48, "z": 0.24, "role": "oxygen"},
            {"el": "O", "label": "Carboxyl OH", "x": -0.78, "y": 3.62, "z": 0.08, "role": "oxygen"},
            {"el": "O", "label": "Ester O", "x": 1.42, "y": 2.38, "z": 0.14, "role": "oxygen"},
            {"el": "C", "label": "Acetyl C=O", "x": 2.68, "y": 2.54, "z": -0.34, "role": "pharmacophore"},
            {"el": "O", "label": "Acetyl O", "x": 3.24, "y": 1.66, "z": -0.96, "role": "oxygen"},
            {"el": "C", "label": "Acetyl CH3", "x": 3.28, "y": 3.88, "z": -0.02, "role": "backbone"},
        ],
        "bonds": [
            [0, 1, 2], [1, 2, 1], [2, 3, 2], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [0, 6, 1], [6, 7, 2], [6, 8, 1],
            [1, 9, 1], [9, 10, 1], [10, 11, 2], [10, 12, 1],
        ],
    },
    "197361": {
        "id": "197361",
        "name": "Amlodipine",
        "rxnorm": "197361",
        "formula": "C20H25ClN2O5",
        "drug_class": "Dihydropyridine Calcium Channel Blocker",
        "clinical_role": "Vascular smooth muscle L-type calcium channel antagonist",
        "atoms": [
            {"el": "N", "label": "DHP N1", "x": 0.00, "y": -1.38, "z": 0.00, "role": "nitrogen"},
            {"el": "C", "label": "DHP C2", "x": 1.22, "y": -0.68, "z": 0.08, "role": "backbone"},
            {"el": "C", "label": "DHP C3 (Ester A)", "x": 1.22, "y": 0.72, "z": 0.14, "role": "backbone"},
            {"el": "C", "label": "DHP C4 (Chiral Ar)", "x": 0.00, "y": 1.48, "z": -0.18, "role": "pharmacophore"},
            {"el": "C", "label": "DHP C5 (Ester B)", "x": -1.22, "y": 0.72, "z": 0.14, "role": "backbone"},
            {"el": "C", "label": "DHP C6", "x": -1.22, "y": -0.68, "z": 0.08, "role": "backbone"},
            {"el": "C", "label": "Chlorophenyl C1", "x": 0.00, "y": 2.86, "z": -0.68, "role": "backbone"},
            {"el": "C", "label": "Chlorophenyl C2", "x": 1.12, "y": 3.68, "z": -0.58, "role": "backbone"},
            {"el": "Cl", "label": "Ortho-Chlorine (Cl)", "x": 2.58, "y": 3.16, "z": 0.08, "role": "amber"},
            {"el": "C", "label": "3-Ester C=O", "x": 2.48, "y": 1.46, "z": 0.36, "role": "backbone"},
            {"el": "O", "label": "3-Ester O", "x": 3.56, "y": 0.92, "z": 0.48, "role": "oxygen"},
            {"el": "C", "label": "5-Ester C=O", "x": -2.48, "y": 1.46, "z": 0.36, "role": "backbone"},
            {"el": "O", "label": "5-Ester O", "x": -3.56, "y": 0.92, "z": 0.48, "role": "oxygen"},
            {"el": "O", "label": "Ethoxy Linker O", "x": 2.42, "y": -1.36, "z": 0.16, "role": "oxygen"},
            {"el": "C", "label": "Aminoethyl CH2", "x": 3.62, "y": -0.78, "z": -0.28, "role": "backbone"},
            {"el": "N", "label": "Primary Amine NH2", "x": 4.78, "y": -1.56, "z": -0.14, "role": "pharmacophore"},
        ],
        "bonds": [
            [0, 1, 1], [1, 2, 2], [2, 3, 1], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [3, 6, 1], [6, 7, 2], [7, 8, 1],
            [2, 9, 1], [9, 10, 2], [4, 11, 1], [11, 12, 2],
            [1, 13, 1], [13, 14, 1], [14, 15, 1],
        ],
    },
    "866417": {
        "id": "866417",
        "name": "Metoprolol",
        "rxnorm": "866417",
        "formula": "C15H25NO3",
        "drug_class": "Cardioselective Beta-1 Blocker",
        "clinical_role": "Beta-1 adrenergic receptor antagonist for palpitations & rate control",
        "atoms": [
            {"el": "C", "label": "Phenyl C1", "x": -1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Phenyl C2", "x": -0.70, "y": 1.21, "z": 0.05, "role": "backbone"},
            {"el": "C", "label": "Phenyl C3", "x": 0.70, "y": 1.21, "z": 0.05, "role": "backbone"},
            {"el": "C", "label": "Phenyl C4", "x": 1.40, "y": 0.00, "z": 0.00, "role": "backbone"},
            {"el": "C", "label": "Phenyl C5", "x": 0.70, "y": -1.21, "z": -0.05, "role": "backbone"},
            {"el": "C", "label": "Phenyl C6", "x": -0.70, "y": -1.21, "z": -0.05, "role": "backbone"},
            {"el": "O", "label": "Aryloxy O", "x": 2.78, "y": 0.04, "z": 0.06, "role": "oxygen"},
            {"el": "C", "label": "Propanol CH2", "x": 3.58, "y": 1.18, "z": 0.24, "role": "backbone"},
            {"el": "C", "label": "Chiral CH-OH", "x": 5.02, "y": 0.82, "z": 0.18, "role": "pharmacophore"},
            {"el": "O", "label": "Beta-Hydroxyl OH", "x": 5.34, "y": -0.24, "z": 1.06, "role": "oxygen"},
            {"el": "C", "label": "Amino-CH2", "x": 5.88, "y": 2.04, "z": 0.42, "role": "backbone"},
            {"el": "N", "label": "Isopropylamino NH", "x": 7.28, "y": 1.72, "z": 0.34, "role": "nitrogen"},
            {"el": "C", "label": "Isopropyl CH", "x": 8.22, "y": 2.82, "z": 0.52, "role": "backbone"},
            {"el": "C", "label": "Methoxyethyl C1", "x": -2.88, "y": -0.06, "z": -0.08, "role": "backbone"},
            {"el": "C", "label": "Methoxyethyl C2", "x": -3.56, "y": -1.28, "z": 0.48, "role": "backbone"},
            {"el": "O", "label": "Methoxy O", "x": -4.96, "y": -1.16, "z": 0.38, "role": "oxygen"},
        ],
        "bonds": [
            [0, 1, 2], [1, 2, 1], [2, 3, 2], [3, 4, 1], [4, 5, 2], [5, 0, 1],
            [3, 6, 1], [6, 7, 1], [7, 8, 1], [8, 9, 1], [8, 10, 1],
            [10, 11, 1], [11, 12, 1], [0, 13, 1], [13, 14, 1], [14, 15, 1],
        ],
    },
    "ccda_schema_topology": {
        "id": "ccda_schema_topology",
        "name": "C-CDA R2.1 AST Schema Lattice",
        "rxnorm": "POCD_HD000040",
        "formula": "HL7 CDA R2.1 Tree",
        "drug_class": "3D Document Structural Hierarchy",
        "clinical_role": "Spatial topology of ClinicalDocument Header, structuredBody Sections, Entry Acts, and NullFlavor fallbacks",
        "atoms": [
            {"el": "DOC", "label": "ClinicalDocument Root", "x": 0.00, "y": 2.60, "z": 0.00, "role": "pharmacophore"},
            {"el": "HDR", "label": "recordTarget / PatientRole", "x": -2.40, "y": 1.40, "z": 1.10, "role": "nitrogen"},
            {"el": "AUT", "label": "author / Custodian Provenance", "x": 2.40, "y": 1.40, "z": -1.10, "role": "nitrogen"},
            {"el": "BDY", "label": "component / structuredBody", "x": 0.00, "y": 0.30, "z": 0.00, "role": "backbone"},
            {"el": "SEC", "label": "Medications (10160-0)", "x": -2.80, "y": -0.90, "z": 1.60, "role": "backbone"},
            {"el": "SEC", "label": "Allergies (48765-2)", "x": 2.80, "y": -0.90, "z": 1.60, "role": "oxygen"},
            {"el": "SEC", "label": "Problems (11450-4)", "x": -2.80, "y": -0.90, "z": -1.60, "role": "nitrogen"},
            {"el": "SEC", "label": "Vitals & Results (8716-3 / 30954-2)", "x": 2.80, "y": -0.90, "z": -1.60, "role": "backbone"},
            {"el": "ENT", "label": "substanceAdministration (RxNorm)", "x": -3.60, "y": -2.30, "z": 2.20, "role": "pharmacophore"},
            {"el": "NUL", "label": "nullFlavor / Fallback Guard", "x": 0.00, "y": -2.40, "z": 2.40, "role": "amber"},
            {"el": "ENT", "label": "Allergy Intolerance Observation", "x": 3.60, "y": -2.30, "z": 2.20, "role": "oxygen"},
            {"el": "ENT", "label": "Problem Observation + ICD-10", "x": -3.60, "y": -2.30, "z": -2.20, "role": "nitrogen"},
            {"el": "ENT", "label": "PQ Observation + UCUM Range", "x": 3.60, "y": -2.30, "z": -2.20, "role": "pharmacophore"},
        ],
        "bonds": [
            [0, 1, 1], [0, 2, 1], [0, 3, 2],
            [3, 4, 1], [3, 5, 1], [3, 6, 1], [3, 7, 1],
            [4, 8, 1], [4, 9, 1], [5, 9, 1], [5, 10, 1],
            [6, 11, 1], [7, 12, 1],
        ],
    },
}


MAPPING_SECTIONS: List[Dict[str, Any]] = [
    {
        "id": "header_demographics",
        "title": "Document Header & Demographics",
        "badge": "Core Metadata",
        "loinc": "34133-9 / 18842-5 / 11488-4",
        "cda_template": "2.16.840.1.113883.10.20.22.1.1",
        "description": "Defines patient identity, demographics, legal authenticators, authors, custodians, document metadata, and confidentiality codes.",
        "xml_snippet": """<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:sdtc="urn:hl7-org:sdtc">
  <realmCode code="US"/>
  <typeId root="2.16.840.1.113883.1.3" extension="POCD_HD000040"/>
  <templateId root="2.16.840.1.113883.10.20.22.1.1" extension="2015-08-01"/>
  <id root="2.16.840.1.113883.19.5" extension="CCD-2023-009182"/>
  <code code="34133-9" codeSystem="2.16.840.1.113883.6.1" displayName="Summarization of Episode Note"/>
  <title>Continuity of Care Document (CCD)</title>
  <effectiveTime value="20230514143000-0500"/>
  <confidentialityCode code="N" codeSystem="2.16.840.1.113883.5.25" displayName="Normal"/>
  <recordTarget>
    <patientRole>
      <id root="2.16.840.1.113883.19.5" extension="MRN-8849201" assigningAuthorityName="Metropolitan Health"/>
      <patient>
        <name use="L"><prefix>Ms.</prefix><given>Eleanor</given><given>Marie</given><family>Vance</family></name>
        <administrativeGenderCode code="F" codeSystem="2.16.840.1.113883.5.1" displayName="Female"/>
        <birthTime value="19750822"/>
      </patient>
    </patientRole>
  </recordTarget>
</ClinicalDocument>""",
        "json_snippet": """{
  "document_meta": {
    "document_id": { "root": "2.16.840.1.113883.19.5", "extension": "CCD-2023-009182" },
    "document_type": {
      "code": "34133-9",
      "code_system": "2.16.840.1.113883.6.1",
      "code_system_name": "LOINC",
      "display_name": "Summarization of Episode Note"
    },
    "title": "Continuity of Care Document (CCD)",
    "effective_time": "2023-05-14T14:30:00-05:00",
    "confidentiality": { "code": "N", "display_name": "Normal" },
    "template_ids": ["2.16.840.1.113883.10.20.22.1.1:2015-08-01"]
  },
  "patient": {
    "ids": [{ "root": "2.16.840.1.113883.19.5", "extension": "MRN-8849201", "assigningAuthorityName": "Metropolitan Health" }],
    "name": { "full_name": "Ms. Eleanor Marie Vance", "first_name": "Eleanor", "middle_names": ["Marie"], "last_name": "Vance" },
    "gender": { "code": "F", "display_name": "Female" },
    "birth_time": "1975-08-22"
  }
}""",
        "fields": [
            {
                "xml_path": "ClinicalDocument/id/@root + @extension",
                "json_path": "document_meta.document_id",
                "data_type": "II",
                "code_system": "ISO OID",
                "description": "Globally unique identifier for the clinical document instance.",
                "rules": "Combines root OID and extension; preserves assigningAuthorityName.",
            },
            {
                "xml_path": "ClinicalDocument/code/@code + @displayName",
                "json_path": "document_meta.document_type",
                "data_type": "CD",
                "code_system": "LOINC (2.16.840.1.113883.6.1)",
                "description": "Specifies clinical document type (CCD, Discharge Summary, Consultation Note).",
                "rules": "Resolves LOINC OID to 'LOINC'; falls back to internal lookup if displayName is omitted.",
            },
            {
                "xml_path": "ClinicalDocument/effectiveTime/@value",
                "json_path": "document_meta.effective_time",
                "data_type": "TS",
                "code_system": "ISO-8601",
                "description": "Document creation or legal authentication timestamp.",
                "rules": "Converts HL7 TS (YYYYMMDDHHMMSS[+/-ZZZZ]) to ISO-8601; preserves raw string if malformed.",
            },
            {
                "xml_path": "recordTarget/patientRole/id",
                "json_path": "patient.ids[]",
                "data_type": "II",
                "code_system": "Facility OID / SSN",
                "description": "Patient Medical Record Numbers (MRNs) and national identifiers.",
                "rules": "Extracts all ID elements with root, extension, and assigningAuthorityName.",
            },
            {
                "xml_path": "patientRole/patient/name",
                "json_path": "patient.name",
                "data_type": "PN",
                "code_system": "HL7 CDA R2",
                "description": "Structured legal patient name components and synthesized full_name.",
                "rules": "Parses given/family/prefix/suffix; falls back to unstructured text content when sub-tags are absent.",
            },
            {
                "xml_path": "patientRole/patient/administrativeGenderCode",
                "json_path": "patient.gender",
                "data_type": "CE",
                "code_system": "HL7 AdministrativeGender",
                "description": "Administrative gender concept (F, M, UN).",
                "rules": "Resolves HL7 2.16.840.1.113883.5.1 codes and handles nullFlavor gracefully.",
            },
            {
                "xml_path": "patientRole/patient/birthTime/@value",
                "json_path": "patient.birth_time",
                "data_type": "TS",
                "code_system": "ISO-8601 Date",
                "description": "Patient date of birth.",
                "rules": "Normalizes YYYYMMDD to YYYY-MM-DD; preserves raw token for audit if non-conforming.",
            },
            {
                "xml_path": "author/assignedAuthor",
                "json_path": "document_meta.authors[]",
                "data_type": "CDA Author",
                "code_system": "NPI (2.16.840.1.113883.4.6) / NUCC",
                "description": "Authoring clinicians, NPIs, NUCC specialty taxonomy, and organizations.",
                "rules": "Extracts authoring timestamp, NPI identifier, clinician person name, and representedOrganization.",
            },
        ],
    },
    {
        "id": "allergies",
        "title": "Allergies & Adverse Reactions",
        "badge": "Clinical Section",
        "loinc": "48765-2",
        "cda_template": "2.16.840.1.113883.10.20.22.4.30",
        "description": "Captures substance allergies, drug intolerances, reaction manifestations, and SNOMED CT severity levels.",
        "xml_snippet": """<act classCode="ACT" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.30" extension="2015-08-01"/>
  <statusCode code="active"/>
  <effectiveTime><low value="20100615"/></effectiveTime>
  <entryRelationship typeCode="SUBJ">
    <observation classCode="OBS" moodCode="EVN">
      <templateId root="2.16.840.1.113883.10.20.22.4.7"/>
      <value xsi:type="CD" code="419199007" codeSystem="2.16.840.1.113883.6.96" displayName="Allergy to substance"/>
      <participant typeCode="CSM">
        <participantRole classCode="MANU">
          <playingEntity classCode="MMAT">
            <code code="70618" codeSystem="2.16.840.1.113883.6.88" displayName="Penicillin G"/>
          </playingEntity>
        </participantRole>
      </participant>
      <entryRelationship typeCode="MFST" inversionInd="true">
        <observation classCode="OBS" moodCode="EVN">
          <templateId root="2.16.840.1.113883.10.20.22.4.9"/>
          <value xsi:type="CD" code="247472004" codeSystem="2.16.840.1.113883.6.96" displayName="Hives"/>
        </observation>
      </entryRelationship>
    </observation>
  </entryRelationship>
</act>""",
        "json_snippet": """{
  "substance": {
    "code": "70618",
    "code_system": "2.16.840.1.113883.6.88",
    "code_system_name": "RxNorm",
    "display_name": "Penicillin G"
  },
  "allergy_type": {
    "code": "419199007",
    "code_system_name": "SNOMED CT",
    "display_name": "Allergy to substance"
  },
  "status": "active",
  "effective_time": { "low": "2010-06-15" },
  "reactions": [
    {
      "reaction": { "code": "247472004", "code_system_name": "SNOMED CT", "display_name": "Hives" },
      "severity": { "code": "6736007", "code_system_name": "SNOMED CT", "display_name": "Moderate" }
    }
  ]
}""",
        "fields": [
            {
                "xml_path": "observation/participant/.../playingEntity/code",
                "json_path": "allergies.entries[].substance",
                "data_type": "CD",
                "code_system": "RxNorm / SNOMED CT / UNII",
                "description": "Coded allergen substance or drug class causing intolerance.",
                "rules": "Resolves #ref narrative pointer if displayName is omitted; captures nullFlavor when uncoded.",
            },
            {
                "xml_path": "observation/value[@xsi:type='CD']",
                "json_path": "allergies.entries[].allergy_type",
                "data_type": "CD",
                "code_system": "SNOMED CT (2.16.840.1.113883.6.96)",
                "description": "Allergy classification (Allergy to substance, Food allergy, Drug intolerance).",
                "rules": "Extracts SNOMED CT propensity concept.",
            },
            {
                "xml_path": "act/statusCode/@code",
                "json_path": "allergies.entries[].status",
                "data_type": "CS",
                "code_system": "HL7 ActStatus",
                "description": "Concern lifecycle state (active, completed, resolved).",
                "rules": "Normalized lowercase status token.",
            },
            {
                "xml_path": "entryRelationship[@typeCode='MFST']/observation/value",
                "json_path": "allergies.entries[].reactions[].reaction",
                "data_type": "CD",
                "code_system": "SNOMED CT",
                "description": "Clinical manifestation (Hives, Anaphylaxis, Angioedema, Rash).",
                "rules": "Traverses Reaction Observation template 2.16.840.1.113883.10.20.22.4.9.",
            },
            {
                "xml_path": "entryRelationship[@typeCode='SUBJ']/observation/value",
                "json_path": "allergies.entries[].reactions[].severity",
                "data_type": "CD",
                "code_system": "SNOMED CT",
                "description": "Reaction severity rating (Mild, Moderate, Severe).",
                "rules": "Traverses Severity Observation template 2.16.840.1.113883.10.20.22.4.8.",
            },
        ],
    },
    {
        "id": "medications",
        "title": "Medications & Prescriptions",
        "badge": "Clinical Section",
        "loinc": "10160-0 / 10183-2",
        "cda_template": "2.16.840.1.113883.10.20.22.4.16",
        "description": "Prescribed, active, and discharge medications with RxNorm codes, UCUM doses, NCI routes, PIVL_TS schedules, and SNOMED indications.",
        "xml_snippet": """<substanceAdministration classCode="SBADM" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.16" extension="2014-06-09"/>
  <statusCode code="active"/>
  <effectiveTime xsi:type="IVL_TS"><low value="20200115"/></effectiveTime>
  <effectiveTime xsi:type="PIVL_TS" institutionSpecified="true" operator="A">
    <period value="12" unit="h"/>
  </effectiveTime>
  <routeCode code="C38288" codeSystem="2.16.840.1.113883.3.26.1.1" displayName="Oral"/>
  <doseQuantity value="500" unit="mg"/>
  <consumable>
    <manufacturedProduct classCode="MANU">
      <manufacturedMaterial>
        <code code="860975" codeSystem="2.16.840.1.113883.6.88" displayName="Metformin hydrochloride 500 MG Oral Tablet"/>
      </manufacturedMaterial>
    </manufacturedProduct>
  </consumable>
</substanceAdministration>""",
        "json_snippet": """{
  "medication": {
    "code": "860975",
    "code_system": "2.16.840.1.113883.6.88",
    "code_system_name": "RxNorm",
    "display_name": "Metformin hydrochloride 500 MG Oral Tablet"
  },
  "status": "active",
  "dose": { "value": 500.0, "unit": "mg", "formatted": "500 mg" },
  "route": { "code": "C38288", "display_name": "Oral" },
  "schedule": { "period": { "value": "12", "unit": "h", "human_readable": "Twice daily (q12h)" } },
  "date_range": { "low": "2020-01-15" },
  "indication": { "code": "44054006", "code_system_name": "SNOMED CT", "display_name": "Type 2 Diabetes Mellitus" }
}""",
        "fields": [
            {
                "xml_path": "consumable/.../manufacturedMaterial/code",
                "json_path": "medications.entries[].medication",
                "data_type": "CD",
                "code_system": "RxNorm (2.16.840.1.113883.6.88)",
                "description": "Normalized RxNorm clinical drug concept.",
                "rules": "Extracts RxNorm code, resolves #med narrative pointer if needed, and preserves nullFlavor.",
            },
            {
                "xml_path": "doseQuantity/@value + @unit",
                "json_path": "medications.entries[].dose",
                "data_type": "PQ",
                "code_system": "UCUM (2.16.840.1.113883.6.8)",
                "description": "Single-administration dose magnitude and unit.",
                "rules": "Coerces numeric values to float; safely retains non-numeric strings (e.g. 'TWO_TABLETS') without raising.",
            },
            {
                "xml_path": "routeCode/@code + @displayName",
                "json_path": "medications.entries[].route",
                "data_type": "CE",
                "code_system": "NCI Thesaurus (2.16.840.1.113883.3.26.1.1)",
                "description": "Administration route (Oral, Intravenous, Inhalation, Subcutaneous).",
                "rules": "Maps NCI/FDA route code and human-readable label.",
            },
            {
                "xml_path": "effectiveTime[@xsi:type='PIVL_TS']/period",
                "json_path": "medications.entries[].schedule.period",
                "data_type": "PIVL_TS",
                "code_system": "HL7 Timing",
                "description": "Periodic dosing interval.",
                "rules": "Synthesizes clinical phrasing ('Twice daily (q12h)', 'Daily', 'Three times daily (q8h)').",
            },
            {
                "xml_path": "entryRelationship[@typeCode='RSON']/observation/value",
                "json_path": "medications.entries[].indication",
                "data_type": "CD",
                "code_system": "SNOMED CT",
                "description": "Clinical reason for prescription linking drug to diagnosis.",
                "rules": "Traverses Indication Observation template 2.16.840.1.113883.10.20.22.4.19.",
            },
        ],
    },
    {
        "id": "problems",
        "title": "Problems & Conditions",
        "badge": "Clinical Section",
        "loinc": "11450-4 / 11535-2",
        "cda_template": "2.16.840.1.113883.10.20.22.4.3",
        "description": "Active, chronic, and discharge diagnoses coded in SNOMED CT with nested ICD-10-CM billing translations.",
        "xml_snippet": """<act classCode="ACT" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.3" extension="2015-08-01"/>
  <statusCode code="active"/>
  <effectiveTime><low value="20200115"/></effectiveTime>
  <entryRelationship typeCode="SUBJ">
    <observation classCode="OBS" moodCode="EVN">
      <templateId root="2.16.840.1.113883.10.20.22.4.4" extension="2015-08-01"/>
      <code code="55607006" codeSystem="2.16.840.1.113883.6.96" displayName="Problem"/>
      <value xsi:type="CD" code="44054006" codeSystem="2.16.840.1.113883.6.96" displayName="Type 2 Diabetes Mellitus">
        <translation code="E11.9" codeSystem="2.16.840.1.113883.6.90" codeSystemName="ICD-10-CM" displayName="Type 2 diabetes mellitus without complications"/>
      </value>
    </observation>
  </entryRelationship>
</act>""",
        "json_snippet": """{
  "problem": {
    "code": "44054006",
    "code_system": "2.16.840.1.113883.6.96",
    "code_system_name": "SNOMED CT",
    "display_name": "Type 2 Diabetes Mellitus",
    "translations": [
      {
        "code": "E11.9",
        "code_system": "2.16.840.1.113883.6.90",
        "code_system_name": "ICD-10-CM",
        "display_name": "Type 2 diabetes mellitus without complications"
      }
    ]
  },
  "status": "active",
  "effective_time": { "low": "2020-01-15" }
}""",
        "fields": [
            {
                "xml_path": "observation/value[@xsi:type='CD']",
                "json_path": "problems.entries[].problem",
                "data_type": "CD",
                "code_system": "SNOMED CT (2.16.840.1.113883.6.96)",
                "description": "Primary clinical diagnosis or problem concept.",
                "rules": "Extracts SNOMED CT code and resolves #prob narrative reference if needed.",
            },
            {
                "xml_path": "observation/value/translation",
                "json_path": "problems.entries[].problem.translations[]",
                "data_type": "CD",
                "code_system": "ICD-10-CM (2.16.840.1.113883.6.90)",
                "description": "Crosswalked ICD-10-CM diagnostic classification codes.",
                "rules": "Preserves all translation children as structured CodedConcept objects.",
            },
            {
                "xml_path": "act/statusCode/@code | ProblemStatus/value",
                "json_path": "problems.entries[].status",
                "data_type": "CS / CD",
                "code_system": "HL7 ActStatus / SNOMED CT",
                "description": "Clinical condition status (active, resolved, inactive).",
                "rules": "Prefers nested Problem Status observation (2.16.840.1.113883.10.20.22.4.6) when present.",
            },
            {
                "xml_path": "observation/effectiveTime/low | high",
                "json_path": "problems.entries[].effective_time",
                "data_type": "IVL_TS",
                "code_system": "ISO-8601 Date",
                "description": "Condition onset and abatement dates.",
                "rules": "Normalizes low and high bounds to ISO-8601 dates.",
            },
        ],
    },
    {
        "id": "vital_signs",
        "title": "Vital Signs",
        "badge": "Clinical Section",
        "loinc": "8716-3",
        "cda_template": "2.16.840.1.113883.10.20.22.4.26",
        "description": "Physiological panel measurements including blood pressure, heart rate, SpO2, respiratory rate, temperature, height, weight, and BMI.",
        "xml_snippet": """<organizer classCode="CLUSTER" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.26" extension="2015-08-01"/>
  <effectiveTime value="20230514140000-0500"/>
  <component>
    <observation classCode="OBS" moodCode="EVN">
      <templateId root="2.16.840.1.113883.10.20.22.4.27"/>
      <code code="8480-6" codeSystem="2.16.840.1.113883.6.1" displayName="Systolic blood pressure"/>
      <value xsi:type="PQ" value="128" unit="mm[Hg]"/>
    </observation>
  </component>
</organizer>""",
        "json_snippet": """{
  "panels": [
    {
      "date": "2023-05-14T14:00:00-05:00",
      "measurements": [
        {
          "vital_sign": {
            "code": "8480-6",
            "code_system_name": "LOINC",
            "display_name": "Systolic blood pressure"
          },
          "value": { "type": "PQ", "value": 128.0, "unit": "mm[Hg]", "formatted": "128 mm[Hg]" }
        }
      ]
    }
  ]
}""",
        "fields": [
            {
                "xml_path": "organizer/component/observation/code",
                "json_path": "vital_signs.measurements[].vital_sign",
                "data_type": "CD",
                "code_system": "LOINC (2.16.840.1.113883.6.1)",
                "description": "LOINC vital sign identifier (8480-6 Systolic BP, 8462-4 Diastolic BP, 8867-4 Heart rate, 2708-6 SpO2).",
                "rules": "Maps LOINC code and falls back to built-in LOINC dictionary if displayName is missing.",
            },
            {
                "xml_path": "observation/value[@xsi:type='PQ']",
                "json_path": "vital_signs.measurements[].value",
                "data_type": "PQ",
                "code_system": "UCUM",
                "description": "Quantitative physiological value and standard UCUM unit.",
                "rules": "Parses float magnitude and preserves bracketed UCUM notation (mm[Hg], [degF], kg/m2).",
            },
            {
                "xml_path": "observation/interpretationCode",
                "json_path": "vital_signs.measurements[].interpretation",
                "data_type": "CE",
                "code_system": "HL7 ObservationInterpretation",
                "description": "Clinical abnormality flag (N, H, L, HH, LL).",
                "rules": "Maps HL7 2.16.840.1.113883.5.83 codes to structured interpretation labels.",
            },
        ],
    },
    {
        "id": "results",
        "title": "Diagnostic Results / Labs",
        "badge": "Clinical Section",
        "loinc": "30954-2",
        "cda_template": "2.16.840.1.113883.10.20.22.4.1",
        "description": "Laboratory chemistry, hematology, cardiac biomarkers, LOINC codes, UCUM quantities, reference intervals, and abnormal flags.",
        "xml_snippet": """<organizer classCode="BATTERY" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.1"/>
  <component>
    <observation classCode="OBS" moodCode="EVN">
      <templateId root="2.16.840.1.113883.10.20.22.4.2"/>
      <code code="4548-4" codeSystem="2.16.840.1.113883.6.1" displayName="Hemoglobin A1c/Hemoglobin.total in Blood"/>
      <effectiveTime value="20230510091500-0500"/>
      <value xsi:type="PQ" value="6.8" unit="%"/>
      <interpretationCode code="H" codeSystem="2.16.840.1.113883.5.83" displayName="High"/>
      <referenceRange>
        <observationRange><value xsi:type="IVL_PQ"><low value="4.0" unit="%"/><high value="5.6" unit="%"/></value></observationRange>
      </referenceRange>
    </observation>
  </component>
</organizer>""",
        "json_snippet": """{
  "results": [
    {
      "test": { "code": "4548-4", "code_system_name": "LOINC", "display_name": "Hemoglobin A1c/Hemoglobin.total in Blood" },
      "value": { "type": "PQ", "value": 6.8, "unit": "%", "formatted": "6.8 %" },
      "interpretation": { "code": "H", "display_name": "High" },
      "reference_range": { "type": "IVL_PQ", "low": { "value": 4.0, "unit": "%" }, "high": { "value": 5.6, "unit": "%" } },
      "date": "2023-05-10T09:15:00-05:00"
    }
  ]
}""",
        "fields": [
            {
                "xml_path": "observation/code/@code + @displayName",
                "json_path": "results.results[].test",
                "data_type": "CD",
                "code_system": "LOINC (2.16.840.1.113883.6.1)",
                "description": "Diagnostic laboratory assay concept.",
                "rules": "Resolves LOINC code and full clinical assay title.",
            },
            {
                "xml_path": "observation/value[@xsi:type='PQ' | 'ST' | 'CD']",
                "json_path": "results.results[].value",
                "data_type": "PQ / ST / CD",
                "code_system": "UCUM / SNOMED CT",
                "description": "Quantitative or qualitative assay result.",
                "rules": "Supports numeric PQ floats, qualitative strings, coded observations, and missing/null values.",
            },
            {
                "xml_path": "observation/referenceRange/observationRange/value",
                "json_path": "results.results[].reference_range",
                "data_type": "IVL_PQ / ST",
                "code_system": "UCUM",
                "description": "Lower and upper physiologic reference bounds.",
                "rules": "Extracts structured IVL_PQ low/high thresholds or text range.",
            },
            {
                "xml_path": "observation/interpretationCode/@code",
                "json_path": "results.results[].interpretation",
                "data_type": "CE",
                "code_system": "HL7 ObservationInterpretation",
                "description": "High/Low/Critical flag relative to reference interval.",
                "rules": "Flags out-of-range biomarkers for clinical alerting.",
            },
        ],
    },
    {
        "id": "immunizations",
        "title": "Immunizations",
        "badge": "Clinical Section",
        "loinc": "11369-6",
        "cda_template": "2.16.840.1.113883.10.20.22.4.52",
        "description": "Administered vaccines, CDC CVX codes, lot numbers, routes, manufacturers, and negation/refusal indicators.",
        "xml_snippet": """<substanceAdministration classCode="SBADM" moodCode="EVN" negationInd="false">
  <templateId root="2.16.840.1.113883.10.20.22.4.52" extension="2015-08-01"/>
  <statusCode code="completed"/>
  <effectiveTime value="20221018"/>
  <routeCode code="C28161" codeSystem="2.16.840.1.113883.3.26.1.1" displayName="Intramuscular"/>
  <consumable>
    <manufacturedProduct classCode="MANU">
      <manufacturedMaterial>
        <code code="140" codeSystem="2.16.840.1.113883.12.292" displayName="Influenza, seasonal, injectable, preservative free"/>
        <lotNumberText>FL2022-991A</lotNumberText>
      </manufacturedMaterial>
    </manufacturedProduct>
  </consumable>
</substanceAdministration>""",
        "json_snippet": """{
  "entries": [
    {
      "vaccine": {
        "code": "140",
        "code_system": "2.16.840.1.113883.12.292",
        "code_system_name": "CVX",
        "display_name": "Influenza, seasonal, injectable, preservative free"
      },
      "date": "2022-10-18",
      "status": "completed",
      "lot_number": "FL2022-991A",
      "route": { "code": "C28161", "display_name": "Intramuscular" }
    }
  ]
}""",
        "fields": [
            {
                "xml_path": "consumable/.../manufacturedMaterial/code",
                "json_path": "immunizations.entries[].vaccine",
                "data_type": "CE",
                "code_system": "CDC CVX (2.16.840.1.113883.12.292)",
                "description": "CDC Vaccine Administered product identifier.",
                "rules": "Resolves OID 2.16.840.1.113883.12.292 to 'CVX'.",
            },
            {
                "xml_path": "manufacturedMaterial/lotNumberText",
                "json_path": "immunizations.entries[].lot_number",
                "data_type": "ST",
                "code_system": "Lot String",
                "description": "Manufacturer vaccine lot identifier.",
                "rules": "Extracts trimmed lot string.",
            },
            {
                "xml_path": "substanceAdministration/@negationInd",
                "json_path": "immunizations.entries[].negated",
                "data_type": "BL",
                "code_system": "HL7 Boolean",
                "description": "Indicates vaccine refusal or non-administration.",
                "rules": "Maps 'true' to boolean flag and extracts nested refusal reason.",
            },
        ],
    },
    {
        "id": "encounters_procedures",
        "title": "Encounters & Procedures",
        "badge": "Clinical Section",
        "loinc": "46240-8 / 47519-4",
        "cda_template": "2.16.840.1.113883.10.20.22.4.49 / .14",
        "description": "Hospital admissions, outpatient consultations, surgical & diagnostic procedures, CPT-4 codes, anatomical target sites, and performers.",
        "xml_snippet": """<procedure classCode="PROC" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.14" extension="2014-06-09"/>
  <code code="44970" codeSystem="2.16.840.1.113883.6.12" codeSystemName="CPT-4" displayName="Laparoscopic Appendectomy"/>
  <statusCode code="completed"/>
  <effectiveTime value="20230910141500-0400"/>
  <targetSiteCode code="66754008" codeSystem="2.16.840.1.113883.6.96" displayName="Appendix structure"/>
</procedure>""",
        "json_snippet": """{
  "procedures": {
    "entries": [
      {
        "procedure": {
          "code": "44970",
          "code_system": "2.16.840.1.113883.6.12",
          "code_system_name": "CPT-4",
          "display_name": "Laparoscopic Appendectomy"
        },
        "status": "completed",
        "date": "2023-09-10T14:15:00-04:00",
        "target_site": { "code": "66754008", "code_system_name": "SNOMED CT", "display_name": "Appendix structure" }
      }
    ]
  }
}""",
        "fields": [
            {
                "xml_path": "procedure/code/@code + @displayName",
                "json_path": "procedures.entries[].procedure",
                "data_type": "CD",
                "code_system": "CPT-4 / SNOMED CT",
                "description": "Surgical or diagnostic intervention identifier.",
                "rules": "Maps CPT-4 (2.16.840.1.113883.6.12) and SNOMED CT procedure concepts.",
            },
            {
                "xml_path": "procedure/targetSiteCode",
                "json_path": "procedures.entries[].target_site",
                "data_type": "CD",
                "code_system": "SNOMED CT Anatomy",
                "description": "Anatomical target structure.",
                "rules": "Extracts body site concept descriptor.",
            },
            {
                "xml_path": "encounter/code + effectiveTime + participant",
                "json_path": "encounters.entries[]",
                "data_type": "ENC",
                "code_system": "CPT-4 / HL7 ActCode",
                "description": "Clinical visit type, admission/discharge window, facility location, and encounter diagnoses.",
                "rules": "Traverses Encounter Activity template 2.16.840.1.113883.10.20.22.4.49.",
            },
        ],
    },
    {
        "id": "social_history_plan",
        "title": "Social History & Care Plan",
        "badge": "Clinical Section",
        "loinc": "29762-2 / 18776-5 / 51847-2",
        "cda_template": "2.16.840.1.113883.10.20.22.4.78 / .2.10",
        "description": "NHIS tobacco smoking status, social determinants, narrative clinical assessments, hospital course, and care plans.",
        "xml_snippet": """<observation classCode="OBS" moodCode="EVN">
  <templateId root="2.16.840.1.113883.10.20.22.4.78" extension="2014-06-09"/>
  <code code="72166-2" codeSystem="2.16.840.1.113883.6.1" displayName="Tobacco smoking status NHIS"/>
  <statusCode code="completed"/>
  <value xsi:type="CD" code="449868002" codeSystem="2.16.840.1.113883.6.96" displayName="Current every day smoker"/>
</observation>""",
        "json_snippet": """{
  "social_history": {
    "entries": [
      {
        "observation": { "code": "72166-2", "code_system_name": "LOINC", "display_name": "Tobacco smoking status NHIS" },
        "value": { "code": "449868002", "code_system_name": "SNOMED CT", "display_name": "Current every day smoker" }
      }
    ]
  }
}""",
        "fields": [
            {
                "xml_path": "observation[templateId='...4.78']/value",
                "json_path": "social_history.entries[].value",
                "data_type": "CD",
                "code_system": "SNOMED CT (NHIS Smoking Status)",
                "description": "Standardized smoking status observation.",
                "rules": "Captures LOINC 72166-2 observation and SNOMED CT value.",
            },
            {
                "xml_path": "section/text (paragraph, list, table)",
                "json_path": "sections.<domain>.narrative + tables[]",
                "data_type": "StrucDoc.Text",
                "code_system": "HL7 Narrative Block",
                "description": "Human-readable clinical narrative and embedded XHTML tables.",
                "rules": "Strips markup into clean prose and parses <table> rows into key-value dictionaries.",
            },
        ],
    },
    {
        "id": "full_files",
        "title": "Full Document (XML & JSON)",
        "badge": "Live Payload",
        "loinc": "Complete Clinical Document",
        "cda_template": "POCD_HD000040",
        "description": "Complete un-truncated source HL7 C-CDA XML document alongside the full normalized JSON output for the active workspace record.",
        "xml_snippet": "",
        "json_snippet": "",
        "fields": [
            {
                "xml_path": "/ClinicalDocument",
                "json_path": "$ (Root Object)",
                "data_type": "ParsedCCDA",
                "code_system": "HL7 C-CDA R2.1 -> JSON",
                "description": "Top-level envelope containing document_meta, patient, summary, sections, and all_sections.",
                "rules": "Deterministic zero-dependency transformation preserving narrative fallbacks and OID resolution.",
            }
        ],
    },
]
