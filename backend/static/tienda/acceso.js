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
// A forgotten password: the mail Supabase sends links back here with a one-use key in the fragment
// (#type=recovery&token_hash=…, supabase/templates/recovery.html); the page trades it for a session,
// asks for the new password twice, closes the other sessions and opens the store.

const raiz = document.getElementById("acceso");
const aviso = document.getElementById("acceso-aviso");
const formIngresar = document.getElementById("form-ingresar");
const formRegistro = document.getElementById("form-registro");
const formRecuperar = document.getElementById("form-recuperar");
const formNueva = document.getElementById("form-nueva");
const FORMULARIOS = [formIngresar, formRegistro, formRecuperar, formNueva];

const ERROR_SALIDA = "No se pudo cerrar tu sesión en este navegador. Borra los datos del sitio y recarga la página antes de entrar o registrarte.";
const ERROR_CUENTA = "Tus datos están bien, pero la tienda no pudo abrir tu cuenta. Inicia sesión otra vez.";
const AVISO_ENLACE = "Si ese correo tiene una cuenta, te llega un mensaje con el enlace. Revisa también el correo no deseado.";
const ENLACE_VENCIDO = "Ese enlace ya venció o ya se usó. Pide uno nuevo.";
const SIN_CONEXION = "No hay conexión con el servidor. Revisa tu internet e inténtalo de nuevo.";
const SIN_CIERRE = "Tu contraseña quedó guardada, pero no pudimos cerrar tus otras sesiones. Guárdala otra vez.";
const CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TELEFONO = /^\d{10}$/;

const MENSAJES = {
  invalid_credentials: "Correo o contraseña incorrectos.",
  email_not_confirmed: "Confirma tu correo antes de entrar: te enviamos un mensaje.",
  user_already_exists: "Ese correo ya tiene una cuenta. Inicia sesión.",
  email_exists: "Ese correo ya tiene una cuenta. Inicia sesión.",
  weak_password: "La contraseña es muy débil. Usa al menos 8 caracteres, con letras y números.",
  over_request_rate_limit: "Demasiados intentos. Espera unos minutos e inténtalo de nuevo.",
  over_email_send_rate_limit: "Demasiados correos enviados. Espera unos minutos e inténtalo de nuevo.",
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
// has just given, closed (DELETE) without one. The key travels only in the header.
async function cuentaEnLaTienda(metodo, llave, datos) {
  const headers = { "X-CSRFToken": raiz.querySelector('[name="csrfmiddlewaretoken"]').value };
  if (llave) headers.Authorization = `Bearer ${llave}`;
  if (datos) headers["Content-Type"] = "application/json";
  const body = datos && JSON.stringify(datos);
  try {
    const respuesta = await fetch(raiz.dataset.cuentaUrl, { method: metodo, headers, body, credentials: "same-origin" });
    return respuesta.ok;
  } catch {
    return false;
  }
}

function iniciarIngreso(supabase, esperarSalida) {
  const soloAdmin = new URLSearchParams(window.location.search).get("admin") === "true";

  formIngresar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    const correo = formIngresar.elements.email.value.trim();
    const clave = formIngresar.elements.password.value;
    if (!correo || !clave) return mostrarError(formIngresar, "Escribe tu correo y tu contraseña.");
    if (!CORREO.test(correo)) return mostrarError(formIngresar, "Escribe un correo válido.");

    await ocupado(formIngresar, "Procesando…", async () => {
      if (!(await esperarSalida())) return mostrarError(formIngresar, ERROR_SALIDA);
      const { data, error } = await supabase.auth.signInWithPassword({ email: correo, password: clave });
      if (error) {
        return mostrarError(formIngresar, mensajeDe(error, "No se pudo iniciar sesión. Inténtalo de nuevo."));
      }
      formIngresar.elements.password.value = "";

      const admin = await esAdmin(supabase, data.user);
      if (soloAdmin && !admin) {
        await cerrarSesion(supabase);
        return mostrarError(formIngresar, "Acceso denegado. Solo personal autorizado.");
      }
      if (admin) {
        if (!(await entregarAlPanel(supabase))) {
          return mostrarError(formIngresar, "No se pudo abrir el panel. Inténtalo de nuevo.");
        }
        window.location.replace(raiz.dataset.panelUrl);
        return;
      }
      if (!(await cuentaEnLaTienda("POST", data.session.access_token))) {
        return mostrarError(formIngresar, ERROR_CUENTA);
      }
      window.location.replace(raiz.dataset.tiendaUrl);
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
      const { data, error } = await supabase.auth.signUp({
        email: correo,
        password: clave,
        options: { data: { full_name: nombre, phone: telefono, newsletter: campos.newsletter.checked } },
      });
      if (error) {
        return mostrarError(formRegistro, mensajeDe(error, "No se pudo crear la cuenta. Inténtalo de nuevo."));
      }
      // With email confirmation on, an address that already has an account comes back without
      // identities instead of an error.
      if (!data.user || (data.user.identities && data.user.identities.length === 0)) {
        return mostrarError(formRegistro, MENSAJES.user_already_exists);
      }
      campos.password.value = "";
      campos.password_confirm.value = "";
      if (data.session) {
        if (!(await cuentaEnLaTienda("POST", data.session.access_token))) {
          return mostrarError(formRegistro, ERROR_CUENTA);
        }
        window.location.replace(raiz.dataset.tiendaUrl);
        return;
      }
      cambiarModo("ingresar");
      mostrarAviso("Cuenta creada. Te enviamos un correo: confírmalo y luego inicia sesión.");
    });
  });
}

// --- A forgotten password ----------------------------------------------------------------------

// The answer is the same whether the address has an account or not: only a lost connection reads
// differently.
function iniciarRecuperacion(supabase) {
  formRecuperar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarErrores();
    mostrarAviso("");
    const correo = formRecuperar.elements.email.value.trim();
    if (!CORREO.test(correo)) return mostrarError(formRecuperar, "Escribe un correo válido.");

    await ocupado(formRecuperar, "Enviando…", async () => {
      const { error } = await supabase.auth.resetPasswordForEmail(correo, {
        redirectTo: `${window.location.origin}${window.location.pathname}`,
      });
      if (error && sinConexion(error)) return mostrarError(formRecuperar, SIN_CONEXION);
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
      if (!data.session || !(await cuentaEnLaTienda("POST", data.session.access_token, { cerrar_las_demas: true }))) {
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
      if (cerradas.includes(false)) {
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
  iniciarClaveNueva(supabase);
  await abrirEnlace(supabase);
  // The forms show only once they have their handlers: a submit before that would post a password.
  raiz.hidden = false;
}

iniciar();
