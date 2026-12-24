"""The form of the cash register (the island of `/panel/ventas/nueva/`).

It is the order form of the counter with one difference: the customer is optional. A sale over the
counter often has no name, so an empty one becomes `ANONYMOUS_NAME`. Everything else (the address
that only a delivery needs, the channel, the payment) is the rule of `OrderForm`, not a copy.
"""

from django import forms

from ventas.forms import OrderForm

ANONYMOUS_NAME = "Cliente de mostrador"


class CajaOrderForm(OrderForm):
    customer_name = forms.CharField(max_length=120, required=False)
    wants_points = forms.BooleanField(required=False)

    def order_values(self):
        values = super().order_values()
        values["customer_name"] = values["customer_name"].strip() or ANONYMOUS_NAME
        return values
