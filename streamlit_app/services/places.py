"""Bookstores and libraries near a point.

The places come from the app's Supabase Edge Function "nearby-bookstores",
which asks Google Places, so the Google key stays on the server.
"""

import json
from math import asin, cos, radians, sin, sqrt
from urllib.parse import quote, urlencode

import requests
import streamlit as st

from services import supa

GEOCODER_URL = "https://nominatim.openstreetmap.org/search"
RADIUS_M = 8000


@st.cache_data(ttl=24 * 3600, max_entries=500, show_spinner=False)
def find_place(text):
    """(lat, lng) of a city, address or ZIP code in the US or Canada, or None.
    Uses OpenStreetMap's free geocoder, so it needs no key."""
    r = requests.get(
        GEOCODER_URL,
        params={"q": text, "format": "jsonv2", "limit": 1, "countrycodes": "us,ca"},
        headers={"User-Agent": "NookdWebsite/1.0"}, timeout=10,
    )
    r.raise_for_status()
    found = r.json()
    return (float(found[0]["lat"]), float(found[0]["lon"])) if found else None


def distance_km(lat1, lng1, lat2, lng2):
    """Straight-line distance."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


def nearby(lat, lng):
    """Closest first. Each: id, name, address, lat, lng, mapsUrl, kind, km."""
    raw = supa.client().functions.invoke(
        "nearby-bookstores", {"body": {"lat": lat, "lng": lng, "radius": RADIUS_M}}
    )
    stores = json.loads(raw).get("stores") or []
    for s in stores:
        s["kind"] = s.get("kind") or "bookstore"
        s["km"] = distance_km(lat, lng, s["lat"], s["lng"])
    return sorted(stores, key=lambda s: s["km"])


def directions_url(store):
    return store.get("mapsUrl") or "https://www.google.com/maps/search/?" + urlencode(
        {"api": 1, "query": f'{store["lat"]},{store["lng"]}'}
    )


def stock_link(store, query):
    """(label, url) that shows whether this place has the book, or None."""
    if store["kind"] == "library":
        is_isbn = query.isalnum() and len(query) in (10, 13) and query[:9].isdigit()
        q = f"bn:{query}" if is_isbn else query
        return "Find in libraries", "https://search.worldcat.org/search?" + urlencode({"q": q})
    name, q = store["name"].lower(), quote(query, safe="")
    if "barnes" in name and "noble" in name:
        return "Check stock", f"https://www.barnesandnoble.com/s/{q}"
    if "indigo" in name or "chapters" in name or name.startswith("coles"):
        return "Check stock", f"https://www.indigo.ca/en-ca/search?q={q}"
    if "books-a-million" in name or "books a million" in name:
        return "Check stock", f"https://www.booksamillion.com/search?query={q}"
    return None
