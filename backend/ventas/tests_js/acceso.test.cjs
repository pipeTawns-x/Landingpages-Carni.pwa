const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

// Run the shipped module, replacing only its vendor import; no authentication logic is copied.
const source = fs.readFileSync(path.join(__dirname, '../../static/tienda/acceso.js'), 'utf8')
  .replace('import(raiz.dataset.supabaseJs)', 'Promise.resolve(vendor)');
const tick = () => new Promise(resolve => setImmediate(resolve));
function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
}
// A page element with just what the script touches; a form keeps one per selector it is asked for.
function element(extra = {}) {
  return { textContent: '', value: '', hidden: false, disabled: false, dataset: {}, handlers: {},
    addEventListener(event, handler) { this.handlers[event] = handler; }, focus() {}, ...extra };
}
function form() {
  const button = element({ textContent: 'Submit' });
  const error = element();
  const values = { email: 'user@example.test', password: 'Password123', full_name: 'Customer',
    phone: '4441234567', password_confirm: 'Password123', terms: '', newsletter: '', destino: 'user@example.test', code: '123456' };
  const elements = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, { value, checked: true }]));
  const parts = new Map([['[data-error]', error], ['button[type="submit"]', button]]);
  const part = selector => {
    if (!parts.has(selector)) parts.set(selector, element());
    return parts.get(selector);
  };
  return { elements, button, error, part, handler: null,
    addEventListener(event, handler) { this.handler = handler; }, querySelector: part,
    submit() { return this.handler({ preventDefault() {} }); } };
}
async function setup({ search = '?salir=1&admin=false', signOut, storageFails = false, removalFails = false, admin = false,
  storageKey = 'auth-key', loginError = null, signupError = null, signupSession = false, handoff = true, account = true,
  accountDetail = '', sms = false, buzon = '', captchaKey = '', captchaFails = false, user: userFields = {},
  identities = [{}], verifyError = null, otpError = null, updateError = null, resendError = null } = {}) {
  const login = form();
  const register = form();
  const recover = form();
  const renew = form();
  const codigo = form();
  const verificar = form();
  const telefono = form();
  const forms = [login, register, recover, renew, codigo, verificar, telefono];
  const notice = element({ removeAttribute() {} });
  const root = { hidden: true, dataset: { modo: 'ingresar', tiendaUrl: '/productos/', panelUrl: '/panel/', sesionUrl: '/panel/sesion/',
    cuentaUrl: '/api/v1/cuenta/sesion/', sms: sms ? 'si' : '', buzon, captchaKey },
    querySelector(selector) {
      if (selector === '[name="csrfmiddlewaretoken"]') return { value: 'csrf-of-the-page' };
      return selector.endsWith(' input') ? { focus() {} } : null;
    },
    querySelectorAll(selector) { return selector === '[data-error]' ? forms.map(({ error }) => error) : []; } };
  const calls = [];
  const sent = []; // what each call to Supabase Auth carried
  const store = []; // what the session of the store was asked: method, key and CSRF token
  const replacements = [];
  const history = [];
  const storage = new Map([['auth-key', 'old-session']]);
  const user = { id: 'customer', user_metadata: {}, ...userFields };
  const session = key => ({ access_token: key, user });
  const answer = (name, args, data, error) => { calls.push(name); sent.push([name, args]); return { data: error ? {} : data, error }; };
  const client = { auth: { storageKey,
    async signOut() { calls.push('logout'); if (signOut) return signOut(); storage.delete('auth-key'); return { error: null }; },
    async signInWithPassword(args) { return answer('login', args, { user, session: session('key-of-ana') }, loginError); },
    async signUp(args) { return answer('signup', args, { user: { ...user, identities }, session: signupSession ? session('key-of-new') : null }, signupError); },
    async verifyOtp(args) { return answer('verify', args, { user, session: session(args.type === 'phone_change' ? 'key-with-phone' : 'key-of-code') }, verifyError); },
    async signInWithOtp(args) { return answer('otp', args, {}, otpError); },
    async resend(args) { return answer('resend', args, {}, resendError); },
    async updateUser(args) { return answer('update', args, {}, updateError); },
    async resetPasswordForEmail(email, args) { return answer('reset', { email, ...args }, {}, null); },
    async refreshSession() { calls.push('refresh'); return { data: { session: { access_token: 'test-only' } }, error: null }; } },
    from() { return { select() { return this; }, eq() { return this; }, async single() { return { data: { role: admin ? 'admin' : 'customer' }, error: null }; } }; } };
  // Turnstile as Cloudflare's script would leave it: each run hands out a new one-use token.
  let issued = 0;
  const widgets = new Map();
  const turnstile = { render(place, params) { widgets.set(place, params); return place; },
    execute(place) { widgets.get(place).callback(`token-${++issued}`); }, reset() {} };
  const scripts = [];
  const intervals = new Map();
  let lastInterval = 0;
  const window = { location: { search, pathname: '/acceso/', hash: '', origin: 'http://tienda.test', replace: url => replacements.push(url) },
    history: { replaceState: (...args) => history.push(args[2]) }, localStorage: {
      removeItem(key) { if (storageFails) throw Error('denied'); if (!removalFails) storage.delete(key); },
      getItem(key) { if (storageFails) throw Error('denied'); return storage.get(key) ?? null; } } };
  vm.runInNewContext(source, { vendor: { createClient: () => client }, URLSearchParams, window,
    document: { getElementById: id => ({ acceso: root, 'acceso-aviso': notice, 'form-ingresar': login, 'form-registro': register,
      'form-recuperar': recover, 'form-nueva': renew, 'form-codigo': codigo, 'form-verificar': verificar, 'form-telefono': telefono })[id],
      createElement: () => ({}),
      head: { append(script) {
        scripts.push(script.src);
        if (captchaFails) return script.onerror();
        window.turnstile = turnstile;
        script.onload();
      } } },
    setTimeout(callback) { callback(); }, FormData: class { set() {} },
    setInterval(callback) { intervals.set(++lastInterval, callback); return lastInterval; },
    clearInterval(id) { intervals.delete(id); },
    fetch: async (url, options) => {
      if (url === '/panel/sesion/') { calls.push('handoff'); return { ok: handoff }; }
      store.push([options.method, options.headers.Authorization, options.headers['X-CSRFToken']]);
      if (accountDetail && options.method === 'POST') return { ok: false, status: 403, json: async () => ({ detail: accountDetail }) };
      return { ok: account, status: account ? 200 : 500, json: async () => ({}) };
    },
  });
  await tick();
  const seconds = count => { for (let i = 0; i < count; i += 1) for (const callback of [...intervals.values()]) callback(); };
  const click = async (where, selector) => { await where.part(selector).handlers.click(); await tick(); };
  return { login, register, recover, codigo, verificar, telefono, notice, root, calls, sent, store, replacements, history, storage,
    scripts, seconds, click };
}
for (const action of ['login', 'register']) {
  test(`${action} waits for delayed logout without timeout and keeps retry signal`, async () => {
    const logout = deferred();
    const app = await setup({ signOut: () => logout.promise });
    const pending = app[action].submit();
    await tick();
    assert.deepEqual(app.calls, ['logout']);
    assert.deepEqual(app.history, []);
    assert.equal(app[action].button.disabled, true);
    logout.resolve({ error: null });
    await pending;
    assert.deepEqual(app.calls, ['logout', action === 'login' ? 'login' : 'signup']);
    assert.deepEqual(app.history, ['/acceso/?admin=false']);
  });
  test(`${action} is blocked when thrown logout and fallback cannot clear storage`, async () => {
    const app = await setup({ signOut: async () => { throw Error('offline'); }, storageFails: true });
    await app[action].submit();
    assert.deepEqual(app.calls, ['logout']);
    assert.deepEqual(app.history, []);
    assert.match(app[action].error.textContent, /cerrar.*sesión/);
    assert.equal(app[action].button.disabled, false);
  });
}
test('returned signout error uses verified fallback deletion', async () => {
  const app = await setup({ signOut: async () => ({ error: { message: 'offline' } }) });
  await app.login.submit();
  assert.equal(app.storage.has('auth-key'), false);
  assert.deepEqual(app.calls, ['logout', 'login']);
});
test('thrown signout uses verified fallback deletion', async () => {
  const app = await setup({ signOut: async () => { throw Error('offline'); } });
  await app.register.submit();
  assert.equal(app.storage.has('auth-key'), false);
  assert.deepEqual(app.calls, ['logout', 'signup']);
});
test('silent failed storage deletion never reports logout success', async () => {
  const app = await setup({ signOut: async () => ({ error: {} }), removalFails: true });
  await app.login.submit();
  await app.register.submit();
  assert.deepEqual(app.calls, ['logout']);
  assert.deepEqual(app.history, []);
  assert.match(app.notice.textContent, /cerrar.*sesión/);
});
test('ordinary customer login and registration confirmation still work', async () => {
  const login = await setup({ search: '' });
  await login.login.submit();
  assert.deepEqual(login.calls, ['login']);
  assert.deepEqual(login.replacements, ['/productos/']);
  const registration = await setup({ search: '' });
  await registration.register.submit();
  assert.deepEqual(registration.calls, ['signup']);
  assert.equal(registration.root.dataset.modo, 'verificar');
  assert.match(registration.verificar.part('[data-destino]').textContent, /user@example\.test/);
  assert.equal(registration.register.elements.password.value, '');
});
test('ordinary signup session still redirects to products', async () => {
  const app = await setup({ search: '', signupSession: true });
  await app.register.submit();
  assert.deepEqual(app.replacements, ['/productos/']);
});
test('admin login preserves server token handoff', async () => {
  const app = await setup({ search: '?admin=true', admin: true });
  await app.login.submit();
  assert.deepEqual(app.calls, ['login', 'refresh', 'handoff']);
  assert.deepEqual(app.replacements, ['/panel/']);
});
test('validation and vendor errors remain visible', async () => {
  const app = await setup({ search: '', loginError: { code: 'invalid_credentials' }, signupError: { code: 'weak_password' } });
  app.login.elements.email.value = 'invalid';
  await app.login.submit();
  assert.deepEqual(app.calls, []);
  assert.match(app.login.error.textContent, /correo válido/);
  app.login.elements.email.value = 'user@example.test';
  await app.login.submit();
  assert.match(app.login.error.textContent, /incorrectos/);
  await app.register.submit();
  assert.match(app.register.error.textContent, /débil/);
});
test('duplicate and cross-form submissions cannot create competing sessions', async () => {
  const logout = deferred();
  const app = await setup({ signOut: () => logout.promise });
  const first = app.login.submit();
  const duplicate = app.login.submit();
  const other = app.register.submit();
  logout.resolve({ error: null });
  await Promise.all([first, duplicate, other]);
  assert.deepEqual(app.calls, ['logout', 'login']);
});

