import axios, { type AxiosInstance } from 'axios';

const SOLO_LEEN = ['get', 'head', 'options'];

/** The CSRF token Django printed in the page: the bag and every form carry one. */
export function tokenCsrf(raiz: ParentNode = document): string {
  return raiz.querySelector<HTMLInputElement>('[data-csrf], [name="csrfmiddlewaretoken"]')?.value ?? '';
}

/**
 * The one client of `/api/v1/` for the islands. Same origin and JSON. Who is asking is said by the
 * Django session, a cookie this script cannot read, so there is no token to keep in the browser.
 */
export const api: AxiosInstance = axios.create({
  baseURL: '/api/v1/',
  timeout: 20_000,
  headers: { Accept: 'application/json' }
});

api.interceptors.request.use((config) => {
  if (!SOLO_LEEN.includes((config.method ?? 'get').toLowerCase())) {
    config.headers.set('X-CSRFToken', tokenCsrf());
  }
  return config;
});
