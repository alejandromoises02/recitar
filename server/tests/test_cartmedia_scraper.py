"""C Art Media: its own site (a single-page app) reads every show from one JSON endpoint. The fixture
is that endpoint's real answer, captured whole on 2026-11-28 (27 published events)."""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.scrapers.cartmedia import EVENTS_URL, parse_events, scrape

FIXTURES = Path(__file__).parent / "fixtures"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=BA)


def answer() -> dict:
    return json.loads((FIXTURES / "cartmedia_events.json").read_text(encoding="utf-8"))


def items() -> list[dict]:
    return json.loads(answer()["body"])["events"]


def wrapped(events: list[dict]) -> dict:
    """The endpoint's envelope around `events`, as the real answer has it."""
    envelope = answer()
    body = json.loads(envelope["body"])
    body["events"] = events
    return {**envelope, "body": json.dumps(body)}


def one(event_id: int, **changes: object) -> dict:
    [item] = [e for e in items() if e["id"] == event_id]
    return wrapped([{**item, **changes}])


def by_id(events, prefix: str):
    return [e for e in events if e.id.startswith(prefix)]


def test_a_concert_gives_its_date_time_venue_link_and_flyer():
    [event] = parse_events(one(781), now=NOW)  # Bandalos Chinos
    assert event.id == "cartmedia-781-20261213T1900"
    assert event.title == "BANDALOS CHINOS"
    assert event.venue == "C Art Media"
    assert (event.city, event.region, event.country) == ("Buenos Aires", "AR-C", "AR")
    assert event.starts_at == datetime(2026, 12, 13, 19, 0, tzinfo=BA)
    assert event.time_known is True
    assert event.category == "concert"
    assert [(link.vendor, str(link.url)) for link in event.ticket_links] == [
        ("Passline", "https://www.passline.com/eventos/bandalos-chinos-chau-2026"),
    ]
    assert event.source_url == "https://www.ccomplejoartmedia.com.ar/events/781/"
    assert event.image_url == "https://centroc.s3.amazonaws.com/1791897745724-09656fb9a85814ad2dcc23f8ca179df1.jpg"
    assert event.image_origin == "source"


def test_every_published_upcoming_event_is_read():
    events = parse_events(answer(), now=NOW)
    # 27 published events, 2 of them with a second date; none has started at NOW.
    assert len(events) == 29
    assert len({e.id for e in events}) == 29


def test_a_second_date_is_its_own_event_at_the_same_time():
    events = parse_events(one(776), now=NOW)  # El Kuelgue, 5 and 6 December
    assert [e.id for e in events] == ["cartmedia-776-20261205T1900", "cartmedia-776-20261206T1900"]
    assert {str(e.ticket_links[0].url) for e in events} == {"https://www.passline.com/passlink/daf0IB3iZ_ad0L9GKCalWQ"}


def test_an_empty_second_date_adds_nothing():
    assert len(parse_events(one(781, day2da=""), now=NOW)) == 1
    assert len(parse_events(one(781, day2da=None), now=NOW)) == 1


def test_the_kind_of_event_sets_its_category():
    events = parse_events(answer(), now=NOW)
    assert by_id(events, "cartmedia-791-")[0].category == "party"  # Polenta, a Fiestas night
    assert by_id(events, "cartmedia-775-")[0].category == "concert"  # Hansori Stage, Festivales
    assert by_id(events, "cartmedia-788-")[0].category == "concert"  # Fabricaton, Gratis: by its title


def test_a_tribute_listed_as_a_concert_is_still_a_tribute():
    [event] = parse_events(one(781, title="TRIBUTO A SODA STEREO"), now=NOW)
    assert event.category == "tribute"


def test_an_hour_after_midnight_belongs_to_the_next_day():
    [party] = parse_events(one(689), now=NOW)  # C Baila, Saturday 28 at "00"
    assert party.starts_at == datetime(2026, 11, 29, 0, 0, tzinfo=BA)


def test_an_hour_with_minutes_keeps_them():
    [party] = parse_events(one(791), now=NOW)  # Polenta, "23:59"
    assert party.starts_at == datetime(2026, 12, 11, 23, 59, tzinfo=BA)


def test_an_event_without_an_hour_keeps_its_day_with_time_unknown():
    [event] = parse_events(one(781, hs=""), now=NOW)
    assert event.starts_at == datetime(2026, 12, 13, 0, 0, tzinfo=BA)
    assert event.time_known is False


def test_each_ticket_seller_keeps_its_own_name():
    events = parse_events(answer(), now=NOW)
    [six_sex] = by_id(events, "cartmedia-772-")
    assert [(link.vendor, str(link.url)) for link in six_sex.ticket_links] == [
        ("Enigma Tickets", "https://www.enigmatickets.com/event/57e6a8b8-26b7-4871-a92f-70dc6b67827d"),
    ]
    vendors = {e.ticket_links[0].vendor for e in events}
    assert vendors == {"Passline", "All Access", "Enigma Tickets"}


def test_without_a_ticket_link_the_venue_page_is_the_link():
    [event] = parse_events(one(781, linkPago=""), now=NOW)
    assert [(link.vendor, str(link.url)) for link in event.ticket_links] == [
        ("C Art Media", "https://www.ccomplejoartmedia.com.ar/events/781/"),
    ]


def test_a_flyer_name_with_a_no_break_space_is_encoded_so_the_image_loads():
    [event] = parse_events(one(689), now=NOW)  # its file name has "p.\xa0m."
    assert event.image_url == "https://centroc.s3.amazonaws.com/55923445728173954113112026040058p.%C2%A0m..jpg"


def test_the_banner_image_is_used_when_there_is_no_agenda_image():
    [event] = parse_events(one(689, imgAgenda=None), now=NOW)
    assert event.image_url == "https://centroc.s3.amazonaws.com/77088508590458820901072026030943p.%C2%A0m..jpg"


def test_an_event_without_images_has_none():
    # The site then builds ".../null", which S3 answers with a file: it must not become the image.
    [event] = parse_events(one(781, img=None, imgAgenda=None), now=NOW)
    assert (event.image_url, event.image_origin) == (None, None)


def test_unpublished_and_past_events_are_left_out():
    assert parse_events(one(781, Publicado="no"), now=NOW) == []
    assert parse_events(one(781), now=datetime(2026, 12, 14, 12, 0, tzinfo=BA)) == []


def test_a_day_only_event_stays_listed_on_its_whole_day():
    afternoon = datetime(2026, 12, 13, 15, 0, tzinfo=BA)
    assert len(parse_events(one(781, hs=""), now=afternoon)) == 1


def test_scrape_reads_the_endpoint_once():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json=answer())

    events = scrape(transport=httpx.MockTransport(handler), now=NOW)
    assert seen == [EVENTS_URL]
    assert len(events) == 29


def test_scrape_fails_loudly_when_the_endpoint_fails():
    transport = httpx.MockTransport(lambda request: httpx.Response(502))
    with pytest.raises(httpx.HTTPStatusError):
        scrape(transport=transport, now=NOW)


def test_scrape_fails_loudly_when_the_answer_is_not_the_expected_shape():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"statusCode": 200, "body": "{}"}))
    with pytest.raises(ValueError, match="events"):
        scrape(transport=transport, now=NOW)
