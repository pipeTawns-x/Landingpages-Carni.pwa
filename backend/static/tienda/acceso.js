// Sign in and sign up (/acceso/). Loaded by acceso.html as one external module.
//
// Supabase Auth runs in the browser. This script gets everything it needs from the data-*
// attributes of #acceso (the project URL, the publishable key, where to post the token, where to
// go next); nothing here is a secret and nothing is read from another site. The supabase-js
// build is the one in static/tienda/vendor/, loaded on demand.
//
// After signing in: an admin is handed to the panel (POST of the access token to the sesion
// address, same origin, then the panel); anyone else opens their account in the store (POST to the
// cuenta address) and goes to the products. With ?salir=1 (where the panel sends people after
// closing its session) the Supabase session of this browser and the one of the store are closed
// before the forms are usable.
//
// Six-digit codes (#form-verificar): a new account confirms its mail and then, when SMS is on
// (data-sms="si"), its phone with updateUser; #form-codigo signs in with a code instead of the
// password and answers the same whether there is an account or not. Supabase Auth makes, sends,
// expires and checks every code; this page only asks and shows the answer. Every call that sends
// something carries a Turnstile token (data-captcha-key), which Supabase Auth verifies, except the
// first SMS of an account (updateUser takes none): that one needs its session, and Supabase Auth
// makes each account wait a minute between messages ([auth.sms] max_frequency).
//
// A forgotten password: the mail Supabase sends links back here with a one-use key in the fragment
// (#type=recovery&token_hash=…, supabase/templates/recovery.html); the page trades it for a session,
// asks for the new password twice, closes the other sessions and opens the store.

const raiz = document.getElementById("acceso");
const aviso = document.getElementById("acceso-aviso");
const formIngresar = document.getElementById("form-ingresar");
const formRegistro = document.getElementById("form-registro");
const formRecuperar = document.getElementById("form-recuperar");
const formNueva = document.getElementById("form-nueva");
const formCodigo = document.getElementById("form-codigo");
const formVerificar = document.getElementById("form-verificar");
const formTelefono = document.getElementById("form-telefono");
const FORMULARIOS = [formIngresar, formRegistro, formRecuperar, formNueva, formCodigo, formVerificar, formTelefono];

// Whether this store sends SMS. Without it the phone is only written down, never verified.
const SMS = raiz.dataset.sms === "si";
const TURNSTILE = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
const MAX_INTENTOS = 5; // Wrong codes before asking for a new one; Supabase Auth has its own limit.
const ESPERA_REENVIO = 60; // Seconds.

const ERROR_SALIDA = "No se pudo cerrar tu sesión en este navegador. Borra los datos del sitio y recarga la página antes de entrar o registrarte.";
const ERROR_CUENTA = "Tus datos están bien, pero la tienda no pudo abrir tu cuenta. Inicia sesión otra vez.";
const AVISO_ENLACE = "Si ese correo tiene una cuenta, te llega un mensaje con el enlace. Revisa también el correo no deseado.";
const ENLACE_VENCIDO = "Ese enlace ya venció o ya se usó. Pide uno nuevo.";
const SIN_CONEXION = "No hay conexión con el servidor. Revisa tu internet e inténtalo de nuevo.";
const SIN_CIERRE = "Tu contraseña quedó guardada, pero no pudimos cerrar tus otras sesiones. Guárdala otra vez.";
const CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TELEFONO = /^\d{10}$/;
const SIN_CAPTCHA = "No pudimos cargar la verificación contra robots. Revisa tu internet o tu bloqueador de anuncios y recarga la página.";
const DEMASIADOS = "Demasiados intentos con este código. Pide uno nuevo.";
const ESPERA_CODIGO = "Espera un minuto antes de pedir otro código.";
const TELEFONO_RECHAZADO = "No pudimos mandar un código a ese número. Revisa que sea tuyo o escribe otro.";
const SMS_CAIDO = "No pudimos mandar el SMS en este momento. Inténtalo en un rato o entra sin verificar tu teléfono.";

