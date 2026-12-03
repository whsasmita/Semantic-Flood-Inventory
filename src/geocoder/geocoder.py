"""
Enhanced Geospatial Toponym Resolution & Hierarchical Geocoder Module for SFi.
Provides robust multi-tiered geocoding, bilingual Thai-English toponym normalization,
smart administrative fallback (Village -> Tambon -> Amphoe -> Province),
WGS84 bounding box validation, and offline provincial centroid fallbacks.
"""

import os
import sys
import re
import json
import time
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

from src.nlp.ner.thai_gazetteer import is_foreign_article

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sfi_geocoder")

# Default file paths
DEFAULT_INPUT_FILE = "data/processed/fusion/dataset_fusion_hierarchical.json"
DEFAULT_OUTPUT_FILE = "data/processed/geocoder/geo_dataset_hierarchical.json"
DEFAULT_CACHE_FILE = "data/processed/geocoder/geocode_cache.json"
PROVINCE_CENTROIDS_FILE = Path(__file__).resolve().parent / "province_centroids.json"

# Thailand WGS84 Bounding Box (Geofence)
THAI_LAT_MIN = 5.61
THAI_LAT_MAX = 20.46
THAI_LNG_MIN = 97.34
THAI_LNG_MAX = 105.64

# Nominatim Config
USER_AGENT = "flood_research_thai_thesis/2.0 (academic_research@university.ac.th)"
DELAY_ON_429 = 60.0
MAX_RETRIES = 3

geolocator = Nominatim(user_agent=USER_AGENT, timeout=10)
geocode_api = RateLimiter(
    geolocator.geocode,
    min_delay_seconds=1.1,
    max_retries=3,
    error_wait_seconds=5.0,
    swallow_exceptions=False,
)

# Global Foreign Toponym Blacklist (to prevent false attachment of ', Thailand')
KNOWN_FOREIGN_TOPONYMS = {
    'china', "people's republic of china", 'guangxi', 'guangzhou', 'sichuan', 'gansu',
    'hangzhou', 'zhejiang', 'wenzhou', 'shenzhen', 'yantai', 'merinshan', 'zhao',
    'india', 'chennai', 'chenai', 'shillong', 'ganges', 'assam', 'bihar', 'navratna bridge',
    'nepal', 'kathmandu', 'sri lanka', 'peradeniya', 'sinhala', 'malaysia', 'perak',
    'selangor', 'kuala lumpur', 'indonesia', 'jakarta', 'sumatra', 'yogyakarta',
    'japan', 'tokyo', 'osaka', 'philippines', 'manila', 'netherlands', 'rotterdam',
    'peru', 'lima', 'united states', 'usa', 'texas', 'houston', 'louisiana', 'dubai', 'brazil'
}

# Load Pre-computed Province Centroids (Offline Fallback)
_OFFLINE_PROVINCE_CENTROIDS: Dict[str, Dict[str, float]] = {}
if PROVINCE_CENTROIDS_FILE.exists():
    try:
        with open(PROVINCE_CENTROIDS_FILE, 'r', encoding='utf-8') as f:
            _OFFLINE_PROVINCE_CENTROIDS = json.load(f)
    except Exception as e:
        logger.warning(f"Could not load offline province centroids: {e}")


def is_within_thailand_bounds(lat: Optional[float], lng: Optional[float]) -> bool:
    """Validate whether WGS84 coordinates fall strictly within Thailand geographic borders."""
    if lat is None or lng is None:
        return False
    return (THAI_LAT_MIN <= lat <= THAI_LAT_MAX) and (THAI_LNG_MIN <= lng <= THAI_LNG_MAX)


def clean_whitespace_and_invisible(text: str) -> str:
    """Strip zero-width spaces, non-breaking spaces, and normalize multi-spaces."""
    if not text:
        return ""
    # Remove zero-width spaces (\u200b, \ufeff) and non-breaking space (\xa0)
    cleaned = re.sub(r'[\u200b\u200c\u200d\ufeff\xa0]', ' ', text)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned.strip()


