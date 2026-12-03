"""
Hierarchical Data Fusion Module (Fase 3 — Optimized v2).

Tugas:
1. Bersihkan artefak NER (span gabungan, kata fasilitas menempel, salah deteksi pangkat/kata kerja, ejaan diakritik)
2. Bangun struktur hierarki parent-child per artikel: PROVINCE > DISTRICT > SUBDISTRICT > VILLAGE
3. Resolusi parent deterministik berbasis 427-Amphoe Gazetteer + Sentence-Scope Proximity Linking
4. Deduplikasi kanonik lintas ejaan/transliterasi & variasi kelengkapan parent_path (build_node_id v2)
5. Generate parent_path_str bersih yang siap dikonsumsi oleh Geocoder OSM
"""

import os
import sys
import re
import json
import hashlib
import logging
from typing import Optional
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp.ner.thai_gazetteer import (
    THAI_PROVINCES_GAZETTEER,
    KNOWN_ADMIN_GAZETTEER,
    AMPHOE_PROVINCE_GAZETTEER,
    extract_thai_locations,
    is_foreign_article,
)
from src.nlp.ner.ner_processor import FORBIDDEN_NER_LOCS, clean_track2_span, _canonical_loc_key
from src.preprocessing.cs_preprocessing import tokenize_sentences

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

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

# Reverse lookup of English Province Name -> Canonical Thai Province Name
PROVINCE_EN_TO_TH: dict[str, str] = {}
PROVINCE_ALNUM_TO_CANON_EN: dict[str, str] = {}
for _pth, _pen in THAI_PROVINCES_GAZETTEER.items():
    if _pth == 'กรุงเทพฯ':
        continue
    PROVINCE_EN_TO_TH[_pen.lower()] = _pth
    PROVINCE_ALNUM_TO_CANON_EN[re.sub(r'[^a-z0-9]', '', _pen.lower())] = f"{_pen} Province"

# Canonical nationwide trans-provincial rivers & major dams (1 single node_id nationwide)
NATIONAL_HYDRO_CANONICAL: dict[str, tuple[str, str, str, str]] = {
    'chaophrayariver': ('RIVER', 'แม่น้ำเจ้าพระยา', 'Chao Phraya River', 'Bangkok Province'),
    'chaophraya': ('RIVER', 'แม่น้ำเจ้าพระยา', 'Chao Phraya River', 'Bangkok Province'),
    'mekongriver': ('RIVER', 'แม่น้ำโขง', 'Mekong River', 'Nakhon Phanom Province'),
    'mekong': ('RIVER', 'แม่น้ำโขง', 'Mekong River', 'Nakhon Phanom Province'),
    'yomriver': ('RIVER', 'แม่น้ำยม', 'Yom River', 'Sukhothai Province'),
    'pingriver': ('RIVER', 'แม่น้ำปิง', 'Ping River', 'Chiang Mai Province'),
    'wangriver': ('RIVER', 'แม่น้ำวัง', 'Wang River', 'Lampang Province'),
    'nanriver': ('RIVER', 'แม่น้ำน่าน', 'Nan River', 'Nan Province'),
    'chiriver': ('RIVER', 'แม่น้ำชี', 'Chi River', 'Khon Kaen Province'),
    'munriver': ('RIVER', 'แม่น้ำมูล', 'Mun River', 'Ubon Ratchathani Province'),
    'pasakriver': ('RIVER', 'แม่น้ำป่าสัก', 'Pa Sak River', 'Saraburi Province'),
    'thachinriver': ('RIVER', 'แม่น้ำท่าจีน', 'Tha Chin River', 'Suphan Buri Province'),
    'chaophrayadam': ('INFRASTRUCTURE', 'เขื่อนเจ้าพระยา', 'Chao Phraya Dam', 'Chai Nat Province'),
    'bhumiboldam': ('INFRASTRUCTURE', 'เขื่อนภูมิพล', 'Bhumibol Dam', 'Tak Province'),
    'sirikitdam': ('INFRASTRUCTURE', 'เขื่อนสิริกิติ์', 'Sirikit Dam', 'Uttaradit Province'),
    'pasakjolasiddam': ('INFRASTRUCTURE', 'เขื่อนป่าสักชลสิทธิ์', 'Pasak Jolasid Dam', 'Lopburi Province'),
}