const MENSAJES = {
  invalid_credentials: "Correo o contraseña incorrectos.",
  email_not_confirmed: "Confirma tu correo antes de entrar: te enviamos un mensaje.",
  weak_password: "La contraseña es muy débil. Usa al menos 8 caracteres, con letras y números.",
  over_request_rate_limit: "Demasiados intentos. Espera unos minutos e inténtalo de nuevo.",
  over_email_send_rate_limit: ESPERA_CODIGO,
  over_sms_send_rate_limit: ESPERA_CODIGO,
  otp_expired: "Ese código no es o ya venció. Revisa el último que te llegó o pide uno nuevo.",
  captcha_missing: SIN_CAPTCHA,
  captcha_failed: "La verificación contra robots no pasó. Inténtalo otra vez.",
  signup_disabled: "El registro de cuentas está desactivado por ahora.",
  same_password: "Usa una contraseña distinta a la que tenías.",
  session_not_found: ENLACE_VENCIDO,
};

function sinConexion(error) {
  return /failed to fetch|networkerror|load failed/i.test(error.message || "");
}

function mensajeDe(error, porDefecto) {
  if (error && MENSAJES[error.code]) return MENSAJES[error.code];
  if (error && error.message === "Invalid login credentials") return MENSAJES.invalid_credentials;
  if (error && sinConexion(error)) return SIN_CONEXION;
  return porDefecto;
}

function mostrarAviso(texto) {
  aviso.textContent = texto;
  aviso.removeAttribute("data-admin");
}

function mostrarError(formulario, texto) {
  formulario.querySelector("[data-error]").textContent = texto;
}

function limpiarErrores() {
  for (const lugar of raiz.querySelectorAll("[data-error]")) lugar.textContent = "";
}

// Errors that say nothing about whether an account exists, so the page can show them.
function errorVisible(error) {
  return Boolean(error) && (sinConexion(error)
    || ["captcha_missing", "captcha_failed", "over_request_rate_limit"].includes(error.code));
}

// --- Cloudflare Turnstile ----------------------------------------------------------------------

// One widget per form, run when the form is sent: each token works once.
function crearCaptcha(llave) {
  let guion = null;
  const cajas = new Map();

  function cargar() {
    if (!guion) {
      guion = new Promise((listo, falla) => {
        const script = document.createElement("script");
        script.src = TURNSTILE;
        script.async = true;
        script.onload = () => listo(window.turnstile);
        script.onerror = () => {
          guion = null;
          falla(new Error("captcha"));
        };
        document.head.append(script);
      });
    }
    return guion;
  }

  async function ficha(formulario) {
    const turnstile = await cargar();
    const lugar = formulario.querySelector("[data-captcha]");
    return new Promise((listo, falla) => {
      let caja = cajas.get(lugar);
      if (caja) {
        turnstile.reset(caja.id);
      } else {
        caja = {};
        cajas.set(lugar, caja);
        const fallar = () => caja.falla(new Error("captcha"));
        caja.id = turnstile.render(lugar, {
          sitekey: llave,
          language: "es",
          execution: "execute",
          appearance: "interaction-only",
          callback: (valor) => caja.listo(valor),
          "error-callback": fallar,
          "timeout-callback": fallar,
        });
      }
      caja.listo = listo;
      caja.falla = falla;
      turnstile.execute(lugar);
    });
  }

  return { cargar, ficha };
}

const captcha = raiz.dataset.captchaKey ? crearCaptcha(raiz.dataset.captchaKey) : null;

// Calls Supabase Auth with a fresh captcha token, or answers with the reason there is none.
async function conFicha(formulario, llamada) {
  if (!captcha) return llamada({});
  let captchaToken;
  try {
    captchaToken = await captcha.ficha(formulario);
  } catch {
    return { data: {}, error: { code: "captcha_missing" } };
  }
  return llamada({ captchaToken });
}

