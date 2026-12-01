"""
Full Master Reset and Sync Pipeline for 695 Articles
Enforces Completeness Quality Gate:
- Triplet Core: valid LOC (in Thailand bounds) + TIME + quantitative IMPACT
- Complete articles -> PUBLISHED_TO_KG & uploaded to Ontotext GraphDB
- Incomplete articles -> INCOMPLETE_ENTITIES & held back from GraphDB
"""

import os
import sys
import re
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
import pymysql
from pymysql.cursors import DictCursor

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp_service.processor import (
    extract_quantities_bilingual,
    clean_impact_entities,
    extract_by_regex,
    TIME_PATTERNS,
    enrich_be_years,
    normalize_temporal_entities,
    _detect_sentence_semantic_role,
    tokenize_sentences
)
from src.nlp.ner.thai_gazetteer import is_foreign_article
from src.ontology.build_rdf_graph import is_valid_coordinate

# Database configurations
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "semantic_flood_db")

# GraphDB configurations
GRAPHDB_URL = os.getenv("GRAPHDB_BASE_URL", "http://localhost:7200")
GRAPHDB_REPO = os.getenv("GRAPHDB_REPOSITORY", "flood-events-db")

GEO_DATASET_FILE = PROJECT_ROOT / "data/processed/geocoder/geo_dataset_hierarchical.json"


def get_db():
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True
    )


