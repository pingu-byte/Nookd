"""Signing in with a Nookd account (the same accounts as the phone app).

The session lives in st.session_state. A copy is kept in browser cookies so a
page refresh doesn't sign you out (see components/session_cookie.py).
"""

import base64
import json
import time

import streamlit as st

from services import supa

COOKIE = "nookd_session"
REFRESH_EARLY = 120  # seconds before the session runs out


def user():
    """The signed-in user, or None."""
    return st.session_state.get("user")


def user_id():
    return user()["id"]


def _remember(session, account=None):
    """Keep a new or refreshed session, and ask the browser to save it."""
    account = account or session.user
    st.session_state["session_ends"] = session.expires_at or int(time.time()) + 3600
    st.session_state["user"] = {"id": account.id, "email": account.email or ""}
    st.session_state["cookie_to_save"] = pack(session.access_token, session.refresh_token)


def _forget():
    """Drop everything that belongs to the person who was signed in."""
    for key in list(st.session_state):
        del st.session_state[key]
    st.session_state["splash_done"] = True
    st.session_state["cookie_to_save"] = ""  # "" = clear the cookie


# ---------- Cookie ----------

def pack(access, refresh):
    raw = json.dumps([access, refresh]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def unpack(text):
    """(access token, refresh token), or None if the cookie is no good."""
    try:
        padded = text + "=" * (-len(text) % 4)
        access, refresh = json.loads(base64.urlsafe_b64decode(padded))
        return (access, refresh) if access and refresh else None
    except (ValueError, TypeError):
        return None


def _from_cookie():
    parts = []
    while f"{COOKIE}_{len(parts)}" in st.context.cookies:
        parts.append(st.context.cookies[f"{COOKIE}_{len(parts)}"])
    return unpack("".join(parts)) if parts else None


# ---------- Start of every run ----------

def start():
    """Restore or refresh the session. Returns True when someone is signed in."""
    if user():
        if st.session_state["session_ends"] - time.time() < REFRESH_EARLY:
            try:
                _remember(supa.client().auth.refresh_session().session)
            except Exception as error:
                if is_offline(error) and st.session_state["session_ends"] > time.time():
                    return True  # still valid for a moment, try again next run
                _forget()
                st.session_state["auth_message"] = "Please sign in again."
                return False
        return True

    if st.session_state.get("cookie_checked"):
        return _google_return()
    st.session_state["cookie_checked"] = True

    tokens = _from_cookie()
    if tokens:
        try:
            found = supa.client().auth.set_session(*tokens)
            _remember(found.session, found.user)
            return True
        except Exception:
            st.session_state.pop("supabase", None)
            st.session_state["cookie_to_save"] = ""
    return _google_return()


def is_offline(error):
    """True when the problem is the connection, not the account."""
    names = {c.__name__ for c in type(error).__mro__}
    return bool(names & {"TransportError", "AuthRetryableError", "ConnectionError"})


# ---------- Email and password ----------

def sign_in(email, password):
    result = supa.client().auth.sign_in_with_password({"email": email, "password": password})
    _remember(result.session)


def sign_up(email, password):
    """True if you're signed in now, False if the email must be confirmed first."""
    result = supa.client().auth.sign_up({"email": email, "password": password})
    if result.session is None:
        return False
    _remember(result.session)
    return True


# ---------- Google ----------
# Streamlit's own st.login() talks to Google. Supabase then turns Google's ID
# token into a session for the same account as in the app.

def google_ready():
    """Only offer Google when [auth] is filled in in secrets.toml."""
    try:
        settings = st.secrets.get("auth", {})
        return bool(settings.get("client_id") and settings.get("cookie_secret"))
    except Exception:
        return False


def _google_return():
    if not google_ready() or not st.user.is_logged_in:
        return False
    token = st.user.tokens.get("id")
    if not token or st.session_state.get("google_tried"):
        return False
    st.session_state["google_tried"] = True
    if (st.user.get("exp") or 0) < time.time():
        return False  # an old Google sign-in: the button starts a new one
    try:
        result = supa.client().auth.sign_in_with_id_token(
            {"provider": "google", "token": token}
        )
        _remember(result.session)
        return True
    except Exception as error:
        st.session_state["auth_message"] = f"Google sign-in didn't work: {error}"
        return False


# ---------- Leaving ----------

def sign_out():
    """Sign out on this browser only; the phone app stays signed in."""
    try:
        supa.client().auth.sign_out({"scope": "local"})
    except Exception:
        pass  # signed out here either way
    _forget()
    st.session_state["cookie_checked"] = True
    st.session_state["google_logout"] = google_ready() and st.user.is_logged_in


def delete_account():
    """Permanently deletes the account with all its shelves and notes."""
    supa.client().rpc("delete_my_account", {}).execute()
    sign_out()
