/**
 * Animate the flame tips from the charcoal photograph itself. The carbon bed stays
 * still. The fallback is the same image in CSS; never put a second image over the film.
 */
export function mountStoreHearth(doc: Document): () => void {
  const body = doc.body;
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const view = doc.createElement('canvas');
  view.className = 'store-hearth-motion';
  view.setAttribute('aria-hidden', 'true');
  const context = view.getContext('2d');
  const texture = getComputedStyle(body).getPropertyValue('--hearth-texture').trim();
  const url = /^url\(["']?(.*?)["']?\)$/.exec(texture)?.[1];
  if (!context || !url) return () => {};

  const photo = new Image();
  const coals = doc.createElement('canvas');
  let disposed = false;
  let frame = 0;
  let last = -Infinity;
  const width = 800;
  function draw(time: number) {
    frame = requestAnimationFrame(draw);
    if (time - last < 1000 / 24 || !context) return;
    last = time;
    const t = time / 1000, h = view.height;
    context.drawImage(photo, 0, 0, width, h);
    // Pulse the incandescent cracks captured in the photo, not a glow over the page.
    context.globalCompositeOperation = 'screen';
    context.globalAlpha = .32 + .17 * Math.sin(t * 2.3) + .12 * Math.sin(t * 4.7);
    context.drawImage(coals, 0, 0);
    context.globalAlpha = 1;
    context.globalCompositeOperation = 'source-over';
    // Distort just the upper part of each flame (photo-relative coordinates).
    // Feather to zero at each boundary, so the ash and the logs never wobble.
    for (const [cx, top, bottom, radius, phase] of [
      [.57, .50, .80, .066, 0], [.86, .15, .73, .115, 2]
    ]) {
      const x = Math.round((cx - radius) * width), w = Math.round(radius * width * 2);
      const y0 = Math.floor(top * h), y1 = Math.floor(bottom * h);
      for (let y = y0; y < y1; y += 2) {
        const z = (y - y0) / (y1 - y0);
        const shift = Math.sin(z * Math.PI) * (1 - z) *
          (Math.sin(t * 3.1 + z * 5 + phase) * 9 + Math.sin(t * 5.3 + z * 7) * 3);
        context.drawImage(photo, x / width * photo.width, y / h * photo.height,
          w / width * photo.width, 2 / h * photo.height, x + shift, y, w, 2);
      }
    }
  }
  function sync() {
    cancelAnimationFrame(frame);
    frame = 0;
    if (disposed || motion.matches || doc.hidden || !photo.naturalWidth) {
      view.remove();
      return;
    }
    if (!view.isConnected) body.prepend(view);
    last = -Infinity;
    frame = requestAnimationFrame(draw);
  }
  photo.onload = () => {
    view.width = width;
    view.height = Math.max(1, Math.round(width * photo.naturalHeight / photo.naturalWidth));
    coals.width = width;
    coals.height = view.height;
    const mask = coals.getContext('2d');
    if (mask) {
      mask.drawImage(photo, 0, 0, width, view.height);
      const pixels = mask.getImageData(0, 0, width, view.height);
      for (let i = 0; i < pixels.data.length; i += 4) {
        const r = pixels.data[i], g = pixels.data[i + 1], b = pixels.data[i + 2];
        pixels.data[i + 3] = Math.max(0, Math.min(255, (r - b - 32) * 2, (r - g) * 4));
      }
      mask.putImageData(pixels, 0, 0);
    }
    sync();
  };
  photo.src = url;
  motion.addEventListener('change', sync);
  doc.addEventListener('visibilitychange', sync);
  return () => {
    disposed = true;
    cancelAnimationFrame(frame);
    photo.onload = null;
    view.remove();
    motion.removeEventListener('change', sync);
    doc.removeEventListener('visibilitychange', sync);
  };
}
