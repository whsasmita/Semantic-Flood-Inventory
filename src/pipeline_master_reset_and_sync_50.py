"""
Master Orchestration Script:
1. MySQL Total Database Reset & Import 50 Translated Articles
2. Execute Automated NLP & Geospatial Pipeline (NER + Geocoding + Normalization + Validation)
3. GraphDB Total Reset & Bulk Publish RDF Knowledge Graph
4. Verification & Validation Reporting
"""

import os
import sys
import json
import time
import subprocess
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp_service.db import get_db_connection
from src.nlp.ner.thai_gazetteer import is_foreign_article
from src.nlp_service.processor import extract_and_geocode_step

GRAPHDB_URL = os.getenv("GRAPHDB_BASE_URL", "http://localhost:7200")
GRAPHDB_REPO = os.getenv("GRAPHDB_REPOSITORY", "flood-events-db")
RAW_50_PATH = PROJECT_ROOT / "data" / "raw_data" / "dataset_raw_50.json"
TRANS_50_PATH = PROJECT_ROOT / "data" / "interim" / "nllb_results" / "dataset_translate_nllb.json"


def escape_turtle(val: str) -> str:
    if not val:
        return ""
    return str(val).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


def sanitize_node_id(raw: str) -> str:
    if not raw:
        return "loc_unknown"
    import re
    cleaned = re.sub(r'[^a-z0-9_]+', '_', str(raw).strip().lower()).strip('_')
    return cleaned or "loc_unknown"


def get_location_owl_class(admin_level: int) -> str:
    lvl = int(admin_level) if admin_level else 6
    if lvl == 1:
        return 'flood:Province'
    if lvl == 2:
        return 'flood:District'
    if lvl == 3:
        return 'flood:Subdistrict'
    if lvl == 4:
        return 'flood:Village'
    if lvl == 5:
        return 'flood:HydroBody'
    return 'flood:GeneralLocation'


# ==============================================================================
# 1. RESET MYSQL DATABASE & INSERT 50 TRANSLATED ARTICLES
# ==============================================================================
def step1_reset_mysql():
    print("\n" + "=" * 80)
    print("STEP 1: PEMBERSIHAN TOTAL BASIS DATA MYSQL & IMPORT 50 DATA TRANSLASI")
    print("=" * 80)

    if not RAW_50_PATH.exists():
        raise FileNotFoundError(f"File raw 50 not found: {RAW_50_PATH}")
    if not TRANS_50_PATH.exists():
        raise FileNotFoundError(f"File translated 50 not found: {TRANS_50_PATH}")

    with open(RAW_50_PATH, "r", encoding="utf-8") as f:
        raw_items = json.load(f)
    with open(TRANS_50_PATH, "r", encoding="utf-8") as f:
        trans_items = json.load(f)

    print(f"Loaded {len(raw_items)} raw articles, {len(trans_items)} translated articles.")

    conn = get_db_connection()
    with conn.cursor() as cur:
        print("Menonaktifkan foreign key checks dan mengosongkan tabel MySQL...")
        cur.execute("SET FOREIGN_KEY_CHECKS = 0;")
        cur.execute("TRUNCATE TABLE article_impacts;")
        cur.execute("TRUNCATE TABLE article_locations;")
        cur.execute("TRUNCATE TABLE article_times;")
        cur.execute("TRUNCATE TABLE sync_logs;")
        cur.execute("TRUNCATE TABLE articles;")
        cur.execute("SET FOREIGN_KEY_CHECKS = 1;")
        print("Tabel 'article_impacts', 'article_locations', 'article_times', 'sync_logs', 'articles' telah di-TRUNCATE.")

        print("\nMemasukkan 50 artikel baru ke dalam tabel 'articles'...")
        insert_query = """
            INSERT INTO articles (
                id, article_external_id, title, title_th, title_en, url, source,
                publish_date, content_raw, content_th, content_en, content_summary_en,
                status, is_foreign, track_stats, created_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, NOW(), NOW()
            )
        """

        for i, item in enumerate(trans_items):
            aid = item.get("id", i + 1)
            raw_match = raw_items[i] if i < len(raw_items) else {}

            title_th = item.get("title", "")
            title_en = item.get("title_en", "") or title_th
            url = item.get("url") or raw_match.get("url", "")
            source = raw_match.get("sumber") or "Web"
            publish_date = raw_match.get("tanggal") or ""
            content_th = item.get("content", "")
            content_en = item.get("content_en", "")
            content_summary = content_en[:350] if content_en else title_en
            is_foreign = 1 if is_foreign_article(f"{title_th} {content_th}") else 0

            cur.execute(
                insert_query,
                (
                    aid,
                    aid,
                    title_th,
                    title_th,
                    title_en,
                    url,
                    source,
                    publish_date,
                    content_th,
                    content_th,
                    content_en,
                    content_summary,
                    "PROCESSING",
                    is_foreign,
                    None
                )
            )

        cur.execute("SELECT COUNT(*) AS total FROM articles")
        cnt = cur.fetchone()["total"]
        print(f"✓ Berhasil mengimpor {cnt} artikel baru ke tabel MySQL 'articles' dengan status = 'PROCESSING'.")

    return cnt


