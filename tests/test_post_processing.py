"""
Unit Tests for Temporal Normalization and Impact Cleaning
"""

import unittest
from datetime import datetime
from src.nlp.temporal_normalizer import (
    parse_anchor_date,
    normalize_temporal_entity,
    normalize_temporal_entities
)
from src.nlp.impact_cleaner import (
    clean_and_validate_impact,
    clean_impact_entities
)


class TestTemporalNormalizer(unittest.TestCase):

    def test_anchor_date_parsing(self):
        dt = parse_anchor_date("2024-10-20")
        self.assertIsNotNone(dt)
        self.assertEqual(dt.year, 2024)
        self.assertEqual(dt.month, 10)
        self.assertEqual(dt.day, 20)

    def test_anchor_with_be_year(self):
        dt = parse_anchor_date("20 October 2567")
        self.assertIsNotNone(dt)
        self.assertEqual(dt.year, 2024)

    def test_month_day_without_year(self):
        # "19 October" anchored to 2024-10-20
        res = normalize_temporal_entity("19 October", anchor_date_str="2024-10-20")
        self.assertEqual(res["normalized_date"], "2024-10-19")
        self.assertEqual(res["display_date"], "19 October 2024")
        self.assertTrue(res["is_inferred_year"])

    def test_weekday_inference(self):
        # 2024-10-20 is a Sunday. "Saturday" should infer 2024-10-19.
        res = normalize_temporal_entity("Saturday", anchor_date_str="2024-10-20")
        self.assertEqual(res["normalized_date"], "2024-10-19")
        self.assertEqual(res["display_date"], "19 October 2024")
        self.assertTrue(res["is_inferred_year"])

    def test_relative_expressions(self):
        # "yesterday" anchored to 2024-10-20 -> 2024-10-19
        res_yest = normalize_temporal_entity("yesterday", anchor_date_str="2024-10-20")
        self.assertEqual(res_yest["normalized_date"], "2024-10-19")

        # "next day" anchored to 2024-10-20 -> 2024-10-21
        res_next = normalize_temporal_entity("next day", anchor_date_str="2024-10-20")
        self.assertEqual(res_next["normalized_date"], "2024-10-21")

    def test_buddhist_era_conversion(self):
        res = normalize_temporal_entity("23 September 2567")
        self.assertEqual(res["normalized_date"], "2024-09-23")
        self.assertEqual(res["calendar_system"], "BuddhistEra")
        self.assertFalse(res["is_inferred_year"])


class TestImpactCleaner(unittest.TestCase):

    def test_human_impact_classification(self):
        res = clean_and_validate_impact("3 people died")
        self.assertIsNotNone(res)
        self.assertEqual(res["impact_type"], "HumanImpact")
        self.assertEqual(res["quantity_value"], 3.0)
        self.assertEqual(res["unit"], "fatalities")

        res_hh = clean_and_validate_impact("500 households affected")
        self.assertIsNotNone(res_hh)
        self.assertEqual(res_hh["impact_type"], "HumanImpact")
        self.assertEqual(res_hh["quantity_value"], 500.0)
        self.assertEqual(res_hh["unit"], "households")

    def test_structural_impact_classification(self):
        res = clean_and_validate_impact("120 houses damaged")
        self.assertIsNotNone(res)
        self.assertEqual(res["impact_type"], "StructuralImpact")
        self.assertEqual(res["quantity_value"], 120.0)
        self.assertEqual(res["unit"], "houses")

        res_rai = clean_and_validate_impact("5,000 rai of farmland")
        self.assertIsNotNone(res_rai)
        self.assertEqual(res_rai["impact_type"], "StructuralImpact")
        self.assertEqual(res_rai["quantity_value"], 5000.0)
        self.assertEqual(res_rai["unit"], "rai")

    def test_hydrological_metric_classification(self):
        res = clean_and_validate_impact("water level 1.5 meters")
        self.assertIsNotNone(res)
        self.assertEqual(res["impact_type"], "HydrologicalMetric")
        self.assertEqual(res["quantity_value"], 1.5)
        self.assertEqual(res["unit"], "meters")

    def test_economic_impact_classification(self):
        res = clean_and_validate_impact("50 million baht in damages")
        self.assertIsNotNone(res)
        self.assertEqual(res["impact_type"], "EconomicImpact")
        self.assertEqual(res["quantity_value"], 50.0)
        self.assertEqual(res["unit"], "million_baht")
        self.assertEqual(res["subtype"], "EconomicDamage")

        # Compensation / Relief assistance per household
        res_comp = clean_and_validate_impact("compensation of 9,000 baht per household")
        self.assertIsNotNone(res_comp)
        self.assertEqual(res_comp["impact_type"], "EconomicImpact")
        self.assertEqual(res_comp["quantity_value"], 9000.0)
        self.assertEqual(res_comp["subtype"], "ReliefCompensation")
        self.assertTrue("household" in res_comp["unit"])

    def test_anti_hallucination_rejections(self):
        # Pure years must be rejected
        self.assertIsNone(clean_and_validate_impact("in 2024"))
        self.assertIsNone(clean_and_validate_impact("2567"))

        # Time of day must be rejected
        self.assertIsNone(clean_and_validate_impact("14.30"))

        # Emergency hotline must be rejected
        self.assertIsNone(clean_and_validate_impact("hotline 1784"))

        # Highway number must be rejected
        self.assertIsNone(clean_and_validate_impact("Highway 105"))

        # Absurd hydrological depth must be rejected
        self.assertIsNone(clean_and_validate_impact("85 meters deep"))


if __name__ == "__main__":
    unittest.main()
