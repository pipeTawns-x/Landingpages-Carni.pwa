// «¿Olvidaste tu contraseña?» as the person sees it: static/tienda/acceso.js run over the markup
// of the sign-in page, with Supabase and the network replaced.

import { beforeEach, describe, expect, it, jest } from '@jest/globals';

// The script imports the Supabase build from the address the page gives it: here, a module written
// into that address.
const SUPABASE_JS = 'data:text/javascript,export const createClient = () => globalThis.supabase;';

const SAME_ANSWER = 'Si ese correo tiene una cuenta, te llega un mensaje con el enlace. Revisa también el correo no deseado.';
const EXPIRED = 'Ese enlace ya venció o ya se usó. Pide uno nuevo.';

function form(id: string, fields: string): string {
  return `<form id="${id}" novalidate>${fields}<p data-error></p><button type="submit">Enviar</button></form>`;
}

const MARKUP = `
  <div id="acceso" hidden data-modo="ingresar" data-supabase-url="http://supabase" data-supabase-key="publishable"
       data-supabase-js="${SUPABASE_JS}" data-cuenta-url="/api/v1/cuenta/sesion/" data-tienda-url="#tienda">
    <input type="hidden" name="csrfmiddlewaretoken" value="token">
    <button type="button" data-accion="ver-recuperar">¿Olvidaste tu contraseña?</button>
    <p id="acceso-aviso"></p>
    ${form('form-ingresar', '<input name="email"><input name="password" type="password">')}
    ${form('form-registro', '<input name="email">')}
    ${form('form-recuperar', '<input name="email">')}
    ${form('form-nueva', '<input name="password" type="password"><input name="password_confirm" type="password">')}
    ${form('form-codigo', '<input name="destino">')}
    ${form('form-verificar', `<div data-codigo><input name="code"></div><button type="button" data-reenviar></button>
      <button type="button" data-volver></button><button type="button" data-cambiar-numero></button>`)}
    ${form('form-telefono', '<input name="phone"><button type="button" data-sin-verificar></button>')}
  </div>`;

const ok = { data: {}, error: null };

/** A call of the fake that answers `value` until a test says otherwise. */
const answers = (value: unknown) => jest.fn<(...args: unknown[]) => Promise<unknown>>().mockResolvedValue(value);

function fakeSupabase() {
  return {
    auth: {
      resetPasswordForEmail: answers(ok),
      verifyOtp: answers({ data: { session: { access_token: 'llave' } }, error: null }),
      updateUser: answers(ok),
      signOut: answers({ error: null }),
      refreshSession: answers({ data: { session: { access_token: 'llave nueva' } }, error: null })
    }
  };
}

let supabase: ReturnType<typeof fakeSupabase>;

