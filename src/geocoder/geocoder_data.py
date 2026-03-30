import json
import time
import logging
from pathlib import Path
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

INPUT_FILE  = "../../data/processed/nlp_results/ner_dataset.json"
OUTPUT_FILE = "../../data/processed/geocoder/geo_dataset.json"
CACHE_FILE  = "../../data/processed/geocoder/geocode_cache.json"

# ---------------------------------------------------------------------------
# Nominatim OSM Setup
#
# OSM Usage Policy (https://operations.osmfoundation.org/policies/nominatim/):
#   1. Max 1 request per second — we use RateLimiter to enforce this
#   2. user_agent MUST identify your app + contact info (not a generic string)
#   3. Cache results aggressively — do NOT re-query the same string
#   4. No bulk/automated querying without caching
#
# IMPORTANT: Change USER_AGENT to include your real name/email.
# Using a generic user_agent risks getting IP-banned by OSM.
# ---------------------------------------------------------------------------

USER_AGENT = "flood_research_thai/1.0 (your_email@example.com)"  # <-- CHANGE THIS

geolocator = Nominatim(
    user_agent=USER_AGENT,
    timeout=10,
)

# RateLimiter enforces OSM policy: strictly 1 req/sec with automatic retry
geocode = RateLimiter(
    geolocator.geocode,
    min_delay_seconds=1.1,       # slightly above 1s to be safe
    max_retries=3,
    error_wait_seconds=5.0,      # wait 5s on transient error before retry
    swallow_exceptions=False,    # let us handle exceptions ourselves
)

# Additional safety delays on top of RateLimiter
DELAY_ON_429  = 60.0    # seconds to wait on rate-limit (HTTP 429)
MAX_RETRIES   = 3

# ---------------------------------------------------------------------------
# LOC quality filters
#
# Context: all data is Thai news about floods in Thailand.
# Helsinki (Thai→EN) translation introduces many mistranslated/garbage names.
# We filter these and always append ", Thailand" to geocode queries.
# ---------------------------------------------------------------------------

FORBIDDEN_LOC_WORDS = {
    # Geographic generics
    "earth", "world", "globe", "sea", "ocean", "gulf", "river", "canal",
    "road", "street", "lane", "floor", "field", "beach", "mountain", "island",
    # Noise from Helsinki mistranslation artifacts
    "house", "building", "hospital", "school", "office", "mall", "market",
    "station", "center", "camp", "base",
    # Wrong countries detected from mistranslated Thai media names
    "united states", "america", "americas", "england", "united kingdom",
    "south africa", "middle east", "red sea", "dead sea", "dead more",
    "korea city", "shanghai",
    # Directional words that leaked through translation
    "north", "south", "east", "west", "central",
    # Wrong country context
    "indonesia",
}

# Whitelist — known valid Thai + neighboring country locations, always kept
ALWAYS_KEEP_LOCS = {
    "thailand", "bangkok", "yala", "pattani", "songkhla", "narathiwat",
    "satun", "trang", "nakhon si thammarat", "phatthalung", "surat thani",
    "suratthani", "krabi", "phuket", "ranong", "chumphon",
    "chiang mai", "chiang rai", "ayutthaya", "nonthaburi", "pathum thani",
    "nakhon ratchasima", "ubon ratchathani", "khon kaen", "udon thani",
    "chonburi", "rayong", "prachin buri", "nakhon pathom",
    "samut prakan", "samut sakhon", "gulf of thailand",
    "vietnam", "myanmar", "laos", "cambodia", "malaysia",
}

MIN_LOC_LENGTH = 3
MIN_LOC_SCORE  = 0.75


# ---------------------------------------------------------------------------
# LOC filtering & deduplication
# ---------------------------------------------------------------------------

def is_valid_loc(loc: dict) -> bool:
    """Return True if a LOC entity is worth attempting to geocode."""
    word  = loc.get("word", "").strip()
    score = loc.get("score", 0.0)
    wl    = word.lower().rstrip(".,;-")

    if len(word) < MIN_LOC_LENGTH:
        return False
    if word.isdigit():
        return False
    if score < MIN_LOC_SCORE:
        return False
    if wl in ALWAYS_KEEP_LOCS:
        return True
    if wl in FORBIDDEN_LOC_WORDS:
        return False
    # Short tokens (≤4 chars) outside the whitelist are usually mistranslation noise
    if len(wl) <= 4:
        return False
    # Sentence fragments are not place names
    if word.count(" ") > 3:
        return False

    return True


def deduplicate_locs(locs: list[dict]) -> list[str]:
    """
    Filter valid LOC entities, sort by NER score (highest first),
    and return deduplicated name strings.
    """
    valid   = [loc for loc in locs if is_valid_loc(loc)]
    sorted_ = sorted(valid, key=lambda x: x.get("score", 0), reverse=True)

    seen, result = set(), []
    for loc in sorted_:
        key = loc["word"].lower().strip()
        if key not in seen:
            seen.add(key)
            result.append(loc["word"].strip())

    return result


# ---------------------------------------------------------------------------
# Persistent cache helpers
#
# Cache is the #1 protection against OSM bans — every unique query is stored
# (including None/failed results) so it is NEVER sent to OSM twice.
# ---------------------------------------------------------------------------

