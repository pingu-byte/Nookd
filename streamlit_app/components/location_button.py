""""Use my location": asks the browser, only after a click."""

import streamlit as st

_CSS = """
button { font: inherit; font-weight: 600; cursor: pointer; padding: 0.45rem 1rem;
  border: none; border-radius: 8px; color: #fff; background: #5B3A29; }
button:hover { background: #3E271B; }
button:disabled { opacity: 0.6; cursor: default; }
"""

_JS = """
export default function ({ parentElement, data, setTriggerValue }) {
  let button = parentElement.querySelector('button');
  if (!button) {
    button = document.createElement('button');
    parentElement.appendChild(button);
  }
  button.textContent = data.label;
  button.disabled = false;
  button.onclick = () => {
    const fail = () => { button.disabled = false; setTriggerValue('spot', { error: true }); };
    if (!navigator.geolocation) return fail();
    button.disabled = true;
    navigator.geolocation.getCurrentPosition(
      (p) => {
        button.disabled = false;
        setTriggerValue('spot', { lat: p.coords.latitude, lng: p.coords.longitude });
      },
      fail,
      { timeout: 15000, maximumAge: 300000 },
    );
  };
}
"""

_button = st.components.v2.component("nookd_location_button", css=_CSS, js=_JS)


def location_button(label, key):
    """{"lat", "lng"} right after a click, {"error": True} if refused, else None."""
    return _button(data={"label": label}, key=key, on_spot_change=lambda: None).spot