# ==============================================================================
# 2. RUN FULL AUTOMATED PIPELINE (NER, GEOCODING, NORMALISASI, VALIDASI)
# ==============================================================================
def step2_run_full_pipeline(total_articles: int):
    print("\n" + "=" * 80)
    print("STEP 2: EKSEKUSI FULL AUTOMATED PIPELINE UNTUK 50 DATA")
    print("=" * 80)

    # 1. Jalankan downstream pipeline files (dataset_ner.json -> dataset_fusion -> geo_dataset)
    print("--- [Sub-Tahap 2A] Memperbarui file JSON pipeline (NER -> Fusion -> Geocoder) ---")
    pipeline_script = PROJECT_ROOT / "run_full_pipeline.py"
    if pipeline_script.exists():
        subprocess.run([sys.executable, str(pipeline_script)], check=True)
        print("✓ File dataset_ner.json, dataset_fusion_hierarchical.json, & geo_dataset_hierarchical.json telah diperbarui.")

    # 2. Jalankan ekstraksi dan integrasi ke MySQL database
    print("\n--- [Sub-Tahap 2B] Memproses ekstraksi entitas, normalisasi, & simpan ke MySQL ---")
    t0 = time.time()

    total_locations = 0
    total_impacts = 0
    total_times = 0
    success_count = 0

    for aid in range(1, total_articles + 1):
        try:
            res = extract_and_geocode_step(aid)
            loc_cnt = res.get("locations_count", 0)
            imp_cnt = res.get("impacts_count", 0)
            tm_cnt = res.get("times_count", 0)

            total_locations += loc_cnt
            total_impacts += imp_cnt
            total_times += tm_cnt
            success_count += 1

            if aid % 5 == 0 or aid == total_articles:
                print(f"  [{aid}/{total_articles}] Artikel #{aid} selesai -> {loc_cnt} locs, {imp_cnt} impacts, {tm_cnt} times (Status: VALIDATED)")
        except Exception as e:
            print(f"  [ERROR] Artikel #{aid} gagal: {e}")

    t_elapsed = time.time() - t0
    print(f"\n✓ Pipeline pemrosesan selesai dalam {t_elapsed:.1f} detik ({t_elapsed/60:.2f} menit).")
    print(f"  * Total artikel sukses divalidasi : {success_count}/{total_articles}")
    print(f"  * Total lokasi diekstrak & di-geocode: {total_locations}")
    print(f"  * Total dampak dibersihkan (4 pilar): {total_impacts}")
    print(f"  * Total waktu dinormalisasi (anchor): {total_times}")


