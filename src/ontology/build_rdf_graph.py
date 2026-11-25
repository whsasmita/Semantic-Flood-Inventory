"""
Thailand Flood Knowledge Graph RDF Generator (Full Scale 695 Articles)
Generates OWL/RDF triples from hierarchical flood dataset.
Supports bidirectional relations, strict coordinate/geofence validation, precise sentence-level semantic role labeling (FLOOD vs EVACUATION), and complete hierarchical containment linking.
"""

import json
import re
from pathlib import Path
import rdflib
from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL, XSD
from src.nlp.temporal_normalizer import normalize_temporal_entities
from src.nlp.impact_cleaner import clean_impact_entities, attribute_impacts_to_locations

# Namespaces
GEO = Namespace("http://www.w3.org/2003/01/geo/wgs84_pos#")
FLOOD = Namespace("http://example.org/ontology/flood#")
RES = Namespace("http://example.org/resource/")

# Fine-grained Evacuation Keywords
EVAC_KEYWORDS_TH = ['ศูนย์พักพิง', 'ศูนย์ช่วยเหลือ', 'จุดพักพิง', 'ที่พักชั่วคราว', 'ศูนย์อพยพ', 'จุดอพยพ', 'อพยพไป', 'อพยพมา', 'หนีน้ำ']
EVAC_GENERAL_TH = ['อพยพ']
FLOOD_KEYWORDS_TH = ['น้ำท่วม', 'ท่วมขัง', 'เอ่อล้น', 'ระดับน้ำสูง', 'ไหลหลาก', 'จมน้ำ', 'ท่วมพื้นที่', 'พนังกั้นน้ำพัง', 'จม']

EVAC_KEYWORDS_EN = ['shelter', 'relief center', 'evacuation center', 'safe zone', 'fled to', 'evacuated to', 'relocated to', 'temporary refuge']
FLOOD_KEYWORDS_EN = ['flood', 'inundat', 'submerg', 'overflow', 'flash flood', 'water level', 'levee breach']

# Relief/Volunteer Origin Cues (Prevent non-hazard origins like Area B from being tagged as FLOOD)
ORIGIN_KEYWORDS_TH = [
    'จาก', 'มาจาก', 'เดินทางมาจาก', 'อาสาสมัครจาก', 'ส่งความช่วยเหลือจาก',
    'ทีมกู้ภัยจาก', 'บินมาจาก', 'ระดมกำลังจาก', 'หน่วยกู้ภัยจาก'
]
ORIGIN_KEYWORDS_EN = [
    'from', 'originating from', 'dispatched from', 'traveled from',
    'volunteers from', 'personnel from', 'relief from', 'deployed from'
]

# International Articles (Explicit Foreign News)
FOREIGN_ARTICLES = {3, 4, 37, 158, 196, 300, 322, 672, 674, 678, 680, 692}

# Comprehensive Foreign Toponym Blacklist (Cross-referenced with ALL audit reports, 134+ toponyms)
EXPANDED_FOREIGN_PROBE_CITIES = {
    # China provinces / cities / rivers / landmarks
    'guangzhou', 'yangtze', 'chengdu', 'wuhan', 'kunming', 'beijing', 'shanghai',
    'xiamen', 'xinjiang', 'xinjianga', 'guangdong', 'sichuan', 'zhejiang', 'hunan',
    'shenzhen', 'wenzhou', 'yantai', 'jiaxing', 'macao', 'macau', 'liao hill',
    'gansu', 'guangxi', 'jining', 'jiangsu', 'shandong', 'hangzhou', 'fujian',
    'taizhou', 'chongqing', 'tianjin', 'hubei', 'jiangxi', 'shaanxi', 'yunnan',
    'guizhou', 'hainan', 'liaoning', 'jilin', 'heilongjiang', 'qinghai', 'ningxia',
    'tibet', 'tibeta', 'yellow sea', 'east china sea', 'south china sea', 'hong kong',
    'taiwan',
    # India / South Asia / Middle East / Others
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
    'indonesia', 'vietnam', 'malaysia', 'australia'
}

