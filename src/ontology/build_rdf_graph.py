"""
Thailand Flood Knowledge Graph RDF Generator (Compact & High-Precision v2.0)
Generates lean, zero-redundancy OWL/RDF triples from hierarchical flood dataset:
1. Strict Proximity + Context Disambiguation for FLOOD vs EVACUATION vs GENERAL roles
   (separating active inundation from forecasts, advisories, watch-lists, and volunteer origins).
2. Hierarchical Pin Deduplication (suppressing redundant coarse Province/District FLOOD links
   when granular child Subdistrict/Village/District hazard sites are already linked).
3. Compact Canonical RDF Schema (retaining only essential properties queried by SPARQL/GraphQL/UI,
   relying on OWL inverseOf/TransitiveProperty reasoning instead of explicit inverse duplication).
"""

import json
import re
from pathlib import Path
from typing import Optional
from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL, XSD
from src.nlp.temporal_normalizer import normalize_temporal_entities
from src.nlp.impact_cleaner import clean_impact_entities
from src.nlp.ner.ner_processor import extract_quantities_bilingual, extract_by_regex, TIME_PATTERNS, enrich_be_years
from src.nlp.ner.thai_gazetteer import THAI_PROVINCES_GAZETTEER
from src.data_fusion.fusion_data import clean_admin_name, build_node_id

# Namespaces
GEO = Namespace("http://www.w3.org/2003/01/geo/wgs84_pos#")
FLOOD = Namespace("http://example.org/ontology/flood#")
RES = Namespace("http://example.org/resource/")

# 1. Active Evacuation / Shelter Keywords
EVAC_KEYWORDS_TH = [
    'ศูนย์พักพิง', 'ศูนย์ช่วยเหลือผู้ประสบภัย', 'จุดพักพิง', 'ที่พักชั่วคราว',
    'ศูนย์อพยพ', 'จุดอพยพ', 'อพยพไป', 'อพยพมาอยู่ที่', 'หนีน้ำไป'
]
EVAC_GENERAL_TH = ['อพยพ']
EVAC_KEYWORDS_EN = [
    'evacuation center', 'relief center', 'relief shelter', 'temporary shelter',
    'temporary refuge', 'safe zone', 'safe haven', 'evacuated to', 'relocated to', 'fled to'
]

# 2. Strict Active Flood Inundation Keywords (excluding passive monitoring/drainage words)
FLOOD_KEYWORDS_TH = [
    'น้ำท่วม', 'ท่วมขัง', 'น้ำป่าไหลหลาก', 'ไหลหลาก', 'เอ่อล้น', 'ล้นตลิ่ง',
    'จมน้ำ', 'จมบาดาล', 'พนังกั้นน้ำพัง', 'ดินโคลนถล่ม', 'น้ำทะลัก',
    'ท่วมบ้านเรือน', 'ท่วมพื้นที่', 'ถูกน้ำท่วม', 'ประสบภัยน้ำท่วม', 'อุทกภัย'
]
FLOOD_KEYWORDS_EN = [
    'flooded', 'flooding', 'flash flood', 'inundated', 'inundation', 'submerged',
    'overflowed', 'overflowing', 'burst its banks', 'levee breach', 'underwater',
    'hit by flood', 'affected by flood', 'landslide', 'mudslide'
]

# 3. Advisory / Forecast / Watch-List / Post-Flood Normalcy Cues -> Route to GENERAL
ADVISORY_KEYWORDS_TH = [
    'เฝ้าระวัง', 'แจ้งเตือน', 'เตือนภัย', 'ประกาศเตือน', 'พื้นที่เสี่ยง', 'จุดเสี่ยง',
    'คาดการณ์', 'คาดว่า', 'พยากรณ์', 'เตรียมพร้อม', 'เตรียมรับมือ', 'รับมือ',
    'ป้องกันน้ำท่วม', 'ซ้อมแผน', 'คลี่คลาย', 'กลับสู่ภาวะปกติ', 'ไม่ท่วม', 'เปรียบเทียบ'
]
ADVISORY_KEYWORDS_EN = [
    'warning', 'watch', 'forecast', 'predicted', 'expected to', 'at risk',
    'risk area', 'advisory', 'brace for', 'prepare for', 'monitoring',
    'prevent flooding', 'receded', 'returned to normal', 'comparison'
]

# 4. Relief / Volunteer Origin Cues -> Route to GENERAL
ORIGIN_KEYWORDS_TH = [
    'อาสาสมัครจาก', 'ส่งความช่วยเหลือจาก', 'เดินทางมาจาก', 'ทีมกู้ภัยจาก',
    'บินมาจาก', 'ระดมกำลังจาก', 'หน่วยกู้ภัยจาก', 'มาจาก'
]
ORIGIN_KEYWORDS_EN = [
    'originating from', 'dispatched from', 'traveled from',
    'volunteers from', 'personnel from', 'relief from', 'deployed from'
]

