"""
Narrative text parsing, HTML table structure extraction, and reference resolution for C-CDA sections.
"""

from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from .xml_utils import find_children, get_text

_BLOCK_TAGS = frozenset({"paragraph", "p", "list", "table"})
_CELL_TAGS = frozenset({"td", "th"})


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def _extract_table_rows(table_el: ET.Element) -> Tuple[List[str], List[List[str]]]:
    """Extract raw header cell texts and non-empty body rows from an HTML/CDA <table>."""
    thead = next(
        (child for child in table_el if isinstance(child.tag, str) and child.tag.lower() == "thead"),
        None,
    )
    headers: List[str] = []
    header_tr_ids = set()

    if thead is not None:
        for tr in thead.iter("tr"):
            header_tr_ids.add(id(tr))
            headers.extend(
                get_text(cell) for cell in tr if isinstance(cell.tag, str) and cell.tag.lower() in _CELL_TAGS
            )

    rows: List[List[str]] = []
    for tr in table_el.iter("tr"):
        if id(tr) in header_tr_ids:
            continue
        cells = [
            get_text(cell) for cell in tr if isinstance(cell.tag, str) and cell.tag.lower() in _CELL_TAGS
        ]
        if cells and any(cells):
            rows.append(cells)

    return headers, rows


def _format_table_string(headers: List[str], rows: List[List[str]]) -> str:
    lines: List[str] = []
    if headers:
        header_line = " | ".join(headers)
        lines.append(header_line)
        lines.append("-" * len(header_line))
    for row in rows:
        lines.append(" | ".join(row))
    return "\n".join(lines)


def table_to_string(table_el: ET.Element) -> str:
    """Converts a C-CDA XML table element into a formatted text string."""
    headers, rows = _extract_table_rows(table_el)
    return _format_table_string(headers, rows)


def _build_structured_table(
    table_el: ET.Element,
    raw_headers: List[str],
    rows_raw: List[List[str]],
) -> Dict[str, Any]:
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


def _parse_single_table(table_el: ET.Element) -> Dict[str, Any]:
    raw_headers, rows_raw = _extract_table_rows(table_el)
    return _build_structured_table(table_el, raw_headers, rows_raw)


def _extract_narrative_with_cache(
    text_el: Optional[ET.Element],
    table_cache: Optional[Dict[int, Tuple[List[str], List[List[str]]]]] = None,
) -> str:
    if text_el is None:
        return ""

    if not any(isinstance(child.tag, str) and child.tag.lower() in _BLOCK_TAGS for child in text_el):
        return _collapse_whitespace(get_text(text_el))

    lines: List[str] = []
    if text_el.text and text_el.text.strip():
        lines.append(_collapse_whitespace(text_el.text))

    for child in text_el:
        if not isinstance(child.tag, str):
            if child.tail and child.tail.strip():
                lines.append(_collapse_whitespace(child.tail))
            continue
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
            extracted = _extract_table_rows(child)
            if table_cache is not None:
                table_cache[id(child)] = extracted
            table_str = _format_table_string(*extracted)
            if table_str:
                lines.append(table_str)
        else:
            t = get_text(child)
            if t:
                lines.append(t)

        if child.tail and child.tail.strip():
            lines.append(_collapse_whitespace(child.tail))

    return "\n".join(lines).strip()


def extract_narrative_text(text_el: Optional[ET.Element]) -> str:
    """
    Extracts clean, readable narrative text from a section's <text> element,
    preserving mixed text/tail content as well as paragraph, list, and table structure.
    """
    return _extract_narrative_with_cache(text_el)


def parse_narrative_tables(text_el: Optional[ET.Element]) -> List[Dict[str, Any]]:
    """
    Parses any <table> elements inside a <text> element into structured JSON objects.
    Returns a list of table definitions with columns and rows (as dicts if headers exist).
    """
    if text_el is None:
        return []
    return [_parse_single_table(table_el) for table_el in text_el.iter("table")]


def extract_narrative_and_tables(
    text_el: Optional[ET.Element],
    *,
    include_narrative: bool = True,
    include_raw_tables: bool = True,
) -> Tuple[Optional[str], Optional[List[Dict[str, Any]]]]:
    """Extract narrative text and structured tables in one pass without re-parsing <table> elements."""
    table_cache: Dict[int, Tuple[List[str], List[List[str]]]] = {}
    narrative = _extract_narrative_with_cache(text_el, table_cache) if include_narrative else None
    if not include_raw_tables:
        return narrative, None
    if text_el is None:
        return narrative, []
    tables: List[Dict[str, Any]] = []
    for table_el in text_el.iter("table"):
        cached = table_cache.get(id(table_el))
        raw_headers, rows_raw = cached if cached is not None else _extract_table_rows(table_el)
        tables.append(_build_structured_table(table_el, raw_headers, rows_raw))
    return narrative, tables


def build_id_reference_map(root: ET.Element) -> Dict[str, str]:
    """
    Builds a dictionary mapping all elements with ID or id attributes
    to their clean text content (useful for resolving <reference value="#xxx"/>).
    First occurrence wins within a scope to avoid silent overwrites.
    """
    ref_map: Dict[str, str] = {}
    for el in root.iter():
        attrib = el.attrib
        if not attrib:
            continue
        elem_id = attrib.get("ID") or attrib.get("id")
        if elem_id and elem_id not in ref_map:
            text = get_text(el)
            if text:
                ref_map[elem_id] = text
    return ref_map


def build_scoped_id_reference_maps(root: ET.Element) -> Tuple[Dict[str, str], Dict[int, Dict[str, str]]]:
    """
    Build document-wide and per-<section> ID reference maps in a single DFS traversal,
    computing element text at most once per ID-bearing node with first-occurrence-wins semantics.
    """
    doc_ref_map: Dict[str, str] = {}
    sec_ref_maps: Dict[int, Dict[str, str]] = {}

    def walk(el: ET.Element, active_section_maps: List[Dict[str, str]]) -> None:
        is_section = el.tag == "section"
        if is_section:
            sec_map: Dict[str, str] = {}
            sec_ref_maps[id(el)] = sec_map
            active_section_maps.append(sec_map)

        attrib = el.attrib
        if attrib:
            elem_id = attrib.get("ID") or attrib.get("id")
            if elem_id:
                need_doc = elem_id not in doc_ref_map
                target_sec_maps = [m for m in active_section_maps if elem_id not in m]
                if need_doc or target_sec_maps:
                    text = get_text(el)
                    if text:
                        if need_doc:
                            doc_ref_map[elem_id] = text
                        for m in target_sec_maps:
                            m[elem_id] = text

        for child in el:
            walk(child, active_section_maps)

        if is_section:
            active_section_maps.pop()

    walk(root, [])
    return doc_ref_map, sec_ref_maps
