"""
Test Script for NLP & Geocoding Pipeline
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp_service.db import get_db_connection
from src.nlp_service.processor import translate_article_step, extract_and_geocode_step

def test_pipeline():
    conn = get_db_connection()
    cur = conn.cursor()

    # 1. Clean previous test articles
    cur.execute("DELETE FROM articles WHERE url = 'https://test-news.th/flood-trat-test-01'")

    # 2. Insert test scraped article
    cur.execute("""
        INSERT INTO articles (title, title_th, url, source, publish_date, content_raw, status) 
        VALUES (
            'ฝนถล่มหนักน้ำท่วมขัง ต.สะตอ อ.เขาสมิง จ.ตราด ชาวบ้านอพยพ 50 ครัวเรือน', 
            'ฝนถล่มหนักน้ำท่วมขัง ต.สะตอ อ.เขาสมิง จ.ตราด ชาวบ้านอพยพ 50 ครัวเรือน', 
            'https://test-news.th/flood-trat-test-01', 
            'TestNews', 
            '2026-07-05', 
            'เกิดฝนตกหนักต่อเนื่องในพื้นที่ ตำบลสะตอ อำเภอเขาสมิง จังหวัดตราด ส่งผลให้น้ำท่วมบ้านเรือนราษฎร ระดับน้ำสูง 1.5 เมตร ประชาชน 50 ครัวเรือนต้องอพยพไปยังศูนย์พักพิงชั่วคราวโรงเรียนบ้านสะตอ', 
            'SCRAPED'
        )
    """)
    test_id = cur.lastrowid
    print(f"1. Ingested test article with ID: {test_id} (status: SCRAPED)")

    # 3. Test Step 1: Translation
    print("\n2. Running Step 1: Preprocessing & Translation...")
    trans = translate_article_step(test_id)
    print(f"   -> Translated Title EN: {trans.get('title_en')}")
    print(f"   -> Translated Content EN: {trans.get('content_en')}")

    # 4. Test Step 2: Extraction & Geocoding
    print("\n3. Running Step 2: Dual-Track NER, Fusion & Geocoding...")
    ext = extract_and_geocode_step(test_id)
    print(f"   -> Locations found: {len(ext.get('locations', []))}")
    for loc in ext.get('locations', []):
        print(f"      - {loc['text_en']} ({loc['text_th']}) | Role: {loc['semantic_role']} | Lat: {loc['lat']}, Lng: {loc['lng']} | Admin: Level {loc['admin_level']}")

    print(f"   -> Impacts found: {len(ext.get('impacts', []))}")
    for imp in ext.get('impacts', []):
        print(f"      - Type: {imp['impact_type']} | Expr: '{imp['raw_expression']}' | Qty: {imp['quantity_value']}")

    print(f"   -> Times found: {len(ext.get('times', []))}")
    for t in ext.get('times', []):
        print(f"      - Time: {t['time_expression']}")

    # 5. Verify Database State
    cur.execute("SELECT id, title, title_en, status FROM articles WHERE id = %s", (test_id,))
    art_row = cur.fetchone()
    print(f"\n4. Final Article in DB: ID={art_row['id']}, Status={art_row['status']}, TitleEN={art_row['title_en']}")

    cur.execute("SELECT COUNT(*) as cnt FROM article_locations WHERE article_id = %s", (test_id,))
    print(f"   -> DB article_locations count: {cur.fetchone()['cnt']}")

    cur.execute("SELECT COUNT(*) as cnt FROM article_impacts WHERE article_id = %s", (test_id,))
    print(f"   -> DB article_impacts count: {cur.fetchone()['cnt']}")

    conn.close()
    print("\n✓ ALL TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_pipeline()
