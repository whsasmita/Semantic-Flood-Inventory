"""
NLP & Geoparsing Processor Module for SFi
Integrates Preprocessing, NLLB Translation, Dual-Track NER, Hierarchical Fusion, and OSM Geocoding.
"""

import os
import sys
import re
import json
import logging
from pathlib import Path

# Setup paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp.temporal_normalizer import (
    normalize_temporal_entity,
    normalize_temporal_entities
)
from src.nlp.impact_cleaner import (
    clean_and_validate_impact,
    clean_impact_entities,
    attribute_impacts_to_locations
)
from src.preprocessing.cs_preprocessing import (
    clean_title,
    clean_content,
    tokenize_sentences,
    chunk_sentences
)
from src.nlp.ner.thai_gazetteer import (
    extract_thai_locations,
    is_foreign_article,
    THAI_PROVINCES_GAZETTEER,
    KNOWN_ADMIN_GAZETTEER
)
from src.nlp.ner.ner_processor import (
    EnglishBERTNERProcessor,
    TIME_PATTERNS,
    QUANTITY_PATTERNS,
    extract_by_regex,
    extract_quantities_bilingual,
    enrich_be_years,
    process_loc_entities,
    fuse_dual_track_locations
)
from src.data_fusion.fusion_data import (
    clean_admin_name,
    build_parent_path_str,
    build_node_id,
    fuse_article_locations,
    ADMIN_LEVELS
)
from src.geocoder.geocoder_data import (
    DEFAULT_CACHE_FILE,
    load_cache,
    save_cache,
    geocode_single_node
)
from src.ontology.build_rdf_graph import (
    is_valid_coordinate,
    EVAC_KEYWORDS_TH,
    EVAC_GENERAL_TH,
    FLOOD_KEYWORDS_TH,
    EVAC_KEYWORDS_EN,
    FLOOD_KEYWORDS_EN
)
from src.nlp_service.db import (
    fetch_article_by_id,
    update_article_translation,
    save_extracted_entities,
    update_article_status
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sfi_processor")

from src.nlp.mt.nllb_processor import (
    preprocess_thai,
    protect_thai_dates,
    restore_date_placeholders,
    protect_thai_currency,
    restore_currency_placeholders,
    protect_major_toponyms,
    restore_toponym_placeholders,
)

# Lazy-loaded Translation and NER singletons
_translation_tokenizer = None
_translation_model = None
_ner_processor_instance = None
_geocode_cache_dict = None


def get_geocode_cache():
    global _geocode_cache_dict
    if _geocode_cache_dict is None:
        cache_path = PROJECT_ROOT / DEFAULT_CACHE_FILE
        _geocode_cache_dict = load_cache(str(cache_path))
    return _geocode_cache_dict


def get_ner_processor():
    global _ner_processor_instance
    if _ner_processor_instance is None:
        logger.info("Initializing EnglishBERTNERProcessor...")
        _ner_processor_instance = EnglishBERTNERProcessor()
    return _ner_processor_instance


def batch_translate_texts(texts: list, max_length: int = 256) -> list:
    """Translate a list of Thai texts to English using NLLB with place/date protection and batched inference."""
    global _translation_tokenizer, _translation_model
    if not texts:
        return []

    # Apply protections to all texts
    protected_items = []
    for t in texts:
        if not t or not str(t).strip():
            protected_items.append(("", {}, {}, {}))
            continue
        # Preprocess text
        p_text = preprocess_thai(str(t).strip())
        p_text, p_places = protect_major_toponyms(p_text)
        p_text, p_dates = protect_thai_dates(p_text)
        p_text, p_currs = protect_thai_currency(p_text)
        protected_items.append((p_text, p_places, p_dates, p_currs))

    non_empty_indices = [i for i, (pt, _, _, _) in enumerate(protected_items) if pt]
    if not non_empty_indices:
        return ["" for _ in texts]

    try:
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
        import torch

        if _translation_tokenizer is None or _translation_model is None:
            model_name = os.getenv("NLLB_MODEL", "facebook/nllb-200-distilled-1.3B")
            logger.info(f"Loading Translation model: {model_name}...")
            device = "cuda" if torch.cuda.is_available() else "cpu"
            _translation_tokenizer = AutoTokenizer.from_pretrained(model_name, src_lang="tha_Thai")
            _translation_model = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(device)

        device = _translation_model.device
        inputs_list = [protected_items[i][0] for i in non_empty_indices]

        inputs = _translation_tokenizer(
            inputs_list,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=max_length
        ).to(device)

        forced_bos_token_id = _translation_tokenizer.convert_tokens_to_ids("eng_Latn")
        with torch.no_grad():
            generated_tokens = _translation_model.generate(
                **inputs,
                forced_bos_token_id=forced_bos_token_id,
                max_length=max_length,
                num_beams=1,
                early_stopping=True
            )

        decoded_list = _translation_tokenizer.batch_decode(generated_tokens, skip_special_tokens=True)

        # Restore placeholders
        results = ["" for _ in texts]
        for idx, dec_text in zip(non_empty_indices, decoded_list):
            _, p_places, p_dates, p_currs = protected_items[idx]
            restored = restore_currency_placeholders(dec_text, p_currs)
            restored = restore_date_placeholders(restored, p_dates)
            restored = restore_toponym_placeholders(restored, p_places)
            results[idx] = restored.strip()

        return results
    except Exception as e:
        logger.warning(f"Translation batch inference fallback: {e}")
        return [f"[Translated] {str(t)[:100]}" for t in texts]


def translate_text_nllb(text: str, max_length: int = 256) -> str:
    """Translate single Thai text to English using NLLB."""
    if not text or not str(text).strip():
        return ""
    res = batch_translate_texts([text], max_length=max_length)
    return res[0] if res else ""


# Extended Contextual Keywords for Semantic Role Disambiguation
EXTENDED_EVAC_KEYWORDS_TH = EVAC_KEYWORDS_TH + ['ศูนย์อพยพ', 'พื้นที่ปลอดภัย', 'พักพิง']
EXTENDED_FLOOD_KEYWORDS_TH = FLOOD_KEYWORDS_TH + [
    'น้ำป่า', 'ดินโคลนถล่ม', 'วิกฤต', 'ประสบภัย', 'พื้นที่เสี่ยง', 'ท่วม', 'จมน้ำ',
    'ระดับน้ำ', 'หลาก', 'ล้นตลิ่ง', 'เสียหาย', 'ระบายน้ำ'
]
EXTENDED_EVAC_KEYWORDS_EN = EVAC_KEYWORDS_EN + ['safe haven', 'evacuation zone', 'sheltered in', 'relocated']
EXTENDED_FLOOD_KEYWORDS_EN = FLOOD_KEYWORDS_EN + [
    'landslide', 'mudslide', 'disaster area', 'affected area', 'damage', 'inundated',
    'overflowing', 'crest', 'rising water', 'crisis', 'emergency'
]

# Relief/Volunteer Origin Cues (Prevent non-hazard origins like Area B from being tagged as FLOOD)
ORIGIN_KEYWORDS_TH = [
    'จาก', 'มาจาก', 'เดินทางมาจาก', 'อาสาสมัครจาก', 'ส่งความช่วยเหลือจาก',
    'ทีมกู้ภัยจาก', 'บินมาจาก', 'ระดมกำลังจาก', 'หน่วยกู้ภัยจาก'
]
ORIGIN_KEYWORDS_EN = [
    'from', 'originating from', 'dispatched from', 'traveled from',
    'volunteers from', 'personnel from', 'relief from', 'deployed from'
]


def _detect_sentence_semantic_role(node: dict, sentences_th: list[str], sentences_en: list[str]) -> str:
    """
    Determine whether a location entity is:
    - EVACUATION: safe zone, shelter, relocation destination (e.g. Area C)
    - FLOOD: inundated disaster zone / hazard site (e.g. Area A)
    - GENERAL: unaffected origin of volunteers/relief, administrative headquarters (e.g. Area B)
    """
    name_th = node.get("text_th", "")
    name_en = node.get("text_en", "")
    has_evac_cue = False
    has_flood_cue = False
    is_origin_cue = False

    if name_th and sentences_th:
        for s in sentences_th:
            if name_th in s:
                pos_loc = s.find(name_th)
                # Check evacuation cues
                if any(kw in s for kw in EXTENDED_EVAC_KEYWORDS_TH):
                    has_evac_cue = True
                elif any(kw in s for kw in EVAC_GENERAL_TH):
                    pos_evac = s.find('อพยพ')
                    if abs(pos_loc - pos_evac) <= 40:
                        has_evac_cue = True

                # Check origin / relief agent cues (e.g., "อาสาสมัครจาก กรุงเทพฯ")
                for okw in ORIGIN_KEYWORDS_TH:
                    pos_origin = s.find(okw)
                    if pos_origin != -1 and 0 <= (pos_loc - (pos_origin + len(okw))) <= 15:
                        is_origin_cue = True
                        break

                # Check flood hazard cues
                if any(kw in s for kw in EXTENDED_FLOOD_KEYWORDS_TH):
                    has_flood_cue = True

    if not (has_evac_cue and has_flood_cue) and name_en and sentences_en:
        for para in sentences_en:
            fine_sents = re.split(r'\.\s+', para)
            for s in fine_sents:
                m_loc = re.search(rf'\b{re.escape(name_en)}\b', s, re.IGNORECASE)
                if m_loc:
                    # Check evacuation cues
                    if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EXTENDED_EVAC_KEYWORDS_EN):
                        m_kws = [m for m in (re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EXTENDED_EVAC_KEYWORDS_EN) if m]
                        if m_kws:
                            m_kw = m_kws[0]
                            if abs(m_loc.start() - m_kw.start()) <= 80:
                                has_evac_cue = True

                    # Check origin / relief agent cues (e.g., "volunteers from Bangkok")
                    for okw in ORIGIN_KEYWORDS_EN:
                        m_origin = re.search(rf'\b{re.escape(okw)}\s+{re.escape(name_en)}\b', s, re.IGNORECASE)
                        if m_origin:
                            is_origin_cue = True
                            break

                    # Check flood hazard cues
                    if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EXTENDED_FLOOD_KEYWORDS_EN):
                        has_flood_cue = True

    if has_evac_cue:
        return "EVACUATION"
    if is_origin_cue and not has_evac_cue:
        # Origin of volunteers/relief without direct evacuation status is strictly GENERAL
        return "GENERAL"
    if has_flood_cue:
        return "FLOOD"
    return "GENERAL"


