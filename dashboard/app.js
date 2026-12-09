const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const TITLES = {
  overview: ["Overview", "live state of the zero-cost inference fabric"],
  mobile: ["Mobile control panel", "compact AMOLED view, refreshes every 5 s"],
  providers: ["Providers", "registry, health and enablement"],
  models: ["Models", "capabilities, pricing and routability"],
  usage: ["Usage & Quotas", "estimated local consumption, never fabricated"],
  requests: ["Live Requests", "most recent gateway traffic"],
  queue: ["Task Queue", "asynchronous jobs waiting for free capacity"],
  workflows: ["Workflows", "n8n automation surface"],
  benchmarks: ["Benchmarks", "latency and success derived from real traffic"],
  devices: ["Devices & Pairing", "every paired phone, pairing codes and revocation"],
  users: ["Users & Invites", "profiles, invitation codes and registration"],
  backups: ["Backups", "database dumps taken on demand, listed with size"],
  updates: ["Updates", "installed version, schema and code timestamps"],
  system: ["System Health", "host resources on the Raspberry Pi"],
  credentials: ["API Credentials", "provider keys, encrypted at rest"],
  settings: ["Settings", "policy, client wiring and operator actions"],
};

let current = "overview";
let timer = null;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toast(message, bad = false) {
  const el = $("#toast");
  el.innerHTML = `<div class="toast ${bad ? "bad" : ""}">${esc(message)}</div>`;
  setTimeout(() => { el.innerHTML = ""; }, 4200);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : {},
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "same-origin",
  });
  if (res.status === 401) {
    showLogin();
    throw new Error("unauthorized");
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!res.ok) throw new Error((data && (data.detail || data.error)) || `HTTP ${res.status}`);
  return data;
}

function fmtInt(n) { return Number(n || 0).toLocaleString("en-US"); }
function fmtMs(n) { return n ? `${fmtInt(n)} ms` : "—"; }
function fmtPct(n) { return n === null || n === undefined ? "—" : `${n}%`; }
function fmtCountdown(sec) {
  if (sec === null || sec === undefined) return "—";
  if (sec <= 0) return "now";
  const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60), s = sec % 60;
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (m) return `${m}m ${String(s).padStart(2, "0")}s`;
  return `${s}s`;
}
function availClass(a) {
  if (a === "up") return "ok";
  if (a === "cooldown" || a === "not_configured" || a === "idle") return "warn";
  return "dim";
}
function quotaTiles(providers) {
  if (!providers.length) return `<div class="empty">no providers configured</div>`;
  return `<div class="prov-grid">${providers.map((p) => `
    <div class="prov-tile">
      <div class="head">
        <span class="name" title="${esc(p.name)}">${esc(p.id)}</span>
        <span class="pill ${availClass(p.availability)}">${esc(p.availability)}</span>
      </div>
      <div class="quota-line">
        <span class="quota-num">${p.quota.requests_remaining === null ? "—" : fmtInt(p.quota.requests_remaining)}</span>
        <span class="quota-sub">/ ${p.quota.requests_limit === null ? "unknown" : fmtInt(p.quota.requests_limit)} req</span>
      </div>
      <div class="quota-sub">reset <span class="countdown">${fmtCountdown(p.quota.reset_in_seconds)}</span>
        · <span class="source-chip ${esc(p.quota.source)}">${esc(p.quota.source)}</span></div>
      <div class="quota-sub">24h ${fmtInt((p.models || []).reduce((a, m) => a + ((m.usage_24h && m.usage_24h.tokens) || 0), 0))} tok${p.last_latency_ms ? ` · ${fmtMs(p.last_latency_ms)}` : ""}</div>
    </div>`).join("")}</div>`;
}
function fmtBytesGb(kb) { return kb ? `${(kb / 1048576).toFixed(2)} GB` : "—"; }
function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleTimeString("en-GB", { hour12: false });
}
function fmtDateTime(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", { hour12: false });
}

function statusTag(status) {
  if (status === "FREE_VERIFIED") return `<span class="tag free">free verified</span>`;
  if (status === "LOCAL") return `<span class="tag free">local</span>`;
  if (status === "FREE_UNVERIFIED") return `<span class="tag cfg">free unverified</span>`;
  if (status === "REQUIRES_CONFIGURATION") return `<span class="tag cfg">needs config</span>`;
  if (status === "TEMPORARILY_UNAVAILABLE") return `<span class="tag off">unavailable</span>`;
  return `<span class="tag paid">paid blocked</span>`;
}

function bar(percent, invert = false) {
  const p = Math.max(0, Math.min(100, Number(percent) || 0));
  const cls = p > 88 ? "bad" : p > 70 ? "warn" : "";
  return `<div class="bar ${cls}"><span style="width:${p}%"></span></div>`;
}

/* ---------------------------------------------------------------- session */

async function checkSession() {
  try {
    const s = await api("/admin/api/session");
    if (s.authenticated) { hideLogin(); return true; }
  } catch { /* ignore */ }
  showLogin();
  return false;
}

function showLogin() {
  $("#login").style.display = "grid";
  $("#btn-logout").style.display = "none";
  setTimeout(() => $("#login-pass").focus(), 50);
}

function hideLogin() {
  $("#login").style.display = "none";
  $("#btn-logout").style.display = "inline-block";
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#login-err").textContent = "";
  try {
    await api("/admin/api/login", { method: "POST", body: { password: $("#login-pass").value } });
    $("#login-pass").value = "";
    hideLogin();
    load(current);
  } catch (err) {
    $("#login-err").textContent = "Sign-in failed.";
  }
});

$("#btn-logout").addEventListener("click", async () => {
  try { await api("/admin/api/logout", { method: "POST" }); } catch { /* ignore */ }
  showLogin();
});

/* ---------------------------------------------------------------- routing */

function setPage(page) {
  if (!TITLES[page]) page = "overview";
  current = page;
  $$("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  $$(".page").forEach((s) => s.classList.toggle("active", s.id === `page-${page}`));
  $("#page-title").textContent = TITLES[page][0];
  $("#page-sub").textContent = TITLES[page][1];
  load(page);
}

$("#nav").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-page]");
  if (btn) { location.hash = btn.dataset.page; }
});

window.addEventListener("hashchange", () => setPage(location.hash.replace("#", "") || "overview"));

$("#btn-refresh").addEventListener("click", () => load(current));

function scheduleAutoRefresh(page) {
  if (timer) { clearInterval(timer); timer = null; }
  if (["overview", "mobile", "usage", "requests", "queue", "system"].includes(page)) {
    timer = setInterval(() => { if (!document.hidden) load(page, true); }, 10000);
  }
}

/* ---------------------------------------------------------------- loading */

const renderers = {
  overview: renderOverview,
  mobile: renderMobile,
  providers: renderProviders,
  models: renderModels,
  usage: renderUsage,
  requests: renderRequests,
  queue: renderQueue,
  workflows: renderWorkflows,
  benchmarks: renderBenchmarks,
  devices: renderDevices,
  users: renderUsers,
  backups: renderBackups,
  updates: renderUpdates,
  system: renderSystem,
  credentials: renderCredentials,
  settings: renderSettings,
};

async function load(page, silent = false) {
  scheduleAutoRefresh(page);
  try {
    await renderers[page](silent);
  } catch (err) {
    if (String(err.message) !== "unauthorized") {
      const host = $(`#page-${page}`);
      host.innerHTML = `<div class="card"><div class="empty">failed to load: ${esc(err.message)}</div></div>`;
    }
  }
}