# Proximity Thresholds (in characters)
PROXIMITY_FLOOD_TH = 48
PROXIMITY_FLOOD_EN = 75
PROXIMITY_EVAC_TH = 45
PROXIMITY_EVAC_EN = 75
BROAD_LIST_LOC_THRESHOLD = 5
MAX_FLOOD_SITES_PER_EVENT = 5

# International Articles (Explicit Foreign News)
FOREIGN_ARTICLES = {3, 4, 37, 158, 196, 300, 322, 672, 674, 678, 680, 692}

# Comprehensive Foreign & Noise Toponym Blacklist
EXPANDED_FOREIGN_PROBE_CITIES = {
    'guangzhou', 'yangtze', 'chengdu', 'wuhan', 'kunming', 'beijing', 'shanghai',
    'xiamen', 'xinjiang', 'xinjianga', 'guangdong', 'sichuan', 'zhejiang', 'hunan',
    'shenzhen', 'wenzhou', 'yantai', 'jiaxing', 'macao', 'macau', 'liao hill',
    'gansu', 'guangxi', 'jining', 'jiangsu', 'shandong', 'hangzhou', 'fujian',
    'taizhou', 'chongqing', 'tianjin', 'hubei', 'jiangxi', 'shaanxi', 'yunnan',
    'guizhou', 'hainan', 'liaoning', 'jilin', 'heilongjiang', 'qinghai', 'ningxia',
    'tibet', 'tibeta', 'yellow sea', 'east china sea', 'south china sea', 'hong kong',
    'taiwan', 'taipei', 'nanjing', 'nagano', 'pyongyang', 'ostrava', 'ossetia',
    'punanegara', 'naga county', 'tabrik', 'panjiang', 'lunglung', 'bonbon',
    'sinhala', 'sinhalese', 'stul', 'patlung', 'jhunjhunu', 'ganges', 'chennai', 'chenai',
    'praia', 'shillong', 'selangor', 'peradeniya', 'peradeya', 'peshmerga', 'danang', 'da nang',
    'nagorno', 'karabakh', 'arequipa', 'ariquipa', 'la rioja', 'netherlands', 'rotterdam',
    'perak', 'kathmandu', 'djibouti', 'maharashtra', 'bangalore', 'jharkhand', 'sikkim',
    'siksika', 'sinanxing', 'sirkima', 'shanxi', 'sinjal', 'gwangju', 'srinagar',
    'guantanamo', 'gangneung', 'sindh', 'kashmir', 'punjab', 'kerala', 'lanka', 'sri lanka',
    'colombo', 'manila', 'hanoi', 'jakarta', 'kuala lumpur', 'singapore', 'vientiane',
    'phnom penh', 'yangon', 'mandalay', 'naypyidaw', 'calcutta', 'kolkata', 'mumbai',
    'delhi', 'new delhi', 'tokyo', 'seoul', 'london', 'paris', 'berlin', 'madrid', 'rome', 'cairo',
    'dubai', 'riyadh', 'amman', 'tahrir', 'houston', 'louisiana', 'texas', 'brazil',
    'porto alegre', 'bento goncalves', 'rio grande do sul', 'sulawesi', 'sumatra',
    'indonesia', 'vietnam', 'malaysia', 'australia', 'andaman sea', 'pacific ocean',
    'gulf of thailand', 'indian ocean'
}

PROVINCE_EN_TO_TH = {v.lower(): k for k, v in THAI_PROVINCES_GAZETTEER.items() if k != 'กรุงเทพฯ'}


