"""`/api/v1/cuenta/foto/`: the photo of whoever asks. There is no address for anybody else's."""

from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, UnsupportedMediaType
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from api.views.cuenta import VistaDeLaCuenta
from cuentas import foto
from cuentas.identidad import cuenta_de
from cuentas.models import FotoDeCuenta
from ventas import domain, throttle

CHANGES_PER_MINUTE = 10


class FotoMuyGrande(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = foto.TOO_BIG
    default_code = "too_large"


class ImagenSola(BaseParser):
    """The body is the image and nothing else. It is never read past the size the store takes."""

    media_type = "image/*"

    def parse(self, stream, media_type=None, parser_context=None):
        data = stream.read(foto.MOST_BYTES + 1)
        if len(data) > foto.MOST_BYTES:
            raise FotoMuyGrande()
        return data


class FotoView(VistaDeLaCuenta):
    parser_classes = [ImagenSola]

    def get(self, request):
        photo = FotoDeCuenta.objects.filter(pk=cuenta_de(request)).first()
        if photo is None:
            raise NotFound("Todavía no tienes foto.")
        response = HttpResponse(bytes(photo.image), content_type=photo.content_type)
        # Opened on its own it is an image and nothing that runs.
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        response["Content-Disposition"] = "inline"
        return response

    def put(self, request):
        if throttle.count(f"foto:{cuenta_de(request)}", 60) > CHANGES_PER_MINUTE:
            return Response(
                {"detail": domain.TOO_MANY_REQUESTS_MESSAGE},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        try:
            data = request.data
        except UnsupportedMediaType:
            data = b""
        try:
            foto.guardar(cuenta_de(request), data if isinstance(data, bytes) else b"")
        except foto.FotoRechazada as refused:
            return Response({"detail": str(refused)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"foto": foto.direccion_de(cuenta_de(request))})

    def delete(self, request):
        foto.quitar(cuenta_de(request))
        return Response(status=status.HTTP_204_NO_CONTENT)
