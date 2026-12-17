"""
GeoFarmX historical NDVI monitoring.

Uses stored satellite observations only.
Repeated satellite scenes are deduplicated.
Missing NDVI values are never replaced with zero.
"""

import math

from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel


SOURCE_CODE = "sentinel2_l2a"


class NDVITimeSeriesPoint(BaseModel):

    acquisition_id: UUID

    observation_id: UUID

    scene_id: str

    collection: str

    acquisition_time: datetime

    mean_ndvi: float | None

    median_ndvi: float | None

    minimum_ndvi: float | None

    maximum_ndvi: float | None

    p10: float | None

    p90: float | None

    valid_pixel_fraction: float | None

    selected_pixel_count: int | None

    valid_pixel_count: int | None

    quality_status: str

    quality_flags: list[str]

    value_status: str

    missing_reason: str | None

    processing_version: str

    search_truncated: bool

    publishable: bool


class NDVITimeSeriesResponse(BaseModel):

    field_boundary_id: UUID

    source_code: str = SOURCE_CODE

    point_count: int

    usable_point_count: int

    missing_point_count: int

    duplicate_scene_count: int

    excluded_invalid_record_count: int

    history_truncated: bool

    processing_versions: list[str]

    points: list[NDVITimeSeriesPoint]


def is_ndvi(value):

    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and -1 <= value <= 1
    )


def valid_summary(summary, expected_mean):

    if not isinstance(summary, dict):

        return False

    names = (
        "minimum",
        "maximum",
        "mean",
        "median",
        "p10",
        "p90",
    )

    if not all(
        is_ndvi(summary.get(name))
        for name in names
    ):

        return False

    if not (
        summary["minimum"]
        <= summary["mean"]
        <= summary["maximum"]
    ):

        return False

    if not (
        summary["minimum"]
        <= summary["p10"]
        <= summary["median"]
        <= summary["p90"]
        <= summary["maximum"]
    ):

        return False

    if not is_ndvi(expected_mean):

        return False

    return math.isclose(
        expected_mean,
        summary["mean"],
        rel_tol=1e-9,
        abs_tol=1e-9,
    )


def valid_coverage(observation, metadata):

    fraction = observation.valid_pixel_fraction

    selected = metadata.get(
        "selected_pixel_count"
    )

    valid = metadata.get(
        "valid_pixel_count"
    )

    threshold = metadata.get(
        "minimum_valid_fraction"
    )

    minimum_pixels = metadata.get(
        "minimum_valid_pixels"
    )

    if (
        not isinstance(fraction, (int, float))
        or not math.isfinite(fraction)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(threshold)
        or not 0.8 <= threshold <= 1
        or not threshold <= fraction <= 1
        or type(selected) is not int
        or selected <= 0
        or type(valid) is not int
        or not 0 <= valid <= selected
        or type(minimum_pixels) is not int
        or minimum_pixels < 9
        or valid < minimum_pixels
    ):

        return False

    return math.isclose(
        fraction,
        valid / selected,
        rel_tol=1e-9,
        abs_tol=1e-9,
    )


def retrieval_order(acquisition):

    timestamp = (
        acquisition.finished_at
        or acquisition.started_at
        or datetime.min.replace(
            tzinfo=timezone.utc
        )
    )

    if timestamp.tzinfo is None:

        timestamp = timestamp.replace(
            tzinfo=timezone.utc
        )

    return (
        timestamp.astimezone(timezone.utc),
        str(acquisition.id),
    )


def build_ndvi_timeseries(
    boundary_id,
    rows,
    *,
    history_truncated=False,
):

    indexed = {}

    duplicate_count = 0

    invalid_count = 0

    for acquisition, observation in rows:

        metadata = (
            observation.processing_metadata
            or {}
        )

        scene_id = metadata.get("scene_id")

        collection = metadata.get("collection")

        if (
            acquisition.source_code_snapshot
            != SOURCE_CODE
            or acquisition.field_boundary_id
            != boundary_id
            or observation.field_boundary_id
            != boundary_id
            or observation.variable_code_snapshot
            != "ndvi"
            or observation.valid_from is None
            or observation.valid_from.tzinfo is None
            or not isinstance(scene_id, str)
            or not scene_id
            or collection != "sentinel-2-c1-l2a"
        ):

            invalid_count += 1

            continue

        identity = (
            collection,
            scene_id,
        )

        previous = indexed.get(identity)

        if previous is not None:

            duplicate_count += 1

            previous_acquisition = previous[0]

            if retrieval_order(
                acquisition
            ) <= retrieval_order(
                previous_acquisition
            ):

                continue

        indexed[identity] = (
            acquisition,
            observation,
        )

    points = []

    for acquisition, observation in indexed.values():

        metadata = (
            observation.processing_metadata
            or {}
        )

        summary = metadata.get("summary")

        publishable = (
            acquisition.status == "succeeded"
            and observation.value_status == "present"
            and observation.quality_status != "poor"
            and metadata.get("publishable") is True
            and valid_summary(
                summary,
                observation.numeric_value,
            )
            and valid_coverage(
                observation,
                metadata,
            )
        )

        if not publishable:

            summary = None

        fraction = observation.valid_pixel_fraction

        if (
            not isinstance(fraction, (int, float))
            or not math.isfinite(fraction)
            or not 0 <= fraction <= 1
        ):

            fraction = None

        points.append(
            NDVITimeSeriesPoint(
                acquisition_id=acquisition.id,
                observation_id=observation.id,
                scene_id=metadata["scene_id"],
                collection=metadata["collection"],
                acquisition_time=observation.valid_from,
                mean_ndvi=(
                    summary["mean"]
                    if summary
                    else None
                ),
                median_ndvi=(
                    summary["median"]
                    if summary
                    else None
                ),
                minimum_ndvi=(
                    summary["minimum"]
                    if summary
                    else None
                ),
                maximum_ndvi=(
                    summary["maximum"]
                    if summary
                    else None
                ),
                p10=(
                    summary["p10"]
                    if summary
                    else None
                ),
                p90=(
                    summary["p90"]
                    if summary
                    else None
                ),
                valid_pixel_fraction=fraction,
                selected_pixel_count=metadata.get(
                    "selected_pixel_count"
                ),
                valid_pixel_count=metadata.get(
                    "valid_pixel_count"
                ),
                quality_status=observation.quality_status,
                quality_flags=(
                    observation.quality_flags
                    or []
                ),
                value_status=(
                    "present"
                    if publishable
                    else "missing"
                ),
                missing_reason=(
                    None
                    if publishable
                    else (
                        observation.missing_reason
                        or "NDVI quality requirements not met."
                    )
                ),
                processing_version=observation.processing_version,
                search_truncated=(
                    metadata.get("search_truncated") is True
                ),
                publishable=publishable,
            )
        )

    points.sort(
        key=lambda point: (
            point.acquisition_time,
            point.scene_id,
        )
    )

    usable_count = sum(
        point.publishable
        for point in points
    )

    return NDVITimeSeriesResponse(
        field_boundary_id=boundary_id,
        point_count=len(points),
        usable_point_count=usable_count,
        missing_point_count=(
            len(points) - usable_count
        ),
        duplicate_scene_count=duplicate_count,
        excluded_invalid_record_count=invalid_count,
        history_truncated=history_truncated,
        processing_versions=sorted({
            point.processing_version
            for point in points
        }),
        points=points,
    )
