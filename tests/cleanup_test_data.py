import sys
sys.path.insert(0, '.')
from src.nlp_service.db import get_db_connection

conn = get_db_connection()
cur = conn.cursor()
cur.execute("DELETE FROM articles WHERE url LIKE '%test%' OR title LIKE '%test%'")
print(f"Cleaned {cur.rowcount} test records.")
conn.close()