/* ---------------------------------------------------------------- overview */

async function renderOverview(silent) {
  const [ov, health, quotas] = await Promise.all([
    api("/admin/api/overview"),
    api("/health"),
    api("/admin/api/quotas"),
  ]);
  const sys = ov.system || {};
  const mem = sys.memory || {};
  const temp = sys.temperature_c;
  const healthOk = health.status === "ok";

  $("#pill-health").className = `pill ${healthOk ? "ok" : "warn"}`;
  $("#pill-health").innerHTML = `<i class="dot"></i> ${healthOk ? "nominal" : "degraded"}`;
  $("#pill-cost").textContent = `API cost ${(ov.api_cost_usd || 0).toFixed(4)} USD`;

  const providers = (ov.providers || []).filter((p) => p.status === "FREE_VERIFIED" || p.status === "LOCAL");
  $("#page-overview").innerHTML = `
    <div class="grid g4">
      ${metricCard("Active providers", fmtInt(ov.active_providers), `${providers.length} enabled`) }
      ${metricCard("Eligible models", fmtInt(ov.eligible_models), "routable right now") }
      ${metricCard("Requests today", fmtInt(ov.requests_today), `${fmtInt(ov.failures_today)} failed`) }
      ${metricCard("Tokens today", fmtInt(ov.tokens_today), `avg ${fmtMs(ov.avg_latency_ms)}`) }
    </div>
    <div style="height:12px"></div>
    <div class="grid g4">
      ${metricCard("Queued tasks", fmtInt(ov.queued_tasks), `${fmtInt(ov.running_tasks)} running`) }
      ${metricCard("CPU", fmtPct(sys.cpu_percent), `${sys.cpu_count || 0} cores · load ${(sys.load || []).map((x) => x.toFixed(2)).join(" ") || "—"}`, sys.cpu_percent) }
      ${metricCard("Memory", fmtPct(mem.percent), `${fmtBytesGb(mem.used_kb)} / ${fmtBytesGb(mem.total_kb)}`, mem.percent) }
      ${metricCard("Temperature", temp === null || temp === undefined ? "—" : `${temp} °C`, temp > 75 ? "thermal pressure" : "within range", temp ? Math.min(100, temp) : 0) }
    </div>
    <div style="height:12px"></div>
    <div class="grid g3">
      <div class="card">
        <h2>Storage</h2>
        <div class="metric">${sys.disk && sys.disk.percent !== null ? sys.disk.percent + "<small>%</small>" : "—"}</div>
        <div class="metric-label">${sys.disk ? `${sys.disk.used_gb} GB used of ${sys.disk.total_gb} GB · ${sys.disk.free_gb} GB free` : "unavailable"}</div>
        ${bar(sys.disk ? sys.disk.percent : 0)}
      </div>
      <div class="card">
        <h2>Uptime</h2>
        <div class="metric">${esc(sys.uptime_text || "—")}</div>
        <div class="metric-label">swap ${sys.swap ? fmtBytesGb(sys.swap.used_kb) : "—"} in use</div>
      </div>
      <div class="card">
        <h2>Zero-cost policy</h2>
        <div class="metric">0.00<small>PLN</small></div>
        <div class="metric-label">${esc(ov.cost_basis || "")}</div>
        <div class="metric-label mono dim">execution: ${esc(ov.execution_mode || "direct")}</div>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="grid g3">
      <div class="card">
        <h2>Capacity · daily <span class="source-chip estimated">estimated</span></h2>
        <div class="metric">${quotas.capacity && quotas.capacity.aggregate_daily_estimate !== null ? fmtInt(quotas.capacity.aggregate_daily_estimate) : "unknown"}<small>req</small></div>
        <div class="metric-label">${quotas.capacity ? `${quotas.capacity.providers_with_known_capacity} of ${quotas.capacity.routable_providers} providers report or derive a limit` : ""}</div>
      </div>
      <div class="card">
        <h2>Capacity · monthly <span class="source-chip estimated">estimated</span></h2>
        <div class="metric">${quotas.capacity && quotas.capacity.aggregate_monthly_estimate !== null ? fmtInt(quotas.capacity.aggregate_monthly_estimate) : "unknown"}<small>req</small></div>
        <div class="metric-label">unknown providers are excluded, never guessed</div>
      </div>
      <div class="card">
        <h2>Usage · 24h / 30d</h2>
        <div class="metric">${fmtInt((quotas.totals || {}).requests_24h || 0)}<small>req</small></div>
        <div class="metric-label">${fmtInt((quotas.totals || {}).tokens_24h || 0)} tokens today · synthetic excluded</div>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Quota &amp; availability <span class="dim small mono">${esc((quotas.totals || {}).queued_tasks ?? 0)} queued · ${esc((quotas.totals || {}).running_tasks ?? 0)} running</span></h2>
      ${quotaTiles((quotas.providers || []).filter((p) => p.status === "FREE_VERIFIED" || p.availability !== "not_verified"))}
      <div class="small dim" style="margin-top:10px">Sources: <span class="source-chip provider">provider</span> headers, <span class="source-chip estimated">estimated</span> local ledger, <span class="source-chip unknown">unknown</span> nothing reported. Missing values stay empty.</div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Provider health <span class="dim small mono">${esc(new Date().toLocaleTimeString("en-GB", { hour12: false }))}</span></h2>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Provider</th><th>Status</th><th>Enabled</th><th>Last success</th><th class="num">Latency</th><th>Error streak</th></tr></thead>
        <tbody>
          ${(ov.providers || []).map((p) => `
            <tr>
              <td class="mono">${esc(p.id)}</td>
              <td>${statusTag(p.status)}</td>
              <td>${p.enabled ? '<span class="tag free">on</span>' : '<span class="tag off">off</span>'}</td>
              <td class="mono small">${esc(fmtDateTime(p.last_ok))}</td>
              <td class="num mono">${esc(fmtMs(p.last_latency_ms))}</td>
              <td class="mono ${p.consecutive_errors ? "small" : "dim"}">${esc(p.consecutive_errors || 0)}</td>
            </tr>`).join("") || `<tr><td colspan="6" class="empty">registry empty</td></tr>`}
        </tbody>
      </table>
      </div>
    </div>
  `;
}

function metricCard(label, value, sub, barValue = null) {
  const content = barValue === null || barValue === undefined ? "" : bar(barValue);
  return `
    <div class="card">
      <h2>${esc(label)}</h2>
      <div class="metric">${value}</div>
      <div class="metric-label">${esc(sub || "")}</div>
      ${content}
    </div>`;
}

/* ---------------------------------------------------------------- mobile */

