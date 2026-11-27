"""Card payment of the store: Stripe Checkout and its webhook (docs/contratos/pagos-y-entrega.md).

- `signature`: the manual HMAC check of the webhook (no SDK);
- `gateway`: the port to the provider and its Stripe adapter over HTTPS (standard library);
- `config`: the two secrets, read from the settings, refused clearly when missing;
- `checkout`: the order is born pending, the stock is reserved, the session is created;
- `webhook`: the signed, idempotent event confirms the order under a row lock.
"""
