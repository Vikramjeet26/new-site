/* ============================================================================
   India Private Guide — v36 Frontend Controller
   - Fixes mobile disclosure menu (#bg / .burger / #nav / .nav-links)
   - Preserves EVERY GTM-NK6GJXPM dataLayer event name verbatim:
       view_departure, select_reserve_seat, filter_departures,
       generate_lead, telegram_click, whatsapp_click, tripadvisor_click
   - Zero changes required in GTM, GA4, Yandex Metrica, VK Ads, or Meta Ads.
   ============================================================================ */
(function () {
  "use strict";

  window.dataLayer = window.dataLayer || [];

  function pushEvent(eventName, payload) {
    var entry = Object.assign({ event: eventName }, payload || {});
    window.dataLayer.push(entry);
  }

  /* ------------------------------------------------------------------------
     1. W3C WAI-ARIA DISCLOSURE MOBILE NAVIGATION (#bg -> #nav)
     ------------------------------------------------------------------------ */
  function initMobileMenu() {
    var btn = document.getElementById("bg") || document.querySelector(".burger");
    var nav = document.getElementById("nav") || document.querySelector(".nav-links");
    var backdrop = document.getElementById("nav-backdrop");

    if (!btn || !nav) return;

    function isMobileViewport() {
      return window.innerWidth <= 960;
    }

    function syncHiddenState() {
      if (isMobileViewport()) {
        var open = nav.classList.contains("open");
        nav.setAttribute("aria-hidden", open ? "false" : "true");
        if (backdrop) backdrop.hidden = !open;
        if (!open) {
          nav.setAttribute("inert", "");
        } else {
          nav.removeAttribute("inert");
        }
      } else {
        nav.classList.remove("open");
        nav.removeAttribute("aria-hidden");
        nav.removeAttribute("inert");
        btn.setAttribute("aria-expanded", "false");
        document.body.classList.remove("nav-open");
        if (backdrop) backdrop.hidden = true;
      }
    }

    function setOpen(shouldOpen, restoreFocus) {
      btn.setAttribute("aria-expanded", shouldOpen ? "true" : "false");
      nav.classList.toggle("open", shouldOpen);
      document.body.classList.toggle("nav-open", shouldOpen && isMobileViewport());
      syncHiddenState();
      if (shouldOpen && isMobileViewport()) {
        var firstLink = nav.querySelector("a");
        if (firstLink) firstLink.focus({ preventScroll: true });
      } else if (restoreFocus) {
        btn.focus({ preventScroll: true });
      }
    }

    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      var currentlyOpen = btn.getAttribute("aria-expanded") === "true";
      setOpen(!currentlyOpen, false);
    });

    if (backdrop) {
      backdrop.addEventListener("click", function () {
        setOpen(false, true);
      });
    }

    nav.addEventListener("click", function (e) {
      var link = e.target.closest("a");
      if (link && isMobileViewport()) {
        setOpen(false, false);
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && btn.getAttribute("aria-expanded") === "true") {
        setOpen(false, true);
      }
    });

    document.addEventListener("click", function (e) {
      if (!isMobileViewport()) return;
      if (btn.getAttribute("aria-expanded") !== "true") return;
      if (!nav.contains(e.target) && !btn.contains(e.target)) {
        setOpen(false, false);
      }
    });

    window.addEventListener("resize", syncHiddenState, { passive: true });
    syncHiddenState();
  }

  /* ------------------------------------------------------------------------
     2. DELEGATED GTM TRACKING (Preserves existing GTM-NK6GJXPM triggers)
     ------------------------------------------------------------------------ */
  function initTracking() {
    document.addEventListener("click", function (e) {
      var el = e.target.closest("[data-track]");
      if (el) {
        var evt = el.getAttribute("data-track");
        var payload = {};
        var depId = el.getAttribute("data-dep-id");
        var tourCode = el.getAttribute("data-tour-code");
        var label = el.getAttribute("data-label");
        var price = el.getAttribute("data-price");
        if (depId) payload.departure_id = depId;
        if (tourCode) payload.tour_code = tourCode;
        if (label) payload.event_label = label;
        if (price) payload.value = Number(price);
        payload.currency = "USD";
        if (evt === "view_departure" && depId) {
          try { sessionStorage.setItem("ipg_vd_" + depId, "1"); } catch (_) {}
        }
        pushEvent(evt, payload);
        return;
      }

      var link = e.target.closest("a[href]");
      if (!link) return;
      var href = link.getAttribute("href") || "";
      if (href.indexOf("wa.me/") !== -1 || href.indexOf("api.whatsapp.com") !== -1) {
        pushEvent("whatsapp_click", { link_url: href });
      } else if (href.indexOf("t.me/") !== -1) {
        pushEvent("telegram_click", { link_url: href });
      } else if (href.toLowerCase().indexOf("tripadvisor.") !== -1) {
        pushEvent("tripadvisor_click", { link_url: href });
      }
    });
  }

  /* ------------------------------------------------------------------------
     3. FILTER BARS (2027 Group Departures & 23 Private Tours)
     ------------------------------------------------------------------------ */
  function initFilterGroups() {
    var groups = document.querySelectorAll("[data-filter-group]");
    groups.forEach(function (bar) {
      var groupName = bar.getAttribute("data-filter-group");
      var targetSel = bar.getAttribute("data-filter-target");
      var grid = targetSel ? document.querySelector(targetSel) : null;
      if (!grid) return;
      var cards = grid.querySelectorAll("[data-filter-tags]");
      var buttons = bar.querySelectorAll(".filter-btn");
      var countEl = document.querySelector("[data-filter-count='" + groupName + "']");

      buttons.forEach(function (button) {
        button.addEventListener("click", function () {
          var val = button.getAttribute("data-filter") || "all";
          buttons.forEach(function (b) {
            var active = b === button;
            b.classList.toggle("active", active);
            b.setAttribute("aria-pressed", active ? "true" : "false");
          });
          var visible = 0;
          cards.forEach(function (card) {
            var tags = (card.getAttribute("data-filter-tags") || "").split(/\s+/);
            var show = val === "all" || tags.indexOf(val) !== -1;
            card.hidden = !show;
            if (show) visible++;
          });
          if (countEl) {
            countEl.textContent = String(visible);
          }
          if (groupName === "departures") {
            pushEvent("filter_departures", { filter_value: val, results_count: visible });
          } else {
            pushEvent("filter_tours", { filter_value: val, results_count: visible });
          }
        });
      });
    });
  }

  /* ------------------------------------------------------------------------
     4. /PLAN/ QUERY-STRING PREFILL + WEB3FORMS SUBMISSION
     ------------------------------------------------------------------------ */
  function initPlanForm() {
    var form = document.getElementById("ipg-plan-form");
    if (!form) return;

    var params = new URLSearchParams(window.location.search);
    var dep = params.get("dep");
    var tour = params.get("tour");
    var select = form.querySelector("#journey");
    if (select && (dep || tour)) {
      var target = dep || tour;
      for (var i = 0; i < select.options.length; i++) {
        if (select.options[i].value === target) {
          select.selectedIndex = i;
          break;
        }
      }
    }

    var statusEl = document.getElementById("plan-status");
    var submitBtn = form.querySelector("button[type='submit']");

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var honey = form.querySelector("input[name='botcheck']");
      if (honey && honey.checked) return;

      var lang = document.documentElement.lang === "ru" ? "ru" : "en";
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.dataset.origText = submitBtn.textContent;
        submitBtn.textContent = lang === "ru" ? "Отправка..." : "Sending...";
      }
      if (statusEl) {
        statusEl.hidden = true;
        statusEl.className = "form-status";
      }

      var formData = new FormData(form);
      fetch(form.getAttribute("action"), {
        method: "POST",
        headers: { Accept: "application/json" },
        body: formData
      })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          if (data && data.success) {
            pushEvent("generate_lead", {
              form_id: "ipg-plan-form",
              journey_code: formData.get("journey") || "",
              language: lang
            });
            if (statusEl) {
              statusEl.textContent =
                lang === "ru"
                  ? "Запрос отправлен! Викрамджит лично ответит с программой и прозрачным расчётом в течение 24 часов."
                  : "Request received! Vikramjeet will reply personally with a day-by-day plan and transparent quote within 24 hours.";
              statusEl.classList.add("ok");
              statusEl.hidden = false;
            }
            form.reset();
          } else {
            throw new Error((data && data.message) || "Submission failed");
          }
        })
        .catch(function () {
          if (statusEl) {
            statusEl.textContent =
              lang === "ru"
                ? "Не удалось отправить форму. Напишите напрямую в Telegram (@indiaprivateguide) или на info@indiaprivateguide.com."
                : "Could not submit right now. Please message directly on WhatsApp (+91 97113 49497) or email info@indiaprivateguide.com.";
            statusEl.classList.add("err");
            statusEl.hidden = false;
          }
        })
        .finally(function () {
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = submitBtn.dataset.origText || submitBtn.textContent;
          }
        });
    });
  }

  /* ------------------------------------------------------------------------
     5. DETAIL PAGE AUTO view_departure EVENT (only on departure detail pages)
     ------------------------------------------------------------------------ */
  function initDetailViewEvent() {
    var marker = document.querySelector("[data-page-departure-id]");
    if (!marker) return;
    var depId = marker.getAttribute("data-page-departure-id");
    try {
      if (sessionStorage.getItem("ipg_vd_" + depId) === "1") {
        sessionStorage.removeItem("ipg_vd_" + depId);
        return;
      }
    } catch (_) {}
    pushEvent("view_departure", {
      departure_id: depId,
      value: Number(marker.getAttribute("data-page-price") || 0),
      currency: "USD"
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initMobileMenu();
    initTracking();
    initFilterGroups();
    initPlanForm();
    initDetailViewEvent();
  });
})();
