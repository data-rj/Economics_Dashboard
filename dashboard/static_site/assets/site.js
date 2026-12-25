// Range buttons, the "all charts" range and the "Full y-range" toggle for
// the static site. Every chart arrives pre-rendered for each range (see
// builder.py), so switching just swaps in that variant's figure.
(function () {
  "use strict";
  var dataEl = document.getElementById("chart-data");
  if (!dataEl || !window.Plotly) return;
  var payload = JSON.parse(dataEl.textContent);
  var charts = payload.charts;
  var STORE_KEY = "econ-dashboard-range";
  var CONFIG = { responsive: true, displaylogo: false };

  function storedRange() {
    try {
      var value = window.localStorage.getItem(STORE_KEY);
      return value && payload.ranges.indexOf(value) !== -1 ? value : null;
    } catch (e) {
      return null;
    }
  }

  function storeRange(value) {
    try {
      window.localStorage.setItem(STORE_KEY, value);
    } catch (e) {
      /* private mode or blocked storage: the choice just isn't remembered */
    }
  }

  var globalRange = storedRange() || payload["default"];
  var state = {};

  // A chart follows the "all charts" range when it offers that range, and
  // otherwise shows its own default (annual charts have no 1Y/5Y; the
  // budget-flow chart has a single variant).
  function rangeFor(key, wanted) {
    var chart = charts[key];
    return chart.ranges.indexOf(wanted) !== -1 ? wanted : chart["default"];
  }

  function setPressed(buttons, attr, value) {
    buttons.forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute(attr) === value));
    });
  }

  function render(key) {
    var s = state[key];
    var variants = charts[key].variants;
    var variant = (s.full && variants[s.range + "|full"]) || variants[s.range];
    var card = document.querySelector('.card[data-chart="' + key + '"]');
    window.Plotly.react("plot-" + key, variant.fig.data, variant.fig.layout, CONFIG);
    setPressed(card.querySelectorAll("button[data-range]"), "data-range", s.range);
    card.querySelector(".notes").textContent = variant.notes;
  }

  Object.keys(charts).forEach(function (key) {
    state[key] = { range: rangeFor(key, globalRange), full: false };
    var card = document.querySelector('.card[data-chart="' + key + '"]');
    card.querySelectorAll("button[data-range]").forEach(function (b) {
      b.addEventListener("click", function () {
        state[key].range = b.getAttribute("data-range");
        render(key);
      });
    });
    var toggle = card.querySelector("input[data-full]");
    if (toggle) {
      toggle.addEventListener("change", function () {
        state[key].full = toggle.checked;
        render(key);
      });
    }
    render(key);
  });

  var globalButtons = document.querySelectorAll("button[data-global-range]");
  setPressed(globalButtons, "data-global-range", globalRange);
  globalButtons.forEach(function (b) {
    b.addEventListener("click", function () {
      globalRange = b.getAttribute("data-global-range");
      storeRange(globalRange);
      setPressed(globalButtons, "data-global-range", globalRange);
      Object.keys(charts).forEach(function (key) {
        state[key].range = rangeFor(key, globalRange);
        render(key);
      });
    });
  });
})();