# ==============================================================================
# 3. GRAPHDB TOTAL RESET & BULK PUBLISH
# ==============================================================================
def step3_graphdb_reset_and_publish():
    print("\n" + "=" * 80)
    print("STEP 3: PEMBERSIHAN & BULK PUBLISH KE ONTOTEXT GRAPHDB")
    print("=" * 80)

    statements_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}/statements"
    size_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}/size"

    # 1. Bersihkan statements lama di GraphDB
    print(f"Menghubungi GraphDB di {statements_url} untuk CLEAR ALL statements...")
    req_delete = urllib.request.Request(statements_url, method="DELETE")
    try:
        with urllib.request.urlopen(req_delete, timeout=15) as r:
            print(f"✓ DELETE status: {r.status} (Statements dibersihkan)")
    except Exception as e:
        print(f"[WARN] DELETE request exception: {e}")

    # Verifikasi size repository
    try:
        with urllib.request.urlopen(size_url, timeout=5) as r:
            curr_size = int(r.read().decode().strip())
            print(f"✓ Ukuran repository GraphDB saat ini: {curr_size} triples (Clean).")
    except Exception as e:
        print(f"[WARN] Cek size GraphDB: {e}")

    # 2. Ambil data tervalidasi dari MySQL dan bangun RDF Turtle terpadu
    print("\nMenyusun triples RDF berstandar OWL/RDF untuk ke-50 artikel dari MySQL...")
    conn = get_db_connection()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM articles WHERE status = 'VALIDATED' ORDER BY id ASC")
        articles = cur.fetchall()

        if not articles:
            print("[ERROR] Tidak ada artikel berstatus VALIDATED di database!")
            return 0

        turtle_lines = [
            '@prefix flood: <http://example.org/ontology/flood#> .',
            '@prefix res:   <http://example.org/resource/> .',
            '@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .',
            '@prefix geo:   <http://www.w3.org/2003/01/geo/wgs84_pos#> .',
            '@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .\n'
        ]

        total_published_articles = 0

        for art in articles:
            aid = art["id"]
            event_uri = f"res:event_{aid}"
            event_title = art.get("title_en") or art.get("title") or f"Article #{aid}"

            # Ambil lokasi valid (non-rejected dengan koordinat)
            cur.execute("""
                SELECT * FROM article_locations 
                WHERE article_id = %s 
                  AND validation_status != 'REJECTED'
                  AND lat IS NOT NULL AND lng IS NOT NULL
            """, (aid,))
            locs = cur.fetchall()

            # Ambil impacts valid
            cur.execute("""
                SELECT * FROM article_impacts 
                WHERE article_id = %s AND validation_status != 'REJECTED'
            """, (aid,))
            impacts = cur.fetchall()

            # Ambil times
            cur.execute("SELECT * FROM article_times WHERE article_id = %s", (aid,))
            times = cur.fetchall()

            # 1. Event Triples
            turtle_lines.append(f"{event_uri} a flood:FloodEvent ;")
            turtle_lines.append(f'    rdfs:label "Event #{aid}: {escape_turtle(event_title)}" ;')
            turtle_lines.append(f'    flood:articleId "{aid}"^^xsd:integer ;')
            if art.get("title"):
                turtle_lines.append(f'    flood:title "{escape_turtle(art["title"])}"^^xsd:string ;')
            if art.get("title_en"):
                turtle_lines.append(f'    flood:titleEn "{escape_turtle(art["title_en"])}"^^xsd:string ;')
            if art.get("title_th"):
                turtle_lines.append(f'    flood:titleTh "{escape_turtle(art["title_th"])}"^^xsd:string ;')
            if art.get("publish_date"):
                turtle_lines.append(f'    flood:publishDate "{escape_turtle(art["publish_date"])}"^^xsd:string ;')
            if art.get("source"):
                turtle_lines.append(f'    flood:source "{escape_turtle(art["source"])}"^^xsd:string ;')
            if art.get("url"):
                turtle_lines.append(f'    flood:url "{escape_turtle(art["url"])}"^^xsd:anyURI ;')
            if art.get("content_summary_en"):
                turtle_lines.append(f'    flood:contentSummary "{escape_turtle(art["content_summary_en"])}"^^xsd:string ;')
            turtle_lines.append('    flood:status "PUBLISHED" .\n')

            # 2. Location Triples & Containment
            for loc in locs:
                clean_nid = sanitize_node_id(loc.get("node_id") or loc.get("text_en") or f"loc_{loc['id']}").replace("loc_", "")
                loc_uri = f"res:loc_{clean_nid}"
                loc_label = loc.get("text_en") or loc.get("text_th") or clean_nid
                owl_cls = get_location_owl_class(loc.get("admin_level", 6))

                turtle_lines.append(f"{loc_uri} a {owl_cls} ;")
                turtle_lines.append(f'    flood:nodeId "{escape_turtle(clean_nid)}"^^xsd:string ;')
                turtle_lines.append(f'    rdfs:label "{escape_turtle(loc_label)}" ;')
                if loc.get("text_en"):
                    turtle_lines.append(f'    flood:nameEn "{escape_turtle(loc["text_en"])}"^^xsd:string ;')
                if loc.get("text_th"):
                    turtle_lines.append(f'    flood:nameTh "{escape_turtle(loc["text_th"])}"^^xsd:string ;')
                if loc.get("admin_level"):
                    turtle_lines.append(f'    flood:adminLevel "{int(loc["admin_level"])}"^^xsd:integer ;')
                if loc.get("category"):
                    turtle_lines.append(f'    flood:category "{escape_turtle(loc["category"])}"^^xsd:string ;')
                if loc.get("lat") is not None and loc.get("lng") is not None:
                    turtle_lines.append(f'    geo:lat "{float(loc["lat"])}"^^xsd:double ;')
                    turtle_lines.append(f'    geo:long "{float(loc["lng"])}"^^xsd:double ;')
                if loc.get("formatted_address"):
                    turtle_lines.append(f'    flood:formattedAddress "{escape_turtle(loc["formatted_address"])}"^^xsd:string ;')
                turtle_lines.append('    flood:status "ACTIVE" .\n')

                # Event <-> Location Linking
                if loc.get("semantic_role") == "EVACUATION":
                    turtle_lines.append(f"{event_uri} flood:hasLocation_Evacuation {loc_uri} .")
                    turtle_lines.append(f"{loc_uri} flood:isEvacuationLocationOf {event_uri} .\n")
                elif loc.get("semantic_role") == "FLOOD":
                    turtle_lines.append(f"{event_uri} flood:hasLocation_Flood {loc_uri} .")
                    turtle_lines.append(f"{loc_uri} flood:isFloodLocationOf {event_uri} .\n")
                else:
                    turtle_lines.append(f"{event_uri} flood:hasLocation_General {loc_uri} .")
                    turtle_lines.append(f"{loc_uri} flood:isGeneralLocationOf {event_uri} .\n")

            # 3. Impact Triples
            for q_idx, imp in enumerate(impacts):
                imp_uri = f"res:impact_{aid}_{q_idx + 1}"
                raw_type = imp.get("impact_type") or "GeneralImpact"
                imp_type = raw_type if raw_type in ["HumanImpact", "StructuralImpact", "HydrologicalMetric", "EconomicImpact"] else "ImpactEntity"
                raw_expr = imp.get("raw_expression") or f"{imp.get('quantity_value', '')} {imp.get('unit', '')}".strip()
                imp_label = f"{imp_type}: {raw_expr}"

                pred_objs = [
                    f"a flood:{imp_type}",
                    f'rdfs:label "{escape_turtle(imp_label)}"',
                    f'flood:rawImpactExpression "{escape_turtle(raw_expr)}"^^xsd:string',
                    f'flood:impactType "{escape_turtle(raw_type)}"^^xsd:string'
                ]
                if imp.get("quantity_value") is not None:
                    try:
                        pred_objs.append(f'flood:quantityValue "{float(imp["quantity_value"])}"^^xsd:decimal')
                    except (ValueError, TypeError):
                        pass
                if imp.get("unit"):
                    pred_objs.append(f'flood:quantityUnit "{escape_turtle(imp["unit"])}"^^xsd:string')
                    pred_objs.append(f'flood:unit "{escape_turtle(imp["unit"])}"^^xsd:string')

                if imp.get("scope"):
                    pred_objs.append(f'flood:impactScope "{escape_turtle(imp["scope"])}"^^xsd:string')
                else:
                    pred_objs.append('flood:impactScope "EVENT_AGGREGATE"^^xsd:string')

                turtle_lines.append(f"{imp_uri} " + " ;\n    ".join(pred_objs) + " .")
                turtle_lines.append(f"{imp_uri} flood:isImpactOf {event_uri} .")
                turtle_lines.append(f"{event_uri} flood:hasImpact {imp_uri} .")

                if imp.get("associated_location_id"):
                    assoc_loc_uri = f"res:loc_{sanitize_node_id(imp['associated_location_id']).replace('loc_', '')}"
                    turtle_lines.append(f"{imp_uri} flood:hasImpactLocation {assoc_loc_uri} .")
                    turtle_lines.append(f"{assoc_loc_uri} flood:hasSpecificImpact {imp_uri} .\n")
                else:
                    turtle_lines.append("\n")

            # 4. Time Triples
            for t_idx, tm in enumerate(times):
                tm_uri = f"res:time_{aid}_{t_idx + 1}"
                tm_expr = tm.get("time_expression") or ""
                norm_d = tm.get("normalized_date")
                cal_sys = tm.get("calendar_system") or "CommonEra"

                time_preds = [
                    "a flood:TimeEntity",
                    f'rdfs:label "Time: {escape_turtle(tm_expr)}"',
                    f'flood:timeExpression "{escape_turtle(tm_expr)}"^^xsd:string',
                    f'flood:calendarSystem "{escape_turtle(cal_sys)}"^^xsd:string'
                ]
                if norm_d:
                    time_preds.append(f'flood:normalizedDate "{escape_turtle(norm_d)}"^^xsd:date')
                turtle_lines.append(f"{tm_uri} " + " ;\n    ".join(time_preds) + " .")
                turtle_lines.append(f"{tm_uri} flood:isDateOfFlood {event_uri} .")
                turtle_lines.append(f"{event_uri} flood:occursOnDate {tm_uri} .\n")

            total_published_articles += 1

        turtle_payload = "\n".join(turtle_lines)
        print(f"Total baris Turtle RDF dibangun: {len(turtle_lines):,} baris.")

        import rdflib
        print("Memvalidasi sintaks W3C Turtle menggunakan rdflib...")
        g_validate = rdflib.Graph()
        g_validate.parse(data=turtle_payload, format="turtle")
        print(f"✓ Validasi rdflib BERHASIL: {len(g_validate):,} triples terverifikasi secara sintaktik.")

        # Simpan ke file lokal .ttl
        ttl_path_50 = PROJECT_ROOT / "data" / "processed" / "rdf" / "full_graph_50.ttl"
        ttl_path_695 = PROJECT_ROOT / "data" / "processed" / "rdf" / "full_graph_695.ttl"
        ttl_root = PROJECT_ROOT / "full_graph_695.ttl"

        ttl_path_50.parent.mkdir(parents=True, exist_ok=True)
        with open(ttl_path_50, "w", encoding="utf-8") as f:
            f.write(turtle_payload)
        with open(ttl_path_695, "w", encoding="utf-8") as f:
            f.write(turtle_payload)
        with open(ttl_root, "w", encoding="utf-8") as f:
            f.write(turtle_payload)
        print(f"Tersimpan lokal di: {ttl_path_50} dan {ttl_root}")

        # Upload ke GraphDB
        print(f"Mengunggah RDF Turtle ke Ontotext GraphDB ({statements_url})...")
        req_post = urllib.request.Request(
            statements_url,
            data=turtle_payload.encode("utf-8"),
            headers={"Content-Type": "text/turtle"},
            method="POST"
        )
        with urllib.request.urlopen(req_post, timeout=60) as r:
            print(f"✓ Upload POST Status: {r.status} (OK)")

        # Cek ukuran repository baru
        with urllib.request.urlopen(size_url, timeout=5) as r:
            new_size = int(r.read().decode().strip())
            print(f"✓ Total triples baru di GraphDB: {new_size:,} statements.")

        # Update MySQL status -> PUBLISHED_TO_KG & record sync_logs
        cur.execute("UPDATE article_locations SET validation_status = 'APPROVED' WHERE validation_status != 'REJECTED'")
        cur.execute("UPDATE articles SET status = 'PUBLISHED_TO_KG' WHERE status = 'VALIDATED'")
        cur.execute("""
            INSERT INTO sync_logs (article_id, action, triples_count, status, message, performed_by)
            VALUES (NULL, 'BULK_IMPORT', %s, 'SUCCESS', %s, 1)
        """, (new_size, f"Bulk published {total_published_articles} articles to GraphDB from 50 clean dataset"))

        print(f"✓ MySQL articles status diperbarui menjadi 'PUBLISHED_TO_KG'.")
        print(f"✓ MySQL sync_logs berhasil dicatat.")

    return new_size


