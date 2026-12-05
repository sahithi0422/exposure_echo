/* ExposureEcho — small shared interactions */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    // Mobile navigation
    var toggle = document.getElementById("nav-toggle");
    var nav = document.getElementById("primary-nav");
    if (toggle && nav) {
      toggle.addEventListener("click", function () {
        var open = nav.classList.toggle("is-open");
        toggle.classList.toggle("is-open", open);
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
      });

      nav.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
          nav.classList.remove("is-open");
          toggle.classList.remove("is-open");
          toggle.setAttribute("aria-expanded", "false");
        });
      });
    }

    // Flash messages: manual dismiss + auto dismiss
    document.querySelectorAll(".flash").forEach(function (flash) {
      var close = flash.querySelector(".flash-close");
      function dismiss() {
        flash.classList.add("flash-leaving");
        window.setTimeout(function () {
          if (flash.parentNode) flash.parentNode.removeChild(flash);
        }, 220);
      }
      if (close) close.addEventListener("click", dismiss);
      window.setTimeout(dismiss, 7000);
    });

    // Mark the current in-page section in the nav (light touch)
    var hash = window.location.hash;
    if (hash) {
      document.querySelectorAll('.nav-links a[href="' + hash + '"]').forEach(function (link) {
        link.classList.add("active");
      });
    }
  });
})();
