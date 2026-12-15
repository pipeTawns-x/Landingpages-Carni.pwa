"""The sign-up form of a customer at the counter."""

import re

from django import forms
from django.db import IntegrityError, transaction
from django.utils import timezone

from clientes.models import WHATSAPP_DIGITS, Cliente

BAD_WHATSAPP = "Escribe el WhatsApp a 10 dígitos."
DUPLICATE_WHATSAPP = "Ese WhatsApp ya está registrado."
# What the cashier may type: digits, spaces, dashes, dots, parentheses and one + at the start.
_TYPED = re.compile(r"^\+?[\d\s().-]+$")


def normalize_whatsapp(value: str) -> str | None:
    """Return the ten digits of a typed WhatsApp, or None when it is not one.

    The Mexican prefix is dropped (`+52`, `52`, `521`), but only when it makes the number longer
    than ten digits, so a local number that happens to start with 52 stays whole.
    """
    if not _TYPED.fullmatch(value.strip()):
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == WHATSAPP_DIGITS + 3 and digits.startswith("521"):
        digits = digits[3:]
    elif len(digits) == WHATSAPP_DIGITS + 2 and digits.startswith("52"):
        digits = digits[2:]
    elif value.strip().startswith("+"):
        # A country code was typed, so these digits are not a local number: "+52 444 123 45" is two
        # short, and its ten digits are the number of somebody else.
        return None
    return digits if len(digits) == WHATSAPP_DIGITS else None


class AltaClienteForm(forms.ModelForm):
    # Longer than the stored number: the cashier may type spaces, dashes or the prefix.
    whatsapp = forms.CharField(
        label="WhatsApp", max_length=30, strip=True, error_messages={"required": BAD_WHATSAPP}
    )
    aviso = forms.BooleanField(
        label="El cliente acepta el aviso de privacidad",
        error_messages={"required": "Falta que el cliente acepte el aviso de privacidad."},
    )

    class Meta:
        model = Cliente
        fields = ["nombre", "whatsapp"]
        error_messages = {
            "nombre": {"required": "Escribe el nombre del cliente."},
            "whatsapp": {"unique": DUPLICATE_WHATSAPP},
        }

    def clean_whatsapp(self):
        digits = normalize_whatsapp(self.cleaned_data["whatsapp"])
        if digits is None:
            raise forms.ValidationError(BAD_WHATSAPP, code="invalid")
        return digits

    def registrar(self, cashier):
        """Save the customer for `cashier`, deciding on the server who and when.

        Returns the customer, or None when another sign-up took the number between the check of
        the form and the save: the database has the last word and the field gets its message.
        """
        cliente = self.save(commit=False)
        cliente.registrado_por = cashier
        cliente.aviso_aceptado_el = timezone.now()
        try:
            with transaction.atomic():
                cliente.save()
        except IntegrityError:
            self.add_error("whatsapp", forms.ValidationError(DUPLICATE_WHATSAPP, code="unique"))
            return None
        return cliente

    def registrado(self):
        """The customer who already has the typed number, for the page to offer them."""
        if not self.has_error("whatsapp", "unique"):
            return None
        return Cliente.objects.filter(whatsapp=normalize_whatsapp(self.data["whatsapp"])).first()