// --- The switch between the forms ----------------------------------------------------------------

function cambiarModo(modo) {
  if (raiz.dataset.modo === modo) return;
  // What was said about the password does not follow the person to the other forms.
  if (["recuperar", "nueva"].includes(raiz.dataset.modo)) mostrarAviso("");
  raiz.dataset.modo = modo;
  limpiarErrores();
  // The other forms are invisible, not removed: the focus moves to the one that is showing.
  raiz.querySelector(`#form-${modo} input`).focus({ preventScroll: true });
}

for (const boton of raiz.querySelectorAll("[data-accion]")) {
  boton.addEventListener("click", () => {
    cambiarModo(boton.dataset.accion.slice("ver-".length));
  });
}

// --- Busy state --------------------------------------------------------------------------------

let autenticando = false;

async function ocupado(formulario, texto, tarea) {
  // The forms change the session: serialize them together, including programmatic submits.
  if (autenticando) return;
  autenticando = true;
  const boton = formulario.querySelector('button[type="submit"]');
  const original = boton.textContent;
  for (const form of FORMULARIOS) {
    form.querySelector('button[type="submit"]').disabled = true;
  }
  boton.textContent = texto;
  try {
    return await tarea();
  } catch {
    mostrarError(formulario, "No se pudo completar el acceso. Inténtalo de nuevo.");
  } finally {
    autenticando = false;
    for (const form of FORMULARIOS) {
      form.querySelector('button[type="submit"]').disabled = false;
    }
    boton.textContent = original;
  }
}

// --- Supabase ----------------------------------------------------------------------------------

async function abrirSupabase() {
  const { createClient } = await import(raiz.dataset.supabaseJs);
  return createClient(raiz.dataset.supabaseUrl, raiz.dataset.supabaseKey, {
    auth: { autoRefreshToken: true, persistSession: true, detectSessionInUrl: false },
  });
}

// Closes the session of this browser. auth-js reports an error before it clears the local
// copy, so when it fails the stored session is removed by hand: leaving it would keep the
// person signed in after they asked to leave.
async function cerrarSesion(supabase) {
  try {
    const { error } = await supabase.auth.signOut({ scope: "local" });
    if (!error) return true;
  } catch {
    // A rejected transport must use the same verified local fallback as an error response.
  }
  try {
    const clave = supabase.auth.storageKey;
    if (typeof clave === "string" && clave) window.localStorage.removeItem(clave);
    return typeof clave === "string" && clave !== "" && window.localStorage.getItem(clave) === null;
  } catch {
    return false;
  }
}

async function esAdmin(supabase, usuario) {
  const { data, error } = await supabase.from("profiles").select("role").eq("id", usuario.id).single();
  return !error && data !== null && data.role === "admin";
}

// Posts the token to the panel's handoff. Recién emitido: the panel refuses an old token, so the
// session is refreshed first. The token travels only in the body of the POST.
async function entregarAlPanel(supabase) {
  const { data, error } = await supabase.auth.refreshSession();
  const token = error ? null : data.session && data.session.access_token;
  if (typeof token !== "string" || token.trim() === "") return false;
  const cuerpo = new FormData();
  cuerpo.set("access_token", token);
  try {
    const respuesta = await fetch(raiz.dataset.sesionUrl, {
      method: "POST",
      body: cuerpo,
      credentials: "same-origin",
      redirect: "follow",
    });
    return respuesta.ok;
  } catch {
    return false;
  }
}

