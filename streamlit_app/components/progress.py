"""Reading progress: a bar, "Page 90 of 316", and a one-line page editor."""

import streamlit as st

from services import db
from services.i18n import t


def progress_pct(book):
    pages = book["pages"] or 0
    return min(100, round((book["pages_read"] or 0) / pages * 100)) if pages else 0


def _toggle(key):
    st.session_state[key] = not st.session_state.get(key, False)


def progress(book, where):
    """`where` keeps the widgets apart when a book shows up in two places."""
    pages, read, pct = book["pages"], book["pages_read"], progress_pct(book)
    if pages:
        st.markdown(
            f'<div class="pbar"><div style="width:{pct}%"></div></div>'
            f'<div class="page-line"><span>{t("Page {read} of {pages}", read=read, pages=pages)}</span>'
            f"<b>{pct}%</b></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f'<div class="page-line">{t("On page {read}", read=read)}</div>',
                    unsafe_allow_html=True)

    editing = f"page_edit_{where}_{book['id']}"
    if not st.session_state.get(editing):
        st.button(t("Update page"), key=f"page_btn_{where}_{book['id']}",
                  icon=":material/edit:", on_click=_toggle, args=(editing,))
        return

    with st.form(f"page_form_{where}_{book['id']}", border=False):
        c1, c2, c3 = st.columns([3, 2, 2], vertical_alignment="bottom")
        page = c1.number_input(
            t("Page") + (f" / {pages}" if pages else ""),
            min_value=0, max_value=pages or None, value=min(read, pages) if pages else read, step=1,
        )
        save = c2.form_submit_button(t("Save"), use_container_width=True)
        cancel = c3.form_submit_button(t("Cancel"), use_container_width=True)
    if save:
        db.update_progress(book, page)
        st.session_state["flash"] = t("Progress saved.")
    if save or cancel:
        st.session_state[editing] = False
        st.rerun()
