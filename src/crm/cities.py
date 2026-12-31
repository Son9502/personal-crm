"""Type a city, get its time zone: looked up on this Mac, never online.

The list (data/cities.tsv.gz, rebuilt by ops/build-cities.py) is every place with a
population over 15,000, from GeoNames (geonames.org, CC BY 4.0): about 34,000 cities with
their region, country and IANA time zone. Nothing about who you know is sent anywhere.

"Portland" finds both Portlands (Oregon first: it's bigger); "Portland, Maine",
"Portland ME" or "Portland US" narrows it. Accents and case don't matter ("sao paulo").
"""

from __future__ import annotations

import gzip
import re
import unicodedata
from functools import lru_cache
from importlib import resources

from .errors import UserError

LIMIT = 8
DOMINANT = 20   # a city this many times bigger than another of its name is the one meant


def fold(text: str) -> str:
    """Lower case, no accents, punctuation as spaces: "São Paulo" -> "sao paulo"."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


@lru_cache(maxsize=1)
def _cities() -> list[dict]:
    raw = resources.files("crm").joinpath("data/cities.tsv.gz").read_bytes()
    out = []
    for line in gzip.decompress(raw).decode("utf-8").splitlines():
        name, ascii_name, region, region_code, country, cc, population, zone = line.split("\t")
        out.append({"city": name, "region": region, "country": country, "zone": zone,
                    "population": int(population),
                    "_names": {fold(name), fold(ascii_name)},
                    "_places": {fold(region), fold(region_code), fold(country), fold(cc)} - {""}})
    return out     # biggest first


def _label(c: dict) -> str:
    """ "Portland, Oregon, US"; the region left out when it's the city's own name."""
    parts = [c["city"]]
    if c["region"] and fold(c["region"]) != fold(c["city"]):
        parts.append(c["region"])
    parts.append(c["country"])
    return ", ".join(parts)


def _public(c: dict) -> dict:
    return {"city": c["city"], "region": c["region"], "country": c["country"], "zone": c["zone"],
            "label": _label(c), "population": c["population"]}


def _match(name: str, place: str) -> list[dict]:
    """Cities named `name` (exactly first, then starting with it), in `place` if given."""
    exact, starts = [], []
    for c in _cities():
        if place and not any(p == place or p.startswith(place) for p in c["_places"]):
            continue
        if name in c["_names"]:
            exact.append(c)
        elif any(n.startswith(name) for n in c["_names"]):
            starts.append(c)
    return exact + starts


def search(text: str, limit: int = LIMIT) -> list[dict]:
    """Cities for what was typed, best first: [{city, region, country, zone, label, population}].
    "City, Place" or "City Place" (a region, state code, country or country code) narrows
    it; the same city name twice in one zone (two suburbs) shows once."""
    query = fold(text)
    if len(query) < 2:
        return []
    tries = []
    if "," in text:
        head, _, tail = text.partition(",")
        tries.append((fold(head), fold(tail)))
    words = query.split()
    tries.append((query, ""))
    for cut in range(len(words) - 1, 0, -1):     # "portland maine": the last words as the place
        tries.append((" ".join(words[:cut]), " ".join(words[cut:])))
    for name, place in tries:
        if not name:
            continue
        hits = _match(name, place)
        if hits:
            seen, out = set(), []
            for c in hits:
                key = (fold(c["city"]), c["zone"], c["country"])
                if key not in seen:
                    seen.add(key)
                    out.append(_public(c))
                if len(out) >= limit:
                    break
            return out
    return []


def zone_for(text: str) -> dict:
    """The one city meant (for `crm contact zone Lisbon …`): the best match, if every other
    city of that name shares its time zone or is far smaller (Lagos, Nigeria over Lagos,
    Portugal; not Portland, Oregon over Portland, Maine). Otherwise a UserError naming
    the choices."""
    hits = search(text, limit=LIMIT)
    if not hits:
        raise UserError(f"No city called {text!r}: try a bigger city nearby, or a zone name like Europe/Lisbon")
    best = hits[0]
    if not fold(text).startswith(fold(best["city"])):     # "Port" alone isn't Port Harcourt
        raise UserError(f"No city called {text!r}. Did you mean "
                        + " or ".join(f'"{h["label"]}"' for h in hits[:3]) + "?")
    rivals = [h for h in hits[1:] if fold(h["city"]) == fold(best["city"]) and h["zone"] != best["zone"]
              and h["population"] * DOMINANT > best["population"]]
    if rivals:
        options = "; ".join(f'"{h["label"]}" ({h["zone"]})' for h in [best, *rivals][:4])
        raise UserError(f"More than one {best['city']}, in different time zones: say which, e.g. {options}")
    return best