// The session of the store, which says whose purchase it is: opened (POST) with the key Supabase
// has just given, closed (DELETE) without one. The key travels only in the header. When the
// store refuses the account (403) its reason comes back in `detail`.
async function cuentaEnLaTienda(metodo, llave, datos) {
  const headers = { "X-CSRFToken": raiz.querySelector('[name="csrfmiddlewaretoken"]').value };
  if (llave) headers.Authorization = `Bearer ${llave}`;
  if (datos) headers["Content-Type"] = "application/json";
  const body = datos && JSON.stringify(datos);
  try {
    const respuesta = await fetch(raiz.dataset.cuentaUrl, { method: metodo, headers, body, credentials: "same-origin" });
    if (respuesta.ok) return { ok: true, detail: "" };
    const cuerpo = respuesta.status === 403 ? await respuesta.json().catch(() => ({})) : {};
    return { ok: false, detail: typeof cuerpo.detail === "string" ? cuerpo.detail : "" };
  } catch {
    return { ok: false, detail: "" };
  }
}

// --- Signed in ----------------------------------------------------------------------------------

// The panel for the owner, the account of the store for everyone else.
async function entrar(supabase, formulario, sesion, admin) {
  if (admin === undefined) admin = await esAdmin(supabase, sesion.user);
  if (!admin && new URLSearchParams(window.location.search).get("admin") === "true") {
    await cerrarSesion(supabase);
    return mostrarError(formulario, "Acceso denegado. Solo personal autorizado.");
  }
  if (admin) {
    if (!(await entregarAlPanel(supabase))) {
      return mostrarError(formulario, "No se pudo abrir el panel. Inténtalo de nuevo.");
    }
    window.location.replace(raiz.dataset.panelUrl);
    return;
  }
  const cuenta = await cuentaEnLaTienda("POST", sesion.access_token);
  if (!cuenta.ok) {
    if (cuenta.detail) await cerrarSesion(supabase);
    return mostrarError(formulario, cuenta.detail || ERROR_CUENTA);
  }
  window.location.replace(raiz.dataset.tiendaUrl);
}

// After a password or a mail code: a customer with an unverified phone goes through that step
// first. `telefonoNuevo` is the one of an account that is being created right now.
async function seguir(supabase, formulario, sesion, telefonoNuevo) {
  const admin = await esAdmin(supabase, sesion.user);
  const soloPersonal = new URLSearchParams(window.location.search).get("admin") === "true";
  if (SMS && !admin && !soloPersonal) {
    if (telefonoNuevo) return confirmarTelefono(supabase, sesion, telefonoNuevo, "alta");
    const usuario = sesion.user || {};
    const escrito = (usuario.user_metadata && usuario.user_metadata.phone) || "";
    if (!usuario.phone_confirmed_at && TELEFONO.test(escrito)) {
      return confirmarTelefono(supabase, sesion, `+52${escrito}`, "reanudar");
    }
  }
  return entrar(supabase, formulario, sesion, admin);
}

// --- Six-digit codes ----------------------------------------------------------------------------

// The code on screen: what it is for (`alta-correo`, `alta-telefono` or `entrada`), by which
// channel it went and, for a phone, the session that is confirming it.
let pendiente = null;
let intentos = 0;
let reloj = null;

function marcarCodigo(estado) {
  formVerificar.querySelector("[data-codigo]").dataset.estado = estado;
}

function contarReenvio() {
  const boton = formVerificar.querySelector("[data-reenviar]");
  let quedan = ESPERA_REENVIO;
  const pintar = () => {
    boton.disabled = quedan > 0;
    boton.textContent = quedan > 0 ? `Reenviar código en ${quedan} s` : "Reenviar código";
  };
  clearInterval(reloj);
  pintar();
  reloj = setInterval(() => {
    quedan -= 1;
    pintar();
    if (quedan <= 0) clearInterval(reloj);
  }, 1000);
}

function telefonoLegible(telefono) {
  return telefono.slice(-10).replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
}

function textoDestino({ para, canal, correo, telefono }) {
  const destino = canal === "sms" ? telefonoLegible(telefono) : correo;
  if (para === "alta-correo") {
    return `Mandamos un código de 6 números a ${destino}. ¿Ya tenías cuenta con ese correo? Entonces inicia sesión.`;
  }
  if (para === "alta-telefono") {
    return `Si el ${destino} se puede usar, te llega un SMS con 6 números. ¿No llega? Cambia el número.`;
  }
  return `Si ${destino} tiene una cuenta, te llega un código de 6 números en un momento.`;
}

