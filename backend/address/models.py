"""An address: street, city, state, country and postal code, with fixed lengths.

Each account keeps its own from «Mi cuenta» (`/api/v1/cuenta/direcciones/`, `account_id` is its
Supabase id); staff also write them from the admin site, with no owner, and those are shown to
nobody in the store. Its table lives in the `django` schema like every table Django owns
(`search_path=django,public`); it is personal data, so no public page may list it.
"""

from django.db import models


class Address(models.Model):
    # Empty on the rows staff wrote: they belong to no account and the API never answers them.
    account_id = models.UUIDField(
        null=True, blank=True, db_index=True, verbose_name="cuenta (id de Supabase)"
    )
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
