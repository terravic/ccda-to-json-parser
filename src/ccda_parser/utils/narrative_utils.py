"""
Narrative text parsing, HTML table structure extraction, and reference resolution for C-CDA sections.
"""

import re
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from .xml_utils import find_all_descendants, find_children, get_attr, get_text

_WHITESPACE_RE = re.compile(r"\s+")
_BLOCK_TAGS = frozenset({"paragraph", "p", "list", "table"})
_CELL_TAGS = frozenset({"td", "th"})


def extract_narrative_text(text_el: Optional[ET.Element]) -> str:
    """
    Extracts clean, readable narrative text from a section's <text> element,
    preserving mixed text/tail content as well as paragraph, list, and table structure.
    """
    if text_el is None:
        return ""

    if not any(child.tag.lower() in _BLOCK_TAGS for child in text_el):
        return _WHITESPACE_RE.sub(" ", get_text(text_el)).strip()

    lines: List[str] = []
    if text_el.text and text_el.text.strip():
        lines.append(_WHITESPACE_RE.sub(" ", text_el.text).strip())

    for child in text_el:
        tag = child.tag.lower()
        if tag in ("paragraph", "p"):
            p_text = get_text(child)
            if p_text:
                lines.append(p_text)
        elif tag == "list":
            for item in find_children(child, "item"):
                item_text = get_text(item)
                if item_text:
                    lines.append(f"- {item_text}")
        elif tag == "table":
            table_str = table_to_string(child)
            if table_str:
                lines.append(table_str)
        else:
            t = get_text(child)
            if t:
                lines.append(t)

        if child.tail and child.tail.strip():
            lines.append(_WHITESPACE_RE.sub(" ", child.tail).strip())

    return "\n".join(lines).strip()


def _extract_table_rows(table_el: ET.Element) -> Tuple[List[str], List[List[str]]]:
    """Extract raw header cell texts and non-empty body rows from an HTML/CDA <table>."""
    thead = next((child for child in table_el if child.tag.lower() == "thead"), None)
    headers: List[str] = []
    header_tr_ids = set()

    if thead is not None:
        for tr in find_all_descendants(thead, "tr"):
            header_tr_ids.add(id(tr))
            for cell in tr:
                if cell.tag.lower() in _CELL_TAGS:
                    headers.append(get_text(cell))

    rows: List[List[str]] = []
    for tr in find_all_descendants(table_el, "tr"):
        if id(tr) in header_tr_ids:
            continue
        cells = [get_text(cell) for cell in tr if cell.tag.lower() in _CELL_TAGS]
        if cells and any(cells):
            rows.append(cells)

    return headers, rows


def table_to_string(table_el: ET.Element) -> str:
    """Converts a C-CDA XML table element into a formatted text string."""
    headers, rows = _extract_table_rows(table_el)
    lines: List[str] = []
    if headers:
        header_line = " | ".join(headers)
        lines.append(header_line)
        lines.append("-" * len(header_line))
    for row in rows:
        lines.append(" | ".join(row))
    return "\n".join(lines)


def _parse_single_table(table_el: ET.Element) -> Dict[str, Any]:
    raw_headers, rows_raw = _extract_table_rows(table_el)
    headers = [h for h in raw_headers if h]

    if not headers and rows_raw:
        headers = rows_raw[0]
        data_rows = rows_raw[1:]
    else:
        data_rows = rows_raw

    structured_rows: List[Any] = [
        dict(zip(headers, row)) if (headers and len(headers) == len(row)) else row
        for row in data_rows
    ]

    caption = None
    for cap in find_children(table_el, "caption"):
        caption = get_text(cap)

    return {
        "caption": caption,
        "headers": headers,
        "rows": structured_rows,
    }


def parse_narrative_tables(text_el: Optional[ET.Element]) -> List[Dict[str, Any]]:
    """
    Parses any <table> elements inside a <text> element into structured JSON objects.
    Returns a list of table definitions with columns and rows (as dicts if headers exist).
    """
    if text_el is None:
        return []
    return [_parse_single_table(table_el) for table_el in find_all_descendants(text_el, "table")]


def build_id_reference_map(root: ET.Element) -> Dict[str, str]:
    """
    Builds a dictionary mapping all elements with ID or id attributes
    to their clean text content (useful for resolving <reference value="#xxx"/>).
    First occurrence wins within a scope to avoid silent overwrites.
    """
    ref_map: Dict[str, str] = {}
    for el in root.iter():
        elem_id = get_attr(el, "ID") or get_attr(el, "id")
        if elem_id and elem_id not in ref_map:
            text = get_text(el)
            if text:
                ref_map[elem_id] = text
    return ref_map
