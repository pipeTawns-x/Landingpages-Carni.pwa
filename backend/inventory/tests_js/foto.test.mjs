// Tests of static/panel/foto.js, the browser upload of a product photo. Run: node --test
// backend/inventory/tests_js/. The shipped module is imported as it is; only the DOM, the
// Supabase client and XMLHttpRequest are stand-ins.
import test from "node:test";
import assert from "node:assert/strict";

import { MENSAJES, iniciar, mensajeDeEstado, revisarArchivo, subirFoto } from "../../static/panel/foto.js";

const MB = 1024 * 1024;

function elementos() {
  const progreso = { value: 0, hidden: true };
  const estado = { textContent: "" };
  const entrada = { files: [], value: "", disabled: false, handler: null,
    addEventListener(_evento, handler) { this.handler = handler; } };
  const raiz = {
    hidden: true,
    dataset: { supabaseUrl: "https://proyecto.supabase.co/", supabaseKey: "sb_publishable_x",
      supabaseJs: "/static/tienda/vendor/supabase-js.mjs", bucket: "product-images", producto: "7",
      maxBytes: String(5 * MB), destino: "id_image_url" },
    querySelector(selector) {
      return { "#foto-archivo": entrada, "[data-foto-estado]": estado, "[data-foto-progreso]": progreso }[selector];
    },
  };
  const destino = { value: "/img/products/old.webp" };
  const vista = { src: "/img/products/old.webp" };
  const documento = {
    getElementById(id) { return id === "foto-producto" ? raiz : id === "id_image_url" ? destino : null; },
    querySelector(selector) { return selector === "[data-foto-vista]" ? vista : null; },
  };
  return { raiz, entrada, estado, progreso, destino, vista, documento };
}

function xhrQueResponde(status, cuerpo = "", { falla = false } = {}) {
  const enviados = [];
  class XHR {
    constructor() { this.headers = {}; this.upload = {}; enviados.push(this); }
    open(metodo, url) { this.metodo = metodo; this.url = url; }
    setRequestHeader(nombre, valor) { this.headers[nombre] = valor; }
    send(cuerpoEnviado) {
      this.cuerpoEnviado = cuerpoEnviado;
      this.upload.onprogress({ lengthComputable: true, loaded: 50, total: 100 });
      if (falla) { this.onerror(); return; }
      this.status = status;
      this.responseText = cuerpo;
      this.onload();
    }
  }
  return { XHR, enviados };
}

const conSesion = (token = "jwt-del-admin") => ({
  auth: { getSession: async () => ({ data: { session: token ? { access_token: token } : null }, error: null }) },
});
const foto = (type = "image/webp", size = 200 * 1024) => ({ type, size, name: "corte" });

test("only jpg, png, webp and avif up to 5 MB pass the browser check", () => {
  for (const tipo of ["image/jpeg", "image/png", "image/webp", "image/avif"]) {
    assert.equal(revisarArchivo(foto(tipo), 5 * MB), "");
  }
  assert.equal(revisarArchivo(foto("image/gif"), 5 * MB), MENSAJES.tipo);
  assert.equal(revisarArchivo(foto("text/html"), 5 * MB), MENSAJES.tipo);
  assert.equal(revisarArchivo(foto("image/png", 5 * MB + 1), 5 * MB), MENSAJES.peso);
  assert.equal(revisarArchivo(foto("image/png", 5 * MB), 5 * MB), "");
});

test("the upload goes to the product's folder with the admin's own token", async () => {
  const { raiz } = elementos();
  const { XHR, enviados } = xhrQueResponde(200, "{}");
  const archivo = foto("image/avif");

  const resultado = await subirFoto({ raiz, archivo, supabase: conSesion(), XHR, aleatorio: () => "abc-123" });

  assert.equal(resultado.ok, true);
  assert.equal(resultado.url, "https://proyecto.supabase.co/storage/v1/object/public/product-images/7/abc-123.avif");
  const [xhr] = enviados;
  assert.equal(xhr.metodo, "POST");
  assert.equal(xhr.url, "https://proyecto.supabase.co/storage/v1/object/product-images/7/abc-123.avif");
  assert.equal(xhr.headers.Authorization, "Bearer jwt-del-admin");
  assert.equal(xhr.headers.apikey, "sb_publishable_x");
  assert.equal(xhr.headers["Content-Type"], "image/avif");
  assert.equal(xhr.headers["x-upsert"], "false");
  assert.equal(xhr.cuerpoEnviado, archivo);
  assert.equal(raiz.querySelector("[data-foto-progreso]").value, 50);
});