async function renderMobile() {
  const [q, health] = await Promise.all([api("/admin/api/quotas"), api("/health")]);
  const cap = q.capacity || {};
  const t = q.totals || {};
  const sys = q.system || {};
  const mem = sys.memory || {};
  const healthOk = health.status === "ok";
  const providers = (q.providers || []).filter((p) => p.status === "FREE_VERIFIED" || p.status === "LOCAL" || p.availability === "cooldown");

  const stateClass = (p) => {
    if (p.availability === "up") return "up";
    if (p.availability === "cooldown") return "cool";
    if (p.availability === "disabled" || p.availability === "not_verified") return "off";
    return "bad";
  };
  const stateLabel = (p) => {
    if (p.availability === "up") return "active";
    if (p.availability === "cooldown") return `cooldown ${fmtCountdown(p.cooldown_seconds_left)}`;
    if (p.availability === "disabled") return "disabled";
    if (p.availability === "not_verified") return "unverified";
    if (p.availability === "not_configured") return "no credentials";
    return p.availability;
  };

  $("#page-mobile").innerHTML = `
    <div class="mcp">
      <div class="mcp-head">
        <span><span class="mcp-dot ${healthOk ? "mcp-state-up" : "mcp-state-bad"}"></span>${healthOk ? "connected" : "degraded"}</span>
        <span>${esc(new Date().toLocaleTimeString("en-GB", { hour12: false }))}</span>
      </div>

      <div class="mcp-grid">
        <div class="mcp-card">
          <div class="mcp-label">Requests today</div>
          <div class="mcp-value">${fmtInt(t.requests_24h || 0)}</div>
          <div class="mcp-sub">${fmtInt(t.failures_24h || 0)} failed</div>
        </div>
        <div class="mcp-card">
          <div class="mcp-label">Tokens today</div>
          <div class="mcp-value">${fmtInt(t.tokens_24h || 0)}</div>
          <div class="mcp-sub">zero-cost policy on</div>
        </div>
        <div class="mcp-card">
          <div class="mcp-label">Quota / day</div>
          <div class="mcp-value sm">${cap.theoretical_daily_requests === null || cap.theoretical_daily_requests === undefined ? "unknown" : fmtInt(cap.theoretical_daily_requests)}</div>
          <div class="mcp-sub">theoretical, independence unverified</div>
        </div>
        <div class="mcp-card">
          <div class="mcp-label">Queue</div>
          <div class="mcp-value sm">${fmtInt(t.queued_tasks || 0)} <span class="mcp-sub">queued</span></div>
          <div class="mcp-sub">${fmtInt(t.running_tasks || 0)} running</div>
        </div>
        <div class="mcp-card">
          <div class="mcp-label">CPU</div>
          <div class="mcp-value sm">${sys.cpu_percent === null || sys.cpu_percent === undefined ? "—" : sys.cpu_percent + "%"}</div>
          <div class="mcp-sub">${sys.cpu_count || 0} cores</div>
        </div>
        <div class="mcp-card">
          <div class="mcp-label">Memory</div>
          <div class="mcp-value sm">${mem.percent === null || mem.percent === undefined ? "—" : mem.percent + "%"}</div>
          <div class="mcp-sub">${sys.temperature_c === null || sys.temperature_c === undefined ? "temp unknown" : sys.temperature_c + " °C"}</div>
        </div>
      </div>

      <div class="mcp-card wide">
        <div class="mcp-label">Providers</div>
        ${providers.map((p) => `
          <div class="mcp-prov">
            <span class="mcp-name"><span class="mcp-dot mcp-state-${stateClass(p)}"></span>${esc(p.id)}</span>
            <span class="mcp-right mcp-state-${stateClass(p)}">${esc(stateLabel(p))}</span>
          </div>`).join("") || '<div class="mcp-sub">no providers</div>'}
      </div>

      <div class="mcp-card wide">
        <div class="mcp-label">Models · remaining today</div>
        ${(q.providers || []).flatMap((p) => (p.models || []).filter((m) => m.routable).map((m) => {
          const d = m.quota.day || {};
          const left = d.requests_remaining;
          return `<div class="mcp-prov">
            <span class="mcp-name" title="${esc(p.id + "/" + m.id)}">${esc(m.id.length > 26 ? m.id.slice(0, 26) + "…" : m.id)}</span>
            <span class="mcp-right ${left === 0 ? "mcp-state-bad" : ""}">${left === null || left === undefined ? "unknown" : fmtInt(left) + " left"}</span>
          </div>`;
        })).join("") || '<div class="mcp-sub">no routable models</div>'}
      </div>

      <div class="mcp-card wide">
        <div class="mcp-label">Zero-cost policy</div>
        <div class="mcp-sub">API cost ${(t.api_cost_usd || 0).toFixed(4)} USD · ${fmtInt(q.policy.routable_models || 0)} routable models · ${fmtInt(q.policy.routable_providers || 0)} providers</div>
      </div>
    </div>
  `;
}

/* ---------------------------------------------------------------- providers */

async function renderProviders() {
  const data = await api("/admin/api/providers");
  $("#page-providers").innerHTML = `
    <div class="card">
      <h2>Registry <span class="dim small mono">${data.providers.length} entries</span></h2>
      <table>
        <thead><tr>
          <th>Provider</th><th>Status</th><th>Key</th><th>Routable</th><th>Cooldown</th>
          <th class="num">Latency</th><th>Last error</th><th class="num">Actions</th>
        </tr></thead>
        <tbody>
          ${data.providers.map((p) => `
            <tr>
              <td>
                <div class="mono">${esc(p.id)}</div>
                <div class="small dim">${esc(p.name)}</div>
              </td>
              <td>${statusTag(p.status)}</td>
              <td>${p.needs_key ? (p.has_key ? '<span class="tag free">set</span>' : '<span class="tag off">missing</span>') : '<span class="tag dim">none</span>'}</td>
              <td class="small mono">${p.routable_models.length ? esc(p.routable_models.join(", ")) : '<span class="dim">—</span>'}</td>
              <td class="small mono">${p.cooldown_until ? esc(fmtDateTime(p.cooldown_until)) : '<span class="dim">—</span>'}</td>
              <td class="num mono">${esc(fmtMs(p.last_latency_ms))}</td>
              <td class="small truncate" title="${esc(p.last_error || "")}">${p.last_error ? esc(p.last_error) : '<span class="dim">—</span>'}</td>
              <td class="num">
                <button class="btn small" data-act="toggle" data-id="${esc(p.id)}" data-on="${p.enabled ? "1" : "0"}">${p.enabled ? "Disable" : "Enable"}</button>
                <button class="btn small" data-act="probe" data-id="${esc(p.id)}">Probe</button>
              </td>
            </tr>`).join("")}
        </tbody>
      </table>
    </div>
    <div style="height:12px"></div>
    <div class="grid g2">
      <div class="card">
        <h2>Notes</h2>
        ${data.providers.filter((p) => p.notes).map((p) => `<div class="small" style="margin-bottom:8px"><span class="mono">${esc(p.id)}</span> — ${esc(p.notes)}</div>`).join("")}
      </div>
      <div class="card">
        <h2>Documentation</h2>
        <div class="small" style="display:grid;gap:6px">
          ${data.providers.map((p) => p.docs ? `<div><span class="mono">${esc(p.id)}</span> — <a href="${esc(p.docs)}" target="_blank" rel="noreferrer noopener">${esc(p.docs)}</a></div>` : "").join("")}
        </div>
      </div>
    </div>
  `;

  $("#page-providers").onclick = async (e) => {
    const btn = e.target.closest("button[data-act]");
    if (!btn) return;
    const id = btn.dataset.id;
    try {
      if (btn.dataset.act === "toggle") {
        const enabled = btn.dataset.on !== "1";
        btn.disabled = true;
        await api(`/admin/api/providers/${encodeURIComponent(id)}`, { method: "PATCH", body: { enabled } });
        toast(`${id}: ${enabled ? "enabled" : "disabled"}`);
        load("providers");
      }
      if (btn.dataset.act === "probe") {
        btn.disabled = true;
        const r = await api(`/admin/api/providers/${encodeURIComponent(id)}/probe`, { method: "POST" });
        toast(`${id}: ${r.ok ? "reachable" : "unreachable"} (${r.status || r.error || "no status"})`, !r.ok);
        btn.disabled = false;
      }
    } catch (err) { toast(String(err.message), true); btn.disabled = false; }
  };
}