def escape_turtle(val):
    if val is None:
        return ""
    return (
        str(val)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def sanitize_node_id(raw):
    if not raw:
        return "loc_unknown"
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", str(raw).strip().lower())
    return cleaned.strip("_") or "loc_unknown"


def get_location_owl_class(admin_level):
    lvl = None
    try:
        lvl = int(admin_level)
    except (ValueError, TypeError):
        pass
    if lvl == 1:
        return "flood:Province"
    if lvl == 2:
        return "flood:District"
    if lvl == 3:
        return "flood:Subdistrict"
    if lvl == 4:
        return "flood:Village"
    if lvl == 5:
        return "flood:HydroBody"
    return "flood:GeneralLocation"


def build_article_turtle(article, locations, impacts, times):
    aid = article.get("article_external_id") or article.get("id")
    event_uri = f"res:event_{aid}"
    event_title = article.get("title_en") or article.get("title") or f"Event #{aid}"

    lines = []
    # 1. FloodEvent Triples
    lines.append(f"{event_uri} a flood:FloodEvent ;")
    lines.append(f'    rdfs:label "Event #{aid}: {escape_turtle(event_title)}" ;')
    lines.append(f'    flood:articleId "{aid}"^^xsd:integer ;')
    if article.get("title"):
        lines.append(f'    flood:title "{escape_turtle(article["title"])}"^^xsd:string ;')
    if article.get("title_en"):
        lines.append(f'    flood:titleEn "{escape_turtle(article["title_en"])}"^^xsd:string ;')
    if article.get("title_th"):
        lines.append(f'    flood:titleTh "{escape_turtle(article["title_th"])}"^^xsd:string ;')
    if article.get("publish_date"):
        lines.append(f'    flood:publishDate "{escape_turtle(article["publish_date"])}"^^xsd:string ;')
    if article.get("source"):
        lines.append(f'    flood:source "{escape_turtle(article["source"])}"^^xsd:string ;')
    if article.get("content_summary_en") or article.get("content_en"):
        summary = article.get("content_summary_en") or str(article.get("content_en", ""))[:350]
        lines.append(f'    flood:contentSummary "{escape_turtle(summary)}"^^xsd:string ;')
    if article.get("url"):
        lines.append(f'    flood:url "{escape_turtle(article["url"])}"^^xsd:anyURI ;')
    lines.append('    flood:status "PUBLISHED" .')

    local_name_map = {}
    for loc in locations:
        clean_nid = sanitize_node_id(loc.get("node_id") or loc.get("text_en") or loc.get("text_th") or f"loc_{loc.get('id', '')}")
        if clean_nid.startswith("loc_"):
            clean_nid = clean_nid[4:]
        if loc.get("text_en"):
            local_name_map[loc["text_en"].strip().lower()] = clean_nid
            base_en = re.sub(r"\s+(?:Province|District|Subdistrict|Village)$", "", loc["text_en"], flags=re.IGNORECASE).strip().lower()
            if base_en:
                local_name_map[base_en] = clean_nid
        if loc.get("text_th"):
            local_name_map[loc["text_th"].strip().lower()] = clean_nid

    # 2. Locations & Hierarchical Containment Links
    for loc in locations:
        clean_nid = sanitize_node_id(loc.get("node_id") or loc.get("text_en") or loc.get("text_th") or f"loc_{loc.get('id', '')}")
        if clean_nid.startswith("loc_"):
            clean_nid = clean_nid[4:]
        loc_uri = f"res:loc_{clean_nid}"
        loc_label = loc.get("text_en") or loc.get("text_th") or clean_nid
        owl_class = get_location_owl_class(loc.get("admin_level"))

        lines.append(f"{loc_uri} a {owl_class} ;")
        lines.append(f'    flood:nodeId "{escape_turtle(clean_nid)}"^^xsd:string ;')
        lines.append(f'    rdfs:label "{escape_turtle(loc_label)}" ;')
        if loc.get("text_en"):
            lines.append(f'    flood:nameEn "{escape_turtle(loc["text_en"])}"^^xsd:string ;')
        if loc.get("text_th"):
            lines.append(f'    flood:nameTh "{escape_turtle(loc["text_th"])}"^^xsd:string ;')
        if loc.get("admin_level"):
            lines.append(f'    flood:adminLevel "{int(loc["admin_level"])}"^^xsd:integer ;')
        if loc.get("category"):
            lines.append(f'    flood:category "{escape_turtle(loc["category"])}"^^xsd:string ;')
        if loc.get("lat") is not None and loc.get("lng") is not None:
            lines.append(f'    geo:lat "{float(loc["lat"])}"^^xsd:double ;')
            lines.append(f'    geo:long "{float(loc["lng"])}"^^xsd:double ;')
        if loc.get("formatted_address"):
            lines.append(f'    flood:formattedAddress "{escape_turtle(loc["formatted_address"])}"^^xsd:string ;')
        if loc.get("geocode_confidence") is not None:
            lines.append(f'    flood:geocodeConfidence "{float(loc["geocode_confidence"])}"^^xsd:double ;')
        if loc.get("geocode_level"):
            lines.append(f'    flood:geocodeLevel "{escape_turtle(loc["geocode_level"])}"^^xsd:string ;')
        lines.append('    flood:status "ACTIVE" .')

        # Parent Links
        parent_path = loc.get("parent_path") or []
        if isinstance(parent_path, str) and parent_path.strip():
            try:
                parent_path = json.loads(parent_path)
            except Exception:
                parent_path = []

        if isinstance(parent_path, list) and parent_path:
            for p_idx, p_name in enumerate(parent_path):
                p_str = str(p_name).strip()
                if not p_str:
                    continue
                base_p = re.sub(r"\s+(?:Province|District|Subdistrict|Village)$", "", p_str, flags=re.IGNORECASE).strip().lower()
                res_p_nid = local_name_map.get(p_str.lower()) or local_name_map.get(base_p) or sanitize_node_id(p_str)
                parent_uri = f"res:loc_{res_p_nid}"
                if parent_uri != loc_uri:
                    lines.append(f"{loc_uri} flood:hasParentLocation {parent_uri} .")
                    lines.append(f"{parent_uri} flood:hasSubLocation {loc_uri} .")
                    if p_idx == 0 or re.search(r"province$", p_str, re.I):
                        lines.append(f"{parent_uri} a flood:Province ;")
                        lines.append(f'    rdfs:label "{escape_turtle(p_str)}" ;')
                        lines.append(f'    flood:nameEn "{escape_turtle(p_str)}"^^xsd:string ;')
                        lines.append('    flood:adminLevel "1"^^xsd:integer .')

        # Semantic Role Linking
        if loc.get("semantic_role") == "EVACUATION":
            lines.append(f"{event_uri} flood:hasLocation_Evacuation {loc_uri} .")
            lines.append(f"{loc_uri} flood:isEvacuationLocationOf {event_uri} .")
        elif loc.get("semantic_role") == "FLOOD":
            lines.append(f"{event_uri} flood:hasLocation_Flood {loc_uri} .")
            lines.append(f"{loc_uri} flood:isFloodLocationOf {event_uri} .")
        else:
            lines.append(f"{event_uri} flood:hasLocation_General {loc_uri} .")
            lines.append(f"{loc_uri} flood:isGeneralLocationOf {event_uri} .")

    # 3. Impact Entities (Bidirectional)
    for i, imp in enumerate(impacts):
        imp_uri = f"res:impact_{aid}_{i + 1}"
        imp_type = imp.get("impact_type") or "GeneralImpact"
        if imp_type not in ["HumanImpact", "StructuralImpact", "HydrologicalMetric", "EconomicImpact"]:
            imp_type = "ImpactEntity"
        raw_expr = imp.get("raw_expression") or f"{imp.get('quantity_value', '')} {imp.get('unit', '')}".strip()
        imp_label = f"{imp.get('impact_type', 'Impact')}: {raw_expr}"

        props = [
            f"a flood:{imp_type}",
            f'rdfs:label "{escape_turtle(imp_label)}"',
            f'flood:rawImpactExpression "{escape_turtle(raw_expr)}"^^xsd:string',
            f'flood:impactType "{escape_turtle(imp.get("impact_type", "GeneralImpact"))}"^^xsd:string'
        ]
        if imp.get("quantity_value") is not None:
            try:
                props.append(f'flood:quantityValue "{float(imp["quantity_value"])}"^^xsd:decimal')
            except (ValueError, TypeError):
                pass
        if imp.get("unit"):
            props.append(f'flood:unit "{escape_turtle(imp["unit"])}"^^xsd:string')

        lines.append(f"{imp_uri} " + " ;\n    ".join(props) + " .")
        lines.append(f"{imp_uri} flood:isImpactOf {event_uri} .")
        lines.append(f"{event_uri} flood:hasImpact {imp_uri} .")

    # 4. Time Entities (Bidirectional)
    for t_idx, tm in enumerate(times):
        time_uri = f"res:time_{aid}_{t_idx + 1}"
        time_expr = tm.get("time_expression") or tm.get("raw_expression") or ""
        cal_system = tm.get("calendar_system") or "CommonEra"

        props = [
            "a flood:TimeEntity",
            f'rdfs:label "Time: {escape_turtle(time_expr)}"',
            f'flood:timeExpression "{escape_turtle(time_expr)}"^^xsd:string',
            f'flood:calendarSystem "{escape_turtle(cal_system)}"^^xsd:string'
        ]
        if tm.get("normalized_date"):
            props.append(f'flood:normalizedDate "{escape_turtle(tm["normalized_date"])}"^^xsd:date')

        lines.append(f"{time_uri} " + " ;\n    ".join(props) + " .")
        lines.append(f"{time_uri} flood:isDateOfFlood {event_uri} .")
        lines.append(f"{event_uri} flood:occursOnDate {time_uri} .")

    return lines


def main():
    print("=" * 80)
    print("🚀 MASTER PIPELINE: RESET & SYNC 695 ARTICLES WITH QUALITY GATE")
    print("=" * 80)

    # 1. Load Geocoded Dataset
    print(f"\n[Step 1] Loading 695 articles dataset from {GEO_DATASET_FILE.name}...")
    with open(GEO_DATASET_FILE, "r", encoding="utf-8") as f:
        articles_raw = json.load(f)
    print(f"✓ Loaded {len(articles_raw)} articles.")

    # 2. Reset MySQL Tables
    print("\n[Step 2] Resetting and seeding MySQL database...")
    conn = get_db()
    with conn.cursor() as cur:
        try:
            cur.execute(
                "ALTER TABLE articles MODIFY COLUMN status "
                "ENUM('SCRAPED', 'PROCESSING', 'VALIDATED', 'PUBLISHED_TO_KG', 'REJECTED', 'INCOMPLETE_ENTITIES') "
                "NOT NULL DEFAULT 'SCRAPED';"
            )
        except Exception as e:
            print(f"Note on ALTER status ENUM: {e}")

        cur.execute("SET FOREIGN_KEY_CHECKS = 0;")
        cur.execute("TRUNCATE TABLE article_locations;")
        cur.execute("TRUNCATE TABLE article_impacts;")
        cur.execute("TRUNCATE TABLE article_times;")
        cur.execute("TRUNCATE TABLE sync_logs;")
        cur.execute("TRUNCATE TABLE articles;")
        cur.execute("SET FOREIGN_KEY_CHECKS = 1;")

    # 3. Process Articles & Seed to MySQL
    print("\n[Step 3] Extracting entities, evaluating semantic roles & seeding to MySQL...")
    t0 = time.time()
    
    total_locations_inserted = 0
    total_impacts_inserted = 0
    total_times_inserted = 0

    with conn.cursor() as cur:
        for idx, art in enumerate(articles_raw):
            aid = art.get("id") or (idx + 1)
            title_th = art.get("title_th") or art.get("title") or ""
            title_en = art.get("title_en") or art.get("title") or ""
            content_th = art.get("content_th") or art.get("content") or ""
            content_en = art.get("content_en") or art.get("description_en") or ""
            summary_en = art.get("description_en") or (content_en[:350] if content_en else title_en)
            pub_date = art.get("date") or art.get("publish_date")
            url = art.get("url")
            source = art.get("source") or "News"
            is_foreign = bool(art.get("is_foreign")) or is_foreign_article(f"{title_th} {content_th}")

            # Insert Article
            cur.execute(
                """INSERT INTO articles 
                   (id, article_external_id, title, title_th, title_en, url, source, publish_date,
                    content_raw, content_th, content_en, content_summary_en, status, is_foreign)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'SCRAPED', %s)""",
                (aid, aid, title_en, title_th, title_en, url, source, pub_date, content_th, content_th, content_en, summary_en, int(is_foreign))
            )

            # Process Impacts
            thai_text = f"{title_th} {content_th}".strip()
            english_text = f"{title_en} {content_en}".strip()
            qty_ents = extract_quantities_bilingual(english_text, thai_text)
            impacts = clean_impact_entities(qty_ents)

            for imp in impacts:
                val = imp.get("quantity_value")
                try:
                    val_float = float(val) if val is not None else None
                except (ValueError, TypeError):
                    val_float = None

                cur.execute(
                    """INSERT INTO article_impacts 
                       (article_id, impact_type, raw_expression, quantity_value, unit, validation_status)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (
                        aid,
                        imp.get("impact_type", "GeneralImpact"),
                        imp.get("raw_expression", "")[:255],
                        val_float,
                        imp.get("unit", "")[:50],
                        imp.get("validation_status", "APPROVED")
                    )
                )
                total_impacts_inserted += 1

            # Process Times
            time_ents_raw = extract_by_regex(english_text, TIME_PATTERNS, "TIME") if english_text else []
            time_ents_enriched = enrich_be_years(time_ents_raw)
            norm_times = normalize_temporal_entities(time_ents_enriched, anchor_date=pub_date)
            if not norm_times and pub_date:
                norm_times = [{
                    "word": pub_date,
                    "display_date": pub_date,
                    "normalized_date": pub_date,
                    "calendar_system": "CommonEra",
                    "is_inferred_year": False
                }]

            for tm in norm_times:
                time_expr = tm.get("display_date") or tm.get("time_expression") or tm.get("word") or ""
                norm_date = tm.get("normalized_date")
                cur.execute(
                    """INSERT INTO article_times (article_id, time_expression, normalized_date, calendar_system)
                       VALUES (%s, %s, %s, %s)""",
                    (aid, time_expr[:255], norm_date, tm.get("calendar_system", "CommonEra"))
                )
                total_times_inserted += 1

            # Process Locations & Roles
            sentences_th = tokenize_sentences(thai_text) if thai_text else []
            sentences_en = [english_text] if english_text else []
            locs = art.get("location_fused_nodes", [])

            for loc in locs:
                role = _detect_sentence_semantic_role(loc, sentences_th, sentences_en)
                loc["semantic_role"] = role
                valid_coord, reason = is_valid_coordinate(loc, aid)
                val_status = "PENDING" if valid_coord else "REJECTED"
                rej_reason = None if valid_coord else reason

                cur.execute(
                    """INSERT INTO article_locations
                       (article_id, node_id, text_th, text_en, admin_level, category,
                        lat, lng, formatted_address, geocode_level, geocode_source, geocode_confidence,
                        semantic_role, parent_path, validation_status, rejection_reason)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        aid,
                        loc.get("node_id"),
                        (loc.get("text_th") or loc.get("text_en", ""))[:255],
                        (loc.get("text_en") or loc.get("text_th", ""))[:255],
                        loc.get("admin_level", 6),
                        loc.get("category", "GENERAL_LOCATION")[:100],
                        loc.get("lat"),
                        loc.get("lng"),
                        loc.get("formatted_address"),
                        loc.get("geocode_level"),
                        loc.get("geocode_source"),
                        loc.get("geocode_confidence"),
                        role,
                        json.dumps(loc.get("parent_path", [])),
                        val_status,
                        rej_reason
                    )
                )
                total_locations_inserted += 1

            if (idx + 1) % 100 == 0 or (idx + 1) == len(articles_raw):
                print(f"  Processed [{idx+1}/{len(articles_raw)}] articles...")

    t_proc = time.time() - t0
    print(f"✓ MySQL Seeding complete in {t_proc:.2f}s ({t_proc/60:.2f}m)!")
    print(f"  • Inserted Locations: {total_locations_inserted}")
    print(f"  • Inserted Impacts  : {total_impacts_inserted}")
    print(f"  • Inserted Times    : {total_times_inserted}")

    # 4. Evaluate Completeness Quality Gate & Build RDF Triples
    print("\n[Step 4] Evaluating Completeness Quality Gate on all articles...")
    passed_articles = []
    held_articles = []
    all_turtle_triples = [
        "@prefix flood: <http://example.org/ontology/flood#> .",
        "@prefix res: <http://example.org/resource/> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix geo: <http://www.w3.org/2003/01/geo/wgs84_pos#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        ""
    ]

    with conn.cursor() as cur:
        cur.execute("SELECT * FROM articles ORDER BY id ASC")
        db_articles = cur.fetchall()

        for art in db_articles:
            aid = art["id"]
            cur.execute(
                """SELECT * FROM article_locations 
                   WHERE article_id = %s 
                     AND validation_status != 'REJECTED' 
                     AND lat IS NOT NULL AND lng IS NOT NULL""",
                (aid,)
            )
            valid_locs = cur.fetchall()

            cur.execute(
                "SELECT * FROM article_impacts WHERE article_id = %s AND validation_status != 'REJECTED'",
                (aid,)
            )
            valid_impacts = cur.fetchall()

            cur.execute("SELECT * FROM article_times WHERE article_id = %s", (aid,))
            times = cur.fetchall()

            has_loc = len(valid_locs) >= 1
            has_time = len(times) >= 1 or bool(art.get("publish_date"))
            has_impact = len(valid_impacts) >= 1

            if has_loc and has_time and has_impact:
                # PASSED -> PUBLISHED_TO_KG
                cur.execute("UPDATE articles SET status = 'PUBLISHED_TO_KG' WHERE id = %s", (aid,))
                cur.execute(
                    """UPDATE article_locations SET validation_status = 'APPROVED'
                       WHERE article_id = %s AND validation_status = 'PENDING' AND lat IS NOT NULL AND lng IS NOT NULL""",
                    (aid,)
                )
                article_lines = build_article_turtle(art, valid_locs, valid_impacts, times)
                all_turtle_triples.extend(article_lines)
                all_turtle_triples.append("")
                passed_articles.append({
                    "id": aid,
                    "title": art["title_en"][:50],
                    "locs": len(valid_locs),
                    "impacts": len(valid_impacts),
                    "times": len(times)
                })
            else:
                # HELD BACK -> INCOMPLETE_ENTITIES
                cur.execute("UPDATE articles SET status = 'INCOMPLETE_ENTITIES' WHERE id = %s", (aid,))
                missing = []
                if not has_loc:
                    missing.append("LOC")
                if not has_time:
                    missing.append("TIME")
                if not has_impact:
                    missing.append("IMPACT")
                held_articles.append({
                    "id": aid,
                    "title": art["title_en"][:50],
                    "missing": missing,
                    "locs": len(valid_locs),
                    "impacts": len(valid_impacts),
                    "times": len(times)
                })

    print(f"\nQuality Gate Evaluation Results:")
    print(f"  • PASSED (LOC + TIME + IMPACT): {len(passed_articles)} articles -> PUBLISHED_TO_KG")
    print(f"  • HELD BACK (Incomplete Core) : {len(held_articles)} articles -> INCOMPLETE_ENTITIES")

    # 5. Write TTL and Upload to GraphDB
    print("\n[Step 5] Resetting GraphDB and uploading validated triples...")
    full_turtle_text = "\n".join(all_turtle_triples)
    out_ttl_path = PROJECT_ROOT / "data/processed/rdf/published_graph_695.ttl"
    out_ttl_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_ttl_path, "w", encoding="utf-8") as f:
        f.write(full_turtle_text)
    print(f"✓ Saved {len(all_turtle_triples)} lines to {out_ttl_path.name} ({out_ttl_path.stat().st_size/(1024*1024):.2f} MB)")

    # Reset GraphDB
    reset_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}/statements"
    req_clear = urllib.request.Request(
        reset_url,
        data=b"CLEAR ALL",
        headers={"Content-Type": "application/sparql-update"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req_clear) as resp:
            print(f"✓ GraphDB repository '{GRAPHDB_REPO}' cleared via CLEAR ALL (Status: {resp.status}).")
    except Exception as e:
        print(f"Warning clearing GraphDB statements: {e}")

    # Bulk Upload Triples
    req_post = urllib.request.Request(
        reset_url,
        data=full_turtle_text.encode("utf-8"),
        headers={"Content-Type": "text/turtle"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req_post) as resp:
            print(f"✓ GraphDB upload successful (Status: {resp.status}).")
    except Exception as e:
        print(f"❌ Failed to upload triples to GraphDB: {e}")

    # 6. Final Verification Audit
    print("\n" + "=" * 80)
    print("FINAL AUDIT REPORT (FULL 695 ARTICLES PIPELINE):")
    print("=" * 80)
    
    # GraphDB Active Triples
    try:
        size_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}/size"
        with urllib.request.urlopen(urllib.request.Request(size_url)) as resp:
            gdb_size = int(resp.read().decode().strip())
            print(f"GraphDB Active Statements Count: {gdb_size:,}")
    except Exception as e:
        print(f"GraphDB Size check failed: {e}")

    # MySQL Breakdown
    with conn.cursor() as cur:
        cur.execute("SELECT status, COUNT(*) AS cnt FROM articles GROUP BY status")
        status_rows = cur.fetchall()
        print("\nMySQL Articles Status Breakdown:")
        for r in status_rows:
            pct = (r['cnt'] / len(articles_raw)) * 100
            print(f"  • {r['status']:<22}: {r['cnt']:>4} articles ({pct:.1f}%)")

        cur.execute("SELECT COUNT(*) AS cnt FROM article_locations WHERE validation_status = 'APPROVED'")
        approved_locs = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM article_locations WHERE validation_status = 'REJECTED'")
        rejected_locs = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM article_impacts WHERE validation_status = 'APPROVED'")
        approved_impacts = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM article_times")
        total_times = cur.fetchone()["cnt"]

        print(f"\nEntities Summary in Database:")
        print(f"  • Approved Locations (In Thailand Bounds) : {approved_locs:,}")
        print(f"  • Rejected Locations (OOB / Unresolved)    : {rejected_locs:,}")
        print(f"  • Valid Impacts (Casualty / Damage / Hydro): {approved_impacts:,}")
        print(f"  • Temporal Expressions (Common Era ISO)    : {total_times:,}")

    conn.close()
    print("\n" + "=" * 80)
    print("🎉 FULL 695 ARTICLES PIPELINE COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    main()
