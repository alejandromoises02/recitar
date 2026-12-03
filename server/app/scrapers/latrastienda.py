"""Scraper for La Trastienda (Balcarce 460, San Telmo), from the listing on its own home page.

The site is a Squarespace page laid out by hand. What 2026-12-03 showed:
- every show is a run of blocks ending in an "Entradas" button: a text block, the show's photo and
  the venue's logo laid over it (the same image in every show); 26 shows, no page of its own for any;
- the text block gives the title in headings (h2/h3, one line each: "Corey Harris", "Un viaje a las
  raíces del blues"), then one "⟡" line per date and one line with the hour ("•21:00 hs");
- a date line has no year and may hold two days or a note: "⟡2 y 3 de Diciembre",
  "⟡ 9 de Dic (Agotado)", "⟡ 19 de Dic . (Agotado)", "⟡4 de Dic (Nueva Func.)";
- the buttons lead to Passline (17), Fever (8, the "Brasil en Buenos Aires" series) and Alpogo (1);
  one more button, to the venue's shop, is not a show;
- robots.txt disallows `?format=json` (Squarespace's JSON view), so the page itself is read.
A date without a year is the next time that day comes, except a day that passed less than
JUST_PASSED ago, which is a show already played (a venue keeps a show listed for some days after it).
Days of one show are listed in order, so a day that would fall after a later-listed one has passed.
The kind of show is read from the title as for other sources, except that a party word below the
first line names the show and does not make it a party (see _category).
"""

import logging
import re
from collections import Counter
from datetime import date, datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup, Tag

from app.domain.event import Event, EventCategory, TicketLink
from app.scrapers.category import is_tribute, provisional_category
from app.scrapers.geo import CITY_OF_BUENOS_AIRES, city_name, plain
from app.scrapers.images import source_image
from app.scrapers.text import clean_text

SITE = "https://www.latrastienda.com/"
USER_AGENT = "recitAR-research/0.1"
VENUE = "La Trastienda"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
JUST_PASSED = timedelta(days=21)
FLYER_WIDTH = "1000w"  # Squarespace serves any image resized with ?format=<width>
DECORATION_USES = 3  # an image in this many shows or more is the logo, not a show's photo
VENDORS = {"passline.com": "Passline", "feverup.com": "Fever", "alpogo.com": "Alpogo"}

_log = logging.getLogger(__name__)

_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
# "2 y 3 de diciembre", "9 de dic", "19 de dic ." on plain text: the days, then the month's first letters.
_DAYS_OF_MONTH = re.compile(r"((?:\d{1,2}\s*(?:,|y)\s*)*\d{1,2})\s+de\s+([a-z]{3})[a-z]*\b")
_HOUR = re.compile(r"\b(\d{1,2})[:.](\d{2})\s*hs\b")


class LayoutChangedError(RuntimeError):
    """No show found: the page changed. Stop rather than store none (that would hide every show)."""


def _ticket_button(block: Tag) -> str | None:
    """The ticket link of a block that is an "Entradas" button to a ticket seller, else None."""
    if "button-block" not in (block.find(class_="sqs-block") or block).get("class", []):
        return None
    link = block.find("a", href=True)
    if link is None or "entradas" not in plain(link.get_text()):
        return None
    host = urlparse(link["href"]).netloc.removeprefix("www.")
    return link["href"] if host and host != urlparse(SITE).netloc.removeprefix("www.") else None


def _image(block: Tag) -> str | None:
    img = block.find("img")
    url = img and (img.get("data-src") or img.get("src"))
    return url.split("?", 1)[0] if isinstance(url, str) and url.startswith("https://") else None


def _cards(page: str) -> list[tuple[str, Tag | None, list[str]]]:
    """(ticket link, text block, image URLs) of each show, in page order."""
    blocks = BeautifulSoup(page, "html.parser").select("div.fe-block")
    cards: list[tuple[str, Tag | None, list[str]]] = []
    text: Tag | None = None
    images: list[str] = []
    for block in blocks:
        if block.find(class_="button-block") is not None:
            link = _ticket_button(block)
            if link is not None:
                cards.append((link, text, images))
            text, images = None, []
        elif (image := _image(block)) is not None:
            images.append(image)
        elif block.get_text(strip=True):
            text = block
    return cards