/* ---------------------------------------------------------------- models */

async function renderModels() {
  const q = await api("/admin/api/quotas");
  const rows = [];
  for (const p of (q.providers || [])) {
    for (const m of (p.models || [])) {
      rows.push({ p, m });
    }
  }
  const cell = (v) => (v === null || v === undefined ? '<span class="dim">unknown</span>' : fmtInt(v));
  $("#page-models").innerHTML = `
    <div class="card">
      <h2>Aliases</h2>
      <div class="row wrap">${["hydra-auto","hydra-code","hydra-reasoning","hydra-fast","hydra-long-context","hydra-vision"]
        .concat(q.policy.strict_zero_cost ? [] : ["hydra-paid"])
        .map((a) => `<code>${esc(a)}</code>`).join("")}</div>
      <div class="small dim" style="margin-top:10px">Free aliases exist only when a verified free model matches the capability. <code>hydra-paid</code> appears only with HYDRA_STRICT_ZERO_COST=false and never joins hydra-auto. Provider-reported and console-verified limits are shown per model; missing values stay unknown.</div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Model matrix and quotas <span class="dim small mono">${rows.length} models</span></h2>
      <div class="table-scroll">
      <table>
        <thead><tr>
          <th>Model</th><th>Routable</th><th>Caps</th><th class="num">Ctx</th>
          <th class="num">RPM</th><th class="num">RPD left</th>
          <th class="num">TPM</th><th class="num">TPD left</th>
          <th>Reset (day)</th><th>Limits source</th><th>Pricing 1M</th>
        </tr></thead>
        <tbody>
          ${rows.map(({ p, m }) => {
            const lim = m.limits || {};
            const day = (m.quota || {}).day || {};
            const reset = day.reset_in_seconds;
            return `
            <tr>
              <td>
                <div class="mono small">${esc(m.id)}</div>
                <div class="small dim">${esc(p.id)}</div>
              </td>
              <td>${m.routable ? '<span class="tag free">yes</span>' : `<span class="tag off" title="${esc(m.reason)}">${esc(m.reason)}</span>`}</td>
              <td class="small">${(m.capabilities || []).join(" ")}</td>
              <td class="num mono">${m.context === null || m.context === undefined ? "—" : fmtInt(m.context)}</td>
              <td class="num mono">${cell(lim.rpm)}</td>
              <td class="num mono">${cell(day.requests_remaining)}</td>
              <td class="num mono">${cell(lim.tpm)}</td>
              <td class="num mono">${cell(day.tokens_remaining)}</td>
              <td class="mono small">${reset === null || reset === undefined ? '<span class="dim">—</span>' : fmtCountdown(reset)}</td>
              <td><span class="source-chip ${m.limits_source === "unknown" ? "unknown" : m.limits_source === "theoretical" ? "estimated" : "provider"}">${esc(m.limits_source)}</span></td>
              <td class="num mono small">${m.pricing_input_per_1m === null || m.pricing_input_per_1m === undefined ? "unknown" : m.pricing_input_per_1m} / ${m.pricing_output_per_1m === null || m.pricing_output_per_1m === undefined ? "unknown" : m.pricing_output_per_1m}${m.paid ? ' <span class="tag off">paid, charged per token</span>' : ""}</td>
            </tr>`;
          }).join("") || `<tr><td colspan="11" class="empty">no models registered</td></tr>`}
        </tbody>
      </table>
      </div>
      <div class="small dim" style="margin-top:10px">Limits provenance: <span class="source-chip provider">user_verified_console</span> console-verified, <span class="source-chip estimated">theoretical</span> derived, <span class="source-chip unknown">unknown</span> not published. Aggregate capacity is never summed when sharing is unverified.</div>
    </div>
  `;
}

/* ---------------------------------------------------------------- usage */

