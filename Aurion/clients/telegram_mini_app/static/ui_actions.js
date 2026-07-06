// Aurion UI Action Facade (V71)
//
// Purpose:
// - Provide a single, stable action surface for UI event handlers.
// - Keep legacy global functions working (back-compat).
// - Make missing handlers fail loudly and deterministically.
//
// Determinism:
// - No time/random.
// - No network/IO here (delegate to existing legacy functions).

(function () {
  "use strict";

  function needFn(name) {
    var fn = window[name];
    if (typeof fn !== "function") {
      throw new Error("UI missing legacy function: " + String(name));
    }
    return fn;
  }

  function call(name, args) {
    return needFn(name).apply(window, args);
  }

  // Stable public surface. Keep keys explicit and reasonably small.
  // Add new actions intentionally.
  var UI = {
    // Map
    travianTab: function () { return call("travianTab", arguments); },
    refreshMap: function () { return call("refreshMap", arguments); },

    // Village build board
    buildAtSlot: function () { return call("buildAtSlot", arguments); },
    upgradeAtSlot: function () { return call("upgradeAtSlot", arguments); },
    buildOnSelectedSlot: function () { return call("buildOnSelectedSlot", arguments); },

    // Reports / replay
    openReportById: function () { return call("openReportById", arguments); },
    loadReplay: function () { return call("loadReplay", arguments); },
    replayLoadedReport: function () { return call("replayLoadedReport", arguments); },

    // Compatibility aliases seen in historical onclick attributes
    forceCraftSelected: function () { return call("forgeCraftSelected", arguments); },
    runFastExpedition: function () { return call("runFastExpeditionInstant", arguments); }
  };

  // Freeze to prevent runtime mutation.
  if (typeof Object !== "undefined" && typeof Object.freeze === "function") {
    window.UI = Object.freeze(UI);
  } else {
    window.UI = UI;
  }
})();
