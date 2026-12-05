/* ExposureEcho — dashboard helpers: stat counters + table search */
(function () {
  "use strict";

  function animateNumber(element) {
    var target = parseFloat(element.dataset.count || element.textContent || "0");
    if (!isFinite(target) || target < 0) return;
    var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      element.textContent = String(target);
      return;
    }
    var start = null;
    var duration = 750;

    function step(timestamp) {
      if (!start) start = timestamp;
      var progress = Math.min((timestamp - start) / duration, 1);
      var eased = 1 - Math.pow(1 - progress, 3);
      element.textContent = String(Math.round(target * eased));
      if (progress < 1) window.requestAnimationFrame(step);
    }
    window.requestAnimationFrame(step);
  }

  function setupTableSearch() {
    var input = document.getElementById("table-search");
    var table = document.getElementById("report-table");
    if (!input || !table) return;
    var body = table.tBodies[0];
    if (!body) return;
    var rows = Array.prototype.slice.call(body.rows);
    var empty = document.getElementById("table-empty");

    input.addEventListener("input", function () {
      var query = input.value.trim().toLowerCase();
      var visible = 0;
      rows.forEach(function (row) {
        var matches = !query || row.textContent.toLowerCase().indexOf(query) !== -1;
        row.style.display = matches ? "" : "none";
        if (matches) visible += 1;
      });
      if (empty) empty.hidden = visible !== 0;
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-count]").forEach(animateNumber);
    setupTableSearch();
  });
})();
