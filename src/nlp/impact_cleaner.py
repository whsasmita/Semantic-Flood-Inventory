"""
Impact Cleaner & Anti-Hallucination Module for SFi (Semantic Flood Inventory)
Validates, cleans, and strictly categorizes raw extracted quantitative expressions into
proper ontology classes (HumanImpact, StructuralImpact, HydrologicalMetric, EconomicImpact).
Rejects hallucinations, mistranslations, phone numbers, years, distance metrics, dam capacity percentages,
and misattributed units.
"""

import re
from typing import Optional, Dict, Any, List, Tuple

# Rejection Patterns (Hallucinations & Noise)
REJECT_PATTERNS = [
    # Phone numbers / emergency hotlines
    r'\b(?:hotline|tel|call|phone|line)\b',
    r'\b(?:1784|191|199|1193|1155)\b',
    # Highway / Route numbers (e.g. Route 118, Highway 4)
    r'\b(?:route|highway|road\s+no|km\s+marker)\s+\d+\b',
    # Section / Law / Article numbers
    r'\b(?:section|article|clause|paragraph|item|vol|phase)\.?\s+\d+\b',
    # Time of day masquerading as quantity (e.g. 14.30, 08:00 AM)
    r'^\s*\d{1,2}[:.]\d{2}\s*(?:am|pm|hrs?|hours?)?\s*$',
    # Standalone percentages (dam storage levels, water capacities)
    r'^\s*[\d.,]+\s*%\s*$',
    r'\b[\d.,]+\s*(?:percent|%)\b',
    # Distance/Road lengths (kilometers is not flood depth or impact metric)
    r'\b[\d.,]+\s*(?:km|kms|kilometers?|kilometres?)\b',
    # Administrative region counts (not disaster damage, e.g. "76 provinces")
    r'\b[\d.,]+\s*(?:provinces|counties|municipalities)\b',
    # Standalone orphan multipliers with no unit (e.g. "1 million", "4.9 billion")
    r'^\s*[\d.,]+\s*(?:million|billion|thousand)\s*$',
]

# Year ranges to reject if number is standalone
REJECT_YEAR_RANGES = [
    (1980, 2035),  # Common Era years
    (2520, 2580),  # Buddhist Era years
]

# Strict Regex Patterns for Impact Categories (word boundaries avoid substring false positives)
ECONOMIC_REGEX = re.compile(
    r'\b(?:baht|thb|฿|dollar|usd|damage\s+cost|loss|financial\s+loss)\b',
    re.IGNORECASE
)

# Granular Differentiation for Economic Impacts (Relief/Compensation vs Direct Damage/Loss)
RELIEF_REGEX = re.compile(
    r'\b(?:compensation|remedy|relief|aid|subsid(?:y|ies)?|grant|funds?|budget|payout|allowance|assistance|เยียวยา|ชดเชย|ช่วยเหลือ)\b',
    re.IGNORECASE
)
DAMAGE_REGEX = re.compile(
    r'\b(?:damage(?:\s+cost)?|loss|losses|financial\s+loss|economic\s+loss|cost\s+of\s+damage|destroyed|ruin(?:ed)?|damages|ความเสียหาย|สูญเสีย)\b',
    re.IGNORECASE
)
PER_UNIT_REGEX = re.compile(
    r'\b(?:per\s+(?:household|family|hh|person|rai|unit)|ต่อ(?:ครัวเรือน|ครอบครัว|คน|ไร่))\b',
    re.IGNORECASE
)

HUMAN_HOUSEHOLDS_REGEX = re.compile(
    r'\b(?:households?|families|family|hh)\b',
    re.IGNORECASE
)
HUMAN_FATALITIES_REGEX = re.compile(
    r'\b(?:died|dead|death|deaths|body|bodies|drowned|fatalities|perished|killed)\b',
    re.IGNORECASE
)
HUMAN_INJURED_REGEX = re.compile(
    r'\b(?:injured|injury|injuries)\b',
    re.IGNORECASE
)
HUMAN_PERSONS_REGEX = re.compile(
    r'\b(?:people|person|persons|residents?|villagers?|victims?|evacuees?|refugees?|casualties|displaced)\b',
    re.IGNORECASE
)