async function renderUsage() {
  const [data, quotas] = await Promise.all([api("/admin/api/usage"), api("/admin/api/quotas")]);
  const maxHour = Math.max(1, ...data.hourly.map((h) => h.requests));
  $("#page-usage").innerHTML = `
    <div class="card">
      <h2>Quota intelligence <span class="dim small mono">confidence &amp; provenance</span></h2>
      ${quotaTiles(quotas.providers || [])}
      <div class="table-scroll" style="margin-top:12px">
      <table>
        <thead><tr><th>Provider</th><th>Availability</th><th>Source</th><th>Confidence</th><th class="num">Remaining</th><th class="num">Limit</th><th>Reset in</th><th class="hide-mobile">Observed</th></tr></thead>
        <tbody>
          ${(quotas.providers || []).map((p) => `
            <tr>
              <td class="mono">${esc(p.id)}</td>
              <td><span class="pill ${availClass(p.availability)}">${esc(p.availability)}</span></td>
              <td><span class="source-chip ${esc(p.quota.source)}">${esc(p.quota.source)}</span></td>
              <td class="mono small">${esc(p.quota.confidence)}</td>
              <td class="num mono">${p.quota.requests_remaining === null ? '<span class="dim">unknown</span>' : fmtInt(p.quota.requests_remaining)}</td>
              <td class="num mono">${p.quota.requests_limit === null ? '<span class="dim">unknown</span>' : fmtInt(p.quota.requests_limit)}</td>
              <td class="mono small">${fmtCountdown(p.quota.reset_in_seconds)}</td>
              <td class="mono small hide-mobile">${esc(fmtDateTime(p.quota.observed_at))}</td>
            </tr>
            ${p.quota.note ? `<tr><td colspan="8" class="small dim">${esc(p.quota.note)}</td></tr>` : ""}`).join("") || `<tr><td colspan="8" class="empty">no providers</td></tr>`}
        </tbody>
      </table>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Capacity &amp; usage per provider</h2>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Provider</th><th>Capacity source</th><th class="num">Daily est.</th><th class="num">Monthly est.</th><th class="num">24h req</th><th class="num">24h tok</th><th class="num hide-mobile">30d req</th><th class="num hide-mobile">30d tok</th></tr></thead>
        <tbody>
          ${(quotas.providers || []).map((p) => `
            <tr>
              <td class="mono">${esc(p.id)}${p.routable ? "" : ' <span class="tag off">blocked</span>'}</td>
              <td><span class="source-chip ${p.capacity.source === "unknown" ? "unknown" : p.capacity.source === "derived" ? "estimated" : "provider"}">${esc(p.capacity.source)}</span>
                <span class="small dim">${esc(p.capacity.confidence)}</span></td>
              <td class="num mono">${p.capacity.daily_estimate === null ? '<span class="dim">unknown</span>' : fmtInt(p.capacity.daily_estimate)}</td>
              <td class="num mono">${p.capacity.monthly_estimate === null ? '<span class="dim">unknown</span>' : fmtInt(p.capacity.monthly_estimate)}</td>
              <td class="num mono">${fmtInt(p.usage.day.requests)}</td>
              <td class="num mono">${fmtInt(p.usage.day.tokens)}</td>
              <td class="num mono hide-mobile">${fmtInt(p.usage.month.requests)}</td>
              <td class="num mono hide-mobile">${fmtInt(p.usage.month.tokens)}</td>
            </tr>`).join("") || `<tr><td colspan="8" class="empty">no providers</td></tr>`}
        </tbody>
      </table>
      </div>
      <div class="small dim" style="margin-top:10px">${esc((quotas.capacity || {}).basis || "")}</div>
    </div>
    <div style="height:12px"></div>
    <div class="grid g2">
      <div class="card">
        <h2>Last 24 h by provider <span class="dim small mono">real traffic only</span></h2>
        <div class="table-scroll">
        <table>
          <thead><tr><th>Provider</th><th class="num">Requests</th><th class="num">Tokens</th><th class="num">Avg latency</th><th class="num">Failures</th></tr></thead>
          <tbody>
            ${data.per_provider.map((p) => `
              <tr><td class="mono">${esc(p.provider || "—")}</td><td class="num mono">${fmtInt(p.requests)}</td>
              <td class="num mono">${fmtInt(p.tokens)}</td><td class="num mono">${fmtMs(p.avg_latency)}</td>
              <td class="num mono">${fmtInt(p.failures)}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">no traffic yet</td></tr>`}
          </tbody>
        </table>
        </div>
        <div class="small dim" style="margin-top:8px">Synthetic: ${fmtInt((quotas.totals || {}).synthetic_requests_24h || 0)} req / ${fmtInt((quotas.totals || {}).synthetic_tokens_24h || 0)} tok (excluded above)</div>
      </div>
      <div class="card">
        <h2>Requests per hour</h2>
        <div class="spark">
          ${data.hourly.map((h) => `<i style="height:${Math.max(2, Math.round((h.requests / maxHour) * 46))}px" title="${esc(h.hour)} · ${h.requests} req"></i>`).join("") || '<span class="dim small">no data</span>'}
        </div>
        <div class="metric-label">Peak ${maxHour} req/h · ${data.hourly.length} buckets</div>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Local ledger (rolling)</h2>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Provider</th><th>Window</th><th class="num">Requests</th><th class="num">Tokens</th><th>Source</th><th class="hide-mobile">Updated</th></tr></thead>
        <tbody>
          ${data.quota.map((q) => `
            <tr><td class="mono">${esc(q.provider_id)}</td><td class="mono">${esc(q.window_kind)}</td>
            <td class="num mono">${fmtInt(q.used_requests)}</td><td class="num mono">${fmtInt(q.used_tokens)}</td>
            <td><span class="tag ${q.source === "provider" ? "free" : "cfg"}">${esc(q.source)}</span></td>
            <td class="small mono hide-mobile">${esc(fmtDateTime(q.updated_at))}</td></tr>`).join("") || `<tr><td colspan="6" class="empty">ledger empty</td></tr>`}
        </tbody>
      </table>
      </div>
      <div class="small dim" style="margin-top:10px">${esc(data.quota_note)}</div>
    </div>
  `;
}

/* ---------------------------------------------------------------- requests */

async function renderRequests() {
  const data = await api("/admin/api/requests?limit=60");
  $("#page-requests").innerHTML = `
    <div class="card">
      <h2>Recent traffic <span class="dim small mono">${data.requests.length} rows</span></h2>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Time</th><th>Alias</th><th>Provider</th><th>Model</th><th class="num">Status</th><th class="num">Latency</th><th class="num">Tokens</th><th class="hide-mobile">Src</th><th class="hide-mobile">Client</th><th class="hide-mobile">Error</th></tr></thead>
        <tbody>
          ${data.requests.map((r) => `
            <tr>
              <td class="mono small">${esc(fmtTime(r.ts))}</td>
              <td class="mono small">hydra-${esc(r.alias || "auto")}${r.synthetic ? ' <span class="tag off">syn</span>' : ""}</td>
              <td class="mono small">${esc(r.provider || "—")}</td>
              <td class="mono small">${esc(r.model || "—")}</td>
              <td class="num mono ${r.ok ? "" : ""}"><span class="tag ${r.ok ? "free" : "paid"}">${esc(r.status || "—")}</span></td>
              <td class="num mono">${esc(fmtMs(r.latency_ms))}</td>
              <td class="num mono">${r.total_tokens ? fmtInt(r.total_tokens) : "—"}</td>
              <td class="small mono dim hide-mobile">${esc(r.tokens_source || "—")}</td>
              <td class="small mono dim hide-mobile">${esc(r.client || "—")}</td>
              <td class="small truncate hide-mobile" title="${esc(r.error || "")}">${r.error ? esc(r.error.slice(0, 60)) : ""}</td>
            </tr>`).join("") || `<tr><td colspan="10" class="empty">no requests recorded</td></tr>`}
        </tbody>
      </table>
      </div>
    </div>
  `;
}

/* ---------------------------------------------------------------- queue */

async function renderQueue() {
  const data = await api("/admin/api/queue?limit=60");
  const counts = data.counts || {};
  $("#page-queue").innerHTML = `
    <div class="grid g4">
      ${metricCard("Queued", fmtInt(counts.queued || 0), "waiting for capacity")}
      ${metricCard("Running", fmtInt(counts.running || 0), "in flight")}
      ${metricCard("Done", fmtInt(counts.done || 0), "completed")}
      ${metricCard("Failed", fmtInt(counts.failed || 0), "exhausted retries")}
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Tasks</h2>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Task</th><th>Status</th><th>Alias</th><th class="num">Attempts</th><th>Created</th><th>Next attempt</th><th>Error</th></tr></thead>
        <tbody>
          ${data.tasks.map((t) => `
            <tr>
              <td class="mono small">${esc(t.id.slice(0, 8))}</td>
              <td><span class="tag ${t.status === "done" ? "free" : t.status === "failed" ? "paid" : "cfg"}">${esc(t.status)}</span></td>
              <td class="mono small">hydra-${esc(t.alias || "auto")}</td>
              <td class="num mono">${esc(t.attempts)}</td>
              <td class="small mono">${esc(fmtDateTime(t.created_at))}</td>
              <td class="small mono">${esc(fmtDateTime(t.next_attempt_at))}</td>
              <td class="small truncate">${t.error ? esc(t.error.slice(0, 70)) : ""}</td>
            </tr>`).join("") || `<tr><td colspan="7" class="empty">queue empty</td></tr>`}
        </tbody>
      </table>
      </div>
    </div>
  `;
}

/* ---------------------------------------------------------------- workflows */

async function renderWorkflows() {
  $("#page-workflows").innerHTML = `
    <div class="card">
      <h2>n8n automation</h2>
      <div class="small" style="line-height:1.7">
        n8n runs as an opt-in compose profile so it never consumes resources until you enable it.
        Nothing is scheduled by default — no recurring inference on a free tier you did not ask for.
      </div>
      <div style="height:12px"></div>
      <pre>cd /opt/hydra
docker compose --profile automation up -d n8n</pre>
      <div class="small dim">Then open <code>http://your-host:5678</code> and create the owner account on first launch.</div>
    </div>
    <div style="height:12px"></div>
    <div class="grid g2">
      <div class="card">
        <h2>Workflow surface</h2>
        <dl class="kv">
          <dt>Gateway base</dt><dd><code>http://api:8000/v1</code></dd>
          <dt>Auth header</dt><dd><code>Authorization: Bearer $HYDRA_API_KEY</code></dd>
          <dt>Alias</dt><dd><code>hydra-auto</code></dd>
          <dt>Async submit</dt><dd><code>POST /v1/tasks</code></dd>
          <dt>Async poll</dt><dd><code>GET /v1/tasks/{id}</code></dd>
        </dl>
        <div class="small dim" style="margin-top:10px">n8n receives HYDRA_API_URL and HYDRA_API_KEY through its environment.</div>
      </div>
      <div class="card">
        <h2>Planned workflows</h2>
        <div class="small" style="display:grid;gap:8px">
          <div><span class="mono">provider-monitor</span> — reachability only, never inference</div>
          <div><span class="mono">quota-manager</span> — reads the ledger, restores eligibility on reset</div>
          <div><span class="mono">task-dispatcher</span> — drains /v1/tasks queue</div>
          <div><span class="mono">daily-report</span> — summary from real request_log rows</div>
          <div><span class="mono">research-engine</span> — untrusted web input, analysis only</div>
        </div>
        <div class="small dim" style="margin-top:10px">Stubs live in /opt/hydra/workflows. Import them manually in n8n; activating them is your decision.</div>
      </div>
    </div>
  `;
}

/* ---------------------------------------------------------------- benchmarks */

async function renderBenchmarks() {
  const data = await api("/admin/api/benchmarks");
  $("#page-benchmarks").innerHTML = `
    <div class="card">
      <h2>Observed performance</h2>
      <table>
        <thead><tr><th>Provider</th><th>Model</th><th class="num">Samples</th><th class="num">Success</th><th class="num">Avg latency</th></tr></thead>
        <tbody>
          ${data.results.map((r) => `
            <tr><td class="mono">${esc(r.provider || "—")}</td><td class="mono small">${esc(r.model || "—")}</td>
            <td class="num mono">${fmtInt(r.samples)}</td><td class="num mono">${fmtInt(r.successes)}</td>
            <td class="num mono">${fmtMs(r.avg_latency)}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">no measurements yet</td></tr>`}
        </tbody>
      </table>
      <div class="small dim" style="margin-top:10px">${esc(data.note)}</div>
    </div>
  `;
}

/* ---------------------------------------------------------------- system */

async function renderSystem() {
  const [sys, health] = await Promise.all([api("/admin/api/system"), api("/health")]);
  const mem = sys.memory || {};
  const swap = sys.swap || {};
  $("#page-system").innerHTML = `
    <div class="grid g4">
      ${metricCard("CPU", fmtPct(sys.cpu_percent), `${sys.cpu_count} cores · load ${(sys.load || []).map((x) => x.toFixed(2)).join(" ")}`, sys.cpu_percent)}
      ${metricCard("Memory", fmtPct(mem.percent), `${fmtBytesGb(mem.used_kb)} / ${fmtBytesGb(mem.total_kb)}`, mem.percent)}
      ${metricCard("Temperature", sys.temperature_c === null ? "—" : `${sys.temperature_c} °C`, sys.temperature_c > 75 ? "throttling risk" : "within range", sys.temperature_c ? Math.min(100, sys.temperature_c) : 0)}
      ${metricCard("Disk", fmtPct(sys.disk.percent), `${sys.disk.used_gb} / ${sys.disk.total_gb} GB`, sys.disk.percent)}
    </div>
    <div style="height:12px"></div>
    <div class="grid g2">
      <div class="card">
        <h2>Host</h2>
        <dl class="kv">
          <dt>Uptime</dt><dd class="mono">${esc(sys.uptime_text || "—")}</dd>
          <dt>Swap used</dt><dd class="mono">${fmtBytesGb(swap.used_kb)} (${fmtPct(swap.percent)})</dd>
          <dt>Disk free</dt><dd class="mono">${sys.disk.free_gb} GB</dd>
          <dt>Load 1/5/15</dt><dd class="mono">${(sys.load || []).map((x) => x.toFixed(2)).join(" / ") || "—"}</dd>
        </dl>
      </div>
      <div class="card">
        <h2>Service checks</h2>
        <table>
          <thead><tr><th>Check</th><th>State</th><th>Detail</th></tr></thead>
          <tbody>
            ${Object.entries(health.checks || {}).map(([k, v]) => `
              <tr><td class="mono">${esc(k)}</td>
              <td><span class="tag ${v.ok ? "free" : "paid"}">${v.ok ? "ok" : "fail"}</span></td>
              <td class="small mono">${esc(v.error || (v.eligible_models !== undefined ? `${v.eligible_models} models` : v.status || ""))}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

/* ---------------------------------------------------------------- credentials */

async function renderCredentials() {
  const data = await api("/admin/api/providers");
  const needs = data.providers.filter((p) => p.needs_key);
  $("#page-credentials").innerHTML = `
    <div class="card">
      <h2>Provider credentials</h2>
      <div class="small dim" style="margin-bottom:12px">
        Keys are encrypted with HYDRA_SECRET_KEY and stored in Postgres. They are never returned to the browser.
      </div>
      <table>
        <thead><tr><th>Provider</th><th>State</th><th>Envelope</th><th style="width:38%">Set new key</th></tr></thead>
        <tbody>
          ${needs.map((p) => `
            <tr>
              <td><div class="mono">${esc(p.id)}</div><div class="small dim">${esc(p.name)}</div></td>
              <td>${p.has_key ? '<span class="tag free">stored</span>' : '<span class="tag off">missing</span>'}</td>
              <td class="small mono dim">${p.auth}${p.notes ? "" : ""}</td>
              <td>
                <div class="row">
                  <input type="password" placeholder="paste key" data-key-input="${esc(p.id)}" autocomplete="off" />
                  <button class="btn" data-key-save="${esc(p.id)}">Save</button>
                </div>
              </td>
            </tr>`).join("") || `<tr><td colspan="4" class="empty">no providers require credentials</td></tr>`}
        </tbody>
      </table>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Registration links</h2>
      <div class="small" style="display:grid;gap:6px">
        ${needs.map((p) => `<div><span class="mono">${esc(p.id)}</span> — <a href="${esc(p.docs)}" target="_blank" rel="noreferrer noopener">${esc(p.docs)}</a></div>`).join("")}
      </div>
    </div>
  `;

  $("#page-credentials").onclick = async (e) => {
    const btn = e.target.closest("button[data-key-save]");
    if (!btn) return;
    const id = btn.dataset.keySave;
    const input = $(`input[data-key-input="${id}"]`);
    if (!input || !input.value.trim()) { toast("paste a key first", true); return; }
    btn.disabled = true;
    try {
      const r = await api(`/admin/api/providers/${encodeURIComponent(id)}/key`, { method: "PUT", body: { key: input.value.trim() } });
      input.value = "";
      toast(`${id}: key stored (${r.masked})`);
      load("credentials");
    } catch (err) { toast(String(err.message), true); btn.disabled = false; }
  };
}

/* ---------------------------------------------------------------- settings */

async function renderSettings() {
  const s = await api("/admin/api/settings");
  const origin = location.origin;
  $("#page-settings").innerHTML = `
    <div class="grid g2">
      <div class="card">
        <h2>Policy</h2>
        <dl class="kv">
          <dt>Execution</dt><dd class="mono">${esc(s.execution_mode)}</dd>
          <dt>Strict zero cost</dt><dd class="mono">${s.strict_zero_cost ? "enforced" : "relaxed"}</dd>
          <dt>Restricted terms</dt><dd class="mono">${s.allow_restricted_terms ? "allowed" : "blocked"}</dd>
          <dt>Dedupe window</dt><dd class="mono">${s.dedupe_window_seconds}s</dd>
          <dt>Request timeout</dt><dd class="mono">${s.request_timeout_seconds}s</dd>
          <dt>Providers</dt><dd class="mono">${s.provider_count}</dd>
          <dt>Registry loaded</dt><dd class="mono">${esc(fmtDateTime(s.registry_loaded_at))}</dd>
          <dt>Encryption</dt><dd class="mono">${s.encryption_available ? "available" : "MISSING KEY"}</dd>
        </dl>
        <div style="height:12px"></div>
        <button class="btn" id="btn-reload-registry">Reload registry</button>
      </div>
      <div class="card">
        <h2>Change admin password</h2>
        <div style="display:grid;gap:8px">
          <input type="password" id="pw-current" placeholder="current password" autocomplete="current-password" />
          <input type="password" id="pw-new" placeholder="new password (min 10 chars)" autocomplete="new-password" />
          <button class="btn primary" id="btn-change-pw">Update password</button>
        </div>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Client configuration</h2>
      <div class="small dim" style="margin-bottom:8px">OpenAI-compatible. Alias <code>hydra-auto</code> selects the best eligible free model.</div>
      <pre># curl
curl ${origin}/v1/chat/completions \\
  -H "Authorization: Bearer $HYDRA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"hello"}]}'</pre>
      <pre># Python (openai>=1.0)
from openai import OpenAI
client = OpenAI(base_url="${origin}/v1", api_key=os.environ["HYDRA_API_KEY"])
client.chat.completions.create(model="hydra-auto",
    messages=[{"role": "user", "content": "hello"}])</pre>
      <pre># OpenCode provider block (opencode.jsonc)
{
  "provider": {
    "hydra": {
      "npm": "@ai-sdk/openai-compatible",
      "options": { "baseURL": "${origin}/v1", "apiKey": "{env:HYDRA_API_KEY}" },
      "models": { "hydra-auto": { "name": "HYDRA auto" } }
    }
  }
}</pre>
    </div>
  `;

  $("#btn-reload-registry").onclick = async () => {
    try {
      const r = await api("/admin/api/registry/reload", { method: "POST" });
      toast(`registry reloaded: ${r.providers} providers`);
      load("settings");
    } catch (err) { toast(String(err.message), true); }
  };

  $("#btn-change-pw").onclick = async () => {
    try {
      await api("/admin/api/password", {
        method: "POST",
        body: { current: $("#pw-current").value, new: $("#pw-new").value },
      });
      toast("password updated");
      $("#pw-current").value = "";
      $("#pw-new").value = "";
    } catch (err) { toast(String(err.message), true); }
  };
}

/* ---------------------------------------------------------------- admin ops */

function fmtBytes(n) {
  if (!n) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let v = Number(n), i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
}

function fmtTime(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString(hydraI18n.locale(), { dateStyle: "short", timeStyle: "short" });
}

async function renderDevices() {
  const [dev, enr] = await Promise.all([
    api("/assistant/api/admin/devices"),
    api("/assistant/api/admin/enrollment"),
  ]);
  const devices = dev.devices || [];
  const active = devices.filter((d) => !d.revoked).length;
  $("#page-devices").innerHTML = `
    <div class="grid g3">
      ${metricCard("Paired devices", fmtInt(active), `${devices.length} total, ${devices.length - active} revoked`)}
      ${metricCard("Registration", enr.registration_open ? "open" : "closed", enr.registration_open ? "new profiles can be created" : "only pairing codes work")}
      ${metricCard("Invites", fmtInt((enr.invites || []).length), "unused invitation codes")}
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Pairing</h2>
      <p class="small dim">A pairing code attaches a new phone to the profile that issues it. It is valid for 10 minutes and can be used once.</p>
      <button class="btn primary" id="btn-pair">Generate pairing code</button>
      <div id="pair-out" class="small mono" style="margin-top:10px"></div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Devices</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th>Profile</th><th>Label</th><th>Role</th><th>Last seen</th><th>Created</th><th>State</th><th></th></tr></thead>
          <tbody>
            ${devices.map((d) => `
              <tr>
                <td>${esc(d.username)}${d.display_name ? ` <span class="dim small">${esc(d.display_name)}</span>` : ""}</td>
                <td class="mono">${esc(d.label || "-")}</td>
                <td>${esc(d.role || "-")}</td>
                <td class="small">${fmtTime(d.last_seen)}</td>
                <td class="small">${fmtTime(d.created_at)}</td>
                <td><span class="tag ${d.revoked ? "paid" : "free"}">${d.revoked ? "revoked" : "active"}</span></td>
                <td>${d.revoked ? "" : `<button class="btn" data-revoke="${esc(d.id)}">Revoke</button>`}</td>
              </tr>`).join("") || '<tr><td colspan="7" class="dim">no devices</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Invitation codes</h2>
      <div class="row" style="display:flex;gap:8px;flex-wrap:wrap;align-items:end">
        <label class="small">Label<input id="inv-label" placeholder="optional" /></label>
        <label class="small">Valid hours<input id="inv-ttl" type="number" value="24" min="1" max="720" /></label>
        <button class="btn" id="btn-invite">Create invite</button>
        <button class="btn" id="btn-reg">${enr.registration_open ? "Close" : "Open"} registration</button>
      </div>
      <div style="height:10px"></div>
      <div class="table-scroll">
        <table>
          <thead><tr><th>Code</th><th>Label</th><th>Expires</th><th></th></tr></thead>
          <tbody>
            ${(enr.invites || []).map((i) => `
              <tr>
                <td class="mono">${esc(i.code)}</td>
                <td>${esc(i.label || "-")}</td>
                <td class="small">${fmtTime(i.expires_at)}</td>
                <td><button class="btn" data-invite="${esc(i.code)}">Revoke</button></td>
              </tr>`).join("") || '<tr><td colspan="4" class="dim">no open invites</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>`;

  $("#btn-pair").onclick = async () => {
    try {
      const r = await api("/assistant/api/devices/pair-code", { method: "POST" });
      $("#pair-out").innerHTML = `code <b>${esc(r.code)}</b> — valid ${esc(r.expires_in_minutes)} min`;
    } catch (err) { toast(String(err.message), true); }
  };
  $$("[data-revoke]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm("Revoke this device? It loses access immediately.")) return;
      try {
        await api(`/assistant/api/admin/devices/${b.dataset.revoke}`, { method: "DELETE" });
        toast("device revoked");
        renderDevices();
      } catch (err) { toast(String(err.message), true); }
    };
  });
  $("#btn-invite").onclick = async () => {
    try {
      const r = await api("/assistant/api/admin/enrollment/invites", {
        method: "POST",
        body: { label: $("#inv-label").value || null, ttl_hours: Number($("#inv-ttl").value) || 24 },
      });
      toast(`invite ${r.code}`);
      renderDevices();
    } catch (err) { toast(String(err.message), true); }
  };
  $("#btn-reg").onclick = async () => {
    try {
      await api("/assistant/api/admin/enrollment", {
        method: "PUT",
        body: { registration_open: !enr.registration_open },
      });
      renderDevices();
    } catch (err) { toast(String(err.message), true); }
  };
  $$("[data-invite]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api(`/assistant/api/admin/enrollment/invites/${b.dataset.invite}`, { method: "DELETE" });
        renderDevices();
      } catch (err) { toast(String(err.message), true); }
    };
  });
}

