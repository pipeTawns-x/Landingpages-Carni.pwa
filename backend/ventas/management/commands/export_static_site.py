"""Export the store pages as a static site, for GitHub Pages and Netlify.

    manage.py preview_seed --settings=config.settings_preview
    manage.py export_static_site --settings=config.settings_preview --out DIR --base /Repo/

The pages are the preview's: the catalogue of supabase/seed.sql on SQLite. The command refuses to
run anywhere else, so a copy never holds data read from Supabase.

It renders the store pages with the test client and follows the links between them, writes each
page as `<path>/index.html`, copies the static files and the public folder (WHITENOISE_ROOT), and
rewrites every root-absolute address that points into the copy so it starts with the base path the
host serves the site from: GitHub Pages serves this repository from /Landingpages-Carni.pwa/,
Netlify from /.

The copy has no server, so its forms cannot send anything. Every page loads `demo.js`, which stops a
form that would post and tells the visitor so.
"""

import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test import Client

from ventas import lectores

START_PAGES = ("/", "/productos/", "/acceso/", "/carrito/", "/privacidad/", "/hasta-pronto/")
PAGE_PREFIXES = ("/productos/", "/acceso/", "/carrito/", "/privacidad/", "/hasta-pronto/")
# A static host answers the same file whatever the query string, so the copy cannot page the
# catalogue with ?page=N: it lists every product on one page. Filtering by category becomes a
# folder per category, and every link to `/productos/?category=N` is pointed at it.
ALL_PRODUCTS = 100_000
CATEGORY_LINK = re.compile(r"/productos/\?category=(\d+)(?=[\"'#])")
# Static files of Django's own apps: no store page loads them.
SKIPPED_STATIC_PREFIXES = ("admin/", "rest_framework/")
TEXT_SUFFIXES = {".html", ".css", ".js", ".json", ".webmanifest", ".svg"}
# The addresses of the store before Django served it, so old links still land on a page.
LEGACY_REDIRECTS = {"products.html": "productos/", "accessweb.html": "acceso/"}

DEMO_NOTICE = (
    "Esta es una vista de demostración: aquí no se pueden hacer pedidos ni iniciar sesión."
)
DEMO_SCRIPT = """// Static copy of the store: no server answers its forms, so a form that would post
// is stopped here, before the page's own handlers, and the visitor is told why.
document.addEventListener(
  'submit',
  (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method.toLowerCase() !== 'post') return;
    event.preventDefault();
    event.stopImmediatePropagation();
    document.querySelector('[data-demo-notice]')?.remove();
    const notice = document.createElement('div');
    notice.setAttribute('role', 'status');
    notice.setAttribute('data-demo-notice', '');
    notice.textContent = __NOTICE__;
    Object.assign(notice.style, {
      position: 'fixed',
      left: '50%',
      bottom: '24px',
      transform: 'translateX(-50%)',
      zIndex: '2147483647',
      maxWidth: 'min(92vw, 440px)',
      padding: '14px 18px',
      borderRadius: '12px',
      background: '#1c1917',
      color: '#fafaf9',
      font: '500 15px/1.4 system-ui, sans-serif',
      boxShadow: '0 10px 30px rgba(0, 0, 0, 0.35)',
      textAlign: 'center',
    });
    document.body.append(notice);
    setTimeout(() => notice.remove(), 5000);
  },
  true,
);
"""