def extract_bilingual_components(raw_name: str) -> Tuple[str, str]:
    """
    Separates mixed Thai and English toponym strings.
    E.g.: 'Chiang Mai (เชียงใหม่)' -> ('Chiang Mai', 'เชียงใหม่')
    E.g.: 'แม่สาย / Mae Sai' -> ('Mae Sai', 'แม่สาย')
    """
    if not raw_name:
        return "", ""

    text = clean_whitespace_and_invisible(raw_name)

    # Check for parentheses: "NameEn (NameTh)" or "NameTh (NameEn)"
    paren_match = re.search(r'^(.*?)\s*[\(\[\{](.*?)[\)\]\}]\s*$', text)
    if paren_match:
        part1, part2 = paren_match.group(1).strip(), paren_match.group(2).strip()
        has_thai_1 = bool(re.search(r'[\u0E00-\u0E7F]', part1))
        has_thai_2 = bool(re.search(r'[\u0E00-\u0E7F]', part2))

        if has_thai_1 and not has_thai_2:
            return part2, part1
        elif not has_thai_1 and has_thai_2:
            return part1, part2

    # Check for slash or separator: "NameEn / NameTh"
    if '/' in text or '|' in text:
        parts = [p.strip() for p in re.split(r'[/|]', text) if p.strip()]
        if len(parts) >= 2:
            en_candidate = next((p for p in parts if not re.search(r'[\u0E00-\u0E7F]', p)), "")
            th_candidate = next((p for p in parts if re.search(r'[\u0E00-\u0E7F]', p)), "")
            if en_candidate or th_candidate:
                return en_candidate, th_candidate

    # Pure language detection
    has_thai = bool(re.search(r'[\u0E00-\u0E7F]', text))
    has_en = bool(re.search(r'[a-zA-Z]', text))

    if has_thai and not has_en:
        return "", text
    elif has_en and not has_thai:
        return text, ""
    else:
        # Mixed characters without delimiter: extract Thai and non-Thai spans
        th_parts = re.findall(r'[\u0E00-\u0E7F]+', text)
        en_parts = re.findall(r'[a-zA-Z0-9\s]+', text)
        return " ".join(en_parts).strip(), " ".join(th_parts).strip()


def strip_admin_affixes(name: str) -> str:
    """
    Removes administrative prefixes and suffixes from English and Thai names
    to extract the core toponym stem for indexing in OSM / Gazetteers.
    """
    if not name:
        return ""

    cleaned = clean_whitespace_and_invisible(name)

    # 1. English Affixes
    # Suffixes
    cleaned = re.sub(
        r'\s+(?:Province|District|Subdistrict|Village|Community|Municipality|City|Basin|River|Canal)$',
        '',
        cleaned,
        flags=re.IGNORECASE,
    )
    # Prefixes
    cleaned = re.sub(
        r'^(?:Amphoe|Amphur|Tambon|Tambol|Muban|Moo|Ban|Changwat|Wat|Khlong|Mae\s+Nam)\s+',
        '',
        cleaned,
        flags=re.IGNORECASE,
    )

    # 2. Thai Affixes
    cleaned = re.sub(
        r'^(?:จังหวัด|จ\.|อำเภอ|อ\.|ตำบล|ต\.|หมู่บ้าน|หมู่ที่|หมู่|ม\.|บ้าน|แม่น้ำ|คลอง|วัด)\s*',
        '',
        cleaned,
    )

    return cleaned.strip()


def expand_transliteration_variants(name_en: str) -> List[str]:
    """Generates common English transliteration spelling variants in Thailand."""
    variants = [name_en]
    lower = name_en.lower()

    # Muang <-> Mueang
    if 'mueang' in lower:
        variants.append(re.sub(r'\bmueang\b', 'Muang', name_en, flags=re.IGNORECASE))
    elif 'muang' in lower:
        variants.append(re.sub(r'\bmuang\b', 'Mueang', name_en, flags=re.IGNORECASE))

    # Hyphenated names (e.g. Mae-Sai <-> Mae Sai)
    if '-' in name_en:
        variants.append(name_en.replace('-', ' '))

    return variants


