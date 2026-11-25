"""
Hierarchical Geocoding Module (Fase 3).

Menggunakan struktur hierarki parent-path dari tahap Fusion untuk melakukan
geocoding presisi tinggi ke OpenStreetMap Nominatim:
1. Query utama menggunakan parent_path_str lengkap (mis. 'Bo Rai, Trat, Thailand')
2. Fallback bertingkat (Tier 1: English Clean Hierarchy -> Tier 2: Thai Script -> Tier 3: Parent Fallback)
3. Caching agresif berbasis node_id untuk mencegah panggilan API berulang
4. Rate limiting ketat (1 req/detik) & User-Agent riset akademik sesuai kebijakan OSM
5. Menyematkan lat/lng, formatted_address, dan geocode_confidence ke setiap node hierarki
"""

import os
import sys
import json
import time
import logging
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Default file paths
DEFAULT_INPUT_FILE = "data/processed/fusion/dataset_fusion_hierarchical.json"
DEFAULT_OUTPUT_FILE = "data/processed/geocoder/geo_dataset_hierarchical.json"
DEFAULT_CACHE_FILE = "data/processed/geocoder/geocode_cache.json"

# Nominatim OSM Configuration
USER_AGENT = "flood_research_thai_thesis/1.0 (academic_research@university.ac.th)"
DELAY_ON_429 = 60.0
MAX_RETRIES = 3

geolocator = Nominatim(
    user_agent=USER_AGENT,
    timeout=10,
)

# RateLimiter enforces OSM policy: strictly 1 req/sec with automatic retry
geocode_api = RateLimiter(
    geolocator.geocode,
    min_delay_seconds=1.1,
    max_retries=3,
    error_wait_seconds=5.0,
    swallow_exceptions=False,
)


from src.nlp.ner.thai_gazetteer import is_foreign_article

# Thailand Bounding Box Constraints (Batas Wilayah Geografis Thailand)
THAI_LAT_MIN = 5.6
THAI_LAT_MAX = 20.5
THAI_LNG_MIN = 97.3
THAI_LNG_MAX = 105.6


def is_within_thailand(lat: float | None, lng: float | None) -> bool:
    """Cek apakah koordinat lat/lng berada di dalam batas wilayah geografis Thailand."""
    if lat is None or lng is None:
        return False
    return (THAI_LAT_MIN <= lat <= THAI_LAT_MAX) and (THAI_LNG_MIN <= lng <= THAI_LNG_MAX)


# Daftar nama negara / toponim asing global yang tidak boleh dicari dengan embel-embel ', Thailand'
KNOWN_FOREIGN_TOPONYMS: set[str] = {
    'china', "people's republic of china", 'guangxi', 'guangzhou', 'sichuan', 'gansu',
    'hangzhou', 'zhejiang', 'wenzhou', 'shenzhen', 'yantai', 'merinshan', 'zhao',
    'india', 'chennai', 'chenai', 'shillong', 'ganges', 'assam', 'bihar', 'navratna bridge',
    'nepal', 'kathmandu',
    'sri lanka', 'peradeniya', 'sinhala',
    'malaysia', 'perak', 'selangor', 'kuala lumpur',
    'indonesia', 'jakarta', 'sumatra', 'yogyakarta',
    'japan', 'tokyo', 'osaka',
    'philippines', 'manila',
    'netherlands', 'rotterdam', 'amsterdam',
    'peru', 'lima',
    'united states', 'usa', 'texas',
    'united arab emirates', 'uae', 'dubai',
    'brazil', 'praia'
}


def load_cache(cache_file: str) -> dict:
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


def save_cache(cache: dict, cache_file: str):
    path = Path(cache_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)


