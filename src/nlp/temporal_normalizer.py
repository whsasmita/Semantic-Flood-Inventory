"""
Temporal Normalizer Module for SFi (Semantic Flood Inventory)
Normalizes raw narrative temporal entities (TIME) extracted from flood disaster articles.
Handles incomplete dates, date ranges, day-of-week inferences, relative time offsets,
Buddhist Era (BE) conversions, and fallbacks anchored against article publication dates.
"""

import re
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

# Month names mapping
MONTHS_MAP = {
    'january': 1, 'jan': 1,
    'february': 2, 'feb': 2,
    'march': 3, 'mar': 3,
    'april': 4, 'apr': 4,
    'may': 5,
    'june': 6, 'jun': 6,
    'july': 7, 'jul': 7,
    'august': 8, 'aug': 8,
    'september': 9, 'sep': 9, 'sept': 9,
    'october': 10, 'oct': 10,
    'november': 11, 'nov': 11,
    'december': 12, 'dec': 12
}

# Thai month names mapping
THAI_MONTHS_MAP = {
    'มกราคม': 1, 'ม.ค.': 1,
    'กุมภาพันธ์': 2, 'ก.พ.': 2,
    'มีนาคม': 3, 'มี.ค.': 3,
    'เมษายน': 4, 'เม.ย.': 4,
    'พฤษภาคม': 5, 'พ.ค.': 5,
    'มิถุนายน': 6, 'มิ.ย.': 6,
    'กรกฎาคม': 7, 'ก.ค.': 7,
    'สิงหาคม': 8, 'ส.ค.': 8,
    'กันยายน': 9, 'ก.ย.': 9,
    'ตุลาคม': 10, 'ต.ค.': 10,
    'พฤศจิกายน': 11, 'พ.ย.': 11,
    'ธันวาคม': 12, 'ธ.ค.': 12,
}

WEEKDAYS_MAP = {
    'monday': 0,
    'tuesday': 1,
    'wednesday': 2,
    'thursday': 3,
    'friday': 4,
    'saturday': 5,
    'sunday': 6
}

BE_OFFSET = 543
BE_MIN_YEAR = 2400
BE_MAX_YEAR = 2600


def is_be_year(year: int) -> bool:
    return BE_MIN_YEAR <= year <= BE_MAX_YEAR


def parse_anchor_date(date_str: Optional[str]) -> Optional[datetime]:
    """
    Parse publication date into datetime object.
    Supports ISO formats with timezone, YYYY-MM-DD, DD/MM/YYYY, Thai dates, or BE year.
    """
    if not date_str or not isinstance(date_str, str):
        return None

    clean_str = date_str.strip()

    # 1. Check for BE year in anchor date string (e.g. 2567 -> 2024)
    be_match = re.search(r'\b(25\d{2})\b', clean_str)
    if be_match:
        be_yr = int(be_match.group(1))
        ce_yr = be_yr - BE_OFFSET
        clean_str = clean_str.replace(str(be_yr), str(ce_yr))

    # 2. Check for Thai month in anchor string
    for th_m, m_num in THAI_MONTHS_MAP.items():
        if th_m in clean_str:
            clean_str = clean_str.replace(th_m, f" {m_num:02d} ")
            break

    # 3. ISO regex with time/timezone (e.g. 2024-12-13T14:26:09+07:00 or 2024-09-24)
    iso_match = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', clean_str)
    if iso_match:
        try:
            y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
            if is_be_year(y):
                y -= BE_OFFSET
            return datetime(y, m, d)
        except ValueError:
            pass

    # 4. Standard format patterns
    formats = [
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y/%m/%d"
    ]

    for fmt in formats:
        try:
            sample_len = len(datetime(2024, 1, 1).strftime(fmt))
            return datetime.strptime(clean_str[:sample_len], fmt)
        except (ValueError, TypeError):
            continue

    return None


