// What the Django sign-in page (backend/ventas/templates/ventas/acceso.html) needs from the browser
// besides static/tienda/acceso.js, which owns every bit of the sign-in logic. Nothing here reads a
// password or stores anything: it is the shared header (site-shell.ts), the ember background, the
// show-password buttons, the boxes of the six-digit code and the live checks of the fields, so the
// page can be checked on its own.
import { initEmbers } from '../ui/embers';
import { initSiteShell } from '../ui/site-shell';
import { wireCodeBoxes } from './codigo';
import { wireStrengthMeter } from './medidor-clave';

const SHOW = 'Mostrar contraseña';
const HIDE = 'Ocultar contraseña';

/**
 * Each button flips the `type` of the field it controls between password and text. The label
 * changes with the state, so the button is not announced as a toggle (no `aria-pressed`).
 */
function wirePasswordToggles(): void {
  document.querySelectorAll<HTMLButtonElement>('[data-ver-clave]').forEach((button) => {
    const field = document.getElementById(button.getAttribute('aria-controls') ?? '');
    if (!(field instanceof HTMLInputElement)) {
      return;
    }
    const icon = button.querySelector('use');
    button.addEventListener('click', () => {
      const reveal = field.type === 'password';
      field.type = reveal ? 'text' : 'password';
      button.setAttribute('aria-label', reveal ? HIDE : SHOW);
      // The eye of the sprite (parciales/_iconos.html): crossed out while the password shows.
      icon?.setAttribute('href', reveal ? '#i-eye-off' : '#i-eye');
    });
  });
}

/**
 * What each field says when the browser judges it invalid, by `name`. The rules live in the
 * markup (`type="email"`, `minlength`, `pattern`, `required`) and the browser checks them: this
 * script only reads `validity`, never the value, so it never touches a password.
 */
const PROBLEMS: Record<string, Partial<Record<keyof ValidityState, string>>> = {
  email: { valueMissing: 'Escribe tu correo.', typeMismatch: 'Escribe un correo como tucorreo@ejemplo.com.' },
  password: { valueMissing: 'Escribe tu contraseña.', tooShort: 'Usa al menos 8 caracteres.' },
  password_confirm: { valueMissing: 'Repite tu contraseña.', tooShort: 'Usa al menos 8 caracteres.' },
  full_name: { valueMissing: 'Escribe tu nombre completo.', tooShort: 'Escribe tu nombre completo.' },
  phone: { valueMissing: 'Escribe tu teléfono.', patternMismatch: 'Son 10 dígitos, sin lada internacional.' },
  destino: { valueMissing: 'Escríbelo para mandarte el código.', typeMismatch: 'Escribe un correo como tucorreo@ejemplo.com.' }
};

const OK_TEXT: Record<string, string> = {
  email: 'Correo válido.',
  password: 'Contraseña lista.',
  password_confirm: 'Listo. Comprobamos que coincidan al enviar.',
  full_name: 'Listo.',
  phone: 'Teléfono válido.',
  destino: 'Listo.'
};

function problemOf(field: HTMLInputElement): string {
  const messages = PROBLEMS[field.name] ?? {};
  for (const [flag, message] of Object.entries(messages)) {
    if (field.validity[flag as keyof ValidityState]) {
      return message as string;
    }
  }
  return '';
}

/**
 * Live checks while typing: each field says what is missing in its own line (`[data-ayuda]`,
 * polite live region) and marks itself with `aria-invalid`. A field is only judged after the
 * person leaves it once with something written, so nobody is scolded on the first keystroke.
 * static/tienda/acceso.js still validates everything on submit (the two passwords matching
 * included); this never blocks or sends anything.
 */
function wireLiveChecks(): void {
  document.querySelectorAll<HTMLInputElement>('#acceso .acceso-campo input[name]').forEach((field) => {
    const box = field.closest<HTMLElement>('.acceso-campo');
    const hint = box?.querySelector<HTMLElement>('[data-ayuda]');
    if (!(field.name in PROBLEMS) || !box || !hint) {
      return;
    }
    let touched = false;
    const judge = (): void => {
      if (!touched) {
        return;
      }
      const problem = problemOf(field);
      box.dataset.estado = problem ? 'mal' : 'bien';
      field.setAttribute('aria-invalid', String(Boolean(problem)));
      hint.textContent = problem || OK_TEXT[field.name] || '';
    };
    field.addEventListener('blur', () => {
      touched = touched || !field.validity.valueMissing;
      judge();
    });
    field.addEventListener('input', judge);
  });
}

/** The switch of the mode says which one is on (`aria-pressed`), following `data-modo`. */
function wireModeSwitch(): void {
  const root = document.getElementById('acceso');
  const options = root?.querySelectorAll<HTMLButtonElement>('[data-switch]');
  if (!root || !options?.length) {
    return;
  }
  const sync = (): void => {
    const mode = root.dataset.modo === 'registro' ? 'registro' : 'ingresar';
    options.forEach((option) => option.setAttribute('aria-pressed', String(option.dataset.switch === mode)));
  };
  new MutationObserver(sync).observe(root, { attributes: true, attributeFilter: ['data-modo'] });
  // Segmented control: the arrow keys move between the two options, like a radio group.
  options.forEach((option, index) => {
    option.addEventListener('keydown', (event) => {
      const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!step) {
        return;
      }
      event.preventDefault();
      const next = options[(index + step + options.length) % options.length];
      next.click();
      next.focus();
    });
  });
  sync();
}

/**
 * The submit button says what the form is doing. static/tienda/acceso.js disables both submit
 * buttons while it signs in or registers, and writes the error in `[data-error]` before it turns
 * them back on. This mirrors that into `data-estado` (idle has none, `enviando`, `error`) for the
 * CSS to paint. It never reads a field value and never blocks or sends anything.
 */
function wireSubmitState(): void {
  document.querySelectorAll<HTMLFormElement>('#acceso form').forEach((form) => {
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
    const errorBox = form.querySelector<HTMLElement>('[data-error]');
    if (!button || !errorBox) {
      return;
    }
    new MutationObserver(() => {
      if (button.disabled) {
        button.dataset.estado = 'enviando';
      } else if (errorBox.textContent?.trim()) {
        button.dataset.estado = 'error';
      } else {
        delete button.dataset.estado;
      }
    }).observe(button, { attributes: true, attributeFilter: ['disabled'] });
    // Typing again is the answer to the error: the button goes back to idle.
    form.addEventListener('input', () => {
      if (button.dataset.estado === 'error') {
        delete button.dataset.estado;
      }
    });
  });
}

export function initServerAcceso(): void {
  initSiteShell();
  initEmbers();
  wirePasswordToggles();
  wireModeSwitch();
  wireCodeBoxes();
  wireLiveChecks();
  wireStrengthMeter();
  wireSubmitState();
}