def clean_query_component(name: str) -> str:
    """Bersihkan descriptor administratif agar sesuai dengan indeks OSM."""
    if not name:
        return ""
    import re
    cleaned = re.sub(
        r'\s+(?:Province|District|Subdistrict|Village|Community)$',
        '',
        name,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def build_candidate_queries(node: dict, is_foreign: bool = False) -> list[tuple[str, str, float]]:
    """
    Bangun daftar kandidat query terurut prioritas (Query, Level, Base Confidence).
    Dilengkapi pre-filter proteksi toponim asing global.
    """
    name_en = node.get('text_en', '')
    name_th = node.get('text_th', '')
    cat = node.get('category', '')
    parent_path = node.get('parent_path', [])
    parent_path_str = node.get('parent_path_str', '')

    clean_en = clean_query_component(name_en)
    clean_parents = [clean_query_component(p) for p in parent_path if clean_query_component(p)]

    queries: list[tuple[str, str, float]] = []

    # Jika berita luar negeri (China, dll.)
    if is_foreign or "China" in parent_path_str:
        queries.append((f"{name_en}, China", "EXACT_FOREIGN", 0.95))
        if name_th:
            queries.append((f"{name_th}, China", "THAI_FOREIGN", 0.90))
        return queries

    # Pre-filter toponim asing: Jika nama entitas adalah toponim asing dan artikel domestik
    if clean_en.lower() in KNOWN_FOREIGN_TOPONYMS:
        if clean_parents:
            # Fallback langsung ke parent Thailand jika ada
            tier_fallback = f"{', '.join(clean_parents)}, Thailand"
            queries.append((tier_fallback, "PARENT_FALLBACK", 0.70))
        return queries

    # 1. Tier 1: Clean English Hierarchical Query (Paling Presisi)
    if clean_parents:
        tier1_q = f"{clean_en}, {', '.join(clean_parents)}, Thailand"
    else:
        tier1_q = f"{clean_en}, Thailand"
    queries.append((tier1_q, "EXACT_HIERARCHICAL", 1.0))

    # 2. Tier 2: Thai Script Hierarchical Query
    if name_th:
        if clean_parents:
            tier2_q = f"{name_th}, {', '.join(clean_parents)}, ประเทศไทย"
        else:
            tier2_q = f"{name_th}, ประเทศไทย"
        queries.append((tier2_q, "THAI_HIERARCHICAL", 0.90))

    # 3. Tier 3: Direct parent_path_str
    if parent_path_str and parent_path_str != tier1_q:
        queries.append((parent_path_str, "RAW_PATH", 0.85))

    # 4. Tier 4: Parent Fallback (Jika desa / subdistrik kecil tidak terdaftar di OSM)
    if clean_parents:
        tier4_q = f"{', '.join(clean_parents)}, Thailand"
        queries.append((tier4_q, "PARENT_FALLBACK", 0.70))

    # Deduplikasi query candidates
    seen_q = set()
    unique_queries = []
    for q, lvl, conf in queries:
        q_norm = q.strip().lower()
        if q_norm and q_norm not in seen_q:
            seen_q.add(q_norm)
            unique_queries.append((q, lvl, conf))

    return unique_queries


def geocode_single_node(
    node: dict,
    cache: dict,
    cache_file: str,
    is_foreign: bool = False,
    retries: int = 0,
) -> dict:
    """
    Geocode satu node lokasi menggunakan multi-tiered hierarchical query + cache + hard geofence validation.
    """
    node_id = node.get('node_id', '')

    # 1. Cek Cache berdasarkan node_id (dengan validasi geofence)
    if node_id in cache:
        cached = cache[node_id]
        if isinstance(cached, dict):
            c_lat = cached.get('lat')
            c_lng = cached.get('lng')
            if not is_foreign and c_lat is not None and c_lng is not None:
                if not is_within_thailand(c_lat, c_lng):
                    # Cache lama memiliki koordinat OOB yang salah sasaran, invalidate!
                    logger.warning(f"    [Cache Invalidation: OOB] Node {node_id} ({c_lat}, {c_lng}) rejected.")
                else:
                    addr = cached.get('formatted_address') or 'no address'
                    logger.info(f"    [cache hit: {node_id}] '{node.get('text_en')}' → {addr[:60]}")
                    return cached
            else:
                addr = cached.get('formatted_address') or 'no address'
                logger.info(f"    [cache hit: {node_id}] '{node.get('text_en')}' → {addr[:60]}")
                return cached

    candidate_queries = build_candidate_queries(node, is_foreign=is_foreign)

    for q_str, level, base_conf in candidate_queries:
        q_cache_key = f"q:{q_str.strip().lower()}"

        # Cek Cache query string
        if q_cache_key in cache:
            cached_res = cache[q_cache_key]
            if isinstance(cached_res, dict):
                c_lat = cached_res.get('lat')
                c_lng = cached_res.get('lng')
                if not is_foreign and c_lat is not None and c_lng is not None and not is_within_thailand(c_lat, c_lng):
                    # Invalidate OOB query cache
                    pass
                else:
                    result = dict(cached_res)
                    result["geocode_level"] = level
                    result["geocode_confidence"] = base_conf
                    cache[node_id] = result
                    save_cache(cache, cache_file)
                    addr = result.get('formatted_address') or 'no address'
                    logger.info(f"    [query cache hit] '{q_str}' → {addr[:60]}")
                    return result
            continue

        try:
            loc = geocode_api(q_str)
            if loc:
                res_lat = loc.latitude
                res_lng = loc.longitude

                # HARD GEOFENCE VALIDATION untuk artikel domestik
                if not is_foreign and not is_within_thailand(res_lat, res_lng):
                    logger.warning(f"    ✗ [OOB REJECTED] '{q_str}' → ({res_lat:.4f}, {res_lng:.4f}) outside Thailand! Trying fallback...")
                    # Coba fallback ke parent jika ada
                    clean_parents = [clean_query_component(p) for p in node.get('parent_path', []) if clean_query_component(p)]
                    if clean_parents and level != "PARENT_FALLBACK":
                        parent_q = f"{', '.join(clean_parents)}, Thailand"
                        p_loc = geocode_api(parent_q)
                        if p_loc and is_within_thailand(p_loc.latitude, p_loc.longitude):
                            fallback_res = {
                                "lat": p_loc.latitude,
                                "lng": p_loc.longitude,
                                "formatted_address": p_loc.address,
                                "geocode_confidence": 0.70,
                                "geocode_level": "PARENT_FALLBACK",
                                "geocode_source": "Nominatim_OSM (Parent Fallback from OOB)",
                                "source_query": parent_q,
                            }
                            cache[node_id] = fallback_res
                            save_cache(cache, cache_file)
                            logger.info(f"    ✓ [PARENT_FALLBACK_OOB] '{parent_q}' → ({p_loc.latitude:.5f}, {p_loc.longitude:.5f})")
                            return fallback_res

                    # Jika tidak ada parent fallback valid, tolak sepenuhnya
                    oob_failed = {
                        "lat": None,
                        "lng": None,
                        "formatted_address": None,
                        "geocode_confidence": 0.0,
                        "geocode_level": "REJECTED_OUT_OF_BOUNDS",
                        "geocode_source": "Nominatim_OSM",
                        "source_query": q_str,
                    }
                    cache[node_id] = oob_failed
                    save_cache(cache, cache_file)
                    return oob_failed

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
                logger.info(f"    ✗ '{q_str}' not found on OSM")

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


def enrich_tree_with_geocoding(tree_nodes: list[dict], geocoded_nodes_map: dict[str, dict]):
    """Update rekursif koordinat pada tree hierarchy di seluruh level kedalaman."""
    def _enrich_node(node: dict):
        n_id = node.get('node_id')
        if n_id in geocoded_nodes_map:
            geo = geocoded_nodes_map[n_id]
            node['lat'] = geo.get('lat')
            node['lng'] = geo.get('lng')
            node['formatted_address'] = geo.get('formatted_address')
            node['geocode_confidence'] = geo.get('geocode_confidence')
            node['geocode_level'] = geo.get('geocode_level')
        
        for ch in node.get('children', []):
            _enrich_node(ch)

    for root in tree_nodes:
        _enrich_node(root)


def process_hierarchical_geocoding(
    input_file: str = DEFAULT_INPUT_FILE,
    output_file: str = DEFAULT_OUTPUT_FILE,
    cache_file: str = DEFAULT_CACHE_FILE,
) -> list[dict]:
    """
    Eksekusi proses Geocoding untuk seluruh artikel dan node lokasi ter-fusi.
    """
    logger.info(f"Loading hierarchical fusion dataset from: {input_file}")
    with open(input_file, "r", encoding="utf-8") as f:
        records = json.load(f)

    cache = load_cache(cache_file)
    logger.info(f"Processing geocoding on {len(records)} articles...")

    total_nodes = 0
    success_exact = 0
    success_thai = 0
    success_fallback = 0
    failed_count = 0

    geocoded_records = []
    global_geocoded_nodes: dict[str, dict] = {}

    for i, record in enumerate(records):
        title = record.get("title", "")[:60]
        thai_text = f"{record.get('title_th', '')} {record.get('content_th', '')}".strip()
        is_foreign = is_foreign_article(thai_text)
        fused_nodes = record.get("location_fused_nodes", [])
        logger.info(f"\n[{i+1}/{len(records)}] {title} (Nodes: {len(fused_nodes)}, Foreign: {is_foreign})")

        enriched_nodes = []
        for node in fused_nodes:
            total_nodes += 1
            geo_res = geocode_single_node(node, cache, cache_file, is_foreign=is_foreign)

            enriched_node = dict(node)
            enriched_node.update(geo_res)
            enriched_nodes.append(enriched_node)
            global_geocoded_nodes[enriched_node['node_id']] = geo_res

            lvl = geo_res.get('geocode_level')
            if lvl in ('EXACT_HIERARCHICAL', 'EXACT_FOREIGN'):
                success_exact += 1
            elif lvl in ('THAI_HIERARCHICAL', 'THAI_FOREIGN', 'THAI_EXACT'):
                success_thai += 1
            elif lvl == 'PARENT_FALLBACK':
                success_fallback += 1
            else:
                failed_count += 1

        out_rec = dict(record)
        out_rec["location_fused_nodes"] = enriched_nodes

        # Update juga hierarchy_tree dengan koordinat
        hierarchy_tree = [dict(r) for r in record.get("location_hierarchy_tree", [])]
        enrich_tree_with_geocoding(hierarchy_tree, global_geocoded_nodes)
        out_rec["location_hierarchy_tree"] = hierarchy_tree

        geocoded_records.append(out_rec)

    # Simpan hasil output ke output_file dan backward-compatible geo_dataset.json
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(geocoded_records, f, indent=2, ensure_ascii=False)

    legacy_out = "data/processed/geocoder/geo_dataset.json"
    with open(legacy_out, "w", encoding="utf-8") as f:
        json.dump(geocoded_records, f, indent=2, ensure_ascii=False)

    logger.info(f"\n{'='*60}")
    logger.info(f"✓ Hierarchical Geocoding complete → {output_file}")
    logger.info(f"  Total Location Nodes Geocoded: {total_nodes}")
    logger.info(f"  Exact Hierarchical Matches   : {success_exact} ({(success_exact/max(total_nodes,1))*100:.1f}%)")
    logger.info(f"  Thai Script Matches          : {success_thai} ({(success_thai/max(total_nodes,1))*100:.1f}%)")
    logger.info(f"  Parent Fallback Matches      : {success_fallback} ({(success_fallback/max(total_nodes,1))*100:.1f}%)")
    logger.info(f"  Total Successful Geocodes    : {total_nodes - failed_count} ({((total_nodes - failed_count)/max(total_nodes,1))*100:.1f}%)")
    logger.info(f"  Failed / Unresolved          : {failed_count} ({(failed_count/max(total_nodes,1))*100:.1f}%)")
    logger.info(f"  Cache Total Entries          : {len(cache)}")

    return geocoded_records


if __name__ == "__main__":
    process_hierarchical_geocoding()