const settle = async () => {
  for (let i = 0; i < 10; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
};

const root = () => document.getElementById('acceso') as HTMLElement;
const notice = () => document.getElementById('acceso-aviso')?.textContent;
const errorOf = (id: string) => document.querySelector(`#${id} [data-error]`)?.textContent;

async function open(address = '/acceso/') {
  window.history.replaceState(null, '', address);
  document.body.innerHTML = MARKUP;
  jest.isolateModules(() => require('../../../backend/static/tienda/acceso.js'));
  await settle();
}

async function send(id: string, values: Record<string, string>) {
  const target = document.getElementById(id) as HTMLFormElement;
  for (const [name, value] of Object.entries(values)) {
    (target.elements.namedItem(name) as HTMLInputElement).value = value;
  }
  target.dispatchEvent(new Event('submit', { cancelable: true }));
  await settle();
}

beforeEach(() => {
  supabase = fakeSupabase();
  (globalThis as never as { supabase: unknown }).supabase = supabase;
  globalThis.fetch = answers({ ok: true }) as unknown as typeof fetch;
});

describe('asking for the link', () => {
  async function ask(correo: string) {
    (document.querySelector('[data-accion="ver-recuperar"]') as HTMLButtonElement).click();
    await send('form-recuperar', { email: correo });
  }

  it('asks Supabase for a link that comes back to this page', async () => {
    await open();
    await ask('ana@ejemplo.test');

    expect(root().dataset.modo).toBe('recuperar');
    expect(supabase.auth.resetPasswordForEmail).toHaveBeenCalledWith('ana@ejemplo.test', {
      redirectTo: `${window.location.origin}/acceso/`
    });
    expect(notice()).toBe(SAME_ANSWER);
  });

  it.each([
    ['an address with no account', { code: 'user_not_found', message: 'User not found' }],
    ['a second request in a row', { code: 'over_email_send_rate_limit', message: 'Wait' }]
  ])('answers the same for %s', async (_case, error) => {
    supabase.auth.resetPasswordForEmail.mockResolvedValue({ data: null, error });
    await open();
    await ask('nadie@ejemplo.test');

    expect(notice()).toBe(SAME_ANSWER);
    expect(errorOf('form-recuperar')).toBe('');
  });

  it('says so when there is no connection', async () => {
    supabase.auth.resetPasswordForEmail.mockResolvedValue({ data: null, error: { message: 'Failed to fetch' } });
    await open();
    await ask('ana@ejemplo.test');

    expect(errorOf('form-recuperar')).toContain('No hay conexión');
    expect(notice()).toBe('');
  });
});

describe('coming back with the link', () => {
  const LINK = '/acceso/#type=recovery&token_hash=abc123';

  it('shows the two fields of the new password and takes the link out of the address', async () => {
    await open(LINK);

    expect(supabase.auth.verifyOtp).toHaveBeenCalledWith({ token_hash: 'abc123', type: 'recovery' });
    expect(root().dataset.modo).toBe('nueva');
    expect(root().hidden).toBe(false);
    expect(window.location.hash).toBe('');
  });

  it('says an expired link is expired and offers to ask again', async () => {
    supabase.auth.verifyOtp.mockResolvedValue({ data: {}, error: { code: 'otp_expired' } });
    await open(LINK);

    expect(notice()).toBe(EXPIRED);
    expect(root().dataset.modo).toBe('recuperar');
  });

  it('asks for the same password twice', async () => {
    await open(LINK);
    await send('form-nueva', { password: 'Carne-2026', password_confirm: 'Carne-2027' });

    expect(errorOf('form-nueva')).toBe('Las contraseñas no coinciden.');
    expect(supabase.auth.updateUser).not.toHaveBeenCalled();
  });

  it('saves it, closes the other sessions and opens the store', async () => {
    await open(LINK);
    await send('form-nueva', { password: 'Carne-2026', password_confirm: 'Carne-2026' });

    expect(supabase.auth.updateUser).toHaveBeenCalledWith({ password: 'Carne-2026' });
    expect(supabase.auth.signOut).toHaveBeenCalledWith({ scope: 'others' });
    expect(globalThis.fetch).toHaveBeenCalledWith(
      '/api/v1/cuenta/sesion/',
      expect.objectContaining({ method: 'POST', headers: expect.objectContaining({ Authorization: 'Bearer llave nueva' }), body: '{"cerrar_las_demas":true}' })
    );
    expect(window.location.hash).toBe('#tienda');
  });

  it('does not go on while the other sessions stay open, and does not save twice', async () => {
    supabase.auth.signOut.mockResolvedValueOnce({ error: { message: 'boom' } });
    await open(LINK);
    await send('form-nueva', { password: 'Carne-2026', password_confirm: 'Carne-2026' });

    expect(errorOf('form-nueva')).toContain('quedó guardada');
    expect(window.location.hash).toBe('');

    await send('form-nueva', { password: 'Carne-2026', password_confirm: 'Carne-2026' });

    expect(supabase.auth.updateUser).toHaveBeenCalledTimes(1);
    expect(window.location.hash).toBe('#tienda');
  });
});
