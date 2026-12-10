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


def _valid_calendar_and_time(
    year: int,
    month: Optional[int] = None,
    day: Optional[int] = None,
    hour: Optional[int] = None,
    minute: Optional[int] = None,
    second: Optional[int] = None,
) -> bool:
    if year < 1:
        return False
    if month is not None and not (1 <= month <= 12):
        return False
    if day is not None:
        try:
            datetime.date(year, month or 0, day)
        except ValueError:
            return False
    if hour is not None and not (0 <= hour <= 23):
        return False
    if minute is not None and not (0 <= minute <= 59):
        return False
    if second is not None and not (0 <= second <= 59):
        return False
    return True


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

    # Timezone offsets are only valid when at least YYYYMMDD is specified
    tz_part = ""
    if tz_z:
        if length < 8:
            return ts_str
        tz_part = "Z"
    elif tz_sign and tz_raw:
        if length < 8:
            return ts_str
        tz_h = int(tz_raw[:2])
        tz_m = int(tz_raw[2:]) if len(tz_raw) == 4 else 0
        if not (0 <= tz_h <= 23 and 0 <= tz_m <= 59):
            return ts_str
        if tz_sign == "+" and tz_h == 0 and tz_m == 0:
            tz_part = "Z"
        else:
            tz_part = f"{tz_sign}{tz_h:02d}:{tz_m:02d}"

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

    # Case 2: Interval with <low> and/or <high>
    low_el = find_child(elem, "low")
    if low_el is not None:
        low_nf = get_null_flavor(low_el)
        if low_nf:
            result["low"] = {"null_flavor": low_nf}
        else:
            low_val = get_attr(low_el, "value")
            result["low"] = parse_hl7_date(low_val) if low_val else None

    high_el = find_child(elem, "high")
    if high_el is not None:
        high_nf = get_null_flavor(high_el)
        if high_nf:
            result["high"] = {"null_flavor": high_nf}
        else:
            high_val = get_attr(high_el, "value")
            result["high"] = parse_hl7_date(high_val) if high_val else None

    center_el = find_child(elem, "center")
    if center_el is not None:
        center_nf = get_null_flavor(center_el)
        if center_nf:
            result["center"] = {"null_flavor": center_nf}
        else:
            center_val = get_attr(center_el, "value")
            result["center"] = parse_hl7_date(center_val) if center_val else None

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

    if not result:
        return None

    # If only low is present and high is absent, or vice versa, return clean dict
    return result


def format_period(value: str, unit: str) -> str:
    """Format HL7 period unit into human-readable frequency."""
    unit_map = {
        "h": "hours",
        "d": "days",
        "wk": "weeks",
        "mo": "months",
        "min": "minutes",
        "s": "seconds",
    }
    unit_name = unit_map.get(unit.lower(), unit)
    if value == "1":
        unit_name = unit_name.rstrip("s")
        return f"Every {unit_name}"
    elif value == "24" and unit.lower() == "h":
        return "Daily"
    elif value == "12" and unit.lower() == "h":
        return "Twice daily (q12h)"
    elif value == "8" and unit.lower() == "h":
        return "Three times daily (q8h)"
    elif value == "6" and unit.lower() == "h":
        return "Four times daily (q6h)"
    elif value == "4" and unit.lower() == "h":
        return "Every 4 hours (q4h)"
    return f"Every {value} {unit_name}"
