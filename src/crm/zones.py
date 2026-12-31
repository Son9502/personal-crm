"""Time zones to offer for a contact: the ones for their number's country, then a short
list of common ones with readable names. Any other IANA name still works (the full list
is one click away in the web app); this only keeps the choice short.

A number from your own country (CRM_DEFAULT_COUNTRY) gets no suggestion: most people
there share your time, and the app doesn't guess between, say, US Eastern and Pacific.
"""

from __future__ import annotations

from .chatdb import default_country, normalize_handle
from .errors import UserError

# Calling code -> its time zones, most populous first, with a short readable name.
COUNTRY_ZONES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "1": ("US / Canada", [("America/New_York", "New York (US Eastern)"),
                          ("America/Chicago", "Chicago (US Central)"),
                          ("America/Denver", "Denver (US Mountain)"),
                          ("America/Phoenix", "Phoenix (Arizona)"),
                          ("America/Los_Angeles", "Los Angeles (US Pacific)"),
                          ("America/Anchorage", "Anchorage (Alaska)"),
                          ("Pacific/Honolulu", "Honolulu (Hawaii)"),
                          ("America/Toronto", "Toronto"), ("America/Vancouver", "Vancouver"),
                          ("America/Puerto_Rico", "Puerto Rico")]),
    "7": ("Russia", [("Europe/Moscow", "Moscow")]),
    "20": ("Egypt", [("Africa/Cairo", "Cairo")]),
    "27": ("South Africa", [("Africa/Johannesburg", "Johannesburg")]),
    "30": ("Greece", [("Europe/Athens", "Athens")]),
    "31": ("Netherlands", [("Europe/Amsterdam", "Amsterdam")]),
    "32": ("Belgium", [("Europe/Brussels", "Brussels")]),
    "33": ("France", [("Europe/Paris", "Paris")]),
    "34": ("Spain", [("Europe/Madrid", "Madrid"), ("Atlantic/Canary", "Canary Islands")]),
    "39": ("Italy", [("Europe/Rome", "Rome")]),
    "41": ("Switzerland", [("Europe/Zurich", "Zurich")]),
    "43": ("Austria", [("Europe/Vienna", "Vienna")]),
    "44": ("UK", [("Europe/London", "London")]),
    "45": ("Denmark", [("Europe/Copenhagen", "Copenhagen")]),
    "46": ("Sweden", [("Europe/Stockholm", "Stockholm")]),
    "47": ("Norway", [("Europe/Oslo", "Oslo")]),
    "48": ("Poland", [("Europe/Warsaw", "Warsaw")]),
    "49": ("Germany", [("Europe/Berlin", "Berlin")]),
    "51": ("Peru", [("America/Lima", "Lima")]),
    "52": ("Mexico", [("America/Mexico_City", "Mexico City"), ("America/Tijuana", "Tijuana"),
                      ("America/Cancun", "Cancún")]),
    "54": ("Argentina", [("America/Argentina/Buenos_Aires", "Buenos Aires")]),
    "55": ("Brazil", [("America/Sao_Paulo", "São Paulo"), ("America/Manaus", "Manaus")]),
    "56": ("Chile", [("America/Santiago", "Santiago")]),
    "57": ("Colombia", [("America/Bogota", "Bogotá")]),
    "60": ("Malaysia", [("Asia/Kuala_Lumpur", "Kuala Lumpur")]),
    "61": ("Australia", [("Australia/Sydney", "Sydney / Melbourne"), ("Australia/Brisbane", "Brisbane"),
                         ("Australia/Adelaide", "Adelaide"), ("Australia/Perth", "Perth")]),
    "62": ("Indonesia", [("Asia/Jakarta", "Jakarta"), ("Asia/Makassar", "Bali")]),
    "63": ("Philippines", [("Asia/Manila", "Manila")]),
    "64": ("New Zealand", [("Pacific/Auckland", "Auckland")]),
    "65": ("Singapore", [("Asia/Singapore", "Singapore")]),
    "66": ("Thailand", [("Asia/Bangkok", "Bangkok")]),
    "81": ("Japan", [("Asia/Tokyo", "Tokyo")]),
    "82": ("South Korea", [("Asia/Seoul", "Seoul")]),
    "84": ("Vietnam", [("Asia/Ho_Chi_Minh", "Ho Chi Minh City")]),
    "86": ("China", [("Asia/Shanghai", "Beijing / Shanghai")]),
    "90": ("Turkey", [("Europe/Istanbul", "Istanbul")]),
    "91": ("India", [("Asia/Kolkata", "India")]),
    "92": ("Pakistan", [("Asia/Karachi", "Karachi")]),
    "212": ("Morocco", [("Africa/Casablanca", "Casablanca")]),
    "233": ("Ghana", [("Africa/Accra", "Accra")]),
    "234": ("Nigeria", [("Africa/Lagos", "Lagos")]),
    "254": ("Kenya", [("Africa/Nairobi", "Nairobi")]),
    "351": ("Portugal", [("Europe/Lisbon", "Lisbon")]),
    "353": ("Ireland", [("Europe/Dublin", "Dublin")]),
    "358": ("Finland", [("Europe/Helsinki", "Helsinki")]),
    "852": ("Hong Kong", [("Asia/Hong_Kong", "Hong Kong")]),
    "880": ("Bangladesh", [("Asia/Dhaka", "Dhaka")]),
    "886": ("Taiwan", [("Asia/Taipei", "Taipei")]),
    "966": ("Saudi Arabia", [("Asia/Riyadh", "Riyadh")]),
    "971": ("UAE", [("Asia/Dubai", "Dubai")]),
    "972": ("Israel", [("Asia/Jerusalem", "Jerusalem")]),
}

