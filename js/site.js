/* ============================================================================
   India Private Guide — Unified Frontend Script (v37)
   - Single mobile menu handler (#hd.open, WAI-ARIA aria-expanded)
   - Single safe image fallback ph()
   - Client-side USD / RUB / INR currency switcher (EN default: USD; RU default: RUB+USD)
   - Preserves GTM-NK6GJXPM dataLayer events
   ============================================================================ */
(function () {
  "use strict";

  window.dataLayer = window.dataLayer || [];
  var lang = (document.documentElement.lang || "en").indexOf("ru") === 0 ? "ru" : "en";

  /* 1. Safe image fallback (single canonical definition) */
  window.ph = function (img) {
    if (!img) return;
    var p = img.parentElement;
    if (p && p.classList.contains("mon") && (img.getAttribute("src") || "").indexOf("monuments/") !== -1 && /_0[2-9]\./i.test(img.getAttribute("src") || "")) {
      var g = p.parentElement;
      p.remove();
      if (g && !g.children.length) {
        var h = g.previousElementSibling;
        if (h && h.tagName === "H2") h.remove();
        g.remove();
      }
      return;
    }
    var slot = document.createElement("div");
    slot.className = "slot";
    slot.setAttribute("role", "img");
    slot.setAttribute("aria-label", img.alt || "India Private Guide");
    var b = document.createElement("b");
    b.textContent = img.dataset.f || "";
    var i = document.createElement("i");
    i.textContent = img.dataset.r || "";
    slot.appendChild(b);
    slot.appendChild(i);
    img.replaceWith(slot);
  };

  /* 2. Mobile menu toggle (#hd.open matches CSS rule .hd.open nav) */
  function initMenu() {
    var hd = document.getElementById("hd");
    var bg = document.getElementById("bg");
    var nav = document.getElementById("nav");
    if (!hd || !bg || !nav) return;

    function setOpen(open) {
      hd.classList.toggle("open", open);
      bg.setAttribute("aria-expanded", open ? "true" : "false");
    }

    bg.addEventListener("click", function (e) {
      e.stopPropagation();
      setOpen(!hd.classList.contains("open"));
    });

    nav.addEventListener("click", function (e) {
      if (e.target.closest("a")) setOpen(false);
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && hd.classList.contains("open")) {
        setOpen(false);
        bg.focus();
      }
    });

    document.addEventListener("click", function (e) {
      if (hd.classList.contains("open") && !hd.contains(e.target)) {
        setOpen(false);
      }
    });

    window.addEventListener("scroll", function () {
      hd.classList.toggle("sc", window.scrollY > 30);
    }, { passive: true });
  }

  /* 3. Scroll reveal */
  function initReveal() {
    var rm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (rm || !("IntersectionObserver" in window)) return;
    var els = document.querySelectorAll(".sec .card,.sec .tile,.val,.steps>div,.mon,.fq");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });
    els.forEach(function (el) {
      el.classList.add("rv");
      io.observe(el);
    });
  }

  /* 4. Lightbox (safe DOM creation, no innerHTML injection) */
  function initLightbox() {
    document.addEventListener("click", function (e) {
      var img = e.target.closest(".lb .mon img");
      if (!img) return;
      e.preventDefault();
      var overlay = document.createElement("div");
      overlay.className = "lbx";
      var full = document.createElement("img");
      full.src = img.currentSrc || img.src;
      full.alt = img.alt || "";
      overlay.appendChild(full);
      overlay.addEventListener("click", function () { overlay.remove(); });
      document.body.appendChild(overlay);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        var o = document.querySelector(".lbx");
        if (o) o.remove();
      }
    });
  }

  /* 5. Expand / Collapse itinerary days */
  function initExpandDays() {
    var ea = document.getElementById("ea");
    if (!ea) return;
    ea.addEventListener("click", function () {
      var days = document.querySelectorAll(".dday");
      var open = ea.dataset.o !== "1";
      days.forEach(function (d) { d.open = open; });
      ea.dataset.o = open ? "1" : "0";
      ea.textContent = open ? ea.dataset.c : ea.dataset.e;
    });
  }

  /* 6. Currency Switcher (USD / RUB / INR)
     Default: EN -> USD, RU -> RUB (with USD secondary).
     Reads exchange rates from <html data-rub-rate data-inr-rate>. */
  function initCurrency() {
    var rootEl = document.documentElement;
    var rubRate = Number(rootEl.dataset.rubRate || 83);
    var inrRate = Number(rootEl.dataset.inrRate || 92.39);
    var storageKey = "ipg_currency_" + lang;
    var defaultCur = lang === "ru" ? "RUB" : "USD";
    var current = defaultCur;

    try {
      var saved = localStorage.getItem(storageKey);
      if (saved === "USD" || saved === "RUB" || saved === "INR") {
        current = saved;
      }
    } catch (_) {}

    function fmtUsd(n) {
      return "$" + Math.round(n).toLocaleString("en-US");
    }
    function fmtRub(usd) {
      var r = Math.round((usd * rubRate) / 100) * 100;
      return "~" + r.toLocaleString("ru-RU").replace(/,/g, "\u00a0") + "\u00a0₽";
    }
    function fmtInr(usd) {
      var v = Math.round((usd * inrRate) / 100) * 100;
      return "~₹" + v.toLocaleString("en-IN");
    }

    function renderAmount(usd, cur, showSecondaryOnRu) {
      if (cur === "RUB") {
        return showSecondaryOnRu ? (fmtRub(usd) + " (" + fmtUsd(usd) + ")") : fmtRub(usd);
      }
      if (cur === "INR") {
        return fmtInr(usd) + (showSecondaryOnRu ? " (" + fmtUsd(usd) + ")" : "");
      }
      return fmtUsd(usd);
    }

    function apply(cur) {
      current = cur;
      document.querySelectorAll("[data-cur]").forEach(function (btn) {
        var on = btn.dataset.cur === cur;
        btn.classList.toggle("on", on);
        btn.setAttribute("aria-pressed", on ? "true" : "false");
      });

      document.querySelectorAll("[data-usd]").forEach(function (el) {
        var usd = Number(el.dataset.usd);
        if (!usd && usd !== 0) return;
        var mode = el.dataset.fmt || "inline"; // inline | dual | range
        if (mode === "range" && el.dataset.usdMax) {
          var mx = Number(el.dataset.usdMax);
          if (cur === "RUB") {
            el.textContent = fmtRub(usd) + "–" + fmtRub(mx).replace("~", "");
          } else if (cur === "INR") {
            el.textContent = fmtInr(usd) + "–" + fmtInr(mx).replace("~₹", "₹");
          } else {
            el.textContent = fmtUsd(usd) + "–" + fmtUsd(mx);
          }
          return;
        }
        var dual = mode === "dual" || (lang === "ru" && el.dataset.noDual !== "1" && cur === "RUB");
        el.textContent = renderAmount(usd, cur, dual);
      });
    }

    document.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-cur]");
      if (!btn) return;
      var cur = btn.dataset.cur;
      if (cur !== "USD" && cur !== "RUB" && cur !== "INR") return;
      try { localStorage.setItem(storageKey, cur); } catch (_) {}
      apply(cur);
      window.dataLayer.push({ event: "currency_change", currency: cur, site_lang: lang });
    });

    window.ipgApplyCurrency = function () { apply(current); };
    apply(current);
  }

  /* 7. Preserved GTM dataLayer tracking */
  function initTracking() {
    function ctx(el) {
      var c = el.closest("[data-departure-id],[data-tour-code]");
      return {
        site_lang: lang,
        tour_format: el.dataset.tourFormat || (c && c.dataset.tourFormat) || (window.location.pathname.indexOf("/departures/") !== -1 ? "group_departure" : "private"),
        departure_id: el.dataset.departureId || (c && c.dataset.departureId) || "",
        tour_code: el.dataset.tourCode || (c && c.dataset.tourCode) || "",
        price_usd: el.dataset.priceUsd || (c && c.dataset.priceUsd) || ""
      };
    }

    document.addEventListener("click", function (e) {
      var a = e.target && e.target.closest ? e.target.closest("a[href],button[data-cta]") : null;
      if (!a) return;
      var h = a.getAttribute("href") || "";
      var m = ctx(a);
      if (a.dataset.cta === "reserve") {
        window.dataLayer.push(Object.assign({ event: "select_reserve_seat", cta_location: a.dataset.loc || "body", link_url: h }, m));
      }
      if (h.indexOf("wa.me") !== -1) {
        window.dataLayer.push(Object.assign({ event: "whatsapp_click", channel: "whatsapp", link_url: h, page_path: window.location.pathname }, m));
      } else if (h.indexOf("t.me/") !== -1) {
        window.dataLayer.push(Object.assign({ event: "telegram_click", channel: "telegram", link_url: h, page_path: window.location.pathname }, m));
      } else if (h.indexOf("tripadvisor.") !== -1) {
        window.dataLayer.push(Object.assign({ event: "tripadvisor_click", link_url: h, page_path: window.location.pathname }, m));
      }
    });

    if (window.location.pathname.indexOf("/thanks") !== -1) {
      window.dataLayer.push({ event: "lead_confirmed", site_lang: lang, page_path: window.location.pathname });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    initMenu();
    initReveal();
    initLightbox();
    initExpandDays();
    initCurrency();
    initTracking();
  });
})();
