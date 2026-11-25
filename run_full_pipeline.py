"""
Master Runner Pipeline:
1. NER Processor (Dual-Track Gazetteer + English BERT NER)
2. Hierarchical Fusion (Proximity + Gazetteer Linking & Deduplication)
3. Geocoder (OSM Nominatim with Tiered Fallback & Cache)
"""

import os
import sys
import time
import json
from pathlib import Path

# Setup sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.nlp.ner.ner_processor import EnglishBERTNERProcessor, INPUT_FILE as NER_INPUT, OUTPUT_FILE as NER_OUTPUT
from src.data_fusion.fusion_data import process_hierarchical_fusion, DEFAULT_NER_INPUT, DEFAULT_FUSION_OUTPUT
from src.geocoder.geocoder_data import process_hierarchical_geocoding, DEFAULT_INPUT_FILE as GEO_INPUT, DEFAULT_OUTPUT_FILE as GEO_OUTPUT, DEFAULT_CACHE_FILE

print("=" * 80)
print("=== MENJALANKAN PIPELINE DOWNSTREAM LENGKAP (NER -> FUSION -> GEOCODER) ===")
print("=" * 80)

# ------------------------------------------------------------------------------
# TAHAP 1: NER DUAL-TRACK EXTRACTION
# ------------------------------------------------------------------------------
print("\n>>> TAHAP 1: DUAL-TRACK NER EXTRACTION")
print(f"Input : {NER_INPUT}")
print(f"Output: {NER_OUTPUT}")

t0_ner = time.time()
ner_processor = EnglishBERTNERProcessor()
ner_results = ner_processor.process(str(NER_INPUT), str(NER_OUTPUT))
t_ner = time.time() - t0_ner

total_articles = len(ner_results)
total_t1 = sum(r.get("track_stats", {}).get("track_1_thai_gazetteer_count", 0) for r in ner_results)
total_t2 = sum(r.get("track_stats", {}).get("track_2_english_ner_count", 0) for r in ner_results)
total_t3_loc = sum(r.get("track_stats", {}).get("track_3_fused_loc_count", 0) for r in ner_results)
total_time_ents = sum(len(r.get("ner_entities", {}).get("TIME", [])) for r in ner_results)
total_qty_ents = sum(len(r.get("ner_entities", {}).get("QUANTITY", [])) for r in ner_results)

print(f"\n✓ TAHAP 1 SELESAI ({t_ner:.1f}s / {t_ner/60:.1f}m)")
print(f"  * Total Artikel Diproses : {total_articles}")
print(f"  * Total LOC Entitas (Track 3 Fused): {total_t3_loc} (Track 1 Thai: {total_t1}, Track 2 EN BERT: {total_t2})")
print(f"  * Total TIME Entitas     : {total_time_ents}")
print(f"  * Total QUANTITY/IMPACT  : {total_qty_ents}")

# ------------------------------------------------------------------------------
# TAHAP 2: HIERARCHICAL FUSION & DEDUPLICATION
# ------------------------------------------------------------------------------
print("\n" + "=" * 80)
print(">>> TAHAP 2: HIERARCHICAL DATA FUSION")
print(f"Input : {DEFAULT_NER_INPUT}")
print(f"Output: {DEFAULT_FUSION_OUTPUT}")

t0_fusion = time.time()
fusion_results = process_hierarchical_fusion(DEFAULT_NER_INPUT, DEFAULT_FUSION_OUTPUT)
t_fusion = time.time() - t0_fusion

# Hitung statistik fusion
total_fused_articles = len(fusion_results)
all_nodes = []
cat_counts = {}
for art in fusion_results:
    for node in art.get("location_fused_nodes", []):
        all_nodes.append(node)
        cat = node.get("category", "UNKNOWN")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

unique_nodes_by_key = set()
for n in all_nodes:
    unique_nodes_by_key.add((n.get("name_clean_en", ""), n.get("parent_path_str", "")))

print(f"\n✓ TAHAP 2 SELESAI ({t_fusion:.1f}s)")
print(f"  * Total Artikel dengan Lokasi : {total_fused_articles}")
print(f"  * Total Mention Lokasi Fused  : {len(all_nodes)}")
print(f"  * Total Unique Geographic Nodes: {len(unique_nodes_by_key)}")
print(f"  * Distribusi Kategori Node:")
for cat, count in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True):
    print(f"      - {cat:<18}: {count}")

# ------------------------------------------------------------------------------
# TAHAP 3: HIERARCHICAL GEOCODING (OSM NOMINATIM)
# ------------------------------------------------------------------------------
print("\n" + "=" * 80)
print(">>> TAHAP 3: HIERARCHICAL GEOCODING")
print(f"Input : {GEO_INPUT}")
print(f"Output: {GEO_OUTPUT}")
print(f"Cache : {DEFAULT_CACHE_FILE}")

t0_geo = time.time()
geo_results = process_hierarchical_geocoding(GEO_INPUT, GEO_OUTPUT, DEFAULT_CACHE_FILE)
t_geo = time.time() - t0_geo

# Hitung statistik geocoding
total_geo_nodes = 0
geocoded_success = 0
for art in geo_results:
    for node in art.get("location_fused_nodes", []):
        total_geo_nodes += 1
        if node.get("latitude") is not None and node.get("longitude") is not None:
            geocoded_success += 1

res_rate = (geocoded_success / total_geo_nodes * 100) if total_geo_nodes > 0 else 0

print(f"\n✓ TAHAP 3 SELESAI ({t_geo:.1f}s / {t_geo/60:.1f}m)")
print(f"  * Total Node Lokasi          : {total_geo_nodes}")
print(f"  * Berhasil Di-geocode (lat/lng): {geocoded_success}")
print(f"  * Resolution Rate            : {res_rate:.2f}%")

print("\n" + "=" * 80)
print(f"=== PIPELINE LENGKAP SELESAI DALAM {(t_ner + t_fusion + t_geo)/60:.1f} MENIT ===")
print("=" * 80)
