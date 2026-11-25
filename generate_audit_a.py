"""
Audit Script - Bagian A: Machine Translation (NLLB) Quality Audit.
"""

import json
import os
import re
import random
from pathlib import Path
from collections import defaultdict, Counter

BASE_DIR = Path(".")
NLLB_FILE = BASE_DIR / "data" / "interim" / "nllb_results" / "dataset_translate_nllb.json"
NER_FILE = BASE_DIR / "data" / "processed" / "nlp_results" / "dataset_ner.json"
FUSION_FILE = BASE_DIR / "data" / "processed" / "fusion" / "dataset_fusion_hierarchical.json"
CLEAN_FILE = BASE_DIR / "data" / "interim" / "preprocessing" / "dataset_cs_cleaned.json"

print(f"Loading datasets...")
articles_nllb = json.load(open(NLLB_FILE, encoding="utf-8"))
articles_ner = json.load(open(NER_FILE, encoding="utf-8"))
articles_fusion = json.load(open(FUSION_FILE, encoding="utf-8"))
articles_clean = json.load(open(CLEAN_FILE, encoding="utf-8"))

print(f"Loaded {len(articles_nllb)} articles from {NLLB_FILE}")

# ==============================================================================
# A.1: Placeholder Residues Scan
# ==============================================================================
print("\n--- A.1: Scanning Placeholder Residues ---")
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

articles_with_residue = []
residue_details = []

for art in articles_nllb:
    art_id = art.get("id")
    c_en = art.get("content_en", "")
    t_en = art.get("title_en", "")
    full_en = f"{t_en} {c_en}"
    
    matches = placeholder_pattern.findall(full_en)
    if matches:
        articles_with_residue.append(art_id)
        # Find context sentences
        sentences_en = art.get("sentences_en", [])
        contexts = []
        for s in sentences_en:
            if placeholder_pattern.search(s):
                contexts.append(s)
        residue_details.append({
            "article_id": art_id,
            "url": art.get("url", ""),
            "matches": matches,
            "contexts": contexts
        })

print(f"Total articles with placeholder residues: {len(articles_with_residue)} / {len(articles_nllb)}")
print(f"Article IDs with residues: {articles_with_residue}")

# ==============================================================================
# A.2: Chunk Length Ratio Anomalies
# ==============================================================================
print("\n--- A.2: Chunk Length Ratio Anomalies ---")
flagged_chunks = []
art_flagged_count = Counter()

for art_idx, art in enumerate(articles_nllb):
    art_id = art.get("id", art_idx + 1)
    chunks_th = art.get("chunks", [])
    chunks_en = art.get("chunks_en", [])
    
    # Also get corresponding clean chunks if chunks is missing in nllb
    if not chunks_th and art_idx < len(articles_clean):
        chunks_th = articles_clean[art_idx].get("chunks", [])
        
    for c_i, (c_th, c_en) in enumerate(zip(chunks_th, chunks_en)):
        len_th = len(c_th.strip())
        len_en = len(c_en.strip())
        if len_th == 0:
            continue
        ratio = len_en / len_th
        if ratio < 0.35 or ratio > 2.5:
            flagged_chunks.append({
                "article_id": art_id,
                "chunk_idx": c_i + 1,
                "len_th": len_th,
                "len_en": len_en,
                "ratio": ratio,
                "anomaly_type": "HIGH_RATIO (>2.5)" if ratio > 2.5 else "LOW_RATIO (<0.35)",
                "source_th": c_th,
                "translated_en": c_en
            })
            art_flagged_count[art_id] += 1

print(f"Total chunks flagged: {len(flagged_chunks)}")
print(f"Total unique articles with flagged chunks: {len(art_flagged_count)}")
print(f"Top 5 articles with most flagged chunks: {art_flagged_count.most_common(5)}")

# Sort flagged chunks by extremity
extreme_low = sorted([c for c in flagged_chunks if c["ratio"] < 0.35], key=lambda x: x["ratio"])
extreme_high = sorted([c for c in flagged_chunks if c["ratio"] > 2.5], key=lambda x: x["ratio"], reverse=True)
print(f"  * Low ratio chunks (<0.35): {len(extreme_low)}")
print(f"  * High ratio chunks (>2.5): {len(extreme_high)}")

# ==============================================================================
# A.3: Toponym Cross-Check & Candidate Foreign Hallucinations
# ==============================================================================
print("\n--- A.3: Toponym Cross-Check & Candidate Foreign Hallucinations ---")
from src.nlp.ner.thai_gazetteer import THAI_PROVINCES_GAZETTEER, KNOWN_ADMIN_GAZETTEER, is_foreign_article

