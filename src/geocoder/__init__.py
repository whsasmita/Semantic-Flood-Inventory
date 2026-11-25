"""
Geocoder Package for SFi (Semantic Flood Inventory)
Exposes geocoding functions, toponym normalizers, and hierarchical spatial resolvers.
"""

from src.geocoder.geocoder import (
    is_within_thailand_bounds,
    clean_whitespace_and_invisible,
    extract_bilingual_components,
    strip_admin_affixes,
    expand_transliteration_variants,
    build_hierarchical_candidate_queries,
    geocode_single_node,
    resolve_offline_province_fallback,
    load_cache,
    save_cache,
    DEFAULT_CACHE_FILE,
    DEFAULT_INPUT_FILE,
    DEFAULT_OUTPUT_FILE
)

__all__ = [
    "is_within_thailand_bounds",
    "clean_whitespace_and_invisible",
    "extract_bilingual_components",
    "strip_admin_affixes",
    "expand_transliteration_variants",
    "build_hierarchical_candidate_queries",
    "geocode_single_node",
    "resolve_offline_province_fallback",
    "load_cache",
    "save_cache",
    "DEFAULT_CACHE_FILE",
    "DEFAULT_INPUT_FILE",
    "DEFAULT_OUTPUT_FILE"
]
