"""The catalogue in trays, walked by cursor.

DRF's `CursorPagination` stands on the first field of the order and counts its way through ties,
so two products with the same name could be doubled or skipped when the catalogue changes. Here
the cursor carries the whole order key of a product, and the next tray is what comes after it.
"""

import json
from urllib.parse import urlsplit

from django.db.models import Q
from django.urls import reverse
from rest_framework.exceptions import NotFound
from rest_framework.pagination import Cursor, CursorPagination
from rest_framework.response import Response
from rest_framework.utils.urls import remove_query_param

# The largest number a database column of ids holds.
LARGEST = 2**63 - 1


def _fits(key, value):
    """Whether a value of a cursor can be compared with the column it stands for."""
    if key != "name":
        return type(value) is int and 0 <= value <= LARGEST
    if not isinstance(value, str) or "\x00" in value:
        return False
    try:
        value.encode()
    except UnicodeError:
        return False
    return True


def same_address(route, link):
    """`link` with the path of `route`: the same tray as a page of the store or from the API."""
    return f"{reverse(route)}?{urlsplit(link).query}" if link else None


class Charolas(CursorPagination):
    """Twelve products to a tray, `cuantos` for another size, `despues` for where to go on."""

    page_size = 12
    page_size_query_param = "cuantos"
    max_page_size = 48
    cursor_query_param = "despues"
    invalid_cursor_message = "Ese punto del catálogo ya no sirve. Vuelve a abrir el catálogo."

    def paginate_queryset(self, queryset, request, view=None, *, size=None, address=None, start=0):
        """One tray of `queryset`, which must come ordered by field names ending in `pk`.

        `size` fixes the tray for a caller that does not let the address choose it, `address` is
        what the links are built on, and `start` skips that many for an address without cursor.
        """
        self.page_size = size or self.get_page_size(request)
        self.base_url = remove_query_param(address or request.build_absolute_uri(), "page")
        self.keys = queryset.query.order_by
        self.queryset = queryset
        self.total = queryset.count()
        cursor = self.decode_cursor(request)
        rows, backwards = queryset, False
        if cursor is not None:
            start, backwards = 0, cursor.reverse
            rows = rows.filter(self._beyond(self._values(cursor.position), backwards))
        if backwards:
            rows = rows.reverse()
        found = list(rows[start : start + self.page_size + 1])
        more, self.page = len(found) > self.page_size, found[: self.page_size]
        if backwards:
            self.page.reverse()
            self.has_next, self.has_previous = True, more
        else:
            self.has_next, self.has_previous = more, cursor is not None or start > 0
        return self.page

    def _values(self, position):
        try:
            values = json.loads(position or "")
        except (ValueError, RecursionError):
            values = None
        if not (
            isinstance(values, list)
            and len(values) == len(self.keys)
            and all(map(_fits, self.keys, values))
        ):
            raise NotFound(self.invalid_cursor_message)
        return values

    def _beyond(self, values, backwards):
        """The rows strictly after the key `values` (before it when going back)."""
        comparison = "lt" if backwards else "gt"
        condition, equal = Q(), {}
        for key, value in zip(self.keys, values, strict=True):
            condition |= Q(**equal, **{f"{key}__{comparison}": value})
            equal[key] = value
        return condition

    def _key_of(self, product):
        return [getattr(product, key) for key in self.keys]

    def _link(self, product, backwards):
        position = json.dumps(self._key_of(product))
        return self.encode_cursor(Cursor(offset=0, reverse=backwards, position=position))

    def get_next_link(self):
        return self._link(self.page[-1], False) if self.has_next and self.page else None

    def get_previous_link(self):
        return self._link(self.page[0], True) if self.has_previous and self.page else None

    def seen(self):
        """How many products come up to the end of this tray, this one included."""
        if not self.page:
            return self.total
        after = self._beyond(self._key_of(self.page[-1]), False)
        return self.total - self.queryset.filter(after).count()

    def get_paginated_response(self, data):
        return Response(
            {
                "total": self.total,
                "siguiente": self.get_next_link(),
                "anterior": self.get_previous_link(),
                "productos": data,
            }
        )
