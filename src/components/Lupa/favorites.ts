const key = 'carni_store_favorites_v1';
const eventName = 'store-favorite-change';
function saved(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) || '[]');
    return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
  } catch { return []; }
}
export function isFavorite(url: string): boolean { return saved().includes(url); }
export function toggleFavorite(url: string): void {
  const values = saved();
  try {
    localStorage.setItem(key, JSON.stringify(values.includes(url) ? values.filter(v => v !== url) : [...values, url]));
    window.dispatchEvent(new Event(eventName));
  } catch { /* Storage is optional; never imply a failed write succeeded. */ }
}
export function watchFavorites(refresh: () => void): () => void {
  window.addEventListener(eventName, refresh);
  window.addEventListener('storage', refresh);
  return () => {
    window.removeEventListener(eventName, refresh);
    window.removeEventListener('storage', refresh);
  };
}
export function mountFavorite(button: HTMLButtonElement): void {
  const url = button.dataset.storeFavorite!;
  const refresh = () => button.setAttribute('aria-pressed', String(isFavorite(url)));
  refresh();
  watchFavorites(refresh);
  button.hidden = false;
  button.addEventListener('click', () => toggleFavorite(url));
}
