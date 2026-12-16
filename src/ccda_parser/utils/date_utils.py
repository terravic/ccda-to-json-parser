"""
Date and timestamp parsing utilities for HL7 C-CDA datetime formats.

Handles:
- HL7 TS (Time Stamp): YYYY, YYYYMM, YYYYMMDD, YYYYMMDDHHMMSS, with/without timezone offsets
- IVL_TS (Interval Time Stamp): low, high, center, width
- PIVL_TS (Periodic Interval): period, unit, phase
- nullFlavor values (UNK, NA, NI, etc.)
"""

import datetime
import re
from typing import Any, Dict, Optional, Union
import xml.etree.ElementTree as ET

from .xml_utils import find_child, get_attr, get_null_flavor

_ISO_RE = re.compile(
    r"^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|([+-])(\d{2}):(\d{2}))?)?)?)?$"
)
_HL7_TS_RE = re.compile(
    r"^(\d{4}|\d{6}|\d{8}|\d{10}|\d{12}|\d{14})(?:\.(\d+))?(?:([+-])(\d{2}|\d{4})|(Z))?$"
)
_PERIOD_UNIT_NAMES: Dict[str, str] = {
    "h": "hours",
    "d": "days",
    "wk": "weeks",
    "mo": "months",
    "min": "minutes",
    "s": "seconds",
}
_HOURLY_PERIOD_LABELS: Dict[str, str] = {
    "24": "Daily",
    "12": "Twice daily (q12h)",
    "8": "Three times daily (q8h)",
    "6": "Four times daily (q6h)",
    "4": "Every 4 hours (q4h)",
}


def _valid_calendar_and_time(
    year: int,
    month: Optional[int] = None,
    day: Optional[int] = None,
    hour: Optional[int] = None,
    minute: Optional[int] = None,
    second: Optional[int] = None,
) -> bool:
    try:
        datetime.datetime(
            year,
            1 if month is None else month,
            1 if day is None else day,
            0 if hour is None else hour,
            0 if minute is None else minute,
            0 if second is None else second,
        )
    except ValueError:
        return False
    return True


def _parse_hl7_timezone(
    tz_sign: Optional[str],
    tz_raw: Optional[str],
    tz_z: Optional[str],
    digits_len: int,
) -> Optional[str]:
    """Validate and format an HL7 timezone suffix, returning None when invalid."""
    if not tz_z and not (tz_sign and tz_raw):
        return ""
    # Timezone offsets are only valid when at least YYYYMMDD is specified
    if digits_len < 8:
        return None
    if tz_z:
        return "Z"
    assert tz_sign is not None and tz_raw is not None
    tz_h = int(tz_raw[:2])
    tz_m = int(tz_raw[2:]) if len(tz_raw) == 4 else 0
    if not (0 <= tz_h <= 23 and 0 <= tz_m <= 59):
        return None
    if tz_sign == "+" and tz_h == 0 and tz_m == 0:
        return "Z"
    return f"{tz_sign}{tz_h:02d}:{tz_m:02d}"


def is_valid_iso_date_or_ts(val: Optional[str]) -> bool:
    """Validate an ISO-8601 date or timestamp string including calendar and time bounds."""
    if not val or not isinstance(val, str):
        return False
    m = _ISO_RE.match(val.strip())
    if not m:
        return False
    year = int(m.group(1))
    month = int(m.group(2)) if m.group(2) is not None else None
    day = int(m.group(3)) if m.group(3) is not None else None
    hour = int(m.group(4)) if m.group(4) is not None else None
    minute = int(m.group(5)) if m.group(5) is not None else None
    second = int(m.group(6)) if m.group(6) is not None else None
    if not _valid_calendar_and_time(year, month, day, hour, minute, second):
        return False
    tz_h, tz_m = m.group(10), m.group(11)
    if tz_h is not None and tz_m is not None:
        if not (0 <= int(tz_h) <= 23 and 0 <= int(tz_m) <= 59):
            return False
    return True