test("a bad file never reaches the network", async () => {
  const { raiz } = elementos();
  const { XHR, enviados } = xhrQueResponde(200);

  const resultado = await subirFoto({ raiz, archivo: foto("image/gif"), supabase: conSesion(), XHR, aleatorio: () => "x" });

  assert.deepEqual(resultado, { ok: false, mensaje: MENSAJES.tipo });
  assert.equal(enviados.length, 0);
});

test("without a session the admin is told to sign in again", async () => {
  const { raiz } = elementos();
  const { XHR, enviados } = xhrQueResponde(200);

  const resultado = await subirFoto({ raiz, archivo: foto(), supabase: conSesion(null), XHR, aleatorio: () => "x" });

  assert.deepEqual(resultado, { ok: false, mensaje: MENSAJES.sesion });
  assert.equal(enviados.length, 0);
});

test("each refusal of Storage becomes a message the admin understands", () => {
  assert.equal(mensajeDeEstado(401, ""), MENSAJES.sesion);
  assert.equal(mensajeDeEstado(403, ""), MENSAJES.permiso);
  assert.equal(mensajeDeEstado(413, ""), MENSAJES.peso);
  assert.equal(mensajeDeEstado(400, '{"message":"new row violates row-level security policy"}'), MENSAJES.permiso);
  assert.equal(mensajeDeEstado(400, '{"error":"invalid_mime_type"}'), MENSAJES.tipo);
  assert.equal(mensajeDeEstado(400, '{"message":"The object exceeded the maximum allowed size"}'), MENSAJES.peso);
  assert.equal(mensajeDeEstado(400, '{"message":"jwt expired"}'), MENSAJES.sesion);
  assert.equal(mensajeDeEstado(500, "boom"), MENSAJES.rechazo);
});

test("the page writes the address in the form after a good upload", async () => {
  const piezas = elementos();
  const { XHR } = xhrQueResponde(200);
  const control = iniciar({ documento: piezas.documento, abrirSupabase: async () => conSesion(), XHR, aleatorio: () => "u1" });
  assert.equal(piezas.raiz.hidden, false);

  piezas.entrada.files = [foto("image/png")];
  await control.alCambiar();

  const url = "https://proyecto.supabase.co/storage/v1/object/public/product-images/7/u1.png";
  assert.equal(piezas.destino.value, url);
  assert.equal(piezas.vista.src, url);
  assert.equal(piezas.estado.textContent, MENSAJES.lista);
  assert.equal(piezas.progreso.hidden, false);
  assert.equal(piezas.entrada.disabled, false);
});

test("a refused or failed upload leaves the form as it was and says why", async () => {
  for (const [respuesta, mensaje] of [[xhrQueResponde(403), MENSAJES.permiso], [xhrQueResponde(0, "", { falla: true }), MENSAJES.red]]) {
    const piezas = elementos();
    const control = iniciar({ documento: piezas.documento, abrirSupabase: async () => conSesion(), XHR: respuesta.XHR, aleatorio: () => "u1" });
    piezas.entrada.files = [foto()];
    await control.alCambiar();

    assert.equal(piezas.destino.value, "/img/products/old.webp");
    assert.equal(piezas.estado.textContent, mensaje);
    assert.equal(piezas.progreso.hidden, true);
  }
});

test("a page without the upload block does nothing", () => {
  const documento = { getElementById: () => null };
  assert.equal(iniciar({ documento, abrirSupabase: async () => null, XHR: null, aleatorio: () => "" }), null);
});
