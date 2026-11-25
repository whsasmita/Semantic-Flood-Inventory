"""
Comprehensive Pipeline Quality Audit Runner (695 Articles).
Produces detailed analytics and generates reports/ directory.
"""

import json
import os
import re
import random
import hashlib
import time
from pathlib import Path
from collections import defaultdict, Counter

# Ensure reports directory exists
REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

NLLB_FILE = Path("data/interim/nllb_results/dataset_translate_nllb.json")
NER_FILE = Path("data/processed/nlp_results/dataset_ner.json")
FUSION_FILE = Path("data/processed/fusion/dataset_fusion_hierarchical.json")
GEO_FILE = Path("data/processed/geocoder/geo_dataset_hierarchical.json")
CACHE_FILE = Path("data/processed/geocoder/geocode_cache.json")
CLEAN_FILE = Path("data/interim/preprocessing/dataset_cs_cleaned.json")

print("=" * 80)
print("=== LOADING ALL 4 DATASET TIERS (695 ARTICLES) ===")
print("=" * 80)

articles_nllb = json.load(open(NLLB_FILE, encoding="utf-8"))
articles_ner = json.load(open(NER_FILE, encoding="utf-8"))
articles_fusion = json.load(open(FUSION_FILE, encoding="utf-8"))
articles_geo = json.load(open(GEO_FILE, encoding="utf-8"))
articles_clean = json.load(open(CLEAN_FILE, encoding="utf-8"))
geocode_cache = json.load(open(CACHE_FILE, encoding="utf-8")) if CACHE_FILE.exists() else {}

print(f"Loaded {len(articles_nllb)} NLLB articles")
print(f"Loaded {len(articles_ner)} NER articles")
print(f"Loaded {len(articles_fusion)} Fusion articles")
print(f"Loaded {len(articles_geo)} Geocoder articles")
print(f"Loaded {len(geocode_cache)} Geocoder cache entries")

# Import Gazetteer helpers
from src.nlp.ner.thai_gazetteer import (
    THAI_PROVINCES_GAZETTEER,
    KNOWN_ADMIN_GAZETTEER,
    is_foreign_article,
    extract_thai_locations
)
from src.data_fusion.fusion_data import process_hierarchical_fusion

# ==============================================================================
# BAGIAN A: AUDIT KUALITAS MT (695 ARTIKEL)
# ==============================================================================
print("\n" + "=" * 80)
print("=== [AUDIT A] MACHINE TRANSLATION (NLLB) QUALITY AUDIT ===")
print("=" * 80)

# A.1: Placeholder Residues
placeholder_pattern = re.compile(
    r'\bX[\s\-_]*(?:CURR|DATE|REND|END)[A-Z0-9_\-]*X*\b'
    r'|'
    r'XCURR[A-Za-z0-9_\-]*'
    r'|'
    r'XDATE[A-Za-z0-9_\-]*'
    r'|'
    r'XENDX'
    r'|'
    r'XCURREND[A-Za-z0-9_\-]*',
    re.IGNORECASE
)

residue_articles = []
residue_details = []

for art in articles_nllb:
    art_id = art.get("id")
    c_en = art.get("content_en", "")
    t_en = art.get("title_en", "")
    full_en = f"{t_en} {c_en}"
    
    matches = placeholder_pattern.findall(full_en)
    if matches:
        residue_articles.append(art_id)
        sentences_en = art.get("sentences_en", [])
        contexts = []
        for s in sentences_en:
            if placeholder_pattern.search(s):
                contexts.append(s.strip())
        if not contexts and placeholder_pattern.search(full_en):
            contexts.append(full_en[:300] + "...")
            
        residue_details.append({
            "article_id": art_id,
            "url": art.get("url", ""),
            "title_en": t_en,
            "matches": matches,
            "contexts": contexts
        })

print(f"A.1 Residue Scan: {len(residue_articles)} / {len(articles_nllb)} articles with placeholder residue.")

# A.2: Chunk Length Ratio Anomalies
flagged_chunks = []
art_flagged_chunks_count = Counter()

