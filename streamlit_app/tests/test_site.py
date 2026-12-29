"""Small pieces of the website that don't need Supabase or the internet."""

from components.buy_card import store_urls
from components.community import might_spoil
from services.auth import pack, unpack
from services.places import distance_km, stock_link

BOOK = {"title": "Dune", "author": "Frank Herbert"}


def test_session_cookie_round_trip_and_bad_cookie():
    assert unpack(pack("access", "refresh")) == ("access", "refresh")
    assert unpack("not a cookie") is None
    assert unpack("") is None


def test_stores_follow_the_country():
    us = dict(store_urls(BOOK, "978-0441013593"))
    canada = dict(store_urls(BOOK, None, canada=True))
    assert us["Amazon"] == "https://www.amazon.com/s?k=9780441013593&i=stripbooks"
    assert "Bookshop.org" in us and "Indigo" not in us
    assert canada["Indigo"].endswith("q=Dune+Frank+Herbert")
    assert "amazon.ca" in canada["Kindle"]


def test_stock_links():
    library = {"kind": "library", "name": "Main Library"}
    assert stock_link(library, "9780441013593")[1].endswith("q=bn%3A9780441013593")
    assert "barnesandnoble" in stock_link({"kind": "bookstore", "name": "Barnes & Noble"}, "Dune")[1]
    assert stock_link({"kind": "bookstore", "name": "The Corner Shop"}, "Dune") is None


def test_distance():
    assert round(distance_km(40.7484, -73.9857, 40.7532, -73.9822), 1) == 0.6


def test_spoiler_nudge():
    assert might_spoil("I cried when he dies")
    assert not might_spoil("Lovely, slow and warm")
