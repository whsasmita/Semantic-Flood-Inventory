"""
Full Scale Verification Script for full_graph_695.ttl
Executes 6 mandatory checks defined in Tahap 2.
"""

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
import rdflib

sys.stdout.reconfigure(encoding='utf-8')

GRAPH_PATH = 'data/processed/rdf/full_graph_695.ttl'
GEO_DATASET_PATH = 'data/processed/geocoder/geo_dataset_hierarchical.json'
SKIPPED_LOG_PATH = 'data/processed/rdf/skipped_nodes_log.json'

print("=" * 80)
print("=== FULL-SCALE RDF KNOWLEDGE GRAPH VERIFICATION (695 ARTICLES) ===")
print("=" * 80)

g = rdflib.Graph()
print(f"Loading graph from {GRAPH_PATH}...")
g.parse(GRAPH_PATH, format='turtle')
print(f"Loaded {len(g):,} triples successfully.\n")

with open(GEO_DATASET_PATH, 'r', encoding='utf-8') as f:
    geo_data = {a['id']: a for a in json.load(f)}

with open(SKIPPED_LOG_PATH, 'r', encoding='utf-8') as f:
    skipped_log = json.load(f)

# -----------------------------------------------------------------------------
# CHECK 1: Cek Node dengan Geocode Level Tidak Valid
# -----------------------------------------------------------------------------
print("-" * 60)
print("CHECK 1: CEK NODE DENGAN GEOCODE_LEVEL TIDAK VALID DI GRAPH")
print("-" * 60)

q1 = """
PREFIX flood: <http://example.org/ontology/flood#>
SELECT ?loc ?geolvl ?name WHERE {
    ?loc flood:geocodeLevel ?geolvl .
    OPTIONAL { ?loc flood:nameEn ?name . }
    FILTER(?geolvl IN ("FAILED", "REJECTED_OUT_OF_BOUNDS", "UNRESOLVED", "REJECTED"))
}
"""
res1 = list(g.query(q1))
print(f"Hasil Query 1 (Geocode Level Tidak Valid): {len(res1)} node")
if res1:
    for row in res1:
        print(f"  [ALERT] Node: {row.loc} | Name: {row.name} | GeocodeLevel: {row.geolvl}")
else:
    print("  >>> STATUS: PASS (0 node dengan geocode level tidak valid di dalam graph) <<<")

# Also check for any node lacking lat/lng
q1_null = """
PREFIX flood: <http://example.org/ontology/flood#>
PREFIX geo: <http://www.w3.org/2003/01/geo/wgs84_pos#>
SELECT ?loc ?name WHERE {
    ?loc a ?type .
    FILTER(?type IN (flood:Location, flood:Province, flood:District, flood:Subdistrict, flood:Village, flood:HydroBody, flood:GeneralLocation))
    OPTIONAL { ?loc flood:nameEn ?name . }
    OPTIONAL { ?loc geo:lat ?lat . }
    OPTIONAL { ?loc geo:long ?lng . }
    FILTER(!BOUND(?lat) || !BOUND(?lng))
}
"""
res1_null = list(g.query(q1_null))
print(f"Cek Tambahan (Node Tanpa Koordinat lat/long): {len(res1_null)} node")

# -----------------------------------------------------------------------------
# CHECK 2: Cek Toponim Asing yang Masih Terhubung ke FloodEvent
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("CHECK 2: CEK TOPONIM ASING TERHUBUNG KE FLOODEVENT")
print("-" * 60)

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

FOREIGN_ARTICLES = {3, 4, 37, 158, 196, 300, 322, 672, 674, 678, 680, 692}

q2 = """
PREFIX flood: <http://example.org/ontology/flood#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?event ?rel ?loc ?nameEn ?addr WHERE {
    { ?event flood:hasLocation_Flood ?loc . BIND("hasLocation_Flood" AS ?rel) }
    UNION
    { ?event flood:hasLocation_Evacuation ?loc . BIND("hasLocation_Evacuation" AS ?rel) }
    ?loc rdfs:label ?nameEn .
    OPTIONAL { ?loc flood:formattedAddress ?addr . }
    ?event flood:articleId ?aid .
}
"""
res2 = list(g.query(q2))

escaped_foreign_domestic = []
allowed_pois = []
for r in res2:
    aid_match = re.search(r'event_(\d+)', str(r.event))
    if not aid_match:
        continue
    aid = int(aid_match.group(1))
    if aid in FOREIGN_ARTICLES:
        continue # International news allowed
        
    name_lower = str(r.nameEn).lower()
    addr_str = str(r.addr or '')
    for city in EXPANDED_FOREIGN_PROBE_CITIES:
        if re.search(rf'\b{re.escape(city)}\b', name_lower):
            is_shanghai_mansion = "shanghai" in city and "shanghai mansion" in addr_str.lower()
            is_hong_kong_sakaeo = "hong kong" in city and ("สระแก้ว" in addr_str or "อรัญประเทศ" in addr_str)
            if is_shanghai_mansion or is_hong_kong_sakaeo:
                allowed_pois.append({
                    'aid': aid,
                    'nameEn': str(r.nameEn),
                    'addr': addr_str,
                    'city': city
                })
            else:
                escaped_foreign_domestic.append({
                    'event': str(r.event),
                    'aid': aid,
                    'rel': str(r.rel),
                    'loc': str(r.loc),
                    'nameEn': str(r.nameEn),
                    'addr': addr_str,
                    'matched_foreign_city': city
                })

