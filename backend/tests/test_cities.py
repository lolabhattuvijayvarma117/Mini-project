from zoneinfo import ZoneInfo

from cities import CITIES, city_info


def test_every_city_has_valid_coordinates_and_timezone():
    assert len(CITIES) >= 80
    for name, (lat, lon, tz) in CITIES.items():
        assert -90 <= lat <= 90 and -180 <= lon <= 180, name
        ZoneInfo(tz)  # raises if the timezone name is unknown


def test_city_info_shape():
    info = city_info("Delhi")
    assert set(info) == {"display", "lat", "lon", "tz"}


def test_south_indian_cities_are_included():
    south = ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Tirunelveli",
             "Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kollam", "Kannur",
             "Bengaluru", "Mysuru", "Hubballi", "Mangaluru", "Udupi", "Belagavi",
             "Hyderabad", "Vijayawada", "Visakhapatnam", "Tirupati", "Guntur", "Warangal",
             "Puducherry", "Panaji", "Margao"]
    for name in south:
        assert name in CITIES, name
    assert sum(1 for n in CITIES if CITIES[n][2] == "Asia/Kolkata") >= 100