async function renderUsers() {
  const data = await api("/assistant/api/users");
  const users = data.users || [];
  $("#page-users").innerHTML = `
    <div class="card">
      <h2>Profiles</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th>Username</th><th>Display name</th><th>Role</th><th>State</th><th>Conversations</th><th>Memories</th><th></th></tr></thead>
          <tbody>
            ${users.map((u) => `
              <tr>
                <td class="mono">${esc(u.username)}</td>
                <td>${esc(u.display_name || "-")}</td>
                <td>${esc(u.role)}</td>
                <td><span class="tag ${u.enabled ? "free" : "paid"}">${u.enabled ? "enabled" : "disabled"}</span></td>
                <td>${fmtInt(u.conversations)}</td>
                <td>${fmtInt(u.memories)}</td>
                <td>
                  <button class="btn" data-toggle="${esc(u.id)}">${u.enabled ? "Disable" : "Enable"}</button>
                  <button class="btn" data-del="${esc(u.id)}" data-name="${esc(u.username)}">Delete</button>
                </td>
              </tr>`).join("") || '<tr><td colspan="7" class="dim">no profiles</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>New profile</h2>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end">
        <label class="small">Username<input id="u-name" placeholder="jan" /></label>
        <label class="small">Display name<input id="u-display" placeholder="Jan" /></label>
        <label class="small">Password<input id="u-pass" type="password" placeholder="min 10 chars" /></label>
        <label class="small">Role<select id="u-role"><option value="user">user</option><option value="admin">admin</option></select></label>
        <button class="btn primary" id="btn-user">Create</button>
      </div>
      <p class="small dim" style="margin-top:8px">Passwords are stored as argon2 hashes on the hub. The user signs in with the same username and password.</p>
    </div>`;

  $("#btn-user").onclick = async () => {
    try {
      await api("/assistant/api/users", {
        method: "POST",
        body: {
          username: $("#u-name").value.trim(),
          display_name: $("#u-display").value.trim() || null,
          password: $("#u-pass").value,
          role: $("#u-role").value,
        },
      });
      toast("profile created");
      renderUsers();
    } catch (err) { toast(String(err.message), true); }
  };
  $$("[data-toggle]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api(`/assistant/api/users/${b.dataset.toggle}`, { method: "PATCH", body: { enabled: b.textContent === "Enable" } });
        renderUsers();
      } catch (err) { toast(String(err.message), true); }
    };
  });
  $$("[data-del]").forEach((b) => {
    b.onclick = async () => {
      if (!confirm(`Delete profile ${b.dataset.name} with its conversations and memories?`)) return;
      try {
        await api(`/assistant/api/users/${b.dataset.del}`, { method: "DELETE" });
        toast("profile deleted");
        renderUsers();
      } catch (err) { toast(String(err.message), true); }
    };
  });
}

