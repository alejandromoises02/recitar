"""La Trastienda: every show is a block of text, a photo and an "Entradas" button on the venue's home.
The fixture is that home as served on 2026-12-03 (26 shows), with its <script>, <style> and <svg>
elements removed to keep it small; the markup the scraper reads is untouched."""

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.scrapers.latrastienda import SITE, LayoutChangedError, parse_home, scrape

FIXTURES = Path(__file__).parent / "fixtures"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=BA)
FLYERS = "https://images.squarespace-cdn.com/content/v1/6951bc92b81db475273adcb8/"


def home() -> str:
    return (FIXTURES / "latrastienda_home.html").read_text(encoding="utf-8")


def by_prefix(events, prefix: str):
    return [e for e in events if e.id.startswith(prefix)]


def test_a_show_gives_its_title_date_time_venue_link_and_flyer():
    [event] = by_prefix(parse_home(home(), now=NOW), "latrastienda-corey-harris")
    assert event.id == "latrastienda-corey-harris-regresa-a-la-trastienda-un-viaje-a-las-raices-del-blues-20270116T2100"
    assert event.title == "Corey Harris Un viaje a las raíces del blues"
    assert event.venue == "La Trastienda"
    assert (event.city, event.region, event.country) == ("Buenos Aires", "AR-C", "AR")
    assert event.starts_at == datetime(2027, 1, 16, 21, 0, tzinfo=BA)
    assert event.time_known is True
    assert event.category == "concert"
    assert [(link.vendor, link.url) for link in event.ticket_links] == [
        ("Passline", "https://www.passline.com/eventos-ficha-dvm/corey-harris-regresa-a-la-trastienda-un-viaje-a-las-raices-del-blues"),
    ]
    assert event.source_url == SITE
    assert event.image_url == FLYERS + "c0d637f3-13f7-4cfc-98c7-cbb6fb43841c/COREY+HARRIS+FOTOS+PARA+WEB-100.jpg?format=1000w"
    assert event.image_origin == "source"


def test_every_upcoming_date_of_every_show_is_read():
    events = parse_home(home(), now=NOW)
    # 26 shows; Boite plays 4 nights, Lisandro Aristimuño and La Venganza 2 each; Boite's 2 December has passed.
    assert len(events) == 30
    assert len({e.id for e in events}) == 30
    assert len({e.source_url for e in events}) == 1


def test_each_ticket_seller_keeps_its_own_name():
    events = parse_home(home(), now=NOW)
    assert {e.ticket_links[0].vendor for e in events} == {"Passline", "Fever", "Alpogo"}
    [roberta] = by_prefix(events, "latrastienda-861643-")
    assert roberta.title == "Roberta Sá Brasil en Buenos Aires"
    assert [(link.vendor, link.url) for link in roberta.ticket_links] == [("Fever", "https://feverup.com/m/861643")]
    [kyuss] = by_prefix(events, "latrastienda-john-garcia")
    assert kyuss.ticket_links[0].vendor == "Alpogo"


def test_a_show_name_with_a_party_word_is_still_a_concert():
    # "Luana" / "La Noche Azul": the name of the show, not a party night.
    [luana] = by_prefix(parse_home(home(), now=NOW), "latrastienda-luana-")
    assert luana.category == "concert"


def test_a_tribute_is_a_tribute_whichever_line_says_it():
    page = home().replace("La Noche Azul", "Tributo a Soda Stereo")
    [luana] = by_prefix(parse_home(page, now=NOW), "latrastienda-luana-")
    assert luana.category == "tribute"


def test_a_party_named_in_its_headline_is_not_a_concert():
    page = home().replace("<strong>Luana&nbsp;", "<strong>Fiesta Bresh&nbsp;")
    [party] = by_prefix(parse_home(page, now=NOW), "latrastienda-luana-")
    assert party.category == "other"


def test_the_shop_link_is_not_a_show():
    assert not [e for e in parse_home(home(), now=NOW) if "tienda-la-trastienda" in e.ticket_links[0].url]


