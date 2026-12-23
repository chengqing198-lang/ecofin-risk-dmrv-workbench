"use strict";
const indices = {
  carbon: 0,
  "hydro-ep": 0,
  "credit-risk": 0,
  "historical-backtest": 0,
};
const groups = {
  carbon: C.carbon,
  "hydro-ep": C.hydro,
  "credit-risk": C.credit,
  "historical-backtest": {
    "1 · CARB wildfires, 2020–21": "carb_2020_2021",
    "3 · Water & saltwater, 2022": "water_oot_2022",
    "2 · Rubber & tropical drought": "eudr_vm0047",
  },
};
const views = {
  carbon: carbonView,
  "hydro-ep": hydroView,
  "credit-risk": creditView,
  "historical-backtest": historicalView,
};
const states = {};
let active = "carbon",
  sheet;
function initial() {
  const name = Object.keys(groups[active])[indices[active]];
  if (active === "credit-risk") return { ...C.borrower, scenario: name };
  const preset = groups[active][name];
  if (active === "historical-backtest")
    return { ...EcoEngine.historicalDefaults, case: preset };
  return active === "carbon"
    ? {
        ...preset,
        ccp: true,
        ca: false,
        corsia: false,
        kernel: "exponential",
        geojson: null,
        years: 0,
        seed: 42,
      }
    : { ...preset, coinsurance: 0.9, load: 0.18, years: 0, seed: 42 };
}
function number(k, title, min, max, step = 1, scale = 1) {
  return (
    '<label class="field">' +
    title +
    '<input required type="number" id="' +
    k +
    '" data-factor="' +
    scale +
    '" min="' +
    min +
    '" max="' +
    max +
    '" step="' +
    step +
    '" value="' +
    states[active][k] / scale +
    '"></label>'
  );
}
function slider(k, title, min, max, step = 1, unit = "", scale = 1) {
  const val = +(states[active][k] / scale).toFixed(6);
  return (
    '<label class="field"><span class="labels">' +
    title +
    '<output id="' +
    k +
    'Val">' +
    val +
    unit +
    '</output></span><input type="range" id="' +
    k +
    '" min="' +
    min +
    '" max="' +
    max +
    '" step="' +
    step +
    '" data-factor="' +
    scale +
    '" data-unit="' +
    unit +
    '" value="' +
    val +
    '"></label>'
  );
}
function select(k, title, items, chosen, labels = {}) {
  return (
    '<label class="field">' +
    title +
    '<select id="' +
    k +
    '">' +
    items
      .map(
        (x) =>
          '<option value="' +
          x +
          '" ' +
          (x === chosen ? "selected" : "") +
          ">" +
          (labels[x] ?? x) +
          "</option>",
      )
      .join("") +
    "</select></label>"
  );
}
function toggle(k, title) {
  return (
    '<label class="switch">' +
    title +
    '<input type="checkbox" id="' +
    k +
    '" ' +
    (states[active][k] ? "checked" : "") +
    "></label>"
  );
}
function render() {
  const p = (states[active] ??= initial());
  const keys = Object.keys(groups[active]);
  let html = select(
    "preset",
    active === "historical-backtest"
      ? "Historical event"
      : active === "credit-risk"
        ? "NGFS scenario"
        : "Benchmark preset",
    keys,
    keys[indices[active]],
  );
  if (active === "carbon") {
    html +=
      number("area_ha", "Project area · ha", 0.01, 1e8, "any") +
      '<details id="boundary"><summary>Use a GeoJSON polygon</summary><textarea aria-label="GeoJSON polygon" id="polygon" placeholder="Paste a Polygon or Feature"></textarea><button class="solid" id="apply">Apply area</button></details>' +
      slider("plots", "Calibration plots", 0, 100) +
      slider("swath", "LiDAR swath", 0, 100, 1, "%") +
      slider("price", "Carbon price", 0, 250, 1, " USD/t") +
      select(
        "standard",
        "Standard proxy",
        Object.keys(C.standards),
        p.standard,
      ) +
      '<hr><div class="eyebrow">Buyer assumptions</div>' +
      toggle("ccp", "ICVCM CCP label") +
      toggle("ca", "Art. 6.2 CA · 2% + 5%") +
      toggle("corsia", "CORSIA buyer") +
      "<details><summary>Biomass & covariance</summary>" +
      select("kernel", "Kernel", ["exponential", "spherical"], p.kernel) +
      number("agb", "Reference AGB · Mg/ha", 0, 2000, "any") +
      number("density_ratio", "Wood-density multiplier", 0.01, 5, "any") +
      slider("growth", "Growth", 0, 10, 0.1, "%", 0.01) +
      slider("mortality", "Mortality", 0, 10, 0.1, "%", 0.01) +
      "</details>";
  } else if (active === "hydro-ep") {
    html +=
      number("exposure", "Annual exposure · USD", 1, 1e12) +
      slider("dor", "Degree of regulation", 0, 2, 0.01) +
      slider("threshold", "Shortage threshold", 0, 100, 1, "%", 0.01) +
      slider("tolerance", "Meter tolerance · ±", 1, 5, 1, "%") +
      '<hr><div class="eyebrow">Occurrence layer</div>' +
      number("attachment", "Attachment · USD", 0, 1e12) +
      number("limit", "Limit · USD", 0, 1e12) +
      slider("coinsurance", "Coinsurance", 0, 100, 1, "%", 0.01) +
      slider("load", "Risk load", 0, 1, 0.01);
  } else if (active === "historical-backtest") {
    if (p.case === "carb_2020_2021")
      html +=
        slider(
          "fire_frequency_multiplier",
          "Post-2019 fire frequency",
          1,
          4,
          0.1,
          "×",
        ) +
        slider(
          "spatial_buffer_surcharge_pct",
          "Spatial surcharge",
          0,
          100,
          0.1,
          "%",
        ) +
        '<p class="muted">The surcharge adds a share of gross issuance to the fire allocation. Frequency scales the stress requirement and rare-event probabilities.</p>';
    else if (p.case === "water_oot_2022")
      html +=
        slider("meter_tolerance_pct", "Meter tolerance · ±", 1, 5, 0.1, "%") +
        slider("consecutive_trigger_days", "Consecutive low days", 3, 14) +
        toggle("dual_chloride_trigger", "Dual chloride rider") +
        '<p class="muted">The rider assumes both a chloride breach and a logged pumping restriction on each audit date. Neither log is available.</p>';
    else
      html +=
        select(
          "calibration_mode",
          "Calibration",
          ["uncalibrated_gedi", "m4_4plot"],
          p.calibration_mode,
          {
            uncalibrated_gedi: "Uncalibrated GEDI",
            m4_4plot: "M4 + four plots",
          },
        ) +
        slider(
          "plantation_contamination_pct",
          "Rubber in donor pool",
          0,
          50,
          1,
          "%",
        ) +
        '<p class="muted">Calibration selects the stock screen and the REDD+ design. Donor mixing changes only the La Selva placebo.</p>';
  } else {
    html +=
      number("assets", "Asset value · USD", 1, 1e15) +
      number("debt", "Debt face value · USD", 1, 1e15) +
      slider("volatility", "Asset volatility", 1, 100, 1, "%", 0.01) +
      number("ebitda", "EBITDA · USD", 1, 1e15) +
      '<hr><div class="eyebrow">Climate exposures</div>' +
      number("emissions", "Scope 1+2+3 FLAG · tCO₂e", 0, 1e12) +
      number("physical_aal", "Physical AAL · USD", 0, 1e15) +
      slider("hedge", "CCP offset hedge", 0, 100, 1, "%", 0.01);
  }
  $("controls").innerHTML = html;
  if (active === "carbon") {
    $("polygon").value = JSON.stringify(
      p.geojson ?? {
        type: "Polygon",
        coordinates: [
          [
            [100.8, 21.9],
            [100.9, 21.9],
            [100.9, 22],
            [100.8, 22],
            [100.8, 21.9],
          ],
        ],
      },
    );
    $("apply").onclick = () => {
      try {
        const g = JSON.parse($("polygon").value),
          area = EcoEngine.polygonArea(g);
        p.geojson = g;
        p.area_ha = area;
        $("area_ha").value = area;
        update();
      } catch (e) {
        fail(e.message);
      }
    };
  }
  $("preset").onchange = (e) => {
    indices[active] = e.target.selectedIndex;
    if (active === "credit-risk") p.scenario = e.target.value;
    else states[active] = initial();
    render();
  };
  update();
}
function fail(msg) {
  $("error").textContent = msg + " Results are paused.";
  $("error").hidden = false;
  $("export").disabled = true;
}
function update() {
  const bad = $("controls").querySelector("input:invalid");
  if (bad) {
    fail(
      "Check " +
        bad.parentElement.textContent +
        " (" +
        bad.min +
        " to " +
        bad.max +
        ").",
    );
    return;
  }
  const p = states[active];
  try {
    const results = EcoEngine[active](p);
    sheet = {
      version: "1.1.0",
      model: active,
      notice: active === "historical-backtest" ? C.historical_notice : C.notice,
      preset: Object.keys(groups[active])[indices[active]],
      inputs: { ...p },
      results,
    };
    $("results").innerHTML = views[active](results, p);
    $("error").hidden = true;
    $("export").disabled = false;
  } catch (e) {
    fail(e.message);
  }
}
$("controls").addEventListener("input", (e) => {
  const el = e.target,
    k = el.id;
  if (k === "preset" || k === "polygon") return;
  const p = states[active];
  if (k === "area_ha") p.geojson = null;
  if (el.type === "range") $(k + "Val").value = el.value + el.dataset.unit;
  p[k] =
    el.type === "checkbox"
      ? el.checked
      : el.tagName === "SELECT"
        ? el.value
        : el.valueAsNumber * Number(el.dataset.factor);
  update();
});
function activate(id) {
  active = Object.hasOwn(groups, id) ? id : "carbon";
  for (const btn of document.querySelectorAll("[data-tab]"))
    btn.setAttribute("aria-pressed", btn.dataset.tab === active);
  render();
}
for (const btn of document.querySelectorAll("[data-tab]"))
  btn.onclick = () => {
    location.hash = btn.dataset.tab;
  };
window.addEventListener("hashchange", () => activate(location.hash.slice(1)));
$("reset").onclick = () => {
  states[active] = initial();
  render();
};
$("notes").onclick = () => $("method").showModal();
$("export").onclick = () => {
  const blob = new Blob(
    [
      JSON.stringify(
        { ...sheet, generated_utc: new Date().toISOString() },
        null,
        2,
      ),
    ],
    { type: "application/json" },
  );
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "ecofin-" + active + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
};
activate(location.hash.slice(1));
$("results").addEventListener("click", (e) => {
  const point = e.target.closest("circle[data-plots]");
  if (
    active !== "carbon" ||
    (!point && e.target.id !== "optimize") ||
    $("export").disabled
  )
    return;
  const choice = point ? point.dataset : sheet.results.optimal;
  for (const key of ["plots", "swath"]) {
    const value = Number(choice[key]);
    states.carbon[key] = value;
    $(key).value = value;
    $(key + "Val").value = value + $(key).dataset.unit;
  }
  update();
});