def is_valid_coordinate(node: dict, aid: int) -> tuple[bool, str]:
    """
    Validate whether a location node has verified coordinates within Thailand bounds,
    rejecting null coordinates, foreign toponyms, and unverified coarse province fallbacks.
    """
    lat = node.get('lat')
    lng = node.get('lng')
    geolvl = str(node.get('geocode_level') or '').upper()
    geosrc = str(node.get('geocode_source') or '').upper()
    name_en = (node.get('text_en') or '').strip().lower()
    name_th = (node.get('text_th') or '').strip()
    cat = str(node.get('category') or 'GENERAL_LOCATION').upper()
    admin_lvl = node.get('admin_level', 6)
    addr = str(node.get('formatted_address') or '')

    if lat is None or lng is None:
        return False, "NULL_COORDINATES"
    if geolvl in ['FAILED', 'REJECTED_OUT_OF_BOUNDS', 'UNRESOLVED', 'REJECTED']:
        return False, f"INVALID_GEOCODE_LEVEL_{geolvl}"
    if geosrc in ['NONE', '']:
        return False, "NO_GEOCODE_SOURCE"

    # Reject unverified non-Province entities that merely fell back to a bare Province centroid
    if admin_lvl != 1 and cat != 'PROVINCE':
        if geolvl in ('PROVINCE_FALLBACK', 'OFFLINE_PROVINCE_FALLBACK'):
            return False, "UNVERIFIED_PROVINCE_CENTROID_FALLBACK"
        if geolvl == 'PARENT_FALLBACK' and (not name_th or cat in ('GENERAL_LOCATION', 'DISTRICT')):
            return False, "UNVERIFIED_COARSE_PARENT_FALLBACK"

    if name_en in ('thailand', 'kingdom of thailand', 'northern province', 'southern province', 'old town'):
        return False, "GENERIC_MACRO_TOPONYM"

    try:
        flat = float(lat)
        flng = float(lng)
    except (ValueError, TypeError):
        return False, "INVALID_COORDINATE_FORMAT"

    is_foreign_art = aid in FOREIGN_ARTICLES or node.get('is_foreign', False)
    if not is_foreign_art:
        if not (5.61 <= flat <= 20.46 and 97.34 <= flng <= 105.64):
            return False, "OUT_OF_BOUNDS_THAILAND"

    matched_foreign = [city for city in EXPANDED_FOREIGN_PROBE_CITIES if re.search(rf'\b{re.escape(city)}\b', name_en)]
    if matched_foreign:
        is_shanghai_mansion = "shanghai" in matched_foreign and "shanghai mansion" in addr.lower()
        is_hong_kong_sakaeo = "hong kong" in matched_foreign and ("สระแก้ว" in addr or "อรัญประเทศ" in addr)
        if not (is_shanghai_mansion or is_hong_kong_sakaeo):
            return False, "FOREIGN_TOPONYM_REJECTED"

    return True, "VALID"


def _split_fine_english_sentences(sentences_en: list[str]) -> list[str]:
    fine: list[str] = []
    for para in (sentences_en or []):
        if not para:
            continue
        parts = re.split(r'(?<=[.!?])\s+|\n+|;\s+', str(para))
        for p in parts:
            p_clean = p.strip()
            if p_clean:
                fine.append(p_clean)
    return fine


def _min_keyword_distance_th(sentence: str, loc_pos: int, loc_len: int, keywords: list[str]) -> Optional[int]:
    best = None
    loc_end = loc_pos + loc_len
    for kw in keywords:
        start = 0
        while True:
            idx = sentence.find(kw, start)
            if idx == -1:
                break
            kw_end = idx + len(kw)
            if idx >= loc_end:
                dist = idx - loc_end
            elif kw_end <= loc_pos:
                dist = loc_pos - kw_end
            else:
                dist = 0
            if best is None or dist < best:
                best = dist
            start = idx + 1
    return best


def _min_keyword_distance_en(sentence: str, loc_start: int, loc_end: int, keywords: list[str]) -> Optional[int]:
    best = None
    for kw in keywords:
        for m in re.finditer(rf'\b{re.escape(kw)}\b', sentence, re.IGNORECASE):
            if m.start() >= loc_end:
                dist = m.start() - loc_end
            elif m.end() <= loc_start:
                dist = loc_start - m.end()
            else:
                dist = 0
            if best is None or dist < best:
                best = dist
    return best


