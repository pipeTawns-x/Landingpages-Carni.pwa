"""A tray of the catalogue as HTML: the same cards the store page paints."""

from django.template.loader import render_to_string
from django.utils.html import format_html
from rest_framework.renderers import BaseRenderer

from api.paginacion import same_address


class Tarjetas(BaseRenderer):
    media_type = "text/html"
    format = "html"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        # A refusal (429, a broken cursor) is its message and nothing else.
        if renderer_context["response"].status_code >= 400:
            return format_html("<p>{}</p>", data.get("detail", ""))
        context = data | {
            "siguiente": same_address("api:producto-list", data["siguiente"]),
            "pagina": same_address("ventas:catalogo", data["siguiente"]),
        }
        request = renderer_context["request"]._request
        return render_to_string("api/charola.html", context, request=request)
