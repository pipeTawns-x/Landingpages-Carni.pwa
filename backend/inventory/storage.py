"""Product photos: the bucket they live in and the check of the address Django keeps.

Django never writes to Storage and holds no key that could. The admin's browser uploads the photo
to the public bucket `product-images` with the admin's own Supabase session
(static/panel/foto.js). A Storage policy lets only an admin (profiles.role = 'admin') write there,
only under `<product id>/`, only JPEG, PNG, WebP or AVIF, and only up to 5 MB
(supabase/migrations/20261127000001_product_images_admin_upload.sql).

What reaches Django is the public address of the uploaded object. `check_product_photo_url`
accepts it only when it is an object of THIS product in THIS project's bucket; anything else is
refused before it is saved into `Product.image_url`.
"""

import re

from django.conf import settings

BUCKET = "product-images"
MAX_BYTES = 5 * 1024 * 1024
ALLOWED_TYPES = ("image/jpeg", "image/png", "image/webp", "image/avif")
ACCEPT = ",".join(ALLOWED_TYPES)

# The same shape the Storage policy demands: one object straight under the product's folder.
_OBJECT_NAME = re.compile(
    r"(?P<product>[1-9][0-9]{0,18})/[A-Za-z0-9_-]{1,80}\.(jpg|jpeg|png|webp|avif)"
)

REJECTED_URL = (
    "Esa imagen no es de este producto: usa una ruta de la tienda (/img/...) o sube la foto "
    "desde esta página."
)
SAVE_FIRST = "Guarda el producto para poder subir su foto."


class ImageRejected(ValueError):
    """The address is not a photo this product may keep. The message is for the admin."""


def public_prefix() -> str:
    """The address every public object of the bucket starts with."""
    return f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/{BUCKET}/"


def is_bucket_url(address: str) -> bool:
    return address.strip().startswith(public_prefix())


def check_product_photo_url(address: str, product_id: int | None) -> str:
    """Return the trimmed address of an object of this product in the bucket; raise otherwise.

    A product that is not saved yet has no folder, so it cannot point at the bucket.
    """
    address = address.strip()
    prefix = public_prefix()
    if not address.startswith(prefix):
        raise ImageRejected(REJECTED_URL)
    if product_id is None:
        raise ImageRejected(SAVE_FIRST)
    match = _OBJECT_NAME.fullmatch(address[len(prefix) :])
    if match is None or int(match["product"]) != product_id:
        raise ImageRejected(REJECTED_URL)
    return address