async function renderBackups() {
  const data = await api("/admin/api/backups");
  const files = data.files || [];
  const total = files.reduce((sum, f) => sum + (f.size_bytes || 0), 0);
  $("#page-backups").innerHTML = `
    <div class="grid g3">
      ${metricCard("Dumps", fmtInt(files.length), fmtBytes(total))}
      ${metricCard("pg_dump", data.pg_dump_available ? "available" : "missing", data.pg_dump_available ? "backups can be created here" : "install postgresql-client")}
      ${metricCard("Directory", data.dir_exists ? "present" : "not created", `<span class="mono small">${esc(data.dir)}</span>`)}
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Create a dump</h2>
      <p class="small dim">Runs pg_dump against the live database and stores a custom-format dump in the directory above. It does not touch providers or files outside that directory.</p>
      <button class="btn primary" id="btn-dump" ${data.pg_dump_available ? "" : "disabled"}>Create backup now</button>
      <div id="dump-out" class="small mono" style="margin-top:10px"></div>
    </div>
    <div style="height:12px"></div>
    <div class="card">
      <h2>Existing dumps</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th>File</th><th>Size</th><th>Created</th></tr></thead>
          <tbody>
            ${files.map((f) => `
              <tr><td class="mono">${esc(f.name)}</td><td>${fmtBytes(f.size_bytes)}</td><td class="small">${fmtTime(f.modified)}</td></tr>`).join("")
              || '<tr><td colspan="3" class="dim">no dumps yet</td></tr>'}
          </tbody>
        </table>
      </div>
      <p class="small dim" style="margin-top:8px">Restore: <span class="mono">pg_restore -h 127.0.0.1 -U hydra -d hydra --clean &lt;file&gt;</span>. Keep a copy off the phone; a dump on the same device is not a backup.</p>
    </div>`;

  if (data.pg_dump_available) {
    $("#btn-dump").onclick = async () => {
      const btn = $("#btn-dump");
      btn.disabled = true;
      $("#dump-out").textContent = "running pg_dump…";
      try {
        const r = await api("/admin/api/backups", { method: "POST" });
        $("#dump-out").textContent = `created ${r.file.name} (${fmtBytes(r.file.size_bytes)})`;
        toast("backup created");
        renderBackups();
      } catch (err) {
        $("#dump-out").textContent = String(err.message);
        toast(String(err.message), true);
      } finally {
        btn.disabled = false;
      }
    };
  }
}