def is_valid_coordinate(node, aid: int):
    """
    Validate whether a location node has valid geocoding and coordinates within bounds.
    Rejects null coordinates, un-geocoded nodes, out-of-bounds nodes, and pure foreign hallucinations.
    Preserves genuine local POIs in Thailand (Shanghai Mansion Bangkok, Hong Kong in Sa Kaeo).
    """
    lat = node.get('lat')
    lng = node.get('lng')
    geolvl = str(node.get('geocode_level') or '').upper()
    geosrc = str(node.get('geocode_source') or '').upper()
    name_en = (node.get('text_en') or '').strip().lower()
    addr = str(node.get('formatted_address') or '')
    
    if lat is None or lng is None:
        return False, "NULL_COORDINATES"
    if geolvl in ['FAILED', 'REJECTED_OUT_OF_BOUNDS', 'UNRESOLVED', 'REJECTED']:
        return False, f"INVALID_GEOCODE_LEVEL_{geolvl}"
    if geosrc in ['NONE', '']:
        return False, "NO_GEOCODE_SOURCE"
        
    try:
        flat = float(lat)
        flng = float(lng)
    except (ValueError, TypeError):
        return False, "INVALID_COORDINATE_FORMAT"
        
    # Check Thailand Bounding Box for domestic articles
    is_foreign_art = aid in FOREIGN_ARTICLES or node.get('is_foreign', False)
    if not is_foreign_art:
        if not (5.61 <= flat <= 20.46 and 97.34 <= flng <= 105.64):
            return False, "OUT_OF_BOUNDS_THAILAND"
            
    # Foreign Toponym Blacklist check
    matched_foreign = [city for city in EXPANDED_FOREIGN_PROBE_CITIES if re.search(rf'\b{re.escape(city)}\b', name_en)]
    if matched_foreign:
        # Check if genuine local POI in Thailand
        is_shanghai_mansion = "shanghai" in matched_foreign and "shanghai mansion" in addr.lower()
        is_hong_kong_sakaeo = "hong kong" in matched_foreign and ("สระแก้ว" in addr or "อรัญประเทศ" in addr)
        
        if not (is_shanghai_mansion or is_hong_kong_sakaeo):
            return False, "FOREIGN_TOPONYM_REJECTED"
            
    return True, "VALID"

def classify_impact_type(text: str):
    """Classify quantity entity into ImpactEntity subclasses and extract value/unit."""
    text_lower = text.lower()
    num_match = re.search(r'[\d,.]+', text)
    val = None
    if num_match:
        try:
            val = float(num_match.group(0).replace(',', ''))
        except ValueError:
            pass

    if any(w in text_lower for w in ['person', 'people', 'resident', 'villager', 'victim', 'dead', 'death', 'body', 'bodies', 'injured', 'household', 'family', 'families']):
        return FLOOD.HumanImpact, 'HumanImpact', val
    elif any(w in text_lower for w in ['house', 'home', 'building', 'bridge', 'road', 'village', 'hectare', 'rai', 'acre', 'school', 'temple']):
        return FLOOD.StructuralImpact, 'StructuralImpact', val
    elif any(w in text_lower for w in ['meter', 'centimeter', 'cm', 'm', 'inch', 'millimeter', 'mm', 'knot', 'cubic']):
        return FLOOD.HydrologicalMetric, 'HydrologicalMetric', val
    else:
        return FLOOD.ImpactEntity, 'GeneralImpact', val

def register_location_node(g, node, location_nodes_registry):
    """Register a location node and all its semantic attributes in the RDF graph."""
    node_id = node.get('node_id')
    if not node_id:
        node_id = re.sub(r'\W+', '_', (node.get('text_en') or node.get('text_th') or 'loc')).strip('_').lower()
    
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
            
        g.add((loc_uri, FLOOD.nodeId, Literal(node_id, datatype=XSD.string)))
        if node.get('text_th'):
            g.add((loc_uri, FLOOD.nameTh, Literal(node['text_th'], datatype=XSD.string)))
        if node.get('text_en'):
            g.add((loc_uri, FLOOD.nameEn, Literal(node['text_en'], datatype=XSD.string)))
        
        # Standard RDFS.label for visual graph rendering
        loc_label = node.get('text_en') or node.get('text_th') or node_id
        g.add((loc_uri, RDFS.label, Literal(loc_label)))
        
        if admin_lvl:
            g.add((loc_uri, FLOOD.adminLevel, Literal(admin_lvl, datatype=XSD.integer)))
        if node.get('category'):
            g.add((loc_uri, FLOOD.category, Literal(node['category'], datatype=XSD.string)))
            
        # Coordinates & Geocoding Metadata (if present)
        if node.get('lat') is not None and node.get('lng') is not None:
            g.add((loc_uri, GEO.lat, Literal(float(node['lat']), datatype=XSD.double)))
            g.add((loc_uri, GEO.long, Literal(float(node['lng']), datatype=XSD.double)))
        if node.get('formatted_address'):
            g.add((loc_uri, FLOOD.formattedAddress, Literal(node['formatted_address'], datatype=XSD.string)))
        if node.get('geocode_confidence') is not None:
            g.add((loc_uri, FLOOD.geocodeConfidence, Literal(float(node['geocode_confidence']), datatype=XSD.double)))
        if node.get('geocode_level'):
            g.add((loc_uri, FLOOD.geocodeLevel, Literal(node['geocode_level'], datatype=XSD.string)))
            
    return loc_uri