function mostrarCodigo(estado) {
  pendiente = estado;
  intentos = 0;
  formVerificar.elements.code.value = "";
  marcarCodigo("");
  const titulo = estado.canal === "sms" ? "Revisa tus mensajes" : "Revisa tu correo";
  formVerificar.querySelector("[data-titulo]").textContent = titulo;
  formVerificar.querySelector("[data-destino]").textContent = textoDestino(estado);
  const pasos = formVerificar.querySelector("[data-pasos]");
  pasos.hidden = estado.para === "entrada";
  pasos.dataset.paso = estado.para === "alta-telefono" ? "3" : "2";
  formVerificar.querySelector("[data-cambiar-numero]").hidden = estado.para !== "alta-telefono";
  formVerificar.querySelector("[data-volver]").hidden = estado.para === "alta-telefono";
  formVerificar.querySelector("[data-nota-buzon]").hidden = !raiz.dataset.buzon;
  mostrarAviso("");
  cambiarModo("verificar");
  // Already on this screen (mail step to SMS step): the focus still goes back to the boxes.
  limpiarErrores();
  formVerificar.querySelector("input").focus({ preventScroll: true });
  contarReenvio();
}

// The phone form: to write another number, or when the SMS could not be sent. Leaving the phone
// for later is offered to whoever already had the account, and to anyone when sending failed.
function mostrarTelefono(estado, error) {
  pendiente = estado;
  cambiarModo("telefono");
  const rechazado = Boolean(error) && error.code === "validation_failed";
  formTelefono.querySelector("[data-sin-verificar]").hidden = !(estado.motivo === "reanudar" || (error && !rechazado));
  const texto = !error ? "" : rechazado ? TELEFONO_RECHAZADO : mensajeDe(error, SMS_CAIDO);
  mostrarError(formTelefono, texto);
}

async function confirmarTelefono(supabase, sesion, telefono, motivo) {
  const estado = { para: "alta-telefono", canal: "sms", telefono, sesion, motivo };
  const { error } = await supabase.auth.updateUser({ phone: telefono });
  // The number of another account reads like a free one, so nobody finds out who buys here.
  if (error && error.code !== "phone_exists") return mostrarTelefono(estado, error);
  return mostrarCodigo(estado);
}

// Asks Supabase Auth for the code of a step: the first one of a sign-in, or a new one of any.
function pedirCodigo(supabase, formulario, { para, canal, correo, telefono }) {
  if (para === "alta-correo") {
    return conFicha(formulario, (ficha) => supabase.auth.resend({ type: "signup", email: correo, options: ficha }));
  }
  if (para === "alta-telefono") {
    return conFicha(formulario, (ficha) => supabase.auth.resend({ type: "phone_change", phone: telefono, options: ficha }));
  }
  return conFicha(formulario, (ficha) => supabase.auth.signInWithOtp(canal === "sms"
    ? { phone: telefono, options: { shouldCreateUser: false, channel: "sms", ...ficha } }
    : { email: correo, options: { shouldCreateUser: false, ...ficha } }));
}

