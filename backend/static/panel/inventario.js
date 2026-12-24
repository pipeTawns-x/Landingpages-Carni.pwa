/*
 * Inventario: the script is only an improvement. Without it every price and «Stock +» is a plain
 * form and a link walks the pages.
 *
 *  - A photo that does not load leaves the initials of the product.
 *  - The price reads as text and turns into a field on focus: Enter saves, Esc puts the old price
 *    back. The save button shows only once the number changed.
 *  - One action of the table is open at a time; Esc or a click elsewhere closes it.
 *  - The next rows are appended when the end of the table comes near, until the last product. A
 *    failed request brings the plain link back.
 *
 * Plain script, no module and no inline code: the CSP of the panel allows scripts of the site only.
 */
(function () {
  "use strict";

  var root = document.documentElement;

  /* ---------- Photos ---------- */

  document.addEventListener(
    "error",
    function (event) {
      if (event.target.tagName === "IMG" && event.target.closest(".inv-foto")) {
        event.target.hidden = true;
      }
    },
    true
  );

  // Choosing a category searches at once; without the script the button does it.
  document.addEventListener("change", function (event) {
    if (event.target.matches("select[data-al-cambiar]")) {
      event.target.form.requestSubmit();
    }
  });

  var body = document.querySelector("[data-filas]");
  if (!body) {
    return;
  }
  root.classList.add("inv-js");

  /* ---------- Inline price edit ---------- */

  function editor(target) {
    return target.closest ? target.closest("[data-editor]") : null;
  }

  function markEdited(form) {
    var input = form.elements.price;
    form.classList.toggle("es-editado", input.value.trim() !== input.defaultValue);
  }

  body.addEventListener("input", function (event) {
    var form = editor(event.target);
    if (form && event.target.name === "price") {
      markEdited(form);
    }
  });

  body.addEventListener("focusin", function (event) {
    var form = editor(event.target);
    if (form && event.target.name === "price") {
      event.target.select();
    }
  });

  body.addEventListener("submit", function (event) {
    var form = editor(event.target);
    // Enter on an unchanged price asks nothing of the server.
    if (form && !form.classList.contains("es-editado")) {
      event.preventDefault();
    }
  });

  body.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") {
      return;
    }
    var form = editor(event.target);
    if (form && event.target.name === "price") {
      event.target.value = event.target.defaultValue;
      markEdited(form);
      event.target.blur();
      return;
    }
    var open = event.target.closest ? event.target.closest("details[open]") : null;
    if (open) {
      open.open = false;
      open.querySelector("summary").focus();
    }
  });

  /* ---------- One row action open at a time ---------- */

  body.addEventListener(
    "toggle",
    function (event) {
      var opened = event.target;
      if (!opened.open || !opened.classList.contains("inv-accion")) {
        return;
      }
      body.querySelectorAll("details.inv-accion[open]").forEach(function (other) {
        if (other !== opened) {
          other.open = false;
        }
      });
      var field = opened.querySelector("input[name=qty]");
      if (field) {
        field.focus();
      }
    },
    true
  );

  document.addEventListener("click", function (event) {
    body.querySelectorAll("details.inv-accion[open]").forEach(function (open) {
      if (!open.contains(event.target)) {
        open.open = false;
      }
    });
  });

  /* ---------- Infinite scroll ---------- */

  var nav = document.querySelector("[data-siguiente]");
  if (!nav || !("IntersectionObserver" in window) || !window.fetch) {
    return;
  }
  var link = nav.querySelector("a");
  var status = nav.querySelector("[role=status]");
  var counter = document.querySelector("[data-contador]");
  var next = nav.getAttribute("data-siguiente") + "&partial=1";
  var loading = false;

  link.hidden = true;

  function finish() {
    observer.disconnect();
    nav.hidden = true;
  }

  function fail() {
    loading = false;
    status.hidden = true;
    link.hidden = false;
    observer.disconnect();
  }

  function load() {
    if (loading || !next) {
      return;
    }
    loading = true;
    status.hidden = false;
    fetch(next, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (response) {
        if (!response.ok || response.redirected) {
          throw new Error("no se pudo cargar");
        }
        var following = response.headers.get("X-Siguiente");
        return response.text().then(function (html) {
          return { html: html, following: following };
        });
      })
      .then(function (result) {
        var before = body.querySelectorAll("tr[id^=p-]").length;
        body.insertAdjacentHTML("beforeend", result.html);
        var added = body.querySelectorAll("tr[id^=p-]").length - before;
        if (counter) {
          counter.textContent = String(Number(counter.textContent) + added);
        }
        loading = false;
        status.hidden = true;
        next = result.following;
        if (!next || !added) {
          finish();
        } else {
          // Still near the end after the new rows (short rows)? Ask the observer again.
          observer.unobserve(nav);
          observer.observe(nav);
        }
      })
      .catch(fail);
  }

  var observer = new IntersectionObserver(
    function (entries) {
      if (entries.some(function (entry) { return entry.isIntersecting; })) {
        load();
      }
    },
    // On a phone the page scrolls in a pane of its own: `scrollMargin` is the margin of that pane.
    { rootMargin: "0px 0px 480px 0px", scrollMargin: "0px 0px 480px 0px" }
  );
  observer.observe(nav);
})();
