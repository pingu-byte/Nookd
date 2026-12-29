"""One book's page: the same for a book on your shelf and a search result."""

import html

import streamlit as st

from components.buy_card import buy_card
from components.common import ICONS, stars
from components.community import SHELVES as COMMUNITY_SHELVES
from components.community import close_view, community_card, community_view, open_view
from components.notes import notes_section
from components.progress import progress
from components.star_input import star_input

from services import db
from services.book_details import get_description, get_details
from services.i18n import t
from services.ratings import public_rating


def open_book(book):
    """Button callback: show this book's page on My Bookshelf."""
    close_view("shelf")
    st.session_state["open_book"] = dict(book)


def close_book():
    st.session_state["open_book"] = None


def _set_shelf(book, entry, status):
    if entry:
        db.move_book(entry, status)
        st.session_state["flash"] = t("Moved to {shelf}", shelf=t(status))
    else:
        db.add_book(book, status)
        st.session_state["flash"] = t("Added “{title}” to {shelf}", title=book["title"], shelf=t(status))


def _remove(entry):
    db.delete_book(entry["id"])
    st.session_state["flash"] = t("Removed from your shelves.")


def _your_shelf(book, entry, where):
    """Pick a shelf, rate it, or remove it."""
    with st.container(border=True, key=f"bpshelf_{where}"):
        st.markdown(f'<div class="card-head">{t("On your shelf") if entry else t("Add to a shelf")}</div>',
                    unsafe_allow_html=True)
        with st.container(horizontal=True, key=f"bpshelves_{where}"):
            for status in db.STATUSES:
                current = bool(entry) and entry["status"] == status
                st.button(f"{ICONS[status]} {t(status)}" + ("  ✓" if current else ""),
                          key=f"bp{'on' if current else 'to'}_{status}_{where}",
                          disabled=current, on_click=_set_shelf, args=(book, entry, status))
        if entry and entry["status"] in db.RATED_SHELVES:
            current = entry["rating"]
            st.caption(t("Your rating: {r}", r=f"{current:g} ★" if current else t("not rated yet")))
            picked = star_input(current, key=f"bp_rating_{where}_{entry['id']}", size=34, align="left")
            if picked is not None and picked != current:
                db.rate_book(entry, float(picked))
                st.rerun()
        if entry:
            st.button(t("Remove"), key=f"bp_remove_{where}", icon=":material/delete:",
                      type="tertiary", on_click=_remove, args=(entry,))


def _facts(book, details):
    rows = [
        (t("Published"), details.get("published") or book.get("year")),
        (t("Publisher"), details.get("publisher")),
        (t("Pages"), book.get("pages") or details.get("pages")),
        (t("Language"), (details.get("language") or "").upper()),
        ("ISBN", details.get("isbn")),
    ]
    body = "".join(
        f"<div><b>{label}</b><span>{html.escape(str(value))}</span></div>"
        for label, value in rows if value
    )
    tags = "".join(f'<span class="tag">{html.escape(s)}</span>' for s in details.get("subjects") or ())
    st.markdown(f'<div class="facts">{body}</div><div class="tags">{tags}</div>', unsafe_allow_html=True)


def book_page(book, on_back, where, back_label=None):
    """`where` is the tab it's shown in, so two open books never clash."""
    entry = db.entry_for(book["olid"])
    book = {**book, **(entry or {})}

    if open_view(where):
        if entry and entry["status"] in COMMUNITY_SHELVES:
            community_view(entry, where)
            return
        close_view(where)

    st.button(back_label or t("← Back"), key=f"book_page_back_{where}", on_click=on_back)
    with st.spinner(t("Loading details...")):
        details = get_details(book)

    # ---- Cover banner ----
    if book.get("cover_url"):
        cover_html = f'<img src="{html.escape(book["cover_url"])}" alt="">'
    else:
        cover_html = '<div class="bp-nocover">📘</div>'
    st.markdown(f'<div class="bp-hero">{cover_html}</div>', unsafe_allow_html=True)

    # ---- Title, author, meta ----
    meta = " · ".join(
        x for x in [
            str(book["year"]) if book.get("year") else "",
            t("{n} pages", n=book["pages"]) if book.get("pages") else "",
        ] if x
    )
    st.markdown(
        f'<div class="bp-title">{html.escape(book["title"])}</div>'
        + (f'<div class="bp-meta">{html.escape(details["subtitle"])}</div>' if details.get("subtitle") else "")
        + f'<div class="bp-author">{t("by {author}", author=html.escape(book["author"] or t("Unknown author")))}</div>'
        + (f'<div class="bp-meta">{meta}</div>' if meta else ""),
        unsafe_allow_html=True,
    )

    # ---- Public rating ----
    with st.spinner(t("Loading ratings...")):
        rating = public_rating(book["olid"], book["title"], book["author"])
    if rating:
        n = rating["count"]
        line = (
            f'{stars(rating["average"])} <b>{rating["average"]:.2f}</b> · '
            + t(
                "{n} ratings on {source}" if n != 1 else "{n} rating on {source}",
                n=f"{n:,}",
                source=rating["source"],
            )
        )
    else:
        line = t("No public ratings yet")
    st.markdown(f'<div class="bp-rating">{line}</div>', unsafe_allow_html=True)

    st.markdown('<hr class="bp-rule">', unsafe_allow_html=True)

    _your_shelf(book, entry, where)

    if entry and entry["status"] == "Reading":
        with st.container(border=True, key=f"bpprogress_{where}"):
            st.markdown(f'<div class="card-head">{t("Reading progress")}</div>', unsafe_allow_html=True)
            progress(entry, f"page_{where}")

    if entry:
        notes_section(entry, where)

    # Only for books you might still buy
    if not entry or entry["status"] == "Want to read":
        buy_card(book, details.get("isbn"), where)

    # ---- Description ----
    st.markdown(f"#### {t('About this book')}")
    with st.spinner(t("Loading description...")):
        description = get_description(book)
    if description:
        st.markdown(description.replace("$", "\\$"))
    else:
        st.caption(t("No description available for this book."))
    _facts(book, details)

    if entry and entry["status"] in COMMUNITY_SHELVES:
        community_card(where)
