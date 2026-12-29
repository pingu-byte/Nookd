"""Get this book: store links, plus bookstores and libraries nearby."""

import re
from urllib.parse import quote, quote_plus

import streamlit as st

from services.i18n import t


def in_canada():
    return (st.context.locale or "").upper().endswith("-CA")


def book_query(book, isbn=None):
    """ISBN finds the exact edition; title + author is the fallback."""
    code = re.sub(r"[^0-9Xx]", "", isbn or "")
    if len(code) in (10, 13):
        return code
    return f'{book["title"]} {book.get("author") or ""}'.strip()


def store_urls(book, isbn=None, canada=False):
    amazon = "www.amazon.ca" if canada else "www.amazon.com"
    q = quote_plus(book_query(book, isbn))
    title = quote_plus(book_query(book))  # Kindle editions have their own ISBN
    stores = [
        ("Amazon", f"https://{amazon}/s?k={q}&i=stripbooks"),
        ("Kindle", f"https://{amazon}/s?k={title}&i=digital-text"),
    ]
    if canada:
        stores.append(("Indigo", f"https://www.indigo.ca/en-ca/search?q={q}"))
    else:
        stores += [
            ("Barnes & Noble", f"https://www.barnesandnoble.com/s/{quote(book_query(book, isbn), safe='')}"),
            ("Bookshop.org", f"https://bookshop.org/search?keywords={q}"),
        ]
    return stores


def _find_nearby(book, isbn):
    st.session_state["nearby_book"] = {
        "title": book["title"], "author": book.get("author") or "", "isbn": isbn,
    }
    st.session_state["main_tabs"] = t("📍 Nearby")


def buy_card(book, isbn, where):
    with st.container(border=True, key=f"buy_{where}"):
        st.markdown(f'<div class="card-head">{t("Get this book")}</div>', unsafe_allow_html=True)
        with st.container(horizontal=True, key=f"buylinks_{where}"):
            for name, url in store_urls(book, isbn, in_canada()):
                st.link_button(name, url)
        st.button(t("Find it in a store nearby"), key=f"buy_nearby_{where}",
                  icon=":material/map:", on_click=_find_nearby, args=(book, isbn))
