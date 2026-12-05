"""Scraper for Arena Sur (Av. Sáenz 459, Pompeya), from the venue's own site.

What 2026-12-05 showed:
- the home links one page per show at a one-segment path ending in "-arena-sur"
  ("/soen-buenos-aires-arena-sur"): 9 shows, 4 of them already played;
- each show page builds a schema.org MusicEvent in a script (it is not in a ld+json tag): name
  ("Soen en Arena Sur"), startDate with its offset, eventStatus (Guaco's is EventRescheduled, with
  previousStartDate), performer (one act, or a list for a festival), image (the Passline flyer) and
  offers.url (the Passline event);
- robots.txt only disallows the login redirects.
The home's cards are not used for dates: only some of them print one.
"""

import json
import logging
import re
import time
from datetime import datetime
from typing import Any, Callable
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from app.domain.event import Event, TicketLink
from app.scrapers.category import provisional_category
from app.scrapers.geo import CITY_OF_BUENOS_AIRES, city_name
from app.scrapers.images import first_image_url, source_image
from app.scrapers.text import clean_text

SITE = "https://arenasur.com/"
USER_AGENT = "recitAR-research/0.1"
VENUE = "Arena Sur"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
DELAY = 2.0
VENDORS = {"passline.com": "Passline"}

_log = logging.getLogger(__name__)

_SHOW_PATH = re.compile(r"^/[a-z0-9-]+-arena-sur$")
_EVENT_START = '{"@type":"MusicEvent"'
_VENUE_SUFFIX = re.compile(r"\s+en\s+arena\s+sur\s*$", re.I)
_LEFT_OUT = {"https://schema.org/EventCancelled", "https://schema.org/EventPostponed"}


class LayoutChangedError(RuntimeError):
    """No show found: the site changed. Stop rather than store none (that would hide every show)."""


def show_pages(home: str) -> list[str]:
    """The URL of every show page the home links, once each, in order."""
    found: dict[str, None] = {}
    for link in BeautifulSoup(home, "html.parser").find_all("a", href=True):
        url = urljoin(SITE, link["href"])
        parsed = urlparse(url)
        if parsed.netloc == urlparse(SITE).netloc and _SHOW_PATH.match(parsed.path):
            found.setdefault(f"{SITE}{parsed.path.lstrip('/')}")
    return list(found)


def _music_event(page: str) -> dict[str, Any] | None:
    start = page.find(_EVENT_START)
    if start < 0:
        return None
    try:
        event, _ = json.JSONDecoder().raw_decode(page, start)
    except json.JSONDecodeError:
        return None
    return event if isinstance(event, dict) else None


def _artist(performer: Any) -> str | None:
    """The act when there is one; a festival's list names no single artist."""
    if isinstance(performer, list):
        performer = performer[0] if len(performer) == 1 else None
    name = performer.get("name") if isinstance(performer, dict) else None
    return clean_text(name) if isinstance(name, str) and name.strip() else None


def _ticket_link(url: str, page_url: str) -> TicketLink:
    host = urlparse(url).netloc.removeprefix("www.") if url else ""
    if host in VENDORS:
        return TicketLink(vendor=VENDORS[host], url=url)
    return TicketLink(vendor=VENUE, url=url or page_url)


def parse_show(page: str, url: str, *, now: datetime) -> Event | None:
    """The show on its page, or None when it has passed, was cancelled or cannot be read."""
    data = _music_event(page)
    try:
        title = _VENUE_SUFFIX.sub("", clean_text(data["name"])) if data else ""
        starts_at = datetime.fromisoformat(data["startDate"]) if data else None
    except (KeyError, TypeError, ValueError):
        title, starts_at = "", None
    if data is None or not title or starts_at is None or starts_at.tzinfo is None:
        _log.warning("Arena Sur: no event on %s", url)
        return None
    if data.get("eventStatus") in _LEFT_OUT or starts_at < now:
        return None
    offers = data.get("offers") if isinstance(data.get("offers"), dict) else {}
    ticket_url = offers.get("url") if isinstance(offers.get("url"), str) else ""
    slug = urlparse(url).path.strip("/")
    return Event(
        id=f"arenasur-{slug}-{starts_at.astimezone(BA):%Y%m%dT%H%M}",
        category=provisional_category(title, starts_at.astimezone(BA)),
        title=title,
        artist=_artist(data.get("performer")),
        venue=VENUE,
        city=city_name(None, CITY_OF_BUENOS_AIRES),
        region=CITY_OF_BUENOS_AIRES,
        country="AR",
        starts_at=starts_at,
        ticket_links=[_ticket_link(ticket_url, url)],
        source_url=url,
        **source_image(first_image_url(data.get("image"))),
        updated_at=now,
    )


def scrape(
    transport: httpx.BaseTransport | None = None,
    now: datetime | None = None,
    delay: float = DELAY,
    sleep: Callable[[float], None] = time.sleep,
) -> list[Event]:
    """The home, then each show page, pausing `delay` seconds before each one. A home that fails or
    links no show stops the scrape (the runner reports it); a show page that fails leaves that show out."""
    now = now or datetime.now(tz=BA)
    events: list[Event] = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=25, transport=transport) as client:
        pages = show_pages(client.get(SITE).raise_for_status().text)
        if not pages:
            raise LayoutChangedError("Arena Sur's home links no show page")
        for url in pages:
            sleep(delay)
            try:
                response = client.get(url).raise_for_status()
            except httpx.HTTPError as error:
                _log.warning("Arena Sur: %s failed: %s", url, error)
                continue
            event = parse_show(response.text, url, now=now)
            if event is not None:
                events.append(event)
    return events
