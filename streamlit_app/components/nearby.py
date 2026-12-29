"""Nearby: bookstores and libraries around you, or around a place you type."""

import html
import json

import streamlit as st

from components.buy_card import book_query, in_canada
from components.location_button import location_button
from services import supa
from services.i18n import t
from services.places import directions_url, find_place, nearby, stock_link

FILTERS = {"all": "All", "bookstore": "Bookstores", "library": "Libraries"}

# Google asks that Places results are only drawn on a Google map, so the map
# needs GOOGLE_MAPS_WEB_KEY. Without it, the list works on its own.
_MAP = """
<!DOCTYPE html><html><body style="margin:0">
<div id="map" style="height:360px;border-radius:12px"></div>
<script>
const D = __DATA__;
function show() {
  const map = new google.maps.Map(document.getElementById('map'),
    { center: D.me, zoom: 13, streetViewControl: false, mapTypeControl: false });
  const bounds = new google.maps.LatLngBounds(D.me);
  new google.maps.Marker({ map, position: D.me, title: D.here,
    icon: { path: google.maps.SymbolPath.CIRCLE, scale: 7, fillColor: '#4285F4',
            fillOpacity: 1, strokeColor: '#fff', strokeWeight: 2 } });
  const info = new google.maps.InfoWindow();
  D.stores.forEach((s, i) => {
    const pin = new google.maps.Marker({ map, position: s, title: s.name,
      icon: 'https://maps.google.com/mapfiles/ms/icons/' + (s.library ? 'blue' : 'red') + '-dot.png' });
    pin.addListener('click', () => {
      const name = document.createElement('b');
      name.textContent = s.name;
      info.setContent(name);
      info.open(map, pin);
    });
    if (i < 6) bounds.extend(s);
  });
  if (D.stores.length) map.fitBounds(bounds, 48);
}
const s = document.createElement('script');
s.src = 'https://maps.googleapis.com/maps/api/js?callback=show&key=' + encodeURIComponent(D.key);
document.head.appendChild(s);
</script></body></html>
"""


def _map(me, stores):
    key = supa.setting("GOOGLE_MAPS_WEB_KEY")
    if not key:
        return
    data = json.dumps({
        "key": key, "here": t("You are here"), "me": {"lat": me[0], "lng": me[1]},
        "stores": [{"lat": s["lat"], "lng": s["lng"], "name": s["name"],
                    "library": s["kind"] == "library"} for s in stores],
    }).replace("<", "\\u003c")  # a name can't break out of the script
    st.iframe(_MAP.replace("__DATA__", data), height=370)


def _clear_book():
    st.session_state.pop("nearby_book", None)


def _load(spot, name):
    """Fetch the places around a spot and keep them for this visit."""
    try:
        with st.spinner(t("Looking around...")):
            st.session_state["nearby"] = {"me": spot, "name": name, "stores": nearby(*spot)}
    except Exception as error:
        print(f"nearby-bookstores failed: {error!r}")
        st.error(t("Could not load places right now. Try again in a moment."))


def _search(text):
    try:
        with st.spinner(t("Looking around...")):
            spot = find_place(text)
    except Exception:
        st.error(t("Could not look up that place right now. Try again in a moment."))
        return
    if spot:
        _load(spot, text)
    else:
        st.warning(t("Couldn't find that place. Try a city or ZIP code."))


def _store(store, query):
    km = store["km"]
    distance = f"{km:.1f} km" if in_canada() else f"{km * 0.621371:.1f} mi"
    icon = "🏛️" if store["kind"] == "library" else "🏬"
    with st.container(border=True, key=f"store_{store['id']}"):
        st.markdown(
            f'<div class="page-line"><span class="card-title">{icon} {html.escape(store["name"])}</span>'
            f'<b>{distance}</b></div><div class="meta">{html.escape(store.get("address") or "")}</div>',
            unsafe_allow_html=True,
        )
        with st.container(horizontal=True, key=f"storelinks_{store['id']}"):
            st.link_button(t("Directions"), directions_url(store), icon=":material/directions:")
            stock = stock_link(store, query) if query else None
            if stock:
                st.link_button(t(stock[0]), stock[1], icon=":material/search:")


def nearby_tab():
    book = st.session_state.get("nearby_book")
    if book:
        with st.container(horizontal=True, vertical_alignment="center", key="nearby_for"):
            st.markdown(f'<div class="card-title">{t("Looking for {title}", title=html.escape(book["title"]))}</div>',
                        unsafe_allow_html=True)
            st.button("✕", key="nearby_clear", type="tertiary", on_click=_clear_book,
                      help=t("Show places without a book"))
    else:
        st.markdown(f'<div class="card-title">{t("Bookstores and libraries near you")}</div>',
                    unsafe_allow_html=True)

    with st.form("nearby_form", border=False):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        place = c1.text_input(t("City, address or ZIP code"), placeholder=t("City, address or ZIP code"),
                              label_visibility="collapsed")
        go = c2.form_submit_button(t("Search"), use_container_width=True)
    spot = location_button(t("Use my location"), key="nearby_locate")

    if go and place.strip():
        _search(place.strip())
    elif spot and spot.get("error"):
        st.warning(t("Your browser didn't share your location. Type a city or ZIP code instead."))
    elif spot:
        _load((spot["lat"], spot["lng"]), None)

    found = st.session_state.get("nearby")
    if not found:
        st.caption(t("Share your location or type a place to see what's around."))
        return

    st.caption(t("Near {place}", place=found["name"]) if found["name"] else t("Near you"))
    kind = st.segmented_control(t("Show"), list(FILTERS), default="all", key="nearby_filter",
                                format_func=lambda k: t(FILTERS[k]), label_visibility="collapsed") or "all"
    stores = [s for s in found["stores"] if kind in ("all", s["kind"])]
    _map(found["me"], stores)
    if not stores:
        st.info(t("Nothing found nearby."))
    query = book_query(book, book["isbn"]) if book else None
    for store in stores:
        _store(store, query)
    st.caption(t("Places from Google Maps. Place search © OpenStreetMap contributors."))