# The short list, west to east.
COMMON: list[tuple[str, str]] = [
    ("Pacific/Honolulu", "Honolulu (Hawaii)"), ("America/Anchorage", "Anchorage (Alaska)"),
    ("America/Los_Angeles", "Los Angeles (US Pacific)"), ("America/Denver", "Denver (US Mountain)"),
    ("America/Phoenix", "Phoenix (Arizona)"), ("America/Chicago", "Chicago (US Central)"),
    ("America/Mexico_City", "Mexico City"), ("America/New_York", "New York (US Eastern)"),
    ("America/Toronto", "Toronto"), ("America/Bogota", "Bogotá"), ("America/Sao_Paulo", "São Paulo"),
    ("America/Argentina/Buenos_Aires", "Buenos Aires"), ("Europe/London", "London"),
    ("Europe/Dublin", "Dublin"), ("Europe/Lisbon", "Lisbon"), ("Africa/Lagos", "Lagos"),
    ("Europe/Paris", "Paris"), ("Europe/Berlin", "Berlin"), ("Europe/Madrid", "Madrid"),
    ("Europe/Rome", "Rome"), ("Africa/Johannesburg", "Johannesburg"), ("Africa/Cairo", "Cairo"),
    ("Europe/Athens", "Athens"), ("Africa/Nairobi", "Nairobi"), ("Europe/Istanbul", "Istanbul"),
    ("Europe/Moscow", "Moscow"), ("Asia/Dubai", "Dubai"), ("Asia/Karachi", "Karachi"),
    ("Asia/Kolkata", "India"), ("Asia/Bangkok", "Bangkok"), ("Asia/Singapore", "Singapore"),
    ("Asia/Shanghai", "Beijing / Shanghai"), ("Asia/Hong_Kong", "Hong Kong"), ("Asia/Manila", "Manila"),
    ("Asia/Seoul", "Seoul"), ("Asia/Tokyo", "Tokyo"), ("Australia/Sydney", "Sydney / Melbourne"),
    ("Pacific/Auckland", "Auckland"),
]


def country_of(handle: str) -> str | None:
    """A number's calling code ("44" for +44 7700 900123), or None (an email, a short code,
    a number we can't place)."""
    key = normalize_handle(handle)
    if not key.startswith("+"):
        return None
    digits = key[1:]
    for size in (3, 2, 1):   # calling codes never overlap: try the longest first
        if digits[:size] in COUNTRY_ZONES:
            return digits[:size]
    return None


def suggest(handles) -> dict | None:
    """For a contact without a time zone whose number is from another country: that
    country and its zones. None if every number is from your country (or unknown)."""
    mine = default_country()
    for h in handles:
        cc = country_of(h)
        if cc and cc != mine:
            country, zones = COUNTRY_ZONES[cc]
            return {"code": cc, "country": country,
                    "zones": [{"zone": z, "label": label} for z, label in zones]}
    return None


def choices(handles) -> dict:
    """What the time zone box offers: their number's country's zones (if it isn't yours)
    and the common ones."""
    return {"suggested": suggest(handles),
            "common": [{"zone": z, "label": label} for z, label in COMMON]}