print(f"Total Relasi Event-Location pada Seluruh Graph: {len(res2):,}")
print(f"POI Lokal Sah Menggunakan Nama Asing di Thailand (Shanghai Mansion, Hong Kong Sa Kaeo): {len(allowed_pois)}")
print(f"Hasil Cek Toponim Asing Murni Lolos pada Artikel Domestik: {len(escaped_foreign_domestic)} kasus")
if escaped_foreign_domestic:
    for ef in escaped_foreign_domestic:
        print(f"  [ALERT] Art #{ef['aid']} ({ef['event']}) -> {ef['rel']} -> {ef['nameEn']} (Addr: {ef['addr']} | Match: {ef['matched_foreign_city']})")
else:
    print("  >>> STATUS: PASS (0 toponim asing murni lolos ke relasi FloodEvent pada artikel domestik) <<<")

# -----------------------------------------------------------------------------
# CHECK 3: Cek Konsistensi Bidirectional di Skala Penuh
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("CHECK 3: CEK KONSISTENSI BIDIRECTIONAL DI SKALA PENUH")
print("-" * 60)

q3 = """
PREFIX flood: <http://example.org/ontology/flood#>
SELECT ?event ?loc ?rel WHERE {
    {
        ?event flood:hasLocation_Flood ?loc .
        FILTER NOT EXISTS { ?loc flood:isFloodLocationOf ?event }
        BIND("hasLocation_Flood_Missing_Inverse" AS ?rel)
    }
    UNION
    {
        ?event flood:hasLocation_Evacuation ?loc .
        FILTER NOT EXISTS { ?loc flood:isEvacuationLocationOf ?event }
        BIND("hasLocation_Evacuation_Missing_Inverse" AS ?rel)
    }
}
"""
res3 = list(g.query(q3))
print(f"Hasil Query 3 (Asimetri Relasi Bidirectional): {len(res3)} kasus")
if res3:
    for r in res3:
        print(f"  [ALERT] Asimetri: {r.event} -> {r.rel} -> {r.loc}")
else:
    print("  >>> STATUS: PASS (100.00% Relasi Forward memiliki Inverse Property yang Presisi) <<<")

# -----------------------------------------------------------------------------
# CHECK 4: Cek Distribusi FLOOD vs EVACUATION
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("CHECK 4: CEK DISTRIBUSI FLOOD vs EVACUATION DI SELURUH GRAPH")
print("-" * 60)

q4_flood = """
PREFIX flood: <http://example.org/ontology/flood#>
SELECT (COUNT(?loc) AS ?count) WHERE {
    ?event flood:hasLocation_Flood ?loc .
}
"""
total_flood_rels = int(list(g.query(q4_flood))[0][0])

q4_evac = """
PREFIX flood: <http://example.org/ontology/flood#>
SELECT (COUNT(?loc) AS ?count) WHERE {
    ?event flood:hasLocation_Evacuation ?loc .
}
"""
total_evac_rels = int(list(g.query(q4_evac))[0][0])

q4_evac_events = """
PREFIX flood: <http://example.org/ontology/flood#>
SELECT DISTINCT ?event WHERE {
    ?event flood:hasLocation_Evacuation ?loc .
}
"""
evac_events = [str(r.event) for r in g.query(q4_evac_events)]
evac_event_ids = sorted([int(re.search(r'event_(\d+)', e).group(1)) for e in evac_events if re.search(r'event_(\d+)', e)])

print(f"Total Relasi 'hasLocation_Flood'      : {total_flood_rels:,}")
print(f"Total Relasi 'hasLocation_Evacuation' : {total_evac_rels:,}")
print(f"Total Artikel dengan Minimal 1 Evakuasi: {len(evac_event_ids)} dari 695 artikel ({len(evac_event_ids)/695*100:.2f}%)")
print(f"Sanity Check: ~{len(evac_event_ids)/695*100:.1f}% artikel banjir meliput evakuasi/posko pengungsian secara eksplisit.")

# -----------------------------------------------------------------------------
# CHECK 5: Audit Sampel Tambahan (15 Artikel Acak dengan Evakuasi)
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("CHECK 5: AUDIT SAMPEL TAMBAHAN 15 ARTIKEL ACAK DENGAN EVAKUASI")
print("-" * 60)

