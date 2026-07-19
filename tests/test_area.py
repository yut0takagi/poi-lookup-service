from app.area import filter_pois, haversine_m
from app.models import BBoxArea, CircleArea, CityArea, PrefectureArea


def test_haversine_one_degree_latitude_is_about_111km():
    d = haversine_m(0.0, 0.0, 1.0, 0.0)
    assert 110_000 < d < 112_000


def test_haversine_same_point_is_zero():
    assert haversine_m(35.0, 139.0, 35.0, 139.0) == 0.0


def test_filter_none_returns_all(poi_factory):
    pois = [poi_factory(place_id="a"), poi_factory(place_id="b")]
    assert filter_pois(pois, None) == pois


def test_bbox_keeps_inside_drops_outside(poi_factory):
    inside = poi_factory(place_id="in", lat=35.5, lng=139.5)
    outside = poi_factory(place_id="out", lat=43.0, lng=141.0)  # Hokkaido
    area = BBoxArea(type="bbox", min_lat=35.0, min_lng=139.0, max_lat=36.0, max_lng=140.0)
    result = filter_pois([inside, outside], area)
    assert [p.place_id for p in result] == ["in"]


def test_circle_keeps_within_radius(poi_factory):
    center = poi_factory(place_id="center", lat=35.6812, lng=139.7671)  # Tokyo station
    near = poi_factory(place_id="near", lat=35.6820, lng=139.7680)  # ~100m
    far = poi_factory(place_id="far", lat=35.7900, lng=139.7000)  # ~13km
    area = CircleArea(type="circle", lat=35.6812, lng=139.7671, radius_m=1000)
    result = filter_pois([center, near, far], area)
    ids = {p.place_id for p in result}
    assert ids == {"center", "near"}


def test_prefecture_matches_by_field(poi_factory):
    tokyo = poi_factory(place_id="t", prefecture="東京都")
    osaka = poi_factory(place_id="o", prefecture="大阪府", address="大阪府大阪市…")
    area = PrefectureArea(type="prefecture", value="東京都")
    result = filter_pois([tokyo, osaka], area)
    assert [p.place_id for p in result] == ["t"]


def test_prefecture_falls_back_to_address_substring(poi_factory):
    # prefecture field missing, but address carries it
    p = poi_factory(place_id="t", prefecture=None, address="東京都新宿区西新宿2-8-1")
    area = PrefectureArea(type="prefecture", value="東京都")
    assert len(filter_pois([p], area)) == 1


def test_city_matches(poi_factory):
    shibuya = poi_factory(place_id="s", city="渋谷区")
    shinjuku = poi_factory(place_id="n", city="新宿区", address="東京都新宿区…")
    area = CityArea(type="city", value="渋谷区")
    result = filter_pois([shibuya, shinjuku], area)
    assert [p.place_id for p in result] == ["s"]