# Foreign toponyms that must be ignored in domestic Thailand flood news during fusion
DOMESTIC_FOREIGN_FILTER = {
    'guangzhou', 'yangtze', 'chengdu', 'wuhan', 'kunming', 'beijing', 'shanghai',
    'xiamen', 'xinjiang', 'xinjianga', 'xianjing', 'guangdong', 'sichuan', 'zhejiang', 'hunan',
    'shenzhen', 'wenzhou', 'yantai', 'jiaxing', 'macao', 'macau', 'gansu', 'guangxi',
    'jining', 'jiangsu', 'shandong', 'hangzhou', 'fujian', 'taizhou', 'chongqing',
    'tianjin', 'hubei', 'jiangxi', 'shaanxi', 'yunnan', 'guizhou', 'hainan', 'liaoning',
    'jilin', 'heilongjiang', 'qinghai', 'ningxia', 'tibet', 'taiwan', 'taipei', 'nanjing',
    'mingzhou', 'merinshan', 'zhao', 'egao', 'nagano', 'pyongyang', 'ostrava', 'ossetia',
    'punanegara', 'ganges', 'chennai', 'chenai', 'shillong', 'selangor', 'peradeniya',
    'peradeya', 'danang', 'da nang', 'rotterdam', 'netherlands', 'perak', 'kathmandu',
    'maharashtra', 'bangalore', 'sikkim', 'kashmir', 'punjab', 'kerala', 'sri lanka',
    'colombo', 'manila', 'hanoi', 'jakarta', 'kuala lumpur', 'singapore', 'yangon',
    'mumbai', 'delhi', 'tokyo', 'seoul', 'london', 'paris', 'dubai', 'texas', 'brazil',
    'indonesia', 'vietnam', 'malaysia', 'australia', 'bengal',
}
# Track 2 generic / facility / foreign / noise patterns to drop
TRACK2_NOISE_PATTERNS = re.compile(
    r'\b(?:police\s+station|court\s+house|conference\s+hall|embassy|wonton|noodle|surf|'
    r'prefecture|autonomous\s+region|county|ward|street|lane|avenue|boulevard|road|'
    r'melwater|ocean|sea|gulf\s+of\s+thailand|kingdom\s+of\s+thailand|^thailand$|'
    r'square\s+\d+|metropolitan\s+municipality)\b',
    re.IGNORECASE,
)


