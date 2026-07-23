"use strict";

const API = "";
let metersPage = 1;
let metersTotalPages = 1;
let metersQuery = "";
let metersStatus = "";
let metersPhase = "";
let metersSearchTimer = null;

let chartStatus = null, chartPhase = null, chartMake = null;
let chartConsKwh = null, chartConsVolt = null;

let leafletMap = null;
let leafletMarkers = null;

let cachedHierarchy = null;
let cachedBulkMeters = null;

const views = {
  overview: { el: document.getElementById("view-overview"), title: "Overview" },
  meters:   { el: document.getElementById("view-meters"),   title: "Meters" },
  consumption: { el: document.getElementById("view-consumption"), title: "Consumption" },
  hierarchy:{ el: document.getElementById("view-hierarchy"),title: "Network Hierarchy" },
  map:      { el: document.getElementById("view-map"),      title: "Meter Map" },
};

function switchView(name) {
  Object.entries(views).forEach(([k, v]) => {
    v.el.classList.toggle("active", k === name);
  });
  document.querySelectorAll(".nav-item").forEach(el => {
    el.classList.toggle("active", el.dataset.view === name);
  });
  document.getElementById("page-title").textContent = views[name]?.title || name;

  if (name === "overview") loadOverview();
  if (name === "meters")   loadMeters();
  if (name === "hierarchy") loadHierarchy();
  if (name === "map")      loadMap();
}

document.querySelectorAll(".nav-item").forEach(el => {
  el.addEventListener("click", e => {
    e.preventDefault();
    switchView(el.dataset.view);
    document.getElementById("sidebar").classList.remove("open");
  });
});

document.getElementById("menu-toggle").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("open");
});

document.addEventListener("click", e => {
  const sidebar = document.getElementById("sidebar");
  const toggle = document.getElementById("menu-toggle");
  if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && e.target !== toggle) {
    sidebar.classList.remove("open");
  }
});

async function apiFetch(path) {
  const res = await fetch(API + path);
  if (!res.ok) throw new Error(`API error ${res.status} on ${path}`);
  return res.json();
}

function statusBadge(status) {
  const map = {
    "active":         "badge-active",
    "decommissioned": "badge-decommissioned",
    "faulty":         "badge-faulty",
  };
  const cls = map[(status || "").toLowerCase()] || "badge-default";
  return `<span class="badge ${cls}">${status}</span>`;
}

function destroyChart(chart) {
  if (chart) { chart.destroy(); return null; }
  return null;
}

let overviewLoaded = false;

async function loadOverview() {
  if (overviewLoaded) return;
  overviewLoaded = true;
  try {
    const data = await apiFetch("/api/v1/analytics/summary");

    document.getElementById("kpi-total").textContent  = data.total_meters.toLocaleString();
    document.getElementById("kpi-dts").textContent    = data.total_dts.toLocaleString();
    document.getElementById("kpi-zones").textContent  = data.total_zones.toLocaleString();

    const active = data.by_status.find(s => s.status.toLowerCase() === "active");
    document.getElementById("kpi-active").textContent = active ? active.count.toLocaleString() : "—";

    renderStatusChart(data.by_status);
    renderPhaseChart(data.by_phase);
    renderMakeChart(data.by_make);
  } catch (e) {
    console.error("Overview load failed:", e);
  }
}

const PALETTE = [
  "#7c3aed","#3b82f6","#06b6d4","#10b981","#f59e0b",
  "#ef4444","#8b5cf6","#ec4899","#14b8a6","#f97316"
];

function makeChart(canvasId, type, labels, data, opts = {}) {
  const ctx = document.getElementById(canvasId).getContext("2d");
  return new Chart(ctx, {
    type,
    data: {
      labels,
      datasets: [{
        data,
        backgroundColor: PALETTE.slice(0, data.length),
        borderWidth: 0,
        ...opts.datasetOpts,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "bottom",
          labels: { color: "#94a3b8", font: { family: "Inter", size: 11 }, padding: 10, boxWidth: 12 },
        },
        tooltip: {
          backgroundColor: "#1a2236",
          titleColor: "#f1f5f9",
          bodyColor: "#94a3b8",
          borderColor: "rgba(255,255,255,0.1)",
          borderWidth: 1,
        },
      },
      ...opts.chartOpts,
    },
  });
}

