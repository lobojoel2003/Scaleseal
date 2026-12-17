from scaleseal_pipeline.models import StoreRef
from scaleseal_pipeline.normalize import (
    display_name,
    normalize_state,
    normalize_street,
    normalize_zip,
    slugify,
    split_store_name,
    store_id_for,
    store_match_key,
)


def test_normalize_state_accepts_codes_and_names():
    assert normalize_state("nc") == "NC"
    assert normalize_state("North Carolina") == "NC"
    assert normalize_state(" wisconsin ") == "WI"
    assert normalize_state("N.C.") == "NC"
    assert normalize_state("Narnia") is None
    assert normalize_state("") is None


def test_normalize_zip_restores_leading_zeros_and_drops_plus4():
    assert normalize_zip("02139") == "02139"
    assert normalize_zip(2139) == "02139"
    assert normalize_zip("2139.0") == "02139"
    assert normalize_zip("27601-1234") == "27601"
    assert normalize_zip("not a zip") is None
    assert normalize_zip(None) is None


def test_street_variants_reduce_to_the_same_key():
    variants = [
        "123 North Main Street, Suite B",
        "123 N MAIN ST",
        "123 N. Main St.",
        "123 north main street #4",
    ]
    assert len({normalize_street(v) for v in variants}) == 1
    assert normalize_street("123 N MAIN ST") == "123 N MAIN ST"


def test_highways_are_normalized():
    assert normalize_street("4410 US Highway 70") == normalize_street("4410 Hwy 70")
    assert normalize_street("10 NC Hwy 55 West") == "10 HWY 55 W"


def test_split_store_name_finds_chain_and_number():
    assert split_store_name("DOLLAR GENERAL STORE #12345") == ("Dollar General", "12345")
    assert split_store_name("Food Lion 1234") == ("Food Lion", "1234")
    assert split_store_name("LOWE'S HOME CENTERS #0599") == ("Lowe's", "599")
    assert split_store_name("Bluebird Market") == (None, None)
    assert split_store_name("7-Eleven #35512") == ("7-Eleven", "35512")


def test_match_key_prefers_address():
    a = StoreRef(name="DOLLAR GENERAL #1", state="NC", address="12 W Main Street", zip="27601")
    b = StoreRef(name="Dollar General Store 0001", state="NC", address="12 West Main St.", zip="27601-0001")
    assert store_match_key(a) == store_match_key(b)
    assert store_id_for(store_match_key(a)) == store_id_for(store_match_key(b))
    assert len(store_id_for(store_match_key(a))) == 12


def test_match_key_without_address_uses_city_name_and_number():
    a = StoreRef(name="Family Dollar #10213", state="NC", city="Graham")
    b = StoreRef(name="FAMILY DOLLAR STORE #10213", state="NC", city="GRAHAM")
    c = StoreRef(name="Family Dollar #99", state="NC", city="Graham")
    assert store_match_key(a) == store_match_key(b)
    assert store_match_key(a) != store_match_key(c)


def test_display_name_and_slug():
    assert display_name("DOLLAR GENERAL #123") == "Dollar General #123"
    assert display_name("Bluebird Market") == "Bluebird Market"
    assert display_name("CVS PHARMACY OF NORTH HILLS") == "CVS Pharmacy of North Hills"
    assert slugify("Lowe's Home Center #12") == "lowe-s-home-center-12"
