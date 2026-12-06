import pytest

from nzpower.nztm import to_latlon


def test_false_origin_is_the_central_meridian_on_the_equator():
    lat, lon = to_latlon(1_600_000, 10_000_000)
    assert lat == pytest.approx(0, abs=1e-9)
    assert lon == pytest.approx(173, abs=1e-9)


@pytest.mark.parametrize(
    ("easting", "northing", "lat", "lon"),
    [
        (1790105, 5842869, -37.55, 175.15),  # Huntly power station (EMI node HLY2201)
        (1153098, 4943235, -45.52, 167.28),  # Manapouri power station (MAN2201)
        (1247069, 4830103, -46.59, 168.39),  # Tiwai Point smelter (TWI2201)
    ],
)
def test_known_grid_nodes(easting, northing, lat, lon):
    got_lat, got_lon = to_latlon(easting, northing)
    assert got_lat == pytest.approx(lat, abs=0.02)
    assert got_lon == pytest.approx(lon, abs=0.02)
