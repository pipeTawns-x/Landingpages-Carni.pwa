"""Tests of `export_static_site`: the static copy of the store for GitHub Pages and Netlify."""

import io
import tempfile
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from config.urls_preview import PreviewGateway
from inventory.models import Category
from ventas import catalog
from ventas.management.commands.export_static_site import DEMO_NOTICE, rewrite_root_paths
from ventas.views.productos import CATALOG_PER_PAGE

BASE = "/Landingpages-Carni.pwa/"


class RewriteRootPathsTests(SimpleTestCase):
    roots = {"productos", "static", "img", "index.html"}

    def test_prefixes_addresses_that_point_into_the_copy(self):
        html = '<a href="/productos/7/">x</a><img src="/img/res.webp"><link href="/static/a.css">'

        result = rewrite_root_paths(html, BASE, self.roots, html=True)

        self.assertIn(f'href="{BASE}productos/7/"', result)
        self.assertIn(f'src="{BASE}img/res.webp"', result)
        self.assertIn(f'href="{BASE}static/a.css"', result)

    def test_a_bare_slash_in_an_html_link_is_the_home_page(self):
        result = rewrite_root_paths(
            '<a href="/">Inicio</a><a href="/#faq">', BASE, self.roots, html=True
        )
        self.assertEqual(result, f'<a href="{BASE}">Inicio</a><a href="{BASE}#faq">')

    def test_scripts_keep_a_lone_slash_and_other_sites(self):
        js = (
            'p.split("/");u="https://cdn.x/img/a.png";v="//cdn.x/static/b.js";w=`/productos/${id}/`'
        )

        result = rewrite_root_paths(js, BASE, self.roots, html=False)

        self.assertIn('p.split("/")', result)
        self.assertIn('"https://cdn.x/img/a.png"', result)
        self.assertIn('"//cdn.x/static/b.js"', result)
        self.assertIn(f"`{BASE}productos/${{id}}/`", result)

    def test_css_urls_and_srcset_entries_are_prefixed(self):
        text = 'a{background:url(/img/a.webp)} <img srcset="/img/a.webp 1x, /img/b.webp 2x">'

        result = rewrite_root_paths(text, BASE, self.roots, html=True)

        self.assertIn(f"url({BASE}img/a.webp)", result)
        self.assertIn(f'srcset="{BASE}img/a.webp 1x, {BASE}img/b.webp 2x"', result)

    def test_the_root_base_changes_nothing(self):
        html = '<a href="/productos/">x</a>'

        self.assertEqual(rewrite_root_paths(html, "/", self.roots, html=True), html)


class ExportGuardTests(TestCase):
    def test_refuses_outside_the_preview_settings(self):
        with (
            tempfile.TemporaryDirectory() as out,
            self.assertRaisesMessage(CommandError, "preview settings"),
        ):
            call_command("export_static_site", "--out", out, verbosity=0)

    @override_settings(CARNI_PREVIEW=True)
    def test_refuses_a_folder_that_is_not_empty(self):
        with tempfile.TemporaryDirectory() as out:
            (Path(out) / "keep.txt").write_text("mine", encoding="utf-8")

            with self.assertRaisesMessage(CommandError, "is not empty"):
                call_command("export_static_site", "--out", out, verbosity=0)

            self.assertEqual((Path(out) / "keep.txt").read_text(encoding="utf-8"), "mine")

    @override_settings(CARNI_PREVIEW=True)
    def test_refuses_a_base_without_both_slashes(self):
        with tempfile.TemporaryDirectory() as out, self.assertRaisesMessage(CommandError, "--base"):
            call_command("export_static_site", "--out", out, "--base", "/repo", verbosity=0)


@override_settings(ROOT_URLCONF="config.urls_preview", CARNI_PREVIEW=True, STORE_PAGES_PER_MINUTE=1)
class ExportStoreTests(TestCase):
    def setUp(self):
        call_command("preview_seed", verbosity=0)
        patcher = mock.patch("ventas.services.get_gateway", return_value=PreviewGateway())
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "site"
        self.report = io.StringIO()
        call_command(
            "export_static_site", "--out", str(self.out), "--base", BASE, stdout=self.report
        )

    def test_writes_the_store_pages_and_every_product(self):
        for page in ("index.html", "productos/index.html", "acceso/index.html"):
            with self.subTest(page=page):
                self.assertTrue((self.out / page).is_file())
        exported = {int(folder.name) for folder in self._product_pages()}
        active = set(catalog.active_products().values_list("pk", flat=True))
        self.assertGreater(len(active), CATALOG_PER_PAGE)
        self.assertEqual(exported, active)
        self.assertIn("Exported", self.report.getvalue())

    def test_the_catalogue_lists_every_product_on_one_page(self):
        catalogue = (self.out / "productos" / "index.html").read_text(encoding="utf-8")

        for pk in catalog.active_products().values_list("pk", flat=True):
            with self.subTest(pk=pk):
                self.assertIn(f'href="{BASE}productos/{pk}/"', catalogue)

    def test_each_category_is_a_page_and_its_links_point_to_it(self):
        category = Category.objects.filter(is_active=True).order_by("order", "name").first()
        page = self.out / "productos" / "categoria" / str(category.pk) / "index.html"

        self.assertTrue(page.is_file())
        catalogue = (self.out / "productos" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{BASE}productos/categoria/{category.pk}/"', catalogue)
        self.assertNotIn("?category=", catalogue)

    def test_no_panel_page_is_exported(self):
        self.assertFalse((self.out / "panel").exists())

    def test_pages_point_into_the_copy_and_load_the_demo_script(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")

        self.assertIn(f'<script src="{BASE}demo.js" defer></script>', home)
        self.assertNotIn('href="/productos/', home)
        self.assertIn(f'href="{BASE}productos/', home)
        self.assertIn(DEMO_NOTICE, (self.out / "demo.js").read_text(encoding="utf-8"))

    def test_old_addresses_redirect_to_the_django_pages(self):
        redirect = (self.out / "products.html").read_text(encoding="utf-8")

        self.assertIn(f"url={BASE}productos/", redirect)
        self.assertTrue((self.out / ".nojekyll").is_file())
        self.assertTrue((self.out / "404.html").is_file())

    def _product_pages(self):
        return [
            path.parent
            for path in (self.out / "productos").glob("*/index.html")
            if path.parent.name.isdigit()
        ]
