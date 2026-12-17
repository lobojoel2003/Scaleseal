/* Store maps. Leaflet + an optional tile layer; without tiles, US state
   outlines from us-atlas serve as the basemap. Store names are untrusted
   text, so tooltips are built with textContent, never innerHTML. */
(function () {
  "use strict";
  if (typeof L === "undefined") return;

  var COLORS = { failing: "#dc3c3d", mixed: "#f18a59", passing: "#0aac23", unknown: "#9c9c9c" };
  var LABELS = { failing: "Failing", mixed: "Mixed record", passing: "Passing", unknown: "No pass/fail results" };
  var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  var SURFACE = dark ? "#191919" : "#ffffff";
  var US_BOUNDS = [[24.4, -125.0], [49.5, -66.9]];

  function addBasemap(map, el) {
    var tiles = el.getAttribute("data-tiles");
    if (tiles) {
      L.tileLayer(tiles, { maxZoom: 19, attribution: el.getAttribute("data-attribution") || "" }).addTo(map);
      return;
    }
    var statesUrl = el.getAttribute("data-states");
    if (!statesUrl || typeof topojson === "undefined") return;
    fetch(statesUrl)
      .then(function (r) { return r.json(); })
      .then(function (topo) {
        var states = topojson.feature(topo, topo.objects.states);
        L.geoJSON(states, {
          interactive: false,
          style: {
            color: dark ? "#474747" : "#c9c5bb",
            weight: 1,
            fillColor: dark ? "#202225" : "#fbfaf7",
            fillOpacity: 1
          }
        }).addTo(map).bringToBack();
      })
      .catch(function () { /* the markers still work without outlines */ });
  }

  function tooltipContent(p) {
    var el = document.createElement("div");
    var name = document.createElement("strong");
    name.textContent = p.name;
    el.appendChild(name);
    var place = document.createElement("span");
    place.textContent = [p.city, p.state].filter(Boolean).join(", ") + " · " + (LABELS[p.status] || LABELS.unknown);
    el.appendChild(place);
    if (p.recent_price_checks) {
      var line = document.createElement("div");
      line.textContent = "Failed " + p.recent_price_fails + " of last " + p.recent_price_checks + " price check" + (p.recent_price_checks === 1 ? "" : "s");
      el.appendChild(line);
    }
    return el;
  }

  function marker(latlng, status, radius) {
    return L.circleMarker(latlng, {
      radius: radius || 6,
      color: SURFACE,
      weight: 2,
      fillColor: COLORS[status] || COLORS.unknown,
      fillOpacity: 1
    });
  }

  function storeMap(el) {
    var lat = parseFloat(el.getAttribute("data-store-lat"));
    var lon = parseFloat(el.getAttribute("data-store-lon"));
    var hasTiles = !!el.getAttribute("data-tiles");
    var map = L.map(el, { scrollWheelZoom: false, zoomControl: true, attributionControl: hasTiles });
    addBasemap(map, el);
    map.setView([lat, lon], hasTiles ? 15 : 6);
    marker([lat, lon], el.getAttribute("data-store-status"), 9).addTo(map);
  }

  function overviewMap(el) {
    var hasTiles = !!el.getAttribute("data-tiles");
    var map = L.map(el, { preferCanvas: true, scrollWheelZoom: false, attributionControl: hasTiles, minZoom: 3 });
    map.fitBounds(US_BOUNDS);
    addBasemap(map, el);
    var layer = L.layerGroup().addTo(map);
    var base = el.getAttribute("data-geojson");
    var first = true;

    function load(status) {
      el.classList.add("loading");
      var url = base + (status ? "?status=" + encodeURIComponent(status) : "");
      fetch(url, { headers: { Accept: "application/geo+json, application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          layer.clearLayers();
          var bounds = [];
          data.features.forEach(function (f) {
            var c = f.geometry.coordinates;
            var p = f.properties;
            var m = marker([c[1], c[0]], p.status);
            m.bindTooltip(tooltipContent(p), { className: "store-tip", direction: "top", offset: [0, -6] });
            m.on("click", function () { window.location.href = "/stores/" + encodeURIComponent(p.id); });
            m.addTo(layer);
            bounds.push([c[1], c[0]]);
          });
          if (first && bounds.length) {
            map.fitBounds(bounds, { padding: [30, 30], maxZoom: 9 });
            first = false;
          }
        })
        .catch(function () { /* keep the previous render */ })
        .finally(function () { el.classList.remove("loading"); });
    }

    document.querySelectorAll(".chips [data-status]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.querySelectorAll(".chips [data-status]").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        load(btn.getAttribute("data-status"));
      });
    });
    load("");
  }

  document.querySelectorAll("[data-map]").forEach(function (el) {
    if (el.hasAttribute("data-store-lat")) storeMap(el); else overviewMap(el);
  });
})();