def normalize_temporal_entity(
    time_expr: str,
    anchor_date_str: Optional[str] = None,
    original_calendar: Optional[str] = None
) -> Dict[str, Any]:
    """
    Normalizes a single temporal expression into an absolute, standardized date.
    
    Args:
        time_expr: Raw temporal string from NLP extraction
        anchor_date_str: Article publication date to anchor relative/partial dates
        original_calendar: Optional tag 'BE' or 'CE'
        
    Returns:
        Dict containing time_expression, normalized_date (YYYY-MM-DD), display_date, calendar_system, is_inferred_year
    """
    if not time_expr or not isinstance(time_expr, str):
        return {
            "time_expression": "",
            "normalized_date": None,
            "display_date": None,
            "calendar_system": "CommonEra",
            "is_inferred_year": False,
            "is_valid": False
        }

    raw = time_expr.strip()
    lower = raw.lower()
    anchor = parse_anchor_date(anchor_date_str) or datetime(2024, 10, 1)

    # 1. Detect Buddhist Era (BE) Year
    # Handle patterns like "2567 BE (2024 CE)", "2567 BE", "2567", etc.
    be_match = re.search(r'\b(25\d{2})\b', raw)
    ce_match = re.search(r'\b(19\d{2}|20\d{2})\b', raw)
    detected_year = None
    is_be = False

    if be_match:
        be_val = int(be_match.group(1))
        detected_year = be_val - BE_OFFSET
        is_be = True
    elif ce_match:
        detected_year = int(ce_match.group(1))

    # Reject future loan repayment / fiscal planning years (> anchor + 60 days)
    if detected_year and anchor:
        if detected_year > anchor.year + 1:
            return {
                "time_expression": raw,
                "normalized_date": None,
                "display_date": None,
                "calendar_system": "CommonEra",
                "is_inferred_year": False,
                "is_valid": False,
                "rejection_reason": "FUTURE_YEAR_OUT_OF_SCOPE"
            }

    # 2. Check for Date Range (e.g. "25-29 September 2024", "25 - 29 September", "23-24 Sep 2024")
    range_match = re.search(
        r'\b(\d{1,2})\s*[-–—]\s*(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]+)(?:\s+(?:B\.?E\.?\s*)?(\d{4}))?\b',
        raw
    )
    if range_match:
        d1 = int(range_match.group(1))
        d2 = int(range_match.group(2))
        m_str = range_match.group(3).lower()
        yr_str = range_match.group(4)
        if m_str in MONTHS_MAP and 1 <= d1 <= 31 and 1 <= d2 <= 31:
            m_num = MONTHS_MAP[m_str]
            yr = detected_year or (int(yr_str) if yr_str else (anchor.year if anchor else 2024))
            if is_be_year(yr):
                yr -= BE_OFFSET
                is_be = True
            try:
                dt1 = datetime(yr, m_num, d1)
                display_str = f"{d1}-{d2} {range_match.group(3).capitalize()} {yr}"
                return {
                    "time_expression": raw,
                    "normalized_date": dt1.strftime("%Y-%m-%d"),
                    "display_date": display_str,
                    "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                    "is_inferred_year": yr_str is None and detected_year is None,
                    "is_range": True,
                    "is_valid": True
                }
            except ValueError:
                pass

    # 3. Check for ISO Date pattern (YYYY-MM-DD)
    iso_match = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', raw)
    if iso_match:
        y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
        if is_be_year(y):
            y = y - BE_OFFSET
            is_be = True
        try:
            dt = datetime(y, m, d)
            return {
                "time_expression": raw,
                "normalized_date": dt.strftime("%Y-%m-%d"),
                "display_date": dt.strftime("%d %B %Y"),
                "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                "is_inferred_year": False,
                "is_valid": True
            }
        except ValueError:
            pass

    # 4. Check for Day + Month + Year (e.g. "24 September 2024", "24 September 2567", "Sep 24, 2024")
    d_m_y_match = re.search(
        r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]+)\s+(?:B\.?E\.?\s*)?(\d{4})\b',
        raw
    )
    m_d_y_match = re.search(
        r'\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(?:B\.?E\.?\s*)?(\d{4})\b',
        raw
    )
    if d_m_y_match:
        d_val = int(d_m_y_match.group(1))
        m_str = d_m_y_match.group(2).lower()
        y_val = int(d_m_y_match.group(3))
        if m_str in MONTHS_MAP and 1 <= d_val <= 31:
            if is_be_year(y_val):
                y_val -= BE_OFFSET
                is_be = True
            try:
                dt = datetime(y_val, MONTHS_MAP[m_str], d_val)
                return {
                    "time_expression": raw,
                    "normalized_date": dt.strftime("%Y-%m-%d"),
                    "display_date": dt.strftime("%d %B %Y"),
                    "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                    "is_inferred_year": False,
                    "is_valid": True
                }
            except ValueError:
                pass
    elif m_d_y_match:
        m_str = m_d_y_match.group(1).lower()
        d_val = int(m_d_y_match.group(2))
        y_val = int(m_d_y_match.group(3))
        if m_str in MONTHS_MAP and 1 <= d_val <= 31:
            if is_be_year(y_val):
                y_val -= BE_OFFSET
                is_be = True
            try:
                dt = datetime(y_val, MONTHS_MAP[m_str], d_val)
                return {
                    "time_expression": raw,
                    "normalized_date": dt.strftime("%Y-%m-%d"),
                    "display_date": dt.strftime("%d %B %Y"),
                    "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                    "is_inferred_year": False,
                    "is_valid": True
                }
            except ValueError:
                pass

    # 5. Check for Month + Day without Year (e.g. "19 October", "Oct 19", "19th of September")
    d_m_match = re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]+)\b', raw)
    m_d_match = re.search(r'\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?\b', raw)

    day_val = None
    month_val = None

    if d_m_match:
        possible_d = int(d_m_match.group(1))
        m_str = d_m_match.group(2).lower()
        if m_str in MONTHS_MAP and 1 <= possible_d <= 31:
            day_val = possible_d
            month_val = MONTHS_MAP[m_str]
    elif m_d_match:
        m_str = m_d_match.group(1).lower()
        possible_d = int(m_d_match.group(2))
        if m_str in MONTHS_MAP and 1 <= possible_d <= 31:
            month_val = MONTHS_MAP[m_str]
            day_val = possible_d

    if day_val is not None and month_val is not None:
        yr = detected_year or (anchor.year if anchor else 2024)
        is_inferred = detected_year is None

        # Sanity check: If date with anchor year would be in the future compared to anchor, adjust to previous year
        if is_inferred and anchor:
            try:
                candidate = datetime(yr, month_val, day_val)
                if candidate > anchor + timedelta(days=30):
                    yr = yr - 1
            except ValueError:
                pass

        try:
            target_dt = datetime(yr, month_val, day_val)
            return {
                "time_expression": raw,
                "normalized_date": target_dt.strftime("%Y-%m-%d"),
                "display_date": target_dt.strftime("%d %B %Y"),
                "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                "is_inferred_year": is_inferred,
                "is_valid": True
            }
        except ValueError:
            pass

    # 6. Check for Relative Day Expressions
    rel_offset = None
    if re.search(r'\b(?:yesterday|previous day|day before|last night)\b', lower):
        rel_offset = -1
    elif re.search(r'\b(?:today|this morning|this afternoon|this evening|tonight|presently|currently)\b', lower):
        rel_offset = 0
    elif re.search(r'\b(?:tomorrow|next day|following day|day after)\b', lower):
        rel_offset = 1
    elif re.search(r'\b(?:last week|past week)\b', lower):
        rel_offset = -7

    if rel_offset is not None and anchor:
        target_dt = anchor + timedelta(days=rel_offset)
        return {
            "time_expression": raw,
            "normalized_date": target_dt.strftime("%Y-%m-%d"),
            "display_date": target_dt.strftime("%d %B %Y"),
            "calendar_system": "CommonEra",
            "is_inferred_year": True,
            "is_relative": True,
            "is_valid": True
        }

    # 7. Check for Weekday mentions ("Saturday", "on Friday", etc.)
    for w_name, w_idx in WEEKDAYS_MAP.items():
        if re.search(rf'\b{w_name}\b', lower):
            if anchor:
                # Find the nearest occurrence of this weekday on or before the anchor date
                days_diff = (anchor.weekday() - w_idx) % 7
                target_dt = anchor - timedelta(days=days_diff)
                return {
                    "time_expression": raw,
                    "normalized_date": target_dt.strftime("%Y-%m-%d"),
                    "display_date": target_dt.strftime("%d %B %Y"),
                    "calendar_system": "CommonEra",
                    "is_inferred_year": True,
                    "is_weekday": True,
                    "is_valid": True
                }

    # 8. Month-only mention
    for m_name, m_num in MONTHS_MAP.items():
        if re.search(rf'\b{m_name}\b', lower):
            yr = detected_year or (anchor.year if anchor else 2024)
            return {
                "time_expression": raw,
                "normalized_date": f"{yr:04d}-{m_num:02d}-01",
                "display_date": f"{m_name.capitalize()} {yr}",
                "calendar_system": "BuddhistEra" if is_be else "CommonEra",
                "is_inferred_year": detected_year is None,
                "is_month_only": True,
                "is_valid": True
            }

    # 9. Standalone BE/CE year (e.g. "2567", "2567 BE", "2024")
    if detected_year:
        return {
            "time_expression": raw,
            "normalized_date": f"{detected_year:04d}-01-01",
            "display_date": f"Year {detected_year}",
            "calendar_system": "BuddhistEra" if is_be else "CommonEra",
            "is_inferred_year": False,
            "is_vague": True,
            "is_valid": True
        }

    # 10. Fallback: Return None normalized_date so normalize_temporal_entities can handle clean fallback
    return {
        "time_expression": raw,
        "normalized_date": None,
        "display_date": None,
        "calendar_system": "BuddhistEra" if is_be else "CommonEra",
        "is_inferred_year": True,
        "is_valid": False
    }