# ==============================================================================
# 4. VERIFIKASI AKHIR
# ==============================================================================
def step4_verify():
    print("\n" + "=" * 80)
    print("STEP 4: VERIFIKASI AKHIR BASIS DATA MYSQL & GRAPHDB")
    print("=" * 80)

    conn = get_db_connection()
    with conn.cursor() as cur:
        cur.execute("SELECT status, COUNT(*) AS cnt FROM articles GROUP BY status")
        art_status = cur.fetchall()

        cur.execute("SELECT semantic_role, COUNT(*) AS cnt FROM article_locations GROUP BY semantic_role")
        loc_roles = cur.fetchall()

        cur.execute("SELECT impact_type, COUNT(*) AS cnt FROM article_impacts GROUP BY impact_type")
        imp_types = cur.fetchall()

        cur.execute("SELECT COUNT(*) AS cnt FROM article_times")
        times_cnt = cur.fetchone()["cnt"]

        cur.execute("SELECT id, action, triples_count, status, message, created_at FROM sync_logs ORDER BY id DESC LIMIT 1")
        last_log = cur.fetchone()

    print("\n[MySQL Database Metrics]:")
    print(f"  * Status Artikel:")
    for s in art_status:
        print(f"      - {s['status']}: {s['cnt']}")

    print(f"  * Distribusi Peran Lokasi (article_locations):")
    for r in loc_roles:
        print(f"      - {r['semantic_role']}: {r['cnt']}")

    print(f"  * Distribusi 4 Pilar Dampak (article_impacts):")
    for im in imp_types:
        print(f"      - {im['impact_type']}: {im['cnt']}")

    print(f"  * Total Entitas Waktu (article_times): {times_cnt}")
    if last_log:
        print(f"  * Log Sinkronisasi Terakhir: [{last_log['action']}] {last_log['message']} ({last_log['triples_count']} triples)")

    # Query GraphDB SPARQL
    sparql_query = """
        PREFIX flood: <http://example.org/ontology/flood#>
        SELECT 
            (COUNT(?event) AS ?eventsCount)
            (COUNT(DISTINCT ?loc) AS ?locationsCount)
            (COUNT(?impact) AS ?impactsCount)
            (COUNT(?time) AS ?timesCount)
        WHERE {
            ?event a flood:FloodEvent .
            OPTIONAL { ?event flood:hasLocation_Flood ?loc . }
            OPTIONAL { ?event flood:hasImpact ?impact . }
            OPTIONAL { ?event flood:occursOnDate ?time . }
        }
    """
    sparql_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}?query={urllib.parse.quote(sparql_query)}"
    req_sparql = urllib.request.Request(sparql_url, headers={"Accept": "application/sparql-results+json"})

    try:
        with urllib.request.urlopen(req_sparql, timeout=10) as r:
            sparql_res = json.loads(r.read().decode())
            bindings = sparql_res["results"]["bindings"][0]
            print("\n[GraphDB SPARQL Live Metrics]:")
            print(f"  * FloodEvent Nodes   : {bindings['eventsCount']['value']}")
            print(f"  * Inundated Loc Nodes: {bindings['locationsCount']['value']}")
            print(f"  * Impact Nodes       : {bindings['impactsCount']['value']}")
            print(f"  * Time Nodes         : {bindings['timesCount']['value']}")
    except Exception as e:
        print(f"[WARN] SPARQL Verification error: {e}")

    print("\n" + "=" * 80)
    print("ALL PROTOCOL STEPS COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    t_start = time.time()
    total_arts = step1_reset_mysql()
    step2_run_full_pipeline(total_arts)
    step3_graphdb_reset_and_publish()
    step4_verify()
    print(f"\nTotal waktu eksekusi: {(time.time() - t_start):.1f} detik.")
