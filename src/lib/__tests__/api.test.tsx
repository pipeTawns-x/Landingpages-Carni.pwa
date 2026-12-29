import { beforeEach, describe, expect, it } from '@jest/globals';
import type { InternalAxiosRequestConfig } from 'axios';
import { api, tokenCsrf } from '../api';

async function ask(method: string): Promise<InternalAxiosRequestConfig> {
  let sent: InternalAxiosRequestConfig | undefined;
  await api.request({
    method,
    url: 'productos/',
    adapter: async (config) => {
      sent = config;
      return { data: null, status: 200, statusText: 'OK', headers: {}, config };
    }
  });
  return sent as InternalAxiosRequestConfig;
}

describe('the client of the API', () => {
  beforeEach(() => {
    document.body.innerHTML = '<input type="hidden" data-csrf value="from-the-page">';
  });

  it('asks the window of the store, for JSON', async () => {
    const sent = await ask('get');
    expect(sent.baseURL).toBe('/api/v1/');
    expect(sent.headers.get('Accept')).toBe('application/json');
  });

  it('sends the CSRF token only when something changes', async () => {
    expect((await ask('get')).headers.has('X-CSRFToken')).toBe(false);
    for (const method of ['post', 'put', 'patch', 'delete']) {
      expect((await ask(method)).headers.get('X-CSRFToken')).toBe('from-the-page');
    }
  });

  it('takes the token of a form when the page has no bag, and nothing when there is none', () => {
    document.body.innerHTML = '<form><input name="csrfmiddlewaretoken" value="of-the-form"></form>';
    expect(tokenCsrf()).toBe('of-the-form');
    document.body.innerHTML = '';
    expect(tokenCsrf()).toBe('');
  });
});
