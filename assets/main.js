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

  /* ---- back to top ----------------------------------------------------
     The button is in the markup of every page; here it fades in once the
     reader is about a screen down, stands aside at the footer so it never
     covers the last lines, and returns to the top on a tap. */
  var toTop = document.querySelector("[data-to-top]");
  if (toTop) {
    var foot = document.querySelector(".site-foot");
    var topFrame = false;

    function paintToTop() {
      var y = window.pageYOffset || document.documentElement.scrollTop || 0;
      var atFoot = foot ? foot.getBoundingClientRect().top < window.innerHeight - 8 : false;
      toTop.classList.toggle("is-on", y > 400 && !atFoot);
    }

    function queueToTop() {
      if (topFrame) return;
      topFrame = true;
      window.requestAnimationFrame(function () {
        topFrame = false;
        paintToTop();
      });
    }

    window.addEventListener("scroll", queueToTop, { passive: true });
    window.addEventListener("resize", queueToTop, { passive: true });

    toTop.addEventListener("click", function () {
      var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
    });

    paintToTop();
  }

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
      var on = chip.getAttribute("data-filter") === filter;
      chip.classList.toggle("is-active", on);
      chip.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (note) note.hidden = shown !== 0;
  }

  if (grid) {
    // Rows are hidden with the hidden attribute; style.css makes [hidden]
    // win over .guide-row's display: grid.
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
    apply("all");
  }

  /* ---- summary cards --------------------------------------------------
     A scroll-snap carousel with a save-and-share bar. Without this script the
     cards still scroll sideways and the save link still points at the first
     card; with it, the counter, the arrows, the download and the share sheet
     follow whichever card is on screen. */
  var viewer = document.querySelector("[data-carousel]");
  if (viewer) {
    var track = viewer.querySelector("[data-track]");
    var cards = Array.prototype.slice.call(track.querySelectorAll(".card"));
    var current = viewer.querySelector("[data-count-current]");
    var prevBtn = viewer.querySelector('[data-step="-1"]');
    var nextBtn = viewer.querySelector('[data-step="1"]');
    var saveLink = viewer.querySelector("[data-save]");
    var shareBtn = viewer.querySelector("[data-share]");
    var pinLink = viewer.querySelector("[data-pin]");
    var copyBtn = viewer.querySelector("[data-copy]");
    var toast = viewer.querySelector("[data-toast]");
    var canonical = document.querySelector('link[rel="canonical"]');
    var pageUrl = canonical ? canonical.href : window.location.href;
    var pageTitle = document.title;
    var index = 0;
    var ticking = false;

    function cardImage(i) {
      return cards[i] ? cards[i].querySelector("img") : null;
    }

    function fileName(i) {
      var img = cardImage(i);
      if (!img) return "pawcare-card.jpg";
      var parts = img.getAttribute("src").split("/");
      var folder = parts[parts.length - 2] || "pawcare";
      return "pawcare-" + folder + "-card-" + (i + 1) + ".jpg";
    }

    function absolute(url) {
      try {
        return new URL(url, window.location.href).href;
      } catch (e) {
        return url;
      }
    }

    function paint() {
      index = Math.max(0, Math.min(cards.length - 1, index));
      if (current) current.textContent = String(index + 1);
      var count = viewer.querySelector(".cards-count");
      if (count) count.setAttribute("aria-label", "Card " + (index + 1) + " of " + cards.length);
      if (prevBtn) prevBtn.disabled = index === 0;
      if (nextBtn) nextBtn.disabled = index === cards.length - 1;
      var img = cardImage(index);
      if (saveLink && img) {
        // the JPEG, never the WebP: this is the file people post to Instagram and Pinterest
        saveLink.href = absolute(img.getAttribute("src"));
        saveLink.setAttribute("download", fileName(index));
      }
      if (pinLink && img) {
        pinLink.href =
          "https://pinterest.com/pin/create/button/?url=" +
          encodeURIComponent(pageUrl) +
          "&media=" +
          encodeURIComponent(absolute(img.getAttribute("src"))) +
          "&description=" +
          encodeURIComponent(pageTitle);
      }
      cards.forEach(function (card, i) {
        card.setAttribute("aria-current", i === index ? "true" : "false");
      });
    }

    function go(i) {
      i = Math.max(0, Math.min(cards.length - 1, i));
      if (!cards[i]) return;
      var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      track.scrollTo({
        left: cards[i].offsetLeft,
        behavior: reduce ? "auto" : "smooth"
      });
      index = i;
      paint();
    }

    function nearest() {
      var middle = track.scrollLeft + track.clientWidth / 2;
      var best = 0;
      var distance = Infinity;
      cards.forEach(function (card, i) {
        var centre = card.offsetLeft + card.offsetWidth / 2;
        var d = Math.abs(centre - middle);
        if (d < distance) {
          distance = d;
          best = i;
        }
      });
      return best;
    }

    track.addEventListener(
      "scroll",
      function () {
        if (ticking) return;
        ticking = true;
        window.requestAnimationFrame(function () {
          ticking = false;
          var i = nearest();
          if (i !== index) {
            index = i;
            paint();
          }
        });
      },
      { passive: true }
    );

    if (prevBtn) prevBtn.addEventListener("click", function () { go(index - 1); });
    if (nextBtn) nextBtn.addEventListener("click", function () { go(index + 1); });

    viewer.addEventListener("keydown", function (event) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) return;
      event.preventDefault();
      go(index + (event.key === "ArrowRight" ? 1 : -1));
    });

    var toastTimer;
    function say(message) {
      if (!toast) return;
      toast.textContent = message;
      toast.classList.add("is-on");
      window.clearTimeout(toastTimer);
      toastTimer = window.setTimeout(function () { toast.classList.remove("is-on"); }, 2800);
    }

    function legacyCopy(message) {
      var area = document.createElement("textarea");
      area.value = pageUrl;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.top = "-1000px";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      var copied = false;
      try { copied = document.execCommand("copy"); } catch (e) { copied = false; }
      document.body.removeChild(area);
      say(copied ? message || "Link copied." : "Copy blocked - use the address bar.");
    }

    function copyLink(message) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(pageUrl).then(
          function () { say(message || "Link copied."); },
          function () { legacyCopy(message); }
        );
      } else {
        legacyCopy(message);
      }
    }

    if (copyBtn) copyBtn.addEventListener("click", function () { copyLink(); });

    if (shareBtn) {
      shareBtn.addEventListener("click", function () {
        var img = cardImage(index);
        var payload = { title: pageTitle, text: pageTitle, url: pageUrl };

        function fallback() {
          copyLink("Sharing is not available here - the link is copied instead.");
        }

        if (!navigator.share) {
          fallback();
          return;
        }
        if (!img || !window.File || !window.fetch) {
          navigator.share(payload).catch(function (err) {
            if (!err || err.name !== "AbortError") fallback();
          });
          return;
        }

        // Share the card itself where the browser can take a file, and the link
        // where it cannot. Both end in the sheet the reader already knows.
        fetch(absolute(img.getAttribute("src")))
          .then(function (response) { return response.blob(); })
          .then(function (blob) {
            var file = new File([blob], fileName(index), { type: blob.type || "image/jpeg" });
            var withFile = { files: [file], title: pageTitle, text: pageTitle };
            if (navigator.canShare && navigator.canShare(withFile)) {
              return navigator.share(withFile);
            }
            return navigator.share(payload);
          })
          .catch(function (err) {
            if (err && err.name === "AbortError") return;
            fallback();
          });
      });
    }

    paint();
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