test('missing storage key cannot falsely confirm fallback cleanup', async () => {
  const app = await setup({ storageKey: '', signOut: async () => ({ error: {} }) });
  await app.login.submit();
  assert.deepEqual(app.calls, ['logout']);
  assert.deepEqual(app.history, []);
});
test('non-admin is denied and signed out on admin-only entry', async () => {
  const app = await setup({ search: '?admin=true' });
  await app.login.submit();
  assert.deepEqual(app.calls, ['login', 'logout']);
  assert.deepEqual(app.replacements, []);
  assert.match(app.login.error.textContent, /Acceso denegado/);
});
test('failed panel handoff does not navigate', async () => {
  const app = await setup({ search: '?admin=true', admin: true, handoff: false });
  await app.login.submit();
  assert.deepEqual(app.calls, ['login', 'refresh', 'handoff']);
  assert.deepEqual(app.replacements, []);
  assert.match(app.login.error.textContent, /abrir el panel/);
});
test('a customer opens the account of the store before going to the products', async () => {
  const entered = await setup({ search: '' });
  await entered.login.submit();
  assert.deepEqual(entered.store, [['POST', 'Bearer key-of-ana', 'csrf-of-the-page']]);
  assert.deepEqual(entered.replacements, ['/productos/']);
  const created = await setup({ search: '', signupSession: true });
  await created.register.submit();
  assert.deepEqual(created.store, [['POST', 'Bearer key-of-new', 'csrf-of-the-page']]);
});
test('when the store cannot open the account the person stays and reads why', async () => {
  const app = await setup({ search: '', signupSession: true, account: false });
  await app.login.submit();
  assert.match(app.login.error.textContent, /no pudo abrir tu cuenta/);
  await app.register.submit();
  assert.match(app.register.error.textContent, /no pudo abrir tu cuenta/);
  assert.deepEqual(app.replacements, []);
});
test('leaving closes the session of the store too, and a failure is not called done', async () => {
  const app = await setup();
  await app.login.submit();
  assert.deepEqual(app.store[0], ['DELETE', undefined, 'csrf-of-the-page']);
  assert.deepEqual(app.replacements, ['/productos/']);
  const failed = await setup({ account: false });
  await failed.login.submit();
  assert.deepEqual(failed.calls, ['logout']);
  assert.deepEqual(failed.history, []);
  assert.match(failed.login.error.textContent, /cerrar.*sesión/);
});
test('the administrator goes through the handoff of the panel, which opens the account too', async () => {
  const app = await setup({ search: '', admin: true });
  await app.login.submit();
  assert.deepEqual(app.store, []);
  assert.deepEqual(app.replacements, ['/panel/']);
});

