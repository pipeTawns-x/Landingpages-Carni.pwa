// Product photo upload of the panel (templates/inventory/product_form.html, #foto-producto).
//
// The admin's browser puts the photo in the public bucket with the admin's OWN Supabase session:
// the session that /acceso/ left in this origin's storage. Django never touches Storage and holds
// no key that could. A Storage policy decides who may write, where, which types and how much
// (supabase/migrations/20261127000001_product_images_admin_upload.sql); the checks here only spare
// the admin a round trip and say what went wrong in plain words.
//
// After the upload, the public address goes into the form's image_url field. Django checks it
// belongs to this product (inventory/storage.py) when the admin saves the form, with its CSRF
// token, like any other field. Everything stays inside the CSP: this file and the vendored
// supabase-js are served by this site, and the upload goes to the project URL, which connect-src
// allows.

const TIPOS = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/avif": "avif" };

export const MENSAJES = {
  tipo: "La foto debe ser JPG, PNG, WebP o AVIF.",
  peso: "La foto pesa más de 5 MB. Reduce su tamaño e inténtalo de nuevo.",
  sesion: "Tu sesión de Supabase venció. Vuelve a entrar desde /acceso/ y repite la subida.",
  permiso: "Tu cuenta no tiene permiso para subir fotos de productos.",
  red: "No se pudo conectar con Storage. Revisa tu conexión e inténtalo de nuevo.",
  rechazo: "Storage rechazó la foto. Inténtalo de nuevo con otra imagen.",
  subiendo: "Subiendo la foto…",
  lista: "Foto subida. Guarda el producto para conservarla.",
};

export function revisarArchivo(archivo, maxBytes) {
  if (!archivo || !Object.hasOwn(TIPOS, archivo.type)) return MENSAJES.tipo;
  if (archivo.size > maxBytes) return MENSAJES.peso;
  return "";
}

export function mensajeDeEstado(status, cuerpo) {
  if (status === 401) return MENSAJES.sesion;
  if (status === 403) return MENSAJES.permiso;
  if (status === 413) return MENSAJES.peso;
  if (status === 415) return MENSAJES.tipo;
  // Storage answers 400 with its own code in the body for a policy, type or size refusal.
  const texto = typeof cuerpo === "string" ? cuerpo : "";
  if (/row-level security|unauthorized/i.test(texto)) return MENSAJES.permiso;
  if (/payload too large|maximum allowed size|entitytoolarge/i.test(texto)) return MENSAJES.peso;
  if (/mime type|invalid_mime_type/i.test(texto)) return MENSAJES.tipo;
  if (/jwt expired|invalid jwt/i.test(texto)) return MENSAJES.sesion;
  return MENSAJES.rechazo;
}

export function rutaDelObjeto(productoId, tipo, aleatorio) {
  return `${productoId}/${aleatorio}.${TIPOS[tipo]}`;
}

export function direccionPublica(supabaseUrl, bucket, ruta) {
  return `${supabaseUrl.replace(/\/+$/, "")}/storage/v1/object/public/${bucket}/${ruta}`;
}

// POST of the bytes with the admin's token: a new object, and x-upsert false never overwrites
// one. XMLHttpRequest, not fetch: only it reports upload progress. The token travels in the
// Authorization header and is never written anywhere.
function enviar({ XHR, url, token, llave, archivo, alProgreso }) {
  return new Promise((resolve) => {
    const xhr = new XHR();
    xhr.open("POST", url);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.setRequestHeader("apikey", llave);
    xhr.setRequestHeader("Content-Type", archivo.type);
    xhr.setRequestHeader("x-upsert", "false");
    xhr.upload.onprogress = (evento) => {
      if (evento.lengthComputable) alProgreso(Math.round((evento.loaded / evento.total) * 100));
    };
    xhr.onload = () => resolve({ status: xhr.status, cuerpo: xhr.responseText });
    xhr.onerror = () => resolve({ status: 0, cuerpo: "" });
    xhr.send(archivo);
  });
}

export async function subirFoto({ raiz, archivo, supabase, XHR, aleatorio }) {
  const maxBytes = Number(raiz.dataset.maxBytes);
  const problema = revisarArchivo(archivo, maxBytes);
  if (problema) return { ok: false, mensaje: problema };

  const { data, error } = await supabase.auth.getSession();
  const token = !error && data && data.session && data.session.access_token;
  if (typeof token !== "string" || token === "") return { ok: false, mensaje: MENSAJES.sesion };

  const base = raiz.dataset.supabaseUrl.replace(/\/+$/, "");
  const ruta = rutaDelObjeto(raiz.dataset.producto, archivo.type, aleatorio());
  const progreso = raiz.querySelector("[data-foto-progreso]");
  const respuesta = await enviar({
    XHR,
    url: `${base}/storage/v1/object/${raiz.dataset.bucket}/${ruta}`,
    token,
    llave: raiz.dataset.supabaseKey,
    archivo,
    alProgreso: (valor) => {
      progreso.value = valor;
    },
  });
  if (respuesta.status === 0) return { ok: false, mensaje: MENSAJES.red };
  if (respuesta.status < 200 || respuesta.status >= 300) {
    return { ok: false, mensaje: mensajeDeEstado(respuesta.status, respuesta.cuerpo) };
  }
  return { ok: true, mensaje: MENSAJES.lista, url: direccionPublica(base, raiz.dataset.bucket, ruta) };
}

export function iniciar({ documento, abrirSupabase, XHR, aleatorio }) {
  const raiz = documento.getElementById("foto-producto");
  if (!raiz) return null;
  const entrada = raiz.querySelector("#foto-archivo");
  const estado = raiz.querySelector("[data-foto-estado]");
  const progreso = raiz.querySelector("[data-foto-progreso]");
  const destino = documento.getElementById(raiz.dataset.destino);
  let supabase = null;
  let ocupado = false;

  const alCambiar = async () => {
    const archivo = entrada.files && entrada.files[0];
    if (!archivo || ocupado) return;
    ocupado = true;
    entrada.disabled = true;
    progreso.value = 0;
    progreso.hidden = false;
    estado.textContent = MENSAJES.subiendo;
    try {
      supabase = supabase || (await abrirSupabase(raiz));
      const resultado = await subirFoto({ raiz, archivo, supabase, XHR, aleatorio });
      estado.textContent = resultado.mensaje;
      if (resultado.ok) {
        destino.value = resultado.url;
        const vista = documento.querySelector("[data-foto-vista]");
        if (vista) {
          vista.src = resultado.url;
          vista.hidden = false;
        }
      } else {
        progreso.hidden = true;
        entrada.value = "";
      }
    } catch {
      progreso.hidden = true;
      estado.textContent = MENSAJES.red;
    } finally {
      ocupado = false;
      entrada.disabled = false;
    }
  };
  entrada.addEventListener("change", alCambiar);
  raiz.hidden = false;
  return { alCambiar };
}

async function abrirSupabaseDelSitio(raiz) {
  const { createClient } = await import(raiz.dataset.supabaseJs);
  return createClient(raiz.dataset.supabaseUrl, raiz.dataset.supabaseKey, {
    auth: { autoRefreshToken: true, persistSession: true, detectSessionInUrl: false },
  });
}

if (typeof document !== "undefined" && typeof window !== "undefined") {
  iniciar({
    documento: document,
    abrirSupabase: abrirSupabaseDelSitio,
    XHR: window.XMLHttpRequest,
    aleatorio: () => window.crypto.randomUUID(),
  });
}