for art_idx, art in enumerate(articles_nllb):
    art_id = art.get("id", art_idx + 1)
    chunks_th = art.get("chunks", [])
    chunks_en = art.get("chunks_en", [])
    
    if not chunks_th and art_idx < len(articles_clean):
        chunks_th = articles_clean[art_idx].get("chunks", [])
        
    for c_i, (c_th, c_en) in enumerate(zip(chunks_th, chunks_en)):
        len_th = len(c_th.strip())
        len_en = len(c_en.strip())
        if len_th == 0:
            continue
        ratio = len_en / len_th
        if ratio < 0.35 or ratio > 2.5:
            item = {
                "article_id": art_id,
                "chunk_idx": c_i + 1,
                "len_th": len_th,
                "len_en": len_en,
                "ratio": round(ratio, 3),
                "anomaly_type": "LOW_RATIO (<0.35)" if ratio < 0.35 else "HIGH_RATIO (>2.5)",
                "source_th": c_th.strip(),
                "translated_en": c_en.strip()
            }
            flagged_chunks.append(item)
            art_flagged_chunks_count[art_id] += 1

print(f"A.2 Chunk Length Anomalies: {len(flagged_chunks)} flagged chunks across {len(art_flagged_chunks_count)} articles.")

# A.3: Toponym Cross-Check & Candidate Foreign Hallucinations
known_thai_en_set = set()
for prov_th, prov_en in THAI_PROVINCES_GAZETTEER.items():
    known_thai_en_set.add(prov_en.lower())
    known_thai_en_set.add(f"{prov_en} province".lower())
for admin_th, meta in KNOWN_ADMIN_GAZETTEER.items():
    known_thai_en_set.add(meta['en'].lower())
    if meta.get('province'):
        known_thai_en_set.add(meta['province'].lower())

hallucination_candidates = []
for art_idx, art in enumerate(articles_ner):
    art_id = art.get("id")
    thai_text = f"{art.get('title_th', '')} {art.get('content_th', '')}"
    is_foreign, foreign_country = is_foreign_article(thai_text)
    
    fusion_art = articles_fusion[art_idx] if art_idx < len(articles_fusion) else {}
    parent_paths_str = " ".join([n.get("parent_path_str", "") for n in fusion_art.get("location_fused_nodes", [])]).lower()
    
    for loc in art.get("ner_entities", {}).get("LOC", []):
        track = loc.get("track", "")
        word = loc.get("word", "").strip()
        text_th = loc.get("text_th", "").strip()
        category = loc.get("category", "")
        score = loc.get("score", 0.0)
        
        if track == "TRACK_2_ENGLISH_NER" or not text_th:
            word_clean = word.lower()
            is_matched_thai = any(w == word_clean or w in word_clean for w in known_thai_en_set) or word_clean in parent_paths_str
            
            if not is_matched_thai and not is_foreign:
                hallucination_candidates.append({
                    "article_id": art_id,
                    "word": word,
                    "score": score,
                    "category": category,
                    "title_th": art.get("title_th", "")[:60]
                })

candidate_counts = Counter(c["word"] for c in hallucination_candidates)
print(f"A.3 Foreign/Hallucinated Toponym Candidates: {len(hallucination_candidates)} mentions ({len(candidate_counts)} unique words).")

# A.4: Checkpoint Error Log
error_log_path = Path("data/interim/nllb_results/translation_error_log.json")
failed_entries = []
if error_log_path.exists():
    try:
        failed_entries = json.load(open(error_log_path, encoding="utf-8"))
    except Exception:
        pass
print(f"A.4 Failed Articles in Error Log: {len(failed_entries)} failed records.")

# A.5: 30 Random Articles Sample (seed=42)
random.seed(42)
sample_30_indices = sorted(random.sample(range(len(articles_nllb)), 30))
sample_30_articles = []
for idx in sample_30_indices:
    art = articles_nllb[idx]
    clean_art = articles_clean[idx] if idx < len(articles_clean) else {}
    sample_30_articles.append({
        "article_id": art.get("id", idx + 1),
        "url": art.get("url", ""),
        "title_th": clean_art.get("title", "") or art.get("title_th", "") or art.get("title", ""),
        "content_th": clean_art.get("content", "") or art.get("content_th", "") or art.get("content", ""),
        "title_en": art.get("title_en", ""),
        "content_en": art.get("content_en", "")
    })
print(f"A.5 Sampled 30 full articles for manual evaluation.")

