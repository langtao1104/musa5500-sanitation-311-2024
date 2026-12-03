/* Local, dependency-light explorer for the exported 2024 tract analysis. */
(() => {
  "use strict";
  const assetRoot = new URL(".", document.currentScript.src);
  const byId = (id) => document.getElementById(id);
  const chart = byId("map-chart");
  if (!chart) return;
  const categoryNames = {
    trash_recycling: "Trash and recycling",
    illegal_dumping: "Illegal dumping",
    sanitation_violation: "Sanitation violations"
  };
  const state = { measure: "count", category: "illegal_dumping", minimum: 30, selected: null };
  const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
  const decimal = new Intl.NumberFormat("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const percentage = new Intl.NumberFormat("en-US", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
  let features = [];
  let metadata;
  let specs;
  let view;
  let renderSequence = 0;
  let resizeTimer;
  let previousWidth = 0;
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
  const valid = (value) => value !== null && value !== undefined && Number.isFinite(Number(value));
  const formatShare = (value) => valid(value) ? percentage.format(value) : "N/A";
  const key = () => state.measure === "share" ? state.category : state.measure;
  const valueField = () => state.measure === "count" ? "request_count" : state.measure === "density" ? "requests_per_km2" : `${state.category}_share`;
  const displayValue = (value) => state.measure === "count" ? integer.format(value) : state.measure === "density" ? decimal.format(value) : formatShare(value);
  const eligible = (feature) => feature.properties.request_count >= state.minimum && valid(feature.properties[`${state.category}_share`]);
  const heading = () => state.measure === "count" ? "Total sanitation requests" : state.measure === "density" ? "Requests per km² of land" : `${categoryNames[state.category]} share`;

  function updateLegend() {
    const palette = metadata.palette;
    if (state.measure === "share") {
      byId("map-legend").innerHTML = `<div class="legend-title">${escapeHtml(categoryNames[state.category])} · share of tract requests</div><div class="legend-gradient" style="height:12px;border-radius:4px;background:linear-gradient(to right,${palette.join(",")});"></div><div class="legend-endpoints" style="display:flex;justify-content:space-between;"><span>0%</span><span>50%</span><span>100%</span></div><div class="legend-small-sample"><span class="legend-swatch" style="display:inline-block;width:14px;height:14px;background:#dfe5e4;margin-right:6px;"></span>Fewer than ${integer.format(state.minimum)} requests (share masked)</div>`;
    } else {
      const bounds = metadata.bounds[state.measure];
      const bins = palette.map((color, index) => `<div class="legend-bin"><span class="legend-swatch" style="display:block;height:12px;background:${color};"></span><span>${decimal.format(bounds[index])}–${decimal.format(bounds[index + 1])}</span></div>`).join("");
      byId("map-legend").innerHTML = `<div class="legend-title">${state.measure === "count" ? "Requests" : "Requests / km² of land"} · 5 Quantiles</div><div class="legend-bins" style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;">${bins}</div><p class="map-note">Legend bounds are rounded; map classes use the unrounded breaks.</p>`;
    }
  }

  function updateDetails() {
    const feature = features.find((item) => item.properties.GEOID === state.selected);
    if (!feature) return;
    const tract = feature.properties;
    const rawValue = tract[valueField()];
    byId("tract-select").value = state.selected;
    byId("tract-heading").textContent = `Tract ${tract.NAME}`;
    const unit = state.measure === "count" ? "total requests" : state.measure === "density" ? "requests per km² of land" : `${categoryNames[state.category].toLowerCase()} share`;
    const warning = state.measure === "share" && !eligible(feature) ? `<p class="tract-sample-note">Below the ${integer.format(state.minimum)}-request display minimum. Raw values remain available here.</p>` : "";
    const categories = Object.entries(categoryNames).map(([category, label]) => `<tr><th scope="row">${label}</th><td>${integer.format(tract[`${category}_count`])}</td><td>${formatShare(tract[`${category}_share`])}</td></tr>`).join("");
    byId("tract-details").innerHTML = `<div class="tract-primary"><span class="tract-value">${valid(rawValue) ? displayValue(rawValue) : "N/A"}</span><span class="tract-unit">${escapeHtml(unit)}</span></div>${warning}<dl class="tract-summary"><div><dt>Total requests</dt><dd>${integer.format(tract.request_count)}</dd></div><div><dt>Requests / km² of land</dt><dd>${decimal.format(tract.requests_per_km2)}</dd></div></dl><table class="tract-category-table"><caption>Category mix</caption><thead><tr><th scope="col">Category</th><th scope="col">Count</th><th scope="col">Share</th></tr></thead><tbody>${categories}</tbody></table><p class="map-note">GEOID ${escapeHtml(tract.GEOID)} · Land area ${decimal.format(tract.land_area_km2)} km²</p>`;
  }

  function updateRankings() {
    const field = valueField();
    const sample = state.measure === "share" ? features.filter(eligible) : features;
    const ranking = [...sample].filter((feature) => valid(feature.properties[field])).sort((left, right) => Number(right.properties[field]) - Number(left.properties[field]) || left.properties.GEOID.localeCompare(right.properties.GEOID)).slice(0, 5);
    byId("ranking-heading").textContent = state.measure === "share" ? `Top 5 by ${categoryNames[state.category].toLowerCase()} share` : state.measure === "density" ? "Top 5 by land-area density" : "Top 5 by total requests";
    byId("ranking-note").textContent = state.measure === "share" ? `${integer.format(sample.length)} eligible tracts · at least ${integer.format(state.minimum)} requests` : `All ${integer.format(features.length)} tracts`;
    byId("ranking-value-heading").textContent = state.measure === "share" ? "Share" : state.measure === "density" ? "Requests / km²" : "Requests";
    byId("ranking-body").innerHTML = ranking.length ? ranking.map((feature) => `<tr${feature.properties.GEOID === state.selected ? ' class="is-selected"' : ""}><td><button type="button" class="tract-rank-button" data-geoid="${escapeHtml(feature.properties.GEOID)}">Tract ${escapeHtml(feature.properties.NAME)}</button></td><td>${displayValue(feature.properties[field])}</td></tr>`).join("") : '<tr><td colspan="2">No tracts meet this minimum.</td></tr>';
  }

  function updateText() {
    const shares = state.measure === "share";
    byId("category-select").disabled = !shares;
    byId("minimum-requests").disabled = !shares;
    byId("map-title").textContent = heading();
    const count = features.filter(eligible).length;
    byId("map-status").textContent = shares ? `${integer.format(count)} of ${integer.format(features.length)} tracts colored · minimum ${integer.format(state.minimum)} requests · ${integer.format(features.length - count)} tracts shown in gray` : `${integer.format(features.length)} tracts · ${integer.format(metadata.matched_requests)} matched requests · full 2024 sample`;
    updateLegend();
    updateDetails();
    updateRankings();
  }

  function showFailure(error) {
    console.error("Map explorer:", error);
    byId("map-status").textContent = "The interactive map could not load. Use the static overview and linked figures below.";
    byId("map-fallback").hidden = false;
    chart.hidden = true;
  }

  async function renderMap() {
    const sequence = ++renderSequence;
    const width = Math.max(260, Math.floor(chart.parentElement.clientWidth - 48));
    previousWidth = width;
    const spec = JSON.parse(JSON.stringify(specs[key()]));
    const localFeatures = features.map((feature) => ({ ...feature, properties: { ...feature.properties, share_eligible: feature.properties.request_count >= state.minimum, share_note: feature.properties.request_count >= state.minimum ? `Share colored: at least ${state.minimum} requests.` : `Share masked: fewer than ${state.minimum} requests.` } }));
    spec.width = width;
    spec.height = Math.max(430, Math.min(680, Math.round(width * 0.86)));
    spec.padding = 12;
    spec.datasets = { tracts: localFeatures };
    spec.encoding.stroke = { condition: { test: `datum.properties.GEOID === ${JSON.stringify(state.selected)}`, value: "#b66b31" }, value: "#ffffff" };
    spec.encoding.strokeWidth = { condition: { test: `datum.properties.GEOID === ${JSON.stringify(state.selected)}`, value: 2.5 }, value: 0.5 };
    try {
      if (typeof window.vegaEmbed !== "function") throw new Error("Local Vega libraries are unavailable.");
      if (view) { view.finalize(); view = null; }
      chart.hidden = false;
      const embedded = await window.vegaEmbed(chart, spec, { renderer: "svg", actions: false, defaultStyle: false });
      if (sequence !== renderSequence) { embedded.view.finalize(); return; }
      view = embedded.view;
      view.addEventListener("click", (_event, item) => {
        const datum = item && item.datum;
        const geoid = datum && datum.properties && datum.properties.GEOID;
        if (geoid && geoid !== state.selected) selectTract(geoid);
      });
      byId("map-fallback").hidden = true;
    } catch (error) {
      if (sequence === renderSequence) showFailure(error);
    }
  }

  function selectTract(geoid) {
    if (!features.some((feature) => feature.properties.GEOID === geoid)) return;
    state.selected = geoid;
    updateDetails();
    updateRankings();
    renderMap();
  }

  async function initialize() {
    try {
      const responses = await Promise.all(["map-data.json", "map-specs.json", "map-metadata.json"].map(async (name) => {
        const response = await fetch(new URL(name, assetRoot));
        if (!response.ok) throw new Error(`Unable to load ${name}: ${response.status}`);
        return response.json();
      }));
      features = responses[0].features;
      specs = responses[1];
      metadata = responses[2];
      state.selected = (features.find((feature) => feature.properties.NAME === "161") || features[0]).properties.GEOID;
      const sorted = [...features].sort((left, right) => Number(left.properties.NAME) - Number(right.properties.NAME));
      byId("tract-select").innerHTML = sorted.map((feature) => `<option value="${escapeHtml(feature.properties.GEOID)}">Tract ${escapeHtml(feature.properties.NAME)}</option>`).join("");
      byId("tract-select").disabled = false;
      byId("tract-select").addEventListener("change", (event) => selectTract(event.target.value));
      document.querySelectorAll('input[name="measure"]').forEach((input) => input.addEventListener("change", (event) => {
        state.measure = event.target.value;
        updateText();
        renderMap();
      }));
      byId("category-select").addEventListener("change", (event) => {
        state.category = event.target.value;
        updateText();
        renderMap();
      });
      byId("minimum-requests").addEventListener("input", (event) => {
        const value = Number(event.target.value);
        state.minimum = Math.max(1, Math.min(900, Math.round(Number.isFinite(value) ? value : 30)));
        event.target.value = state.minimum;
        updateText();
        renderMap();
      });
      byId("ranking-body").addEventListener("click", (event) => {
        const button = event.target.closest("button[data-geoid]");
        if (button) selectTract(button.dataset.geoid);
      });
      updateText();
      await renderMap();
      const resize = () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
          const nextWidth = Math.max(260, Math.floor(chart.parentElement.clientWidth - 48));
          if (Math.abs(nextWidth - previousWidth) > 3) renderMap();
        }, 150);
      };
      if (typeof ResizeObserver === "function") new ResizeObserver(resize).observe(chart.parentElement);
      else window.addEventListener("resize", resize);
    } catch (error) { showFailure(error); }
  }
  initialize();
})();
