"""Scientific rainfall distribution contract and missing-data protection."""

from datetime import date, timedelta
from uuid import UUID
import json

import pytest

from app.services.geo_decision.climate_analysis import (
    DailyClimateEvidence, ClimateAnalysisError,
)
from app.services.geo_decision.water_analysis import analyze_rainfall_distribution


def data(start=date(2025, 1, 1), end=date(2025, 12, 31), value=2.0):
    dates = [start + timedelta(days=i) for i in range((end-start).days+1)]
    rows = [
        DailyClimateEvidence(
            day, "era5", "rain_sum",
            value(day) if callable(value) else value,
            UUID(int=i+1),
        )
        for i, day in enumerate(dates)
    ]
    return dates, rows


def analyze(*args, year=2025, **kwargs):
    return analyze_rainfall_distribution(year, *data(*args, **kwargs))


def test_complete_year_without_unrelated_climate_variables():
    r = analyze()
    assert r["analysis_status"] == "complete"
    assert r["observation_count"] == 365
    assert r["annual"]["total_rainfall_mm"] == 730
    assert r["annual"]["rainy_days"] == 365
    assert r["annual"]["below_threshold_days"] == 0
    assert r["annual"]["longest_rainy_spell"]["days"] == 365
    assert r["annual"]["longest_below_threshold_spell"]["days"] == 0


def test_no_evidence():
    r = analyze_rainfall_distribution(2025, [], [])
    assert r["analysis_status"] == "insufficient_data"
    assert r["annual"]["status"] == "no_data"
    assert r["annual"]["total_rainfall_mm"] is None
    assert r["annual"]["longest_rainy_spell"] is None
    assert r["observation_count"] == 0
    assert len(r["monthly"]) == 12
    assert len(r["seasonal"]) == 5


def test_missing_day_withholds_annual_but_not_complete_month():
    days, rows = data()
    rows.pop(0)
    r = analyze_rainfall_distribution(2025, days, rows)
    assert r["analysis_status"] == "partial"
    assert r["annual"]["total_rainfall_mm"] is None
    assert r["annual"]["longest_below_threshold_spell"] is None
    assert r["monthly"][0]["status"] == "incomplete"
    assert r["monthly"][1]["total_rainfall_mm"] == 56
    assert r["rainfall_concentration"]["status"] == "insufficient_data"


def test_zero_rainfall_not_missing():
    r = analyze(value=0)
    assert r["annual"]["total_rainfall_mm"] == 0
    assert r["annual"]["rainy_days"] == 0
    assert r["annual"]["mean_rainfall_per_rainy_day_mm"] is None
    assert r["annual"]["longest_below_threshold_spell"]["days"] == 365
    assert r["rainfall_concentration"]["status"] == "undefined_zero_rainfall"


@pytest.mark.parametrize("value, rainy", [(0, False), (0.99, False), (1, True), (1.01, True)])
def test_rainy_day_threshold(value, rainy):
    r = analyze(value=value)
    assert r["annual"]["rainy_days"] == (365 if rainy else 0)


def test_threshold_mean_excludes_low_rainfall():
    r = analyze(value=lambda day: 4 if day.day == 1 else 0.5)
    assert r["annual"]["rainy_days"] == 12
    assert r["annual"]["mean_rainfall_per_rainy_day_mm"] == 4


def test_tied_peak_uses_earliest_day():
    r = analyze(value=2)
    assert r["annual"]["maximum_daily_rainfall_date"] == "2025-01-01"


def test_wettest_month_share():
    r = analyze(value=lambda day: 5 if day.month == 10 else 0)
    c = r["rainfall_concentration"]
    assert c["wettest_month"] == "2025-10"
    assert c["wettest_month_share_percent"] == 100
    assert sum(m["share_percent"] for m in c["monthly_shares"]) == 100


def test_month_shares_reconcile():
    r = analyze()
    assert sum(m["share_percent"] for m in r["rainfall_concentration"]["monthly_shares"]) == pytest.approx(100)


def test_spells_are_clipped_to_period():
    r = analyze(value=lambda day: 0 if date(2025,1,29) <= day <= date(2025,2,3) else 2)
    assert r["annual"]["longest_below_threshold_spell"] == {
        "days": 6, "start_date": "2025-01-29", "end_date": "2025-02-03"
    }
    assert r["monthly"][0]["longest_below_threshold_spell"]["days"] == 3
    assert r["monthly"][1]["longest_below_threshold_spell"]["days"] == 3


def test_earliest_tied_spell():
    r = analyze(value=lambda day: 0 if day.day in (1, 2) else 2)
    assert r["annual"]["longest_below_threshold_spell"]["start_date"] == "2025-01-01"


def test_cross_year_seasons_remain_incomplete_for_calendar_only():
    r = analyze()
    assert [p["status"] for p in r["seasonal"]] == [
        "incomplete", "complete", "complete", "complete", "incomplete"
    ]
    assert r["seasonal"][0]["longest_rainy_spell"] is None


def test_cross_year_season_complete_when_same_batch_contains_days():
    r = analyze(start=date(2024,12,1), end=date(2025,2,28))
    assert r["seasonal"][0]["status"] == "complete"
    assert r["seasonal"][0]["total_rainfall_mm"] == 180
    assert r["annual_observation_count"] == 59
    assert r["observation_count"] == 90


def test_leap_year():
    r = analyze(start=date(2024,1,1), end=date(2024,12,31), year=2024)
    assert r["annual"]["valid_days"] == 366
    assert r["monthly"][1]["expected_days"] == 29


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True])
def test_invalid_values(value):
    with pytest.raises(ClimateAnalysisError):
        analyze(value=value)


def test_duplicate_observation_rejected():
    days, rows = data()
    with pytest.raises(ClimateAnalysisError):
        analyze_rainfall_distribution(2025, days, rows + rows[:1])


def test_reordered_input_deterministic_and_serializable():
    days, rows = data()
    first = analyze_rainfall_distribution(2025, days, rows)
    second = analyze_rainfall_distribution(2025, reversed(days), reversed(rows))
    assert first == second
    json.dumps(first, allow_nan=False)


def test_only_rainfall_observation_ids():
    days, rows = data()
    rows.append(DailyClimateEvidence(days[0], "era5", "precipitation_sum", 2, UUID(int=9999)))
    r = analyze_rainfall_distribution(2025, days, rows)
    assert str(UUID(int=9999)) not in r["observation_ids"]
    assert len(r["observation_ids"]) == 365


def test_unsupported_claims_absent():
    r = analyze()
    for flag in (
        "water_availability_assessed", "irrigation_requirement_assessed",
        "water_balance_assessed", "groundwater_assessed", "drought_assessed",
        "flood_risk_assessed", "prediction_performed",
        "recommendation_generated", "external_acquisition_performed",
    ):
        assert r[flag] is False
