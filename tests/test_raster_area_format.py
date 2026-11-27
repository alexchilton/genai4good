"""raster area unit/format on invented values (no Test material): the Context's area convention must reach the fact
line, and a question that names its own unit must win over it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import raster


CTX_KM = ("Select native cells by their centres within the supplied boundary, excluding nodata 0. Areas mean WGS84 "
          "geodesic cell areas. Round areas to 0.1 km² and shares to 0.01 percentage points.")


def test_context_area_unit_is_used_when_the_question_names_none():
    assert raster.area_style("How much of the mapped part is woodland?", CTX_KM)[0] == "km²"


def test_question_unit_wins_over_the_context():
    assert raster.area_style("What is the woodland area in hectares?", CTX_KM)[0] == "ha"
    assert raster.area_style("What is the woodland area in square metres?", CTX_KM)[0] == "m²"


def test_km2_is_not_read_as_m2():
    # 'km²' contains the characters 'm²': the square-metre test must not fire on it
    assert raster.area_style("Give the woodland area in km².", CTX_KM) == ("km²", 2)
    assert raster.area_style("Give the woodland area in km2.", CTX_KM) == ("km²", 2)


def test_no_convention_keeps_the_old_hectare_default():
    assert raster.area_style("How much of the mapped part is woodland?", "")[0] == "ha"


def test_no_convention_and_no_unit_still_prints_two_decimals():
    A, B = raster.area_format("How much of the mapped part is woodland?", "")
    assert A(1_234_500) == "123.45 ha"
    assert B(1_234_500) == " = 1.23 km²"


def test_named_class_gets_both_units_and_the_context_unit_leads():
    A, B = raster.area_format("Which class covers most of the mapped part?", CTX_KM)
    assert A(1_234_500_000) == "1,234.50 km²"
    assert B(1_234_500_000) == " = 123,450.00 ha"


def test_hectares_asked_gives_hectares_first():
    A, B = raster.area_format("Give the area in hectares.", "")
    assert A(1_234_500) == "123.45 ha"
    assert B(1_234_500) == " = 1.23 km²"


def test_cover_states_the_zone_area_in_the_context_unit():
    shapely = pytest.importorskip("shapely.geometry")
    pytest.importorskip("geopandas")
    g = shapely.box(0, 0, 1000, 1000)                      # 1,000,000 m² planar
    assert "1.00 km²" in raster._cover(g, None, 250_000, "km²", 2)
    assert "100.00 ha" in raster._cover(g, None, 250_000)
