"""
Full Master Pipeline for 695 Articles (Compact & High-Precision v2.0)
Enforces Completeness Quality Gate:
- Triplet Core: valid LOC (in Thailand bounds) + TIME + quantitative IMPACT
- Tightened proximity + advisory/watch-list/hierarchical semantic role disambiguation (FLOOD, EVACUATION, GENERAL)
- Lean, zero-redundancy RDF Knowledge Graph generation

Safety Mode (Default):
  python pipeline_master_reset_and_sync_695.py
    -> Evaluates all 695 articles and writes compact RDF output to data/processed/rdf/published_graph_695_compact.ttl
       WITHOUT modifying live MySQL or live GraphDB!

Optional Live Sync Flags (run ONLY after manual verification):
  python pipeline_master_reset_and_sync_695.py --apply-mysql --apply-graphdb
"""

import os
import sys
import json
import time
import argparse
import urllib.request
from pathlib import Path
from collections import Counter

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
    tokenize_sentences,
)
from src.nlp.ner.thai_gazetteer import is_foreign_article
from src.ontology.build_rdf_graph import (
    is_valid_coordinate,
    classify_article_location_roles,
    deduplicate_impacts_for_kg,
    deduplicate_times_for_kg,
    build_rdf_graph_for_articles,
)

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "semantic_flood_db")

GRAPHDB_URL = os.getenv("GRAPHDB_BASE_URL", "http://localhost:7200")
GRAPHDB_REPO = os.getenv("GRAPHDB_REPOSITORY", "flood-events-db")

DEFAULT_GEO_FILE = PROJECT_ROOT / "data/processed/geocoder/geo_dataset_hierarchical_v2.json"
FALLBACK_GEO_FILE = PROJECT_ROOT / "data/processed/geocoder/geo_dataset_hierarchical.json"
ONTOLOGY_FILE = PROJECT_ROOT / "ontology/thai_flood_ontology.ttl"


def get_db():
    import pymysql
    from pymysql.cursors import DictCursor
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
    )


