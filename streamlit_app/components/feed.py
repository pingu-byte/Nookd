"""For you, as a feed: grouped sections of recommended books.

Sections: Top picks, "Because you liked <book>", "More by <author>",
"More in <genre>" and New authors, ranked like in the phone app.

Under 8 ratings there's a "Rate more books" card instead.

The feed is kept in session_state, so adding or rating a book updates its
card in place instead of reshuffling the whole feed. "Refresh picks" builds
a new feed from your latest shelf, ratings and notes.
"""

import hashlib
import html

import streamlit as st

from components.book_page import book_page
from components.common import ICONS, cover
from components.community import close_view
from components.star_input import star_input
from services import db, supa
from services.i18n import t
from services.recommend import rated_count, recommend
from services.taste_model import MIN_RATINGS


def _slug(book):
    return hashlib.md5(book["olid"].encode()).hexdigest()[:12]


def _load_feed():
    """(sections, info), built once and kept until Refresh picks."""
    if "feed" not in st.session_state:
        with st.spinner(t("Finding books you might like... The first time takes a little longer.")):
            st.session_state["feed"] = recommend(supa.client(), db.list_books(), db.note_counts())
    return st.session_state["feed"]


def refresh_feed():
    st.session_state.pop("feed", None)


def open_feed_book(book):
    close_view("feed")
    st.session_state["feed_open"] = book


def close_feed_book():
    st.session_state.pop("feed_open", None)


# ---------- Shelf actions ----------

def _set_shelf(book, status):
    row = db.entry_for(book["olid"])
    if row is None:
        db.add_book(book, status)
        st.session_state["flash"] = t("Added “{title}” to {shelf}", title=book["title"], shelf=t(status))
    elif row["status"] != status:
        db.move_book(row, status)
        st.session_state["flash"] = t("Moved to {shelf}", shelf=t(status))


def _rate(book, rating):
    """Rating a book you haven't finished puts it on Read (like marking it read)."""
    row = db.entry_for(book["olid"])
    if row is None:
        db.add_book(book, "Read")
    elif rating and row["status"] not in db.RATED_SHELVES:
        db.move_book(row, "Read")
    db.rate_book(db.entry_for(book["olid"]), rating)


# ---------- UI ----------

def _header(kind, label):
    hl = f'<span class="feed-hl">{html.escape(label)}</span>'
    text = {
        "top": t("Top picks for you"),
        "because": t("Because you liked {title}", title=hl),
        "discover": t("New authors for you"),
        "subject": t("More in {subject}", subject=hl),
        "author": t("More by {author}", author=hl),
    }.get(kind, t("More picks for you"))
    st.markdown(f'<div class="feed-head">{text}</div>', unsafe_allow_html=True)


def feed_card(book, row):
    """One book: cover | title, author, predicted rating, shelf button, stars."""
    slug = _slug(book)
    c1, c2 = st.columns([1, 3], gap="medium")

    with c1:
        cover(book.get("cover_url"))

    with c2:
        st.button(book["title"], key=f"feedtitle_{slug}", on_click=open_feed_book, args=(book,))
        st.markdown(
            f'<div class="feed-author">{html.escape(t("by {author}", author=book.get("author") or t("Unknown author")))}</div>',
            unsafe_allow_html=True,
        )
        if book.get("predicted") is not None:
            st.markdown(
                f'<div class="feed-predicted">{t("You might rate it ★ {stars:.1f}", stars=book["predicted"])}</div>',
                unsafe_allow_html=True,
            )

        # Shelf button: main part adds to Want to read, ▾ lists the other shelves
        status = row["status"] if row else None
        with st.container(horizontal=True, gap=None, key=f"feedshelf_{slug}"):
            if status:
                st.button(f"✓ {t(status)}", key=f"feedon_{slug}")
            else:
                st.button(t("Want to read"), key=f"feedadd_{slug}",
                          on_click=_set_shelf, args=(book, "Want to read"))
            with st.popover(" ", key=f"feedmore_{slug}"):
                for s in db.STATUSES:
                    st.button(
                        f"{ICONS.get(s, '')} {t(s)}" + ("  ✓" if s == status else ""),
                        key=f"feedpick_{s}_{slug}",
                        on_click=_set_shelf, args=(book, s),
                        disabled=s == status,
                        use_container_width=True,
                    )

        # Inline rating
        current = float((row or {}).get("rating") or 0)
        with st.container(horizontal=True, vertical_alignment="center", key=f"feedrate_{slug}"):
            st.markdown(f'<span class="feed-rate-label">{t("Rate this book:")}</span>', unsafe_allow_html=True)
            picked = star_input(current, key=f"feedstars_{slug}", size=22, align="left")
        if picked is not None and picked != current:
            _rate(book, float(picked))
            st.session_state["flash"] = (
                t("Rated “{title}” {stars} ★", title=book["title"], stars=f"{picked:g}") if picked
                else t("Rating cleared")
            )
            st.rerun()