STRUCTURAL_RAI_REGEX = re.compile(r'\b(?:rai)\b', re.IGNORECASE)
STRUCTURAL_HECTARE_REGEX = re.compile(r'\b(?:hectares?|acres?)\b', re.IGNORECASE)
STRUCTURAL_HOUSES_REGEX = re.compile(r'\b(?:houses?|homes?)\b', re.IGNORECASE)
STRUCTURAL_VILLAGES_REGEX = re.compile(r'\b(?:villages?|communities|community)\b', re.IGNORECASE)
STRUCTURAL_INFRA_REGEX = re.compile(r'\b(?:roads?|bridges?)\b', re.IGNORECASE)
STRUCTURAL_BUILDINGS_REGEX = re.compile(r'\b(?:buildings?|schools?|temples?|hospitals?|units?|structures?)\b', re.IGNORECASE)

HYDRO_CM_REGEX = re.compile(r'\b(?:cm|centimeters?)\b', re.IGNORECASE)
HYDRO_MM_REGEX = re.compile(r'\b(?:mm|millimeters?)\b', re.IGNORECASE)
HYDRO_FLOW_REGEX = re.compile(r'\b(?:cubic(?:\s+meters?)?|m3/s|m3)\b', re.IGNORECASE)
HYDRO_METER_REGEX = re.compile(r'\b(?:meters?|m)\b', re.IGNORECASE)


def extract_numeric_value(text: str) -> Optional[float]:
    """Extract and parse floating point number from quantitative expression."""
    if not text:
        return None
    # Match numbers with commas, decimals
    match = re.search(r'[\d,]+(?:\.\d+)?', text)
    if not match:
        return None
    try:
        clean_num = match.group(0).replace(',', '')
        val = float(clean_num)
        return val
    except ValueError:
        return None


def is_hallucinated_or_noise(raw_text: str, val: Optional[float]) -> Tuple[bool, Optional[str]]:
    """
    Checks if a quantitative expression is hallucinated, noisy, or irrelevant.
    """
    if not raw_text or not raw_text.strip():
        return True, "EMPTY_EXPRESSION"

    lower = raw_text.lower().strip()

    # Reject known noise patterns (phone numbers, time of day, kilometers, dam percentages, orphan multipliers)
    for pat in REJECT_PATTERNS:
        if re.search(pat, lower):
            return True, "NOISE_PATTERN_MATCHED"

    # Reject if no numeric value found or non-positive
    if val is None or val <= 0:
        return True, "NO_VALID_POSITIVE_NUMBER"

    # Check standalone pure year (e.g. "2024", "2567") without impact context
    words = lower.split()
    if len(words) == 1 or (len(words) == 2 and words[0] in ['in', 'year', 'b.e.']):
        for min_yr, max_yr in REJECT_YEAR_RANGES:
            if min_yr <= val <= max_yr:
                return True, "STANDALONE_YEAR_REJECTED"

    # Reject road/distance metrics
    if re.search(r'\b(?:km|kms|kilometers?)\b', lower):
        return True, "DISTANCE_METRIC_REJECTED"

    return False, None


