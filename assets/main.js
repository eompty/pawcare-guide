/* PawCare Guide - small progressive enhancements: theme toggle, topic filter. */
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
  if (!grid) return;

  var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var cards = Array.prototype.slice.call(grid.querySelectorAll(".card"));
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
})();
