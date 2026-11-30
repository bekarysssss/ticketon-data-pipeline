import json

from src.scraper import build_row, normalize_event_url, parse_event_jsonld

EVENT = {
    "@context": "https://schema.org", "@type": "MusicEvent", "name": "Fixture Fest",
    "startDate": "2026-12-13T17:00:00+05:00", "endDate": "2026-12-13T19:00:00+05:00",
    "location": {"@type": "Place", "name": "Hall", "address": {"addressLocality": "Алматы", "streetAddress": "St 1"}},
    "offers": [{"price": "9000.00", "priceCurrency": "KZT", "availability": "https://schema.org/InStock"},
               {"price": "5000.00", "priceCurrency": "KZT"}],
    "performer": {"name": "A"}, "image": "https://x/y.png",
}
CRUMBS = {"@type": "BreadcrumbList", "itemListElement": []}


def test_url_normalisation():
    assert normalize_event_url("/concerts/event/abc?utm_source=x", "concerts") == (
        "abc", "https://ticketon.kz/concerts/event/abc", "concerts")
    assert normalize_event_url("/event/abc", "sports")[2] == "sports"
    assert normalize_event_url("/promo/abc", "concerts") is None
    assert normalize_event_url("/cinema/event/abc", "concerts") is None


def test_jsonld_selection_skips_breadcrumbs():
    node = parse_event_jsonld([json.dumps(CRUMBS), json.dumps(EVENT)])
    assert node["name"] == "Fixture Fest"
    assert parse_event_jsonld([json.dumps(CRUMBS), "not json"]) is None


def test_row_uses_lowest_price_and_handles_missing():
    row = build_row("abc", "https://ticketon.kz/concerts/event/abc", "concerts", EVENT, None)
    assert row["price"] == 5000.0 and row["city"] == "Алматы" and row["source"] == "jsonld"
    no_offer = dict(EVENT, offers=None)
    assert build_row("a", "u", "c", no_offer, None)["price"] is None
    assert build_row("a", "u", "c", None, "Only title")["source"] == "dom"
