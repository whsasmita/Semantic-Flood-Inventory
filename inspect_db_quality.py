import pymysql
from pymysql.cursors import DictCursor

conn = pymysql.connect(
    host='localhost',
    port=3306,
    user='root',
    password='',
    database='semantic_flood_db',
    charset='utf8mb4',
    cursorclass=DictCursor
)
cur = conn.cursor()
cur.execute("SELECT id, status, title_en FROM articles WHERE status = 'INCOMPLETE_ENTITIES' ORDER BY id")
incompletes = cur.fetchall()
print(f"Total INCOMPLETE_ENTITIES: {len(incompletes)}")
for row in incompletes:
    aid = row['id']
    cur.execute("SELECT COUNT(*) as c FROM article_locations WHERE article_id = %s", (aid,))
    loc_c = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM article_locations WHERE article_id = %s AND validation_status != 'REJECTED' AND lat IS NOT NULL", (aid,))
    valid_loc_c = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM article_impacts WHERE article_id = %s", (aid,))
    imp_c = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM article_impacts WHERE article_id = %s AND validation_status != 'REJECTED'", (aid,))
    valid_imp_c = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) as c FROM article_times WHERE article_id = %s", (aid,))
    time_c = cur.fetchone()['c']
    cur.execute("SELECT publish_date FROM articles WHERE id = %s", (aid,))
    pdate = cur.fetchone()['publish_date']
    print(f"Art #{aid:2d} | LOC: {loc_c} (valid {valid_loc_c}) | IMPACT: {imp_c} (valid {valid_imp_c}) | TIME: {time_c} (pub_date: {pdate}) | Title: {row['title_en'][:50]}")

cur.execute("SELECT COUNT(*) as c FROM article_locations WHERE validation_status = 'REJECTED'")
rejected_locs = cur.fetchone()['c']
print(f"\nTotal REJECTED locations in database: {rejected_locs}")

cur.execute("SELECT id, article_id, name_en, name_th, lat, lng, rejection_reason FROM article_locations WHERE validation_status = 'REJECTED'")
for r in cur.fetchall():
    print(f"  Rejected Loc ID {r['id']} (Art #{r['article_id']}): {r['name_en']} ({r['name_th']}) - {r['rejection_reason']}")

conn.close()
