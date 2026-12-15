"""A billing address: street, city, state, country and postal code, with fixed lengths.

Nothing writes it yet: it waits for the decision on the CFDI (the Mexican electronic invoice),
which is what a billing address is for. Its table lives in the `django` schema like every table
Django owns (`search_path=django,public`); it is personal data, so no page may list it openly.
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
        return f"{self.street}, {self.city}, {self.state}, {self.country}, {self.postal_code}"