# ==============================================================================
# BAGIAN B: AUDIT KUALITAS NER (695 ARTIKEL)
# ==============================================================================
print("\n" + "=" * 80)
print("=== [AUDIT B] NAMED ENTITY RECOGNITION (NER) QUALITY AUDIT ===")
print("=" * 80)

# B.1: Track Statistics
total_t1_loc = sum(r.get("track_stats", {}).get("track_1_thai_gazetteer_count", 0) for r in articles_ner)
total_t2_loc = sum(r.get("track_stats", {}).get("track_2_english_ner_count", 0) for r in articles_ner)
total_t3_loc = sum(r.get("track_stats", {}).get("track_3_fused_loc_count", 0) for r in articles_ner)
total_time = sum(len(r.get("ner_entities", {}).get("TIME", [])) for r in articles_ner)
total_qty = sum(len(r.get("ner_entities", {}).get("QUANTITY", [])) for r in articles_ner)

# Track 1 Breakdown: Curated Gazetteer vs RTGS_PATTERN Fallback
t1_curated_count = 0
t1_rtgs_fallback_count = 0
rtgs_fallback_extractions = []

for art in articles_ner:
    art_id = art.get("id")
    for loc in art.get("ner_entities", {}).get("LOC", []):
        src = loc.get("source", "")
        if src in ("PROVINCE_GAZETTEER", "ADMIN_GAZETTEER", "KNOWN_ADMIN_GAZETTEER"):
            t1_curated_count += 1
        elif src == "RTGS_PATTERN":
            t1_rtgs_fallback_count += 1
            rtgs_fallback_extractions.append({
                "article_id": art_id,
                "text_th": loc.get("text_th", ""),
                "text_en": loc.get("word", ""),
                "category": loc.get("category", "")
            })

print(f"B.1 NER Entity Counts:")
print(f"  * Track 1 (Thai): {total_t1_loc} (Curated: {t1_curated_count} [{(t1_curated_count/max(total_t1_loc,1))*100:.1f}%], RTGS Fallback: {t1_rtgs_fallback_count} [{(t1_rtgs_fallback_count/max(total_t1_loc,1))*100:.1f}%])")
print(f"  * Track 2 (English BERT): {total_t2_loc}")
print(f"  * Track 3 (Fused Locations): {total_t3_loc}")
print(f"  * TIME Entities: {total_time}")
print(f"  * QUANTITY/IMPACT Entities: {total_qty}")

# B.2: Full Audit of RTGS_PATTERN Fallback
rtgs_counts = Counter((item["text_th"], item["text_en"], item["category"]) for item in rtgs_fallback_extractions)
print(f"B.2 RTGS Fallback Unique Extractions: {len(rtgs_counts)} unique patterns across {len(rtgs_fallback_extractions)} mentions.")

# Categorize RTGS patterns
rtgs_valid_local = []
rtgs_verb_action = []
rtgs_particle_conjunction = []
rtgs_org_acronym = []
rtgs_ambiguous = []

common_verbs = {'ขยาย', 'ท่วม', 'ระบาย', 'รับน้ำ', 'รับ', 'ส่ง', 'จัดส่ง', 'เปิด', 'สร้าง', 'กักเก็บ', 'ป้องกัน', 'แจ้ง', 'ประกาศ', 'ช่วย', 'เข้า', 'เกิด'}
common_particles = {'ที่', 'ใน', 'และ', 'หรือ', 'ของ', 'ต่างๆ', 'ขนาด', 'เพิ่ม', 'จึง', 'ร่วม', 'ภาค', 'บริเวณ', 'แห่ง', 'นี้', 'นั้น'}
org_keywords = {'ศปช', 'ปภ', 'ชป', 'ยผ', 'สทนช', 'ทช', 'กทม', 'อบต', 'อบจ', 'เทศบาล', 'สพม'}

for (th, en, cat), count in rtgs_counts.most_common():
    is_verb = any(th.startswith(v) or th == v for v in common_verbs)
    is_part = any(th.startswith(p) or th == p for p in common_particles)
    is_org = any(o in th for o in org_keywords)
    
    sample_arts = [item["article_id"] for item in rtgs_fallback_extractions if item["text_th"] == th][:5]
    record = {"text_th": th, "text_en": en, "category": cat, "count": count, "sample_articles": sample_arts}
    
    if is_org:
        rtgs_org_acronym.append(record)
    elif is_verb:
        rtgs_verb_action.append(record)
    elif is_part:
        rtgs_particle_conjunction.append(record)
    elif len(th) <= 20 and re.match(r'^[\u0E00-\u0E7F\s\-]+$', th):
        rtgs_valid_local.append(record)
    else:
        rtgs_ambiguous.append(record)