def build_hierarchical_candidate_queries(
    node: Dict[str, Any],
    is_foreign: bool = False
) -> List[Tuple[str, str, float]]:
    """
    Constructs an ordered list of candidate queries with hierarchical fallback:
    Tier 1: Exact Point Hierarchical Query (Village/POI + District + Province) [Conf 1.0]
    Tier 2: Thai Script Hierarchical Query [Conf 0.90]
    Tier 3: Subdistrict / Tambon Fallback [Conf 0.85]
    Tier 4: District / Amphoe Fallback [Conf 0.70]
    Tier 5: Province Fallback [Conf 0.50]
    """
    raw_en = node.get('text_en', '')
    raw_th = node.get('text_th', '')
    parent_path = node.get('parent_path', [])
    parent_path_str = node.get('parent_path_str', '')

    # Normalize bilingual
    norm_en, norm_th = extract_bilingual_components(raw_en)
    if not norm_en and raw_en:
        norm_en = raw_en
    if not norm_th and raw_th:
        norm_th = raw_th

    clean_stem_en = strip_admin_affixes(norm_en)
    clean_stem_th = strip_admin_affixes(norm_th)

    clean_parents = [strip_admin_affixes(p) for p in parent_path if strip_admin_affixes(p)]

    queries: List[Tuple[str, str, float]] = []

    # Case A: Explicit Foreign Articles
    if is_foreign or "China" in parent_path_str:
        if clean_stem_en:
            queries.append((f"{clean_stem_en}, China", "EXACT_FOREIGN", 0.95))
        if clean_stem_th:
            queries.append((f"{clean_stem_th}, China", "THAI_FOREIGN", 0.90))
        return queries

    # Case B: Foreign Toponym Guard — never fall back a foreign city/region to a Thai province!
    if clean_stem_en.lower() in KNOWN_FOREIGN_TOPONYMS:
        return []

    category = (node.get('category') or 'GENERAL_LOCATION').upper()

    # 1. Tier 1: Exact Hierarchical Query (English)
    en_variants = expand_transliteration_variants(clean_stem_en)
    for v in en_variants:
        if clean_parents:
            tier1_q = f"{v}, {', '.join(clean_parents)}, Thailand"
        else:
            tier1_q = f"{v}, Thailand"
        queries.append((tier1_q, "EXACT_HIERARCHICAL", 1.0))

    # 2. Tier 2: Thai Script Hierarchical Query & Direct Query
    if clean_stem_th:
        if clean_parents:
            tier2_q = f"{clean_stem_th}, {', '.join(clean_parents)}, ประเทศไทย"
            queries.append((tier2_q, "THAI_HIERARCHICAL", 0.90))
        tier2_direct = f"{clean_stem_th}, ประเทศไทย"
        queries.append((tier2_direct, "THAI_DIRECT", 0.88))

    # 3. Tier 3: Direct Raw Path String
    if parent_path_str:
        clean_raw_path = clean_whitespace_and_invisible(parent_path_str)
        if clean_raw_path and clean_raw_path not in [q[0] for q in queries]:
            queries.append((clean_raw_path, "RAW_PATH", 0.85))

    # 4. Tier 4: Intermediate Administrative Fallbacks (only for genuine Thai micro-units with District parent)
    if len(clean_parents) >= 2 and category in ('SUBDISTRICT', 'VILLAGE', 'CANAL', 'HYDRO_BODY', 'INFRASTRUCTURE'):
        district_q = f"Amphoe {clean_parents[0]}, {clean_parents[1]}, Thailand"
        queries.append((district_q, "DISTRICT_FALLBACK", 0.70))
        district_clean_q = f"{clean_parents[0]}, {clean_parents[1]}, Thailand"
        queries.append((district_clean_q, "DISTRICT_FALLBACK", 0.68))

    # 5. Tier 5: Province Fallback — allowed for PROVINCE nodes and authentic Thai-script micro-units (SUBDISTRICT/VILLAGE/CANAL),
    # never for unverified Track-2 English GENERAL_LOCATIONs or unverified DISTRICT strings
    if category == 'PROVINCE' and clean_stem_en:
        prov_q = f"{clean_stem_en}, Thailand"
        queries.append((prov_q, "PROVINCE_FALLBACK", 0.85))
    elif clean_parents and clean_stem_th and category in ('SUBDISTRICT', 'VILLAGE', 'CANAL', 'HYDRO_BODY', 'INFRASTRUCTURE'):
        prov_name = clean_parents[-1]
        prov_q = f"{prov_name}, Thailand"
        queries.append((prov_q, "PARENT_FALLBACK", 0.60))

    # Deduplicate while preserving priority order
    seen = set()
    deduped = []
    for q_str, lvl, conf in queries:
        q_norm = q_str.strip().lower()
        if q_norm and q_norm not in seen:
            seen.add(q_norm)
            deduped.append((q_str, lvl, conf))

    return deduped


def load_cache(cache_file: str) -> Dict[str, Any]:
    path = Path(cache_file)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                cache = json.load(f)
            logger.info(f"Cache loaded: {len(cache)} entries from {cache_file}")
            return cache
        except Exception as e:
            logger.warning(f"Failed to load cache: {e}. Starting with empty cache.")
            return {}
    return {}


def save_cache(cache: Dict[str, Any], cache_file: str):
    path = Path(cache_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)