function renderStatusChart(data) {
  chartStatus = destroyChart(chartStatus);
  chartStatus = makeChart("chart-status", "doughnut",
    data.map(d => d.status),
    data.map(d => d.count),
    { chartOpts: { cutout: "65%" } }
  );
}

function renderPhaseChart(data) {
  chartPhase = destroyChart(chartPhase);
  chartPhase = makeChart("chart-phase", "pie",
    data.map(d => d.phase_type),
    data.map(d => d.count),
  );
}

function renderMakeChart(data) {
  chartMake = destroyChart(chartMake);
  const top = data.slice(0, 6);
  chartMake = makeChart("chart-make", "bar",
    top.map(d => d.make),
    top.map(d => d.count),
    {
      datasetOpts: {
        backgroundColor: PALETTE.slice(0, top.length),
        borderRadius: 6,
        maxBarThickness: 40,
      },
      chartOpts: {
        indexAxis: "y",
        plugins: {
          legend: { display: false },
          tooltip: { backgroundColor: "#1a2236", titleColor: "#f1f5f9", bodyColor: "#94a3b8", borderColor: "rgba(255,255,255,.1)", borderWidth: 1 },
        },
        scales: {
          x: { ticks: { color: "#475569" }, grid: { color: "rgba(255,255,255,.05)" } },
          y: { ticks: { color: "#94a3b8", font: { size: 11 } }, grid: { display: false } },
        },
      },
    }
  );
}

async function loadMeters() {
  const tbody = document.getElementById("meters-tbody");
  tbody.innerHTML = `<tr><td colspan="7" class="loading-row">Loading…</td></tr>`;

  const params = new URLSearchParams({
    page: metersPage,
    page_size: 20,
    ...(metersQuery  ? { q: metersQuery }       : {}),
    ...(metersStatus ? { status: metersStatus } : {}),
    ...(metersPhase  ? { phase: metersPhase }   : {}),
  });

  try {
    const data = await apiFetch(`/api/v1/meters?${params}`);
    metersTotalPages = Math.max(1, Math.ceil(data.total / 20));
    renderMetersTable(data.data);
    document.getElementById("page-info").textContent =
      `Page ${data.page} of ${metersTotalPages}  (${data.total} meters)`;
    document.getElementById("prev-page").disabled = metersPage <= 1;
    document.getElementById("next-page").disabled = metersPage >= metersTotalPages;
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="7" class="loading-row">Error loading meters.</td></tr>`;
  }
}

function renderMetersTable(meters) {
  const tbody = document.getElementById("meters-tbody");
  if (!meters.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="loading-row">No meters found.</td></tr>`;
    return;
  }
  tbody.innerHTML = meters.map(m => `
    <tr>
      <td style="font-weight:600;color:#f1f5f9">${m.meter_id}</td>
      <td>${m.serial_no}</td>
      <td>${m.make}</td>
      <td>${m.phase_type}</td>
      <td>${statusBadge(m.install_status)}</td>
      <td><code style="font-size:.75rem;color:#94a3b8">${m.dt_code}</code></td>
      <td>
        <button class="btn-action" onclick="openMeterModal('${m.meter_id}')">View</button>
      </td>
    </tr>`).join("");
}

document.getElementById("meter-search").addEventListener("input", e => {
  clearTimeout(metersSearchTimer);
  metersSearchTimer = setTimeout(() => {
    metersQuery = e.target.value.trim();
    metersPage = 1;
    loadMeters();
  }, 300);
});
document.getElementById("filter-status").addEventListener("change", e => { metersStatus = e.target.value; metersPage = 1; loadMeters(); });
document.getElementById("filter-phase").addEventListener("change",  e => { metersPhase  = e.target.value; metersPage = 1; loadMeters(); });
document.getElementById("prev-page").addEventListener("click", () => { if (metersPage > 1) { metersPage--; loadMeters(); } });
document.getElementById("next-page").addEventListener("click", () => { if (metersPage < metersTotalPages) { metersPage++; loadMeters(); } });

