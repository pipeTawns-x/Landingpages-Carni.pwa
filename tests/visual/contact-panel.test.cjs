/** Contact drawer: preserve native controls and five channels while adding useful business context. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const read = (file) => fs.readFileSync(path.resolve(__dirname, '../..', file), 'utf8');
const template = read('backend/ventas/templates/ventas/parciales/_cabecera.html');
const contact = template.slice(template.indexOf('<div class="site-contact"'));
const css = read('css/components/site-shell.css');

test('contact retains five working channels and native close control', () => {
  assert.equal((contact.match(/class="site-contact__item"/g) || []).length, 5);
  for (const channel of ['negocio.telefono_href', 'mailto:{{ negocio.correo }}', 'negocio.whatsapp_href', '#contacto', '#preguntas']) assert.ok(contact.includes(channel), channel);
  assert.match(contact, /popover aria-labelledby="site-contact-title"/);
  assert.match(contact, /popovertarget="site-contact" popovertargetaction="hide"/);
});

test('contact has an editorial introduction and a useful footer from business data', () => {
  assert.match(contact, /class="site-contact__intro"/);
  assert.match(contact, /<div class="site-contact__footer">/);
  assert.ok(contact.includes('negocio.nombre'));
  assert.ok(contact.includes('Consulta nuestra ubicación, horarios y redes en «Contáctanos».'));
  assert.doesNotMatch(contact, /horario\./, 'preserve the existing no-hours-banner contract');
});

test('contact uses an edge-to-edge responsive sheet and a bottom anchored footer', () => {
  const panel = css.match(/\.site-contact\s*\{([^}]+)\}/)[1];
  assert.match(panel, /width:\s*min\(520px,\s*100vw\)/);
  assert.match(panel, /height:\s*100dvh/);
  assert.match(css, /\.site-contact__footer\s*\{[^}]*margin-top:\s*auto/s);
  assert.match(css, /env\(safe-area-inset-bottom/);
});
