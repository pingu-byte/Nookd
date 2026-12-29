"""App Store / Google Play buttons."""

import html

import streamlit as st

from config import APP_STORE_URL, GOOGLE_PLAY_URL
from services.i18n import t


def _button(store, url):
    small = t("Get the app") if url else t("Coming soon")
    text = f"<small>{html.escape(small)}</small><span>{store}</span>"
    if url:
        return f'<a class="store-btn" href="{html.escape(url)}" target="_blank">{text}</a>'
    return f'<div class="store-btn store-soon">{text}</div>'


def store_links():
    st.markdown(
        '<div class="store-row">'
        + _button("App Store", APP_STORE_URL)
        + _button("Google Play", GOOGLE_PLAY_URL)
        + "</div>",
        unsafe_allow_html=True,
    )
