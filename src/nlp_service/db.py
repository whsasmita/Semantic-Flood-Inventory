"""
Database helper for SFi Python NLP Microservice
Connects to MySQL `semantic_flood_db` using PyMySQL
"""

import os
import json
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "semantic_flood_db")


def get_db_connection():
    """Create and return a MySQL database connection."""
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


def fetch_article_by_id(article_id: int):
    """Fetch article record by ID."""
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM articles WHERE id = %s", (article_id,))
            return cursor.fetchone()


def fetch_scraped_articles(limit: int = 50):
    """Fetch articles that are in SCRAPED status."""
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM articles WHERE status = 'SCRAPED' ORDER BY id ASC LIMIT %s",
                (limit,)
            )
            return cursor.fetchall()


def update_article_translation(
    article_id: int,
    title_en: str,
    content_en: str,
    content_summary_en: str = None,
    status: str = "PROCESSING",
    title_th: str = None,
    content_th: str = None,
    is_foreign: bool = None
):
    """Update cleaned Thai text, translated English text, and status in articles table."""
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            fields = [
                "title_en = %s",
                "content_en = %s",
                "content_summary_en = %s",
                "status = %s"
            ]
            params = [title_en, content_en, content_summary_en, status]

            if title_th is not None:
                fields.append("title_th = %s")
                params.append(title_th)
            if content_th is not None:
                fields.append("content_th = %s")
                params.append(content_th)
            if is_foreign is not None:
                fields.append("is_foreign = %s")
                params.append(1 if is_foreign else 0)

            params.append(article_id)
            cursor.execute(
                f"UPDATE articles SET {', '.join(fields)} WHERE id = %s",
                tuple(params)
            )


def update_article_status(article_id: int, status: str):
    """Update article status."""
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("UPDATE articles SET status = %s WHERE id = %s", (status, article_id))


def save_extracted_entities(article_id: int, locations: list, impacts: list, times: list, track_stats: dict = None):
    """
    Save extracted locations, impacts, and times into MySQL tables with cascade replacement for the article.
    """
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            # Delete previous unverified extractions for this article
            cursor.execute("DELETE FROM article_locations WHERE article_id = %s", (article_id,))
            cursor.execute("DELETE FROM article_impacts WHERE article_id = %s", (article_id,))
            cursor.execute("DELETE FROM article_times WHERE article_id = %s", (article_id,))

            # Insert Locations
            for loc in locations:
                cursor.execute(
                    """INSERT INTO article_locations 
                       (article_id, node_id, text_th, text_en, admin_level, category, lat, lng, 
                        formatted_address, geocode_level, geocode_source, geocode_confidence, 
                        semantic_role, parent_path, validation_status, rejection_reason)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        article_id,
                        loc.get("node_id", f"node_{article_id}_{loc.get('text_th', 'loc')}"),
                        loc.get("text_th"),
                        loc.get("text_en"),
                        loc.get("admin_level", 6),
                        loc.get("category", "GENERAL_LOCATION"),
                        loc.get("lat"),
                        loc.get("lng"),
                        loc.get("formatted_address"),
                        loc.get("geocode_level", "INTERPOLATED"),
                        loc.get("geocode_source", "OSM_NOMINATIM"),
                        loc.get("geocode_confidence", 0.85),
                        loc.get("semantic_role", "FLOOD"),
                        json.dumps(loc.get("parent_path", [])),
                        loc.get("validation_status", "PENDING"),
                        loc.get("rejection_reason")
                    )
                )

            # Insert Impacts
            for imp in impacts:
                cursor.execute(
                    """INSERT INTO article_impacts
                       (article_id, impact_type, raw_expression, quantity_value, unit, validation_status)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (
                        article_id,
                        imp.get("impact_type", "GeneralImpact"),
                        imp.get("raw_expression", ""),
                        imp.get("quantity_value"),
                        imp.get("unit"),
                        "APPROVED"
                    )
                )

            # Insert Times
            for t in times:
                cursor.execute(
                    """INSERT INTO article_times (article_id, time_expression, normalized_date, calendar_system)
                       VALUES (%s, %s, %s, %s)""",
                    (
                        article_id,
                        t.get("time_expression", ""),
                        t.get("normalized_date"),
                        t.get("calendar_system", "CommonEra")
                    )
                )

            # Update article track_stats & mark status as VALIDATED
            track_json = json.dumps(track_stats) if track_stats else None
            cursor.execute(
                "UPDATE articles SET track_stats = %s, status = 'VALIDATED' WHERE id = %s",
                (track_json, article_id)
            )