def resolve_offline_province_fallback(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Resolves coordinates using pre-verified 77 Thailand Province Centroids strictly for PROVINCE nodes."""
    if (node.get('category') or '').upper() != 'PROVINCE':
        return None
    text_en = node.get('text_en', '')
    candidate_provinces = []
    if text_en:
        candidate_provinces.append(strip_admin_affixes(text_en))

    for p in candidate_provinces:
        p_clean = p.strip()
        # Direct lookup
        if p_clean in _OFFLINE_PROVINCE_CENTROIDS:
            c = _OFFLINE_PROVINCE_CENTROIDS[p_clean]
            return {
                "lat": c["lat"],
                "lng": c["lng"],
                "formatted_address": f"{p_clean}, Thailand",
                "geocode_confidence": 0.50,
                "geocode_level": "OFFLINE_PROVINCE_FALLBACK",
                "geocode_source": "Offline_Gazetteer_Centroid",
                "source_query": f"{p_clean}, Thailand",
            }

    return None


def geocode_single_node(
    node: Dict[str, Any],
    cache: Dict[str, Any],
    cache_file: str,
    is_foreign: bool = False,
    retries: int = 0,
) -> Dict[str, Any]:
    """
    Geocode a single location node using multi-tiered hierarchical fallback,
    cache lookups, hard geofence validation, and offline provincial fallback.
    """
    node_id = node.get('node_id', '')

    # 1. Check Node ID in Cache
    if node_id in cache:
        cached = cache[node_id]
        if isinstance(cached, dict):
            c_lat = cached.get('lat')
            c_lng = cached.get('lng')
            if not is_foreign and c_lat is not None and c_lng is not None:
                if not is_within_thailand_bounds(c_lat, c_lng):
                    # Invalidate out-of-bounds cache
                    logger.warning(f"    [Cache Invalidation: OOB] Node {node_id} ({c_lat}, {c_lng}) rejected.")
                else:
                    return cached
            else:
                return cached

    candidate_queries = build_hierarchical_candidate_queries(node, is_foreign=is_foreign)

    for q_str, level, base_conf in candidate_queries:
        q_cache_key = f"q:{q_str.strip().lower()}"

        # 2. Check Query String in Cache
        if q_cache_key in cache:
            cached_res = cache[q_cache_key]
            if isinstance(cached_res, dict):
                c_lat = cached_res.get('lat')
                c_lng = cached_res.get('lng')
                if not is_foreign and c_lat is not None and c_lng is not None and not is_within_thailand_bounds(c_lat, c_lng):
                    pass
                else:
                    result = dict(cached_res)
                    result["geocode_level"] = level
                    result["geocode_confidence"] = base_conf
                    cache[node_id] = result
                    save_cache(cache, cache_file)
                    return result
            continue

        # 3. Query OpenStreetMap Nominatim API
        try:
            loc = geocode_api(q_str)
            if loc:
                res_lat = loc.latitude
                res_lng = loc.longitude

                # Geofence validation for domestic Thailand articles
                if not is_foreign and not is_within_thailand_bounds(res_lat, res_lng):
                    logger.warning(f"    ✗ [OOB REJECTED] '{q_str}' → ({res_lat:.4f}, {res_lng:.4f}) outside Thailand!")
                    continue

                result = {
                    "lat": res_lat,
                    "lng": res_lng,
                    "formatted_address": loc.address,
                    "geocode_confidence": base_conf,
                    "geocode_level": level,
                    "geocode_source": "Nominatim_OSM",
                    "source_query": q_str,
                }
                cache[node_id] = result
                cache[q_cache_key] = result
                save_cache(cache, cache_file)
                logger.info(f"    ✓ [{level}] '{q_str}' → ({loc.latitude:.5f}, {loc.longitude:.5f})")
                return result
            else:
                cache[q_cache_key] = None
                save_cache(cache, cache_file)

        except GeocoderTimedOut:
            if retries < MAX_RETRIES:
                logger.warning(f"    Timeout for '{q_str}', retrying ({retries+1}/{MAX_RETRIES})...")
                time.sleep(2.0)
                return geocode_single_node(node, cache, cache_file, is_foreign, retries + 1)

        except GeocoderServiceError as e:
            if "429" in str(e):
                logger.warning(f"    Rate limited (429). Waiting {DELAY_ON_429}s...")
                time.sleep(DELAY_ON_429)
                return geocode_single_node(node, cache, cache_file, is_foreign, retries + 1)
            logger.error(f"    OSM service error on '{q_str}': {e}")
            time.sleep(2.0)

        except Exception as e:
            logger.error(f"    Unexpected geocoding error on '{q_str}': {e}")

    # 4. Offline Provincial Centroid Fallback
    if not is_foreign:
        offline_res = resolve_offline_province_fallback(node)
        if offline_res:
            cache[node_id] = offline_res
            save_cache(cache, cache_file)
            logger.info(f"    ✓ [OFFLINE_FALLBACK] '{node.get('text_en')}' → ({offline_res['lat']}, {offline_res['lng']})")
            return offline_res

    # 5. Failed Resolution Record
    failed_result = {
        "lat": None,
        "lng": None,
        "formatted_address": None,
        "geocode_confidence": 0.0,
        "geocode_level": "FAILED",
        "geocode_source": "Nominatim_OSM",
        "source_query": candidate_queries[0][0] if candidate_queries else "",
    }
    cache[node_id] = failed_result
    save_cache(cache, cache_file)
    return failed_result
