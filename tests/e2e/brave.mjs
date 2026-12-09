/**
 * Headless Brave over the DevTools protocol, with node's own WebSocket (no dependency). The
 * house browser is Brave; where it is not installed (CI), `braveIsInstalled()` is false and the
 * browser layer of the e2e skips. The CLI's --window-size clamps phones to 500 px, so the
 * viewport is set by Emulation.setDeviceMetricsOverride instead.
 */
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BRAVE = process.env.BRAVE_PATH ?? '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser';
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export const braveIsInstalled = () => existsSync(BRAVE);

export async function openBrave() {
  const port = 9300 + Math.floor(Math.random() * 600);
  const profile = mkdtempSync(join(tmpdir(), 'carni-e2e-brave-'));
  const child = spawn(BRAVE, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--hide-scrollbars', 'about:blank'], { stdio: 'ignore', detached: true });
  let target;
  for (let tries = 0; tries < 50 && !target; tries += 1) {
    await sleep(200);
    try {
      target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((entry) => entry.type === 'page');
    } catch {
      /* not listening yet */
    }
  }
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve) => socket.addEventListener('open', resolve));
  let id = 0;
  const pending = new Map();
  socket.addEventListener('message', (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      pending.get(message.id)(message);
      pending.delete(message.id);
    }
  });
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      id += 1;
      pending.set(id, resolve);
      socket.send(JSON.stringify({ id, method, params }));
    });
  await send('Page.enable');
  await send('Runtime.enable');
  // A headless page has no focused window: without this, focus() fires no focus event, as a keyboard would.
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  await send('Page.addScriptToEvaluateOnNewDocument', {
    source:
      "window.__cls=0;window.__lcp=0;new PerformanceObserver(l=>{for(const e of l.getEntries()){if(!e.hadRecentInput)window.__cls+=e.value}}).observe({type:'layout-shift',buffered:true});new PerformanceObserver(l=>{const es=l.getEntries();window.__lcp=es[es.length-1].startTime}).observe({type:'largest-contentful-paint',buffered:true});"
  });

  return {
    async visit(url, { width, height, reduce = false, noScript = false }) {
      await send('Emulation.setScriptExecutionDisabled', { value: noScript });
      await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 768 });
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: reduce ? 'reduce' : 'no-preference' }] });
      await send('Page.navigate', { url });
      await sleep(3000);
    },
    /** A real key press (keydown + keyup), as the keyboard sends it: `Escape`, `Enter`, `Tab`. */
    async press(key) {
      const codes = { Escape: 27, Enter: 13, Tab: 9 };
      const base = { key, code: key, windowsVirtualKeyCode: codes[key] ?? 0, nativeVirtualKeyCode: codes[key] ?? 0 };
      await send('Input.dispatchKeyEvent', { type: key === 'Enter' ? 'keyDown' : 'rawKeyDown', ...base, ...(key === 'Enter' ? { text: '\r' } : {}) });
      await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base });
      await sleep(250);
    },
    /** Text typed into the focused field, as the keyboard would insert it. */
    async type(text) {
      await send('Input.insertText', { text });
      await sleep(400);
    },
    /** The real mouse pointer moved to viewport coordinates (hover, leave). */
    async move(x, y) {
      await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
      await sleep(250);
    },
    /** A real mouse click at viewport coordinates. */
    async clickAt(x, y) {
      await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
      await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
      await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
      await sleep(400);
    },
    /** A PNG of the viewport written to `file` (side-by-side captures of the sections). */
    async screenshot(file) {
      const answer = await send('Page.captureScreenshot', { format: 'png' });
      writeFileSync(file, Buffer.from(answer.result.data, 'base64'));
    },
    async evaluate(expression) {
      const answer = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      return answer.result.result.value;
    },
    close() {
      socket.close();
      try {
        process.kill(-child.pid, 'SIGKILL');
      } catch {
        /* already gone */
      }
      rmSync(profile, { recursive: true, force: true });
    }
  };
}