def test_two_days_on_one_line_and_two_lines_are_four_nights_at_the_same_time():
    early = datetime(2026, 12, 1, 12, 0, tzinfo=BA)
    boite = by_prefix(parse_home(home(), now=early), "latrastienda-boite-")
    assert [e.starts_at for e in boite] == [
        datetime(2026, 12, day, 20, 30, tzinfo=BA) for day in (2, 3, 16, 17)
    ]
    assert {e.title for e in boite} == {"Griselda Siciliani Carlos Casella Presentan: BOITE"}


def test_a_night_already_played_is_left_out():
    boite = by_prefix(parse_home(home(), now=NOW), "latrastienda-boite-")
    assert [e.starts_at.day for e in boite] == [3, 16, 17]


def test_abbreviated_months_and_notes_after_the_date_are_read():
    events = parse_home(home(), now=NOW)
    # "⟡ 9 de Dic (Agotado)" and "⟡23 de Dic (Nueva Func.)"
    assert [e.starts_at for e in by_prefix(events, "latrastienda-la-venganza-")] == [
        datetime(2026, 12, 9, 21, 0, tzinfo=BA), datetime(2026, 12, 23, 21, 0, tzinfo=BA),
    ]
    # "⟡ 19 de Dic . (Agotado)"
    [cafres] = by_prefix(events, "latrastienda-los-cafres-")
    assert cafres.starts_at == datetime(2026, 12, 19, 21, 0, tzinfo=BA)


def test_a_date_without_a_year_is_the_next_one_to_come():
    events = parse_home(home(), now=NOW)
    # "⟡11 de Noviembre", listed in December 2026: next November.
    [bonita] = by_prefix(events, "latrastienda-861168-")
    assert bonita.starts_at == datetime(2027, 11, 11, 21, 0, tzinfo=BA)


def test_a_date_that_just_passed_is_not_moved_to_next_year():
    # Two weeks after Boite's last night it is still a past show, not one for December 2027.
    later = datetime(2026, 12, 31, 12, 0, tzinfo=BA)
    assert by_prefix(parse_home(home(), now=later), "latrastienda-boite-") == []


def test_the_flyer_is_the_show_photo_not_the_venue_logo_on_top_of_it():
    events = parse_home(home(), now=NOW)
    assert not [e for e in events if "LOGO" in (e.image_url or "")]
    [boite] = by_prefix(events, "latrastienda-boite-")[:1]
    assert boite.image_url == FLYERS + "09718536-e8eb-4682-9911-024db66d4802/LP-Visiones_1080x1080+copy.png?format=1000w"


def test_a_show_without_a_readable_date_is_left_out_and_logged(caplog):
    page = home().replace("⟡10 de Diciembre", "⟡pronto")
    with caplog.at_level(logging.WARNING):
        events = parse_home(page, now=NOW)
    assert by_prefix(events, "latrastienda-luana-") == []
    assert "Luana" in caplog.text
    assert len(events) == 29


def test_a_show_without_an_hour_keeps_its_day_with_time_unknown():
    page = home().replace("•21:00 hs</strong>", "</strong>", 1)  # the first show at 21:00 is Lisandro Aristimuño
    events = by_prefix(parse_home(page, now=NOW), "latrastienda-lisandro-")
    assert [(e.starts_at, e.time_known) for e in events] == [
        (datetime(2026, 12, 4, tzinfo=BA), False), (datetime(2026, 12, 5, tzinfo=BA), False),
    ]


def test_a_home_without_ticket_buttons_fails_loudly():
    # A redesign must stop the run, not store zero shows (which would hide every show already stored).
    with pytest.raises(LayoutChangedError):
        parse_home("<html><body><p>Agenda</p></body></html>", now=NOW)


def test_scrape_reads_the_home_once():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, text=home())

    assert len(scrape(transport=httpx.MockTransport(handler), now=NOW)) == 30
    assert seen == [SITE]


def test_scrape_fails_loudly_when_the_home_fails():
    with pytest.raises(httpx.HTTPStatusError):
        scrape(transport=httpx.MockTransport(lambda request: httpx.Response(503)), now=NOW)
