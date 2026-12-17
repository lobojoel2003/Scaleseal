/* Overcharge rate per price check: thin columns, failed checks in the
   critical status color with a "Failed" label in the legend and tooltip,
   passed checks in neutral gray, and the agency's limit as a dashed
   reference line. Every value is also in the table view and the timeline. */
(function () {
  "use strict";
  var root = document.getElementById("price-chart");
  var source = document.getElementById("chart-data");
  if (!root || !source) return;
  var data = JSON.parse(source.textContent);
  var checks = data.checks || [];
  var limit = data.threshold;
  if (!checks.length) return;

  var NS = "http://www.w3.org/2000/svg";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

  function el(name, attrs, parent) {
    var node = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(node);
    return node;
  }
  function pct(rate) {
    var v = rate * 100;
    return (Math.abs(v - Math.round(v)) < 0.05 ? Math.round(v).toString() : v.toFixed(1)) + "%";
  }
  function parts(iso) { var p = iso.split("-"); return { y: +p[0], m: +p[1] - 1, d: +p[2] }; }
  function shortDate(c) { var p = parts(c.date); return MONTHS[p.m] + " \u2019" + String(p.y).slice(2); }
  function longDate(c) {
    var p = parts(c.date);
    return c.precision === "month" ? MONTHS_LONG[p.m] + " " + p.y : MONTHS[p.m] + " " + p.d + ", " + p.y;
  }
  function barPath(x, y, w, h, r) {
    if (h <= 0) return "";
    r = Math.min(r, w / 2, h);
    return "M" + x + "," + (y + h) + "V" + (y + r) + "Q" + x + "," + y + " " + (x + r) + "," + y +
      "H" + (x + w - r) + "Q" + (x + w) + "," + y + " " + (x + w) + "," + (y + r) + "V" + (y + h) + "Z";
  }

  var tip = document.createElement("div");
  tip.className = "chart-tip";
  tip.hidden = true;
  tip.setAttribute("role", "status");

  function draw() {
    root.querySelectorAll("svg").forEach(function (n) { n.remove(); });
    var width = Math.max(root.clientWidth, 300);
    var height = 240;
    var m = { t: 18, r: limit ? 72 : 18, b: 30, l: 44 };
    var iw = width - m.l - m.r;
    var ih = height - m.t - m.b;

    var top = Math.max.apply(null, checks.map(function (c) { return c.rate; }).concat([limit ? limit * 1.8 : 0, 0.04]));
    var step = [0.01, 0.02, 0.025, 0.05, 0.1, 0.2, 0.25].find(function (s) { return top / s <= 5; }) || 0.25;
    var ymax = Math.ceil(top / step) * step;
    var y = function (v) { return ih - (v / ymax) * ih; };
    var band = iw / checks.length;
    var bw = Math.max(4, Math.min(24, band * 0.62));

    var svg = el("svg", { viewBox: "0 0 " + width + " " + height, width: width, height: height, role: "group",
      "aria-label": "Overcharge rate at each of " + checks.length + " price checks" });
    var g = el("g", { transform: "translate(" + m.l + "," + m.t + ")" }, svg);

    for (var v = 0; v <= ymax + 1e-9; v += step) {
      var yy = Math.round(y(v)) + 0.5;
      if (v > 0) el("line", { "class": "gridline", x1: 0, x2: iw, y1: yy, y2: yy }, g);
      var t = el("text", { "class": "tick", x: -8, y: yy + 4, "text-anchor": "end" }, g);
      t.textContent = pct(v);
    }

    var labelEvery = Math.max(1, Math.ceil(checks.length / Math.max(1, Math.floor(iw / 64))));
    checks.forEach(function (c, i) {
      var x = i * band + (band - bw) / 2;
      var h = ih - y(c.rate);
      var mark = el("path", { "class": "bar " + (c.result === "fail" ? "fail" : "pass"), d: barPath(x, y(c.rate), bw, h, 4) }, g);
      var hit = el("rect", {
        x: i * band, y: 0, width: band, height: ih, fill: "transparent", tabindex: 0, role: "button",
        "aria-label": longDate(c) + ": " + pct(c.rate) + " overcharged, " + c.over + " of " + c.items + " items, " +
          (c.result === "fail" ? "failed" : "passed") + ". Record " + c.n + "."
      }, g);
      function show() {
        mark.classList.add("hover");
        tip.textContent = "";
        var strong = document.createElement("strong");
        strong.textContent = pct(c.rate) + " overcharged";
        tip.appendChild(strong);
        var l1 = document.createElement("div");
        l1.textContent = c.over + " of " + c.items + " items \u00b7 " + (c.result === "fail" ? "Failed" : "Passed");
        tip.appendChild(l1);
        var l2 = document.createElement("div");
        l2.textContent = longDate(c) + " \u00b7 record [" + c.n + "]";
        tip.appendChild(l2);
        tip.style.left = (m.l + x + bw / 2) / width * 100 + "%";
        tip.style.top = (m.t + Math.min(y(c.rate), ih - 2)) + "px";
        tip.hidden = false;
      }
      function hide() { mark.classList.remove("hover"); tip.hidden = true; }
      hit.addEventListener("pointerenter", show);
      hit.addEventListener("focus", show);
      hit.addEventListener("pointerleave", hide);
      hit.addEventListener("blur", hide);
      hit.addEventListener("click", function () { window.location.hash = "r" + c.id; });
      hit.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); window.location.hash = "r" + c.id; } });
      if (i % labelEvery === 0 || i === checks.length - 1) {
        var lbl = el("text", { "class": "tick", x: i * band + band / 2, y: ih + 18, "text-anchor": "middle" }, g);
        lbl.textContent = shortDate(c);
      }
    });

    el("line", { "class": "baseline", x1: 0, x2: iw, y1: ih + 0.5, y2: ih + 0.5 }, g);
    if (limit) {
      var ly = Math.round(y(limit)) + 0.5;
      el("line", { "class": "limit", x1: 0, x2: iw, y1: ly, y2: ly }, g);
      var lt = el("text", { "class": "limit-label", x: iw + 8, y: ly + 4, "text-anchor": "start" }, g);
      lt.textContent = "Limit " + pct(limit);
    }
    root.insertBefore(svg, root.firstChild);
    if (!tip.parentNode) root.appendChild(tip);
  }

  draw();
  var timer;
  window.addEventListener("resize", function () { clearTimeout(timer); timer = setTimeout(draw, 150); });
})();
