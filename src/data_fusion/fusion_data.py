"""
Hierarchical Data Fusion Module (Fase 3).

Restrukturisasi pipeline: FUSION (Grouping + Hierarki + Deduplikasi) DULU,
sehingga geocoding di tahap berikutnya memiliki konteks parent (provinsi/distrik)
lengkap untuk disambiguasi toponim secara akurat.

Tugas:
1. Bangun struktur hierarki parent-child per artikel: PROVINCE > DISTRICT > SUBDISTRICT > VILLAGE
2. Hubungkan entitas hidrologi (kanal, sungai, waduk, pintu air) ke wilayah administratif terdekat
3. Lakukan resolusi parent berbasis kombinasi Gazetteer Knowledge dan Proximity Linking
4. Deduplikasi entitas dalam artikel dan lintas artikel (agregasi occurrence_count & article_ids)
5. Generate parent_path_str lengkap yang siap dikonsumsi oleh Geocoder OSM
"""

import os
import sys
import re
import json
import hashlib
import logging
from typing import TypedDict, Optional
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp.ner.thai_gazetteer import (
    THAI_PROVINCES_GAZETTEER,
    KNOWN_ADMIN_GAZETTEER,
    is_foreign_article,
)
from src.preprocessing.cs_preprocessing import tokenize_sentences

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Default file paths
DEFAULT_NER_INPUT = "data/processed/nlp_results/dataset_ner.json"
DEFAULT_FUSION_OUTPUT = "data/processed/fusion/dataset_fusion_hierarchical.json"

ADMIN_LEVELS = {
    'PROVINCE': 1,
    'DISTRICT': 2,
    'SUBDISTRICT': 3,
    'VILLAGE': 4,
    'RIVER': 5,
    'CANAL': 5,
    'BASIN': 5,
    'HYDRO_BODY': 5,
    'INFRASTRUCTURE': 5,
    'MOUNTAIN': 5,
    'STRUCTURE': 5,
    'GENERAL_LOCATION': 6,
}


def clean_admin_name(name: str) -> str:
    """Bersihkan suffix administratif bahasa Inggris untuk standardisasi query."""
    if not name:
        return ""
    cleaned = re.sub(
        r'\s+(?:Province|District|Subdistrict|Village|Community)$',
        '',
        name,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def build_parent_path_str(
    name_en: str,
    category: str,
    parent_path: list[str],
    is_foreign: bool = False,
) -> str:
    """
    Bangun parent_path_str lengkap untuk disambiguasi query Geocoding Nominatim.
    Contoh:
      - 'Tambon Sato, Amphoe Khao Saming, Trat Province, Thailand'
      - 'Amphoe Bo Rai, Trat Province, Thailand'
      - 'Trat Province, Thailand'
    """
    clean_name = clean_admin_name(name_en)

    if is_foreign:
        return f"{name_en}, China"

    if category == 'PROVINCE':
        return f"{name_en}, Thailand"

    if category == 'DISTRICT':
        if parent_path:
            prov = parent_path[0]
            return f"Amphoe {clean_name}, {prov}, Thailand"
        return f"Amphoe {clean_name}, Thailand"

    if category == 'SUBDISTRICT':
        if len(parent_path) >= 2:
            prov = parent_path[0]
            dist = clean_admin_name(parent_path[1])
            return f"Tambon {clean_name}, Amphoe {dist}, {prov}, Thailand"
        elif len(parent_path) == 1:
            prov = parent_path[0]
            return f"Tambon {clean_name}, {prov}, Thailand"
        return f"Tambon {clean_name}, Thailand"

    if category == 'VILLAGE':
        if len(parent_path) >= 2:
            prov = parent_path[0]
            dist = clean_admin_name(parent_path[1])
            return f"{name_en}, Amphoe {dist}, {prov}, Thailand"
        elif len(parent_path) == 1:
            prov = parent_path[0]
            return f"{name_en}, {prov}, Thailand"
        return f"{name_en}, Thailand"

    # Hydro / Infrastructure / Mountain / Structure
    if parent_path:
        parents_str = ", ".join(parent_path)
        return f"{name_en}, {parents_str}, Thailand"

    return f"{name_en}, Thailand"


def build_node_id(text_th: str, category: str, parent_path_str: str) -> str:
    """Generate hash unik deterministik 12 karakter untuk identifikasi node hierarkis."""
    raw = f"{category}:{text_th}:{parent_path_str}".strip().lower()
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]


