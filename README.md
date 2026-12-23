# EcoFin Risk & dMRV Underwriting Workbench · v1.1.0

[Live demo](https://chengqing198-lang.github.io/ecofin-risk-dmrv-workbench/) · [Portfolio](https://chengqing198-lang.github.io/) · [Benchmark data](data/audited_benchmarks.json) · [MIT license](LICENSE)

**How much risk survives measurement, contract terms and a climate shock?** A forest’s apparent precision can disappear once nearby pixels share errors. A water utility can balance its annual supply and still incur severe seasonal losses. A borrower with adequate EBITDA can lose debt capacity after carbon and physical costs.

The workbench turns these questions into reproducible underwriting scenarios and historical replays. Use the browser locally by opening [docs/index.html](docs/index.html). It needs no server, login, build step, CDN or external data fetch. **Export JSON** saves the selected inputs, version, results and UTC timestamp. Uploaded coordinates stay in the browser and appear in the exported file.

| Desk | First experiment | Decision output |
| --- | --- | --- |
| [Carbon dMRV](https://chengqing198-lang.github.io/ecofin-risk-dmrv-workbench/#carbon) | Select the 100,000 ha jurisdiction, then apply a point on the monitoring frontier. | Eligible tonnes, buffer, five-year NPV and reversal tails |
| [Drought treaty](https://chengqing198-lang.github.io/ecofin-risk-dmrv-workbench/#hydro-ep) | Shift tolerance from ±3% to ±4%, then increase attachment. | Metering value, gross and ceded EP, risk-loaded premium |
| [Corporate credit](https://chengqing198-lang.github.io/ecofin-risk-dmrv-workbench/#credit-risk) | Hold the borrower fixed and switch to Delayed Transition. | DD, PD, collateral haircut, LGD, ECL change and Climate VaR |
| [Historical replays](https://chengqing198-lang.github.io/ecofin-risk-dmrv-workbench/#historical-backtest) | Switch between fire, water and forest events, then change one assumption. | Buffer shortfall, meter rejections, coverage gaps and placebo flags |

The reference cohorts support research comparisons. Project cash flows, treaty parameters and borrower shocks are illustrative. Actual issuance, insurance quotes and credit decisions require independent validation.

## Quickstart

Python 3.10+ from the repository root. Use a fresh virtual environment. The core install is `python -m pip install .`. For the dashboard, API and tests together, run the following commands.

```bash
python -m pip install -e ".[dashboard,api,test]"
ecofin carbon --params '{"area_ha":100000,"plots":12,"standard":"ART-TREES","ca":true}'
ecofin hydro-ep --params '{"attachment":2000000,"limit":8000000,"years":100000,"seed":42}'
ecofin credit-risk --params '{"scenario":"Delayed Transition","hedge":0.25}'
ecofin historical-backtest --params '{"case":"carb_2020_2021","fire_frequency_multiplier":1.5,"spatial_buffer_surcharge_pct":1}'
ecofin historical-backtest --params '{"case":"water_oot_2022","meter_tolerance_pct":5,"consecutive_trigger_days":3,"dual_chloride_trigger":true}'
ecofin historical-backtest --params '{"case":"eudr_vm0047","plantation_contamination_pct":25,"calibration_mode":"m4_4plot"}'
python -m pytest -q
```

Use `--file inputs.json` for a JSON parameter object, including the `inputs` field extracted from a tear sheet. The examples use POSIX shell quoting. All four commands accept defaults without flags. Dollar inputs are absolute amounts. Rates use fractions except `swath`, `tolerance` and fields ending in `_pct`, which use percentage points.

Run each interface in its own terminal.

```bash
python -m streamlit run app/streamlit_app.py
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Open [Streamlit](http://localhost:8501/) or [OpenAPI](http://127.0.0.1:8000/docs). POST a JSON object to `/underwrite/carbon`, `/underwrite/hydro-ep`, `/underwrite/credit-risk` or `/underwrite/historical-backtest`. An empty object selects defaults. Invalid fields produce HTTP 422. The API caps simulation at 100,000 years per call. Keep it on loopback unless a gateway provides access controls and request limits.

```bash
curl -X POST http://127.0.0.1:8000/underwrite/hydro-ep -H 'Content-Type: application/json' -d '{"dor":0.75,"tolerance":4}'
```

## Architecture

- [Python package](src/ecofin_workbench) exposes pure model functions, a pandas year loss table and the shared CLI report envelope. [FastAPI](app/api.py) validates strict request models. [Streamlit](app/streamlit_app.py) calls the same report functions.
- [Browser engine](docs/engine.js) implements the analytical path in JavaScript. [Charts](docs/app.js) and [controls](docs/controls.js) use native SVG and HTML. Browser parity tests compare nested outputs with Python, including alternative kernels and pricing loads.
- [Scenario parameters](src/ecofin_workbench/scenarios.json) separate editable assumptions from [research values and source checksums](data/audited_benchmarks.json). Run `python sync_data.py` to mirror the benchmark and [historical snapshots](data/historical_backtests.json) into the package and generate `docs/data.js` with both datasets and the configuration. The wheel includes all three JSON files.
- [CI](.github/workflows/ci.yml) runs the Python, Node and browser checks. For GitHub Pages, publish the `/docs` folder from `main`. Relative paths support project subdirectories and offline use.

## Mathematical core

### 1 · Forest carbon and monitoring

For dry biomass density $B$, wood-density factor $f$, area $A$ in hectares, growth $g$ and mortality $m$, annual gross sink volume is

$$Q = A [Bf(g-m)]_+ \\times 0.47 \\times 44/12.$$

Signed flux is retained separately. This gross sink proxy excludes additionality tests, baseline emissions, leakage, soil carbon and project operating expenses. A valid longitude–latitude GeoJSON Polygon or Feature overrides area. Spherical trapezoids subtract holes and use the short antimeridian arc. Supply valid, simple rings. The calculator checks closure and coordinates but does not repair topology or provide cadastral precision.

For $N$ one-hectare pixels, a component's mean variance is $s^2[N^{-1}+(1-N^{-1})\\bar\\rho]$. A 32 × 32 midpoint rule integrates pair correlation over an equal-area square using the triangular density of coordinate differences. The kernels use $u=d/r$, with $e^{-u}$ or $1-1.5u+0.5u^3$ for $u<1$ and zero beyond the spherical range. The exponential interprets the supplied range as an e-folding distance. The diagonal remains exact as range tends to zero. Independent growth and mortality components use relative SDs 0.18 and 0.32. Divide combined variance by $1+0.5n+0.045s$ for $n$ stratified plots and $s$ swath percentage points.

The desk deducts $\\min(1,k[1.645\\,SE-t]_+)$ from gross volume, then sets aside buffer fraction $b$. These adjustable profiles are **illustrative approximations**. They do not implement registry approval or project-specific risk assessments.

| Profile | Tolerance t | Slope k | Buffer b |
| --- | ---: | ---: | ---: |
| Verra VM0047 | 10% | 1.00 | 15% |
| ART-TREES | 15% | 0.75 | 20% |
| China CCER | 10% | 0.85 | 10% |
| CARB | 5% | 1.10 | 18% |

The Article 6.2 CA switch models **voluntary** 2% OMGE and 5% adaptation share-of-proceeds reserves on the same post-buffer base, leaving 93%. A corresponding adjustment alone does not impose these rates. See the [UNFCCC comparison of Articles 6.2 and 6.4](https://unfccc.int/sites/default/files/resource/eng_Day03_Session%201_Introduction%20to%20Art6.4.pdf). The assumed [ICVCM CCP label](https://icvcm.org/core-carbon-principles/) adds 8% of base price. Our [CORSIA](https://www.icao.int/sites/default/files/environmental-protection/CORSIA/CORSIA-FAQ.html) buyer requires CA and adds 4%. Verify program, category, vintage and authorization separately.

Monitoring costs $1,500 per plot plus $0.25/ha and $0.12/ha per swath point. NPV discounts five equal annual receipts at 8% and deducts upfront monitoring spend. ENGS is incremental NPV relative to zero plots and swath, divided by the five-year annuity factor. The frontier minimizes cost and relative SE over the disclosed finite design grid, including the user's selection. The optimizer chooses the frontier point with greatest NPV.

### 2 · OASIS-LMF-style loss analytics

Three independent seasonal windows each have a no-event state and 16 nonuniform exponential severity strata. The exact discrete YLT enumerates $17^3=4,913$ states with product weights. Set `years > 0` to sample the same catalogue with a reproducible NumPy seed. The browser combines permutations with identical losses. This standalone model uses no external catastrophe simulator.

For event losses $X_i$, OEP at loss $x$ is $P(\\max_i X_i>x)$ and AEP is $P(\\sum_i X_i>x)$. Curves show inverse losses for return periods 2–1,000 years. AAL is the weighted mean annual sum. PML uses the aggregate 99th and 99.6th percentiles. TVaR averages exactly the upper 1% probability mass, splitting ties at the quantile.

Each occurrence pays $c\\min(L,[X-a]_+)$ with share $c$, limit $L$, attachment $a$ and full reinstatement. SD pricing adds load times annual SD to the mean. Wang pricing integrates $\\Phi(\\Phi^{-1}(S(x))+\\lambda)$ over the loss axis, using the annual survival function $S$ and load $\\lambda$.

- **Drought.** For bin blindness $d$, GMS $h$, regulation ratio $R$ and exposure $E$, event probability is $0.16+0.26d$ and severity scale is $E(0.15+0.32h)/(1+1.35R)$. Cap severity at exposure before subtracting the shortage threshold times exposure. These coefficients are scenario choices. The 0.85–1.15 aridity bin supplies demand-specific anchors.
- **Meters.** Net information value subtracts annual W4/W5 costs of $8,400/$29,000. Avoidable loss is 8% of AAL for R_W1 and 55% for R_W3. W4 uses the monthly contraction proxy, as does W5 under R_W1. W5 uses 96% under R_W3. The ±3% to ±4% change affects information, leaving physical losses unchanged.
- **Reversal.** Per-window probability is 6.5%, severity scale is 9.2% of stock value and per-event loss is capped at that value. The stock protection layer attaches at the profile's buffer fraction with a 30% limit and 90% share. This stock stress is separate from annual issuance reserves. Independent windows omit multi-year depletion and clustered hazards.

### 3 · Corporate climate stress

[NGFS scenario narratives](https://www.ngfs.net/ngfs-scenarios-portal/explore/) guide the scenario names. The model uses transparent local shocks instead of downloaded NGFS pathways.

| Narrative | USD/tCO₂e | Physical AAL multiplier |
| --- | ---: | ---: |
| Net Zero 2050 | 110 | 1.20 |
| Delayed Transition | 165 | 1.65 |
| Current Policies | 30 | 2.80 |

Unhedged FLAG emissions times price plus scaled physical AAL gives shock $H$. The hedge assumes prepaid coverage. With positive EBITDA $B$, stressed assets are $V'=V\\exp[-\\min(20,0.55H/B)]$. For debt face $D$, asset volatility $\\sigma$ and 3% drift, one-year structural default risk is

$$DD=\\frac{\\ln(V'/D)+0.03-\\sigma^2/2}{\\sigma},\\qquad PD=\\Phi(-DD).$$

Physical haircut $h$ is four times scaled AAL divided by original assets, capped at 90%. $LGD=1-0.65(1-h)$ and $ECL=D\\cdot PD\\cdot LGD$. Delta ECL in basis points equals 10,000 times incremental ECL divided by debt. **Climate VaR (CVaR)** here means the positive debt shortfall against the haircut-adjusted first percentile of terminal lognormal asset value. Expected shortfall is reported separately as TVaR in the treaty model.

## Historical replays

Open **Historical replays** in the browser or Streamlit. The SDK returns the same results as `EcoEngine["historical-backtest"](inputs)`. Use `report("historical-backtest", **inputs)` from `ecofin_workbench.cli` for the versioned envelope. Read the case-specific `boundary` before interpreting the results.

```python
from ecofin_workbench.historical_backtests import historical_backtest

result = historical_backtest("water_oot_2022", meter_tolerance_pct=2)
assert result["rejected_months"] == [2, 3, 4, 5, 6, 7, 8, 9, 11]
assert result["flow_gap_days"] == 3
```

| Case | Parameters and bounds | Reference settings |
| --- | --- | --- |
| `carb_2020_2021` (default) | `fire_frequency_multiplier` 1–4, `spatial_buffer_surcharge_pct` 0–100 | 1×, 0 extra percentage points |
| `water_oot_2022` | `meter_tolerance_pct` 1–5, `consecutive_trigger_days` integer 3–14, `dual_chloride_trigger` boolean | ±2%, 7 days, off |
| `eudr_vm0047` | `plantation_contamination_pct` 0–50, `calibration_mode` either `uncalibrated_gedi` or `m4_4plot` | 25%, M4 with the four-plot portfolio scenario |

### Case 1 · CARB wildfire buffer, 2020–21

The 2019 freeze includes 85 projects and 120,648,473 gross credits. Three later retirements tied to these fire seasons total 4,539,523. Colville includes mixed losses and the Warm Springs debit remains unknown. The 276,867 paid in 2020–21 relates to a 2018 fire. Against the reconstructed allocation of 3,655,111.5746 credits, the three later debits leave an estimated shortfall of 884,411.4254. The data do not establish exhaustion of the pooled account.

The surcharge adds percentage points of frozen gross to the allocation, capped at gross. Coverage equals that reserve divided by the fixed debits. A separate stress calculation multiplies required credits, annual mean loss and the rare-event exceedance probability by the frequency factor, capping probability at one. This linear approximation leaves the empirical curves unchanged. For independent, 714.5 km Gaussian and 714.5 km Student-t4 models, the original two-year exceedance probabilities are 0.296%, 0.417% and 0.474%. The snapshot retains exact selected ranks from the 200,000-draw annual AEP and OEP curves, the window tests and sensitivity runs.

### Case 3 · ResOpsUS and the 2022 Qiantang drought

In 2,897 held-out dam-years across 180 dams, monthly aggregation hid 97,956 short days. The daily-service router gained $171,656.99 per dam per year against fixed W5. Fixed W4 earned more on average. Of 14 small dams, five had positive savings below the W5 fee. The Western table ranks one 2012–16 peak per dam by daily payout among years meeting annual volume with at least 30 short days. Ties favor more short days, then the earlier year.

The Hangzhou replay compares the seeded monthly meter to modeled raw intake using inclusive bounds. Rejections fall from 9/12 at ±2% to 0/12 at ±5%. Daily gaps use the 2015–21 calendar-month inflow P30. Runs cross month boundaries and reset in January. The index values each qualifying day's gap at CNY 0.10/m³, starting on the selected day. Seven days gives 65 triggers and CNY 28,390,335.24. Oct 27 reset the clock. None of Oct 28–30 qualified. The optional local rider assumes both chloride exceedance and a logged salt-related restriction on each audit date. Only the conditional gap changes. Both logs are missing, so the rider payout stays null.

### Case 2 · Xishuangbanna rubber, REDD+ and La Selva drought

The GEDI and M4 screens invert 999 and 283 of 1,529 matched pairs. Only 984 pairs had both observations by the 2020 cutoff. The retrospective comparison cannot establish parcel conversion or EUDR compliance. The calibration selector also switches a separate 52-project REDD+ proxy from GEDI (zero retained) to physics with four plots (59,383,553.10 tCO₂e, 65.32% of positive refits). Four plots were not validated as a local correction for those pairs. No issuance follows from these comparisons.

La Selva uses 11 intervals after a 2007 freeze, nine untreated plots per arm and a fixed young-rubber trend of 8.675 Mg/ha/year. Annual gaps compare project growth with static, natural or mixed growth using 0.47 × 44/12. The cumulative test mixes control slopes with the rubber trend at weight w and scales control SE by 1 − w. Absolute slope difference divided by the root sum of squared arm SEs triggers at 1.96. The clean series has zero flags. At 25% contamination nine endpoints trigger. These endpoints overlap and cannot identify drought causality or a population false-positive rate.

### Rebuilding the historical snapshot

The committed snapshot works offline. With the original study directories available, run `python data/import_history.py PATH_TO_STUDY_ROOT` followed by `python sync_data.py`. The importer reads each report, metrics JSON and selected CSVs, including the supplementary Hangzhou daily series, Western dam-years and REDD+ project rows. It records SHA-256 digests by filename. The 2022 daily gaps preserve run timing that monthly totals cannot recover. No study files are written.

## Benchmark audit trail

The supplied research synthesis, DOI inventory and table extracts underpin these checks. Links pair version-specific preprints and replication packages from the inventory. No private source tables are distributed.

| Research anchor | Reference result | Zenodo |
| --- | --- | --- |
| Xishuangbanna | 1,529 matched pairs. GEDI rainforest/rubber 0.927×, corrected 1.437×. Bubeng 339.20 vs 339.79 Mg/ha. | [Paper 6](https://doi.org/10.5281/zenodo.25444061) · [Software](https://doi.org/10.5281/zenodo.25380924) |
| Flux | 395 distinct 2° blocks. Mortality 714.5 km, growth 304.0 km. Reported 100k-ha RMSE inflation 260.6× uses the original study support. | [Paper 11](https://doi.org/10.5281/zenodo.25444105) · [Software](https://doi.org/10.5281/zenodo.25381900) |
| Caravan | 2,478 basins across five global aridity bins. Flat to seasonal GMS 18.3% → 36.5%. | [Paper 1B](https://doi.org/10.5281/zenodo.25443169) · [Software](https://doi.org/10.5281/zenodo.25379612) |
| Qiandao Lake–Hangzhou | Drought surplus erosion 8.20%–26.80%. Monthly contraction drops from 83.33% to 33.33%. | [Paper 1A](https://doi.org/10.5281/zenodo.25443331) · [Software](https://doi.org/10.5281/zenodo.25378971) |

- **M2** compares 180 dams under R_W1 → R_W3. W4/W5 rankings reversed for 177. Exactly 163 switched from W4 to W5 across the full menu. This cohort is distinct from the Hangzhou twin.
- **M3 / M4** show LOSO-57 stratified four-plot RMSE of 91.11 vs 97.37 Mg/ha without calibration. Unconditional transfer passed 0/82 checks. Homogeneous pooling changes simulated cycle spending from $120.25/ha at 50 ha to $12.25/ha at 500 ha. The 1,000 ha preset is an extrapolation.
- **Evidence limits.** The requested 90.5% pooled drought-blindness figure is tagged as supplied context and excluded from calibration. Bin medians cannot recover a pooled median. The square-area model does not force the published 260.6× inflation. Temperate IFM, borrower details and individual treaty terms are scenarios, not observed contracts.

## Verification

With the original private inputs, run `python data/verify_sources.py SYNTHESIS.md DOI.md TABLES_DIR PHASE.csv` to recheck hashes, DOI strings and cohort statistics without writing to the inputs.

Install Node 20+ to include the JavaScript parity test. Install the API and dashboard extras for endpoint and Streamlit tests. Run the optional local browser checks with the following commands.

```bash
python -m pip install playwright
python -m playwright install chromium --only-shell
python tests/browser_smoke.py
```

The suite checks spatial limits, conservation, tail ordering, discrete quantiles, layer bounds, Monte Carlo convergence, stress monotonicity, finite JSON, schema validation and preset parity. Browser checks cover all tabs, geometry errors, exports and widths from 360 to 1,440 pixels.

Copyright © 2026 Chenchen Wang. Released under the [MIT License](LICENSE).
