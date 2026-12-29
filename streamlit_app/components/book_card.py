"""One book on an open shelf: tap it to open its page; ⋮ moves or removes it."""

import html

import streamlit as st

from components.book_page import open_book
from components.common import ICONS, cover
from components.progress import progress
from components.star_input import star_input
from services import db
from services.i18n import t


def _move(book, status):
    db.move_book(book, status)
    st.session_state["flash"] = t("Moved to {shelf}", shelf=t(status))


def _remove(book):
    db.delete_book(book["id"])
    st.session_state["flash"] = t("Removed “{title}”.", title=book["title"])


def shelf_menu(book, where):
    """⋮ with the other shelves and Remove."""
    with st.popover("⋮", key=f"shelfmenu_{where}_{book['id']}", help=t("Move or remove")):
        for status in db.STATUSES:
            if status != book["status"]:
                st.button(f"{ICONS[status]} {t(status)}", key=f"menu_{status}_{where}_{book['id']}",
                          on_click=_move, args=(book, status), use_container_width=True)
        st.button(f"🗑️ {t('Remove')}", key=f"menu_remove_{where}_{book['id']}",
                  on_click=_remove, args=(book,), use_container_width=True)


def book_card(book, where="shelf"):
    with st.container(border=True, key=f"bookcard_{where}_{book['id']}"):
        # Cover + title area: clicking anywhere on it opens the book page
        head = st.container(key=f"bookhead_{where}_{book['id']}")
        head.button(" ", key=f"bookbtn_{where}_{book['id']}", on_click=open_book, args=(book,))
        c1, c2 = head.columns([1, 3])
        with c1:
            cover(book["cover_url"])
        with c2:
            st.markdown(
                f'<div class="card-title">{html.escape(book["title"])}</div>'
                f'<div class="meta">{html.escape(book["author"] or t("Unknown author"))}</div>',
                unsafe_allow_html=True,
            )
            if book["finished_on"]:
                st.caption(t("Finished {date}", date=book["finished_on"]))
            elif book["status"] == "Want to read" and book["pages"]:
                st.caption(t("{n} pages", n=book["pages"]))

        if book["status"] == "Reading":
            progress(book, where)

        with st.container(horizontal=True, vertical_alignment="center",
                          horizontal_alignment="distribute", key=f"cardfoot_{where}_{book['id']}"):
            if book["status"] in db.RATED_SHELVES:
                picked = star_input(book["rating"], key=f"cardstars_{where}_{book['id']}",
                                    size=24, align="left")
                if picked is not None and picked != book["rating"]:
                    db.rate_book(book, float(picked))
                    st.rerun()
            shelf_menu(book, where)