def clean_admin_name(name: str) -> str:
    """Bersihkan prefix/suffix administratif bahasa Inggris untuk standardisasi nama."""
    if not name:
        return ""
    cleaned = re.sub(
        r'\s+(?:Province|District|Subdistrict|Village|Community|Municipality|Metropolitan\s+Municipality)$',
        '',
        name,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'^(?:Amphoe|Amphur|Tambon|Tambol|Muban|Ban|Changwat)\s+',
        '',
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def normalize_thai_stem(text_th: str) -> str:
    """Normalisasi aksara Thai sebelum pembentukan node_id (hapus prefix administratif & samakan alias)."""
    if not text_th:
        return ""
    s = text_th.strip()
    if s in ('กรุงเทพฯ', 'กทม.', 'กทม', 'กรุงเทพ'):
        return 'กรุงเทพมหานคร'
    s = re.sub(
        r'^(?:จังหวัด|จ\.|อำเภอ|อ\.|เขต|ตำบล|ต\.|แขวง|หมู่บ้าน|หมู่ที่\s*\d+|บ้าน|ชุมชน|เทศบาลนคร|เทศบาลเมือง|เทศบาลตำบล)\s*',
        '',
        s,
    )
    s = re.sub(r'\s+', '', s)
    return s


def extract_canonical_province_key(parent_path: Optional[list[str]], parent_path_str: str) -> str:
    """Ekstrak kunci provinsi induk kanonik agar perbedaan kelengkapan distrik di tengah path tidak memecah node_id."""
    candidates = []
    if parent_path:
        candidates.extend(parent_path)
    if parent_path_str:
        candidates.extend([p.strip() for p in parent_path_str.split(',')])

    for c in candidates:
        c_alnum = re.sub(r'[^a-z0-9]', '', clean_admin_name(c).lower())
        if c_alnum in PROVINCE_ALNUM_TO_CANON_EN:
            return c_alnum
    if parent_path_str and 'china' in parent_path_str.lower():
        return 'china'
    return 'thailand'


def build_parent_path_str(
    name_en: str,
    category: str,
    parent_path: list[str],
    is_foreign: bool = False,
) -> str:
    """Bangun parent_path_str lengkap untuk disambiguasi query Geocoding Nominatim."""
    clean_name = clean_admin_name(name_en)

    if is_foreign:
        return f"{name_en}, China"

    if category == 'PROVINCE':
        return f"{clean_name} Province, Thailand"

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

    if parent_path:
        parents_str = ", ".join(parent_path)
        return f"{name_en}, {parents_str}, Thailand"

    return f"{name_en}, Thailand"


def build_node_id(
    text_th: str,
    category: str,
    parent_path_str: str,
    text_en: str = "",
    parent_path: Optional[list[str]] = None,
) -> str:
    """
    Generate hash unik deterministik 12 karakter yang tahan variasi ejaan/transliterasi
    maupun perbedaan kelengkapan sub-path administratif.
    """
    cat_norm = (category or 'GENERAL_LOCATION').upper()
    if cat_norm in ('RIVER', 'CANAL', 'BASIN', 'HYDRO_BODY', 'INFRASTRUCTURE', 'STRUCTURE', 'MOUNTAIN'):
        cat_group = 'HYDRO'
    else:
        cat_group = cat_norm

    en_alnum = re.sub(r'[^a-z0-9]', '', clean_admin_name(text_en).lower())
    en_full_alnum = re.sub(r'[^a-z0-9]', '', (text_en or '').lower())
    if en_full_alnum in NATIONAL_HYDRO_CANONICAL:
        _, c_th, _, c_prov = NATIONAL_HYDRO_CANONICAL[en_full_alnum]
        raw = f"HYDRO:{c_th}:{re.sub(r'[^a-z0-9]', '', clean_admin_name(c_prov).lower())}"
        return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]

    th_stem = normalize_thai_stem(text_th)
    if cat_norm == 'PROVINCE':
        if not th_stem and en_alnum in PROVINCE_ALNUM_TO_CANON_EN:
            canon_en = PROVINCE_ALNUM_TO_CANON_EN[en_alnum].replace(' Province', '')
            th_stem = PROVINCE_EN_TO_TH.get(canon_en.lower(), en_alnum)
        raw = f"PROVINCE:{th_stem or en_alnum}"
        return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]

    prov_key = extract_canonical_province_key(parent_path, parent_path_str)
    stem_key = th_stem if th_stem else (en_alnum or re.sub(r'[^a-z0-9]', '', parent_path_str.split(',')[0].lower()))
    raw = f"{cat_group}:{stem_key}:{prov_key}"
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]