async function openMeterModal(meterId) {
  document.getElementById("modal-backdrop").style.display = "flex";
  document.getElementById("modal-title").textContent = `Meter — ${meterId}`;
  document.getElementById("modal-body").innerHTML = `<div style="grid-column:1/-1;color:#94a3b8;text-align:center;padding:2rem">Loading…</div>`;

  try {
    const m = await apiFetch(`/api/v1/meters/${meterId}`);
    const h = m.hierarchy || {};

    const field = (label, value) => `
      <div class="modal-field">
        <div class="field-label">${label}</div>
        <div class="field-value">${value || "—"}</div>
      </div>`;

    const hierarchyRows = [
      ["Zone",        h.zone?.name        || "—"],
      ["Circle",      h.circle?.name      || "—"],
      ["Division",    h.division?.name    || "—"],
      ["Subdivision", h.subdivision?.name || "—"],
      ["Substation",  h.substation?.name  || "—"],
      ["Feeder",      h.feeder?.name      || "—"],
      ["DT",          h.dt?.name          || "—"],
    ].map(([l, v]) => field(l, v)).join("");

    const locStr = m.location
      ? `${parseFloat(m.location.latitude).toFixed(5)}, ${parseFloat(m.location.longitude).toFixed(5)}`
      : "—";

    document.getElementById("modal-body").innerHTML = `
      ${field("Meter ID",      m.meter_id)}
      ${field("Serial No",     m.serial_no)}
      ${field("Make",          m.make)}
      ${field("Phase Type",    m.phase_type)}
      ${field("Status",        m.install_status)}
      ${field("Install Type",  m.install_type)}
      ${field("Build",         m.build)}
      ${field("DT Code",       m.dt_code)}
      ${field("Coordinates",   locStr)}
      <div class="modal-section"><h3>Network Hierarchy</h3></div>
      ${hierarchyRows}
      <div style="grid-column:1/-1;margin-top:1rem">
        <button class="btn-primary" onclick="switchView('consumption');document.getElementById('cons-meter-id').value='${m.meter_id}';fetchConsumption('${m.meter_id}');closeModal()">
          📈 View Consumption
        </button>
      </div>`;
  } catch (e) {
    document.getElementById("modal-body").innerHTML = `<div style="grid-column:1/-1;color:#ef4444">Failed to load meter detail.</div>`;
  }
}

function closeModal() {
  document.getElementById("modal-backdrop").style.display = "none";
}
document.getElementById("modal-close").addEventListener("click", closeModal);
document.getElementById("modal-backdrop").addEventListener("click", e => {
  if (e.target === document.getElementById("modal-backdrop")) closeModal();
});

window.openMeterModal = openMeterModal;

document.getElementById("cons-fetch-btn").addEventListener("click", () => {
  const id = document.getElementById("cons-meter-id").value.trim();
  if (id) fetchConsumption(id);
});
document.getElementById("cons-meter-id").addEventListener("keydown", e => {
  if (e.key === "Enter") document.getElementById("cons-fetch-btn").click();
});

