/*
 * Ajustes: only improvements. Without it every section is a link, and every form a plain form.
 *
 *  - The sections are all in the page: opening one asks for nothing and keeps what was typed.
 *  - A form wakes up its «Guardar» when something changed, and «Descartar» puts it back.
 *  - Tienda shows how it will read, Pedidos tries an amount, Envío draws its rings and Dólares
 *    calculates. The server checks and decides again when the form arrives.
 *
 * Plain script, no module and no inline code: the CSP of the panel allows scripts of the site only.
 */
(function () {
  "use strict";

  var root = document.querySelector("[data-aj]");
  if (!root) {
    return;
  }
  function one(query, inside) {
    return (inside || root).querySelector(query);
  }
  function all(query, inside) {
    return Array.prototype.slice.call((inside || root).querySelectorAll(query));
  }
  function number(text) {
    var value = parseFloat(String(text).replace(/[^\d.]/g, ""));
    return isFinite(value) ? value : 0;
  }
  function pesos(value) {
    return "$" + value.toLocaleString("es-MX", {maximumFractionDigits: 2});
  }
  root.setAttribute("data-vivo", "");

  // ---------- The sections ----------
  var links = all("[data-aj-ir]");
  var sections = all(".aj-seccion");
  var pane = document.querySelector("[data-desliza]");

  function open(key) {
    // «Listo» belongs to the section that was saved, not to the next one.
    if (root.previousElementSibling) {
      root.previousElementSibling.remove();
    }
    root.setAttribute("data-seccion", key);
    // With none named, the first one waits open beside the index (a phone shows the index alone).
    sections.forEach(function (section, place) {
      var mine = key ? section.id === "aj-" + key : place === 0;
      section.hidden = !mine;
      section.classList.toggle("aj-entra", mine);
    });
    links.forEach(function (link) {
      if (key && link.getAttribute("data-aj-ir") === key) {
        link.setAttribute("aria-current", "true");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    (pane || window).scrollTo(0, 0);
    window.scrollTo(0, 0);
  }

  links.forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.metaKey || event.ctrlKey || event.shiftKey) {
        return;
      }
      event.preventDefault();
      var key = link.getAttribute("data-aj-ir");
      window.history.pushState(null, "", link.href);
      open(key);
      var title = key ? one("#aj-" + key + "-titulo") : one("[data-aj-ir]");
      title.focus({preventScroll: true});
    });
  });
  window.addEventListener("popstate", function () {
    var key = new URLSearchParams(window.location.search).get("seccion") || "";
    open(document.getElementById("aj-" + key) ? key : "");
  });

  // ---------- Saving ----------
  function sent(form) {
    return new URLSearchParams(new FormData(form)).toString();
  }
  all("[data-aj-forma]").forEach(function (form) {
    var before = sent(form);
    var bound = form.hasAttribute("data-cambios");
    var save = one("[type=submit]", form);
    var says = one("[data-aj-aviso]", form);
    function look() {
      var changed = bound || sent(form) !== before;
      form.toggleAttribute("data-cambios", changed);
      save.disabled = !changed;
      says.textContent = changed ? "Sin guardar" : "";
    }
    form.addEventListener("input", look);
    form.addEventListener("change", look);
    form.addEventListener("aj:cambio", look);
    form.addEventListener("reset", function () {
      window.setTimeout(function () {
        form.dispatchEvent(new CustomEvent("aj:vuelve"));
        look();
      });
    });
    look();
  });

  // ---------- Tienda ----------
  var DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  function listed(words) {
    return words.length > 1 ? words.slice(0, -1).join(", ") + " y " + words[words.length - 1] : words.join("");
  }
  function capital(text) {
    return text.charAt(0).toUpperCase() + text.slice(1);
  }
  function openDays(places) {
    if (places.length === 7) {
      return "Todos los días";
    }
    var together = places.length > 2 && places[places.length - 1] - places[0] === places.length - 1;
    var names = places.map(function (place) { return DAYS[place]; });
    return capital(together ? names[0] + " a " + names[names.length - 1] : listed(names)) || "Sin días";
  }
  function closedDays(places, holidays) {
    var closed = DAYS.filter(function (day, place) { return places.indexOf(place) < 0; });
    closed = closed.map(function (day) { return /o$/.test(day) ? day + "s" : day; });
    if (holidays) {
      closed.push("festivos");
    }
    return closed.length ? capital(listed(closed)) + ", cerrado" : "También abrimos en días festivos";
  }
  (function () {
    var form = one("#aj-tienda form");
    var fields = form.elements;
    function show(name, text) {
      one('[data-aj-ver="' + name + '"]', form).textContent = text;
    }
    function phone(input) {
      var digits = input.value.replace(/\D/g, "").replace(/^52(?=\d{10}$)/, "").slice(0, 10);
      return digits.replace(/^(\d{3})(\d{0,3})(\d{0,4}).*$/, "$1 $2 $3").trim();
    }
    function draw() {
      var places = all('[name="open_days"]:checked', form).map(function (day) { return day.value - 1; });
      ["phone", "whatsapp"].forEach(function (name) { show(name, "+52 " + phone(fields[name])); });
      ["email", "street", "city"].forEach(function (name) { show(name, fields[name].value); });
      ["opens", "closes"].forEach(function (name) { show(name, fields[name].value.replace(/^0/, "")); });
      show("dias", openDays(places));
      show("cerrado", closedDays(places, fields.closed_on_holidays.checked));
      one("[data-aj-probar]", form).href = "https://wa.me/52" + phone(fields.whatsapp).replace(/ /g, "");
    }
    ["phone", "whatsapp"].forEach(function (name) {
      fields[name].addEventListener("blur", function () { fields[name].value = phone(fields[name]); });
    });
    form.addEventListener("input", draw);
    form.addEventListener("aj:vuelve", draw);
  })();

  // ---------- Pedidos ----------
  (function () {
    var form = one("#aj-pedidos form");
    var hours = form.elements.delivery_window_hours;
    var store = one("#aj-tienda form").elements;
    var trial = one("[data-aj-prueba]", form);
    var amount = one("[data-aj-monto]", form);
    function minutes(clock) {
      var parts = clock.split(":");
      return Number(parts[0]) * 60 + Number(parts[1]);
    }
    function draw() {
      // The hours run while the store is open, as ventas/ventana.py counts them.
      var opens = minutes(store.opens.value);
      var day = minutes(store.closes.value) - opens;
      var asked = number(hours.value) * 60;
      if (day > 0 && asked) {
        var days = Math.ceil(asked / day) - 1;
        var end = opens + asked - days * day;
        var when = Math.floor(end / 60) + ":" + String(end % 60).padStart(2, "0");
        when += days === 1 ? " del siguiente día que abres" : days > 1 ? ", " + days + " días de trabajo después" : "";
        one("[data-aj-tarde]", form).textContent = "Pagado al abrir, se marca atrasado a las " + when + ".";
      }
      var total = number(amount.value);
      var top = number(form.elements.order_max_mxn.value);
      all("[data-aj-pasa]", trial).forEach(function (row) {
        var least = number(form.elements[row.getAttribute("data-aj-pasa")].value);
        var fits = total >= least && (!top || total <= top);
        row.toggleAttribute("data-bien", fits);
        one("span", row).textContent = fits ? "Pasa" : total < least ? "Faltan " + pesos(least - total) : "Se pasa por " + pesos(total - top);
      });
    }
    all("[data-aj-paso]", form).forEach(function (step) {
      step.hidden = false;
      step.addEventListener("click", function () {
        hours.value = Math.min(72, Math.max(1, number(hours.value) + Number(step.getAttribute("data-aj-paso"))));
        form.dispatchEvent(new CustomEvent("aj:cambio"));
        draw();
      });
    });
    trial.hidden = false;
    form.addEventListener("input", draw);
    form.addEventListener("aj:vuelve", draw);
    draw();
  })();

  // ---------- Envío ----------
  (function () {
    var form = one("#aj-envio form");
    var list = one("[data-aj-zonas]", form);
    var add = one("[data-aj-agregar]", form);
    var drawing = one("[data-aj-anillos]", form);
    var free = one("[data-aj-gratis]", form);
    var next = all("[data-aj-zona]", list).length;
    all("[data-vacia]", list).forEach(function (row) { row.remove(); });

    function draw() {
      var rows = all("[data-aj-zona]", list).map(function (row) {
        var gone = one(".aj-quitar input", row).checked;
        return {row: row, km: gone ? 0 : number(one('[name$="-to_km"]', row).value)};
      });
      var near = rows.filter(function (zone) { return zone.km; }).sort(function (a, b) { return a.km - b.km; });
      var top = near.length ? near[near.length - 1].km : 1;
      rows.forEach(function (zone) { zone.row.removeAttribute("data-lugar"); });
      while (drawing.children.length > near.length) {
        drawing.firstElementChild.remove();
      }
      while (drawing.children.length < near.length) {
        var circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        circle.setAttribute("cx", "110");
        circle.setAttribute("cy", "110");
        circle.setAttribute("r", "104");
        drawing.prepend(circle);
      }
      near.forEach(function (zone, index) {
        var place = String(index + 1);
        zone.row.setAttribute("data-lugar", place);
        var ring = drawing.children[near.length - 1 - index];
        ring.setAttribute("data-lugar", place);
        ring.setAttribute("r", (16 + 88 * zone.km / top).toFixed(1));
      });
      one("[data-aj-desde]", form).hidden = !free.checked;
    }
    var start = list.innerHTML;
    add.hidden = false;
    add.addEventListener("click", function () {
      var mold = one("[data-aj-molde]", form).innerHTML.replace(/__N__/g, String(next));
      next += 1;
      list.insertAdjacentHTML("beforeend", mold);
      var row = list.lastElementChild;
      row.classList.add("aj-entra");
      one('[name$="-name"]', row).focus();
      form.dispatchEvent(new CustomEvent("aj:cambio"));
      draw();
    });
    form.addEventListener("input", draw);
    form.addEventListener("aj:vuelve", function () {
      list.innerHTML = start;
      draw();
    });
    draw();
  })();

  // ---------- Dólares ----------
  (function () {
    var box = one("[data-aj-cambio]");
    if (!box) {
      return;
    }
    var typed = one("#aj-dolares form").elements.rate;
    var mxn = one("[data-aj-pesos]", box);
    var usd = one("[data-aj-dolares]", box);
    var margin = number(box.getAttribute("data-aj-margen"));
    var last = mxn;
    function house() {
      return typed.value ? number(typed.value) * (1 - margin / 100) : number(box.getAttribute("data-aj-cambio"));
    }
    function draw() {
      var rate = house();
      if (!rate) {
        return;
      }
      if (last === mxn) {
        usd.value = (number(mxn.value) / rate).toFixed(2);
      } else {
        mxn.value = (number(usd.value) * rate).toFixed(2);
      }
      one("[data-aj-cuenta]", box).textContent = "A " + pesos(rate) + " por dólar";
    }
    [mxn, usd].forEach(function (input) {
      input.addEventListener("input", function () {
        last = input;
        draw();
      });
    });
    typed.addEventListener("input", draw);
    box.hidden = false;
    draw();
  })();
})();