def _flyer(images: list[str], uses: Counter[str]) -> str | None:
    photos = [url for url in images if uses[url] < DECORATION_USES]
    return f"{photos[-1]}?format={FLYER_WIDTH}" if photos else None


def _resolve(day: int, month: int, today: date) -> date | None:
    try:
        when = date(today.year, month, day)
        if when < today - JUST_PASSED:
            when = date(today.year + 1, month, day)
    except ValueError:
        return None
    return when


def _days(lines: list[str], today: date) -> list[date] | None:
    """Every day of the "⟡" lines, in order; None when a line cannot be read."""
    days: list[date] = []
    for line in lines:
        found = _DAYS_OF_MONTH.findall(plain(line))
        if not found:
            return None
        for numbers, month in found:
            if month not in _MONTHS:
                return None
            for number in re.findall(r"\d{1,2}", numbers):
                when = _resolve(int(number), _MONTHS[month], today)
                if when is None:
                    return None
                days.append(when)
    # A day moved to next year but listed before a later one of this year was in fact played.
    kept: list[date] = []
    for when in reversed(days):
        if not kept or when <= kept[-1]:
            kept.append(when)
    return list(reversed(kept))


def _category(title: str, headline: str, starts_at: datetime) -> EventCategory:
    """A tribute by any line of the title; a party only by its first line, the act: the lines below
    name the show ("Luana" / "La Noche Azul"), and their party words do not make it a party."""
    return "tribute" if is_tribute(title) else provisional_category(headline, starts_at)


def _ticket_link(url: str) -> TicketLink:
    host = urlparse(url).netloc.removeprefix("www.")
    return TicketLink(vendor=VENDORS.get(host, VENUE), url=url)


def _events(link: str, text: Tag, flyer: str | None, now: datetime) -> list[Event]:
    headings = [clean_text(h.get_text(" ")) for h in text.find_all(["h1", "h2", "h3", "h4"])]
    title = clean_text(" ".join(headings))
    lines = [clean_text(p.get_text(" ")) for p in text.find_all("p")]
    days = _days([line for line in lines if "⟡" in line], now.date())
    if not title or not days:
        _log.warning("La Trastienda: no date for %r (%s)", title or "untitled", link)
        return []
    hour = next((m for line in lines if (m := _HOUR.search(plain(line)))), None)
    slug = urlparse(link).path.rstrip("/").rsplit("/", 1)[-1]
    events: list[Event] = []
    for day in days:
        clock = (int(hour.group(1)), int(hour.group(2))) if hour else (0, 0)
        starts_at = datetime(day.year, day.month, day.day, *clock, tzinfo=BA)
        if (starts_at < now) if hour else (day < now.date()):
            continue
        events.append(Event(
            id=f"latrastienda-{slug}-{starts_at:%Y%m%dT%H%M}",
            category=_category(title, headings[0], starts_at),
            title=title,
            venue=VENUE,
            city=city_name(None, CITY_OF_BUENOS_AIRES),
            region=CITY_OF_BUENOS_AIRES,
            country="AR",
            starts_at=starts_at,
            time_known=hour is not None,
            ticket_links=[_ticket_link(link)],
            source_url=SITE,
            **source_image(flyer),
            updated_at=now,
        ))
    return events


def parse_home(page: str, *, now: datetime) -> list[Event]:
    """One event per upcoming date of every show on the home. A show whose dates cannot be read is
    left out and logged: a wrong date would send people to the venue on the wrong night."""
    cards = _cards(page)
    if not cards:
        raise LayoutChangedError("La Trastienda's home has no ticket buttons")
    uses = Counter(url for _, _, images in cards for url in set(images))
    events: list[Event] = []
    for link, text, images in cards:
        if text is None:
            _log.warning("La Trastienda: no text for %s", link)
            continue
        events.extend(_events(link, text, _flyer(images, uses), now))
    return events


def scrape(transport: httpx.BaseTransport | None = None, now: datetime | None = None) -> list[Event]:
    """One request for every show. A failed home stops the scrape (the runner reports it)."""
    now = now or datetime.now(tz=BA)
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=25, transport=transport) as client:
        page = client.get(SITE).raise_for_status().text
    return parse_home(page, now=now)