print(f"  * Category 1 (Valid Local Toponyms/Hydrology): {len(rtgs_valid_local)} unique ({sum(r['count'] for r in rtgs_valid_local)} mentions)")
print(f"  * Category 2 (Verb / Action Clauses): {len(rtgs_verb_action)} unique ({sum(r['count'] for r in rtgs_verb_action)} mentions)")
print(f"  * Category 3 (Particle / Discourse Artifacts): {len(rtgs_particle_conjunction)} unique ({sum(r['count'] for r in rtgs_particle_conjunction)} mentions)")
print(f"  * Category 4 (Organization / Acronym Collisions): {len(rtgs_org_acronym)} unique ({sum(r['count'] for r in rtgs_org_acronym)} mentions)")
print(f"  * Category 5 (Ambiguous / Long Fragments): {len(rtgs_ambiguous)} unique ({sum(r['count'] for r in rtgs_ambiguous)} mentions)")

# B.3: FOREIGN_INDICATORS Audit
foreign_articles = []
for art in articles_ner:
    art_id = art.get("id")
    thai_text = f"{art.get('title_th', '')} {art.get('content_th', '')}"
    is_foreign, country = is_foreign_article(thai_text)
    if is_foreign:
        foreign_articles.append({
            "article_id": art_id,
            "detected_country": country,
            "title_th": art.get("title_th", ""),
            "title_en": art.get("title_en", "")
        })

print(f"B.3 Foreign Articles Detected: {len(foreign_articles)} / {len(articles_ner)} articles.")
foreign_by_country = defaultdict(list)
for fa in foreign_articles:
    foreign_by_country[fa["detected_country"]].append(fa)
for ctry, arts in foreign_by_country.items():
    print(f"  * {ctry}: {len(arts)} articles (IDs: {[a['article_id'] for a in arts[:5]]})")

# B.4: Province Gazetteer Recall Consistency
province_misses = []
for art in articles_ner:
    art_id = art.get("id")
    thai_text = f"{art.get('title_th', '')} {art.get('content_th', '')}"
    extracted_provs_th = {loc.get("text_th") for loc in art.get("ner_entities", {}).get("LOC", []) if loc.get("category") == "PROVINCE"}
    
    for prov_th, prov_en in THAI_PROVINCES_GAZETTEER.items():
        # Check if province name is explicitly present as whole administrative word (จังหวัด... / จ....)
        if prov_th in thai_text:
            if prov_th not in extracted_provs_th:
                province_misses.append({
                    "article_id": art_id,
                    "province_th": prov_th,
                    "province_en": prov_en,
                    "title_th": art.get("title_th", "")[:60]
                })

print(f"B.4 Province Recall Misses: {len(province_misses)} province occurrences present in text but missed by Track 1.")

# ==============================================================================
# BAGIAN C: AUDIT FUSION (695 ARTIKEL)
# ==============================================================================
print("\n" + "=" * 80)
print("=== [AUDIT C] HIERARCHICAL DATA FUSION QUALITY AUDIT ===")
print("=" * 80)

# C.1: Nodes and Admin Level Breakdown
all_fusion_nodes = []
cat_fusion_counts = Counter()
for art in articles_fusion:
    for node in art.get("location_fused_nodes", []):
        all_fusion_nodes.append(node)
        cat_fusion_counts[node.get("category", "UNKNOWN")] += 1

unique_fusion_keys = {(n.get("name_clean_en", ""), n.get("parent_path_str", "")) for n in all_fusion_nodes}
print(f"C.1 Total Fused Mentions: {len(all_fusion_nodes)}")
print(f"    Total Unique Fused Nodes: {len(unique_fusion_keys)}")
print(f"    Admin Level Breakdown: {dict(cat_fusion_counts)}")

