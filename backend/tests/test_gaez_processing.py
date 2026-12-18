import json

import pytest

from app.services.agriculture.gaez_processing import (
    GAEZProcessingError,
    analyze_gaez_cells,
    class_from_index,
    decode_class,
    decode_index,
)


def make_cell(
    code=4,
    index=4389,
    area=100.0,
    row=0,
    col=0,
):
    return {
        "native_row": row,
        "native_column": col,
        "class_raw": code,
        "continuous_index_raw": index,
        "intersection_m2": area,
    }


@pytest.mark.parametrize(
    "index,expected",
    [
        (10000, 1),
        (8501, 1),
        (8500, 2),
        (7000, 3),
        (5500, 4),
        (4000, 5),
        (2500, 6),
        (1000, 7),
        (0, 8),
        (-9, 0),
    ],
)
def test_official_class_thresholds(index, expected):

    assert class_from_index(index) == expected


def test_real_validation_scenario():

    cells = [
        make_cell(5, 2833, 302706.0839502143, 9539, 30899),
        make_cell(5, 2833, 302706.08394963, 9539, 30900),
        make_cell(4, 4389, 302710.8531464453, 9540, 30899),
        make_cell(4, 4389, 302710.8531458609, 9540, 30900),
    ]

    area = sum(
        cell["intersection_m2"]
        for cell in cells
    )

    result = analyze_gaez_cells(cells, area)

    assert result["status"] == "succeeded"
    assert result["native_cell_count"] == 4
    assert result["valid_area_fraction"] == pytest.approx(1)
    assert result["summary"]["weighted_index_0_100"] == (
        pytest.approx(36.110061, abs=0.00001)
    )


def test_area_weighting():

    cells = [
        make_cell(4, 4500, 75, 0, 0),
        make_cell(5, 3000, 25, 0, 1),
    ]

    result = analyze_gaez_cells(cells, 100)

    assert result["summary"]["weighted_index_native"] == 4125


def test_zero_index_preserved():

    result = analyze_gaez_cells(
        [make_cell(8, 0)],
        100,
    )

    assert result["publishable"] is True
    assert result["summary"]["weighted_index_native"] == 0


def test_missing_index():

    result = analyze_gaez_cells(
        [make_cell(4, -9)],
        100,
    )

    assert result["status"] == "no_data"
    assert result["summary"] is None


def test_missing_class():

    result = analyze_gaez_cells(
        [make_cell(0, 4389)],
        100,
    )

    assert result["missing_area_m2"] == 100


def test_water_excluded():

    result = analyze_gaez_cells(
        [make_cell(9, 0)],
        100,
    )

    assert result["water_area_m2"] == 100
    assert result["summary"] is None


def test_low_coverage_withheld():

    result = analyze_gaez_cells(
        [make_cell(area=30)],
        100,
    )

    assert result["status"] == "insufficient_coverage"
    assert result["publishable"] is False


def test_missing_area_not_renormalized():

    result = analyze_gaez_cells(
        [
            make_cell(4, 4389, 50, 0, 0),
            make_cell(0, -9, 50, 0, 1),
        ],
        100,
    )

    assert result["valid_area_fraction"] == 0.5
    assert result["summary"] is None


def test_inconsistent_source_encoding():

    result = analyze_gaez_cells(
        [make_cell(1, 2833)],
        100,
    )

    assert result["status"] == "inconsistent_encoding"
    assert result["publishable"] is False


def test_duplicate_cell_rejected():

    with pytest.raises(GAEZProcessingError):

        analyze_gaez_cells(
            [make_cell(), make_cell()],
            200,
        )


@pytest.mark.parametrize("value", [-10, 10001, float("nan"), 1.5])
def test_invalid_continuous_index(value):

    with pytest.raises(GAEZProcessingError):
        decode_index(value)


@pytest.mark.parametrize("value", [-1, 10, 4.5, True])
def test_invalid_class_code(value):

    with pytest.raises(GAEZProcessingError):
        decode_class(value)


def test_invalid_field_area():

    with pytest.raises(GAEZProcessingError):
        analyze_gaez_cells([], 0)


def test_excess_intersection_area():

    with pytest.raises(GAEZProcessingError):
        analyze_gaez_cells([make_cell(area=200)], 100)


def test_empty_raster_window():

    result = analyze_gaez_cells([], 100)

    assert result["status"] == "no_data"


def test_json_serializable_result():

    result = analyze_gaez_cells([make_cell()], 100)

    json.dumps(result, allow_nan=False)


def test_class_distribution():

    result = analyze_gaez_cells(
        [
            make_cell(4, 4389, 50, 0, 0),
            make_cell(5, 2833, 50, 0, 1),
        ],
        100,
    )

    assert len(result["class_distribution"]) == 2

    for item in result["class_distribution"]:
        assert item["field_coverage_percent"] == 50


def test_invalid_quality_threshold():

    with pytest.raises(GAEZProcessingError):

        analyze_gaez_cells(
            [make_cell()],
            100,
            minimum_valid_fraction=1.5,
        )
