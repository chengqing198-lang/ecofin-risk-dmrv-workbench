"use strict";
const $ = (id) => document.getElementById(id);
const { config: C, benchmarks: B } = EcoData;
const green = "#008174",
  blue = "#315fa7",
  amber = "#b85a19",
  slate = "#7a91a9";
const fmt = (x, d = 0) =>
  x.toLocaleString("en-US", {
    maximumFractionDigits: d,
    minimumFractionDigits: d,
  });
const pct = (x, d = 1) => fmt(100 * x, d) + "%";
const money = (v, d = 2) => {
  const a = Math.abs(v),
    i = Math.min(4, Math.floor(Math.log10(Math.max(1, a)) / 3));
  return (
    (v < 0 ? "−" : "") +
    "$" +
    fmt(a / 1000 ** i, i ? d : 0) +
    ["", "k", "M", "B", "T"][i]
  );
};
const usd = (v) => (v < 0 ? "−" : "") + "$" + fmt(Math.abs(v));
const tags = (...items) =>
  '<div class="legend">' +
  items
    .map(([v, c]) => '<span style="--color:' + c + '">' + v + "</span>")
    .join("") +
  "</div>";
const card = (title, sub, body, foot = "") =>
  "<article><h2>" +
  title +
  '</h2><p class="sub">' +
  sub +
  "</p>" +
  body +
  (foot ? '<div class="foot">' + foot + "</div>" : "") +
  "</article>";
const pair = (key, v) =>
  '<div class="pair"><span>' + key + "</span><b>" + v + "</b></div>";
const panels = (...items) => '<div class="panels">' + items.join("") + "</div>";
const kpis = (items) =>
  '<div class="kpis" aria-live="polite">' +
  items
    .map(
      ([k, v, s]) =>
        "<div><span>" +
        k +
        "</span><strong>" +
        v +
        "</strong><small>" +
        s +
        "</small></div>",
    )
    .join("") +
  "</div>";
const evidence = (label, copy, refs) =>
  '<div class="evidence"><div class="eyebrow">' +
  label +
  "</div><p>" +
  copy +
  "</p>" +
  refs
    .map(([text, href]) => '<a href="' + href + '">' + text + " ↗</a>")
    .join("") +
  "</div>";
const svg = (title, body, w = 410, h = 205) =>
  '<svg class="chart" role="img" aria-label="' +
  title +
  '" viewBox="0 0 ' +
  w +
  " " +
  h +
  '">' +
  body +
  "</svg>";
const text = (x, y, t, anchor = "middle", cls = "") =>
  '<text x="' +
  x +
  '" y="' +
  y +
  '" text-anchor="' +
  anchor +
  '" class="' +
  cls +
  '">' +
  t +
  "</text>";
const line = (x, y, u, v, c, sw = 1, cls = "") =>
  '<line x1="' +
  x +
  '" y1="' +
  y +
  '" x2="' +
  u +
  '" y2="' +
  v +
  '" stroke="' +
  c +
  '" stroke-width="' +
  sw +
  '" class="' +
  cls +
  '"/>';
const dot = (x, y, c, r, t, design) =>
  "<circle " +
  (design ? `data-plots="${design.plots}" data-swath="${design.swath}" ` : "") +
  'cx="' +
  x +
  '" cy="' +
  y +
  '" r="' +
  r +
  '" stroke="white" stroke-width="1.3" fill="' +
  c +
  '"><title>' +
  t +
  "</title></circle>";
const path = (coords, c, dash = "") =>
  '<polyline fill="none" stroke="' +
  c +
  '" stroke-width="2.6" stroke-linejoin="round" stroke-dasharray="' +
  dash +
  '" points="' +
  coords.join(" ") +
  '"/>';