def _how_picked(info):
    with st.expander(t("How these are picked")):
        if "loo_mae" in info:
            st.caption(t(
                "Ranked by a model trained on your {n} ratings (typical error ±{mae:.1f}★).",
                n=info["n_rated"], mae=info["loo_mae"],
            ))
            st.caption(t(
                "Ridge regression on 384-dim text embeddings · {n} rated books · α = {alpha:.3g}",
                n=info["n_rated"], alpha=info["alpha"],
            ))
            st.caption(t(
                "Leave-one-out error: {mae:.2f}★ (always guessing your average: {base:.2f}★)",
                mae=info["loo_mae"], base=info["baseline_mae"],
            ))
        else:
            st.caption(t("Ranked by similarity. Predicted ratings appear once they beat a simple guess."))
        st.caption(t("Authors and genres you rate highly, and books you write notes in, count a little extra."))


def _go_rate():
    st.session_state["open_book"] = None
    st.session_state["open_shelf"] = "Read"
    st.session_state["main_tabs"] = t("📚 My Bookshelf")


def _rate_more_card(rated):
    with st.container(border=True, key="rate_more"):
        st.markdown(
            f'<div class="rate-more"><div class="rate-icon">✨</div>'
            f'<div class="card-title">{t("Rate more books")}</div>'
            f'<div>{t("Rate books you have read, and picks made for your taste will show up here.")}</div>'
            f'<div class="pbar"><div style="width:{rated / MIN_RATINGS * 100:.0f}%"></div></div>'
            f'<div class="meta">{rated} / {MIN_RATINGS}</div></div>',
            unsafe_allow_html=True,
        )
        with st.container(horizontal=True, horizontal_alignment="center", key="rate_more_btn"):
            st.button(t("Rate books"), key="go_rate", icon=":material/star:", on_click=_go_rate)


def recs_tab():
    with st.container(key="feed"):
        opened = st.session_state.get("feed_open")
        if opened:
            book_page(opened, close_feed_book, "feed", t("← Back to For you"))
            return

        rated = rated_count(db.list_books())
        if rated < MIN_RATINGS:
            refresh_feed()
            _rate_more_card(rated)
            return

        try:
            sections, info = _load_feed()
        except Exception as error:
            print(f"For you failed: {error!r}")
            st.info(t("Could not load picks for you."))
            st.button(t("Try again"), key="feed_retry", on_click=refresh_feed)
            return
        if not sections:
            st.info(t("No new recommendations right now."))
            st.button(t("Try again"), key="feed_retry", on_click=refresh_feed)
            return

        shelf = {b["olid"]: b for b in db.list_books()}
        for i, (kind, label, books) in enumerate(sections):
            with st.container(border=True, key=f"feedsec_{i}"):
                _header(kind, label)
                for j, book in enumerate(books):
                    if j:
                        st.markdown('<hr class="feed-rule">', unsafe_allow_html=True)
                    feed_card(book, shelf.get(book["olid"]))

        with st.container(horizontal=True, horizontal_alignment="center", key="feed_foot"):
            st.button(t("↻ Refresh picks"), key="feed_refresh", on_click=refresh_feed)
        _how_picked(info)
