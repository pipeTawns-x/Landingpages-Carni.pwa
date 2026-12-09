/**
 * A tiny browser-like HTTP client for the e2e (no dependency): one cookie jar per visitor, no
 * automatic redirects (each step asserts its own status and Location), and helpers that read the
 * CSRF token and links out of the HTML the server painted. Runs against the preview server
 * (CARNI_E2E_URL, default http://127.0.0.1:8010), never against production.
 */
export const BASE = process.env.CARNI_E2E_URL ?? 'http://127.0.0.1:8010';

/** True when the preview answers; the e2e skips itself otherwise. */
export async function previewIsUp() {
  try {
    const response = await fetch(`${BASE}/`, { redirect: 'manual', signal: AbortSignal.timeout(3000) });
    return response.status === 200;
  } catch {
    return false;
  }
}

export class Visitor {
  constructor() {
    this.cookies = new Map();
    this.token = '';
  }

  /** The CSRF token the last painted form carried (the cookie name changes per settings). */
  #keepToken(html) {
    const token = html.match(/name="csrfmiddlewaretoken" value="([^"]+)"/)?.[1];
    if (token) this.token = token;
  }

  #remember(response) {
    for (const line of response.headers.getSetCookie()) {
      const [pair] = line.split(';');
      const index = pair.indexOf('=');
      this.cookies.set(pair.slice(0, index).trim(), pair.slice(index + 1).trim());
    }
  }

  #headers(extra = {}) {
    const cookie = [...this.cookies].map(([name, value]) => `${name}=${value}`).join('; ');
    return { ...(cookie ? { Cookie: cookie } : {}), ...extra };
  }

  async get(path) {
    const response = await fetch(new URL(path, BASE), { redirect: 'manual', headers: this.#headers() });
    this.#remember(response);
    const html = await response.text();
    this.#keepToken(html);
    return { status: response.status, location: response.headers.get('location'), html };
  }

  /** A form POST, the way the browser sends it: CSRF token in the body, Referer of the site. */
  async post(path, fields) {
    const body = new URLSearchParams({ csrfmiddlewaretoken: this.token, ...fields });
    const response = await fetch(new URL(path, BASE), {
      method: 'POST',
      redirect: 'manual',
      headers: this.#headers({
        'Content-Type': 'application/x-www-form-urlencoded',
        Referer: `${BASE}/`
      }),
      body
    });
    this.#remember(response);
    return { status: response.status, location: response.headers.get('location'), html: await response.text() };
  }
}

/** Every href of the page that matches `pattern`. */
export function links(html, pattern) {
  return [...html.matchAll(/href="([^"]+)"/g)].map((match) => match[1]).filter((href) => pattern.test(href));
}

/** The `action` of the first form whose opening tag matches `pattern`. */
export function formAction(html, pattern) {
  const tag = [...html.matchAll(/<form\b[^>]*>/g)].map((match) => match[0]).find((open) => pattern.test(open));
  return tag ? tag.match(/action="([^"]+)"/)?.[1] ?? null : null;
}
