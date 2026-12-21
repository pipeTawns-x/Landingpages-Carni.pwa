// Print button of the comanda (ventas/comanda/comanda.html).
//
// The CSP of the panel admits no inline script and no inline handler, so the click is wired here,
// from a file the site itself serves. The button ships hidden: without this script the sheet still
// prints from the menu of the browser, and a button that did nothing would only mislead.

for (const button of document.querySelectorAll("[data-imprimir]")) {
  button.hidden = false;
  button.addEventListener("click", () => window.print());
}