def detect_node_role_with_score(
    node: dict,
    sentences_th: list[str],
    fine_sents_en: list[str],
    th_sent_loc_counts: Optional[list[int]] = None,
    en_sent_loc_counts: Optional[list[int]] = None,
) -> tuple[str, float]:
    """
    Score a single location node's semantic role ('FLOOD', 'EVACUATION', 'GENERAL')
    using strict character-proximity bounds and advisory/watch-list/origin filtering.
    Returns (role, relevance_score).
    """
    name_th = (node.get("text_th") or "").strip()
    name_en = (node.get("text_en") or "").strip()
    name_en_stem = clean_admin_name(name_en)

    has_evac = False
    best_flood_dist = 9999
    has_active_flood = False
    only_advisory_or_origin = False
    earliest_sent_idx = 9999

    # 1. Evaluate Thai sentences (primary high-precision signal)
    if name_th and sentences_th:
        for s_idx, s in enumerate(sentences_th):
            pos_loc = s.find(name_th)
            if pos_loc == -1:
                continue
            if s_idx < earliest_sent_idx:
                earliest_sent_idx = s_idx

            loc_cnt = th_sent_loc_counts[s_idx] if th_sent_loc_counts and s_idx < len(th_sent_loc_counts) else 1
            is_broad_list = loc_cnt >= BROAD_LIST_LOC_THRESHOLD

            # Evacuation check
            evac_dist = _min_keyword_distance_th(s, pos_loc, len(name_th), EVAC_KEYWORDS_TH)
            if evac_dist is not None and evac_dist <= PROXIMITY_EVAC_TH:
                has_evac = True
            elif 'อพยพ' in s and 'อพยพจาก' not in s and 'อพยพออกจาก' not in s:
                gen_evac_d = _min_keyword_distance_th(s, pos_loc, len(name_th), EVAC_GENERAL_TH)
                if gen_evac_d is not None and gen_evac_d <= 22:
                    has_evac = True

            # Origin check (e.g. volunteers/teams from Bangkok)
            is_origin_here = False
            for okw in ORIGIN_KEYWORDS_TH:
                pos_o = s.find(okw)
                if pos_o != -1 and 0 <= (pos_loc - (pos_o + len(okw))) <= 15:
                    is_origin_here = True
                    break
            if is_origin_here:
                only_advisory_or_origin = True
                continue

            # Advisory / Forecast / Receded check
            adv_dist = _min_keyword_distance_th(s, pos_loc, len(name_th), ADVISORY_KEYWORDS_TH)
            flood_dist = _min_keyword_distance_th(s, pos_loc, len(name_th), FLOOD_KEYWORDS_TH)

            if flood_dist is not None and flood_dist <= PROXIMITY_FLOOD_TH and not is_broad_list:
                # Active flood cue wins only if advisory cue is absent or farther away than the flood cue
                if adv_dist is None or flood_dist < adv_dist:
                    has_active_flood = True
                    if flood_dist < best_flood_dist:
                        best_flood_dist = flood_dist
                else:
                    only_advisory_or_origin = True
            elif adv_dist is not None or is_broad_list:
                only_advisory_or_origin = True

    # 2. Evaluate fine-grained English sentences
    if not has_evac and not has_active_flood and (name_en or name_en_stem) and fine_sents_en:
        search_terms = [t for t in [name_en, name_en_stem] if t and len(t) >= 3]
        for s_idx, s in enumerate(fine_sents_en):
            m_loc = None
            for term in search_terms:
                m_loc = re.search(rf'\b{re.escape(term)}\b', s, re.IGNORECASE)
                if m_loc:
                    break
            if not m_loc:
                continue
            if s_idx < earliest_sent_idx:
                earliest_sent_idx = s_idx

            loc_cnt = en_sent_loc_counts[s_idx] if en_sent_loc_counts and s_idx < len(en_sent_loc_counts) else 1
            is_broad_list = loc_cnt >= BROAD_LIST_LOC_THRESHOLD

            evac_dist = _min_keyword_distance_en(s, m_loc.start(), m_loc.end(), EVAC_KEYWORDS_EN)
            if evac_dist is not None and evac_dist <= PROXIMITY_EVAC_EN:
                has_evac = True

            is_origin_here = any(
                re.search(rf'\b{re.escape(okw)}\s+(?:the\s+)?{re.escape(m_loc.group(0))}\b', s, re.IGNORECASE)
                for okw in ORIGIN_KEYWORDS_EN
            )
            if is_origin_here:
                only_advisory_or_origin = True
                continue

            adv_dist = _min_keyword_distance_en(s, m_loc.start(), m_loc.end(), ADVISORY_KEYWORDS_EN)
            flood_dist = _min_keyword_distance_en(s, m_loc.start(), m_loc.end(), FLOOD_KEYWORDS_EN)

            if flood_dist is not None and flood_dist <= PROXIMITY_FLOOD_EN and not is_broad_list:
                if adv_dist is None or flood_dist < adv_dist:
                    has_active_flood = True
                    if flood_dist < best_flood_dist:
                        best_flood_dist = flood_dist
                else:
                    only_advisory_or_origin = True
            elif adv_dist is not None or is_broad_list:
                only_advisory_or_origin = True

    if has_evac:
        return "EVACUATION", 100.0

    admin_lvl = node.get("admin_level", 6)
    specificity_bonus = {3: 15.0, 4: 14.0, 2: 12.0, 5: 10.0, 1: 4.0}.get(admin_lvl, 2.0)
    lead_bonus = max(0.0, 10.0 - min(earliest_sent_idx, 10))

    if has_active_flood:
        prox_score = max(1.0, 60.0 - float(best_flood_dist)) + specificity_bonus + lead_bonus
        return "FLOOD", prox_score

    # Passive fallback score (used only if a confirmed flood-impact event needs its primary lead location)
    fallback_score = (0.0 if only_advisory_or_origin else 5.0) + specificity_bonus + lead_bonus
    return "GENERAL", fallback_score