async function renderUpdates() {
  const data = await api("/admin/api/updates");
  $("#page-updates").innerHTML = `
    <div class="grid g3">
      ${metricCard("Version", esc(data.version || "dev"), data.git_head ? `git ${esc(data.git_head)}` : "no git metadata inside the container")}
      ${metricCard("Schema", data.schema_tables === null ? "unknown" : `${fmtInt(data.schema_tables)} tables`, "public schema")}
      ${metricCard("Auto-update", "off", "the hub never updates itself")}
    </div>
    <div style="height:12px"></div>
    <div class="grid g2">
      <div class="card">
        <h2>Timestamps</h2>
        <dl class="kv">
          <dt>API (main.py)</dt><dd class="mono">${fmtTime(data.api_mtime)}</dd>
          <dt>Dashboard (app.js)</dt><dd class="mono">${fmtTime(data.dashboard_mtime)}</dd>
          <dt>Backup directory</dt><dd class="mono small">${esc(data.backup_dir)}</dd>
        </dl>
      </div>
      <div class="card">
        <h2>How an update happens</h2>
        <p class="small">${esc(data.update_method)}</p>
        <ul class="small dim">
          ${(data.notes || []).map((n) => `<li>${esc(n)}</li>`).join("")}
        </ul>
        <button class="btn" id="btn-reload-registry">Reload provider registry</button>
      </div>
    </div>`;

  $("#btn-reload-registry").onclick = async () => {
    try {
      await api("/admin/api/registry/reload", { method: "POST" });
      toast("registry reloaded");
    } catch (err) { toast(String(err.message), true); }
  };
}

/* ---------------------------------------------------------------- boot */

(async function boot() {
  const ok = await checkSession();
  const page = location.hash.replace("#", "") || "overview";
  if (ok) setPage(page);
  else {
    $$("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.page === "overview"));
  }
})();