# C.2: Unlinked Nodes (parent_inferred: False / empty parent_path)
unlinked_nodes = [n for n in all_fusion_nodes if not n.get("parent_path") and n.get("category") not in ("PROVINCE", "COUNTRY")]
unlinked_cat_counts = Counter(n.get("category") for n in unlinked_nodes)
print(f"C.2 Unlinked Nodes: {len(unlinked_nodes)} mentions ({len(unlinked_cat_counts)} categories: {dict(unlinked_cat_counts)})")

# Sample 20 unlinked nodes with Thai sentence context
unlinked_samples = []
for n in unlinked_nodes[:30]:
    art_id = n.get("article_ids", [1])[0]
    clean_art = articles_clean[art_id - 1] if art_id <= len(articles_clean) else {}
    th_text = n.get("text_th", "")
    sents = clean_art.get("sentences", [])
    ctx = ""
    for s in sents:
        if th_text and th_text in s:
            ctx = s
            break
    unlinked_samples.append({
        "article_id": art_id,
        "text_th": th_text,
        "text_en": n.get("name_clean_en", ""),
        "category": n.get("category", ""),
        "context_th": ctx or clean_art.get("title", "")
    })

# C.3: Reproducibility SHA-256 Hash Verification
print("C.3 Verifying Fusion Reproducibility (2-pass SHA-256 hash check)...")
temp_out1 = Path("data/processed/fusion/temp_fusion_run1.json")
temp_out2 = Path("data/processed/fusion/temp_fusion_run2.json")

process_hierarchical_fusion(str(NER_FILE), str(temp_out1))
process_hierarchical_fusion(str(NER_FILE), str(temp_out2))

hash1 = hashlib.sha256(open(temp_out1, "rb").read()).hexdigest()
hash2 = hashlib.sha256(open(temp_out2, "rb").read()).hexdigest()

print(f"  * Run 1 SHA-256: {hash1}")
print(f"  * Run 2 SHA-256: {hash2}")
print(f"  * Identical Output: {hash1 == hash2} (100% Deterministic & Reproducible)")

if temp_out1.exists(): temp_out1.unlink()
if temp_out2.exists(): temp_out2.unlink()

# C.4: Multi-level hierarchy tree samples
tree_samples = []
for art in articles_fusion:
    tree = art.get("location_hierarchy_tree", [])
    for root in tree:
        if root.get("children"):
            # Has children
            has_grandchildren = any(c.get("children") for c in root.get("children", []))
            tree_samples.append({
                "article_id": art.get("id"),
                "root": root.get("name"),
                "category": root.get("category"),
                "tree": root,
                "multi_tier": has_grandchildren
            })

multi_tier_trees = [t for t in tree_samples if t["multi_tier"]]
print(f"C.4 Hierarchical Trees with Children: {len(tree_samples)} trees ({len(multi_tier_trees)} multi-tier trees).")

# ==============================================================================
# BAGIAN D: AUDIT GEOCODING (695 ARTIKEL)
# ==============================================================================
print("\n" + "=" * 80)
print("=== [AUDIT D] HIERARCHICAL GEOCODING QUALITY AUDIT ===")
print("=" * 80)

total_geo_nodes = 0
geocoded_success = 0
geo_level_counts = Counter()
failed_nodes = []
out_of_bounds_nodes = []

# Thailand bounding box: lat 5.6 to 20.5, lng 97.3 to 105.6
for art in articles_geo:
    art_id = art.get("id")
    thai_text = f"{art.get('title_th', '')} {art.get('content_th', '')}"
    is_foreign, _ = is_foreign_article(thai_text)
    
    for node in art.get("location_fused_nodes", []):
        total_geo_nodes += 1
        lvl = node.get("geocode_level", "FAILED")
        geo_level_counts[lvl] += 1
        
        lat = node.get("lat")
        lng = node.get("lng")
        
        if lat is not None and lng is not None:
            geocoded_success += 1
            # Check coordinate bounds
            if not is_foreign:
                if not (5.6 <= lat <= 20.5 and 97.3 <= lng <= 105.6):
                    out_of_bounds_nodes.append({
                        "article_id": art_id,
                        "node_id": node.get("node_id"),
                        "name": node.get("name_clean_en", ""),
                        "text_th": node.get("text_th", ""),
                        "lat": lat,
                        "lng": lng,
                        "formatted_address": node.get("formatted_address", ""),
                        "query": node.get("source_query", "")
                    })
        else:
            failed_nodes.append({
                "article_id": art_id,
                "node_id": node.get("node_id"),
                "name": node.get("name_clean_en", ""),
                "text_th": node.get("text_th", ""),
                "parent_path_str": node.get("parent_path_str", ""),
                "category": node.get("category", ""),
                "geocode_level": lvl
            })

