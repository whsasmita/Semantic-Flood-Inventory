"""
Unit tests for the Enhanced Geospatial Geocoding Engine (src.geocoder.geocoder).
Tests toponym normalization, bilingual extraction, affix stripping,
hierarchical fallback query generation, bounding box geofencing,
and offline province centroids fallback.
"""

import unittest
from src.geocoder.geocoder import (
    clean_whitespace_and_invisible,
    extract_bilingual_components,
    strip_admin_affixes,
    expand_transliteration_variants,
    is_within_thailand_bounds,
    build_hierarchical_candidate_queries,
    resolve_offline_province_fallback,
    THAI_LAT_MIN,
    THAI_LAT_MAX,
    THAI_LNG_MIN,
    THAI_LNG_MAX,
)


class TestGeocoderSpatialNormalization(unittest.TestCase):

    def test_clean_whitespace_and_invisible(self):
        # Zero-width spaces, non-breaking space, excessive whitespace
        raw = "Chiang\u200b Mai\xa0  City \ufeff"
        cleaned = clean_whitespace_and_invisible(raw)
        self.assertEqual(cleaned, "Chiang Mai City")

    def test_extract_bilingual_components(self):
        # Format 1: English (Thai)
        en1, th1 = extract_bilingual_components("Chiang Mai (เชียงใหม่)")
        self.assertEqual(en1, "Chiang Mai")
        self.assertEqual(th1, "เชียงใหม่")

        # Format 2: Thai (English)
        en2, th2 = extract_bilingual_components("เชียงใหม่ (Chiang Mai)")
        self.assertEqual(en2, "Chiang Mai")
        self.assertEqual(th2, "เชียงใหม่")

        # Format 3: Slash separated
        en3, th3 = extract_bilingual_components("แม่สาย / Mae Sai")
        self.assertEqual(en3, "Mae Sai")
        self.assertEqual(th3, "แม่สาย")

        # Format 4: Pure English
        en4, th4 = extract_bilingual_components("Bangkok")
        self.assertEqual(en4, "Bangkok")
        self.assertEqual(th4, "")

        # Format 5: Pure Thai
        en5, th5 = extract_bilingual_components("อุบลราชธานี")
        self.assertEqual(en5, "")
        self.assertEqual(th5, "อุบลราชธานี")

    def test_strip_admin_affixes(self):
        # English prefixes and suffixes
        self.assertEqual(strip_admin_affixes("Amphoe Mae Sai"), "Mae Sai")
        self.assertEqual(strip_admin_affixes("Chiang Rai Province"), "Chiang Rai")
        self.assertEqual(strip_admin_affixes("Tambon Wiang"), "Wiang")
        self.assertEqual(strip_admin_affixes("Ban Mae Sai Village"), "Mae Sai")

        # Thai prefixes
        self.assertEqual(strip_admin_affixes("จังหวัดเชียงราย"), "เชียงราย")
        self.assertEqual(strip_admin_affixes("อำเภอแม่สาย"), "แม่สาย")
        self.assertEqual(strip_admin_affixes("ตำบลเวียง"), "เวียง")
        self.assertEqual(strip_admin_affixes("หมู่บ้านสันโค้ง"), "สันโค้ง")

    def test_expand_transliteration_variants(self):
        variants_mueang = expand_transliteration_variants("Mueang Chiang Mai")
        self.assertIn("Muang Chiang Mai", variants_mueang)

        variants_hyphen = expand_transliteration_variants("Mae-Sai")
        self.assertIn("Mae Sai", variants_hyphen)


class TestSpatialGeofencing(unittest.TestCase):

    def test_is_within_thailand_bounds_valid(self):
        # Chiang Mai (~18.79, 98.98)
        self.assertTrue(is_within_thailand_bounds(18.7904, 98.9847))
        # Bangkok (~13.75, 100.50)
        self.assertTrue(is_within_thailand_bounds(13.7563, 100.5018))
        # Yala (~6.54, 101.28)
        self.assertTrue(is_within_thailand_bounds(6.5411, 101.2813))

    def test_is_within_thailand_bounds_invalid(self):
        # Beijing, China (39.90, 116.40) - Out of Thai Bounds
        self.assertFalse(is_within_thailand_bounds(39.9042, 116.4074))
        # Null coordinates
        self.assertFalse(is_within_thailand_bounds(None, 100.5))
        self.assertFalse(is_within_thailand_bounds(13.7, None))
        self.assertFalse(is_within_thailand_bounds(None, None))
        # Negative latitude (Southern Hemisphere)
        self.assertFalse(is_within_thailand_bounds(-6.2, 106.8))


class TestHierarchicalCandidateQueries(unittest.TestCase):

    def test_build_hierarchical_candidate_queries_domestic(self):
        node = {
            "text_en": "Uthai Cafe",
            "text_th": "อุทัย คาเฟ่",
            "parent_path": ["Mueang Uthai Thani", "Uthai Thani"],
            "parent_path_str": "Mueang Uthai Thani > Uthai Thani"
        }
        queries = build_hierarchical_candidate_queries(node, is_foreign=False)
        self.assertTrue(len(queries) >= 3)

        query_strings = [q[0] for q in queries]
        levels = [q[1] for q in queries]

        # Tier 1: Exact point with parents
        self.assertTrue(any("Uthai Cafe" in q and "Uthai Thani" in q for q in query_strings))
        self.assertIn("EXACT_HIERARCHICAL", levels)

        # Tier 2: Thai script query
        self.assertTrue(any("อุทัย คาเฟ่" in q for q in query_strings))

        # Tier 4: District fallback
        self.assertTrue(any("Mueang Uthai Thani" in q for q in query_strings))

        # Tier 5: Province fallback
        self.assertTrue(any(q.strip() == "Uthai Thani, Thailand" for q in query_strings))
        self.assertIn("PROVINCE_FALLBACK", levels)

    def test_foreign_toponym_blacklist_protection(self):
        node = {
            "text_en": "Guangzhou",
            "text_th": "กวางโจว",
            "parent_path": ["Guangdong"],
            "parent_path_str": "Guangdong"
        }
        # Domestic query processor should NOT attach ", Thailand" to known foreign toponym "guangzhou"
        queries = build_hierarchical_candidate_queries(node, is_foreign=False)
        for q_str, _, _ in queries:
            self.assertFalse(q_str.startswith("Guangzhou, Thailand"))

    def test_foreign_article_explicit_query(self):
        node = {
            "text_en": "Sichuan Basin",
            "text_th": "แอ่งเสฉวน",
            "parent_path": ["China"],
            "parent_path_str": "China"
        }
        queries = build_hierarchical_candidate_queries(node, is_foreign=True)
        query_strings = [q[0] for q in queries]
        self.assertTrue(any("China" in q for q in query_strings))


class TestOfflineProvinceFallback(unittest.TestCase):

    def test_resolve_offline_province_centroid(self):
        node = {
            "text_en": "Non-existent Flooded Point",
            "parent_path": ["Mae Rim", "Chiang Mai"]
        }
        fallback = resolve_offline_province_fallback(node)
        self.assertIsNotNone(fallback)
        self.assertEqual(fallback["geocode_level"], "OFFLINE_PROVINCE_FALLBACK")
        self.assertIn("Chiang Mai", fallback["formatted_address"])
        self.assertTrue(is_within_thailand_bounds(fallback["lat"], fallback["lng"]))
        # Approx latitude of Chiang Mai is ~18.79
        self.assertAlmostEqual(fallback["lat"], 18.7904, places=1)


if __name__ == '__main__':
    unittest.main()
