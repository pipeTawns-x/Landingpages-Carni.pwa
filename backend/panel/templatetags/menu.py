"""The menu of the frame, drawn from `panel.menu.MENU`: `{% menu_panel as menu %}`."""

from django import template
from django.urls import reverse

from panel.menu import MENU, MORE_ICON

register = template.Library()


@register.simple_tag(takes_context=True)
def menu_panel(context):
    """The entries with their address and whether they are the current one, for this request.

    `bar` is what fits in the tab bar of the phone and `more` what waits behind «Más», which is lit
    when the page belongs to one of them.
    """
    match = getattr(context.get("request"), "resolver_match", None)
    view_name = match.view_name if match else ""
    entries = [
        {
            "label": entry.label,
            "url": reverse(entry.url_name),
            "icon": entry.icon,
            "current": entry.current(view_name),
            "on_phone_bar": entry.on_phone_bar,
        }
        for entry in MENU
    ]
    more = [entry for entry in entries if not entry["on_phone_bar"]]
    behind = any(entry["current"] for entry in more)
    return {
        "all": entries,
        "bar": [entry for entry in entries if entry["on_phone_bar"]],
        "more": more,
        "more_tab": {
            "label": "Más",
            "url": reverse("panel:mas"),
            "icon": MORE_ICON,
            "current": "page" if view_name == "panel:mas" else ("true" if behind else ""),
        },
    }
