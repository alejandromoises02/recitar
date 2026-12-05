"""Arena Sur: the home links to one page per show, and each page builds a schema.org MusicEvent in a
script. The fixtures are the home and its 9 show pages as served on 2026-12-05, with their <style>
and <svg> elements removed to keep them small; the markup and scripts the scraper reads are untouched."""

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.scrapers.arenasur import SITE, LayoutChangedError, parse_show, scrape, show_pages

FIXTURES = Path(__file__).parent / "fixtures" / "arenasur"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=BA)
SHOWS = [
    "el-cuarto-soda-arena-sur", "fiesta-rock-del-pais-arena-sur", "gackt-buenos-aires-arena-sur",
    "guaco-buenos-aires-arena-sur", "la-mississippi-arena-sur", "myrath-buenos-aires-arena-sur",
    "pena-la-practica-folklorica-arena-sur", "populus-fest-riddim-arena-sur", "soen-buenos-aires-arena-sur",
]


def page(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")


def site(request: httpx.Request) -> httpx.Response:
    path = request.url.path.strip("/") or "home"
    file = FIXTURES / f"{path}.html"
    return httpx.Response(200, text=file.read_text(encoding="utf-8")) if file.exists() else httpx.Response(404)


def test_the_home_links_every_show_page_once_and_nothing_else():
    assert sorted(show_pages(page("home"))) == [f"{SITE}{name}" for name in SHOWS]


def test_a_show_gives_its_title_artist_date_venue_link_and_flyer():
    url = f"{SITE}soen-buenos-aires-arena-sur"
    event = parse_show(page("soen-buenos-aires-arena-sur"), url, now=NOW)
    assert event is not None
    assert event.id == "arenasur-soen-buenos-aires-arena-sur-20270504T2000"
    assert event.title == "Soen"
    assert event.artist == "Soen"
    assert event.venue == "Arena Sur"
    assert (event.city, event.region, event.country) == ("Buenos Aires", "AR-C", "AR")
    assert event.starts_at == datetime(2027, 5, 4, 20, 0, tzinfo=BA)
    assert event.time_known is True
    assert event.category == "concert"
    assert [(link.vendor, link.url) for link in event.ticket_links] == [
        ("Passline", "https://www.passline.com/eventos/soen-regresa-a-la-argentina"),
    ]
    assert event.source_url == url
    assert event.image_url == "https://imagenes.passline.com/eventos/-776237-rec.jpg"
    assert event.image_origin == "source"


def test_the_venue_name_is_taken_off_the_title():
    event = parse_show(page("gackt-buenos-aires-arena-sur"), f"{SITE}gackt-buenos-aires-arena-sur", now=NOW)
    assert event is not None and event.title == "Gackt en Buenos Aires"


def test_a_show_with_several_acts_names_no_single_artist():
    early = datetime(2026, 11, 1, 12, 0, tzinfo=BA)
    party = parse_show(page("fiesta-rock-del-pais-arena-sur"), f"{SITE}fiesta-rock-del-pais-arena-sur", now=early)
    assert party is not None
    assert party.artist is None
    assert party.category == "other"  # "Fiesta Rock del País"


def test_a_rescheduled_show_is_listed_on_its_new_date():
    event = parse_show(page("guaco-buenos-aires-arena-sur"), f"{SITE}guaco-buenos-aires-arena-sur", now=NOW)
    assert event is not None and event.starts_at == datetime(2026, 12, 19, 20, 0, tzinfo=BA)


def test_a_cancelled_show_is_left_out():
    cancelled = page("soen-buenos-aires-arena-sur").replace("EventScheduled", "EventCancelled")
    assert parse_show(cancelled, f"{SITE}soen-buenos-aires-arena-sur", now=NOW) is None


def test_a_show_already_played_is_left_out():
    assert parse_show(page("la-mississippi-arena-sur"), f"{SITE}la-mississippi-arena-sur", now=NOW) is None


def test_a_page_without_its_event_is_left_out_and_logged(caplog):
    with caplog.at_level(logging.WARNING):
        assert parse_show("<html><h1>Soen</h1></html>", f"{SITE}soen-buenos-aires-arena-sur", now=NOW) is None
    assert "soen-buenos-aires-arena-sur" in caplog.text


def test_scrape_reads_the_home_and_each_show_page_and_keeps_the_upcoming_ones():
    seen: list[str] = []
    pauses: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return site(request)

    events = scrape(transport=httpx.MockTransport(handler), now=NOW, sleep=pauses.append)
    # On 5 December: Myrath, El Cuarto Soda, Guaco, Soen and Gackt; the 4 November shows have passed.
    assert sorted(e.title for e in events) == ["El Cuarto Soda", "Gackt en Buenos Aires", "Guaco", "Myrath en Buenos Aires", "Soen"]
    assert seen[0] == SITE and sorted(seen[1:]) == [f"{SITE}{name}" for name in SHOWS]
    assert pauses == [2.0] * len(SHOWS)


def test_a_show_page_that_fails_leaves_only_that_show_out():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/soen-buenos-aires-arena-sur":
            return httpx.Response(503)
        return site(request)

    events = scrape(transport=httpx.MockTransport(handler), now=NOW, sleep=lambda _: None)
    assert "Soen" not in {e.title for e in events} and len(events) == 4


def test_a_home_without_show_links_fails_loudly():
    # A redesign must stop the run, not store zero shows (which would hide every show already stored).
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html><a href='/prensa'>Prensa</a></html>"))
    with pytest.raises(LayoutChangedError):
        scrape(transport=transport, now=NOW, sleep=lambda _: None)


def test_scrape_fails_loudly_when_the_home_fails():
    with pytest.raises(httpx.HTTPStatusError):
        scrape(transport=httpx.MockTransport(lambda request: httpx.Response(503)), now=NOW, sleep=lambda _: None)