def load_cache(cache_file: str) -> dict:
    path = Path(cache_file)
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            cache = json.load(f)
        logger.info(f"Cache loaded: {len(cache)} entries from {cache_file}")
        return cache
    return {}


def save_cache(cache: dict, cache_file: str):
    path = Path(cache_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Geocoding (with cache + OSM-compliant rate limiting)
# ---------------------------------------------------------------------------

def geocode_location(query: str, cache: dict, cache_file: str, retries: int = 0) -> dict | None:
    """
    Geocode a single location name with caching and OSM-compliant rate limiting.

    - Always appends ", Thailand" for correct geographic context.
    - Cache is checked FIRST — no network call if result already cached.
    - None results are also cached to prevent repeat failed lookups.
    - RateLimiter (above) enforces the 1 req/sec OSM policy automatically.
    """
    cache_key = query.lower().strip()

    # --- Cache hit: no network call needed ---
    if cache_key in cache:
        cached = cache[cache_key]
        if cached:
            logger.info(f"    [cache hit] '{query}' → {cached['display_name'][:60]}")
        else:
            logger.info(f"    [cache hit] '{query}' → not found (cached)")
        return cached

    if retries >= MAX_RETRIES:
        logger.warning(f"    Giving up after {MAX_RETRIES} retries for: '{query}'")
        cache[cache_key] = None
        save_cache(cache, cache_file)
        return None

    # --- Network call ---
    try:
        full_query = f"{query}, Thailand"
        # RateLimiter handles the 1 req/sec delay automatically
        location   = geocode(full_query)

        result = {
            "display_name": location.address,
            "lat":          location.latitude,
            "lon":          location.longitude,
            "source_query": query,
        } if location else None

        # Always cache — including None to avoid re-querying
        cache[cache_key] = result
        save_cache(cache, cache_file)

        if result:
            logger.info(f"    ✓ '{query}' → {result['display_name'][:70]}")
        else:
            logger.info(f"    ✗ '{query}' → not found on OSM")

        return result

    except GeocoderTimedOut:
        logger.warning(f"    Timeout for '{query}', retrying ({retries+1}/{MAX_RETRIES})...")
        time.sleep(2.0)
        return geocode_location(query, cache, cache_file, retries + 1)

    except GeocoderServiceError as e:
        if "429" in str(e):
            wait = DELAY_ON_429 * (retries + 1)
            logger.warning(f"    Rate limited (429). Waiting {wait:.0f}s before retry...")
            time.sleep(wait)
            return geocode_location(query, cache, cache_file, retries + 1)
        logger.error(f"    OSM service error for '{query}': {e}")
        time.sleep(2.0)
        return None

    except Exception as e:
        logger.error(f"    Unexpected error for '{query}': {e}")
        return None


# ---------------------------------------------------------------------------
# Main processor
# ---------------------------------------------------------------------------

def process_geocoding(input_file: str, output_file: str, cache_file: str) -> list:
    """
    Load NER dataset, geocode LOC entities per record, and save.

    Geocoding strategy:
      - Candidates sorted by NER confidence score (highest first)
      - First successful geocode result is used; remaining candidates skipped
      - Cache checked before every network call — only new queries hit OSM
      - All articles about Thai floods → ", Thailand" appended to every query

    Output adds a "geocoding" field to each record:
    {
        "display_name": str,    # full address string from Nominatim/OSM
        "lat":          float,
        "lon":          float,
        "source_query": str     # which LOC name produced this result
    }
    or null if no valid location was found / all candidates failed.
    """
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            records = json.load(f)
    except FileNotFoundError:
        logger.error(f"File not found: {input_file}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}")
        return []

    cache = load_cache(cache_file)

    logger.info(f"Processing {len(records)} records")
    logger.info(f"Cache already has {len(cache)} entries — these will NOT hit OSM\n")

    results     = []
    geo_success = 0
    geo_skipped = 0
    geo_failed  = 0

    for i, record in enumerate(records):
        title     = record.get("title", "")[:65]
        raw_locs  = record.get("ner_entities", {}).get("LOC", [])
        loc_names = deduplicate_locs(raw_locs)

        logger.info(f"[{i+1}/{len(records)}] {title}")

        out = dict(record)

        if not loc_names:
            logger.info("  → No valid LOC entities, skipping geocode.")
            out["geocoding"] = None
            results.append(out)
            geo_skipped += 1
            continue

        logger.info(f"  → Candidates (by score): {loc_names}")

        geo_result = None
        for loc_name in loc_names:
            geo_result = geocode_location(loc_name, cache, cache_file)
            if geo_result:
                break   # stop at first successful result

        out["geocoding"] = geo_result
        results.append(out)

        if geo_result:
            geo_success += 1
        else:
            geo_failed += 1
            logger.info(f"  ✗ All candidates failed: {loc_names}")

    # Save output
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    logger.info(f"\n{'='*55}")
    logger.info(f"✓ Done → {output_file}")
    logger.info(f"  Total records          : {len(results)}")
    logger.info(f"  Geocoded successfully  : {geo_success}")
    logger.info(f"  Skipped (no valid LOC) : {geo_skipped}")
    logger.info(f"  Failed (LOC not found) : {geo_failed}")
    logger.info(f"  Cache size (total)     : {len(cache)} entries")

    return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    process_geocoding(INPUT_FILE, OUTPUT_FILE, CACHE_FILE)