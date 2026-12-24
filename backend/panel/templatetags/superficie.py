"""The surface the panel is drawn with: `vidrio` (the default) or `solido`.

`{% superficie as actual %}` reads the choice the glass switch stored in the session. Anything
that is not `solido` is glass, so a missing or tampered value never leaves the page without
surfaces.
"""

from django import template

from panel.views_vidrio import SESSION_KEY

register = template.Library()


@register.simple_tag(takes_context=True)
def superficie(context):
    request = context.get("request")
    session = getattr(request, "session", None)
    if session is not None and session.get(SESSION_KEY) == "solido":
        return "solido"
    return "vidrio"