def normalize_temporal_entities(
    entities: List[Dict[str, Any]],
    anchor_date: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Normalizes a list of extracted TIME entities.
    - Resolves Buddhist Era (BE) to Common Era (CE).
    - Filters out invalid, vague, and future dates.
    - Discards standalone weekdays when exact dates are available in the article.
    - Deduplicates by normalized_date.
    - CRITICAL ACADEMIC FALLBACK: If no valid date is extracted, anchors to article publication date.
    """
    anchor_dt = parse_anchor_date(anchor_date)
    raw_results = []

    for ent in entities:
        word = ent.get("word") or ent.get("time_expression") or ""
        if not word:
            continue

        orig_cal = ent.get("calendar")
        res = normalize_temporal_entity(word, anchor_date_str=anchor_date, original_calendar=orig_cal)
        if not res.get("is_valid") or not res.get("normalized_date"):
            continue

        merged = {**ent, **res}
        raw_results.append(merged)

    # Check if we have specific day-level dates
    has_specific_dates = any(
        not r.get("is_weekday") and not r.get("is_month_only") and not r.get("is_vague")
        for r in raw_results
    )

    filtered_results = []
    for r in raw_results:
        # If specific dates exist, drop noisy standalone weekdays and vague years
        if has_specific_dates and (r.get("is_weekday") or r.get("is_vague")):
            continue
        filtered_results.append(r)

    # Deduplication by normalized_date (prefer specific / longer expressions)
    by_norm_date: Dict[str, Dict[str, Any]] = {}
    for r in filtered_results:
        nd = r["normalized_date"]
        if nd not in by_norm_date:
            by_norm_date[nd] = r
        else:
            existing = by_norm_date[nd]
            # Replace if new has more specific display date or is not inferred
            if len(r.get("display_date", "")) > len(existing.get("display_date", "")) or (existing.get("is_inferred_year") and not r.get("is_inferred_year")):
                by_norm_date[nd] = r

    normalized_list = list(by_norm_date.values())

    # Fallback to article publication date if no temporal entity was successfully extracted
    if not normalized_list and anchor_dt:
        normalized_list.append({
            "time_expression": anchor_dt.strftime("%d %B %Y"),
            "raw_expression": anchor_date or anchor_dt.strftime("%Y-%m-%d"),
            "normalized_date": anchor_dt.strftime("%Y-%m-%d"),
            "display_date": anchor_dt.strftime("%d %B %Y"),
            "calendar_system": "CommonEra",
            "is_inferred_year": False,
            "is_fallback_publish_date": True,
            "score": 1.0
        })

    return normalized_list