function axis(max, label) {
  let s = "";
  for (let i = 0; i <= 4; i++) {
    const y = 171 - i * 38;
    s +=
      line(61, y, 391, y, "", 1, "grid") +
      text(53, y + 4, label((max * i) / 4), "end");
  }
  return s;
}
function tail(r) {
  const max = Math.max(1, ...r.aep) * 1.05;
  const x = (n) => 61 + (330 * Math.log(n / 2)) / Math.log(500),
    y = (v) => 171 - (152 * v) / max;
  let s = axis(max, (v) => money(v, 1));
  for (const n of [2, 5, 10, 25, 50, 100, 250, 1000]) s += text(x(n), 192, n);
  for (const [key, color, dash] of [
    ["aep", green, ""],
    ["oep", blue, "5 3"],
  ]) {
    const values = r[key],
      pts = values.map((v, i) => [x(r.periods[i]), y(v)]);
    s += path(pts, color, dash);
    s += pts
      .map(([u, v], i) =>
        dot(
          u,
          v,
          color,
          2.8,
          key.toUpperCase() + " · " + r.periods[i] + " yr · " + usd(values[i]),
        ),
      )
      .join("");
  }
  return (
    tags(["AEP · annual sum", green], ["OEP · largest event", blue]) +
    svg("Exceedance losses by return period in years", s)
  );
}
function frontier(r) {
  const rows = r.frontier,
    now = r.current,
    best = r.optimal;
  const max = Math.max(now.cost, rows.at(-1).cost),
    top = 0.4,
    x = (v) => 61 + (330 * v) / max,
    y = (v) => 171 - (152 * v) / top;
  let s = axis(top, (v) => pct(v, 0));
  for (let i = 0; i <= 4; i++)
    s += text(x((max * i) / 4), 192, money((max * i) / 4, 0));
  const points = rows.map((v) => [x(v.cost), y(v.se)]);
  const desc = (v) =>
    v.plots +
    " plots · " +
    v.swath +
    "% swath · " +
    usd(v.cost) +
    " · SE " +
    pct(v.se, 2);
  s +=
    path(points, green) +
    points
      .map(([a, b], i) => dot(a, b, green, 3.6, desc(rows[i]), rows[i]))
      .join("");
  s +=
    dot(x(best.cost), y(best.se), amber, 6.5, desc(best), best) +
    dot(x(now.cost), y(now.se), blue, 5, desc(now));
  return (
    tags(["Efficient", green], ["Selected", blue], ["Max NPV", amber]) +
    svg("Pareto monitoring frontier", s)
  );
}
function uncertainty(r) {
  const m = r.current.gross;
  let s = "";
  for (let i = -2; i <= 2; i++) {
    const x = 217 + i * 75;
    s +=
      line(x, 12, x, 169, "", 1, "grid") +
      text(x, 192, (i > 0 ? "+" : "") + i * 35 + "%");
  }
  s += line(217, 12, 217, 169, "#b0c1cf");
  for (const [j, k, v, c] of [
    [0, "Independent pixels", r.current.naive_se, slate],
    [1, "Spatial covariance", r.current.se, green],
  ]) {
    const y = 59 + 83 * j,
      w = (1.645 * v * 75) / 0.35;
    s +=
      text(20, y - 24, k, "start", "dark") +
      text(389, y - 24, "±" + pct(v * 1.645, 2), "end", "dark");
    s +=
      line(217 - w, y, 217 + w, y, c, 7) +
      line(217 - w, y - 11, 217 - w, y + 11, c, 2) +
      line(217 + w, y - 11, 217 + w, y + 11, c, 2) +
      dot(217, y, c, 6, fmt(m) + " tCO₂e ± " + fmt(m * v * 1.645));
  }
  return (
    tags(["90% interval around gross flux", green]) +
    svg("Independent and spatial error bars", s)
  );
}
function bars(items, format) {
  const max = Math.max(1e-12, ...items.map((r) => Math.abs(r[1])));
  return items
    .map(
      ([k, v, c]) =>
        '<div class="bar"><div class="labels">' +
        k +
        "<b>" +
        format(v) +
        '</b></div><div class="track"><i style="width:' +
        (Math.abs(v) / max) * 100 +
        "%;background:" +
        c +
        '"></i></div></div>',
    )
    .join("");
}
function table(cols, rows, selected = -1) {
  return (
    '<div class="table"><table><thead><tr>' +
    cols.map((c) => "<th>" + c + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row, i) =>
          '<tr class="' +
          (i === selected ? "active" : "") +
          '">' +
          row.map((c) => "<td>" + c + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function carbonView(r, p) {
  const x = r.current,
    t = r.reversal,
    b = r.optimal;
  const ref = [
    "The 1,529 matched rainforest–rubber pairs changed from 0.927× to 1.437× after wood-density correction. Bubeng values were 339.20 and 339.79 Mg/ha. The scenario transfers the ratio shift to illustrative biomass.",
    "The 395 two-degree flux blocks yielded a 260.6× RMSE inflation benchmark at 100,000 ha. This square-area scenario uses a separate one-hectare pixel model.",
    "The LOSO-57 cohort gave 91.11 Mg/ha RMSE with four stratified plots versus 97.37 without calibration. Temperate IFM terms are illustrative.",
    "For homogeneous stands the simulated monitoring cost fell from $120.25/ha at 50 ha to $12.25/ha at 500 ha. The 1,000 ha case extrapolates those costs.",
  ][indices.carbon];
  return (
    (p.corsia && !p.ca
      ? '<div class="warn">This buyer requires a corresponding adjustment. Eligible volume is zero until CA is enabled.</div>'
      : "") +
    kpis([
      ["Net eligible", fmt(x.eligible), "tCO₂e / year"],
      ["Uncertainty cut", pct(x.uncertainty), p.standard + " proxy"],
      ["Buffer pool", fmt(x.buffer), pct(x.buffer_rate, 0) + " of issuance"],
      ["5-year NPV", money(x.npv), "8% discount rate"],
    ]) +
    panels(
      card(
        "Spatial covariance vs. naïve error",
        "Relative uncertainty · " + fmt(r.area_ha, 2) + " ha",
        uncertainty(r),
        "<b>" +
          fmt(x.se / x.naive_se, 1) +
          "×</b> the independent SE · 714.5 km mortality / 304 km growth",
      ),
      card(
        "Monitoring cost–accuracy frontier",
        "Relative SE vs. spend · select a point to apply",
        frontier(r),
        "Best NPV at <b>" +
          b.plots +
          " plots · " +
          b.swath +
          "% swath</b> for " +
          money(b.cost) +
          ' <button id="optimize">Apply design</button>',
      ),
    ) +
    panels(
      card(
        "Carbon reversal tail",
        "Gross stock loss · return period in years",
        tail(t.gross),
        "Buffer layer · Wang premium <b>" +
          money(t.ceded.wang_premium) +
          "</b> / year",
      ),
      card(
        "Issuance & monitoring",
        "Annual volume and economics",
        pair("Corrected AGB", fmt(r.agb_mg_ha, 2) + " Mg/ha") +
          pair("Gross flux", fmt(x.gross) + " tCO₂e") +
          pair("After uncertainty", fmt(x.issued) + " tCO₂e") +
          pair("OMGE + share of proceeds", fmt(x.omge + x.sop) + " tCO₂e") +
          pair("Monitoring spend", usd(x.cost)) +
          pair("Annual ENGS", money(x.engs)),
        "Annualized incremental NPV vs. no plots or swath.",
      ),
    ) +
    evidence("Research benchmark", ref, [
      ["Forest stock", B.zenodo.forest[0]],
      ["Flux covariance", B.zenodo.flux[0]],
    ])
  );
}
function hydroView(r, p) {
  const g = r.gross,
    c = r.ceded,
    v = r.voi.R_W3;
  return (
    kpis([
      ["Gross AAL", money(g.aal), "Annual mean"],
      ["1-in-100 PML", money(g.pml_100), "99% quantile"],
      ["1-in-250 PML", money(g.pml_250), "99.6% quantile"],
      ["TVaR 99%", money(g.tvar_99), "Worst 1% mean"],
    ]) +
    panels(
      card(
        "Drought exceedance curves",
        "Gross loss · return period in years",
        tail(g),
        "Analytical YLT · 4,913 weighted states · PML on annual sum",
      ),
      card(
        "Treaty pricing",
        "Per occurrence · full reinstatement",
        pair(
          "Limit excess of attachment",
          money(p.limit, 1) + " xs " + money(p.attachment, 1),
        ) +
          pair("Ceded AAL", money(c.aal)) +
          pair("Ceded standard deviation", money(c.sd)) +
          pair("Wang premium", money(c.wang_premium)) +
          pair("SD premium", money(c.sd_premium)) +
          pair("Ceded 100y PML", money(c.pml_100)),
        "Share " + pct(p.coinsurance, 0) + " · load " + fmt(p.load, 2),
      ),
    ) +
    panels(
      card(
        "W4 vs. W5 metering value",
        "Simulated net information value · USD / year",
        table(
          ["Settlement", "W4", "W5", "Δ W5"],
          Object.entries(r.voi).map(([k, d]) => [
            k,
            money(d.w4, 1),
            money(d.w5, 1),
            money(d.increment, 1),
          ]),
        ),
        "R_W3 favors <b>" +
          (v.increment > 0 ? "W5" : "W4") +
          "</b> at ±" +
          p.tolerance +
          "% tolerance. Monthly contraction " +
          B.hangzhou.monthly_contraction_pct[p.tolerance - 1] +
          "%.",
      ),
      card(
        "Ceded loss curve",
        "Annual recoveries · return period in years",
        tail(c),
        "Ceded TVaR 99% <b>" + money(c.tvar_99) + "</b>",
      ),
    ) +
    evidence(
      "Water benchmarks · 2,478 Caravan basins",
      "Seasonal GMS reached 36.5%. The selected aridity bin (0.85–1.15) has " +
        pct(r.anchor.blindness) +
        " median drought blindness. Qiandao Lake–Hangzhou surplus erosion ranged from 8.20% to 26.80%. Across 180 dams, 177 pairwise rankings reversed and 163 full-menu choices switched from W4 to W5.",
      [
        ["Caravan", B.zenodo.caravan[0]],
        ["Municipal study", B.zenodo.municipal[0]],
      ],
    )
  );
}
function creditView(r, p) {
  const b = r.baseline,
    s = r.stressed,
    rows = [["Baseline", b], ...Object.entries(r.scenarios)],
    idx = rows.findIndex(([k]) => k === p.scenario);
  const compare = (k, format) =>
    bars(
      rows.map(([n, v], i) => [
        n,
        v[k],
        i === idx ? green : i === 0 ? slate : blue,
      ]),
      format,
    );
  return (
    kpis([
      ["Stressed PD", fmt(s.pd_bps, 1), "bp · baseline " + fmt(b.pd_bps, 1)],
      ["LGD", pct(s.lgd), pct(s.haircut) + " haircut"],
      ["Expected loss", money(s.ecl), "Δ " + fmt(s.delta_bps, 1) + " bp"],
      ["Climate VaR", money(s.climate_var_99), "99% · one year"],
    ]) +
    panels(
      card(
        "Distance to default",
        "Merton DD · standard deviations",
        compare("dd", (x) => fmt(x, 2)),
        "Selected shift <b>" +
          fmt(s.dd_shift, 2) +
          " σ</b> · bar lengths show magnitude",
      ),
      card(
        "Default probability",
        "One-year model PD · basis points",
        compare("pd_bps", (x) => fmt(x, 1) + " bp"),
        "Transition cost <b>" +
          money(s.transition) +
          "</b> · physical loss <b>" +
          money(s.physical) +
          "</b>",
      ),
    ) +
    card(
      "Borrower stress comparison",
      "One-year credit loss and collateral stress · USD",
      table(
        ["Scenario", "EBITDA", "LGD", "ECL", "99% Climate VaR"],
        rows.map(([k, v]) => [
          k,
          money(v.ebitda_after),
          pct(v.lgd),
          money(v.ecl),
          money(v.climate_var_99),
        ]),
        idx,
      ),
      "Price <b>" +
        usd(s.carbon_price) +
        "/t</b> · physical AAL <b>" +
        fmt(s.physical_multiplier, 2) +
        "×</b> · post-shock assets <b>" +
        money(s.assets) +
        "</b>",
    ) +
    panels(
      card(
        "Loss given default",
        "Physical collateral impairment",
        compare("lgd", (x) => pct(x)),
      ),
      card(
        "Climate VaR vs. ECL",
        "99% debt shortfall and expected loss",
        bars(
          [
            ["Baseline VaR", b.climate_var_99, slate],
            ["Stressed VaR", s.climate_var_99, green],
            ["Baseline ECL", b.ecl, slate],
            ["Stressed ECL", s.ecl, blue],
          ],
          (v) => money(v),
        ),
      ),
    ) +
    evidence(
      "Scenario assumptions",
      "NGFS narratives guide the stress direction. The dollar shocks and borrower are illustrative. Climate VaR here measures debt shortfall, distinct from tail conditional expectation.",
      [
        [
          "NGFS scenarios",
          "https://www.ngfs.net/ngfs-scenarios-portal/explore/",
        ],
      ],
    )
  );
}
