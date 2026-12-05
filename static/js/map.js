/* ExposureEcho — Leaflet map + privacy-aware public report APIs */
(function () {
  "use strict";

  var COLORS = {
    "Air Pollution": "#b45309",
    "Water Pollution": "#2563a6",
    "Noise Pollution": "#7c3a9e",
    "Dust Pollution": "#8a6d3b",
    "Waste Dumping": "#4d7c0f",
    "Other": "#5f6f64"
  };

  function colorFor(category) {
    return COLORS[category] || COLORS.Other;
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function prettyDate(value) {
    if (!value) return "Date unavailable";
    return String(value).replace("T", " ").replace("Z", " UTC");
  }

  function statusClass(status) {
    return "status-" + String(status || "").toLowerCase().replace(/\s+/g, "-");
  }

  function setText(id, value) {
    var element = document.getElementById(id);
    if (element) element.textContent = String(value);
  }

  function showTileError() {
    var errorBox = document.getElementById("map-tile-error");
    if (errorBox) errorBox.hidden = false;
  }

  function renderList(reports, filter) {
    var list = document.getElementById("map-report-list");
    if (!list) return;
    list.innerHTML = "";

    var visible = reports.filter(function (report) {
      return filter === "all" || report.category === filter;
    });

    if (!reports.length) {
      list.innerHTML =
        '<div class="empty-state empty-compact"><div class="empty-mark">EE</div>' +
        "<h3>No public reports yet</h3><p>Reports will appear here after citizens submit observations.</p></div>";
      setText("map-report-count", 0);
      return;
    }

    if (!visible.length) {
      list.innerHTML = '<div class="empty-state empty-compact"><p>No reports match this category filter.</p></div>';
      setText("map-report-count", 0);
      return;
    }

    visible.forEach(function (report) {
      var item = document.createElement("button");
      item.type = "button";
      item.className = "map-list-item";
      item.dataset.category = report.category;
      item.dataset.reportId = String(report.report_id);
      item.innerHTML =
        '<span class="list-dot" style="background:' + colorFor(report.category) + '"></span>' +
        '<span class="list-body">' +
          '<span class="list-top"><strong>' + escapeHtml(report.category) + "</strong>" +
          '<span class="list-date">' + escapeHtml(prettyDate(report.created_at)) + "</span></span>" +
          '<span class="list-text">' + escapeHtml(report.description) + "</span>" +
          '<span class="list-meta">' +
            '<span class="badge ' + statusClass(report.status) + '">' + escapeHtml(report.status) + "</span>" +
            (report.is_demo ? '<span class="badge badge-demo">Synthetic demo</span>' : "") +
            '<span class="mono">' + Number(report.latitude).toFixed(3) + ", " + Number(report.longitude).toFixed(3) + "</span>" +
          "</span>" +
        "</span>";
      if (window.ExposureEchoMap) {
        item.addEventListener("click", function () {
          var marker = window.ExposureEchoMap.markers[report.report_id];
          if (marker && window.ExposureEchoMap.map) {
            window.ExposureEchoMap.map.setView(marker.getLatLng(), 15);
            marker.openPopup();
          }
        });
      }
      list.appendChild(item);
    });

    setText("map-report-count", visible.length);
  }

  document.addEventListener("DOMContentLoaded", function () {
    var mapElement = document.getElementById("map");
    var filterSelect = document.getElementById("category-filter");
    var state = {
      map: null,
      markers: {},
      markerLayers: [],
      reports: [],
      filter: filterSelect ? filterSelect.value : "all"
    };

    // If Leaflet failed to load, keep the list usable and explain the issue.
    if (mapElement && typeof L === "undefined") {
      mapElement.innerHTML =
        '<div class="map-fallback"><strong>The interactive map could not load.</strong>' +
        "<span>Check your internet connection and refresh. The report list is still available.</span></div>";
    }

    if (mapElement && typeof L === "undefined") showTileError();

    if (mapElement && typeof L !== "undefined") {
      state.map = L.map(mapElement, { scrollWheelZoom: true }).setView([20.5937, 78.9629], 5);
      var tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors"
      });
      var tileErrors = 0;
      tiles.on("tileerror", function () {
        tileErrors += 1;
        if (tileErrors >= 3) showTileError();
      });
      tiles.addTo(state.map);

      state.reportLayer = L.layerGroup().addTo(state.map);
      state.hotspotLayer = L.layerGroup().addTo(state.map);
      L.control.layers(null, {
        "Community reports": state.reportLayer,
        "Potential hotspots": state.hotspotLayer
      }, { collapsed: true }).addTo(state.map);
    }

    function fetchJson(url) {
      return fetch(url, { headers: { Accept: "application/json" } }).then(function (response) {
        if (!response.ok) throw new Error("Request failed: " + response.status);
        return response.json();
      });
    }

    function addReportMarkers() {
      if (!state.map) return;
      state.markerLayers.forEach(function (marker) { state.reportLayer.removeLayer(marker); });
      state.markerLayers = [];
      state.markers = {};

      state.reports.forEach(function (report) {
        var marker = L.circleMarker([report.latitude, report.longitude], {
          radius: 7,
          color: "#ffffff",
          weight: 2,
          fillColor: colorFor(report.category),
          fillOpacity: 0.95
        });

        marker.bindPopup(
          '<div class="map-popup">' +
            '<span class="popup-category" style="color:' + colorFor(report.category) + '">' + escapeHtml(report.category) + "</span>" +
            '<p class="popup-description">' + escapeHtml(report.description) + "</p>" +
            '<div class="popup-meta"><span>' + escapeHtml(prettyDate(report.created_at)) + "</span>" +
            '<span class="badge ' + statusClass(report.status) + '">' + escapeHtml(report.status) + "</span></div>" +
            (report.is_demo ? '<p class="popup-demo">Synthetic demonstration data</p>' : "") +
            '<p class="popup-note">Approximate public location · community observation</p>' +
          "</div>"
        );

        state.reportLayer.addLayer(marker);
        state.markerLayers.push(marker);
        state.markers[report.report_id] = marker;
      });

      applyFilter();
    }

    function addHotspotCircles(hotspots) {
      if (!state.map) return;
      state.hotspotLayer.clearLayers();

      hotspots.forEach(function (spot) {
        var circle = L.circle([spot.center_lat, spot.center_lng], {
          radius: spot.radius_m,
          color: "#b45309",
          weight: 2,
          dashArray: "6 8",
          fillColor: "#e0a33c",
          fillOpacity: 0.16
        });
        circle.bindPopup(
          '<div class="map-popup hotspot-popup">' +
            '<span class="popup-hotspot-tag">Potential hotspot</span>' +
            '<p class="popup-description">' + escapeHtml(spot.label) + "</p>" +
            '<div class="popup-stats">' +
              "<span><strong>" + Number(spot.report_count) + "</strong> reports</span>" +
              "<span><strong>" + Number(spot.contributor_count) + "</strong> contributors</span>" +
            "</div>" +
            '<p class="popup-meta">' + escapeHtml((spot.categories || []).join(", ")) + "</p>" +
            '<p class="popup-note">Community-submitted observations only. Not a verified pollution measurement.</p>' +
          "</div>"
        );
        state.hotspotLayer.addLayer(circle);
      });

      var summary = document.getElementById("hotspot-summary");
      if (summary) summary.hidden = hotspots.length === 0;
      setText("hotspot-count", hotspots.length);
      var plural = document.getElementById("hotspot-plural");
      if (plural) plural.textContent = hotspots.length === 1 ? "" : "s";
    }

    function applyFilter() {
      var filter = state.filter;
      state.markerLayers.forEach(function (marker) {
        var report = state.reports.find(function (item) { return state.markers[item.report_id] === marker; });
        var match = filter === "all" || (report && report.category === filter);
        if (!match) {
          state.reportLayer.removeLayer(marker);
        } else if (!state.reportLayer.hasLayer(marker)) {
          state.reportLayer.addLayer(marker);
        }
      });
      renderList(state.reports, filter);
    }

    function fitToData(hotspots) {
      if (!state.map) return;
      var bounds = L.latLngBounds([]);
      state.reports.forEach(function (report) {
        bounds.extend([report.latitude, report.longitude]);
      });
      hotspots.forEach(function (spot) {
        bounds.extend([spot.center_lat, spot.center_lng]);
      });
      if (bounds.isValid()) {
        state.map.fitBounds(bounds.pad(0.25), { maxZoom: 14 });
      }
    }

    if (filterSelect) {
      filterSelect.addEventListener("change", function () {
        state.filter = filterSelect.value;
        applyFilter();
      });
    }

    var reportsPromise = fetchJson("/api/reports");
    var hotspotsPromise = fetchJson("/api/hotspots");

    Promise.allSettled([reportsPromise, hotspotsPromise]).then(function (results) {
      var reportsResult = results[0];
      var hotspotsResult = results[1];

      if (reportsResult.status === "fulfilled" && reportsResult.value) {
        state.reports = reportsResult.value.reports || [];
        addReportMarkers();
      } else {
        var list = document.getElementById("map-report-list");
        if (list) {
          list.innerHTML =
            '<div class="empty-state empty-compact"><div class="empty-mark">!</div>' +
            "<h3>Reports could not be loaded</h3><p>Please refresh the page or try again shortly.</p></div>";
        }
      }

      var hotspots = [];
      if (hotspotsResult.status === "fulfilled" && hotspotsResult.value) {
        hotspots = hotspotsResult.value.hotspots || [];
        addHotspotCircles(hotspots);
      } else {
        var summary = document.getElementById("hotspot-summary");
        if (summary) summary.hidden = true;
      }

      fitToData(hotspots);

      if (state.map) {
        window.ExposureEchoMap = { map: state.map, markers: state.markers };
        // The list click handlers were created before markers existed; rebind them.
        document.querySelectorAll(".map-list-item").forEach(function (item) {
          item.addEventListener("click", function () {
            var marker = state.markers[item.dataset.reportId];
            if (marker && state.map) {
              state.map.setView(marker.getLatLng(), 15);
              marker.openPopup();
            }
          });
        });
      }
    });

    if (state.map) window.setTimeout(function () { state.map.invalidateSize(); }, 300);
  });
})();