def classify_impact_details(raw_text: str, val: float) -> Tuple[Optional[str], Optional[str], Optional[float], Optional[str], Optional[str]]:
    """
    Classifies raw impact text into ontological classes with rich context:
    EconomicImpact, HumanImpact, StructuralImpact, HydrologicalMetric.
    Distinguishes Relief / Compensation from Physical / Economic Damage.
    Returns (impact_type, normalized_unit, scaled_quantity_value, subtype, context_description).
    """
    lower = raw_text.lower().strip()

    # 1. Economic Impact
    if ECONOMIC_REGEX.search(lower):
        # Determine monetary scale
        if "billion" in lower:
            scaled_val = val * 1000.0
            base_unit = "million_baht"
        elif "million" in lower:
            scaled_val = val
            base_unit = "million_baht"
        elif "thousand" in lower:
            scaled_val = val
            base_unit = "thousand_baht"
        else:
            scaled_val = val
            base_unit = "baht"

        is_per_unit = bool(PER_UNIT_REGEX.search(lower))
        is_relief = bool(RELIEF_REGEX.search(lower))
        is_damage = bool(DAMAGE_REGEX.search(lower))

        if is_relief:
            subtype = "ReliefCompensation"
            if is_per_unit:
                unit = f"{base_unit}_per_household"
                context_desc = "Government Relief / Compensation (Per Household)"
            else:
                unit = base_unit
                context_desc = "Disaster Relief & Assistance Fund"
        elif is_damage:
            subtype = "EconomicDamage"
            unit = base_unit
            context_desc = "Estimated Disaster Damage / Economic Loss"
        else:
            subtype = "FinancialMetric"
            unit = base_unit
            context_desc = "Financial Figure (Monetary Metric)"

        return "EconomicImpact", unit, scaled_val, subtype, context_desc

    # 2. Human Impact
    if HUMAN_HOUSEHOLDS_REGEX.search(lower):
        if val <= 1_000_000:
            return "HumanImpact", "households", val, "AffectedHouseholds", "Affected Families / Households"
        return None, None, None, None, None
    elif HUMAN_FATALITIES_REGEX.search(lower):
        if val <= 2_000:
            return "HumanImpact", "fatalities", val, "Fatalities", "Fatalities / Deaths"
        return None, None, None, None, None
    elif HUMAN_INJURED_REGEX.search(lower):
        if val <= 50_000:
            return "HumanImpact", "injured_persons", val, "InjuredPersons", "Injured Persons"
        return None, None, None, None, None
    elif HUMAN_PERSONS_REGEX.search(lower):
        if val <= 2_000_000:
            if re.search(r'\b(?:evacuees?|refugees?|displaced|shelter)\b', lower):
                return "HumanImpact", "evacuees", val, "DisplacedPersons", "Evacuees / Displaced Residents"
            return "HumanImpact", "persons", val, "AffectedPersons", "Affected Residents"
        return None, None, None, None, None

    # 3. Structural Impact
    if STRUCTURAL_RAI_REGEX.search(lower):
        if val <= 5_000_000:
            return "StructuralImpact", "rai", val, "SubmergedFarmland", "Submerged Agricultural Farmland (Rai)"
        return None, None, None, None, None
    elif STRUCTURAL_HECTARE_REGEX.search(lower):
        u = "hectares" if "hectare" in lower else "acres"
        return "StructuralImpact", u, val, "SubmergedLand", f"Submerged Area ({u.title()})"
    elif STRUCTURAL_HOUSES_REGEX.search(lower):
        if val <= 200_000:
            return "StructuralImpact", "houses", val, "DamagedHouses", "Inundated / Damaged Houses"
        return None, None, None, None, None
    elif STRUCTURAL_VILLAGES_REGEX.search(lower):
        if val <= 10_000:
            return "StructuralImpact", "villages", val, "AffectedVillages", "Affected Villages / Communities"
        return None, None, None, None, None
    elif STRUCTURAL_INFRA_REGEX.search(lower):
        if val <= 5_000:
            return "StructuralImpact", "infrastructure_points", val, "DamagedInfrastructure", "Damaged Roads / Bridges"
        return None, None, None, None, None
    elif STRUCTURAL_BUILDINGS_REGEX.search(lower):
        if val <= 50_000:
            return "StructuralImpact", "buildings", val, "DamagedBuildings", "Damaged Public Buildings / Facilities"
        return None, None, None, None, None

    # 4. Hydrological Metric
    # Guard: Must NOT contain distance metrics (km) or currencies
    if not re.search(r'\b(?:km|kms|kilometers?|million|billion|thousand|baht)\b', lower):
        if HYDRO_CM_REGEX.search(lower):
            if val <= 1500.0:
                return "HydrologicalMetric", "centimeters", val, "WaterDepthCm", "Flood Water Depth (cm)"
            return None, None, None, None, None
        elif HYDRO_MM_REGEX.search(lower):
            if val <= 2000.0:
                return "HydrologicalMetric", "millimeters", val, "RainfallMm", "Measured Rainfall Accumulation (mm)"
            return None, None, None, None, None
        elif HYDRO_FLOW_REGEX.search(lower):
            return "HydrologicalMetric", "cubic_meters_per_second", val, "RiverDischarge", "River Discharge Rate (m³/s)"
        elif HYDRO_METER_REGEX.search(lower):
            # Physical sanity check: inland flood depth cannot exceed 15.0 meters
            if val <= 15.0:
                return "HydrologicalMetric", "meters", val, "WaterDepthM", "Flood Water Depth (meters)"
            return None, None, None, None, None

    return None, None, None, None, None


