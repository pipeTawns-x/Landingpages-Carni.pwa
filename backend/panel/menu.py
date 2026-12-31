"""The menu of the panel: one list, read by the sidebar, the tab bar of the phone and «Más».

Nine sections and no more (Eduardo, 2026-12-22). What used to be a section of its own lives inside
one of these: deliveries in Pedidos; products, packages, discounts and stock entries in
Inventario; loyalty in Clientes; the agenda in Asistente. Their old addresses redirect
(`panel/views_redirects.py`).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    """A section: its name, its page, its icon and the other pages that belong to it."""

    label: str
    url_name: str
    icon: str
    # Pages that keep the entry lit: a whole URL namespace, or one view by its name.
    owns: tuple[str, ...] = ()
    on_phone_bar: bool = False

    def current(self, view_name: str) -> str:
        """ "page" on the page itself, "true" on one that belongs to it, "" anywhere else."""
        if view_name == self.url_name:
            return "page"
        namespace = view_name.split(":")[0]
        return "true" if view_name in self.owns or f"{namespace}:*" in self.owns else ""


MENU = (
    Entry(
        "Inicio",
        "panel:inicio",
        "M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1Z",
        owns=("ventas:grafica",),
        on_phone_bar=True,
    ),
    Entry(
        "Pedidos",
        "orders:board",
        "M4 5h4.5v14H4zM9.75 5h4.5v9h-4.5zM15.5 5H20v11h-4.5z",
        owns=("orders:*", "ventas:nueva", "ventas:procesar", "ventas:pedido_detalle", "clientes:*"),
        on_phone_bar=True,
    ),
    Entry(
        "Inventario",
        "panel:inventario",
        "M4 20V9l8-5 8 5v11M8 20v-6h8v6M8 17h8",
        owns=(
            "inventory:*",
            "panel:compras",
            "panel:descuentos",
            "panel:stock",
            "panel:stock_movimientos",
        ),
        on_phone_bar=True,
    ),
    Entry(
        "Clientes",
        "panel:clientes",
        "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM3 20a6 6 0 0 1 12 0"
        "M16 4.3a3.5 3.5 0 0 1 0 6.4M21 20a6 6 0 0 0-3.5-5.4",
    ),
    Entry(
        "Asistente",
        "panel:asistente",
        "M4 5h16v11H9l-5 4ZM8 10h.01M12 10h.01M16 10h.01",
        on_phone_bar=True,
    ),
    Entry(
        "Trabajadores",
        "panel:trabajadores",
        "M8.5 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM3 19.5a5.5 5.5 0 0 1 11 0"
        "M14.5 9.5h7M18 6v7M15.5 19.5h6",
    ),
    Entry(
        "BuildAds",
        "panel:buildads",
        "M4 9.5v5h3.5L16 19V5L7.5 9.5H4ZM19 9.5a3.5 3.5 0 0 1 0 5M7.5 14.5 9 20",
    ),
    Entry(
        "ProductAds",
        "panel:productads",
        "M4 5h16v14H4V5ZM4 16l4.5-4.5 4 4 2.5-2.5 5 4M15.5 9h.01",
    ),
    Entry(
        "Ajustes",
        "panel:ajustes",
        "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
    ),
)
MORE_ICON = "M4.5 4.5h6v6h-6ZM13.5 4.5h6v6h-6ZM4.5 13.5h6v6h-6ZM13.5 13.5h6v6h-6Z"
