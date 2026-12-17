"""Historical NDVI time-series processing tests."""

from datetime import datetime, timezone, timedelta

from types import SimpleNamespace

from uuid import uuid4

from app.services.satellite.satellite_timeseries import (
    build_ndvi_timeseries,
)


BOUNDARY_ID = uuid4()

OBSERVATION_TIME = datetime(
    2025,
    2,
    21,
    5,
    26,
    tzinfo=timezone.utc,
)


def make_record(
    scene_id="scene-1",
    days=0,
    publishable=True,
):

    timestamp = (
        OBSERVATION_TIME
        + timedelta(days=days)
    )

    acquisition = SimpleNamespace(
        id=uuid4(),
        field_boundary_id=BOUNDARY_ID,
        source_code_snapshot="sentinel2_l2a",
        status=(
            "succeeded"
            if publishable
            else "no_data"
        ),
        started_at=timestamp,
        finished_at=timestamp,
    )

    observation = SimpleNamespace(
        id=uuid4(),
        field_boundary_id=BOUNDARY_ID,
        variable_code_snapshot="ndvi",
        valid_from=timestamp,
        numeric_value=(
            0.8 if publishable else None
        ),
        value_status=(
            "present"
            if publishable
            else "missing"
        ),
        valid_pixel_fraction=(
            0.9 if publishable else 0.1
        ),
        quality_status=(
            "warning"
            if publishable
            else "poor"
        ),
        quality_flags=["satellite_derived_indicator"],
        processing_version="ndvi_processing_v1",
        missing_reason=(
            None
            if publishable
            else "Insufficient coverage"
        ),
        processing_metadata={
            "scene_id": scene_id,
            "collection": "sentinel-2-c1-l2a",
            "publishable": publishable,
            "search_truncated": False,
            "selected_pixel_count": 100,
            "valid_pixel_count": (
                90 if publishable else 10
            ),
            "minimum_valid_fraction": 0.8,
            "minimum_valid_pixels": 9,
            "summary": (
                {
                    "minimum": 0.2,
                    "maximum": 0.9,
                    "mean": 0.8,
                    "median": 0.8,
                    "p10": 0.6,
                    "p90": 0.9,
                }
                if publishable
                else None
            ),
        },
    )

    return acquisition, observation


def test_empty_timeseries():

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [],
    )

    assert result.point_count == 0

    assert result.points == []


def test_single_realistic_observation():

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [make_record()],
    )

    assert result.point_count == 1

    assert result.usable_point_count == 1

    assert result.points[0].mean_ndvi == 0.8


def test_chronological_ordering():

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [
            make_record("scene-3", 10),
            make_record("scene-1", 0),
            make_record("scene-2", 5),
        ],
    )

    assert [
        item.scene_id
        for item in result.points
    ] == [
        "scene-1",
        "scene-2",
        "scene-3",
    ]


def test_duplicate_scenes_removed():

    first = make_record("same-scene")

    second = make_record("same-scene")

    second[0].finished_at += timedelta(
        hours=1
    )

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [first, second],
    )

    assert result.point_count == 1

    assert result.duplicate_scene_count == 1

    assert result.points[0].acquisition_id == (
        second[0].id
    )


def test_missing_values_preserved():

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [
            make_record(
                publishable=False
            )
        ],
    )

    point = result.points[0]

    assert result.missing_point_count == 1

    assert point.mean_ndvi is None

    assert point.median_ndvi is None

    assert point.publishable is False

    assert point.missing_reason


def test_legitimate_zero_ndvi_preserved():

    acquisition, observation = make_record()

    observation.numeric_value = 0.0

    observation.processing_metadata[
        "summary"
    ] = {
        "minimum": -0.2,
        "maximum": 0.2,
        "mean": 0.0,
        "median": 0.0,
        "p10": -0.1,
        "p90": 0.1,
    }

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
    )

    assert result.points[0].mean_ndvi == 0.0

    assert result.points[0].publishable is True


def test_poor_quality_withheld():

    acquisition, observation = make_record()

    observation.quality_status = "poor"

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
    )

    assert result.points[0].mean_ndvi is None

    assert result.points[0].publishable is False


def test_inconsistent_summary_withheld():

    acquisition, observation = make_record()

    observation.numeric_value = 0.2

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
    )

    assert result.points[0].mean_ndvi is None


def test_insufficient_coverage_withheld():

    acquisition, observation = make_record()

    observation.valid_pixel_fraction = 0.3

    observation.processing_metadata[
        "valid_pixel_count"
    ] = 30

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
    )

    assert result.points[0].mean_ndvi is None


def test_wrong_boundary_excluded():

    acquisition, observation = make_record()

    observation.field_boundary_id = uuid4()

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
    )

    assert result.point_count == 0

    assert result.excluded_invalid_record_count == 1


def test_scene_search_truncation_preserved():

    acquisition, observation = make_record()

    observation.processing_metadata[
        "search_truncated"
    ] = True

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [(acquisition, observation)],
        history_truncated=True,
    )

    assert result.history_truncated is True

    assert result.points[0].search_truncated is True


def test_processing_versions_preserved():

    first = make_record("scene-1")

    second = make_record("scene-2", 5)

    second[1].processing_version = (
        "ndvi_processing_v2"
    )

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [first, second],
    )

    assert result.processing_versions == [
        "ndvi_processing_v1",
        "ndvi_processing_v2",
    ]


def test_latest_missing_result_not_replaced_by_old_value():

    first = make_record("same-scene")

    second = make_record(
        "same-scene",
        publishable=False,
    )

    second[0].finished_at += timedelta(
        hours=1
    )

    result = build_ndvi_timeseries(
        BOUNDARY_ID,
        [first, second],
    )

    assert result.point_count == 1

    assert result.points[0].mean_ndvi is None

    assert result.points[0].publishable is False
