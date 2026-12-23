/* Deterministic browser implementation. Reference vectors live in tests/. */
globalThis.EcoEngine = (() => {
  "use strict";
  const { config: C, benchmarks: B } = globalThis.EcoData;
  function normalTail(z) {
    if (!Number.isFinite(z)) return 0;
    let r = 0;
    for (let k = 30; k >= 1; k--) r = k / (z + r);
    return (Math.exp((-z * z) / 2) / Math.sqrt(2 * Math.PI)) / (z + r);
  }
  function normal(x) {
    if (x === -Infinity) return 0;
    if (x === Infinity) return 1;
    if (x < -7) return normalTail(-x);
    if (x > 7) return 1 - normalTail(x);
    let term = x,
      sum = x;
    for (let k = 3; k < 201; k += 2) {
      term *= (x * x) / k;
      sum += term;
      if (Math.abs(term) < 1e-16 * Math.abs(sum)) break;
    }
    return Math.min(
      1,
      Math.max(
        0,
        0.5 + (sum * Math.exp((-x * x) / 2)) / Math.sqrt(2 * Math.PI),
      ),
    );
  }
  function inverse(p) {
    let l = -38,
      h = 38;
    for (let n = 0; n < 80; n++) {
      const m = (l + h) / 2;
      if (normal(m) < p) l = m;
      else h = m;
    }
    return (l + h) / 2;
  }
  function polygonArea(g) {
    if (g?.type === "Feature") g = g.geometry;
    if (
      g?.type !== "Polygon" ||
      !Array.isArray(g.coordinates) ||
      !g.coordinates.length ||
      g.coordinates.length > 100
    )
      throw Error("Enter a GeoJSON Polygon or Polygon Feature.");
    let total = 0;
    for (const [i, r] of g.coordinates.entries()) {
      if (
        !Array.isArray(r) ||
        r.length < 4 ||
        r.length > 50000 ||
        JSON.stringify(r[0]) !== JSON.stringify(r.at(-1))
      )
        throw Error("Close each ring with its first position.");
      let s = 0;
      for (const [j, a] of r.entries()) {
        if (
          !Array.isArray(a) ||
          ![2, 3].includes(a.length) ||
          !a.every(Number.isFinite) ||
          Math.abs(a[0]) > 180 ||
          Math.abs(a[1]) > 90 ||
          Math.abs(a[2] ?? 0) > 1e7
        )
          throw Error("Check longitude and latitude.");
        if (j) {
          const b = r[j - 1],
            d = Math.PI / 180;
          s +=
            (((a[0] - b[0] + 540) % 360) - 180) *
            d *
            (Math.sin(a[1] * d) + Math.sin(b[1] * d));
        }
      }
      if (!s) throw Error("Degenerate ring.");
      total += ((i ? -1 : 1) * Math.abs(s) * 6371008.8 ** 2) / 20000;
    }
    if (!(total >= 0.01 && total <= 1e8))
      throw Error("Area must be between 0.01 and 100 million hectares.");
    return total;
  }
  function variance(area, sd, range, kernel) {
    let rho = 0;
    for (let i = 0; i < 32; i++)
      for (let j = 0; j < 32; j++) {
        const x = (i + 0.5) / 32,
          y = (j + 0.5) / 32,
          r = (Math.hypot(x, y) * Math.sqrt(area / 100)) / range,
          u = Math.min(r, 1);
        rho +=
          ((1 - x) *
            (1 - y) *
            (kernel === "spherical"
              ? 1 - 1.5 * u + 0.5 * u ** 3
              : Math.exp(-r))) /
          256;
      }
    const f = 1 / Math.max(area, 1);
    return sd ** 2 * (f + (1 - f) * rho);
  }
  function distribution(rows, key, load) {
    const mass = new Map();
    for (const row of rows)
      mass.set(row[key], (mass.get(row[key]) || 0) + row.w);
    const entries = [...mass].sort((a, b) => a[0] - b[0]),
      weight = entries.reduce((s, r) => s + r[1], 0);
    let cdf = 0,
      avg = 0,
      tail = 0,
      wang = 0,
      prev = 0;
    const q = [];
    for (const [v, w] of entries) {
      const p = Math.max(0, 1 - cdf);
      if (key === "a")
        wang +=
          (v - prev) * (p === 1 || p === 0 ? p : normal(inverse(p) + load));
      prev = v;
      const after = Math.min(1, cdf + w / weight);
      tail += (v * Math.max(0, after - Math.max(0.99, cdf))) / 0.01;
      avg += (v * w) / weight;
      cdf = after;
      while (
        q.length < C.periods.length &&
        cdf >= 1 - 1 / C.periods[q.length] - 1e-13
      )
        q.push(v);
    }
    const sd = Math.sqrt(
      entries.reduce((s, [v, w]) => s + (w * (v - avg) ** 2) / weight, 0),
    );
    return {
      q,
      aal: avg,
      tvar_99: tail,
      sd,
      sd_premium: avg + load * sd,
      wang_premium: wang,
    };
  }
  function summarize(rows, load) {
    const { q, ...stats } = distribution(rows, "a", load);
    return {
      ...stats,
      periods: C.periods,
      aep: q,
      oep: distribution(rows, "o", load).q,
      pml_100: q[C.periods.indexOf(100)],
      pml_250: q[C.periods.indexOf(250)],
    };
  }
  function treaty(
    probability,
    scale,
    cap,
    trigger,
    attachment,
    limit,
    coinsurance,
    load,
  ) {
    const cat = [{ g: 0, c: 0, w: 1 - probability }];
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) ** 2,
        b = ((i + 1) / 16) ** 2;
      const g = Math.min(
        cap,
        Math.max(0, -scale * Math.log((a + b) / 2) - trigger),
      );
      cat.push({
        g,
        c: Math.min(limit, Math.max(0, g - attachment)) * coinsurance,
        w: probability * (b - a),
      });
    }
    // Permutations share a loss pair. Accumulate each unordered triple once.
    const gross = [],
      ceded = [];
    for (let i = 0; i < 17; i++)
      for (let j = i; j < 17; j++)
        for (let k = j; k < 17; k++) {
          const x = cat[i],
            y = cat[j],
            z = cat[k],
            w = x.w * y.w * z.w * (i === k ? 1 : i === j || j === k ? 3 : 6);
          gross.push({ a: x.g + y.g + z.g, o: Math.max(x.g, y.g, z.g), w });
          ceded.push({ a: x.c + y.c + z.c, o: Math.max(x.c, y.c, z.c), w });
        }
    return {
      gross: summarize(gross, load),
      ceded: summarize(ceded, load),
      method: "analytical",
      states: 4913,
      probability,
      scale,
      cap,
      trigger,
      attachment,
      limit,
      coinsurance,
      load,
    };
  }
  function hydro(p) {
    const {
      dor,
      threshold,
      attachment,
      limit,
      tolerance,
      exposure,
      regime,
      coinsurance,
      load,
    } = p;
    const anchor = B.caravan.bins.find(
      (r) => r.regime === regime && r.aridity === "0.85-1.15",
    );
    const risk = treaty(
      0.16 + 0.26 * anchor.blindness,
      (exposure * (0.15 + 0.32 * anchor.gms)) / (1 + 1.35 * dor),
      exposure * (1 - threshold),
      threshold * exposure,
      attachment,
      limit,
      coinsurance,
      load,
    );
    const signal = B.hangzhou.monthly_contraction_pct[tolerance - 1] / 100,
      voi = {};
    for (const contract of ["R_W1", "R_W3"]) {
      const budget = (contract === "R_W1" ? 0.08 : 0.55) * risk.gross.aal;
      const w4 = budget * signal - B.water.contracts[contract + "_W4"].C_obs;
      const w5 =
        budget * (contract === "R_W1" ? signal : 0.96) -
        B.water.contracts[contract + "_W5"].C_obs;
      voi[contract] = { w4, w5, increment: w5 - w4 };
    }
    return { ...risk, voi, anchor };
  }
  function carbon(p) {
    const {
      plots,
      swath,
      price,
      standard,
      ccp,
      ca,
      corsia,
      agb,
      density_ratio,
      growth,
      mortality,
      kernel,
    } = p;
    const area_ha = p.geojson ? polygonArea(p.geojson) : p.area_ha;
    const agb_mg_ha = agb * density_ratio,
      flux_tco2e_ha = (agb_mg_ha * (growth - mortality) * 0.47 * 44) / 12,
      gross = Math.max(0, area_ha * flux_tco2e_ha);
    const v =
      variance(area_ha, 0.32, B.flux.mortality_km, kernel) +
      variance(area_ha, 0.18, B.flux.growth_km, kernel);
    const annuity = (1 - 1.08 ** -5) / 0.08;
    const [threshold, slope, buffer_rate] = C.standards[standard];
    function design(n, s) {
      const factor = Math.sqrt(1 + 0.5 * n + 0.045 * s),
        se = Math.sqrt(v) / factor,
        naive_se =
          Math.hypot(0.32, 0.18) / Math.sqrt(Math.max(1, area_ha)) / factor;
      const uncertainty = Math.min(
          1,
          slope * Math.max(0, 1.645 * se - threshold),
        ),
        issued = gross * (1 - uncertainty),
        buffer = issued * buffer_rate;
      const base = issued * (1 - buffer_rate),
        omge = ca ? 0.02 * base : 0,
        sop = ca ? 0.05 * base : 0,
        net = base - omge - sop;
      const eligible = corsia && !ca ? 0 : net,
        revenue = eligible * price * (1 + 0.08 * ccp + 0.04 * corsia);
      const cost = 1500 * n + area_ha * (0.25 + 0.12 * s),
        npv = revenue * annuity - cost;
      return {
        plots: n,
        swath: s,
        cost,
        se,
        naive_se,
        revenue,
        npv,
        gross,
        uncertainty,
        issued,
        buffer_rate,
        buffer,
        omge,
        sop,
        net,
        ccp_units: ccp ? net : 0,
        corsia_units: corsia && ca ? net : 0,
        eligible,
      };
    }
    const base = design(0, 0);
    function evaluate(n, s) {
      const r = design(n, s);
      return { ...r, engs: (r.npv - base.npv) / annuity };
    }
    const current = evaluate(plots, swath),
      choices = [],
      frontier = [];
    for (const n of new Set([0, 2, 4, 8, 12, 24, 48, plots]))
      for (const s of new Set([0, 5, 15, 25, 50, 75, 100, swath]))
        choices.push(evaluate(n, s));
    for (const r of choices.sort((a, b) => a.cost - b.cost || a.se - b.se))
      if (!frontier.length || r.se < frontier.at(-1).se) frontier.push(r);
    const optimal = frontier.reduce((a, b) => (a.npv >= b.npv ? a : b));
    const stock = ((agb_mg_ha * area_ha * 0.47 * 44) / 12) * price;
    return {
      area_ha,
      agb_mg_ha,
      flux_tco2e_ha,
      current,
      frontier,
      optimal,
      reversal: treaty(
        0.065,
        0.092 * stock,
        stock,
        0,
        stock * buffer_rate,
        stock * 0.3,
        0.9,
        0.18,
      ),
    };
  }
  function credit({
    assets,
    debt,
    volatility,
    ebitda,
    emissions,
    physical_aal,
    hedge,
    scenario,
  }) {
    function state(carbon_price, physical_multiplier) {
      const transition = emissions * carbon_price * (1 - hedge),
        physical = physical_aal * physical_multiplier,
        shock = transition + physical,
        value = assets * Math.exp(-Math.min(20, (0.55 * shock) / ebitda));
      const dd =
          (Math.log(value / debt) + 0.03 - 0.5 * volatility ** 2) / volatility,
        pd = normal(-dd),
        haircut = Math.min(0.9, (4 * physical) / assets),
        lgd = 1 - 0.65 * (1 - haircut);
      const q01 =
        value *
        Math.exp(
          0.03 - 0.5 * volatility ** 2 - 2.3263478740408408 * volatility,
        );
      return {
        assets: value,
        carbon_price,
        physical_multiplier,
        transition,
        physical,
        ebitda_after: ebitda - shock,
        dd,
        pd,
        pd_bps: 1e4 * pd,
        haircut,
        lgd,
        ecl: pd * lgd * debt,
        climate_var_99: Math.max(0, debt - q01 * (1 - haircut)),
      };
    }
    const baseline = state(0, 0),
      scenarios = {};
    for (const [key, v] of Object.entries(C.credit)) {
      const r = state(...v);
      scenarios[key] = {
        ...r,
        dd_shift: r.dd - baseline.dd,
        delta_bps: ((r.ecl - baseline.ecl) / debt) * 1e4,
      };
    }
    return { baseline, scenarios, stressed: scenarios[scenario] };
  }
  return { carbon, "hydro-ep": hydro, "credit-risk": credit, polygonArea };
})();