def classify_impact(raw_text: str, val: float) -> Tuple[Optional[str], Optional[str], Optional[float]]:
    """
    Backward-compatible wrapper returning (impact_type, normalized_unit, scaled_quantity_value).
    """
    impact_type, unit, scaled_val, _, _ = classify_impact_details(raw_text, val)
    return impact_type, unit, scaled_val


def clean_and_validate_impact(raw_expr: str) -> Optional[Dict[str, Any]]:
    """
    Cleans a single raw quantitative expression. Returns structured Dict or None if rejected.
    Enriches with subtype, context description, and clear contextual categorization.
    """
    if not raw_expr:
        return None

    val = extract_numeric_value(raw_expr)
    is_noise, reason = is_hallucinated_or_noise(raw_expr, val)
    if is_noise:
        return None

    impact_type, unit, scaled_val, subtype, context_desc = classify_impact_details(raw_expr, val)
    if not impact_type or not unit or scaled_val is None:
        return None

    return {
        "impact_type": impact_type,
        "raw_expression": raw_expr.strip(),
        "quantity_value": scaled_val,
        "unit": unit,
        "subtype": subtype,
        "context_description": context_desc,
        "validation_status": "APPROVED"
    }


def format_impact_display(impact: Dict[str, Any]) -> Dict[str, str]:
    """
    Produces human-friendly, concise contextual labels for UI/presentation.
    Distinguishes relief compensation vs physical damage, households vs fatalities,
    and formats hydrological depth clearly.
    """
    itype = impact.get("impact_type", "GeneralImpact")
    val = impact.get("quantity_value")
    unit = impact.get("unit") or ""
    subtype = impact.get("subtype") or ""
    raw = impact.get("raw_expression") or ""

    formatted_num = f"{val:,.1f}".rstrip('0').rstrip('.') if isinstance(val, (int, float)) else str(val or "")

    # 1. Economic Impact
    if itype == "EconomicImpact":
        if subtype == "ReliefCompensation" or "relief" in unit or "household" in unit:
            if "household" in unit:
                return {
                    "category": "Bantuan Bencana",
                    "short": f"{formatted_num} Baht / KK",
                    "full": f"Bantuan Pemerintah: {formatted_num} Baht per Kepala Keluarga",
                    "type": itype
                }
            unit_label = "Juta Baht" if "million" in unit else "Baht"
            return {
                "category": "Dana Pemulihan",
                "short": f"{formatted_num} {unit_label}",
                "full": f"Alokasi Dana Bantuan / Kompensasi: {formatted_num} {unit_label}",
                "type": itype
            }
        else:
            unit_label = "Juta Baht" if "million" in unit else "Baht"
            return {
                "category": "Estimasi Kerugian",
                "short": f"{formatted_num} {unit_label}",
                "full": f"Kerugian Ekonomi / Fisik: {formatted_num} {unit_label}",
                "type": itype
            }

    # 2. Human Impact
    if itype == "HumanImpact":
        if subtype == "AffectedHouseholds" or unit == "households":
            return {
                "category": "Keluarga Terdampak",
                "short": f"{formatted_num} KK",
                "full": f"Keluarga / Rumah Tangga Terdampak: {formatted_num} KK",
                "type": itype
            }
        elif subtype == "Fatalities" or unit == "fatalities":
            return {
                "category": "Korban Jiwa",
                "short": f"{formatted_num} Meninggal",
                "full": f"Korban Jiwa: {formatted_num} Orang",
                "type": itype
            }
        elif subtype == "InjuredPersons" or unit == "injured_persons":
            return {
                "category": "Korban Luka",
                "short": f"{formatted_num} Terluka",
                "full": f"Korban Luka-luka: {formatted_num} Orang",
                "type": itype
            }
        elif subtype == "DisplacedPersons" or unit == "evacuees":
            return {
                "category": "Warga Mengungsi",
                "short": f"{formatted_num} Pengungsi",
                "full": f"Warga Mengungsi / Terisolasi: {formatted_num} Orang",
                "type": itype
            }
        else:
            return {
                "category": "Warga Terdampak",
                "short": f"{formatted_num} Jiwa",
                "full": f"Warga Terdampak: {formatted_num} Orang",
                "type": itype
            }

    # 3. Structural Impact
    if itype == "StructuralImpact":
        if unit == "houses":
            return {
                "category": "Rumah Terendam",
                "short": f"{formatted_num} Rumah",
                "full": f"Rumah Terendam / Rusak: {formatted_num} Unit",
                "type": itype
            }
        elif unit == "rai":
            return {
                "category": "Lahan Pertanian",
                "short": f"{formatted_num} Rai",
                "full": f"Lahan Pertanian Terendam: {formatted_num} Rai",
                "type": itype
            }
        elif unit == "villages":
            return {
                "category": "Desa Terdampak",
                "short": f"{formatted_num} Desa",
                "full": f"Desa / Dusun Terdampak: {formatted_num} Wilayah",
                "type": itype
            }
        elif unit == "infrastructure_points":
            return {
                "category": "Infrastruktur",
                "short": f"{formatted_num} Titik",
                "full": f"Jalan / Jembatan Rusak: {formatted_num} Titik",
                "type": itype
            }
        else:
            return {
                "category": "Kerusakan Fisik",
                "short": f"{formatted_num} {unit}",
                "full": f"Kerusakan Fisik: {formatted_num} {unit}",
                "type": itype
            }

    # 4. Hydrological Metric
    if itype == "HydrologicalMetric":
        if unit == "centimeters":
            return {
                "category": "Tinggi Air",
                "short": f"{formatted_num} cm",
                "full": f"Ketinggian Genangan Air: {formatted_num} cm",
                "type": itype
            }
        elif unit == "meters":
            return {
                "category": "Tinggi Air",
                "short": f"{formatted_num} m",
                "full": f"Ketinggian Genangan Air: {formatted_num} meter",
                "type": itype
            }
        elif unit == "cubic_meters_per_second":
            return {
                "category": "Debit Air",
                "short": f"{formatted_num} m³/s",
                "full": f"Debit Aliran Sungai: {formatted_num} m³/detik",
                "type": itype
            }
        elif unit == "millimeters":
            return {
                "category": "Curah Hujan",
                "short": f"{formatted_num} mm",
                "full": f"Curah Hujan Terukur: {formatted_num} mm",
                "type": itype
            }

    return {
        "category": "Dampak",
        "short": raw or f"{formatted_num} {unit}".strip(),
        "full": raw or f"{itype}: {formatted_num} {unit}".strip(),
        "type": itype
    }


