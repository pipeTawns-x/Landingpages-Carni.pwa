"""The sheet of a product in the Louis Vuitton layout (Engram #564, #565; Eduardo L10, 2026-12-08).

Ported from a0d81f25 (branch diseno-publico-1, never merged) and brought to the L10 anatomy: the
photos the store really has stacked on the left; on the right a narrow panel with, in this order,
the SKU with the heart, the name, the price, the way to order, the quantity, ONE black pill
«Agregar a la bolsa», a short service note, the description truncated with «Leer más» and rows
that unfold. A slim bar with the same button appears under the header once the panel is gone; the
similar cuts close the sheet, then the breadcrumb, then the footer. Price, quote and cart form
stay pinned by test_producto.py.
"""

import re

from django.test import TestCase
from django.urls import reverse

from ventas.tests.support import make_store


class FichaTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()

    def html(self, product):
        response = self.client.get(reverse("ventas:producto", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        return re.sub(r"\s+", " ", response.content.decode())

    def sheet(self, product):
        html = self.html(product)
        start = html.index('<section class="ficha"')
        return html[start : html.index("</main>", start)]


class PhotosTests(FichaTestCase):
    def test_only_the_first_of_three_slots_has_a_view_transition(self):
        bistec = self.store["bistec"]
        bistec.image_url = "/img/products/bistec.webp"
        bistec.save()
        sheet = self.sheet(bistec)
        self.assertEqual(sheet.count('class="ficha__foto"'), 3)
        self.assertIn(f'data-vt="producto-{bistec.pk}"', sheet)
        self.assertIn('fetchpriority="high"', sheet)

    def test_the_gallery_uses_available_real_photos_before_repeating_the_cover(self):
        bistec = self.store["bistec"]
        bistec.image_url = "/img/products/bistec.webp"
        bistec.metadata = {"galeria": ["/img/products/bistec.webp", "/img/products/bistec.webp"]}
        bistec.save()
        self.assertEqual(self.sheet(bistec).count('class="ficha__foto"'), 3)
        bistec.metadata = {
            "galeria": ["/img/products/bistec.webp", "/img/products/bistec-2.webp", "javascript:x"]
        }
        bistec.save()
        sheet = self.sheet(bistec)
        self.assertEqual(sheet.count('class="ficha__foto"'), 3)
        self.assertEqual(
            re.findall(r'class="ficha__foto" src="([^"]+)"', sheet),
            [
                "/img/products/bistec.webp",
                "/img/products/bistec-2.webp",
                "/img/products/bistec.webp",
            ],
        )
        self.assertEqual(sheet.count('data-vt="'), 1)
        self.assertEqual(len(re.findall(r'class="ficha__foto"[^>]*loading="lazy"', sheet)), 2)

    def test_a_product_without_a_photo_paints_no_image_at_all(self):
        self.assertNotIn('class="ficha__foto"', self.sheet(self.store["molida"]))


class PanelTests(FichaTestCase):
    def test_the_panel_follows_the_order_of_the_reference(self):
        bistec = self.store["bistec"]
        bistec.description = "Corte delgado de res, ideal para asar."
        bistec.save()
        sheet = self.sheet(bistec)
        markers = (
            'class="ficha__id"',
            'class="ficha__titulo"',
            'class="ficha__precio"',
            "data-configurador",
            'name="amount"',
            'class="ficha__boton"',
            'class="ficha__servicio"',
            'class="ficha__descripcion"',
            "Cómo lo entregamos",
        )
        order = [sheet.index(m) for m in markers]
        self.assertEqual(order, sorted(order))

    def test_the_sku_is_the_one_of_the_product_or_a_stable_code_and_has_a_heart(self):
        bistec = self.store["bistec"]
        self.assertIn(f"CR-{bistec.pk}", self.sheet(bistec))
        bistec.metadata = {"sku": "BIS-001"}
        bistec.save()
        sheet = self.sheet(bistec)
        identity = sheet[sheet.index('class="ficha__id"') : sheet.index('class="ficha__titulo"')]
        self.assertIn("BIS-001", identity)
        heart = re.search(r'<button[^>]*data-store-favorite="[^"]*"[^>]*>', identity).group(0)
        self.assertIn(
            f'data-store-favorite="{reverse("ventas:producto", args=[bistec.pk])}"', heart
        )
        self.assertIn('aria-pressed="false"', heart)
        self.assertIn('type="button"', heart)

    def test_there_is_one_primary_button_and_it_adds_to_the_bag(self):
        sheet = self.sheet(self.store["bistec"])
        buttons = re.findall(r'<button[^>]*class="ficha__boton"[^>]*>([^<]*)</button>', sheet)
        self.assertEqual(buttons, ["Agregar a la bolsa"])

    def test_the_notes_are_a_row_that_unfolds_inside_the_form_before_the_button(self):
        sheet = self.sheet(self.store["bistec"])
        form = sheet[sheet.index("<form") : sheet.index("</form>")]
        self.assertIn('<span class="ficha__etiqueta">Observaciones para el carnicero</span>', form)
        self.assertLess(form.index('name="note"'), form.index('class="ficha__boton"'))

    def test_the_service_note_says_how_it_is_delivered_and_where_to_ask(self):
        sheet = self.sheet(self.store["bistec"])
        note = sheet[sheet.index('class="ficha__servicio"') :]
        note = note[: note.index("</div>")]
        self.assertIn("Recoge en tienda", note)
        self.assertIn('href="https://wa.me/524442715470"', note)

    def test_the_description_is_truncated_and_a_long_one_reads_more(self):
        bistec = self.store["bistec"]
        bistec.description = "Corte suave y jugoso. " * 20
        bistec.save()
        sheet = self.sheet(bistec)
        self.assertGreater(
            sheet.index('class="ficha__descripcion"'), sheet.index('class="ficha__boton"')
        )
        self.assertRegex(sheet, r'<details class="ficha__leer">\s*<summary[^>]*>.*Leer más')
        bistec.description = "Corte corto."
        bistec.save()
        sheet = self.sheet(bistec)
        self.assertIn('class="ficha__descripcion"', sheet)
        self.assertNotIn("Leer más", sheet)

    def test_the_unfolding_rows_carry_what_the_shop_really_does(self):
        sheet = self.sheet(self.store["bistec"])
        rows = sheet[sheet.index('class="ficha__boton"') :]
        for title in ("Cómo lo entregamos", "Dónde estamos", "Cómo lo cortamos"):
            with self.subTest(row=title):
                self.assertIn(f'<span class="ficha__etiqueta">{title}</span>', rows)
        self.assertIn("Agua Marina 110", rows)
        self.assertIn("zonas participantes", rows)

    def test_the_thickness_guide_is_a_text_link_only_for_a_cut_sold_by_pieces(self):
        sheet = self.sheet(self.store["bistec"])
        self.assertRegex(sheet, r'<a class="ficha__guia" href="#guia-grosor">Guía de grosor</a>')
        self.assertIn('id="guia-grosor"', sheet)
        self.assertNotIn("ficha__guia", self.sheet(self.store["molida"]))


class StickyBarTests(FichaTestCase):
    def test_the_bar_repeats_name_price_and_the_same_button_and_starts_out_of_reach(self):
        bistec = self.store["bistec"]
        bistec.image_url = "/img/products/bistec.webp"
        bistec.save()
        sheet = self.sheet(bistec)
        start = sheet.index('<div class="ficha__barra"')
        bar = sheet[start : sheet.index("</button>", start)]
        self.assertIn("data-ficha-barra", bar)
        self.assertRegex(bar, r'<div class="ficha__barra"[^>]* inert')
        self.assertIn(bistec.name, bar)
        self.assertIn("$200.00", bar)
        self.assertRegex(
            bar, r'<img [^>]*src="/img/products/bistec.webp"[^>]*width="56" height="56"'
        )
        self.assertRegex(
            bar,
            r'<button class="ficha__barra-boton" type="submit" form="ficha-form">'
            r"Agregar a la bolsa",
        )
        self.assertRegex(sheet, r'<form id="ficha-form" method="post"')


class SimilarTests(FichaTestCase):
    def test_similar_cuts_reuse_the_exact_catalogue_cards(self):
        sheet = self.sheet(self.store["bistec"])
        block = sheet.split('class="ficha__relacionados"', 1)[1].split("</section>", 1)[0]
        catalogue = re.sub(
            r"\s+", " ", self.client.get(reverse("ventas:catalogo")).content.decode()
        )
        tiles = re.findall(
            r'<li class="tw-card-shell tw-card-shell--medium producto-card".*?</li>', block
        )
        self.assertTrue(1 <= len(tiles) <= 4)
        for tile in tiles:
            # The catalogue may eagerly fetch its first card, never a recommendation below the fold.
            self.assertIn(tile, catalogue.replace('fetchpriority="high"', 'loading="lazy"'))
        self.assertNotIn(f'data-product-id="{self.store["bistec"].pk}"', block)

    def test_the_breadcrumb_comes_after_the_similar_cuts(self):
        bistec = self.store["bistec"]
        sheet = self.sheet(bistec)
        crumbs = sheet.index('class="ficha__migas"')
        self.assertGreater(crumbs, sheet.index('class="ficha__relacionados"'))
        tail = sheet[crumbs:]
        self.assertIn(f'href="/productos/?category={bistec.category_id}"', tail)
        self.assertIn(f'aria-current="page">{bistec.name}<', tail)