def build_rdf_graph_for_articles(article_ids=None, input_file='data/processed/geocoder/geo_dataset_hierarchical.json', log_skipped=True):
    """
    Build rdflib Graph with strict coordinate filtering and sentence-level semantic role linking across articles.
    """
    g = Graph()
    
    # Bind standard prefixes
    g.bind("geo", GEO)
    g.bind("flood", FLOOD)
    g.bind("res", RES)
    g.bind("owl", OWL)
    g.bind("rdfs", RDFS)
    
    with open(input_file, 'r', encoding='utf-8') as f:
        all_articles = json.load(f)
        
    # Pre-build global name to canonical node mapping for 100% hierarchy resolution
    name_to_node = {}
    for art in all_articles:
        for node in art.get('location_fused_nodes', []):
            nen = node.get('text_en')
            nth = node.get('text_th')
            nid = node.get('node_id')
            lat = node.get('lat')
            lng = node.get('lng')
            if nid and lat is not None and lng is not None:
                if nen:
                    name_to_node[nen.strip()] = node
                    name_to_node[nen.lower().strip()] = node
                    if ' province' in nen.lower():
                        base = re.sub(r'\s+province', '', nen, flags=re.IGNORECASE).strip()
                        name_to_node[base] = node
                        name_to_node[base.lower()] = node
                if nth:
                    name_to_node[nth.strip()] = node
                    name_to_node[nth.lower().strip()] = node

    if article_ids is not None:
        target_set = set(article_ids)
        articles = [a for a in all_articles if a.get('id') in target_set]
    else:
        articles = all_articles
        
    location_nodes_registry = {}
    skipped_nodes_log = []
    
    for art in articles:
        aid = art.get('id')
        event_uri = RES[f"event_{aid}"]
        
        # 1. FloodEvent Triples
        g.add((event_uri, RDF.type, FLOOD.FloodEvent))
        g.add((event_uri, FLOOD.articleId, Literal(aid, datatype=XSD.integer)))
        
        # Standard human-readable RDFS.label for visual graph
        event_label = f"Event #{aid}"
        if art.get('title_en'):
            event_label = f"Event #{aid}: {art['title_en']}"
        elif art.get('title'):
            event_label = f"Event #{aid}: {art['title']}"
        g.add((event_uri, RDFS.label, Literal(event_label)))
        
        if art.get('url'):
            g.add((event_uri, FLOOD.url, Literal(art['url'], datatype=XSD.anyURI)))
        if art.get('title'):
            g.add((event_uri, FLOOD.title, Literal(art['title'], datatype=XSD.string)))
        if art.get('title_th'):
            g.add((event_uri, FLOOD.titleTh, Literal(art['title_th'], datatype=XSD.string)))
        if art.get('title_en'):
            g.add((event_uri, FLOOD.titleEn, Literal(art['title_en'], datatype=XSD.string)))
        if art.get('date'):
            g.add((event_uri, FLOOD.publishDate, Literal(art['date'], datatype=XSD.string)))
        if art.get('source'):
            g.add((event_uri, FLOOD.source, Literal(art['source'], datatype=XSD.string)))
        if art.get('description_en'):
            g.add((event_uri, FLOOD.contentSummary, Literal(art['description_en'], datatype=XSD.string)))
            
        sentences_th = art.get('sentences', [])
        sentences_en = art.get('sentences_en', [])
        
        # 2. Location Nodes & Semantic Linking
        nodes = art.get('location_fused_nodes', [])
        
        for node in nodes:
            # STRICT GUARD: Check Coordinate Validity & Geocoding Level
            is_valid, reason = is_valid_coordinate(node, aid)
            if not is_valid:
                skipped_nodes_log.append({
                    'article_id': aid,
                    'node_id': node.get('node_id'),
                    'name_th': node.get('text_th'),
                    'name_en': node.get('text_en'),
                    'admin_level': node.get('admin_level'),
                    'lat': node.get('lat'),
                    'lng': node.get('lng'),
                    'geocode_level': node.get('geocode_level'),
                    'geocode_source': node.get('geocode_source'),
                    'reason': reason
                })
                continue
                
            loc_uri = register_location_node(g, node, location_nodes_registry)

            # Hierarchical Parent Linking (Canonical Resolution)
            parent_path = node.get('parent_path', [])
            if parent_path:
                for parent_name in parent_path:
                    parent_node = name_to_node.get(parent_name.strip()) or name_to_node.get(parent_name.lower().strip())
                    if parent_node:
                        p_valid, _ = is_valid_coordinate(parent_node, aid)
                        if p_valid:
                            parent_uri = register_location_node(g, parent_node, location_nodes_registry)
                            g.add((loc_uri, FLOOD.hasParentLocation, parent_uri))
                            g.add((parent_uri, FLOOD.hasSubLocation, loc_uri))
                    else:
                        parent_name_clean = parent_name.strip()
                        if not any(re.search(rf'\b{re.escape(city)}\b', parent_name_clean.lower()) for city in EXPANDED_FOREIGN_PROBE_CITIES):
                            parent_id = re.sub(r'\W+', '_', parent_name_clean).strip('_').lower()
                            parent_uri = RES[f"loc_{parent_id}"]
                            if parent_id not in location_nodes_registry:
                                location_nodes_registry[parent_id] = parent_uri
                                g.add((parent_uri, RDF.type, FLOOD.Province))
                                g.add((parent_uri, RDFS.label, Literal(parent_name_clean)))
                                g.add((parent_uri, FLOOD.nameEn, Literal(parent_name_clean, datatype=XSD.string)))
                                g.add((parent_uri, FLOOD.adminLevel, Literal(1, datatype=XSD.integer)))
                                
                            g.add((loc_uri, FLOOD.hasParentLocation, parent_uri))
                            g.add((parent_uri, FLOOD.hasSubLocation, loc_uri))

            # Contextual Semantic Role Classification (Strict Sentence-Level)
            name_th = node.get('text_th', '')
            name_en = node.get('text_en', '')
            
            has_evac_cue = False
            has_flood_cue = False
            is_origin_cue = False
            
            # Check Thai sentences
            if name_th:
                for s in sentences_th:
                    if name_th in s:
                        pos_loc = s.find(name_th)
                        if any(kw in s for kw in EVAC_KEYWORDS_TH):
                            has_evac_cue = True
                        elif any(kw in s for kw in EVAC_GENERAL_TH):
                            pos_evac = s.find('อพยพ')
                            if abs(pos_loc - pos_evac) <= 40:
                                has_evac_cue = True
                        
                        # Origin cue check (e.g., volunteers from Area B)
                        for okw in ORIGIN_KEYWORDS_TH:
                            pos_origin = s.find(okw)
                            if pos_origin != -1 and 0 <= (pos_loc - (pos_origin + len(okw))) <= 15:
                                is_origin_cue = True
                                break

                        if any(kw in s for kw in FLOOD_KEYWORDS_TH):
                            has_flood_cue = True
                            
            # Check English sub-sentences if needed
            if not (has_evac_cue and has_flood_cue) and name_en:
                for para in sentences_en:
                    fine_sents = re.split(r'\.\s+', para)
                    for s in fine_sents:
                        m_loc = re.search(rf'\b{re.escape(name_en)}\b', s, re.IGNORECASE)
                        if m_loc:
                            if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EVAC_KEYWORDS_EN):
                                m_kws = [m for m in (re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in EVAC_KEYWORDS_EN) if m]
                                if m_kws:
                                    m_kw = m_kws[0]
                                    if abs(m_loc.start() - m_kw.start()) <= 80:
                                        has_evac_cue = True
                            
                            # Origin cue check in English
                            for okw in ORIGIN_KEYWORDS_EN:
                                m_origin = re.search(rf'\b{re.escape(okw)}\s+{re.escape(name_en)}\b', s, re.IGNORECASE)
                                if m_origin:
                                    is_origin_cue = True
                                    break

                            if any(re.search(rf'\b{re.escape(kw)}\b', s, re.IGNORECASE) for kw in FLOOD_KEYWORDS_EN):
                                has_flood_cue = True

            # Assign Bidirectional Relations
            if has_evac_cue:
                g.add((event_uri, FLOOD.hasLocation_Evacuation, loc_uri))
                g.add((loc_uri, FLOOD.isEvacuationLocationOf, event_uri))
            elif is_origin_cue and not has_evac_cue:
                # Origin of volunteers/assistance (Area B) without direct inundation is strictly General
                g.add((event_uri, FLOOD.hasLocation_General, loc_uri))
                g.add((loc_uri, FLOOD.isGeneralLocationOf, event_uri))
            elif has_flood_cue:
                g.add((event_uri, FLOOD.hasLocation_Flood, loc_uri))
                g.add((loc_uri, FLOOD.isFloodLocationOf, event_uri))
            else:
                g.add((event_uri, FLOOD.hasLocation_General, loc_uri))
                g.add((loc_uri, FLOOD.isGeneralLocationOf, event_uri))

        # 3. Time Entities (Bidirectional) - with Temporal Normalization
        raw_time_entities = art.get('ner_entities', {}).get('TIME', [])
        pub_date = art.get('date')
        time_entities = normalize_temporal_entities(raw_time_entities, anchor_date=pub_date)
        for t_idx, t in enumerate(time_entities):
            time_uri = RES[f"time_{aid}_{t_idx+1}"]
            g.add((time_uri, RDF.type, FLOOD.TimeEntity))
            time_expr = t.get('display_date') or t.get('time_expression') or t.get('word', '')
            g.add((time_uri, FLOOD.timeExpression, Literal(time_expr, datatype=XSD.string)))
            if t.get('normalized_date'):
                g.add((time_uri, FLOOD.normalizedDate, Literal(t['normalized_date'], datatype=XSD.date)))
            cal = t.get('calendar_system') or ('BuddhistEra' if t.get('calendar') == 'BE' else 'CommonEra')
            g.add((time_uri, FLOOD.calendarSystem, Literal(cal, datatype=XSD.string)))
                
            time_label = f"Time: {time_expr}" if time_expr else f"Time #{aid}_{t_idx+1}"
            g.add((time_uri, RDFS.label, Literal(time_label)))
                
            g.add((event_uri, FLOOD.occursOnDate, time_uri))
            g.add((time_uri, FLOOD.isDateOfFlood, event_uri))

        # 4. Impact Entities (Bidirectional) - with Anti-Hallucination & Clean Categorization
        raw_quant_entities = art.get('ner_entities', {}).get('QUANTITY', [])
        quant_entities = clean_impact_entities(raw_quant_entities)
        for q_idx, q in enumerate(quant_entities):
            raw_expr = q.get('raw_expression') or q.get('word', '')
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
            g.add((impact_uri, FLOOD.rawImpactExpression, Literal(raw_expr, datatype=XSD.string)))
            g.add((impact_uri, FLOOD.impactType, Literal(type_label, datatype=XSD.string)))
            if val is not None:
                g.add((impact_uri, FLOOD.quantityValue, Literal(val, datatype=XSD.decimal)))
            if unit:
                g.add((impact_uri, FLOOD.unit, Literal(unit, datatype=XSD.string)))
                
            impact_label = f"{type_label}: {raw_expr}" if raw_expr else f"{type_label} #{aid}_{q_idx+1}"
            g.add((impact_uri, RDFS.label, Literal(impact_label)))
                
            g.add((event_uri, FLOOD.hasImpact, impact_uri))
            g.add((impact_uri, FLOOD.isImpactOf, event_uri))

    if log_skipped:
        log_file = Path('data/processed/rdf/skipped_nodes_log.json')
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(skipped_nodes_log, f, ensure_ascii=False, indent=2)
            
        reports_file = Path('reports/skipped_nodes_log.json')
        reports_file.parent.mkdir(parents=True, exist_ok=True)
        with open(reports_file, 'w', encoding='utf-8') as f:
            json.dump(skipped_nodes_log, f, ensure_ascii=False, indent=2)

    return g, skipped_nodes_log


if __name__ == '__main__':
    print(f"Generating full RDF triples for ALL 695 articles with complete canonical hierarchy...")
    graph, skipped_nodes = build_rdf_graph_for_articles(article_ids=None)
    
    out_file = Path('data/processed/rdf/full_graph_695.ttl')
    out_file.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(destination=str(out_file), format='turtle')
    
    # Also sync to workspace root as full_graph_695.ttl
    graph.serialize(destination='full_graph_695.ttl', format='turtle')
    
    # Also regenerate sample 10 articles
    SELECTED_10 = [133, 1, 12, 64, 453, 497, 349, 457, 423, 659]
    g10, _ = build_rdf_graph_for_articles(article_ids=SELECTED_10, log_skipped=False)
    g10.serialize(destination='data/processed/rdf/sample_10_articles.ttl', format='turtle')
    
    print(f"Successfully generated {len(graph):,} triples saved to {out_file} and full_graph_695.ttl")
    print(f"Total invalid/un-geocoded nodes skipped across 695 articles: {len(skipped_nodes):,}")