def clean_impact_entities(raw_entities: List[Dict[str, Any]], locations: Optional[List[Dict[str, Any]]] = None, text_en: str = "", text_th: str = "") -> List[Dict[str, Any]]:
    """
    Cleans a list of raw QUANTITY entities from NLP/NER, removing duplicates and hallucinations.
    If locations and text are provided, also executes context matching to associate impacts with locations.
    """
    cleaned_list = []
    seen = set()

    for ent in raw_entities:
        word = ent.get("word") or ent.get("raw_expression") or ""
        if not word:
            continue

        cleaned = clean_and_validate_impact(word)
        if cleaned:
            # Transfer original offsets if present
            if "start" in ent:
                cleaned["start"] = ent["start"]
            if "end" in ent:
                cleaned["end"] = ent["end"]

            # Deduplicate by (impact_type, quantity_value, unit)
            key = (cleaned["impact_type"], cleaned["quantity_value"], cleaned.get("unit"))
            if key not in seen:
                seen.add(key)
                cleaned_list.append(cleaned)

    if locations:
        cleaned_list = attribute_impacts_to_locations(
            impacts=cleaned_list,
            locations=locations,
            text_en=text_en,
            text_th=text_th
        )

    return cleaned_list


# Aggregate detection patterns (words indicating multi-location or province-wide summaries)
AGGREGATE_INDICATORS_REGEX = re.compile(
    r'\b(?:across|total\s+of|sum\s+of|in\s+all|overall|throughout|cumulative|nationwide|all\s+\d+\s+districts|across\s+\d+\s+provinces|entire\s+province|รวม|ทั่วทั้ง|ทุกอำเภอ|ทั้งหมด)\b',
    re.IGNORECASE
)