PREV_10 = {133, 1, 12, 64, 453, 497, 349, 457, 423, 659}
available_evac_aids = [aid for aid in evac_event_ids if aid not in PREV_10]

random.seed(42)
sampled_15_aids = sorted(random.sample(available_evac_aids, 15))
print(f"15 Artikel Acak Terpilih (seed=42, no overlap): {sampled_15_aids}\n")

audit_15_results = []
EVAC_KEYWORDS_TH = ['ศูนย์พักพิง', 'ศูนย์ช่วยเหลือ', 'จุดพักพิง', 'ที่พักชั่วคราว', 'ศูนย์อพยพ', 'จุดอพยพ', 'อพยพไป', 'อพยพมา', 'หนีน้ำ', 'อพยพ']
EVAC_KEYWORDS_EN = ['shelter', 'relief center', 'evacuation center', 'safe zone', 'fled to', 'evacuated to', 'relocated to', 'temporary refuge']

for aid in sampled_15_aids:
    art = geo_data[aid]
    title = art.get('title', '')
    
    # Query evac locations for this event
    q_evac_loc = f"""
    PREFIX flood: <http://example.org/ontology/flood#>
    PREFIX geo: <http://www.w3.org/2003/01/geo/wgs84_pos#>
    SELECT ?loc ?nameTh ?nameEn ?adminLvl ?lat ?lng WHERE {{
        res:event_{aid} flood:hasLocation_Evacuation ?loc .
        OPTIONAL {{ ?loc flood:nameTh ?nameTh . }}
        OPTIONAL {{ ?loc flood:nameEn ?nameEn . }}
        OPTIONAL {{ ?loc flood:adminLevel ?adminLvl . }}
        OPTIONAL {{ ?loc geo:lat ?lat . }}
        OPTIONAL {{ ?loc geo:long ?lng . }}
    }}
    """
    locs = list(g.query(q_evac_loc))
    
    # Find sentence context evidence
    evac_sentences_th = []
    for s_idx, s in enumerate(art.get('sentences', [])):
        if any(kw in s for kw in EVAC_KEYWORDS_TH):
            evac_sentences_th.append((s_idx, s.strip()))
            
    evac_sentences_en = []
    for s_idx, s in enumerate(art.get('sentences_en', [])):
        if any(kw in s.lower() for kw in EVAC_KEYWORDS_EN):
            evac_sentences_en.append((s_idx, s.strip()))
            
    audit_15_results.append({
        'aid': aid,
        'title': title,
        'locations': locs,
        'evidence_th': evac_sentences_th,
        'evidence_en': evac_sentences_en
    })

for i, a in enumerate(audit_15_results, 1):
    print(f"[{i}/15] Art #{a['aid']}: {a['title'][:65]}...")
    print(f"   Lokasi Evakuasi ({len(a['locations'])} node):")
    for l in a['locations']:
        print(f"     - {l.nameEn} ({l.nameTh}) | Admin Level: {l.adminLvl} | Coords: ({l.lat}, {l.lng})")
    print("   Bukti Konteks Kalimat Nyata:")
    if a['evidence_th']:
        print(f"     - TH Sent #{a['evidence_th'][0][0]}: \"{a['evidence_th'][0][1][:120]}...\"")
    elif a['evidence_en']:
        print(f"     - EN Sent #{a['evidence_en'][0][0]}: \"{a['evidence_en'][0][1][:120]}...\"")
    print()

# -----------------------------------------------------------------------------
# CHECK 6: Statistik skipped_nodes_log.json Penuh
# -----------------------------------------------------------------------------
print("-" * 60)
print("CHECK 6: STATISTIK SKIPPED_NODES_LOG.JSON PENUH (695 ARTIKEL)")
print("-" * 60)

total_nodes_all = sum(len(a.get('location_fused_nodes', [])) for a in geo_data.values())
total_skipped = len(skipped_log)
total_accepted = total_nodes_all - total_skipped

print(f"Total Seluruh Node Mentah di 695 Artikel: {total_nodes_all:,}")
print(f"Total Node Berhasil Masuk Graph          : {total_accepted:,} ({total_accepted/total_nodes_all*100:.2f}%)")
print(f"Total Node Di-skip dari Graph           : {total_skipped:,} ({total_skipped/total_nodes_all*100:.2f}%)")

reason_counts = Counter(s['reason'] for s in skipped_log)
print("\nBreakdown Alasan Node Di-skip:")
for r, count in reason_counts.most_common():
    print(f"  - {r:40s}: {count:,} node ({count/total_skipped*100:.2f}%)")

skipped_admin_levels = Counter(s.get('admin_level') for s in skipped_log)
print("\nBreakdown Admin Level Node yang Di-skip:")
for lvl, count in sorted(skipped_admin_levels.items(), key=lambda x: str(x[0])):
    print(f"  - Admin Level {lvl}: {count:,} node")
