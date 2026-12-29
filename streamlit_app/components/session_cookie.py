"""Saves the signed-in session in the browser, so a refresh keeps you signed in."""

import streamlit as st

from services.auth import COOKIE

_JS = """
export default function ({ data, setTriggerValue }) {
  // Only when the session changed, so an older tab can't undo a newer one
  if (window.__nookdSession === data.value && !data.report) return;
  window.__nookdSession = data.value;

  const SIZE = 3000, MAX = 6;  // a cookie holds about 4 KB, so split it
  const secure = location.protocol === 'https:' ? '; Secure' : '';
  for (let i = 0; i < MAX; i++) {
    const part = data.value.slice(i * SIZE, (i + 1) * SIZE);
    const age = part ? 60 * 60 * 24 * 30 : 0;  // 30 days, or remove it
    document.cookie =
      `${data.name}_${i}=${part}; path=/; max-age=${age}; SameSite=Lax${secure}`;
  }
  if (data.report) setTriggerValue('done', true);
}
"""

_cookie = st.components.v2.component("nookd_session_cookie", js=_JS)


def save_session_cookie():
    """Call on every run: writes the cookie when the session has changed."""
    value = st.session_state.get("cookie_to_save")
    if value is not None:
        _cookie(data={"name": COOKIE, "value": value}, key="session_cookie", height=1)


def clear_session_cookie():
    """Removes the cookie. True once the browser says it's gone."""
    return bool(_cookie(
        data={"name": COOKIE, "value": "", "report": True}, key="session_cookie_clear",
        height=1, on_done_change=lambda: None,
    ).done)