function iniciarCodigos(supabase, esperarSalida) {
  formCodigo.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    const destino = formCodigo.elements.destino.value.trim();
    const digitos = destino.replace(/[\s()-]/g, "");
    let estado;
    if (CORREO.test(destino)) estado = { para: "entrada", canal: "correo", correo: destino };
    else if (SMS && TELEFONO.test(digitos)) estado = { para: "entrada", canal: "sms", telefono: `+52${digitos}` };
    else {
      return mostrarError(formCodigo, SMS ? "Escribe tu correo o tu teléfono de 10 dígitos." : "Escribe un correo válido.");
    }

    await ocupado(formCodigo, "Enviando…", async () => {
      if (!(await esperarSalida())) return mostrarError(formCodigo, ERROR_SALIDA);
      const { error } = await pedirCodigo(supabase, formCodigo, estado);
      // Anything else (no such account, one asked a moment ago) reads like a sent code.
      if (errorVisible(error)) return mostrarError(formCodigo, mensajeDe(error, SIN_CONEXION));
      mostrarCodigo(estado);
    });
  });

  formVerificar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!pendiente) return;
    limpiarErrores();
    const campo = formVerificar.elements.code;
    const codigo = campo.value.replace(/\D/g, "");
    if (codigo.length !== 6) return mostrarError(formVerificar, "Escribe los 6 números del código.");
    if (intentos >= MAX_INTENTOS) return mostrarError(formVerificar, DEMASIADOS);

    await ocupado(formVerificar, "Comprobando…", async () => {
      if (!(await esperarSalida())) return mostrarError(formVerificar, ERROR_SALIDA);
      const { para, canal, correo, telefono } = pendiente;
      const prueba = para === "alta-telefono"
        ? { type: "phone_change", phone: telefono, token: codigo }
        : canal === "sms"
          ? { type: "sms", phone: telefono, token: codigo }
          : { type: "email", email: correo, token: codigo };
      const { data, error } = await supabase.auth.verifyOtp(prueba);
      if (error) {
        if (error.code === "otp_expired") intentos += 1;
        marcarCodigo("mal");
        campo.value = "";
        return mostrarError(formVerificar, intentos >= MAX_INTENTOS
          ? DEMASIADOS
          : mensajeDe(error, "No se pudo comprobar el código. Inténtalo de nuevo."));
      }
      marcarCodigo("bien");
      if (para === "alta-telefono") return entrar(supabase, formVerificar, data.session);
      return seguir(supabase, formVerificar, data.session, para === "alta-correo" ? telefono : null);
    });
  });

  const reenviar = formVerificar.querySelector("[data-reenviar]");
  reenviar.addEventListener("click", async () => {
    if (!pendiente || reenviar.disabled) return;
    limpiarErrores();
    await ocupado(formVerificar, "Enviando…", async () => {
      const { error } = await pedirCodigo(supabase, formVerificar, pendiente);
      const decir = pendiente.para === "alta-telefono" ? Boolean(error) : errorVisible(error);
      if (decir) return mostrarError(formVerificar, mensajeDe(error, SMS_CAIDO));
      intentos = 0;
      formVerificar.elements.code.value = "";
      marcarCodigo("");
      mostrarAviso("Listo, va en camino un código nuevo. El anterior ya no sirve.");
      contarReenvio();
    });
  });

  formVerificar.querySelector("[data-volver]").addEventListener("click", () => {
    cambiarModo(pendiente && pendiente.para === "alta-correo" ? "registro" : "codigo");
  });
  formVerificar.querySelector("[data-cambiar-numero]").addEventListener("click", () => {
    if (pendiente) mostrarTelefono(pendiente);
  });

  formTelefono.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!pendiente) return;
    limpiarErrores();
    const telefono = formTelefono.elements.phone.value.trim();
    if (!TELEFONO.test(telefono)) return mostrarError(formTelefono, "Escribe un teléfono de 10 dígitos.");

    await ocupado(formTelefono, "Enviando…", async () => {
      await confirmarTelefono(supabase, pendiente.sesion, `+52${telefono}`, pendiente.motivo);
    });
  });

  formTelefono.querySelector("[data-sin-verificar]").addEventListener("click", async () => {
    if (!pendiente) return;
    await ocupado(formTelefono, "Entrando…", async () => entrar(supabase, formTelefono, pendiente.sesion));
  });
}

// --- With the password --------------------------------------------------------------------------