def load_thai_cleaned_lookup(cs_file: str = "data/interim/preprocessing/dataset_cs_cleaned.json") -> dict[str, str]:
    """Load authentic Thai text mapping (by url and id) as fallback."""
    lookup: dict[str, str] = {}
    path = Path(cs_file)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                cs_data = json.load(f)
            for item in cs_data:
                full_th = f"{item.get('title', '')} {item.get('content', '')}".strip()
                if item.get('url'):
                    lookup[item['url']] = full_th
                if item.get('id'):
                    lookup[str(item['id'])] = full_th
        except Exception as e:
            logger.warning(f"Could not load CS fallback: {e}")
    return lookup


def fuse_article_locations(
    article_idx: int,
    article: dict,
    thai_lookup: Optional[dict[str, str]] = None,
) -> dict:
    """
    Eksekusi fusion, hierarki parent-child, dan deduplikasi lokasi untuk 1 artikel.
    Menggunakan teks Thai otentik untuk proximity linking.
    """
    # 1. Dapatkan teks Thai otentik dari title_th & content_th
    title_th = article.get('title_th', '')
    content_th = article.get('content_th', '')

    if not title_th and not content_th:
        # Coba periksa apakah title/content mengandung aksara Thai
        t_raw = article.get('title', '')
        c_raw = article.get('content', '')
        if re.search(r'[\u0E00-\u0E7F]', t_raw) or re.search(r'[\u0E00-\u0E7F]', c_raw):
            title_th = t_raw
            content_th = c_raw

    full_thai_text = f"{title_th} {content_th}".strip()

    # Fallback ke dataset_cs_cleaned.json jika field Thai belum ada di record
    if not full_thai_text and thai_lookup:
        url = article.get('url', '')
        art_id = str(article.get('id', ''))
        if url in thai_lookup:
            full_thai_text = thai_lookup[url]
        elif art_id in thai_lookup:
            full_thai_text = thai_lookup[art_id]

    is_foreign = is_foreign_article(full_thai_text) if full_thai_text else False

    raw_locs = article.get('ner_entities', {}).get('LOC', [])
    if not raw_locs:
        return {'hierarchy_tree': [], 'flattened_nodes': []}

    # 2. Kumpulkan seluruh provinsi, distrik, subdistrik yang muncul di artikel ini
    provinces_in_art: dict[str, str] = {}
    districts_in_art: dict[str, str] = {}
    subdistricts_in_art: dict[str, str] = {}

    for loc in raw_locs:
        cat = loc.get('category', 'GENERAL_LOCATION')
        text_th = loc.get('text_th', '')
        word_en = loc.get('word', '')

        if cat == 'PROVINCE':
            provinces_in_art[word_en] = text_th
        elif cat == 'DISTRICT':
            districts_in_art[word_en] = text_th
        elif cat == 'SUBDISTRICT':
            subdistricts_in_art[word_en] = text_th

    sentences = tokenize_sentences(full_thai_text) if full_thai_text else []

    # 3. Bangun hierarki parent-path untuk setiap entitas
    nodes_by_id: dict[str, dict] = {}

    for loc in raw_locs:
        cat = loc.get('category', 'GENERAL_LOCATION')
        text_th = loc.get('text_th', '')
        word_en = loc.get('word', '')
        score = loc.get('score', 1.0)
        source = loc.get('source', '')
        track = loc.get('track', '')

        parent_path: list[str] = []
        parent_inferred = True

        if is_foreign:
            parent_inferred = False
            parent_path_str = build_parent_path_str(word_en, cat, [], is_foreign=True)
        elif cat == 'PROVINCE':
            parent_path = []
            parent_inferred = True
            parent_path_str = build_parent_path_str(word_en, cat, parent_path)
        else:
            # Langkah 1: Cek metadata Gazetteer resmi
            gaz_meta = KNOWN_ADMIN_GAZETTEER.get(text_th, {})
            target_prov = gaz_meta.get('province')
            target_dist = gaz_meta.get('district')

            if target_prov:
                prov_en = f"{target_prov} Province" if not target_prov.endswith('Province') else target_prov
                parent_path.append(prov_en)

            if target_dist and cat in (
                'SUBDISTRICT', 'VILLAGE', 'CANAL', 'RIVER', 'INFRASTRUCTURE', 'MOUNTAIN', 'STRUCTURE'
            ):
                dist_en = f"{target_dist} District" if not target_dist.endswith('District') else target_dist
                parent_path.append(dist_en)

            # Langkah 2: Proximity Linking berbasis SENTENCE-SCOPE (radius <= 1 kalimat)
            if not parent_path and text_th and sentences:
                entity_sent_indices = [idx for idx, s in enumerate(sentences) if text_th in s]

                best_dist = None
                best_dist_th = None
                best_dist_delta = 999
                for d_en, d_th in districts_in_art.items():
                    if not d_th:
                        continue
                    d_indices = [idx for idx, s in enumerate(sentences) if d_th in s]
                    for e_idx in entity_sent_indices:
                        for d_idx in d_indices:
                            delta = abs(e_idx - d_idx)
                            if delta < best_dist_delta:
                                best_dist_delta = delta
                                best_dist = d_en
                                best_dist_th = d_th

                best_prov = None
                best_prov_delta = 999
                for p_en, p_th in provinces_in_art.items():
                    if not p_th:
                        continue
                    p_indices = [idx for idx, s in enumerate(sentences) if p_th in s]
                    for e_idx in entity_sent_indices:
                        for p_idx in p_indices:
                            delta = abs(e_idx - p_idx)
                            if delta < best_prov_delta:
                                best_prov_delta = delta
                                best_prov = p_en

                # Prioritaskan distrik terdekat jika delta <= 1 kalimat
                if best_dist_delta <= 1 and cat != 'DISTRICT':
                    dist_meta = KNOWN_ADMIN_GAZETTEER.get(best_dist_th, {})
                    if dist_meta.get('province'):
                        d_prov = dist_meta['province']
                        closest_prov = f"{d_prov} Province" if not d_prov.endswith('Province') else d_prov
                    elif best_prov_delta <= 1:
                        closest_prov = best_prov
                    else:
                        closest_prov = None

                    if closest_prov:
                        parent_path.append(closest_prov)
                    parent_path.append(best_dist)
                    parent_inferred = True
                elif best_prov_delta <= 1:
                    parent_path.append(best_prov)
                    parent_inferred = True

            # Langkah 3: Fallback jika hanya ada tepat 1 provinsi dominan di artikel
            if not parent_path:
                if len(provinces_in_art) == 1:
                    parent_path.append(list(provinces_in_art.keys())[0])
                    parent_inferred = True
                else:
                    parent_inferred = False

            parent_path_str = build_parent_path_str(word_en, cat, parent_path, is_foreign=False)

        node_id = build_node_id(text_th, cat, parent_path_str)

        if node_id in nodes_by_id:
            nodes_by_id[node_id]['occurrence_count'] += 1
            if article_idx not in nodes_by_id[node_id]['article_ids']:
                nodes_by_id[node_id]['article_ids'].append(article_idx)
        else:
            nodes_by_id[node_id] = {
                'node_id': node_id,
                'text_th': text_th,
                'text_en': word_en,
                'category': cat,
                'admin_level': ADMIN_LEVELS.get(cat, 6),
                'parent_path': parent_path,
                'parent_path_str': parent_path_str,
                'parent_inferred': parent_inferred,
                'confidence_score': score,
                'source': source,
                'track': track,
                'children': [],
                'occurrence_count': 1,
                'article_ids': [article_idx],
            }

    # 4. Hubungkan child nodes ke immediate parent di dalam artikel
    children_map: dict[str, list[str]] = {n_id: [] for n_id in nodes_by_id}

    for n_id, node in list(nodes_by_id.items()):
        p_path = node['parent_path']
        if p_path:
            immediate_parent_name = p_path[-1]
            for potential_parent_id, potential_parent in nodes_by_id.items():
                if potential_parent['text_en'] == immediate_parent_name or clean_admin_name(
                    potential_parent['text_en']
                ) == clean_admin_name(immediate_parent_name):
                    if n_id not in children_map[potential_parent_id]:
                        children_map[potential_parent_id].append(n_id)

    # 5. Bangun recursive multi-level hierarchy tree (deterministik)
    def _build_recursive(node_id: str, visited: set) -> dict:
        if node_id in visited:
            return {}
        visited.add(node_id)
        raw_node = nodes_by_id[node_id]
        node_copy = dict(raw_node)
        # Urutkan children berdasarkan admin_level dan nama agar deterministik
        sorted_child_ids = sorted(
            children_map.get(node_id, []),
            key=lambda cid: (nodes_by_id[cid]['admin_level'], nodes_by_id[cid]['text_en'])
        )
        node_copy['children'] = [
            _build_recursive(ch_id, visited)
            for ch_id in sorted_child_ids
            if ch_id not in visited
        ]
        return node_copy

    root_nodes = []
    # Urutkan root nodes agar deterministik
    sorted_node_ids = sorted(
        nodes_by_id.keys(),
        key=lambda nid: (nodes_by_id[nid]['admin_level'], nodes_by_id[nid]['text_en'])
    )
    for n_id in sorted_node_ids:
        node = nodes_by_id[n_id]
        if not node['parent_path'] or node['category'] == 'PROVINCE':
            root_nodes.append(_build_recursive(n_id, set()))

    return {
        'hierarchy_tree': root_nodes,
        'flattened_nodes': [nodes_by_id[nid] for nid in sorted_node_ids],
    }


