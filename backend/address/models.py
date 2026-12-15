"""A billing address: street, city, state, country and postal code, with fixed lengths.

Only staff write it, from the admin site (`address/admin.py`); the store waits for the decision
on the CFDI (the Mexican electronic invoice), which is what a billing address is for. Its table
lives in the `django` schema like every table Django owns (`search_path=django,public`); it is
personal data, so no public page may list it.
"""

from django.db import models


class Address(models.Model):
    street = models.CharField(max_length=100, verbose_name="calle")
    city = models.CharField(max_length=50, verbose_name="ciudad")
    state = models.CharField(max_length=50, verbose_name="estado")
    country = models.CharField(max_length=50, verbose_name="país")
    postal_code = models.CharField(max_length=10, verbose_name="código postal")

    class Meta:
        verbose_name = "dirección"
        verbose_name_plural = "direcciones"

    def __str__(self) -> str:
        # Never the address: this text stays in the log of the admin after the record is erased.
        return f"dirección {self.pk}"
