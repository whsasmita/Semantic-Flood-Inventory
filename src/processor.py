"""
Pipeline Orchestrator for SFi (Semantic Flood Inventory)
Exposes end-to-end processing pipeline integrating Preprocessing, NLLB Translation,
Dual-Track NER, Post-Processing Normalization (Temporal & Impact), and Geocoding.
"""

from src.nlp.temporal_normalizer import (
    parse_anchor_date,
    normalize_temporal_entity,
    normalize_temporal_entities
)
from src.nlp.impact_cleaner import (
    clean_and_validate_impact,
    clean_impact_entities,
    attribute_impacts_to_locations,
    classify_impact,
    extract_numeric_value,
    is_hallucinated_or_noise
)
from src.nlp_service.processor import (
    translate_article_step,
    extract_and_geocode_step,
    process_full_pipeline,
    get_geocode_cache,
    get_ner_processor
)

__all__ = [
    "parse_anchor_date",
    "normalize_temporal_entity",
    "normalize_temporal_entities",
    "clean_and_validate_impact",
    "clean_impact_entities",
    "attribute_impacts_to_locations",
    "classify_impact",
    "extract_numeric_value",
    "is_hallucinated_or_noise",
    "translate_article_step",
    "extract_and_geocode_step",
    "process_full_pipeline",
    "get_geocode_cache",
    "get_ner_processor",
]
