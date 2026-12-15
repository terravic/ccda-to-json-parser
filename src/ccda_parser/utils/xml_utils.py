"""
XML parsing and traversal utilities for C-CDA documents.

Handles namespace stripping, prefix management, robust element lookup,
and nullFlavor / attribute extraction.
"""

import codecs
import copy
import os
import re
from typing import Dict, List, Optional, Tuple, Union
import xml.etree.ElementTree as ET

try:
    from defusedxml import ElementTree as _SafeET
except ImportError:
    _SafeET = None

CCDA_FILE_EXTENSIONS: Tuple[str, ...] = (".xml", ".ccda", ".cda")
_DTD_PATTERN = re.compile(r"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_DTD_BYTES_PATTERN = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def safe_relpath(path: str, start: str) -> str:
    """Return path relative to start, falling back to path across Windows drives."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return path


def _strip_utf8_bom(raw_bytes: bytes) -> bytes:
    if raw_bytes.startswith(codecs.BOM_UTF8):
        return raw_bytes[len(codecs.BOM_UTF8):]
    return raw_bytes


def _read_xml_file(path: Union[str, os.PathLike]) -> bytes:
    with open(os.fspath(path), "rb") as f:
        return _strip_utf8_bom(f.read())


def _reject_dtd(raw: Union[str, bytes]) -> None:
    """Reject XML DOCTYPE/ENTITY declarations when defusedxml is unavailable."""
    matched = _DTD_BYTES_PATTERN.search(raw) if isinstance(raw, bytes) else _DTD_PATTERN.search(raw)
    if matched:
        raise ValueError("XML DOCTYPE/ENTITY declarations are forbidden for security reasons")


def _fromstring_safe(raw: Union[str, bytes]) -> ET.Element:
    if _SafeET is not None:
        return _SafeET.fromstring(raw)
    _reject_dtd(raw)
    return ET.fromstring(raw)


def strip_namespaces(elem: ET.Element) -> ET.Element:
    """
    Recursively remove XML namespaces from an ElementTree element and its children.
    This simplifies element querying when dealing with mixed or prefixed C-CDA namespaces
    (e.g., urn:hl7-org:v3, sdtc, xsi).
    """
    for el in elem.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]  # Strip namespace URI
        # Clean namespaced attributes without overwriting existing unprefixed attributes
        if el.attrib and any("}" in key for key in el.attrib):
            for key in [k for k in el.attrib if "}" in k]:
                clean_key = key.split("}", 1)[1]
                val = el.attrib.pop(key)
                if clean_key not in el.attrib:
                    el.attrib[clean_key] = val
    return elem


def parse_xml(
    xml_source: Union[str, bytes, os.PathLike, ET.Element],
    strip_ns: bool = True,
    is_file: Optional[bool] = None,
) -> ET.Element:
    """
    Parses an XML string, bytes, file path, or ElementTree Element into an ElementTree Element.

    Args:
        xml_source: XML string content, raw bytes, file path (str or PathLike), or ET.Element.
        strip_ns: Whether to strip namespaces for easier processing.
        is_file: Explicitly treat source as a file path (True) or inline XML content (False).
                 When None, PathLike inputs are read as files and str inputs starting with '<'
                 (after optional BOM/whitespace) are parsed as inline XML.

    Returns:
        Root ET.Element of the XML document.
    """
    if isinstance(xml_source, ET.Element):
        if is_file is True:
            raise ValueError("Expected a file path when is_file=True, got ET.Element")
        root = copy.deepcopy(xml_source) if strip_ns else xml_source
    elif is_file is True or (isinstance(xml_source, os.PathLike) and is_file is not False):
        if not isinstance(xml_source, (str, os.PathLike)):
            raise ValueError(f"Expected file path (str or PathLike), got {type(xml_source)}")
        root = _fromstring_safe(_read_xml_file(xml_source))
    elif isinstance(xml_source, os.PathLike):
        raise ValueError("Use parse_ccda_file() or is_file=True to parse a file path")
    elif isinstance(xml_source, bytes):
        root = _fromstring_safe(_strip_utf8_bom(xml_source))
    elif isinstance(xml_source, str):
        clean_str = xml_source.lstrip("\ufeff")
        if is_file is None and not clean_str.lstrip().startswith("<"):
            root = _fromstring_safe(_read_xml_file(xml_source))
        else:
            root = _fromstring_safe(clean_str)
    else:
        raise ValueError(f"Unsupported XML source type: {type(xml_source)}")

    if strip_ns:
        strip_namespaces(root)

    return root


def find_child(elem: Optional[ET.Element], tag: str) -> Optional[ET.Element]:
    """Find direct child element by local tag name."""
    if elem is None:
        return None
    for child in elem:
        if child.tag == tag:
            return child
    return None


def find_children(elem: Optional[ET.Element], tag: str) -> List[ET.Element]:
    """Find all direct child elements matching local tag name."""
    if elem is None:
        return []
    return [child for child in elem if child.tag == tag]


def find_descendant(elem: Optional[ET.Element], path: str) -> Optional[ET.Element]:
    """
    Find first descendant matching a '/'-separated tag path.
    Example: find_descendant(root, "recordTarget/patientRole/patient")
    """
    if elem is None:
        return None
    parts = path.split("/")
    curr = elem
    for part in parts:
        curr = find_child(curr, part)
        if curr is None:
            return None
    return curr


def find_all_descendants(elem: Optional[ET.Element], tag: str) -> List[ET.Element]:
    """Find all descendants with the matching local tag name anywhere in subtree."""
    if elem is None:
        return []
    return list(elem.iter(tag))


def get_attr(elem: Optional[ET.Element], attr_name: str, default: Optional[str] = None) -> Optional[str]:
    """Safely get attribute value from element."""
    if elem is None or not elem.attrib:
        return default
    return elem.attrib.get(attr_name, default)


def get_null_flavor(elem: Optional[ET.Element]) -> Optional[str]:
    """Return nullFlavor attribute value if present."""
    if elem is None:
        return None
    return elem.attrib.get("nullFlavor")


def get_text(elem: Optional[ET.Element], default: str = "") -> str:
    """Safely extract stripped inner text of an element."""
    if elem is None:
        return default
    return "".join(elem.itertext()).strip() or default


def get_template_ids(elem: Optional[ET.Element]) -> List[str]:
    """Extract all templateId root strings from an element."""
    if elem is None:
        return []
    template_ids = []
    for tid in find_children(elem, "templateId"):
        root = get_attr(tid, "root")
        ext = get_attr(tid, "extension")
        if root:
            if ext:
                template_ids.append(f"{root}:{ext}")
            else:
                template_ids.append(root)
    return template_ids


def has_template_id(template_ids: List[str], root_oid: str) -> bool:
    """Return True if any templateId entry matches root_oid exactly (ignoring :extension)."""
    return any(t.split(":", 1)[0] == root_oid for t in template_ids)


def parse_id_element(id_el: Optional[ET.Element]) -> Optional[Dict[str, str]]:
    """Extract root, extension, and assigningAuthorityName from a single HL7 II element."""
    if id_el is None:
        return None
    id_dict: Dict[str, str] = {}
    root = get_attr(id_el, "root")
    ext = get_attr(id_el, "extension")
    auth = get_attr(id_el, "assigningAuthorityName")
    if root:
        id_dict["root"] = root
    if ext:
        id_dict["extension"] = ext
    if auth:
        id_dict["assigningAuthorityName"] = auth
    return id_dict or None


def get_ids(elem: Optional[ET.Element]) -> List[Dict[str, str]]:
    """Extract all child <id> elements with root, extension, and assigningAuthorityName."""
    if elem is None:
        return []
    ids: List[Dict[str, str]] = []
    for id_el in find_children(elem, "id"):
        id_dict = parse_id_element(id_el)
        if id_dict:
            ids.append(id_dict)
    return ids
