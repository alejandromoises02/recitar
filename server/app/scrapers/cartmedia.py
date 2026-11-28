"""Scraper for C Art Media (Av. Corrientes 6271, Chacarita), from the endpoint its own site reads.

The site (ccomplejoartmedia.com.ar) is a single-page app; every show it lists comes from one GET to
an AWS API Gateway endpoint. What 2026-11-28 showed:
- the answer is {"statusCode": 200, "body": "<JSON text>"}; the body holds "events", 27 of them,
  each with "Publicado" ("si"), "title", "subTitle", "day" (the show's calendar day written as UTC
  midnight), "day2da" (a second day, or null or ""), "hs" (an hour: "19", "13", "00", or "23:59"),
  "type" ("Recitales", "Fiestas", "Festivales", "Gratis"), "linkPago" (the ticket page: Passline,
  All Access or Enigma), "img" and "imgAgenda" (file names in the centroc S3 bucket, or null);
- 21 of 27 events say "19": it may be when doors open rather than when the act starts;
- some file names hold a no-break space ("p.\\xa0m..jpg"): S3 serves them only percent-encoded;
- with no image the site builds ".../null", which S3 answers with a file, so it is never used;
- the site's robots.txt disallows /api/ on its own domain; this endpoint is on another host. The user
  chose to read it anyway on 2026-11-28, at one request per run.
An hour before 06 is read as after midnight: a party listed on Saturday at "00" starts Sunday 00:00.
"""

import json
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import httpx

from app.domain.event import Event, EventCategory, TicketLink
from app.scrapers.category import provisional_category
from app.scrapers.geo import CITY_OF_BUENOS_AIRES, city_name
from app.scrapers.images import source_image
from app.scrapers.text import clean_text

EVENTS_URL = "https://ojtwazeqh7.execute-api.us-east-1.amazonaws.com/prod/events"
SITE = "https://www.ccomplejoartmedia.com.ar"
IMAGES = "https://centroc.s3.amazonaws.com/"
USER_AGENT = "recitAR-research/0.1"
VENUE = "C Art Media"
BA = ZoneInfo("America/Argentina/Buenos_Aires")
AFTER_MIDNIGHT_UNTIL = 6  # an hour below this belongs to the night of the day before
VENDORS = {
    "passline.com": "Passline",
    "allaccess.com.ar": "All Access",
    "enigmatickets.com": "Enigma Tickets",
}


def _events_in(answer: dict[str, Any]) -> list[dict[str, Any]]:
    body = answer.get("body")
    body = json.loads(body) if isinstance(body, str) else body
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list):
        raise ValueError("C Art Media answered without an events list")
    return events


def _clock(hours: str) -> tuple[int, int] | None:
    """("19" -> 19:00, "23:59" -> 23:59); None when there is no hour."""
    parts = hours.strip().split(":")
    if not parts[0].isdigit() or (len(parts) > 1 and not parts[1].isdigit()):
        return None
    return int(parts[0]), int(parts[1]) if len(parts) > 1 else 0


def _starts(day: str, hours: str) -> tuple[datetime, bool]:
    when = date.fromisoformat(day[:10])
    clock = _clock(hours)
    if clock is None:
        return datetime(when.year, when.month, when.day, tzinfo=BA), False
    if clock[0] < AFTER_MIDNIGHT_UNTIL:
        when += timedelta(days=1)
    return datetime(when.year, when.month, when.day, *clock, tzinfo=BA), True


def _days(item: dict[str, Any]) -> list[str]:
    return [day for day in (item.get("day"), item.get("day2da")) if isinstance(day, str) and day]


def _category(kind: str, title: str, starts_at: datetime) -> EventCategory:
    if kind == "Fiestas":
        return "party"
    if kind == "Festivales":
        return "concert"
    return provisional_category(title, starts_at)


def _ticket_link(url: str, page: str) -> TicketLink:
    host = urlparse(url).netloc.removeprefix("www.") if url else ""
    if host in VENDORS:
        return TicketLink(vendor=VENDORS[host], url=url)
    return TicketLink(vendor=VENUE, url=url or page)


def _image(item: dict[str, Any]) -> str | None:
    """The agenda flyer, else the banner; file names are percent-encoded (see the module docstring)."""
    for name in (item.get("imgAgenda"), item.get("img")):
        if isinstance(name, str) and name:
            return IMAGES + quote(name)
    return None


def parse_events(answer: dict[str, Any], *, now: datetime) -> list[Event]:
    """One event per published date that has not started yet (a day without an hour lasts the whole day)."""
    events: list[Event] = []
    for item in _events_in(answer):
        title = clean_text(item.get("title") or "")
        if item.get("Publicado") != "si" or not title:
            continue
        page = f"{SITE}/events/{item['id']}/"
        for day in _days(item):
            starts_at, time_known = _starts(day, item.get("hs") or "")
            if (starts_at < now) if time_known else (starts_at.date() < now.date()):
                continue
            events.append(Event(
                id=f"cartmedia-{item['id']}-{starts_at:%Y%m%dT%H%M}",
                category=_category(item.get("type") or "", title, starts_at),
                title=title,
                venue=VENUE,
                city=city_name(None, CITY_OF_BUENOS_AIRES),
                region=CITY_OF_BUENOS_AIRES,
                country="AR",
                starts_at=starts_at,
                time_known=time_known,
                ticket_links=[_ticket_link(item.get("linkPago") or "", page)],
                source_url=page,
                **source_image(_image(item)),
                updated_at=now,
            ))
    return events


def scrape(transport: httpx.BaseTransport | None = None, now: datetime | None = None) -> list[Event]:
    """One request for every show. A failed or malformed answer stops the scrape (the runner reports it)."""
    now = now or datetime.now(tz=BA)
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=25, transport=transport) as client:
        answer = client.get(EVENTS_URL).raise_for_status().json()
    return parse_events(answer, now=now)