def attribute_impacts_to_locations(
    impacts: List[Dict[str, Any]],
    locations: List[Dict[str, Any]],
    text_en: str = "",
    text_th: str = "",
    sentences_en: Optional[List[str]] = None,
    sentences_th: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Associates each impact entity with a specific geographical location when mentioned
    within the same sentence or adjacent contextual window (+/- 1 sentence).
    Distinguishes location-specific impacts from event-wide aggregate figures.

    Returns enriched impact dictionaries with:
      - 'scope': 'LOCATION_SPECIFIC' | 'EVENT_AGGREGATE'
      - 'associated_location_id': node_id or None
      - 'associated_location_name': text_en or None
    """
    if not impacts:
        return []

    # If no locations, everything is event aggregate
    if not locations:
        for imp in impacts:
            imp["scope"] = "EVENT_AGGREGATE"
            imp["associated_location_id"] = None
            imp["associated_location_name"] = None
        return impacts

    # Prepare sentences
    if sentences_en is None and text_en:
        sentences_en = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text_en) if s.strip()]
    elif sentences_en is None:
        sentences_en = []

    if sentences_th is None and text_th:
        sentences_th = [s.strip() for s in re.split(r'[\n\r]+', text_th) if s.strip()]
    elif sentences_th is None:
        sentences_th = []

    # Filter out pure Province nodes for specific attribution (District/Subdistrict/Village preferred)
    subprovincial_locs = [
        loc for loc in locations 
        if loc.get("admin_level") in [2, 3, 4, 5, 6] or loc.get("category") in ['DISTRICT', 'SUBDISTRICT', 'VILLAGE', 'HYDRO_BODY', 'INFRASTRUCTURE', 'STRUCTURE']
    ]
    target_locs = subprovincial_locs if subprovincial_locs else locations

    for imp in impacts:
        raw_expr = imp.get("raw_expression") or ""
        val = imp.get("quantity_value")
        num_str = str(int(val)) if val is not None and val == int(val) else str(val or "")
        
        # Check if the expression or context has strong aggregate indicators
        is_aggregate = bool(AGGREGATE_INDICATORS_REGEX.search(raw_expr))

        matched_location = None
        best_distance = 999999

        # 1. Check English sentences
        if sentences_en and not is_aggregate:
            for sent_idx, sent in enumerate(sentences_en):
                # Check if impact appears in this sentence
                has_impact = (raw_expr.lower() in sent.lower()) or (num_str and num_str in sent)
                if not has_impact:
                    continue

                # If sentence contains aggregate words like "across 5 districts", treat as aggregate
                if AGGREGATE_INDICATORS_REGEX.search(sent):
                    is_aggregate = True
                    break

                # Search for target locations in this sentence
                for loc in target_locs:
                    name_en = (loc.get("text_en") or loc.get("nameEn") or "").strip()
                    if not name_en or len(name_en) < 3:
                        continue
                    
                    # Clean administrative suffixes for matching
                    clean_name = re.sub(r'\s+(District|Subdistrict|Province|Amphoe|Tambon|Village)$', '', name_en, flags=re.IGNORECASE).strip()
                    
                    # Test match in sentence
                    pat = rf'\b{re.escape(clean_name)}\b'
                    m = re.search(pat, sent, re.IGNORECASE)
                    if m:
                        # Calculate character distance within sentence
                        imp_pos = sent.lower().find(raw_expr.lower())
                        dist = abs(imp_pos - m.start()) if imp_pos != -1 else 0
                        
                        # Prioritize higher specificity (Village > Subdistrict > District)
                        admin_lvl = loc.get("admin_level", 6)
                        priority_dist = dist - (admin_lvl * 50)
                        
                        if priority_dist < best_distance:
                            best_distance = priority_dist
                            matched_location = loc

                if matched_location:
                    break

        # 2. Check Thai sentences if English didn't match
        if not matched_location and sentences_th and not is_aggregate:
            for sent_idx, sent in enumerate(sentences_th):
                if num_str and num_str in sent:
                    for loc in target_locs:
                        name_th = (loc.get("text_th") or loc.get("nameTh") or "").strip()
                        if name_th and name_th in sent:
                            matched_location = loc
                            break
                    if matched_location:
                        break

        # 3. Assign attribution attributes
        if matched_location and not is_aggregate:
            loc_id = matched_location.get("node_id") or matched_location.get("id")
            loc_name = matched_location.get("text_en") or matched_location.get("nameEn") or matched_location.get("text_th")
            imp["scope"] = "LOCATION_SPECIFIC"
            imp["associated_location_id"] = str(loc_id) if loc_id else None
            imp["associated_location_name"] = str(loc_name) if loc_name else None
        else:
            imp["scope"] = "EVENT_AGGREGATE"
            imp["associated_location_id"] = None
            imp["associated_location_name"] = None

    return impacts