// --- Six-digit codes ---------------------------------------------------------------------------

const last = (app, name) => app.sent.filter(([call]) => call === name).pop()[1];
// The boxes are empty when the screen shows: the person types the code and sends it.
const type = (app, code = '123456') => { app.verificar.elements.code.value = code; return app.verificar.submit(); };
const plain = value => JSON.parse(JSON.stringify(value)); // objects made inside the vm context

test('creating an account goes through the mail code and then the SMS code', async () => {
  const app = await setup({ search: '', sms: true });
  await app.register.submit();
  assert.equal(app.root.dataset.modo, 'verificar');
  assert.equal(app.verificar.part('[data-pasos]').dataset.paso, '2');
  await type(app);
  assert.deepEqual(plain(last(app, 'verify')), { type: 'email', email: 'user@example.test', token: '123456' });
  assert.deepEqual(plain(last(app, 'update')), { phone: '+524441234567' });
  assert.equal(app.root.dataset.modo, 'verificar');
  assert.equal(app.verificar.part('[data-pasos]').dataset.paso, '3');
  assert.equal(app.verificar.part('[data-codigo]').dataset.estado, '');
  assert.deepEqual(app.replacements, []);
  await type(app, '654321');
  assert.deepEqual(plain(last(app, 'verify')), { type: 'phone_change', phone: '+524441234567', token: '654321' });
  assert.deepEqual(app.store, [['POST', 'Bearer key-with-phone', 'csrf-of-the-page']]);
  assert.deepEqual(app.replacements, ['/productos/']);
});
test('without SMS the mail code is the only step', async () => {
  const app = await setup({ search: '' });
  await app.register.submit();
  await type(app);
  assert.deepEqual(app.calls, ['signup', 'verify']);
  assert.deepEqual(app.replacements, ['/productos/']);
});
test('an address that already has an account reads the same as a new one', async () => {
  const fresh = await setup({ search: '' });
  await fresh.register.submit();
  const taken = await setup({ search: '', identities: [] });
  await taken.register.submit();
  assert.equal(taken.root.dataset.modo, 'verificar');
  assert.equal(taken.verificar.part('[data-destino]').textContent, fresh.verificar.part('[data-destino]').textContent);
  assert.equal(taken.register.error.textContent, '');
});
test('a wrong code is said plainly and after five the person must ask for another', async () => {
  const app = await setup({ search: '', verifyError: { code: 'otp_expired' } });
  await app.register.submit();
  for (let attempt = 0; attempt < 5; attempt += 1) {
    app.verificar.elements.code.value = '000000';
    await app.verificar.submit();
  }
  assert.equal(app.verificar.part('[data-codigo]').dataset.estado, 'mal');
  assert.match(app.verificar.error.textContent, /Pide uno nuevo/);
  app.verificar.elements.code.value = '000000';
  await app.verificar.submit();
  assert.equal(app.calls.filter(call => call === 'verify').length, 5);
  app.seconds(60);
  await app.click(app.verificar, '[data-reenviar]');
  app.verificar.elements.code.value = '000000';
  await app.verificar.submit();
  assert.equal(app.calls.filter(call => call === 'verify').length, 6);
});
test('an incomplete code is not sent', async () => {
  const app = await setup({ search: '' });
  await app.register.submit();
  app.verificar.elements.code.value = '123';
  await app.verificar.submit();
  assert.deepEqual(app.calls, ['signup']);
  assert.match(app.verificar.error.textContent, /6 números/);
});
test('another code can be asked only after the countdown, with a new captcha token', async () => {
  const app = await setup({ search: '', captchaKey: 'site-key' });
  await app.register.submit();
  const button = app.verificar.part('[data-reenviar]');
  assert.equal(button.disabled, true);
  assert.match(button.textContent, /60 s/);
  await app.click(app.verificar, '[data-reenviar]');
  assert.equal(app.calls.includes('resend'), false);
  app.seconds(59);
  assert.equal(button.disabled, true);
  app.seconds(1);
  assert.equal(button.disabled, false);
  assert.equal(button.textContent, 'Reenviar código');
  await app.click(app.verificar, '[data-reenviar]');
  assert.deepEqual(plain(last(app, 'resend')), { type: 'signup', email: 'user@example.test', options: { captchaToken: 'token-2' } });
  assert.equal(button.disabled, true);
});
test('every door that sends something carries its own captcha token', async () => {
  const app = await setup({ search: '', captchaKey: 'site-key' });
  await app.login.submit();
  assert.equal(last(app, 'login').options.captchaToken, 'token-1');
  await app.register.submit();
  assert.equal(last(app, 'signup').options.captchaToken, 'token-2');
  await app.recover.submit();
  assert.equal(last(app, 'reset').captchaToken, 'token-3');
  await app.codigo.submit();
  assert.equal(last(app, 'otp').options.captchaToken, 'token-4');
  assert.deepEqual(app.scripts, ['https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit']);
});
test('when the captcha cannot load the page says so and sends nothing', async () => {
  const app = await setup({ search: '', captchaKey: 'site-key', captchaFails: true });
  for (const where of [app.login, app.register, app.codigo, app.recover]) {
    await where.submit();
    assert.match(where.error.textContent, /verificación contra robots/);
  }
  assert.deepEqual(app.calls, []);
});
test('signing in with a mail code never creates an account nor says whether there is one', async () => {
  const known = await setup({ search: '' });
  await known.codigo.submit();
  assert.deepEqual(plain(last(known, 'otp')), { email: 'user@example.test', options: { shouldCreateUser: false } });
  const unknown = await setup({ search: '', otpError: { code: 'otp_disabled' } });
  await unknown.codigo.submit();
  assert.equal(unknown.root.dataset.modo, 'verificar');
  assert.equal(unknown.codigo.error.textContent, '');
  assert.equal(unknown.verificar.part('[data-destino]').textContent, known.verificar.part('[data-destino]').textContent);
  await type(known);
  assert.deepEqual(plain(last(known, 'verify')), { type: 'email', email: 'user@example.test', token: '123456' });
  assert.deepEqual(known.store, [['POST', 'Bearer key-of-code', 'csrf-of-the-page']]);
  assert.deepEqual(known.replacements, ['/productos/']);
});
test('signing in with a phone code', async () => {
  const app = await setup({ search: '', sms: true });
  app.codigo.elements.destino.value = '444 123 4567';
  await app.codigo.submit();
  assert.deepEqual(plain(last(app, 'otp')), { phone: '+524441234567', options: { shouldCreateUser: false, channel: 'sms' } });
  await type(app);
  assert.deepEqual(plain(last(app, 'verify')), { type: 'sms', phone: '+524441234567', token: '123456' });
  assert.deepEqual(app.replacements, ['/productos/']);
});
test('without SMS a phone number is not accepted for a code', async () => {
  const app = await setup({ search: '' });
  app.codigo.elements.destino.value = '4441234567';
  await app.codigo.submit();
  assert.deepEqual(app.calls, []);
  assert.match(app.codigo.error.textContent, /correo válido/);
});
test('an unconfirmed mail gets a new code on the spot', async () => {
  const app = await setup({ search: '', loginError: { code: 'email_not_confirmed' } });
  await app.login.submit();
  assert.deepEqual(app.calls, ['login', 'resend']);
  assert.equal(app.root.dataset.modo, 'verificar');
});
test('a customer whose phone was never confirmed finishes that step, and may leave it for later', async () => {
  const fields = { sms: true, search: '', user: { user_metadata: { phone: '4441234567' } } };
  const app = await setup(fields);
  await app.login.submit();
  assert.deepEqual(app.calls, ['login', 'update']);
  assert.equal(app.root.dataset.modo, 'verificar');
  assert.deepEqual(app.replacements, []);
  await app.click(app.verificar, '[data-cambiar-numero]');
  assert.equal(app.root.dataset.modo, 'telefono');
  assert.equal(app.telefono.part('[data-sin-verificar]').hidden, false);
  await app.click(app.telefono, '[data-sin-verificar]');
  assert.deepEqual(app.replacements, ['/productos/']);
  const confirmed = await setup({ ...fields, user: { phone_confirmed_at: '2026-12-31T00:00:00Z', user_metadata: { phone: '4441234567' } } });
  await confirmed.login.submit();
  assert.deepEqual(confirmed.calls, ['login']);
  const staff = await setup({ ...fields, admin: true });
  await staff.login.submit();
  assert.deepEqual(staff.calls, ['login', 'refresh', 'handoff']);
});
test('the number of another account reads the same as a free one', async () => {
  const screens = [];
  for (const updateError of [undefined, { code: 'phone_exists' }]) {
    const app = await setup({ search: '', sms: true, updateError });
    await app.register.submit();
    await type(app);
    assert.equal(app.root.dataset.modo, 'verificar');
    assert.equal(app.verificar.part('[data-cambiar-numero]').hidden, false);
    screens.push(app.verificar.part('[data-destino]').textContent);
  }
  assert.equal(screens[0], screens[1]);
  assert.match(screens[0], /Si .* se puede usar, te llega un SMS/);
});
test('a number that is not one is asked again', async () => {
  const app = await setup({ search: '', sms: true, updateError: { code: 'validation_failed' } });
  await app.register.submit();
  await type(app);
  assert.equal(app.root.dataset.modo, 'telefono');
  assert.match(app.telefono.error.textContent, /No pudimos mandar un código a ese número/);
  assert.equal(app.telefono.part('[data-sin-verificar]').hidden, true);
});
test('a taken address reads the same when Supabase says so', async () => {
  for (const code of ['user_already_exists', 'email_exists']) {
    const app = await setup({ search: '', signupError: { code } });
    await app.register.submit();
    assert.equal(app.root.dataset.modo, 'verificar');
    assert.equal(app.register.error.textContent, '');
  }
});
test('when the SMS service fails the person can still get in', async () => {
  const app = await setup({ search: '', sms: true, updateError: { code: 'sms_send_failed' } });
  await app.register.submit();
  await type(app);
  assert.equal(app.root.dataset.modo, 'telefono');
  assert.equal(app.telefono.part('[data-sin-verificar]').hidden, false);
  await app.click(app.telefono, '[data-sin-verificar]');
  assert.deepEqual(app.replacements, ['/productos/']);
});
test('a suspended account reads why and is signed out', async () => {
  const detail = 'Esta cuenta está suspendida. Escríbenos por WhatsApp.';
  const app = await setup({ search: '', accountDetail: detail });
  await app.login.submit();
  assert.equal(app.login.error.textContent, detail);
  assert.deepEqual(app.calls, ['login', 'logout']);
  assert.deepEqual(app.replacements, []);
});
test('the sample store says where the messages land', async () => {
  const app = await setup({ search: '', buzon: 'http://127.0.0.1:8025' });
  await app.register.submit();
  assert.equal(app.verificar.part('[data-nota-buzon]').hidden, false);
  const published = await setup({ search: '' });
  await published.register.submit();
  assert.equal(published.verificar.part('[data-nota-buzon]').hidden, true);
});