async function fetchConsumption(meterId) {
  document.getElementById("cons-loader").style.display = "block";
  document.getElementById("cons-error").style.display = "none";
  document.getElementById("cons-content").style.display = "none";
  switchView("consumption");

  try {
    const [detail, cons] = await Promise.all([
      apiFetch(`/api/v1/meters/${meterId}`),
      apiFetch(`/api/v1/meters/${meterId}/consumption`),
    ]);

    document.getElementById("cons-loader").style.display = "none";
    document.getElementById("cons-content").style.display = "block";

    const readings = cons.readings;

    const latest = readings[readings.length - 1] || {};
    const earliest = readings[0] || {};
    const kwhs = readings.map(r => r.kwh).filter(v => v != null);

    document.getElementById("cons-meta").innerHTML = `
      <div class="cons-meta-item"><div class="label">Meter ID</div><div class="value">${meterId}</div></div>
      <div class="cons-meta-item"><div class="label">Status</div><div class="value">${detail.install_status}</div></div>
      <div class="cons-meta-item"><div class="label">Readings</div><div class="value">${readings.length}</div></div>
      <div class="cons-meta-item"><div class="label">Period</div><div class="value">${earliest.timestamp || "—"} → ${latest.timestamp || "—"}</div></div>
    `;

    chartConsKwh = destroyChart(chartConsKwh);
    const labels = readings.map(r => r.timestamp);
    const kwhVals = readings.map(r => r.kwh);
    const kwhCtx = document.getElementById("chart-consumption-kwh").getContext("2d");
    chartConsKwh = new Chart(kwhCtx, {
      type: "line",
      data: {
        labels,
        datasets: [{
          label: "kWh",
          data: kwhVals,
          borderColor: "#7c3aed",
          backgroundColor: "rgba(124,58,237,.12)",
          fill: true,
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: { backgroundColor: "#1a2236", titleColor: "#f1f5f9", bodyColor: "#94a3b8", borderColor: "rgba(255,255,255,.1)", borderWidth: 1 },
        },
        scales: {
          x: { ticks: { color: "#475569", maxTicksLimit: 10, font: { size: 10 } }, grid: { color: "rgba(255,255,255,.04)" } },
          y: { ticks: { color: "#475569" }, grid: { color: "rgba(255,255,255,.04)" } },
        },
      },
    });

    chartConsVolt = destroyChart(chartConsVolt);
    const voltVals = readings.map(r => r.volt_r);
    const voltCtx = document.getElementById("chart-consumption-volt").getContext("2d");
    chartConsVolt = new Chart(voltCtx, {
      type: "line",
      data: {
        labels,
        datasets: [{
          label: "Volt (R)",
          data: voltVals,
          borderColor: "#10b981",
          backgroundColor: "rgba(16,185,129,.08)",
          fill: true,
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: { backgroundColor: "#1a2236", titleColor: "#f1f5f9", bodyColor: "#94a3b8", borderColor: "rgba(255,255,255,.1)", borderWidth: 1 },
        },
        scales: {
          x: { ticks: { color: "#475569", maxTicksLimit: 10, font: { size: 10 } }, grid: { color: "rgba(255,255,255,.04)" } },
          y: { ticks: { color: "#475569" }, grid: { color: "rgba(255,255,255,.04)" } },
        },
      },
    });

    const tbody = document.getElementById("cons-tbody");
    tbody.innerHTML = readings.slice(-50).reverse().map(r =>
      `<tr>
        <td>${r.timestamp}</td>
        <td>${r.kwh != null ? r.kwh.toFixed(2) : "—"}</td>
        <td>${r.kvah != null ? r.kvah.toFixed(2) : "—"}</td>
        <td>${r.volt_r != null ? r.volt_r : "—"}</td>
      </tr>`
    ).join("");

  } catch (e) {
    document.getElementById("cons-loader").style.display = "none";
    document.getElementById("cons-error").style.display = "block";
    document.getElementById("cons-error").textContent = `Error: ${e.message}`;
  }
}

window.fetchConsumption = fetchConsumption;

async function loadHierarchy() {
  if (cachedHierarchy) { renderHierarchy(cachedHierarchy); return; }
  document.getElementById("hier-loader").style.display = "block";
  document.getElementById("hier-content").style.display = "none";

  try {
    const data = await apiFetch("/api/v1/hierarchy");
    cachedHierarchy = data;
    renderHierarchy(data);
  } catch (e) {
    document.getElementById("hier-loader").textContent = "Failed to load hierarchy.";
  }
}

function renderHierarchy(data) {
  document.getElementById("hier-loader").style.display = "none";
  document.getElementById("hier-content").style.display = "block";

  document.getElementById("hier-summary").innerHTML = `
    <div class="hier-badge">Zones: <strong>${data.zones.length}</strong></div>
    <div class="hier-badge">Circles: <strong>${data.zones.reduce((a,z) => a + z.circles.length, 0)}</strong></div>
    <div class="hier-badge">DTs: <strong>${data.total_dts}</strong></div>
    <div class="hier-badge">Meters: <strong>${data.total_meters}</strong></div>
  `;

  const container = document.getElementById("hier-tree");
  container.innerHTML = "";
  data.zones.forEach(zone => {
    container.appendChild(buildTreeNode(zone, "zone", 0));
  });
}

function buildTreeNode(node, type, level) {
  const el = document.createElement("div");
  el.className = "tree-zone";

  const icons = { zone:"🌐", circle:"○", division:"▦", subdivision:"▪", substation:"⚡", feeder:"🔗", dt:"🔧", meter:"🔌" };
  const icon = icons[type] || "•";

  const children = getChildren(node, type);
  const hasChildren = children.length > 0;
  const metersCount = type === "dt" ? (node.meters?.length || 0) : 0;

  const header = document.createElement("div");
  header.className = `tree-node tree-level-${level}`;
  header.innerHTML = `
    <span class="tree-expand${hasChildren ? "" : " invisible"}">${hasChildren ? "▶" : " "}</span>
    <span>${icon} ${node.name}</span>
    <span style="font-size:.7rem;color:#475569;margin-left:.5rem">(${node.code})</span>
    ${metersCount ? `<span class="tree-count">${metersCount} meters</span>` : ""}
  `;

  el.appendChild(header);

  if (hasChildren) {
    const childContainer = document.createElement("div");
    childContainer.className = "tree-children";
    childContainer.style.display = "none";

    const expand = header.querySelector(".tree-expand");
    header.addEventListener("click", () => {
      const open = childContainer.style.display !== "none";
      childContainer.style.display = open ? "none" : "block";
      expand.classList.toggle("open", !open);
    });

    const childType = nextType(type);
    children.forEach(child => {
      childContainer.appendChild(buildTreeNode(child, childType, level + 1));
    });

    if (type === "dt" && node.meters?.length) {
      const metersList = document.createElement("div");
      metersList.className = "tree-children";
      const MAX_SHOW = 8;
      node.meters.slice(0, MAX_SHOW).forEach(mid => {
        const mEl = document.createElement("div");
        mEl.className = "tree-node tree-level-meter";
        mEl.innerHTML = `<span>🔌 ${mid}</span>`;
        mEl.style.cursor = "pointer";
        mEl.addEventListener("click", e => { e.stopPropagation(); openMeterModal(mid); });
        metersList.appendChild(mEl);
      });
      if (node.meters.length > MAX_SHOW) {
        const more = document.createElement("div");
        more.className = "tree-node tree-level-meter";
        more.style.color = "#475569";
        more.textContent = `… and ${node.meters.length - MAX_SHOW} more`;
        metersList.appendChild(more);
      }
      childContainer.appendChild(metersList);
    }

    el.appendChild(childContainer);
  }

  return el;
}

function getChildren(node, type) {
  const map = { zone:"circles", circle:"divisions", division:"subdivisions", subdivision:"substations", substation:"feeders", feeder:"dts" };
  return node[map[type]] || [];
}

function nextType(type) {
  const seq = ["zone","circle","division","subdivision","substation","feeder","dt","meter"];
  const idx = seq.indexOf(type);
  return idx >= 0 && idx < seq.length - 1 ? seq[idx + 1] : "meter";
}

async function loadMap() {
  if (!leafletMap) {
    leafletMap = L.map("meter-map", { zoomControl: true }).setView([26.9, 75.85], 11);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(leafletMap);
    leafletMarkers = L.layerGroup().addTo(leafletMap);
  }

  try {
    if (!cachedBulkMeters) {
      const data = await apiFetch("/api/v1/export/bulk");
      cachedBulkMeters = data.data;
    }
    renderMapMarkers(cachedBulkMeters);
  } catch (e) {
    console.error("Map load failed:", e);
  }

  document.getElementById("map-filter-status").onchange = () => {
    const val = document.getElementById("map-filter-status").value;
    const filtered = val
      ? cachedBulkMeters.filter(m => m.installStatus === val)
      : cachedBulkMeters;
    renderMapMarkers(filtered);
  };
}

function renderMapMarkers(meters) {
  leafletMarkers.clearLayers();
  let count = 0;
  const statusColors = {
    "Active": "#10b981",
    "Decommissioned": "#ef4444",
    "Faulty": "#f59e0b",
  };

  meters.forEach(m => {
    const geo = m.geo;
    if (!geo || !geo.lat || !geo.lng) return;
    count++;
    const color = statusColors[m.installStatus] || "#94a3b8";
    const markerIcon = L.divIcon({
      html: `<div style="width:10px;height:10px;border-radius:50%;background:${color};border:2px solid rgba(255,255,255,.6);box-shadow:0 0 6px ${color}"></div>`,
      className: "",
      iconSize: [10, 10],
      iconAnchor: [5, 5],
    });
    const marker = L.marker([geo.lat, geo.lng], { icon: markerIcon });
    marker.bindPopup(`
      <div style="font-size:.82rem;line-height:1.6">
        <strong style="color:#f1f5f9">${m.meterId}</strong><br>
        Serial: ${m.serialNo}<br>
        Make: ${m.make} | Phase: ${m.phaseType}<br>
        Status: <span style="color:${color}">${m.installStatus}</span><br>
        DT: ${m.dtCode}<br>
        <a href="#" onclick="openMeterModal('${m.meterId}');return false" style="color:#7c3aed">View detail →</a>
      </div>
    `);
    leafletMarkers.addLayer(marker);
  });

  document.getElementById("map-count").textContent = `Showing ${count} meters`;
}

loadOverview();
