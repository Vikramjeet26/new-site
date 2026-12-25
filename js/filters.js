/* Multi-facet filter for /tours/ (Duration + Collection + Region + Pace) */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    var grid = document.getElementById("tour-catalog");
    if (!grid) return;
    var cards = Array.prototype.slice.call(grid.querySelectorAll(".card"));
    var fDur = document.getElementById("tf-duration");
    var fCol = document.getElementById("tf-collection");
    var fReg = document.getElementById("tf-region");
    var fPace = document.getElementById("tf-pace");
    var fReset = document.getElementById("tf-reset");
    var fCount = document.getElementById("tf-count");
    var lang = (document.documentElement.lang || "en").indexOf("ru") === 0 ? "ru" : "en";

    function apply() {
      var dv = fDur ? fDur.value : "";
      var cv = fCol ? fCol.value : "";
      var rv = fReg ? fReg.value : "";
      var pv = fPace ? fPace.value : "";
      var shown = 0;

      cards.forEach(function (c) {
        var d = Number(c.dataset.days || 0);
        var okDur = true;
        if (dv) {
          var range = dv.split("-");
          okDur = d >= Number(range[0]) && d <= Number(range[1]);
        }
        var okCol = !cv || (c.dataset.collections || "").split(",").indexOf(cv) !== -1;
        var okReg = !rv || (c.dataset.regions || "").split(",").indexOf(rv) !== -1;
        var okPace = !pv || c.dataset.pace === pv;
        var show = okDur && okCol && okReg && okPace;
        c.hidden = !show;
        if (show) shown++;
      });

      if (fCount) {
        fCount.textContent = lang === "ru"
          ? ("Показано: " + shown + " из " + cards.length)
          : ("Showing " + shown + " of " + cards.length);
      }

      window.dataLayer = window.dataLayer || [];
      window.dataLayer.push({
        event: "filter_tours",
        filter_duration: dv || "all",
        filter_collection: cv || "all",
        filter_region: rv || "all",
        filter_pace: pv || "all",
        results_count: shown,
        site_lang: lang
      });
    }

    [fDur, fCol, fReg, fPace].forEach(function (sel) {
      if (sel) sel.addEventListener("change", apply);
    });
    if (fReset) {
      fReset.addEventListener("click", function () {
        if (fDur) fDur.value = "";
        if (fCol) fCol.value = "";
        if (fReg) fReg.value = "";
        if (fPace) fPace.value = "";
        apply();
      });
    }
    apply();
  });
})();