def process_hierarchical_fusion(
    input_file: str = DEFAULT_NER_INPUT,
    output_file: str = DEFAULT_FUSION_OUTPUT,
) -> list[dict]:
    """
    Eksekusi proses Hierarchical Data Fusion ke seluruh dataset artikel.
    """
    logger.info(f"Loading NER dataset from: {input_file}")
    with open(input_file, 'r', encoding='utf-8') as f:
        records = json.load(f)

    logger.info(f"Processing hierarchical fusion on {len(records)} articles...")
    thai_lookup = load_thai_cleaned_lookup()

    fused_dataset = []
    global_nodes_map: dict[str, dict] = {}
    total_raw_locs = 0
    total_fused_nodes = 0

    for i, record in enumerate(records):
        art_idx = i + 1
        raw_locs = record.get('ner_entities', {}).get('LOC', [])
        total_raw_locs += len(raw_locs)

        fusion_res = fuse_article_locations(art_idx, record, thai_lookup=thai_lookup)
        article_fused_nodes = fusion_res['flattened_nodes']
        total_fused_nodes += len(article_fused_nodes)

        out_rec = dict(record)
        out_rec['location_hierarchy_tree'] = fusion_res['hierarchy_tree']
        out_rec['location_fused_nodes'] = article_fused_nodes
        fused_dataset.append(out_rec)

        # Agregasi global untuk deduplikasi lintas artikel
        for node in article_fused_nodes:
            n_id = node['node_id']
            if n_id in global_nodes_map:
                global_nodes_map[n_id]['occurrence_count'] += node['occurrence_count']
                for a_id in node['article_ids']:
                    if a_id not in global_nodes_map[n_id]['article_ids']:
                        global_nodes_map[n_id]['article_ids'].append(a_id)
            else:
                global_nodes_map[n_id] = dict(node)

    # Simpan hasil output
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(fused_dataset, f, indent=2, ensure_ascii=False)

    dedup_saved = total_raw_locs - len(global_nodes_map)

    logger.info(f"\n{'='*60}")
    logger.info(f"✓ Hierarchical Fusion complete → {output_file}")
    logger.info(f"  Total Articles Processed     : {len(records)}")
    logger.info(f"  Total Raw LOC Mentions       : {total_raw_locs}")
    logger.info(f"  Total Fused Per-Article Nodes: {total_fused_nodes}")
    logger.info(f"  Global Unique Geographic Nodes: {len(global_nodes_map)}")
    logger.info(f"  Duplicate Mentions Consolidated: {dedup_saved}")

    return fused_dataset


if __name__ == '__main__':
    process_hierarchical_fusion()