function iniciarIngreso(supabase, esperarSalida) {
  formIngresar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    const correo = formIngresar.elements.email.value.trim();
    const clave = formIngresar.elements.password.value;
    if (!correo || !clave) return mostrarError(formIngresar, "Escribe tu correo y tu contraseña.");
    if (!CORREO.test(correo)) return mostrarError(formIngresar, "Escribe un correo válido.");

    await ocupado(formIngresar, "Procesando…", async () => {
      if (!(await esperarSalida())) return mostrarError(formIngresar, ERROR_SALIDA);
      const { data, error } = await conFicha(formIngresar, (ficha) => supabase.auth.signInWithPassword(
        { email: correo, password: clave, options: ficha },
      ));
      if (error && error.code === "email_not_confirmed") {
        // The password was right and the mail was never confirmed: a new code, and finish here.
        const estado = { para: "alta-correo", canal: "correo", correo, telefono: null };
        const envio = await pedirCodigo(supabase, formIngresar, estado);
        if (errorVisible(envio.error)) return mostrarError(formIngresar, mensajeDe(envio.error, SIN_CONEXION));
        formIngresar.elements.password.value = "";
        return mostrarCodigo(estado);
      }
      if (error) {
        return mostrarError(formIngresar, mensajeDe(error, "No se pudo iniciar sesión. Inténtalo de nuevo."));
      }
      formIngresar.elements.password.value = "";
      return seguir(supabase, formIngresar, data.session, null);
    });
  });
}

function iniciarRegistro(supabase, esperarSalida) {
  formRegistro.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    const campos = formRegistro.elements;
    const nombre = campos.full_name.value.trim();
    const correo = campos.email.value.trim();
    const telefono = campos.phone.value.trim();
    const clave = campos.password.value;

    const problema = !nombre || !correo || !telefono || !clave || !campos.password_confirm.value
      ? "Completa todos los campos."
      : !CORREO.test(correo)
        ? "Escribe un correo válido."
        : !TELEFONO.test(telefono)
          ? "Escribe un teléfono de 10 dígitos."
          : clave.length < 8
            ? "La contraseña debe tener al menos 8 caracteres."
            : clave !== campos.password_confirm.value
              ? "Las contraseñas no coinciden."
              : !campos.terms.checked
                ? "Debes aceptar los términos y condiciones."
                : "";
    if (problema) return mostrarError(formRegistro, problema);

    await ocupado(formRegistro, "Registrando…", async () => {
      if (!(await esperarSalida())) return mostrarError(formRegistro, ERROR_SALIDA);
      const { data, error } = await conFicha(formRegistro, (ficha) => supabase.auth.signUp({
        email: correo,
        password: clave,
        options: { data: { full_name: nombre, phone: telefono, newsletter: campos.newsletter.checked }, ...ficha },
      }));
      if (error && !["user_already_exists", "email_exists"].includes(error.code)) {
        return mostrarError(formRegistro, mensajeDe(error, "No se pudo crear la cuenta. Inténtalo de nuevo."));
      }
      campos.password.value = "";
      campos.password_confirm.value = "";
      if (data?.session) return seguir(supabase, formRegistro, data.session, `+52${telefono}`);
      // An address that already has an account gets this same screen, whatever Supabase Auth
      // answers, so that nobody can find out who buys here.
      mostrarCodigo({ para: "alta-correo", canal: "correo", correo, telefono: `+52${telefono}` });
    });
  });
}

// --- A forgotten password ----------------------------------------------------------------------

// The answer is the same whether the address has an account or not.
function iniciarRecuperacion(supabase) {
  formRecuperar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    mostrarAviso("");
    const correo = formRecuperar.elements.email.value.trim();
    if (!CORREO.test(correo)) return mostrarError(formRecuperar, "Escribe un correo válido.");

    await ocupado(formRecuperar, "Enviando…", async () => {
      const { error } = await conFicha(formRecuperar, (ficha) => supabase.auth.resetPasswordForEmail(correo, {
        redirectTo: `${window.location.origin}${window.location.pathname}`,
        ...ficha,
      }));
      if (errorVisible(error)) return mostrarError(formRecuperar, mensajeDe(error, SIN_CONEXION));
      mostrarAviso(AVISO_ENLACE);
    });
  });
}

