"""Pure calendar coverage and climate analytical regression tests."""

from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID
import json
import unittest

from app.services.geo_decision.climate_analysis import (
    ClimateAnalysisError, DailyClimateEvidence, summarize_calendar_year,
)


VALUES = {
    "era5_land": {
        "temperature_2m_min": 20,
        "temperature_2m_mean": 25,
        "temperature_2m_max": 30,
    },
    "era5": {
        "rain_sum": 2,
        "precipitation_sum": 3,
        "shortwave_radiation_sum": 15,
        "wind_speed_10m_max": 10,
    },
}


def dataset(year=2025, start=None, end=None):
    start = start or date(year, 1, 1)
    end = end or date(year, 12, 31)
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    rows = []
    for day in dates:
        for model, variables in VALUES.items():
            for variable, value in variables.items():
                rows.append(DailyClimateEvidence(
                    day, model, variable, value, UUID(int=len(rows) + 1)
                ))
    return dates, rows


def metric(report, code):
    return report["annual"]["metrics"][code]


class TestClimateAnalysis(unittest.TestCase):
    def test_complete_year_all_metrics(self):
        dates, rows = dataset()
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(result["analysis_status"], "complete")
        self.assertEqual(result["observation_count"], 2555)
        self.assertEqual(len(result["monthly"]), 12)
        for name, expected in (
            ("total_rainfall_mm", 730), ("total_precipitation_mm", 1095),
            ("mean_temperature_c", 25), ("minimum_temperature_c", 20),
            ("maximum_temperature_c", 30), ("rainy_days", 365),
            ("total_solar_radiation_mj_m2", 5475), ("maximum_wind_speed_kmh", 10),
        ):
            with self.subTest(name=name):
                m = metric(result, name)
                self.assertEqual(m["value"], expected)
                self.assertEqual(m["valid_days"], 365)
                self.assertEqual(m["status"], "complete")
                self.assertEqual(len(m["observation_ids"]), 365)

    def test_monthly_calendar_lengths(self):
        dates, rows = dataset()
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(result["monthly"][0]["metrics"]["total_rainfall_mm"]["value"], 62)
        self.assertEqual(result["monthly"][1]["metrics"]["total_rainfall_mm"]["value"], 56)
        self.assertEqual(result["monthly"][3]["expected_days"], 30)

    def test_leap_year(self):
        dates, rows = dataset(2024)
        result = summarize_calendar_year(2024, dates, rows)
        self.assertEqual(result["annual"]["expected_days"], 366)
        self.assertEqual(result["observation_count"], 2562)
        self.assertEqual(result["monthly"][1]["expected_days"], 29)
        self.assertEqual(metric(result, "total_rainfall_mm")["value"], 732)

    def test_partial_year_preserves_complete_month(self):
        dates, rows = dataset(start=date(2025, 7, 1), end=date(2025, 7, 31))
        report = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(report["analysis_status"], "partial")
        self.assertIsNone(metric(report, "total_rainfall_mm")["value"])
        self.assertEqual(metric(report, "total_rainfall_mm")["valid_days"], 31)
        self.assertEqual(report["monthly"][6]["status"], "complete")
        self.assertEqual(report["monthly"][6]["metrics"]["total_rainfall_mm"]["value"], 62)
        self.assertEqual(report["monthly"][0]["status"], "no_data")
        self.assertEqual(report["annual"]["batch_calendar_days"], 31)

    def test_missing_variable_day_withheld_independently(self):
        dates, rows = dataset()
        rows = [r for r in rows if not (r.day == dates[0] and r.variable == "rain_sum")]
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(result["analysis_status"], "partial")
        self.assertIsNone(metric(result, "total_rainfall_mm")["value"])
        self.assertIsNone(metric(result, "rainy_days")["value"])
        self.assertEqual(metric(result, "total_rainfall_mm")["valid_days"], 364)
        self.assertEqual(metric(result, "mean_temperature_c")["value"], 25)
        self.assertEqual(metric(result, "total_precipitation_mm")["value"], 1095)

    def test_empty_evidence(self):
        result = summarize_calendar_year(2025, [], [])
        self.assertEqual(result["analysis_status"], "insufficient_data")
        self.assertEqual(result["observation_count"], 0)
        self.assertEqual(result["annual"]["status"], "no_data")
        self.assertTrue(all(m["value"] is None for m in result["annual"]["metrics"].values()))

    def test_zero_valid_rainfall(self):
        dates, rows = dataset()
        rows = [replace(r, value=0) if r.variable == "rain_sum" else r for r in rows]
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(metric(result, "total_rainfall_mm")["value"], 0)
        self.assertEqual(metric(result, "rainy_days")["value"], 0)

    def test_negative_temperature_preserved(self):
        dates, rows = dataset()
        temps = {"temperature_2m_min": -10, "temperature_2m_mean": -5, "temperature_2m_max": 0}
        rows = [replace(r, value=temps[r.variable]) if r.variable in temps else r for r in rows]
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(metric(result, "mean_temperature_c")["value"], -5)

    def test_rainy_day_threshold(self):
        dates, rows = dataset()
        rows = [replace(r, value=(1 if r.day == dates[0] else 0.99))
                if r.variable == "rain_sum" else r for r in rows]
        self.assertEqual(metric(summarize_calendar_year(2025, dates, rows), "rainy_days")["value"], 1)

    def test_partial_batch_cross_year_filters_ids(self):
        dates, rows = dataset(start=date(2024, 12, 31), end=date(2025, 1, 2))
        result = summarize_calendar_year(2025, dates, rows)
        self.assertEqual(result["observation_count"], 14)
        self.assertEqual(metric(result, "total_rainfall_mm")["valid_days"], 2)

    def test_duplicate_calendar_date_rejected(self):
        dates, rows = dataset()
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates + [dates[0]], rows)

    def test_gap_in_calendar_rejected(self):
        dates, rows = dataset()
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates[:1] + dates[2:], rows)

    def test_duplicate_model_variable_day_rejected(self):
        dates, rows = dataset()
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows + [replace(rows[0], observation_id=UUID(int=9999))])

    def test_reused_observation_identity_rejected(self):
        dates, rows = dataset()
        rows[1] = replace(rows[1], observation_id=rows[0].observation_id)
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows)

    def test_outside_batch_rejected(self):
        dates, rows = dataset()
        rows[0] = replace(rows[0], day=date(2024, 12, 31))
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows)

    def test_invalid_values(self):
        dates, rows = dataset()
        index = next(i for i, row in enumerate(rows) if row.variable == "rain_sum")
        for value in (-1, float("nan"), float("inf"), True, "1", None, 10 ** 500):
            with self.subTest(value=type(value).__name__):
                changed = list(rows)
                changed[index] = replace(rows[index], value=value)
                with self.assertRaises(ClimateAnalysisError):
                    summarize_calendar_year(2025, dates, changed)

    def test_inconsistent_temperature_rejected(self):
        dates, rows = dataset()
        rows[0] = replace(rows[0], value=50)
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows)

    def test_rainfall_above_precipitation_rejected(self):
        dates, rows = dataset()
        index = next(i for i, row in enumerate(rows) if row.variable == "rain_sum")
        rows[index] = replace(rows[index], value=10)
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows)

    def test_invalid_model_variable_rejected(self):
        dates, rows = dataset()
        rows[0] = replace(rows[0], model="era5")
        with self.assertRaises(ClimateAnalysisError):
            summarize_calendar_year(2025, dates, rows)

    def test_invalid_year(self):
        for year in (1949, 9999, 2025.5, True, "2025"):
            with self.subTest(year=year), self.assertRaises(ClimateAnalysisError):
                summarize_calendar_year(year, [], [])

    def test_report_determinism_and_json(self):
        dates, rows = dataset()
        a = summarize_calendar_year(2025, dates, rows)
        b = summarize_calendar_year(2025, reversed(dates), reversed(rows))
        self.assertEqual(a, b)
        self.assertEqual(len(a["observation_ids"]), len(set(a["observation_ids"])))
        json.dumps(a, allow_nan=False)
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            self.assertIs(a[flag], False)