def translate_article_step(article_id: int) -> dict:
    """
    Step 1: Fetch article, clean text via cs_preprocessing, segment into sentences & chunks,
    translate title and all chunks using NLLB-200, and save cleaned Thai + English to DB.
    """
    article = fetch_article_by_id(article_id)
    if not article:
        raise ValueError(f"Article #{article_id} not found in database")

    raw_title = article.get("title_th") or article.get("title") or ""
    raw_content = article.get("content_raw") or article.get("content_th") or ""

    # 1. Preprocess & Clean Thai Text (cs_preprocessing)
    cleaned_title = clean_title(raw_title)
    cleaned_content = clean_content(raw_content)

    # 2. Sentence Segmentation (protecting 36+ Thai abbreviations) & Chunking (<= 800 chars)
    sentences = tokenize_sentences(cleaned_content) if cleaned_content else []
    chunks = chunk_sentences(sentences) if sentences else ([cleaned_content] if cleaned_content else [])

    # 3. Batch translate title + all chunks (in mini-batches of 4 for VRAM safety)
    all_to_translate = [cleaned_title] + chunks
    translated_all = []
    batch_size = 4
    for i in range(0, len(all_to_translate), batch_size):
        sub_batch = all_to_translate[i:i + batch_size]
        translated_all.extend(batch_translate_texts(sub_batch, max_length=512))

    title_en = translated_all[0] if len(translated_all) > 0 else cleaned_title
    translated_chunks = [c for c in translated_all[1:] if c]
    content_en = " ".join(translated_chunks) if translated_chunks else title_en
    content_summary_en = content_en[:350] if content_en else title_en

    is_foreign = is_foreign_article(f"{cleaned_title} {cleaned_content}")

    # 4. Save cleaned Thai text and English translation in DB
    update_article_translation(
        article_id=article_id,
        title_en=title_en,
        content_en=content_en,
        content_summary_en=content_summary_en,
        status="PROCESSING",
        title_th=cleaned_title,
        content_th=cleaned_content,
        is_foreign=is_foreign
    )

    return {
        "article_id": article_id,
        "title_th": cleaned_title,
        "content_th": cleaned_content,
        "sentences_count": len(sentences),
        "chunks_count": len(chunks),
        "title_en": title_en,
        "content_en": content_en,
        "content_summary_en": content_summary_en,
        "is_foreign": is_foreign,
        "status": "PROCESSING"
    }