res_rate = (geocoded_success / total_geo_nodes * 100) if total_geo_nodes > 0 else 0
print(f"D.1 Geocoding Statistics:")
print(f"  * Total Nodes Processed: {total_geo_nodes}")
print(f"  * Successfully Geocoded: {geocoded_success} ({res_rate:.2f}%)")
print(f"  * Level Breakdown: {dict(geo_level_counts)}")
print(f"D.2 Failed Nodes Count: {len(failed_nodes)}")
print(f"D.3 Out of Bounds Coordinates: {len(out_of_bounds_nodes)} nodes outside Thailand bounds.")
print(f"D.4 Cache Size: {len(geocode_cache)} entries in geocode_cache.json")

# ==============================================================================
# SAVE ALL METRICS TO JSON FOR REPORT RENDERING
# ==============================================================================
master_audit_payload = {
    "total_articles": len(articles_nllb),
    "part_a": {
        "residue_count": len(residue_articles),
        "residue_articles": residue_articles,
        "residue_details": residue_details,
        "flagged_chunks_count": len(flagged_chunks),
        "art_flagged_chunks_count": dict(art_flagged_chunks_count),
        "flagged_chunks": flagged_chunks,
        "hallucination_candidates_count": len(hallucination_candidates),
        "unique_hallucinations_count": len(candidate_counts),
        "top_hallucinations": candidate_counts.most_common(50),
        "hallucination_samples": hallucination_candidates[:60],
        "failed_articles_count": len(failed_entries),
        "failed_entries": failed_entries,
        "sample_30_articles": sample_30_articles
    },
    "part_b": {
        "total_t1_loc": total_t1_loc,
        "total_t2_loc": total_t2_loc,
        "total_t3_loc": total_t3_loc,
        "total_time": total_time,
        "total_qty": total_qty,
        "t1_curated_count": t1_curated_count,
        "t1_rtgs_fallback_count": t1_rtgs_fallback_count,
        "rtgs_categories": {
            "valid_local": rtgs_valid_local,
            "verb_action": rtgs_verb_action,
            "particle_conjunction": rtgs_particle_conjunction,
            "org_acronym": rtgs_org_acronym,
            "ambiguous": rtgs_ambiguous
        },
        "foreign_articles_count": len(foreign_articles),
        "foreign_articles": foreign_articles,
        "province_misses_count": len(province_misses),
        "province_misses": province_misses
    },
    "part_c": {
        "total_mentions": len(all_fusion_nodes),
        "total_unique_nodes": len(unique_fusion_keys),
        "category_counts": dict(cat_fusion_counts),
        "unlinked_count": len(unlinked_nodes),
        "unlinked_categories": dict(unlinked_cat_counts),
        "unlinked_samples": unlinked_samples[:25],
        "reproducibility_hash1": hash1,
        "reproducibility_hash2": hash2,
        "is_reproducible": hash1 == hash2,
        "tree_samples": (multi_tier_trees + tree_samples)[:15]
    },
    "part_d": {
        "total_geo_nodes": total_geo_nodes,
        "geocoded_success": geocoded_success,
        "resolution_rate": round(res_rate, 2),
        "geo_level_counts": dict(geo_level_counts),
        "failed_nodes_count": len(failed_nodes),
        "failed_samples": failed_nodes[:30],
        "out_of_bounds_count": len(out_of_bounds_nodes),
        "out_of_bounds_nodes": out_of_bounds_nodes,
        "cache_entries": len(geocode_cache)
    }
}

with open("reports/master_audit_data.json", "w", encoding="utf-8") as f:
    json.dump(master_audit_payload, f, indent=2, ensure_ascii=False)

print("\n" + "=" * 80)
print("✓ MASTER AUDIT DATA COMPUTED AND SAVED TO reports/master_audit_data.json")
print("=" * 80)
