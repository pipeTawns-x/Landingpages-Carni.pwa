"""The small selector finder of the store reader (`asistente.selectores`)."""

from django.test import SimpleTestCase

from asistente.selectores import parse

PAGE = """
<main>
  <section data-ficha class="ficha caja">
    <img src="/a.webp" alt="one"><br>
    <p class="precio">$1,200.50<span class="unidad"> / kg</span></p>
    <script>var precio = "<p class='precio'>$1</p>";</script>
  </section>
  <ul data-grid>
    <li><a class="enlace" href="/p/1/">+</a></li><li><a href="/p/2/">no class</a></li>
  </ul>
</main>
"""


class SelectorTests(SimpleTestCase):
    def setUp(self):
        self.page = parse(PAGE)

    def test_it_finds_by_tag_class_attribute_and_descendant(self):
        links = self.page.select("ul[data-grid] a.enlace")
        self.assertEqual([a.attrs["href"] for a in links], ["/p/1/"])
        self.assertEqual(len(self.page.select("ul a")), 2)
        self.assertEqual(len(self.page.select("section.ficha.caja")), 1)
        self.assertEqual(len(self.page.select('img[alt="one"]')), 1)
        self.assertEqual(self.page.select("ul section"), [])

    def test_text_reads_the_whole_element_and_own_text_skips_its_children(self):
        price = self.page.first("section[data-ficha] p.precio")
        self.assertEqual(price.text(), "$1,200.50 / kg")
        self.assertEqual(price.own_text(), "$1,200.50")
        self.assertIsNone(self.page.first("p.nada"))

    def test_the_text_of_a_script_is_never_read(self):
        self.assertNotIn("var precio", self.page.text())
        self.assertEqual(len(self.page.select("p.precio")), 1)

    def test_a_page_nested_without_end_is_read_like_any_other(self):
        page = parse("<div>" * 5000 + "<p>al fondo</p>")

        self.assertEqual(page.first("p").text(), "al fondo")
        self.assertEqual(page.text(), "al fondo")