def extract_and_geocode_step(article_id: int) -> dict:
    """
    Step 2: Dual-Track NER extraction, Hierarchical Data Fusion (Sentence-Scope Proximity),
    and OSM Nominatim Geocoding with 16,522 node cache & geofence validation.
    """
    article = fetch_article_by_id(article_id)
    if not article:
        raise ValueError(f"Article #{article_id} not found in database")

    raw_title_th = article.get("title_th") or article.get("title") or ""
    raw_content_th = article.get("content_th") or article.get("content_raw") or ""
    title_th = clean_title(raw_title_th)
    content_th = clean_content(raw_content_th)

    thai_text = f"{title_th} {content_th}".strip()
    english_text = f"{article.get('title_en', '')} {article.get('content_en', '')}".strip()

    ner = get_ner_processor()
    cache = get_geocode_cache()

    # Track 2: English BERT NER
    raw_ner = ner._run_ner(english_text) if english_text else []
    track2_locs = process_loc_entities(raw_ner)

    # Track 3: Dual-Track Fusion (Thai Gazetteer + English BERT)
    fused_locs, track1_locs, _ = fuse_dual_track_locations(thai_text, track2_locs)

    # Extract TIME (with Buddhist Era -> Common Era enrichment) & QUANTITY
    time_ents_raw = extract_by_regex(english_text, TIME_PATTERNS, "TIME") if english_text else []
    time_ents_enriched = enrich_be_years(time_ents_raw)
    qty_ents_raw = extract_quantities_bilingual(english_text, thai_text)

    # Map & Clean Quantities to Impact Records (Anti-Hallucination & Strict Ontological Categorization)
    impacts = clean_impact_entities(qty_ents_raw)

    # Map & Normalize Times (Anchor date fallback & relative resolution)
    anchor_pub_date = article.get("date") or article.get("publish_date") or article.get("created_at")
    normalized_times = normalize_temporal_entities(time_ents_enriched, anchor_date=anchor_pub_date)
    if not normalized_times and anchor_pub_date:
        normalized_times = [{
            "word": anchor_pub_date,
            "display_date": anchor_pub_date,
            "normalized_date": anchor_pub_date,
            "calendar_system": "CommonEra",
            "is_inferred_year": False
        }]
    times = [
        {
            "time_expression": t.get("display_date") or t.get("time_expression") or t.get("word", ""),
            "raw_expression": t.get("word") or t.get("time_expression", ""),
            "normalized_date": t.get("normalized_date"),
            "calendar_system": t.get("calendar_system", "CommonEra"),
            "is_inferred_year": t.get("is_inferred_year", False)
        }
        for t in normalized_times
    ]

    # Execute Full Hierarchical Data Fusion (Gazetteer + Sentence-Scope Proximity + Dominant Province Fallback)
    article_for_fusion = {
        "id": article_id,
        "title_th": title_th,
        "content_th": content_th,
        "ner_entities": {"LOC": fused_locs}
    }
    fusion_res = fuse_article_locations(article_id, article_for_fusion)
    flattened_nodes = fusion_res.get("flattened_nodes", [])

    is_foreign = bool(article.get("is_foreign")) or is_foreign_article(thai_text)
    sentences_th = tokenize_sentences(thai_text) if thai_text else []
    sentences_en = [english_text] if english_text else []

    resolved_locations = []
    cache_path = PROJECT_ROOT / DEFAULT_CACHE_FILE

    for node in flattened_nodes:
        node["is_foreign"] = is_foreign
        geocoded = geocode_single_node(node, cache, str(cache_path), is_foreign=is_foreign)

        lat = geocoded.get("lat")
        lng = geocoded.get("lng")
        geocode_level = geocoded.get("geocode_level") or ("EXACT_HIERARCHICAL" if lat is not None else "UNRESOLVED")
        geocode_source = geocoded.get("geocode_source") or "Nominatim_OSM"
        geocode_conf = geocoded.get("geocode_confidence")
        if geocode_conf is None:
            geocode_conf = 0.90 if lat is not None else 0.0

        role = _detect_sentence_semantic_role(node, sentences_th, sentences_en)

        candidate_loc = {
            "node_id": node.get("node_id"),
            "text_th": node.get("text_th") or node.get("text_en"),
            "text_en": node.get("text_en") or node.get("text_th"),
            "admin_level": node.get("admin_level", 6),
            "category": node.get("category", "GENERAL_LOCATION"),
            "lat": lat,
            "lng": lng,
            "formatted_address": geocoded.get("formatted_address") or node.get("parent_path_str"),
            "geocode_level": geocode_level,
            "geocode_source": geocode_source,
            "geocode_confidence": geocode_conf,
            "semantic_role": role,
            "parent_path": node.get("parent_path", []),
            "is_foreign": is_foreign
        }

        # Validate coordinate bounds & foreign toponym filter
        valid_coord, reason = is_valid_coordinate(candidate_loc, article_id)
        candidate_loc["validation_status"] = "PENDING" if valid_coord else "REJECTED"
        candidate_loc["rejection_reason"] = None if valid_coord else reason

        resolved_locations.append(candidate_loc)

    # Save cache if updated
    save_cache(cache, str(cache_path))

    # Track stats (including Data Fusion metrics)
    track_stats = {
        "track_1_thai_gazetteer_count": len(track1_locs),
        "track_2_english_ner_count": len(track2_locs),
        "track_3_fused_loc_count": len(fused_locs),
        "deduplicated_hierarchy_nodes": len(flattened_nodes),
        "total_locations": len(resolved_locations),
        "valid_locations_count": sum(1 for r in resolved_locations if r["validation_status"] != "REJECTED"),
        "rejected_locations_count": sum(1 for r in resolved_locations if r["validation_status"] == "REJECTED"),
        "total_impacts": len(impacts),
        "total_times": len(times)
    }

    # Save to MySQL
    save_extracted_entities(
        article_id=article_id,
        locations=resolved_locations,
        impacts=impacts,
        times=times,
        track_stats=track_stats
    )

    return {
        "article_id": article_id,
        "locations_count": len(resolved_locations),
        "impacts_count": len(impacts),
        "times_count": len(times),
        "locations": resolved_locations,
        "impacts": impacts,
        "times": times,
        "track_stats": track_stats,
        "status": "VALIDATED"
    }


def process_full_pipeline(article_id: int) -> dict:
    """
    Execute complete pipeline (Translation + NER/Geoparsing) for an article.
    """
    logger.info(f"Starting full pipeline processing for article #{article_id}")
    try:
        trans_res = translate_article_step(article_id)
    except Exception as e:
        logger.exception(f"Step 1 (Translation) failed for article #{article_id}: {str(e)}")
        raise RuntimeError(f"Step 1 (Translation) failed: {str(e)}") from e

    try:
        geo_res = extract_and_geocode_step(article_id)
    except Exception as e:
        logger.exception(f"Step 2 (NER & Geocoding) failed for article #{article_id}: {str(e)}")
        raise RuntimeError(f"Step 2 (NER & Geocoding) failed: {str(e)}") from e

    logger.info(f"Completed full pipeline for article #{article_id} successfully")
    return {
        "success": True,
        "article_id": article_id,
        "translation": trans_res,
        "extraction": geo_res,
        "status": "VALIDATED"
    }
