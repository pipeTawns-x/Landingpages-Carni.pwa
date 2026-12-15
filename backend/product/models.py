"""Product: the catalogue the store really sells, seen from the ticket apps.

The store already has its product table: `public.products`, owned by Supabase and mirrored by
`inventory.Product`. A second table would put two prices for the same cut in the database, so the
`Product` here is a proxy of the real one. It has no table and no migration operation that
touches one; the carts of the counter (`cart.CartItem`) point at it.
"""

from inventory.models import Product as CatalogueProduct


class Product(CatalogueProduct):
    """The real product, seen as `Product(name, description, price)`.

    How those three fields map to the real ones:

    - `name` is `name`;
    - `description` is `description`, which may be empty;
    - `price` reads `price_per_kg`, a `Decimal(10, 2)` whose unit is `price_unit`: the price of a
      kilo, of a piece or of a package. The price is the server's: nothing here recomputes it.

    The catalogue is edited in the admin of `inventory`, never through this proxy.
    """

    class Meta:
        proxy = True
        verbose_name = "producto del catálogo"
        verbose_name_plural = "productos del catálogo"

    @property
    def price(self):
        return self.price_per_kg
