/** Mount the builder on the page Django draws (templates/inventory/package_form.html). */
import { createRoot, type Root } from 'react-dom/client';
import { Builder } from './Builder';
import type { CatalogItem } from './lines';

export function mountBuilder(): Root | null {
  const host = document.querySelector<HTMLElement>('[data-package-builder]');
  const field = document.querySelector<HTMLInputElement>('#id_lineas');
  const data = document.getElementById('package-catalog');
  if (!host || !field || !data?.textContent || host.dataset.mounted === 'true') return null;
  host.dataset.mounted = 'true';

  const root = createRoot(host);
  root.render(
    <Builder
      catalog={JSON.parse(data.textContent) as CatalogItem[]}
      field={field}
      priceInput={document.querySelector('#id_price_per_kg')}
      servesInput={document.querySelector('#id_serves')}
      imageInput={document.querySelector('#id_image_url')}
      summarySlot={document.querySelector('[data-package-summary]')}
      photoSlot={document.querySelector('[data-package-photo-note]')}
    />
  );
  return root;
}
