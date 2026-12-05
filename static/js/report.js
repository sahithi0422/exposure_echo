/* ExposureEcho — report form: map location picker + geolocation */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var description = document.getElementById("description");
    var charCount = document.getElementById("char-count");
    if (description && charCount) {
      function updateCount() {
        charCount.textContent = String(description.value.length);
      }
      description.addEventListener("input", updateCount);
      updateCount();
    }

    var mapElement = document.getElementById("location-map");
    var latInput = document.getElementById("latitude");
    var lngInput = document.getElementById("longitude");
    var status = document.getElementById("location-status");
    var displayLat = document.getElementById("display-lat");
    var displayLng = document.getElementById("display-lng");
    var locateButton = document.getElementById("use-location");
    var marker = null;
    var map = null;

    function setStatus(message) {
      if (status) status.textContent = message;
    }

    function setDisplay(lat, lng) {
      if (displayLat) displayLat.textContent = Number(lat).toFixed(6);
      if (displayLng) displayLng.textContent = Number(lng).toFixed(6);
    }

    function isValid(lat, lng) {
      return isFinite(lat) && isFinite(lng) && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180;
    }

    function placeMarker(lat, lng, message) {
      if (!map || typeof L === "undefined") return;
      if (marker) {
        marker.setLatLng([lat, lng]);
      } else {
        marker = L.marker([lat, lng], { draggable: true }).addTo(map);
        marker.on("dragend", function () {
          var position = marker.getLatLng();
          writeInputs(position.lat, position.lng);
          setStatus("Location moved. Coordinates updated.");
        });
      }
      latInput.value = lat.toFixed(6);
      lngInput.value = lng.toFixed(6);
      setDisplay(lat, lng);
      if (message) setStatus(message);
    }

    function writeInputs(lat, lng) {
      if (latInput) latInput.value = Number(lat).toFixed(6);
      if (lngInput) lngInput.value = Number(lng).toFixed(6);
      setDisplay(lat, lng);
    }

    if (!mapElement) return;

    if (typeof L === "undefined") {
      mapElement.innerHTML =
        '<div class="map-fallback">The map could not load. You can still enter latitude and longitude manually.</div>';
      setStatus("Map unavailable — manual coordinates still work.");
      return;
    }

    var initialLat = parseFloat(mapElement.dataset.lat);
    var initialLng = parseFloat(mapElement.dataset.lng);
    var hasInitial = isValid(initialLat, initialLng);

    map = L.map(mapElement, { scrollWheelZoom: true }).setView(
      hasInitial ? [initialLat, initialLng] : [20.5937, 78.9629],
      hasInitial ? 15 : 5
    );

    var tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors"
    });
    tiles.on("tileerror", function () {
      setStatus("Map tiles could not load. Manual coordinates still work — check your internet connection.");
    });
    tiles.addTo(map);

    if (hasInitial) {
      placeMarker(initialLat, initialLng, "Existing location loaded. Drag the pin or click the map to change it.");
      map.setView([initialLat, initialLng], 15);
    } else if (latInput && lngInput && latInput.value && lngInput.value) {
      var typedLat = parseFloat(latInput.value);
      var typedLng = parseFloat(lngInput.value);
      if (isValid(typedLat, typedLng)) {
        placeMarker(typedLat, typedLng, "Location loaded from the form.");
        map.setView([typedLat, typedLng], 15);
      }
    }

    map.on("click", function (event) {
      placeMarker(event.latlng.lat, event.latlng.lng, "Location selected. You can drag the pin to fine-tune it.");
    });

    function syncFromInputs() {
      if (!latInput || !lngInput) return;
      var lat = parseFloat(latInput.value);
      var lng = parseFloat(lngInput.value);
      if (isValid(lat, lng)) {
        if (marker) {
          marker.setLatLng([lat, lng]);
        } else {
          marker = L.marker([lat, lng], { draggable: true }).addTo(map);
          marker.on("dragend", function () {
            var position = marker.getLatLng();
            writeInputs(position.lat, position.lng);
          });
        }
        setDisplay(lat, lng);
        map.setView([lat, lng], Math.max(map.getZoom(), 13));
      }
    }

    if (latInput) latInput.addEventListener("change", syncFromInputs);
    if (lngInput) lngInput.addEventListener("change", syncFromInputs);

    if (locateButton) {
      locateButton.addEventListener("click", function () {
        if (!navigator.geolocation) {
          setStatus("Your browser does not support geolocation. Please pick a point on the map instead.");
          return;
        }
        locateButton.disabled = true;
        locateButton.textContent = "Locating…";
        setStatus("Requesting your location…");

        navigator.geolocation.getCurrentPosition(
          function (position) {
            var lat = position.coords.latitude;
            var lng = position.coords.longitude;
            placeMarker(lat, lng, "Using your current location (accuracy about " +
              Math.round(position.coords.accuracy) + " m). Drag the pin to adjust.");
            map.setView([lat, lng], 16);
            locateButton.disabled = false;
            locateButton.textContent = "Use my location";
          },
          function (error) {
            var message = "Location permission was denied or unavailable. Click the map or enter coordinates manually.";
            if (error && error.code === 2) message = "Your location could not be determined. Click the map or enter coordinates manually.";
            if (error && error.code === 3) message = "Location request timed out. Click the map or enter coordinates manually.";
            setStatus(message);
            locateButton.disabled = false;
            locateButton.textContent = "Use my location";
          },
          { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 }
        );
      });
    }

    window.setTimeout(function () { map.invalidateSize(); }, 250);
  });
})();
