/*
 * The chat of the Asistente: only an improvement. Without it each question is a plain form that
 * answers with the whole page.
 *
 *  - A question goes by POST and its answer comes back drawn by the server (chat_respuesta.html).
 *  - «¿Y ayer?» works because the form carries what the last answer was about.
 *  - A change of the Agenda is confirmed in its own message, and the calendar below is drawn again.
 *  - The conversation lives in this page only: leaving it erases it.
 *
 * Plain script, no module and no inline code: the CSP of the panel allows scripts of the site only.
 */
(function () {
  "use strict";

  var chat = document.querySelector("[data-chat]");
  if (!chat || !window.fetch) {
    return;
  }
  var thread = chat.querySelector("[data-chat-hilo]");
  var form = document.getElementById("chat-forma");
  var box = form.elements.pregunta;
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  // The dots stay long enough to be read, not to blink.
  var LEAST_WAIT = 380;
  var busy = false;
  chat.setAttribute("data-vivo", "");

  function add(node) {
    node.classList.add("chat__nuevo");
    thread.append(node);
    return node;
  }

  function showFrom(node) {
    thread.scrollTo({ top: node.offsetTop - 12, behavior: still.matches ? "auto" : "smooth" });
  }

  function bubble(text) {
    var node = document.createElement("p");
    node.className = "chat__yo";
    node.textContent = text;
    return add(node);
  }

  function parsed(html) {
    var holder = document.createElement("template");
    holder.innerHTML = html.trim();
    return holder.content.querySelector(".chat__turno");
  }

  function dots() {
    var node = document.createElement("div");
    var face = document.createElement("img");
    var globe = document.createElement("div");
    face.className = "chat__cara";
    face.alt = "";
    face.src = chat.querySelector(".chat__avatar").src;
    globe.className = "chat__globo";
    globe.append(document.createElement("i"), document.createElement("i"), document.createElement("i"));
    node.className = "chat__turno chat__piensa";
    node.setAttribute("aria-hidden", "true");
    node.append(face, globe);
    return add(node);
  }

  function excuse(text) {
    var node = document.createElement("div");
    var words = document.createElement("p");
    node.className = "chat__turno";
    words.textContent = text;
    var globe = document.createElement("div");
    globe.className = "chat__globo";
    globe.append(words);
    node.append(document.createElement("span"), globe);
    return node;
  }

  /* Send a form and give back the turn it answers. A sign-in page in its place means the visit ended. */
  function send(url, data) {
    return fetch(url, {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-Requested-With": "XMLHttpRequest" },
    }).then(function (response) {
      if (response.redirected) {
        window.location.reload();
        throw new Error("signed out");
      }
      return response.text().then(function (html) {
        var turn = parsed(html);
        if (!turn) {
          throw new Error("no answer");
        }
        return { ok: response.ok, turn: turn };
      });
    });
  }

  function pause(ms) {
    return new Promise(function (resolve) {
      setTimeout(resolve, still.matches ? 0 : ms);
    });
  }

  function ask(question) {
    if (busy || !question) {
      return;
    }
    busy = true;
    var data = new FormData(form);
    data.set("pregunta", question);
    data.delete("sugerida");
    var mine = bubble(question);
    var waiting = dots();
    box.value = "";
    showFrom(mine);
    Promise.all([send(form.action, data), pause(LEAST_WAIT)])
      .then(function (results) {
        var turn = results[0].turn;
        form.elements.antes.value = turn.dataset.antes || "";
        waiting.remove();
        add(turn);
      })
      .catch(function () {
        waiting.remove();
        add(excuse("No pude contestar. Revisa tu conexión e inténtalo otra vez."));
        box.value = question;
      })
      .then(function () {
        busy = false;
        showFrom(mine);
      });
  }

  function drawAgendaAgain(day) {
    var url = window.location.pathname.replace(/mensaje\/$/, "");
    if (day) {
      url += "?mes=" + day.slice(0, 7) + "&dia=" + day;
    }
    fetch(url, { credentials: "same-origin" })
      .then(function (response) {
        return response.text();
      })
      .then(function (html) {
        var fresh = new DOMParser().parseFromString(html, "text/html").getElementById("agenda");
        var old = document.getElementById("agenda");
        if (fresh && old) {
          old.replaceWith(document.importNode(fresh, true));
        }
      })
      .catch(function () {});
  }

  function save(draft) {
    if (busy) {
      return;
    }
    busy = true;
    var day = draft.elements.date ? draft.elements.date.value : "";
    send(draft.action, new FormData(draft))
      .then(function (result) {
        var turn = add(result.turn);
        if (result.ok) {
          draft.setAttribute("data-guardado", "");
          drawAgendaAgain(day);
        }
        turn.scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" });
      })
      .catch(function () {
        add(excuse("No se guardó. Inténtalo otra vez.")).scrollIntoView({ block: "nearest" });
      })
      .then(function () {
        busy = false;
      });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var from = event.submitter;
    ask((from && from.name === "sugerida" ? from.value : box.value).trim());
  });

  thread.addEventListener("submit", function (event) {
    if (event.target.matches("[data-chat-borrador]")) {
      event.preventDefault();
      save(event.target);
    }
  });

  thread.addEventListener("click", function (event) {
    var change = event.target.closest("[data-chat-cambiar]");
    if (change) {
      event.preventDefault();
      box.value = change.dataset.chatCambiar;
      box.focus();
    }
  });

  box.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  // The page that answered a plain form opens on its answer.
  var asked = thread.querySelector(".chat__yo");
  if (asked) {
    thread.scrollTop = asked.offsetTop - 12;
  }
})();