function iniciarClaveNueva(supabase) {
  // Saved once: a retry only closes what is still open, it does not save the password again.
  let guardada = false;
  formNueva.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    const clave = formNueva.elements.password.value;
    if (clave.length < 8) return mostrarError(formNueva, "La contraseña debe tener al menos 8 caracteres.");
    if (clave !== formNueva.elements.password_confirm.value) {
      return mostrarError(formNueva, "Las contraseñas no coinciden.");
    }

    await ocupado(formNueva, "Guardando…", async () => {
      if (!guardada) {
        const { error } = await supabase.auth.updateUser({ password: clave });
        if (error) {
          return mostrarError(formNueva, mensajeDe(error, "No se pudo guardar tu contraseña. Inténtalo de nuevo."));
        }
        guardada = true;
      }
      const cierre = await supabase.auth.signOut({ scope: "others" });
      if (cierre.error) return mostrarError(formNueva, SIN_CIERRE);
      // A new key: the store takes this one and refuses the ones given before it.
      const { data } = await supabase.auth.refreshSession();
      if (!data.session || !(await cuentaEnLaTienda("POST", data.session.access_token, { cerrar_las_demas: true })).ok) {
        cambiarModo("ingresar");
        return mostrarAviso("Tu contraseña quedó guardada. Inicia sesión con ella.");
      }
      window.location.replace(raiz.dataset.tiendaUrl);
    });
  });
}

// The link of the mail. Its key travels in the fragment, which no server receives, and it leaves
// the address once it has been used.
async function abrirEnlace(supabase) {
  const fragmento = new URLSearchParams(window.location.hash.slice(1));
  if (fragmento.get("type") !== "recovery") return;
  const { error } = await supabase.auth.verifyOtp({
    token_hash: fragmento.get("token_hash") || "",
    type: "recovery",
  });
  // With no connection the link stays in the address, so reloading tries it again.
  if (error && sinConexion(error)) return mostrarAviso(`${SIN_CONEXION} Después recarga la página.`);
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  raiz.dataset.modo = error ? "recuperar" : "nueva";
  if (error) mostrarAviso(ENLACE_VENCIDO);
}

async function iniciar() {
  const parametros = new URLSearchParams(window.location.search);

  let supabase;
  try {
    supabase = await abrirSupabase();
  } catch {
    raiz.hidden = false;
    mostrarError(formIngresar, "No se pudo cargar el acceso. Recarga la página.");
    mostrarError(formRegistro, "No se pudo cargar el acceso. Recarga la página.");
    return;
  }

  // One completion barrier for sign-in and sign-up. Never time out: a late sign-out could erase
  // a newly created session. Keep the URL signal until cleanup actually succeeds.
  const salida = parametros.get("salir") === "1"
    ? Promise.all([cerrarSesion(supabase), cuentaEnLaTienda("DELETE")]).then((cerradas) => {
      if (!cerradas[0] || !cerradas[1].ok) {
        mostrarAviso(ERROR_SALIDA);
        return false;
      }
      parametros.delete("salir");
      const resto = parametros.toString();
      window.history.replaceState(null, "", window.location.pathname + (resto ? `?${resto}` : "") + window.location.hash);
      return true;
    })
    : Promise.resolve(true);
  const esperarSalida = () => salida;

  iniciarIngreso(supabase, esperarSalida);
  iniciarRegistro(supabase, esperarSalida);
  iniciarRecuperacion(supabase);
  iniciarCodigos(supabase, esperarSalida);
  iniciarClaveNueva(supabase);
  await abrirEnlace(supabase).catch(() => mostrarAviso(`${SIN_CONEXION} Después recarga la página.`));
  // The forms show only once they have their handlers: a submit before that would post a password.
  raiz.hidden = false;
  // Loaded ahead, so a blocked script is told before the person fills anything in.
  if (captcha) captcha.cargar().catch(() => mostrarAviso(SIN_CAPTCHA));
}

iniciar();