def _normalize_and_clean_article_locs(raw_locs: list[dict], full_thai_text: str, is_foreign: bool) -> list[dict]:
    """
    Re-synchronize Track 1 from authentic Thai text (using 427-Amphoe gazetteer + rank-safe RTGS)
    and sanitize/de-agglomerate Track 2 English BERT NER spans.
    """
    cleaned_locs: list[dict] = []
    seen_keys: set[str] = set()

    # 1. Authoritative Track 1 extraction from Thai text if available
    if full_thai_text and not is_foreign:
        t1_fresh = extract_thai_locations(full_thai_text)
        for ent in t1_fresh:
            en_name = ent['text_en']
            th_name = ent['text_th']
            if th_name == 'กรุงเทพฯ':
                th_name = 'กรุงเทพมหานคร'
                en_name = 'Bangkok Province'
            k = _canonical_loc_key(en_name)
            if k:
                seen_keys.add(k)
            cleaned_locs.append({
                'word': en_name,
                'text_th': th_name,
                'category': ent['category'],
                'score': round(float(ent['confidence']), 4),
                'source': ent['source'],
                'track': 'TRACK_1_THAI_GAZETTEER',
            })
    else:
        for loc in raw_locs:
            if loc.get('track') == 'TRACK_1_THAI_GAZETTEER' or loc.get('text_th'):
                w = loc.get('word') or loc.get('text_en') or ''
                k = _canonical_loc_key(w)
                if k:
                    seen_keys.add(k)
                cleaned_locs.append(dict(loc))

    # Build lookup of known English district/amphoe names from KNOWN_ADMIN_GAZETTEER + AMPHOE_PROVINCE_GAZETTEER
    en_gaz_lookup: dict[str, tuple[str, dict]] = {}
    for kth, meta in {**AMPHOE_PROVINCE_GAZETTEER, **KNOWN_ADMIN_GAZETTEER}.items():
        ak = _canonical_loc_key(meta['en'])
        if ak and ak not in en_gaz_lookup:
            en_gaz_lookup[ak] = (kth, meta)

    # 2. Sanitize & de-agglomerate Track 2 spans
    for loc in raw_locs:
        if loc.get('track') == 'TRACK_1_THAI_GAZETTEER' or loc.get('text_th'):
            continue
        w_raw = loc.get('word') or loc.get('text_en') or ''
        w = clean_track2_span(w_raw)
        if not w or len(w) < 3:
            continue
        if w.lower() in FORBIDDEN_NER_LOCS or TRACK2_NOISE_PATTERNS.search(w):
            continue
        if not is_foreign and any(re.search(rf'\b{re.escape(fc)}\b', w.lower()) for fc in DOMESTIC_FOREIGN_FILTER):
            continue

        # Check if span is a multi-province concatenation (e.g. "Songkhla Trang Nakhon Si Thammarat")
        matched_provs_in_span = []
        w_low = w.lower()
        for p_en in sorted(PROVINCE_EN_TO_TH.keys(), key=len, reverse=True):
            if re.search(rf'\b{re.escape(p_en)}\b', w_low):
                matched_provs_in_span.append(p_en)
        if len(matched_provs_in_span) >= 2:
            for p_en in matched_provs_in_span:
                p_canon = f"{p_en.title()} Province"
                pk = _canonical_loc_key(p_canon)
                if pk not in seen_keys:
                    seen_keys.add(pk)
                    cleaned_locs.append({
                        'word': p_canon,
                        'text_th': PROVINCE_EN_TO_TH[p_en],
                        'category': 'PROVINCE',
                        'score': 0.95,
                        'source': 'PROVINCE_DEAGGLOMERATED',
                        'track': 'TRACK_1_THAI_GAZETTEER',
                    })
            continue

        # Strip trailing "<KnownProvince> Province" from merged District+Province spans (e.g. "Hat Yai Songkhla Province")
        inferred_prov_hint = None
        if len(matched_provs_in_span) == 1:
            p_en = matched_provs_in_span[0]
            stripped_w = re.sub(rf'\s*,?\s*\b{re.escape(p_en)}(?:\s+province)?\s*$', '', w, flags=re.I).strip()
            if stripped_w and len(stripped_w) >= 3 and stripped_w.lower() not in ('mueang', 'muang', 'amphoe', 'city'):
                w = stripped_w
                inferred_prov_hint = f"{p_en.title()} Province"

        full_alnum = re.sub(r'[^a-z0-9]', '', w.lower())
        if full_alnum in NATIONAL_HYDRO_CANONICAL:
            c_cat, c_th, c_en, c_prov = NATIONAL_HYDRO_CANONICAL[full_alnum]
            hk = _canonical_loc_key(c_en)
            if hk not in seen_keys:
                seen_keys.add(hk)
                cleaned_locs.append({
                    'word': c_en,
                    'text_th': c_th,
                    'category': c_cat,
                    'score': 0.95,
                    'source': 'NATIONAL_HYDRO_CANON',
                    'track': 'TRACK_1_THAI_GAZETTEER',
                    'prov_hint': c_prov,
                })
            continue

        norm_k = _canonical_loc_key(w)
        if not norm_k or len(norm_k) < 3 or norm_k in seen_keys:
            continue

        # Upgrade Track 2 span to canonical Track 1 Gazetteer entry if it matches a known Thai province/amphoe!
        if norm_k in PROVINCE_ALNUM_TO_CANON_EN and not is_foreign:
            p_canon = PROVINCE_ALNUM_TO_CANON_EN[norm_k]
            p_th = PROVINCE_EN_TO_TH.get(p_canon.replace(' Province', '').lower(), '')
            seen_keys.add(norm_k)
            cleaned_locs.append({
                'word': p_canon,
                'text_th': p_th,
                'category': 'PROVINCE',
                'score': 0.95,
                'source': 'PROVINCE_CANON_MATCH',
                'track': 'TRACK_1_THAI_GAZETTEER',
            })
            continue

        if norm_k in en_gaz_lookup and not is_foreign:
            kth, meta = en_gaz_lookup[norm_k]
            seen_keys.add(norm_k)
            cleaned_locs.append({
                'word': meta['en'],
                'text_th': kth,
                'category': meta['type'],
                'score': 0.92,
                'source': 'ADMIN_GAZ_CANON_MATCH',
                'track': 'TRACK_1_THAI_GAZETTEER',
            })
            continue

        # Skip merged residual spans containing an already-known toponym
        if any(len(sk) >= 5 and sk in norm_k for sk in seen_keys):
            continue

        seen_keys.add(norm_k)
        cleaned_locs.append({
            'word': w,
            'text_th': '',
            'category': loc.get('category', 'GENERAL_LOCATION'),
            'score': round(float(loc.get('score', 0.8)), 4),
            'source': loc.get('source', 'BERT_NER'),
            'track': 'TRACK_2_ENGLISH_NER',
            'prov_hint': inferred_prov_hint,
        })

    return cleaned_locs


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
    Eksekusi fusion, pembersihan span, hierarki parent-child, dan deduplikasi lokasi kanonik untuk 1 artikel.
    """
    title_th = article.get('title_th', '')
    content_th = article.get('content_th', '')

    if not title_th and not content_th:
        t_raw = article.get('title', '')
        c_raw = article.get('content', '')
        if re.search(r'[\u0E00-\u0E7F]', t_raw) or re.search(r'[\u0E00-\u0E7F]', c_raw):
            title_th = t_raw
            content_th = c_raw

    full_thai_text = f"{title_th} {content_th}".strip()

    if not full_thai_text and thai_lookup:
        url = article.get('url', '')
        art_id = str(article.get('id', ''))
        if url in thai_lookup:
            full_thai_text = thai_lookup[url]
        elif art_id in thai_lookup:
            full_thai_text = thai_lookup[art_id]

    is_foreign = is_foreign_article(full_thai_text) if full_thai_text else False

    raw_locs_input = article.get('ner_entities', {}).get('LOC', [])
    raw_locs = _normalize_and_clean_article_locs(raw_locs_input, full_thai_text, is_foreign)
    if not raw_locs:
        return {'hierarchy_tree': [], 'flattened_nodes': []}

    provinces_in_art: dict[str, str] = {}
    districts_in_art: dict[str, str] = {}

    for loc in raw_locs:
        cat = loc.get('category', 'GENERAL_LOCATION')
        text_th = loc.get('text_th', '')
        word_en = loc.get('word', '')
        if cat == 'PROVINCE':
            provinces_in_art[word_en] = text_th
        elif cat == 'DISTRICT':
            districts_in_art[word_en] = text_th

    sentences = tokenize_sentences(full_thai_text) if full_thai_text else []
    nodes_by_id: dict[str, dict] = {}

    for loc in raw_locs:
        cat = loc.get('category', 'GENERAL_LOCATION')
        text_th = loc.get('text_th', '')
        word_en = loc.get('word', '')
        score = loc.get('score', 1.0)
        source = loc.get('source', '')
        track = loc.get('track', '')
        prov_hint = loc.get('prov_hint')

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
            # Langkah 1: Cek metadata Gazetteer resmi (mencakup 427 Amphoe terverifikasi OSM)
            gaz_meta = (
                KNOWN_ADMIN_GAZETTEER.get(text_th)
                or AMPHOE_PROVINCE_GAZETTEER.get(text_th)
                or KNOWN_ADMIN_GAZETTEER.get(normalize_thai_stem(text_th))
                or AMPHOE_PROVINCE_GAZETTEER.get(normalize_thai_stem(text_th))
                or {}
            )
            target_prov = gaz_meta.get('province')
            target_dist = gaz_meta.get('district')

            # Khusus 'เมือง' generik: pasangkan hanya dengan provinsi terdekat di kalimat yang sama
            if normalize_thai_stem(text_th) == 'เมือง' and cat == 'DISTRICT' and not target_prov:
                if len(provinces_in_art) == 1:
                    only_p = list(provinces_in_art.keys())[0].replace(' Province', '')
                    if only_p != 'Bangkok':
                        target_prov = only_p
                        word_en = f"Mueang {only_p} District"
                        text_th = f"เมือง{PROVINCE_EN_TO_TH.get(only_p.lower(), '')}"

            if target_prov:
                prov_en = f"{target_prov} Province" if not target_prov.endswith('Province') else target_prov
                parent_path.append(prov_en)
            elif prov_hint:
                parent_path.append(prov_hint)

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

                if best_dist_delta <= 1 and cat != 'DISTRICT':
                    dist_meta = (
                        KNOWN_ADMIN_GAZETTEER.get(best_dist_th)
                        or AMPHOE_PROVINCE_GAZETTEER.get(best_dist_th)
                        or KNOWN_ADMIN_GAZETTEER.get(normalize_thai_stem(best_dist_th))
                        or AMPHOE_PROVINCE_GAZETTEER.get(normalize_thai_stem(best_dist_th))
                        or {}
                    )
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

            # Langkah 3: Fallback jika hanya ada tepat 1 provinsi dominan di artikel (hanya untuk entitas bertanda aksara Thai)
            if not parent_path:
                if len(provinces_in_art) == 1 and text_th:
                    parent_path.append(list(provinces_in_art.keys())[0])
                    parent_inferred = True
                else:
                    parent_inferred = False

            parent_path_str = build_parent_path_str(word_en, cat, parent_path, is_foreign=False)

        node_id = build_node_id(text_th, cat, parent_path_str, text_en=word_en, parent_path=parent_path)

        if node_id in nodes_by_id:
            nodes_by_id[node_id]['occurrence_count'] += 1
            if not nodes_by_id[node_id]['text_th'] and text_th:
                nodes_by_id[node_id]['text_th'] = text_th
            if len(parent_path) > len(nodes_by_id[node_id]['parent_path']):
                nodes_by_id[node_id]['parent_path'] = parent_path
                nodes_by_id[node_id]['parent_path_str'] = parent_path_str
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

    children_map: dict[str, list[str]] = {n_id: [] for n_id in nodes_by_id}
    for n_id, node in list(nodes_by_id.items()):
        p_path = node['parent_path']
        if p_path:
            immediate_parent_name = p_path[-1]
            for potential_parent_id, potential_parent in nodes_by_id.items():
                if potential_parent_id == n_id:
                    continue
                if potential_parent['text_en'] == immediate_parent_name or clean_admin_name(
                    potential_parent['text_en']
                ) == clean_admin_name(immediate_parent_name):
                    if n_id not in children_map[potential_parent_id]:
                        children_map[potential_parent_id].append(n_id)

    def _build_recursive(node_id: str, visited: set) -> dict:
        if node_id in visited:
            return {}
        visited.add(node_id)
        raw_node = nodes_by_id[node_id]
        node_copy = dict(raw_node)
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
    """Eksekusi proses Hierarchical Data Fusion ke seluruh dataset artikel."""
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
        art_idx = record.get('id') or (i + 1)
        raw_locs = record.get('ner_entities', {}).get('LOC', [])
        total_raw_locs += len(raw_locs)

        fusion_res = fuse_article_locations(art_idx, record, thai_lookup=thai_lookup)
        article_fused_nodes = fusion_res['flattened_nodes']
        total_fused_nodes += len(article_fused_nodes)

        out_rec = dict(record)
        out_rec['location_hierarchy_tree'] = fusion_res['hierarchy_tree']
        out_rec['location_fused_nodes'] = article_fused_nodes
        fused_dataset.append(out_rec)

        for node in article_fused_nodes:
            n_id = node['node_id']
            if n_id in global_nodes_map:
                global_nodes_map[n_id]['occurrence_count'] += node['occurrence_count']
                for a_id in node['article_ids']:
                    if a_id not in global_nodes_map[n_id]['article_ids']:
                        global_nodes_map[n_id]['article_ids'].append(a_id)
            else:
                global_nodes_map[n_id] = dict(node)

    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(fused_dataset, f, indent=2, ensure_ascii=False)

    dedup_saved = total_raw_locs - len(global_nodes_map)

    logger.info(f"\n{'='*60}")
    logger.info(f"✓ Hierarchical Fusion complete → {output_file}")
    logger.info(f"  Total Articles Processed      : {len(records)}")
    logger.info(f"  Total Raw LOC Mentions        : {total_raw_locs}")
    logger.info(f"  Total Fused Per-Article Nodes : {total_fused_nodes}")
    logger.info(f"  Global Unique Geographic Nodes: {len(global_nodes_map)}")
    logger.info(f"  Duplicate Mentions Consolidated: {dedup_saved}")

    return fused_dataset


if __name__ == '__main__':
    process_hierarchical_fusion()
