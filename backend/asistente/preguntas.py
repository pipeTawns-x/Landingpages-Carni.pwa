"""The questions about the store, answered by Django with the data saved in Ajustes.

Everything the old floating chat answered (js/modules/chatbot.js) is answered here, with the
phone, the WhatsApp, the address and the hours in force (`ventas.negocio`).
"""

import re

from asistente.texto import words
from ventas import negocio

# The topics of the store itself, in the order an answer says them.
_STORE = {
    "envios": "envio envios envian domicilio delivery reparto reparten entrega entregas mandan "
    "llevan",
    "pagos": "pago pagos pagar pagan efectivo transferencia tarjeta tarjetas",
    "cuenta": "contrasena password",
    "pedidos": "pedir pedido pedidos orden comprar encargar encargo whatsapp telefono llamar "
    "llamada contacto correo email",
    "horarios": "horario horarios hora horas abren abierto abre cierran cierra atienden",
    "ubicacion": "ubicacion ubicados ubican donde direccion sucursal sucursales maps mapa llegar",
}
# What is said when nothing else was asked: the first that appears wins.
_SMALL_TALK = {
    "precios": "precio precios cuanto costo cuesta cuestan vale valen tarifa",
    "productos": "producto productos corte cortes carne carnes res cerdo pollo embutido "
    "embutidos chorizo catalogo venden tienen hay manejan",
    "gracias": "gracias genial perfecto excelente",
    "despedida": "adios chao bye",
    "hola": "hola buenas saludos hey buenos buen",
}
_PHRASES = {"despedida": ("hasta luego", "nos vemos", "hasta pronto"), "hola": ("que tal",)}


def _topics(text, table):
    said = words(text)
    joined = f" {' '.join(said)} "
    return [
        topic
        for topic, keywords in table.items()
        if set(keywords.split()) & set(said)
        or any(f" {phrase} " in joined for phrase in _PHRASES.get(topic, ()))
    ]


def _answer(topic):
    store, hours = negocio.current()
    address = ", ".join(store["direccion"]).rstrip(".")
    days = hours["dias"][:1].lower() + hours["dias"][1:]
    if re.fullmatch(r"\w+ a \w+", days):
        days = f"de {days}"
    phone, whatsapp = store["telefono"], store["whatsapp_href"]
    return {
        "envios": "Hacemos entregas a domicilio en zonas participantes de San Luis Potosí. Agrega "
        "tus cortes a la bolsa y al terminar elige envío para ver si llegamos a tu zona.",
        "pagos": "En línea pagas con tarjeta, en la página segura al terminar tu pedido. En el "
        "mostrador aceptamos efectivo, transferencia y tarjeta.",
        "cuenta": "Si olvidaste tu contraseña, entra a /acceso/ y toca «¿Olvidaste tu "
        "contraseña?». Aquí nunca la escribas.",
        "pedidos": "Para pedir, arma tu bolsa en la tienda y elige envío o retiro. También puedes "
        f"escribirnos por WhatsApp ({whatsapp}), llamarnos al {phone} o mandarnos correo a "
        f"{store['correo']}.",
        "horarios": f"Abrimos {days}, de {hours['abre']} a {hours['cierra']}. {hours['cerrado']}.",
        "ubicacion": f"Estamos en {address}. En la página de inicio hay un botón para abrirla en "
        "Google Maps.",
        "precios": "Los precios van por kilo, por pieza o por paquete. El de hoy lo ves en cada "
        "producto, en /productos/. Si me dices qué corte, te lo digo.",
        "productos": "Tenemos cortes de res, cerdo, pollo, embutidos y preparados. El catálogo "
        "completo está en /productos/. ¿Qué se te antoja?",
        "gracias": "¡De nada! Para eso estoy. Si tienes otra duda, aquí sigo.",
        "despedida": "Gracias por escribirnos. ¡Que tengas buen día!",
        "hola": "¡Hola! Soy el asistente de la carnicería. Pregúntame por un corte, una receta, "
        "precios, horarios, envíos o pedidos.",
    }[topic]


DEFAULT = (
    "No estoy seguro de haber entendido. Puedo ayudarte con productos y recetas, horarios, "
    "ubicación, precios, pedidos por WhatsApp, pagos y envíos. ¿Sobre qué me preguntas?"
)


def of_the_store(text):
    """The answers about the store itself that the message asks for, joined, or ""."""
    return "\n\n".join(_answer(topic) for topic in _topics(text, _STORE))


def small_talk(text):
    """A greeting, thanks or a general question; `DEFAULT` when nothing is recognised."""
    topics = _topics(text, _SMALL_TALK)
    return _answer(topics[0]) if topics else DEFAULT
