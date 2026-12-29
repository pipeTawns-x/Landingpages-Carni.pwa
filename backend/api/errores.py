"""What the API says when something fails, in the words of the store."""

from django.http import Http404
from rest_framework.exceptions import NotFound
from rest_framework.views import exception_handler


def contestar(exc, context):
    """The answer to an error. The window of the account shows it to the customer as it is.

    `get_object_or_404` says «No PanelOrder matches the given query.»: English, and it names a
    model. What a view says in its own words stays.
    """
    if isinstance(exc, Http404):
        exc = NotFound("No lo encontramos.")
    return exception_handler(exc, context)
