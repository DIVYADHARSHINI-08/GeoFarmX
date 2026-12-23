"""Seasonal climate coverage, cross-year identity and v1 compatibility."""
from datetime import date
from dataclasses import replace
import json
from unittest import TestCase

from app.services.geo_decision.climate_analysis import (
    ClimateAnalysisError, summarize_calendar_year, summarize_climate_with_seasons,
)
from app.services.geo_decision.climate_profile_adapter import (
    analyze_saved_climate_with_seasons,
)
from test_climate_analysis import dataset
from test_climate_profile_adapter import fixture
from unittest.mock import patch
from app.services.geo_decision import climate_profile_adapter as adapter


def rain(period):
    return period["metrics"]["total_rainfall_mm"]


class TestSeasonalClimate(TestCase):
    def test_full_calendar_year_has_three_complete_seasons(self):
        dates, rows = dataset()
        report = summarize_climate_with_seasons(2025, dates, rows)
        self.assertEqual(report["analysis_version"], "climate_reference_analysis_v2")
        self.assertEqual(report["analysis_status"], "complete")
        self.assertEqual(report["seasonal_summary"], {
            "complete_periods": 3, "partial_periods": 2, "no_data_periods": 0})
        self.assertEqual([p["label"] for p in report["seasonal"]],
                         ["2025-DJF", "2025-MAM", "2025-JJA", "2025-SON", "2026-DJF"])
        self.assertEqual([p["status"] for p in report["seasonal"]],
                         ["partial", "complete", "complete", "complete", "partial"])
        self.assertEqual([rain(p)["value"] for p in report["seasonal"]],
                         [None, 184, 184, 182, None])
        self.assertEqual(report["observation_count"], 2555)

    def test_boundary_seasons_withheld(self):
        dates, rows = dataset()
        a, _, _, _, b = summarize_climate_with_seasons(2025, dates, rows)["seasonal"]
        self.assertEqual((a["start_date"], a["end_date"]), ("2024-12-01", "2025-02-28"))
        self.assertEqual((b["start_date"], b["end_date"]), ("2025-12-01", "2026-02-28"))
        self.assertEqual(rain(a)["valid_days"], 59)
        self.assertEqual(rain(b)["valid_days"], 31)
        self.assertEqual(rain(a)["status"], "incomplete")
        self.assertIsNone(rain(b)["value"])

    def test_cross_year_complete_djf_uses_same_batch(self):
        dates, rows = dataset(start=date(2024,12,1), end=date(2025,2,28))
        report = summarize_climate_with_seasons(2025, dates, rows)
        a = report["seasonal"][0]
        self.assertEqual(a["status"], "complete")
        self.assertEqual(rain(a)["value"], 180)
        self.assertEqual(report["annual_observation_count"], 59*7)
        self.assertEqual(report["seasonal_observation_count"], 90*7)
        self.assertEqual(report["observation_count"], 90*7)
        self.assertEqual(len(set(report["observation_ids"])), 90*7)

    def test_next_year_djf(self):
        dates, rows = dataset(start=date(2025,12,1), end=date(2026,2,28))
        report = summarize_climate_with_seasons(2025, dates, rows)
        self.assertEqual(report["seasonal"][-1]["label"], "2026-DJF")
        self.assertEqual(rain(report["seasonal"][-1])["value"], 180)
        self.assertEqual(report["annual_observation_count"], 31*7)
        self.assertEqual(report["observation_count"], 90*7)

    def test_leap_djf(self):
        dates, rows = dataset(start=date(2023,12,1), end=date(2024,2,29))
        a = summarize_climate_with_seasons(2024, dates, rows)["seasonal"][0]
        self.assertEqual(a["expected_days"], 91)
        self.assertEqual(rain(a)["value"], 182)

    def test_single_variable_missing(self):
        dates, rows = dataset()
        rows = [r for r in rows if not (r.day == date(2025,3,1) and r.variable == "rain_sum")]
        a = summarize_climate_with_seasons(2025, dates, rows)["seasonal"][1]
        self.assertIsNone(rain(a)["value"])
        self.assertIsNone(a["metrics"]["rainy_days"]["value"])
        self.assertEqual(a["metrics"]["mean_temperature_c"]["value"], 25)

    def test_empty(self):
        report = summarize_climate_with_seasons(2025, [], [])
        self.assertEqual(report["seasonal_summary"]["no_data_periods"], 5)
        self.assertEqual(report["observation_count"], 0)
        self.assertTrue(all(m["value"] is None for p in report["seasonal"]
                            for m in p["metrics"].values()))

    def test_legitimate_zero(self):
        dates, rows = dataset(start=date(2025,3,1), end=date(2025,5,31))
        rows = [replace(r, value=0) if r.variable == "rain_sum" else r for r in rows]
        p = summarize_climate_with_seasons(2025, dates, rows)["seasonal"][1]
        self.assertEqual(rain(p)["value"], 0)
        self.assertEqual(p["metrics"]["rainy_days"]["value"], 0)

    def test_evidence_union_unique(self):
        dates, rows = dataset(start=date(2024,12,1), end=date(2025,5,31))
        report = summarize_climate_with_seasons(2025, dates, rows)
        all_ids = {i for p in [report["annual"], *report["monthly"], *report["seasonal"]]
                   for m in p["metrics"].values() for i in m["observation_ids"]}
        self.assertEqual(set(report["observation_ids"]), all_ids)
        self.assertEqual(len(all_ids), report["observation_count"])

    def test_original_annual_and_monthly_unchanged(self):
        dates, rows = dataset()
        original = summarize_calendar_year(2025, dates, rows)
        new = summarize_climate_with_seasons(2025, dates, rows)
        self.assertEqual(original["annual"], new["annual"])
        self.assertEqual(original["monthly"], new["monthly"])
        self.assertNotIn("seasonal", original)
        self.assertEqual(original["analysis_version"], "climate_reference_analysis_v1")

    def test_determinism_and_no_claims(self):
        dates, rows = dataset()
        a = summarize_climate_with_seasons(2025, dates, rows)
        b = summarize_climate_with_seasons(2025, reversed(dates), reversed(rows))
        self.assertEqual(a, b)
        json.dumps(a, allow_nan=False)
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            self.assertIs(a[flag], False)

    def test_invalid_option(self):
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, [], [], include_seasons="true")

    def test_adapter_integration(self):
        ctx = fixture(365)
        with patch.object(adapter, "restore_saved_profile", return_value=ctx.draft):
            report = analyze_saved_climate_with_seasons(ctx.session, ctx.stored, 2025)
        self.assertEqual(report["profile_id"], str(ctx.stored.id))
        self.assertEqual(report["seasonal_summary"]["complete_periods"], 3)
        self.assertEqual(report["observation_count"], 2555)
        for method in ("add", "add_all", "commit", "flush", "delete", "rollback"):
            getattr(ctx.session, method).assert_not_called()