def parse_hl7_date(ts_str: Optional[str]) -> Optional[str]:
    """
    Converts an HL7 timestamp string into an ISO-8601 formatted date/datetime string.
    Preserves already-valid ISO-8601 values intact and returns malformed strings verbatim.

    Examples:
        "20230514" -> "2023-05-14"
        "202305141530" -> "2023-05-14T15:30:00"
        "20230514153022" -> "2023-05-14T15:30:22"
        "20230514153022-0400" -> "2023-05-14T15:30:22-04:00"
        "20230514153022+0000" -> "2023-05-14T15:30:22Z"
        "2023" -> "2023"
        "202305" -> "2023-05"
    """
    if not ts_str or not isinstance(ts_str, str):
        return None

    s = ts_str.strip()
    if not s:
        return None

    # Pass through already-valid ISO-8601 dates/timestamps intact
    if "-" in s and is_valid_iso_date_or_ts(s):
        return s

    match = _HL7_TS_RE.match(s)
    if not match:
        return ts_str

    digits, millis, tz_sign, tz_raw, tz_z = match.groups()
    length = len(digits)

    # Fractional seconds are only valid on full YYYYMMDDHHMMSS timestamps
    if millis and length < 14:
        return ts_str

    tz_part = _parse_hl7_timezone(tz_sign, tz_raw, tz_z, length)
    if tz_part is None:
        return ts_str

    year = int(digits[0:4])
    month = int(digits[4:6]) if length >= 6 else None
    day = int(digits[6:8]) if length >= 8 else None
    hour = int(digits[8:10]) if length >= 10 else None
    minute = int(digits[10:12]) if length >= 12 else None
    sec = int(digits[12:14]) if length >= 14 else None

    if not _valid_calendar_and_time(year, month, day, hour, minute, sec):
        return ts_str

    ms_str = f".{millis[:3]}" if millis else ""

    if length == 14:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}T{digits[8:10]}:{digits[10:12]}:{digits[12:14]}{ms_str}{tz_part}"
    if length == 12:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}T{digits[8:10]}:{digits[10:12]}:00{tz_part}"
    if length == 10:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}T{digits[8:10]}:00:00{tz_part}"
    if length == 8:
        if tz_part:
            return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}T00:00:00{tz_part}"
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}"
    if length == 6:
        return f"{digits[0:4]}-{digits[4:6]}"
    return digits[0:4]


def parse_effective_time(elem: Optional[ET.Element]) -> Optional[Union[str, Dict[str, Any]]]:
    """
    Parses an effectiveTime or time element.
    Returns:
        - ISO date string if single time point (e.g. value="20230514")
        - Dictionary with low, high, center, period, etc. for intervals
        - None if empty or nullFlavor
    """
    if elem is None:
        return None

    null_flavor = get_null_flavor(elem)
    if null_flavor:
        return {"null_flavor": null_flavor}

    # Case 1: Direct value attribute (e.g., <effectiveTime value="20230514120000"/>)
    val = get_attr(elem, "value")
    if val:
        parsed_val = parse_hl7_date(val)
        return parsed_val

    result: Dict[str, Any] = {}

    # Case 2: Interval bounds (<low>, <high>, <center>)
    for bound in ("low", "high", "center"):
        bound_el = find_child(elem, bound)
        if bound_el is None:
            continue
        bound_nf = get_null_flavor(bound_el)
        if bound_nf:
            result[bound] = {"null_flavor": bound_nf}
        else:
            bound_val = get_attr(bound_el, "value")
            result[bound] = parse_hl7_date(bound_val) if bound_val else None

    width_el = find_child(elem, "width")
    if width_el is not None:
        result["width"] = {
            "value": get_attr(width_el, "value"),
            "unit": get_attr(width_el, "unit"),
        }

    # Case 3: Periodic interval <period value="8" unit="h"/>
    period_el = find_child(elem, "period")
    if period_el is not None:
        p_val = get_attr(period_el, "value")
        p_unit = get_attr(period_el, "unit")
        result["period"] = {
            "value": p_val,
            "unit": p_unit,
            "human_readable": format_period(p_val, p_unit) if p_val and p_unit else None,
        }

    return result or None


def format_period(value: str, unit: str) -> str:
    """Format HL7 period unit into human-readable frequency."""
    unit_low = unit.lower()
    unit_name = _PERIOD_UNIT_NAMES.get(unit_low, unit)
    if value == "1":
        return f"Every {unit_name.rstrip('s')}"
    if unit_low == "h" and value in _HOURLY_PERIOD_LABELS:
        return _HOURLY_PERIOD_LABELS[value]
    return f"Every {value} {unit_name}"