def fill_plan(conn) -> dict:
    """People with no time zone whose main number is from another country. Countries with
    one time zone can be set for them safely ("fill": [{id, name, handle, country, zone,
    label}]); countries with several need you to pick ("choose": [{id, name, handle,
    country}]). Only the main number counts: it's where their messages go. Archived
    contacts and group chats are left out."""
    mine = default_country()
    fill, choose = [], []
    for r in conn.execute("""SELECT id, name, handle FROM contacts
                             WHERE timezone IS NULL AND kind = 'person' AND archived_at IS NULL
                             ORDER BY name COLLATE NOCASE"""):
        cc = country_of(r["handle"])
        if not cc or cc == mine:
            continue
        country, zones = COUNTRY_ZONES[cc]
        row = {"id": r["id"], "name": r["name"], "handle": r["handle"], "country": country}
        if len(zones) == 1:
            fill.append({**row, "zone": zones[0][0], "label": zones[0][1]})
        else:
            choose.append({**row, "code": cc})
    # The same people by country, with its zones: pick one for a group at once.
    countries: dict[str, dict] = {}
    for r in choose:
        c = countries.setdefault(r["code"], {
            "code": r["code"], "country": r["country"], "people": [],
            "zones": [{"zone": z, "label": label} for z, label in COUNTRY_ZONES[r["code"]][1]]})
        c["people"].append({"id": r["id"], "name": r["name"], "handle": r["handle"]})
    return {"fill": fill, "choose": choose,
            "countries": sorted(countries.values(), key=lambda c: (-len(c["people"]), c["country"]))}


def describe(zone: str, now=None) -> str:
    """"America/New_York UTC-5 (12:31 there)": the zone, its offset now (summer time
    included) and the time there, 24-hour. Just the name for a zone we can't find."""
    from datetime import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        there = (now or datetime.now().astimezone()).astimezone(ZoneInfo(zone))
    except (ZoneInfoNotFoundError, ValueError):
        return zone
    minutes = int(there.utcoffset().total_seconds() // 60)
    sign, minutes = ("-" if minutes < 0 else "+"), abs(minutes)
    offset = "UTC" if not minutes else f"UTC{sign}{minutes // 60}" + (f":{minutes % 60:02d}" if minutes % 60 else "")
    return f"{zone} {offset} ({there:%H:%M} there)"


def resolve(text: str) -> tuple[str, str | None]:
    """What was typed where a time zone goes, as (zone, city): a zone name
    ("Europe/Lisbon", None), a city ("Europe/Lisbon", "Lisbon, Portugal": cities.py, on
    this Mac), or "" / "none" ("", None: no time zone). A UserError if it's neither, or
    a city name in more than one time zone ("Portland": say which)."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    name = (text or "").strip()
    if name.lower() in ("", "none"):
        return "", None
    if "/" in name or name.upper() == "UTC":
        try:
            ZoneInfo(name)
            return name, None
        except (ZoneInfoNotFoundError, ValueError):
            raise UserError(f"Unknown time zone {name!r}: use a name like America/New_York, or a city") from None
    from . import cities
    hit = cities.zone_for(name)
    return hit["zone"], hit["label"]


def common() -> list[dict]:
    """The short list of zones, west to east, for a time zone box."""
    return [{"zone": z, "label": label} for z, label in COMMON]


def set_zone(conn, ids, zone: str, *, replace: bool = True) -> dict:
    """One time zone ("" = none: your daily run time) for these contacts. People who
    already have one keep it unless `replace` (picking people by hand replaces).
    Unknown ids and zones are refused before anything changes. Returns {set, kept, zone}."""
    from . import manage
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise UserError("Pick who first")
    stored = manage._check_timezone(zone or "")
    rows = [manage.get_contact(conn, i) for i in ids]
    changed = kept = 0
    for c in rows:
        if c["timezone"] and not replace:
            kept += 1
        elif c["timezone"] != stored:
            conn.execute("UPDATE contacts SET timezone = ? WHERE id = ?", (stored, c["id"]))
            changed += 1
    conn.commit()
    return {"set": changed, "kept": kept, "zone": stored}


def set_zone_for_tag(conn, tag: str, zone: str, *, replace: bool = False, contact_ids=None) -> dict:
    """set_zone for everyone with a tag (keeping their own unless `replace`), or only the
    members in `contact_ids` (always set: you picked them)."""
    from . import tags
    people = [c["id"] for c in tags.members(conn, tag)]
    if contact_ids is not None:
        if missing := set(contact_ids) - set(people):
            raise UserError(f"#{min(missing)} isn't in {tags.get(conn, tag)['name']}")
        return set_zone(conn, contact_ids, zone, replace=True)
    if not people:
        raise UserError(f"Nobody has the tag {tags.get(conn, tag)['name']}")
    return set_zone(conn, people, zone, replace=replace)


def fill(conn, ids=None) -> int:
    """Set the time zone fill_plan suggests, for everyone in it or only these ids. Anyone
    not in the plan (a time zone set meanwhile, a country with several) is left alone.
    Returns how many were set."""
    wanted = None if ids is None else set(ids)
    done = 0
    for r in fill_plan(conn)["fill"]:
        if wanted is None or r["id"] in wanted:
            done += conn.execute("UPDATE contacts SET timezone = ? WHERE id = ? AND timezone IS NULL",
                                 (r["zone"], r["id"])).rowcount
    conn.commit()
    return done
