"""Card payment of the store: Stripe Checkout and its webhook (docs/contratos/pagos-y-entrega.md).

- `signature`: the manual HMAC check of the webhook (no SDK);
- `gateway`: the port to the provider and its Stripe adapter over HTTPS (standard library);
- `config`: the two secrets, read from the settings, refused clearly when missing;
- `checkout`: only a checkout attempt is stored, then the session is created (no order yet);
- `webhook`: the signed, idempotent event gives birth to the paid order under row locks.
"""
