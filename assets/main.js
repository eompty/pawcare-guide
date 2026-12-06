/* PawCare Guide - small progressive enhancements:
   theme toggle, topic filter, and the spam-gated contact form. */
(function () {
  "use strict";

  /* ---- theme --------------------------------------------------------- */
  var root = document.documentElement;
  var btn = document.getElementById("themeToggle");
  var media = window.matchMedia("(prefers-color-scheme: dark)");

  function current() {
    return root.getAttribute("data-theme") || (media.matches ? "dark" : "light");
  }

  function paint() {
    if (!btn) return;
    var next = current() === "dark" ? "light" : "dark";
    btn.setAttribute("aria-label", "Switch to " + next + " mode");
    btn.setAttribute("title", "Switch to " + next + " mode");
  }

  if (btn) {
    paint();
    btn.addEventListener("click", function () {
      var next = current() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try {
        localStorage.setItem("pcg-theme", next);
      } catch (e) {}
      paint();
    });
  }

  media.addEventListener("change", function () {
    if (!root.getAttribute("data-theme")) paint();
  });

  /* ---- topic filter -------------------------------------------------- */
  var grid = document.getElementById("guideGrid");
  var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var cards = grid
    ? Array.prototype.slice.call(grid.querySelectorAll(".guide-row"))
    : [];
  var note = document.getElementById("emptyNote");

  function apply(filter) {
    var shown = 0;
    cards.forEach(function (card) {
      var match = filter === "all" || card.getAttribute("data-category") === filter;
      card.hidden = !match;
      if (match) shown += 1;
    });
    chips.forEach(function (chip) {
      chip.classList.toggle("is-active", chip.getAttribute("data-filter") === filter);
    });
    if (note) note.hidden = shown !== 0;
  }

  if (grid) {
    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        apply(chip.getAttribute("data-filter"));
        try {
          var url = new URL(window.location.href);
          url.hash = "guides";
          history.replaceState({}, "", url);
        } catch (e) {}
      });
    });
  }

  /* ---- contact form --------------------------------------------------
     The endpoint is kept base64'd in the page so the address is not plain
     text for a scraper. The button starts disabled; a form that has not
     loaded this script cannot submit anywhere. */
  var form = document.querySelector(".contact-form");
  if (!form) return;

  var submit = form.querySelector('button[type="submit"]');
  var status = document.getElementById("formStatus");
  var started = Date.now();
  var sentNote = form.getAttribute("data-sent-note") || "Message sent. Thank you.";

  function say(message, kind) {
    if (!status) return;
    status.textContent = message;
    status.className = "form-status is-shown" + (kind ? " is-" + kind : "");
  }

  function decode(value) {
    try {
      return decodeURIComponent(
        Array.prototype.map
          .call(atob(value), function (c) {
            return "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2);
          })
          .join("")
      );
    } catch (e) {
      return "";
    }
  }

  var endpoint = decode(form.getAttribute("data-endpoint") || "");
  if (endpoint) {
    form.setAttribute("action", endpoint);
    if (submit) submit.disabled = false;
  }

  if (/[?&]sent=1\b/.test(window.location.search)) {
    say(sentNote, "ok");
    if (form.parentNode) {
      var h = form.querySelector("h2");
      if (h) h.textContent = "Thank you";
    }
  }

  form.addEventListener("submit", function (event) {
    var honey = form.querySelector('[name="_honey"]');
    if ((honey && honey.value.trim() !== "") || !endpoint) {
      event.preventDefault();
      return;
    }
    if (Date.now() - started < 3000) {
      event.preventDefault();
      say("One moment - the form is still warming up. Please send again.", "error");
      return;
    }
    if (submit) {
      submit.disabled = true;
      submit.textContent = "Sending…";
    }
  });
})();