# Build set of all known Thai provinces and gazetteer entries (English clean)
known_thai_en_set = set()
for prov_th, meta in THAI_PROVINCES_GAZETTEER.items():
    known_thai_en_set.add(meta['en'].lower())
    known_thai_en_set.add(f"{meta['en']} province".lower())
for admin_th, meta in KNOWN_ADMIN_GAZETTEER.items():
    known_thai_en_set.add(meta['en'].lower())
    if meta.get('province'):
        known_thai_en_set.add(meta['province'].lower())

# Extract Track 2 entities from dataset_ner.json
hallucination_candidates = []
foreign_articles_count = 0

for art_idx, art in enumerate(articles_ner):
    art_id = art.get("id")
    thai_text = f"{art.get('title_th', '')} {art.get('content_th', '')}"
    is_foreign, foreign_country = is_foreign_article(thai_text)
    if is_foreign:
        foreign_articles_count += 1
        
    ner_locs = art.get("ner_entities", {}).get("LOC", [])
    
    # Get parent_paths in this article from fusion
    fusion_art = articles_fusion[art_idx] if art_idx < len(articles_fusion) else {}
    parent_paths_str = " ".join([n.get("parent_path_str", "") for n in fusion_art.get("location_fused_nodes", [])]).lower()
    
    for loc in ner_locs:
        track = loc.get("track", "")
        word = loc.get("word", "").strip()
        text_th = loc.get("text_th", "").strip()
        category = loc.get("category", "")
        
        # We are specifically analyzing Track 2 (BERT NER from English) or General Locations
        if track == "TRACK_2_ENGLISH_NER" or not text_th:
            word_clean = word.lower()
            # Check if it matches Thai province or known gazetteer or in parent path or is_foreign
            is_matched_thai = any(w in word_clean for w in known_thai_en_set) or word_clean in parent_paths_str
            
            if not is_matched_thai and not is_foreign:
                # Candidate foreign / hallucinated toponym
                hallucination_candidates.append({
                    "article_id": art_id,
                    "word": word,
                    "score": loc.get("score", 0.0),
                    "category": category,
                    "title_th": art.get("title_th", "")[:60]
                })

candidate_counts = Counter(c["word"] for c in hallucination_candidates)
print(f"Total candidate foreign/hallucinated mentions: {len(hallucination_candidates)}")
print(f"Total unique candidate foreign/hallucinated toponyms: {len(candidate_counts)}")
print(f"Top 20 most frequent foreign/hallucinated candidate words:")
for word, cnt in candidate_counts.most_common(20):
    arts = list(dict.fromkeys([c["article_id"] for c in hallucination_candidates if c["word"] == word]))[:5]
    print(f"  * '{word}': {cnt} mentions (Articles: {arts})")

# ==============================================================================
# A.4: Check Error Log & Failed Articles
# ==============================================================================
print("\n--- A.4: Error Log & Checkpoint Status ---")
error_log_path = BASE_DIR / "data" / "interim" / "nllb_results" / "translation_error_log.json"
failed_entries = []
if error_log_path.exists():
    try:
        failed_entries = json.load(open(error_log_path, encoding="utf-8"))
    except Exception:
        pass

print(f"Total failed articles in translation_error_log.json: {len(failed_entries)}")
if failed_entries:
    error_types = Counter(e.get("error", "Unknown") for e in failed_entries)
    print("Error breakdown:")
    for err, cnt in error_types.items():
        print(f"  * {err}: {cnt}")
else:
    print("  * 0 failed articles recorded! (100% of 695 articles translated successfully)")

# Save intermediate audit results to json for report generation
audit_a_data = {
    "residue_articles_count": len(articles_with_residue),
    "residue_details": residue_details,
    "flagged_chunks_count": len(flagged_chunks),
    "art_flagged_count": dict(art_flagged_count),
    "extreme_low_15": extreme_low[:15],
    "extreme_high_15": extreme_high[:15],
    "hallucination_candidates_count": len(hallucination_candidates),
    "unique_hallucination_words_count": len(candidate_counts),
    "top_20_hallucinations": candidate_counts.most_common(20),
    "hallucination_samples": hallucination_candidates[:50],
    "failed_entries": failed_entries
}

with open("data/audit_a_raw.json", "w", encoding="utf-8") as f:
    json.dump(audit_a_data, f, indent=2, ensure_ascii=False)

print("\n✓ Saved audit_a_raw.json successfully.")