def classify_article_location_roles(
    nodes: list[dict],
    sentences_th: list[str],
    sentences_en: list[str],
    aid: int = 0,
    ensure_primary_flood: bool = False,
) -> dict[str, str]:
    """
    Classify all location nodes in an article into {'FLOOD', 'EVACUATION', 'GENERAL'},
    applying:
    1. Sentence-level broad-list detection (>= 5 locations in one clause -> watch-list)
    2. Strict character proximity to active inundation vs advisory/origin cues
    3. Hierarchical container deduplication (demoting coarse Province/District from FLOOD
       when a granular child location inside it is already FLOOD in the same article)
    4. Top-K hazard site cap per event & lead-location fallback for confirmed flood events.
    """
    fine_sents_en = _split_fine_english_sentences(sentences_en)

    th_counts = []
    for s in (sentences_th or []):
        cnt = sum(1 for n in nodes if n.get("text_th") and n["text_th"] in s)
        th_counts.append(cnt)

    en_counts = []
    for s in fine_sents_en:
        cnt = 0
        for n in nodes:
            stem = clean_admin_name(n.get("text_en") or "")
            if stem and len(stem) >= 3 and re.search(rf'\b{re.escape(stem)}\b', s, re.IGNORECASE):
                cnt += 1
        en_counts.append(cnt)

    role_map: dict[str, str] = {}
    score_map: dict[str, float] = {}
    valid_flags: dict[str, bool] = {}

    for idx, n in enumerate(nodes):
        nid = n.get("node_id") or f"idx_{idx}"
        is_val, _ = is_valid_coordinate(n, aid)
        valid_flags[nid] = is_val
        if not is_val:
            role_map[nid] = "GENERAL"
            score_map[nid] = -1.0
            continue
        role, sc = detect_node_role_with_score(n, sentences_th, fine_sents_en, th_counts, en_counts)
        role_map[nid] = role
        score_map[nid] = sc

    # Hierarchical Container Suppression:
    # If a granular location (Subdistrict/Village/District/HydroBody) is FLOOD, demote its ancestor Province
    # (and if Subdistrict/Village is FLOOD, demote its immediate container District) from FLOOD to GENERAL,
    # since parent locations are already linked via flood:hasParentLocation!
    flood_nodes = [n for n in nodes if role_map.get(n.get("node_id")) == "FLOOD"]
    provinces_with_granular_flood = set()
    districts_with_sub_flood = set()

    for fn in flood_nodes:
        alvl = fn.get("admin_level", 6)
        ppath = fn.get("parent_path") or []
        if alvl >= 2 and ppath:
            provinces_with_granular_flood.add(clean_admin_name(ppath[0]).lower())
        if alvl in (3, 4) and len(ppath) >= 2:
            districts_with_sub_flood.add(clean_admin_name(ppath[1]).lower())

    for n in nodes:
        nid = n.get("node_id")
        if role_map.get(nid) != "FLOOD":
            continue
        alvl = n.get("admin_level", 6)
        stem_low = clean_admin_name(n.get("text_en") or "").lower()
        if alvl == 1 and stem_low in provinces_with_granular_flood:
            role_map[nid] = "GENERAL"
        elif alvl == 2 and stem_low in districts_with_sub_flood:
            role_map[nid] = "GENERAL"

    # Cap maximum FLOOD sites per single article to prevent nationwide bulletin clutter
    remaining_flood_nids = [
        n.get("node_id") for n in nodes if role_map.get(n.get("node_id")) == "FLOOD"
    ]
    if len(remaining_flood_nids) > MAX_FLOOD_SITES_PER_EVENT:
        ranked = sorted(remaining_flood_nids, key=lambda k: score_map.get(k, 0.0), reverse=True)
        for demote_nid in ranked[MAX_FLOOD_SITES_PER_EVENT:]:
            role_map[demote_nid] = "GENERAL"

    # Ensure confirmed complete flood events have at least 1 primary FLOOD site
    if ensure_primary_flood:
        has_any_flood = any(role_map.get(n.get("node_id")) == "FLOOD" for n in nodes)
        if not has_any_flood:
            valid_candidates = [
                n.get("node_id") for n in nodes
                if valid_flags.get(n.get("node_id")) and role_map.get(n.get("node_id")) != "EVACUATION"
            ]
            if valid_candidates:
                best_primary = max(valid_candidates, key=lambda k: score_map.get(k, 0.0))
                role_map[best_primary] = "FLOOD"

    return role_map


def register_location_node(g: Graph, node: dict, location_nodes_registry: dict) -> Namespace:
    """Register a canonical, lean location node in the RDF graph (zero redundant literals)."""
    node_id = node.get('node_id')
    if not node_id:
        node_id = build_node_id(
            node.get('text_th', ''),
            node.get('category', 'GENERAL_LOCATION'),
            node.get('parent_path_str', ''),
            text_en=node.get('text_en', ''),
            parent_path=node.get('parent_path', []),
        )

    loc_uri = RES[f"loc_{node_id}"]

    if node_id not in location_nodes_registry:
        location_nodes_registry[node_id] = loc_uri

        admin_lvl = node.get('admin_level')
        if admin_lvl == 1:
            g.add((loc_uri, RDF.type, FLOOD.Province))
        elif admin_lvl == 2:
            g.add((loc_uri, RDF.type, FLOOD.District))
        elif admin_lvl == 3:
            g.add((loc_uri, RDF.type, FLOOD.Subdistrict))
        elif admin_lvl == 4:
            g.add((loc_uri, RDF.type, FLOOD.Village))
        elif admin_lvl == 5:
            g.add((loc_uri, RDF.type, FLOOD.HydroBody))
        else:
            g.add((loc_uri, RDF.type, FLOOD.GeneralLocation))

        loc_label = node.get('text_en') or node.get('text_th') or node_id
        g.add((loc_uri, RDFS.label, Literal(loc_label)))

        if node.get('text_th'):
            g.add((loc_uri, FLOOD.nameTh, Literal(node['text_th'], datatype=XSD.string)))
        if admin_lvl:
            g.add((loc_uri, FLOOD.adminLevel, Literal(int(admin_lvl), datatype=XSD.integer)))
        if node.get('category'):
            g.add((loc_uri, FLOOD.category, Literal(node['category'], datatype=XSD.string)))

        if node.get('lat') is not None and node.get('lng') is not None:
            g.add((loc_uri, GEO.lat, Literal(round(float(node['lat']), 6), datatype=XSD.double)))
            g.add((loc_uri, GEO.long, Literal(round(float(node['lng']), 6), datatype=XSD.double)))
        if node.get('formatted_address'):
            g.add((loc_uri, FLOOD.formattedAddress, Literal(node['formatted_address'], datatype=XSD.string)))

    return loc_uri