class _LinkParser(HTMLParser):
    """Collect the root-absolute addresses of a page: the pages it links and the files it loads."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pages = set()
        self.assets = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if not value:
                continue
            if tag == "a" and name == "href":
                self.pages.add(value)
            elif name in {"src", "poster"} or (tag == "link" and name == "href"):
                self.assets.add(value)
            elif name in {"srcset", "imagesrcset"}:
                self.assets.update(part.strip().split(" ")[0] for part in value.split(","))


def _site_path(address: str) -> str | None:
    """The path of an address of this same site, or None for another site or a bare fragment."""
    parts = urlsplit(address)
    if parts.scheme or parts.netloc or not parts.path.startswith("/") or address.startswith("//"):
        return None
    return parts.path


def _page_request(address: str) -> tuple[str, str] | None:
    """The address to request and the folder of the copy it is saved in, for a store page link.

    A plain path is saved under itself. A category of the catalogue (`/productos/?category=N`)
    is saved under /productos/categoria/N/. Any other query string has no static copy.
    """
    parts = urlsplit(address)
    path = _site_path(address)
    if not path or not _is_store_page(path):
        return None
    if not parts.query:
        return path, path
    category = re.fullmatch(r"category=(\d+)", parts.query)
    if path == "/productos/" and category:
        return f"{path}?{parts.query}", f"/productos/categoria/{category.group(1)}/"
    return None


def _is_store_page(path: str) -> bool:
    return path == "/" or path.startswith(PAGE_PREFIXES)


def rewrite_root_paths(text: str, base: str, roots: set[str], *, html: bool) -> str:
    """Prefix with `base` every root-absolute address that starts with one of `roots`.

    Only an address whose first segment is a file or folder of the copy is rewritten, so a lone
    "/" in a script (a path separator, a division) is left alone. In HTML a bare "/" inside an
    href, src or action is the home page and is rewritten too.
    """
    if base == "/" or not roots:
        return text
    names = "|".join(re.escape(root) for root in sorted(roots, key=len, reverse=True))
    segment = re.compile(r"""(?P<lead>["'(`\s,])/(?=(?:""" + names + r""")(?:[/"'?#)`\s,]|$))""")
    text = segment.sub(lambda match: match.group("lead") + base, text)
    if html:
        home = re.compile(r"""(?P<lead>\b(?:href|src|action)=["'])/(?=["'?#])""")
        text = home.sub(lambda match: match.group("lead") + base, text)
    return text


class Command(BaseCommand):
    help = "Write the store pages of the preview as a static site."

    def add_arguments(self, parser):
        parser.add_argument("--out", required=True, help="An empty or new folder for the copy.")
        parser.add_argument(
            "--base",
            default="/",
            help="The path the host serves the copy from, such as /Landingpages-Carni.pwa/.",
        )

    def handle(self, *args, **options):
        if not getattr(settings, "CARNI_PREVIEW", False) or connection.vendor != "sqlite":
            raise CommandError(
                "export_static_site runs only with the preview settings, on SQLite: "
                "--settings=config.settings_preview, after preview_seed."
            )
        base = options["base"]
        if not (base.startswith("/") and base.endswith("/")) or "//" in base:
            raise CommandError(f"--base must start and end with one slash, not {base!r}.")
        out = Path(options["out"]).resolve()
        if out.exists() and any(out.iterdir()):
            raise CommandError(f"{out} is not empty: give a new or empty folder.")
        out.mkdir(parents=True, exist_ok=True)

        pages = self._export_pages(out)
        static_count = self._copy_static(out / "static")
        public_count = self._copy_public(out)
        notice = json.dumps(DEMO_NOTICE, ensure_ascii=False)
        (out / "demo.js").write_text(DEMO_SCRIPT.replace("__NOTICE__", notice), encoding="utf-8")
        (out / "404.html").write_text(
            '<!doctype html><html lang="es"><meta charset="utf-8">'
            "<title>Página no encontrada</title>"
            '<p>Esta página no existe. <a href="/">Volver a la tienda</a>.</p></html>\n',
            encoding="utf-8",
        )
        (out / ".nojekyll").write_text("", encoding="utf-8")

        roots = {entry.name for entry in out.iterdir() if not entry.name.startswith(".")}
        for path in out.rglob("*"):
            if path.is_file() and path.suffix in TEXT_SUFFIXES:
                original = path.read_text(encoding="utf-8", errors="surrogateescape")
                changed = rewrite_root_paths(original, base, roots, html=path.suffix == ".html")
                if changed != original:
                    path.write_text(changed, encoding="utf-8", errors="surrogateescape")

        for name, target in LEGACY_REDIRECTS.items():
            address = f"{base}{target}"
            (out / name).write_text(
                f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" '
                f'content="0; url={address}"><a href="{address}">{address}</a>\n',
                encoding="utf-8",
            )

        self.stdout.write(
            f"Exported {pages} pages, {static_count} static files and {public_count} public "
            f"files to {out} (base {base})."
        )

    def _export_pages(self, out: Path) -> int:
        from ventas.views import productos as product_views

        page_size = product_views.CATALOG_PER_PAGE
        product_views.CATALOG_PER_PAGE = ALL_PRODUCTS
        try:
            return self._crawl(out)
        finally:
            product_views.CATALOG_PER_PAGE = page_size

    def _crawl(self, out: Path) -> int:
        host = "127.0.0.1" if "127.0.0.1" in settings.ALLOWED_HOSTS else "testserver"
        # It opens every page of the store at once, over the limit of pages a minute.
        client = Client(HTTP_HOST=host, headers={lectores.HEADER: lectores.pase()})
        queue = [(page, page) for page in START_PAGES]
        seen = {folder for _, folder in queue}
        written = 0
        while queue:
            address, folder = queue.pop(0)
            response = client.get(address)
            if response.status_code != 200 or "text/html" not in response.get("Content-Type", ""):
                if address in START_PAGES:
                    self.stderr.write(f"{address} answered {response.status_code}: not exported.")
                continue
            html = response.content.decode(response.charset or "utf-8")
            parser = _LinkParser()
            parser.feed(html)
            for link in parser.pages:
                request = _page_request(link)
                if request and request[1] not in seen:
                    seen.add(request[1])
                    queue.append(request)

            html = CATEGORY_LINK.sub(r"/productos/categoria/\1/", html)
            html = html.replace("</head>", '<script src="/demo.js" defer></script></head>', 1)
            target = out / folder.strip("/") / "index.html" if folder != "/" else out / "index.html"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(html, encoding="utf-8")
            written += 1
        return written

    def _copy_static(self, destination: Path) -> int:
        copied = 0
        for finder in finders.get_finders():
            for relative, storage in finder.list(["*.map"]):
                if relative.startswith(SKIPPED_STATIC_PREFIXES):
                    continue
                target = destination / relative
                if target.exists():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(storage.path(relative), target)
                copied += 1
        return copied

    def _copy_public(self, out: Path) -> int:
        public = getattr(settings, "WHITENOISE_ROOT", None)
        if not public or not Path(public).is_dir():
            return 0
        copied = 0
        for source in Path(public).rglob("*"):
            if source.is_file() and not source.name.startswith("."):
                target = out / source.relative_to(public)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                copied += 1
        return copied