def main():
    parser = argparse.ArgumentParser(description="SFi 695-Article Compact Pipeline & Quality Gate")
    parser.add_argument("--input", type=str, default="", help="Path to geocoded JSON dataset")
    parser.add_argument(
        "--output-ttl",
        type=str,
        default=str(PROJECT_ROOT / "data/processed/rdf/published_graph_695_compact.ttl"),
        help="Output path for generated Turtle RDF file",
    )
    parser.add_argument("--apply-mysql", action="store_true", help="Reset and seed MySQL database")
    parser.add_argument("--apply-graphdb", action="store_true", help="Clear and upload TBox + ABox to GraphDB")
    args = parser.parse_args()

    geo_path = Path(args.input) if args.input else (DEFAULT_GEO_FILE if DEFAULT_GEO_FILE.exists() else FALLBACK_GEO_FILE)

    print("=" * 80)
    print("SFi MASTER PIPELINE v2.0 (COMPACT KG & HIGH-PRECISION ROLE DISAMBIGUATION)")
    print(f"Mode: MySQL={'APPLY' if args.apply_mysql else 'DRY-RUN (SAFE)'} | GraphDB={'APPLY' if args.apply_graphdb else 'DRY-RUN (SAFE)'}")
    print("=" * 80)

    print(f"\n[Step 1] Loading 695 articles dataset from {geo_path}...")
    with open(geo_path, "r", encoding="utf-8") as f:
        articles_raw = json.load(f)
    print(f"Loaded {len(articles_raw)} articles.")

    t0 = time.time()
    processed_articles = []
    role_counts_all = Counter()
    role_counts_published = Counter()
    val_status_counts = Counter()
    passed_ids = []
    held_ids = []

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
        thai_text = f"{title_th} {content_th}".strip()
        english_text = f"{title_en} {content_en}".strip()
        is_foreign = bool(art.get("is_foreign")) or is_foreign_article(thai_text)

        # Extract & Clean Impacts
        qty_ents = art.get("ner_entities", {}).get("QUANTITY")
        if qty_ents is None:
            qty_ents = extract_quantities_bilingual(english_text, thai_text)
        impacts = deduplicate_impacts_for_kg(clean_impact_entities(qty_ents))

        # Extract & Normalize Times
        time_ents_raw = art.get("ner_entities", {}).get("TIME")
        if time_ents_raw is None:
            time_ents_raw = extract_by_regex(english_text, TIME_PATTERNS, "TIME") if english_text else []
            time_ents_raw = enrich_be_years(time_ents_raw)
        norm_times = normalize_temporal_entities(time_ents_raw, anchor_date=pub_date)
        if not norm_times and pub_date:
            norm_times = [{
                "word": pub_date,
                "display_date": pub_date,
                "normalized_date": pub_date,
                "calendar_system": "CommonEra",
                "is_inferred_year": False,
            }]
        norm_times = deduplicate_times_for_kg(norm_times)

        # Evaluate Locations & Tightened Semantic Roles
        sentences_th = art.get("sentences") or (tokenize_sentences(thai_text) if thai_text else [])
        sentences_en = art.get("sentences_en") or ([english_text] if english_text else [])
        locs = [dict(n) for n in art.get("location_fused_nodes", [])]

        valid_locs = []
        for loc in locs:
            valid_coord, reason = is_valid_coordinate(loc, aid)
            loc["_valid_coord"] = valid_coord
            loc["_rejection_reason"] = None if valid_coord else reason
            if valid_coord:
                valid_locs.append(loc)

        is_complete = bool(valid_locs and norm_times and impacts)
        role_map = classify_article_location_roles(
            locs,
            sentences_th=sentences_th,
            sentences_en=sentences_en,
            aid=aid,
            ensure_primary_flood=is_complete,
        )

        for loc in locs:
            nid = loc.get("node_id")
            role = role_map.get(nid, "GENERAL")
            loc["semantic_role"] = role
            if loc["_valid_coord"]:
                loc["validation_status"] = "APPROVED" if is_complete else "PENDING"
                role_counts_all[role] += 1
                if is_complete:
                    role_counts_published[role] += 1
            else:
                loc["validation_status"] = "REJECTED"
            val_status_counts[loc["validation_status"]] += 1

        art_status = "PUBLISHED_TO_KG" if is_complete else "INCOMPLETE_ENTITIES"
        if is_complete:
            passed_ids.append(aid)
        else:
            held_ids.append(aid)

        processed_articles.append({
            "aid": aid,
            "title_en": title_en,
            "title_th": title_th,
            "content_th": content_th,
            "content_en": content_en,
            "summary_en": summary_en,
            "pub_date": pub_date,
            "url": url,
            "source": source,
            "is_foreign": is_foreign,
            "status": art_status,
            "locs": locs,
            "impacts": impacts,
            "times": norm_times,
        })

    print(f"\n[Step 2] Quality Gate & Role Disambiguation Summary ({time.time() - t0:.2f}s):")
    print(f"  • PUBLISHED_TO_KG     : {len(passed_ids)} articles")
    print(f"  • INCOMPLETE_ENTITIES : {len(held_ids)} articles")
    print(f"  • Location Validation : {dict(val_status_counts)}")
    print(f"  • Valid Roles (All 695): {dict(role_counts_all)}")
    print(f"  • Valid Roles (345 Pub): {dict(role_counts_published)}")

    # Step 3: Optional MySQL Sync
    if args.apply_mysql:
        print("\n[Step 3] Syncing to MySQL database...")
        conn = get_db()
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0;")
            cur.execute("TRUNCATE TABLE article_locations;")
            cur.execute("TRUNCATE TABLE article_impacts;")
            cur.execute("TRUNCATE TABLE article_times;")
            cur.execute("TRUNCATE TABLE sync_logs;")
            cur.execute("TRUNCATE TABLE articles;")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1;")

            for item in processed_articles:
                aid = item["aid"]
                cur.execute(
                    """INSERT INTO articles
                       (id, article_external_id, title, title_th, title_en, url, source, publish_date,
                        content_raw, content_th, content_en, content_summary_en, status, is_foreign)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        aid, aid, item["title_en"], item["title_th"], item["title_en"],
                        item["url"], item["source"], item["pub_date"], item["content_th"],
                        item["content_th"], item["content_en"], item["summary_en"],
                        item["status"], int(item["is_foreign"]),
                    ),
                )
                for imp in item["impacts"]:
                    val = imp.get("quantity_value")
                    val_float = float(val) if val is not None else None
                    cur.execute(
                        """INSERT INTO article_impacts
                           (article_id, impact_type, raw_expression, quantity_value, unit, validation_status)
                           VALUES (%s, %s, %s, %s, %s, %s)""",
                        (
                            aid,
                            imp.get("impact_type", "GeneralImpact"),
                            (imp.get("raw_expression") or "")[:255],
                            val_float,
                            (imp.get("unit") or "")[:50],
                            "APPROVED",
                        ),
                    )
                for tm in item["times"]:
                    time_expr = tm.get("display_date") or tm.get("time_expression") or tm.get("word") or ""
                    cur.execute(
                        """INSERT INTO article_times (article_id, time_expression, normalized_date, calendar_system)
                           VALUES (%s, %s, %s, %s)""",
                        (aid, time_expr[:255], tm.get("normalized_date"), tm.get("calendar_system", "CommonEra")),
                    )
                for loc in item["locs"]:
                    cur.execute(
                        """INSERT INTO article_locations
                           (article_id, node_id, text_th, text_en, admin_level, category,
                            lat, lng, formatted_address, geocode_level, geocode_source, geocode_confidence,
                            semantic_role, parent_path, validation_status, rejection_reason)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        (
                            aid,
                            loc.get("node_id"),
                            (loc.get("text_th") or loc.get("text_en") or "")[:255],
                            (loc.get("text_en") or loc.get("text_th") or "")[:255],
                            loc.get("admin_level", 6),
                            (loc.get("category") or "GENERAL_LOCATION")[:100],
                            loc.get("lat"),
                            loc.get("lng"),
                            loc.get("formatted_address"),
                            loc.get("geocode_level"),
                            loc.get("geocode_source"),
                            loc.get("geocode_confidence"),
                            loc.get("semantic_role", "GENERAL"),
                            json.dumps(loc.get("parent_path", [])),
                            loc.get("validation_status", "REJECTED"),
                            loc.get("_rejection_reason"),
                        ),
                    )
        conn.close()
        print("MySQL seeding completed.")

    # Step 4: Build Compact RDF Knowledge Graph
    print("\n[Step 4] Building compact RDF Knowledge Graph for published FloodEvents...")
    g, skipped_log = build_rdf_graph_for_articles(
        article_ids=passed_ids,
        input_file=str(geo_path),
        only_complete_events=True,
        log_skipped=True,
    )
    out_ttl = Path(args.output_ttl)
    out_ttl.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(out_ttl), format="turtle")
    print(f"Saved {len(g):,} explicit ABox triples to {out_ttl} ({out_ttl.stat().st_size / (1024*1024):.2f} MB)")

    # Step 5: Optional GraphDB Upload
    if args.apply_graphdb:
        print(f"\n[Step 5] Uploading TBox + Compact ABox to GraphDB ({GRAPHDB_URL}/repositories/{GRAPHDB_REPO})...")
        stmt_url = f"{GRAPHDB_URL}/repositories/{GRAPHDB_REPO}/statements"
        req_clear = urllib.request.Request(
            stmt_url,
            data=b"CLEAR ALL",
            headers={"Content-Type": "application/sparql-update"},
            method="POST",
        )
        with urllib.request.urlopen(req_clear) as resp:
            print(f"Cleared repository (status {resp.status}).")

        if ONTOLOGY_FILE.exists():
            ont_bytes = ONTOLOGY_FILE.read_bytes()
            req_ont = urllib.request.Request(stmt_url, data=ont_bytes, headers={"Content-Type": "text/turtle"}, method="POST")
            with urllib.request.urlopen(req_ont) as resp:
                print(f"Uploaded TBox ontology {ONTOLOGY_FILE.name} (status {resp.status}).")

        abox_bytes = out_ttl.read_bytes()
        req_abox = urllib.request.Request(stmt_url, data=abox_bytes, headers={"Content-Type": "text/turtle"}, method="POST")
        with urllib.request.urlopen(req_abox) as resp:
            print(f"Uploaded Compact ABox {out_ttl.name} (status {resp.status}).")

    print("\nDone!")


if __name__ == "__main__":
    main()
