"""`{% load asistente_seguridad %}`: what the section «Seguridad» of Ajustes draws."""

from django import template

from asistente import resumen

register = template.Library()


@register.simple_tag
def avisos_del_chat():
    return resumen.avisos()