def deduplicate_impacts_for_kg(impacts: list[dict]) -> list[dict]:
    """Consolidate duplicate quantitative impact expressions within the same event."""
    deduped = []
    seen = set()
    for imp in impacts:
        itype = imp.get('impact_type') or 'GeneralImpact'
        val = imp.get('quantity_value')
        unit = (imp.get('unit') or '').strip().lower()
        raw_expr = (imp.get('raw_expression') or imp.get('word') or '').strip()
        key = (itype, round(float(val), 2) if val is not None else None, unit or raw_expr.lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(imp)
    return deduped


def deduplicate_times_for_kg(times: list[dict], max_per_event: int = 2) -> list[dict]:
    """Keep unique normalized dates per event (up to max_per_event primary anchors)."""
    deduped = []
    seen_dates = set()
    for tm in times:
        nd = tm.get('normalized_date')
        expr = tm.get('display_date') or tm.get('time_expression') or tm.get('word') or ''
        key = nd or expr.strip().lower()
        if not key or key in seen_dates:
            continue
        seen_dates.add(key)
        deduped.append(tm)
        if len(deduped) >= max_per_event:
            break
    return deduped


def build_rdf_graph_for_articles(
    article_ids=None,
    input_file='data/processed/geocoder/geo_dataset_hierarchical.json',
    only_complete_events: bool = True,
    log_skipped: bool = True,
):
    """
    Build lean, high-precision rdflib Graph for SFi Knowledge Graph.
    """
    g = Graph()
    g.bind("geo", GEO)
    g.bind("flood", FLOOD)
    g.bind("res", RES)
    g.bind("owl", OWL)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)

    with open(input_file, 'r', encoding='utf-8') as f:
        all_articles = json.load(f)

    # Canonical lookup for parent nodes (Province / District) with valid coordinates
    name_to_node = {}
    for art in all_articles:
        aid_tmp = art.get('id', 0)
        for node in art.get('location_fused_nodes', []):
            ok, _ = is_valid_coordinate(node, aid_tmp)
            if not ok:
                continue
            nen = node.get('text_en')
            nth = node.get('text_th')
            alvl = node.get('admin_level', 6)
            # Prefer higher-confidence official PROVINCE / DISTRICT entries
            if nen:
                for k in (nen.strip().lower(), clean_admin_name(nen).lower()):
                    if k and (k not in name_to_node or alvl < name_to_node[k].get('admin_level', 9)):
                        name_to_node[k] = node
            if nth:
                kth = nth.strip()
                if kth and (kth not in name_to_node or alvl < name_to_node[kth].get('admin_level', 9)):
                    name_to_node[kth] = node

    # Offline province centroids fallback for parent Province registration if needed
    prov_centroids = {}
    centroid_path = Path(__file__).resolve().parent.parent / 'geocoder' / 'province_centroids.json'
    if centroid_path.exists():
        try:
            with open(centroid_path, 'r', encoding='utf-8') as pf:
                prov_centroids = json.load(pf)
        except Exception:
            pass

    # Load authentic publish dates from raw scraper dataset (YYYY-MM-DD) for 100% publishDate coverage
    raw_pub_dates = {}
    raw_695_path = Path('data/raw_data_full/dataset_cheerio-scraper_full_695.json')
    if raw_695_path.exists():
        try:
            with open(raw_695_path, 'r', encoding='utf-8') as rf:
                for r_idx, r_item in enumerate(json.load(rf), 1):
                    raw_dt = str(r_item.get('tanggal') or r_item.get('date') or '')[:10]
                    if re.match(r'^\d{4}-\d{2}-\d{2}$', raw_dt):
                        raw_pub_dates[r_idx] = raw_dt
                        if r_item.get('url'):
                            raw_pub_dates[r_item['url']] = raw_dt
        except Exception:
            pass

    if article_ids is not None:
        target_set = set(article_ids)
        articles = [a for a in all_articles if a.get('id') in target_set]
    else:
        articles = all_articles

    location_nodes_registry = {}
    skipped_nodes_log = []

    for art in articles:
        aid = art.get('id')
        nodes = art.get('location_fused_nodes', [])

        valid_nodes = []
        for node in nodes:
            ok, reason = is_valid_coordinate(node, aid)
            if ok:
                valid_nodes.append(node)
            else:
                skipped_nodes_log.append({
                    'article_id': aid,
                    'node_id': node.get('node_id'),
                    'name_th': node.get('text_th'),
                    'name_en': node.get('text_en'),
                    'admin_level': node.get('admin_level'),
                    'lat': node.get('lat'),
                    'lng': node.get('lng'),
                    'geocode_level': node.get('geocode_level'),
                    'reason': reason,
                })

        title_en = art.get('title_en') or art.get('title') or ''
        title_th = art.get('title_th') or ''
        content_th = art.get('content_th') or art.get('content') or ''
        content_en = art.get('content_en') or art.get('description_en') or ''
        thai_full = f"{title_th} {content_th}".strip()
        en_full = f"{title_en} {content_en}".strip()

        orig_date = str(art.get('date') or art.get('publish_date') or '').strip()
        pub_date = orig_date[:10] if re.match(r'^\d{4}-\d{2}-\d{2}', orig_date) else (
            raw_pub_dates.get(art.get('url', '')) or raw_pub_dates.get(aid) or orig_date
        )

        raw_time_entities = extract_by_regex(en_full, TIME_PATTERNS, "TIME") if en_full else art.get('ner_entities', {}).get('TIME', [])
        time_entities = normalize_temporal_entities(enrich_be_years(raw_time_entities), anchor_date=pub_date or None)
        if not time_entities and orig_date:
            time_entities = [{
                'display_date': orig_date[:10],
                'normalized_date': orig_date[:10],
                'calendar_system': 'CommonEra',
            }]
        dedup_times = deduplicate_times_for_kg(time_entities)

        raw_quant_entities = extract_quantities_bilingual(en_full, thai_full)
        quant_entities = deduplicate_impacts_for_kg(clean_impact_entities(raw_quant_entities))

        if only_complete_events and not (valid_nodes and dedup_times and quant_entities):
            continue

        event_uri = RES[f"event_{aid}"]

        # 1. Lean FloodEvent Core Triples (8 essential triples)
        g.add((event_uri, RDF.type, FLOOD.FloodEvent))
        g.add((event_uri, FLOOD.articleId, Literal(int(aid), datatype=XSD.integer)))

        event_label = f"Event #{aid}: {title_en}" if title_en else f"Event #{aid}"
        g.add((event_uri, RDFS.label, Literal(event_label)))

        if art.get('url'):
            g.add((event_uri, FLOOD.url, Literal(art['url'], datatype=XSD.anyURI)))
        if title_en:
            g.add((event_uri, FLOOD.titleEn, Literal(title_en, datatype=XSD.string)))
        if title_th:
            g.add((event_uri, FLOOD.titleTh, Literal(title_th, datatype=XSD.string)))
        if pub_date:
            g.add((event_uri, FLOOD.publishDate, Literal(str(pub_date), datatype=XSD.string)))
        summary = art.get('description_en') or (str(art.get('content_en') or '')[:350] if art.get('content_en') else '')
        if summary:
            g.add((event_uri, FLOOD.contentSummary, Literal(summary, datatype=XSD.string)))

        # 2. Classify Location Roles & Materialize Only Active Hazard/Evacuation + Parent Hierarchy
        sentences_th = art.get('sentences') or []
        sentences_en = art.get('sentences_en') or ([art.get('content_en', '')] if art.get('content_en') else [])
        has_complete_impact = bool(valid_nodes and dedup_times and quant_entities)

        role_map = classify_article_location_roles(
            nodes,
            sentences_th=sentences_th,
            sentences_en=sentences_en,
            aid=aid,
            ensure_primary_flood=has_complete_impact,
        )

        for node in valid_nodes:
            nid = node.get('node_id')
            role = role_map.get(nid, 'GENERAL')
            if role not in ('FLOOD', 'EVACUATION'):
                continue

            loc_uri = register_location_node(g, node, location_nodes_registry)

            if role == 'EVACUATION':
                g.add((event_uri, FLOOD.hasLocation_Evacuation, loc_uri))
            else:
                g.add((event_uri, FLOOD.hasLocation_Flood, loc_uri))

            # Single-hop Canonical Parent Chain (Child -> District -> Province)
            parent_path = node.get('parent_path') or []
            if parent_path:
                # parent_path is ordered [Province, District] -> reverse to [District, Province] for bottom-up chain
                chain_uris = [loc_uri]
                for p_name in reversed(parent_path):
                    p_clean = p_name.strip()
                    p_stem = clean_admin_name(p_clean)
                    p_node = name_to_node.get(p_clean.lower()) or name_to_node.get(p_stem.lower())
                    if p_node:
                        p_uri = register_location_node(g, p_node, location_nodes_registry)
                    else:
                        if any(re.search(rf'\b{re.escape(c)}\b', p_clean.lower()) for c in EXPANDED_FOREIGN_PROBE_CITIES):
                            continue
                        is_prov = p_stem.lower() in PROVINCE_EN_TO_TH or p_clean.lower().endswith('province')
                        p_cat = 'PROVINCE' if is_prov else 'DISTRICT'
                        p_th = PROVINCE_EN_TO_TH.get(p_stem.lower(), '') if is_prov else ''
                        c_coords = prov_centroids.get(p_stem, {})
                        synth_node = {
                            'node_id': build_node_id(p_th, p_cat, f"{p_clean}, Thailand", text_en=p_clean),
                            'text_th': p_th,
                            'text_en': f"{p_stem} Province" if is_prov else p_clean,
                            'category': p_cat,
                            'admin_level': 1 if is_prov else 2,
                            'lat': c_coords.get('lat'),
                            'lng': c_coords.get('lng'),
                        }
                        if synth_node['lat'] is None or synth_node['lng'] is None:
                            continue
                        p_uri = register_location_node(g, synth_node, location_nodes_registry)

                    if p_uri not in chain_uris:
                        g.add((chain_uris[-1], FLOOD.hasParentLocation, p_uri))
                        chain_uris.append(p_uri)

        # 3. Lean Time Entities (4 triples per distinct date, forward occursOnDate only)
        for t_idx, t in enumerate(dedup_times):
            time_uri = RES[f"time_{aid}_{t_idx+1}"]
            g.add((time_uri, RDF.type, FLOOD.TimeEntity))
            time_expr = t.get('display_date') or t.get('time_expression') or t.get('word') or ''
            g.add((time_uri, FLOOD.timeExpression, Literal(str(time_expr), datatype=XSD.string)))
            if t.get('normalized_date'):
                g.add((time_uri, FLOOD.normalizedDate, Literal(str(t['normalized_date']), datatype=XSD.date)))
            cal = t.get('calendar_system') or ('BuddhistEra' if t.get('calendar') == 'BE' else 'CommonEra')
            g.add((time_uri, FLOOD.calendarSystem, Literal(cal, datatype=XSD.string)))
            g.add((event_uri, FLOOD.occursOnDate, time_uri))

        # 4. Lean Impact Entities (5 triples per deduplicated impact, forward hasImpact only)
        for q_idx, q in enumerate(quant_entities):
            raw_expr = q.get('raw_expression') or q.get('word') or ''
            type_label = q.get('impact_type', 'GeneralImpact')
            val = q.get('quantity_value')
            unit = q.get('unit')

            if type_label == 'HumanImpact':
                impact_cls = FLOOD.HumanImpact
            elif type_label == 'StructuralImpact':
                impact_cls = FLOOD.StructuralImpact
            elif type_label == 'HydrologicalMetric':
                impact_cls = FLOOD.HydrologicalMetric
            elif type_label == 'EconomicImpact':
                impact_cls = FLOOD.EconomicImpact
            else:
                impact_cls = FLOOD.ImpactEntity

            impact_uri = RES[f"impact_{aid}_{q_idx+1}"]
            g.add((impact_uri, RDF.type, impact_cls))
            g.add((impact_uri, FLOOD.rawImpactExpression, Literal(str(raw_expr), datatype=XSD.string)))
            if val is not None:
                g.add((impact_uri, FLOOD.quantityValue, Literal(round(float(val), 2), datatype=XSD.decimal)))
            if unit:
                g.add((impact_uri, FLOOD.unit, Literal(str(unit), datatype=XSD.string)))

            impact_label = f"{type_label}: {raw_expr}" if raw_expr else f"{type_label} #{aid}_{q_idx+1}"
            g.add((impact_uri, RDFS.label, Literal(impact_label)))
            g.add((event_uri, FLOOD.hasImpact, impact_uri))

    if log_skipped:
        log_file = Path('data/processed/rdf/skipped_nodes_log_v2.json')
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(skipped_nodes_log, f, ensure_ascii=False, indent=2)

    return g, skipped_nodes_log


if __name__ == '__main__':
    print("Generating compact RDF triples for validated complete FloodEvents...")
    graph, skipped_nodes = build_rdf_graph_for_articles(article_ids=None, only_complete_events=True)
    out_file = Path('data/processed/rdf/published_graph_695_compact.ttl')
    out_file.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(destination=str(out_file), format='turtle')
    print(f"Successfully generated {len(graph):,} explicit triples -> {out_file}")
    print(f"Total invalid/un-geocoded nodes skipped across 695 articles: {len(skipped_nodes):,}")
