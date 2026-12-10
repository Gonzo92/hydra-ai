const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

const state = {
  view: "home",
  conversation: null,
  messages: [],
  streaming: false,
  abort: null,
  bootstrap: null,
  prefs: {},
  installEvent: null,
  contextMemories: [],
  temporary: false,
  memCat: "",
};

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg) {
  const el = $("#toast");
  el.innerHTML = `<div class="toast">${esc(msg)}</div>`;
  setTimeout(() => (el.innerHTML = ""), 3200);
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    method: opts.method || "GET",
    headers: opts.body ? { "Content-Type": "application/json" } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    credentials: "same-origin",
  });
  if (res.status === 401) { showLogin(); throw new Error("unauthorized"); }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!res.ok) throw new Error((data && (data.detail || data.error)) || `HTTP ${res.status}`);
  return data;
}

/* ---------- markdown (minimal, escaped) ---------- */
function md(text) {
  const blocks = [];
  let src = esc(text || "");
  src = src.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(`<pre><code>${code}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  src = src.replace(/`([^`]+)`/g, "<code>$1</code>");
  src = src.replace(/^### (.*)$/gm, "<h3>$1</h3>")
           .replace(/^## (.*)$/gm, "<h2>$1</h2>")
           .replace(/^# (.*)$/gm, "<h1>$1</h1>");
  src = src.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  src = src.replace(/(^|\s)(https?:\/\/[^\s<]+)/g, (m, p, url) => `${p}<a href="${url}" target="_blank" rel="noreferrer">${url}</a>`);
  src = src.replace(/^- (.*)$/gm, "<li>$1</li>").replace(/(<li>[\s\S]*?<\/li>)/, "<ul>$1</ul>");
  return src.replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[Number(i)]);
}

/* ---------- auth ---------- */
async function checkSession() {
  try {
    const s = await api("/admin/api/session");
    if (s.authenticated) { showApp(); return true; }
  } catch { /* ignore */ }
  showLogin();
  return false;
}

function showLogin() {
  $("#login").classList.remove("hidden");
  $("#shell").classList.add("hidden");
}
function showApp() {
  $("#login").classList.add("hidden");
  $("#shell").classList.remove("hidden");
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#login-err").textContent = "";
  try {
    await api("/admin/api/login", { method: "POST", body: { username: ($("#username") ? $("#username").value : "admin") || "admin", password: $("#password").value } });
    $("#password").value = "";
    showApp();
    await boot();
  } catch {
    $("#login-err").textContent = "Nieprawidłowe hasło.";
  }
});

/* ---------- routing ---------- */
function setView(view) {
  state.view = view;
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
  if (view === "history") loadHistory();
  if (view === "tasks") loadTasks();
  if (view === "automations") loadAutomations();
  if (view === "limits") loadLimits();
  if (view === "memory") loadMemory();
  if (view === "settings") loadSettings();
  if (view === "home") loadHome();
}

$$(".tab").forEach((t) => t.addEventListener("click", () => setView(t.dataset.view)));
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-view]");
  if (el && el.dataset.view && !el.classList.contains("tab")) setView(el.dataset.view);
  const act = e.target.closest("[data-action]");
  if (act) handleAction(act.dataset.action);
});

function handleAction(action) {
  if (action === "new-chat") return newConversation();
  if (action === "history") return setView("history");
  if (action === "new-task") return newTaskSheet();
  if (action === "add-memory") return memorySheet();
  if (action === "logout") return api("/admin/api/logout", { method: "POST" }).then(() => location.reload());
  if (action === "save-settings") return saveSettings();
}

/* ---------- boot ---------- */
async function boot() {
  state.bootstrap = await api("/assistant/api/bootstrap");
  state.prefs = (await api("/assistant/api/preferences")).preferences || {};
  const hour = new Date().getHours();
  $("#greeting").textContent = hour < 5 ? "Dobrej nocy" : hour < 12 ? "Dzień dobry" : hour < 18 ? "Dobry dzień" : "Dobry wieczór";
  $("#home-models").textContent = `${state.bootstrap.policy.routable_models} ${tr("modeli")}`;
  $("#home-providers").textContent = `${state.bootstrap.policy.routable_providers} ${tr("providerów")}`;
  const models = state.bootstrap.aliases.concat(state.bootstrap.models.slice(0, 8));
  const opts = Array.from(new Set(["hydra-auto", ...models])).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  $("#model-select").innerHTML = opts;
  $("#set-model").innerHTML = opts;
  $("#mem-enabled").checked = state.bootstrap.memory_enabled !== false;
  if (navigator.onLine) $("#net-dot").classList.remove("off"); else $("#net-dot").classList.add("off");
}

/* ---------- home ---------- */
async function loadHome() {
  try {
    const b = await api("/assistant/api/bootstrap");
    state.bootstrap = b;
    $("#home-models").textContent = `${b.policy.routable_models} ${tr("modeli")}`;
    $("#home-providers").textContent = `${b.policy.routable_providers} ${tr("providerów")}`;
    $("#home-sub").textContent = b.policy.api_cost_pln === undefined
      ? "Twój prywatny asystent. Bez chmury, bez rachunków."
      : "Twój prywatny asystent. Koszt API: 0.00 PLN.";
  } catch { /* offline */ }
}

/* ---------- chat ---------- */
async function newConversation() {
  const c = await api("/assistant/api/conversations", { method: "POST", body: { model: $("#model-select").value || "hydra-auto" } });
  state.conversation = { id: c.id, title: c.title, model: c.model };
  state.messages = [];
  renderMessages();
  $("#chat-title").textContent = c.title;
  $("#chat-meta").textContent = "";
  setView("chat");
  $("#input").focus();
}

async function openConversation(id) {
  const data = await api(`/assistant/api/conversations/${id}`);
  state.conversation = data.conversation;
  state.messages = data.messages;
  $("#chat-title").textContent = state.conversation.title;
  $("#chat-meta").textContent = state.conversation.model || "";
  $("#model-select").value = state.conversation.model || "hydra-auto";
  renderMessages();
  setView("chat");
}

function renderMessages() {
  const host = $("#messages");
  host.innerHTML = state.messages.map((m, i) => msgHtml(m, i)).join("") || `
    <div class="empty" style="margin-top:40px">Zacznij rozmowę. Możesz też poprosić o zadanie w tle.</div>`;
  host.scrollTop = host.scrollHeight;
}

function msgHtml(m, idx) {
  if (m.role === "tool") {
    return `<div class="msg tool"><div class="who">narzędzie</div><div class="body">${esc((m.content || "").slice(0, 1200))}</div></div>`;
  }
  const streaming = m.__streaming ? " __streaming" : "";
  return `<div class="msg ${m.role}${streaming}" data-idx="${idx}">
    <div class="who">${m.role === "user" ? "ty" : "hydra"}</div>
    <div class="body">${md(m.content || "")}</div>
    ${m.role === "assistant" ? `<div class="foot">
      <button data-copy="${idx}">kopiuj</button>
      <button data-regen="${idx}">regeneruj</button>
      ${m.provider ? `<span>${esc(m.provider)} · ${esc(m.model || "")}</span>` : ""}
      ${m.tokens ? `<span>${m.tokens} tok</span>` : ""}
    </div>` : ""}
  </div>`;
}

document.addEventListener("click", async (e) => {
  const copy = e.target.closest("[data-copy]");
  if (copy) {
    const m = state.messages[Number(copy.dataset.copy)];
    try { await navigator.clipboard.writeText(m.content || ""); toast("Skopiowano"); } catch { toast("Nie udało się skopiować"); }
    return;
  }
  const regen = e.target.closest("[data-regen]");
  if (regen) { await regenerate(); return; }
});

$("#input").addEventListener("input", () => {
  const el = $("#input");
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 140) + "px";
});
$("#input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && window.matchMedia("(min-width: 900px)").matches) {
    e.preventDefault();
    send();
  }
});
$("#send").addEventListener("click", () => (state.streaming ? stopStreaming() : send()));

async function send() {
  const text = $("#input").value.trim();
  if (!text || state.streaming) return;
  if (!state.conversation) await newConversation();
  $("#input").value = "";
  $("#input").style.height = "auto";

  state.messages.push({ role: "user", content: text });
  renderMessages();

  const assistant = { role: "assistant", content: "", __streaming: true };
  state.messages.push(assistant);
  renderMessages();
  state.streaming = true;
  setSendState();

  const controller = new AbortController();
  state.abort = controller;
  const model = $("#model-select").value || "hydra-auto";

  try {
    const res = await fetch(`/assistant/api/conversations/${state.conversation.id}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: text, model, stream: true }),
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (res.status === 401) { showLogin(); return; }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    $("#stream-meta").textContent = "generowanie…";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const line = part.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        let obj;
        try { obj = JSON.parse(line.slice(6)); } catch { continue; }
        if (obj.type === "stage") {
          const labels = {
            context: "przygotowuję kontekst",
            routing: "wybieram model",
            generating: "generuję odpowiedź",
            skill: "narzędzie HYDRA",
            done: "gotowe",
          };
          const ms = obj.ms ? ` (${obj.ms} ms)` : "";
          $("#stream-meta").textContent = (labels[obj.stage] || obj.stage) + ms;
        } else if (obj.type === "chunk") {
          assistant.content += obj.text;
          updateStreamingBubble(assistant.content);
        } else if (obj.type === "message") {
          assistant.content = obj.content;
          updateStreamingBubble(assistant.content);
        } else if (obj.type === "done") {
          state.contextMemories = obj.context_memories || [];
          assistant.__streaming = false;
          assistant.provider = obj.provider;
          assistant.model = obj.model;
          assistant.tokens = obj.tokens;
          $("#chat-meta").textContent = `${obj.provider || ""} · ${obj.model || ""}`;
          $("#stream-meta").textContent = obj.tokens ? `${obj.tokens} tok` : "";
        } else if (obj.type === "error") {
          assistant.__streaming = false;
          assistant.content = assistant.content || "Błąd: " + JSON.stringify(obj.error).slice(0, 300);
        }
      }
    }
  } catch (err) {
    assistant.__streaming = false;
    if (String(err.name) !== "AbortError") assistant.content = assistant.content || `Błąd połączenia: ${err.message}`;
    else if (!assistant.content) state.messages = state.messages.filter((m) => m !== assistant);
  } finally {
    state.streaming = false;
    state.abort = null;
    setSendState();
    renderMessages();
    $("#stream-meta").textContent = "";
    if (state.view === "history") loadHistory();
  }
}

function updateStreamingBubble(content) {
  const nodes = $$(".msg.__streaming .body");
  const el = nodes[nodes.length - 1];
  if (el) {
    el.innerHTML = md(content) + '<span class="typing"><i>·</i><i>·</i><i>·</i></span>';
    const host = $("#messages");
    host.scrollTop = host.scrollHeight;
  }
}

function stopStreaming() {
  if (state.abort) state.abort.abort();
}

function setSendState() {
  const btn = $("#send");
  btn.classList.toggle("stop", state.streaming);
  btn.innerHTML = state.streaming
    ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>'
    : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 12h13m0 0-5-5m5 5-5 5"/></svg>';
}

async function regenerate() {
  if (!state.conversation || state.streaming) return;
  try {
    const r = await api(`/assistant/api/conversations/${state.conversation.id}/regenerate`, {
      method: "POST", body: { model: $("#model-select").value || "hydra-auto" },
    });
    state.messages = (await api(`/assistant/api/conversations/${state.conversation.id}`)).messages;
    renderMessages();
    $("#chat-meta").textContent = `${r.provider || ""} · ${r.model || ""}`;
  } catch (e) { toast(String(e.message)); }
}

/* ---------- history ---------- */
async function loadHistory(q = "") {
  const data = await api(`/assistant/api/conversations?q=${encodeURIComponent(q)}`);
  const host = $("#hist-list");
  if (!data.conversations.length) {
    host.innerHTML = '<div class="empty">Brak rozmów.</div>';
    return;
  }
  const groups = {};
  for (const c of data.conversations) {
    const d = new Date(c.updated_at);
    const today = new Date();
    const key = d.toDateString() === today.toDateString() ? "Dzisiaj"
      : (today - d) < 6 * 864e5 ? "Ten tydzień" : "Starsze";
    (groups[key] = groups[key] || []).push(c);
  }
  host.innerHTML = Object.entries(groups).map(([label, items]) => `
    <div class="section-label">${label}</div>
    ${items.map((c) => `
      <div class="row-item" data-open="${c.id}">
        <div class="row-main">
          <div class="row-title">${c.pinned ? "★ " : ""}${esc(c.title)}</div>
          <div class="row-sub">${new Date(c.updated_at).toLocaleString(hydraI18n.locale(), { hour12: false })} · ${c.message_count} ${tr("wiad.")}</div>
        </div>
        <button class="icon-btn" data-menu="${c.id}" title="Opcje">
          <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="6" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18" cy="12" r="1.6"/></svg>
        </button>
      </div>`).join("")}`).join("");
}

$("#hist-search")?.addEventListener("input", (e) => loadHistory(e.target.value));

document.addEventListener("click", async (e) => {
  const open = e.target.closest("[data-open]");
  if (open && !e.target.closest("[data-menu]")) return openConversation(open.dataset.open);
  const menu = e.target.closest("[data-menu]");
  if (menu) return conversationMenu(menu.dataset.menu);
});

async function conversationMenu(id) {
  const data = await api(`/assistant/api/conversations/${id}`);
  const c = data.conversation;
  sheet(`
    <h3>${esc(c.title)}</h3>
    <div class="actions" style="flex-direction:column;gap:8px;margin-top:6px">
      <button class="pill" data-cm="rename">Zmień nazwę</button>
      <button class="pill" data-cm="pin">${c.pinned ? "Odepnij" : "Przypnij"}</button>
      <button class="pill" data-cm="archive">Archiwizuj</button>
      <button class="pill" data-cm="export">Eksportuj</button>
      <button class="pill" data-cm="delete" style="color:var(--bad)">Usuń</button>
    </div>
  `, (root) => {
    root.addEventListener("click", async (ev) => {
      const btn = ev.target.closest("[data-cm]");
      if (!btn) return;
      const kind = btn.dataset.cm;
      if (kind === "rename") {
        const title = prompt("Nowa nazwa", c.title);
        if (!title) return;
        await api(`/assistant/api/conversations/${id}`, { method: "PATCH", body: { title } });
      } else if (kind === "pin") {
        await api(`/assistant/api/conversations/${id}`, { method: "PATCH", body: { pinned: !c.pinned } });
      } else if (kind === "archive") {
        await api(`/assistant/api/conversations/${id}`, { method: "PATCH", body: { archived: true } });
      } else if (kind === "export") {
        const ex = await api(`/assistant/api/conversations/${id}/export`);
        const blob = new Blob([ex.markdown], { type: "text/markdown" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = ex.filename;
        a.click();
        return;
      } else if (kind === "delete") {
        if (!confirm("Usunąć rozmowę bezpowrotnie?")) return;
        await api(`/assistant/api/conversations/${id}`, { method: "DELETE" });
        if (state.conversation?.id === id) { state.conversation = null; state.messages = []; setView("home"); }
      }
      closeSheet();
      loadHistory();
    });
  });
}

/* ---------- automations ---------- */
async function loadAutomations() {
  const box = $("#automation-list");
  if (!box) return;
  try {
    const data = await api("/assistant/api/automations");
    const items = data.automations || [];
    if (!items.length) {
      box.innerHTML = '<div class="empty">Brak automatyzacji. Poproś asystenta w czacie.</div>';
      return;
    }
    box.innerHTML = items.map((a) => `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${esc(a.name)}</div>
          <div class="row-sub">${esc(a.trigger_text || "")}${a.next_run_at ? " · " + tr("następne") + " " + new Date(a.next_run_at).toLocaleString(hydraI18n.locale(), { hour12: false }) : ""}</div>
          <div class="row-sub">${a.last_status ? tr("ostatnio: ") + esc(a.last_status) : "brak uruchomień"}${a.status === "proposed" ? " · czeka na zatwierdzenie" : ""}</div>
          <div class="actions" style="gap:8px;margin-top:8px">
            <button class="pill" data-auto="run" data-id="${a.id}">Uruchom</button>
            <button class="pill" data-auto="${a.status === "active" ? "pause" : "resume"}" data-id="${a.id}">${a.status === "active" ? "Pauza" : "Wznów"}</button>
            <button class="pill" data-auto="delete" data-id="${a.id}" style="color:var(--bad)">Usuń</button>
          </div>
        </div>
        <span class="tag ${a.status === "active" ? "ok" : a.status === "proposed" ? "warn" : "bad"}">${esc(a.status)}</span>
      </div>`).join("");
  } catch (err) {
    box.innerHTML = `<div class="empty">${esc(err.message || "Błąd")}</div>`;
  }
}

document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-auto]");
  if (!btn) return;
  const id = btn.dataset.id;
  const action = btn.dataset.auto;
  try {
    if (action === "delete") {
      await api(`/assistant/api/automations/${id}`, { method: "DELETE" });
    } else {
      await api(`/assistant/api/automations/${id}/${action}`, { method: "POST" });
    }
    loadAutomations();
  } catch (err) {
    sheet(`<h3>Nie udało się</h3><div class="row-sub">${esc(err.message || "Błąd")}</div>`);
  }
});

/* ---------- tasks ---------- */
async function loadTasks() {
  const data = await api("/assistant/api/tasks");
  const counts = {};
  for (const t of data.tasks) counts[t.status] = (counts[t.status] || 0) + 1;
  $("#task-summary").innerHTML = `
    <div class="metric"><div class="k">W kolejce</div><div class="v">${(counts.queued || 0) + (counts.waiting_quota || 0)}</div><div class="s">czeka na wykonanie</div></div>
    <div class="metric"><div class="k">W toku</div><div class="v">${counts.running || 0}</div><div class="s">wykonywane teraz</div></div>`;
  $("#task-list").innerHTML = data.tasks.map((t) => `
    <div class="row-item" data-task="${t.id}">
      <div class="row-main">
        <div class="row-title">${esc(t.title || "Zadanie")}</div>
        <div class="row-sub">${esc(t.status)} · ${new Date(t.created_at).toLocaleString(hydraI18n.locale(), { hour12: false })} · ${t.tokens_used} tok</div>
      </div>
      <span class="tag ${t.status === "done" ? "ok" : t.status === "failed" || t.status === "cancelled" ? "bad" : "warn"}">${esc(t.status)}</span>
    </div>`).join("") || '<div class="empty">Brak zadań.</div>';
}

document.addEventListener("click", async (e) => {
  const row = e.target.closest("[data-task]");
  if (row) return taskDetail(row.dataset.task);
});

async function taskDetail(id) {
  const t = await api(`/assistant/api/tasks/${id}`);
  const result = t.result ? JSON.stringify(t.result, null, 2) : "";
  const events = (t.events || []).map((e) => `${new Date(e.ts).toLocaleTimeString(hydraI18n.locale())} · ${esc(e.kind)}`).join("<br>");
  sheet(`
    <h3>${esc(t.title || "Zadanie")}</h3>
    <div class="row-sub" style="margin-bottom:12px">${esc(t.status)} · ${tr("priorytet")} ${esc(t.priority)} · ${t.attempts} ${tr("prób")} · ${t.tokens_used} tok</div>
    <div class="actions" style="gap:8px">
      <button class="pill" data-t="pause">Pauza</button>
      <button class="pill" data-t="resume">Wznów</button>
      <button class="pill" data-t="retry">Ponów</button>
      <button class="pill" data-t="cancel" style="color:var(--bad)">Anuluj</button>
    </div>
    ${t.error ? `<div class="section-label">Błąd</div><div class="row-sub">${esc(t.error).slice(0, 400)}</div>` : ""}
    ${result ? `<div class="section-label">Wynik</div><pre style="white-space:pre-wrap;font-family:var(--mono);font-size:11px;color:var(--muted);max-height:240px;overflow:auto">${esc(result).slice(0, 4000)}</pre>` : ""}
    <div class="section-label">Historia</div>
    <div class="row-sub">${events || "brak zdarzeń"}</div>
  `, (root) => {
    root.addEventListener("click", async (ev) => {
      const btn = ev.target.closest("[data-t]");
      if (!btn) return;
      const action = btn.dataset.t;
      if (action === "cancel" && !confirm("Anulować zadanie?")) return;
      try {
        await api(`/assistant/api/tasks/${id}/${action}`, { method: "POST" });
        closeSheet();
        loadTasks();
      } catch (err) { toast(String(err.message)); }
    });
  });
}

function newTaskSheet() {
  sheet(`
    <h3>Nowe zadanie w tle</h3>
    <div class="row-sub" style="margin-bottom:10px">Zadanie wykona się po zamknięciu aplikacji i wznowi się po restarcie Pi.</div>
    <textarea id="nt-obj" rows="3" placeholder="Co mam zrobić?"></textarea>
    <div style="height:8px"></div>
    <select id="nt-pri"><option value="background">background</option><option value="normal" selected>normal</option><option value="high">high</option></select>
    <div style="height:12px"></div>
    <button class="pill solid" id="nt-save" style="width:100%;justify-content:center">Utwórz</button>
  `, (root) => {
    root.querySelector("#nt-save").addEventListener("click", async () => {
      const objective = root.querySelector("#nt-obj").value.trim();
      if (objective.length < 3) return toast("Opisz zadanie");
      await api("/assistant/api/tasks", { method: "POST", body: { objective, priority: root.querySelector("#nt-pri").value } });
      closeSheet();
      setView("tasks");
    });
  });
}

/* ---------- limits ---------- */
async function loadLimits() {
  const d = await api("/assistant/api/limits");
  const c = d.capacity;
  $("#limits-summary").innerHTML = `
    <div class="metric"><div class="k">Koszt API</div><div class="v">0.00</div><div class="s">PLN · tylko darmowe</div></div>
    <div class="metric"><div class="k">Dziś</div><div class="v">${d.totals.requests_24h}</div><div class="s">${d.totals.tokens_24h} ${tr("tokenów")}</div></div>
    <div class="metric"><div class="k">Teoretycznie / dzień</div><div class="v">${c.theoretical_daily_requests ?? "?"}</div><div class="s">suma limitów, niezależność nieudowodniona</div></div>
    <div class="metric"><div class="k">Zweryfikowane</div><div class="v">${c.aggregate_daily_requests === null ? "—" : c.aggregate_daily_requests}</div><div class="s">${c.independence_verified ? "potwierdzone" : "brak potwierdzenia"}</div></div>`;
  const rows = [];
  for (const p of d.providers) for (const m of p.models) rows.push({ p, m });
  $("#limits-list").innerHTML = rows.map(({ p, m }) => {
    const day = (m.quota || {}).day || {};
    const left = day.requests_remaining;
    return `<div class="row-item">
      <div class="row-main">
        <div class="row-title">${esc(m.id)}</div>
        <div class="row-sub">${esc(p.id)} · ${esc(m.limits_source)} · ${left === null || left === undefined ? "limit unknown" : left + " / " + (day.requests_limit ?? "?") + " " + tr("pozostało")}</div>
      </div>
      <span class="tag ${p.routable ? "ok" : ""}">${p.routable ? "routable" : "blocked"}</span>
    </div>`;
  }).join("") || '<div class="empty">Brak danych.</div>';
}

/* ---------- memory ---------- */
async function loadMemory() {
  const [mems, prefs] = await Promise.all([api("/assistant/api/memories"), api("/assistant/api/preferences")]);
  $("#mem-enabled").checked = String(prefs.preferences.memory_enabled ?? "true") !== "false";
  $("#mem-list").innerHTML = mems.memories.map((m) => `
    <div class="row-item" data-mem="${m.id}">
      <div class="row-main">
        <div class="row-title">${esc(m.value)}</div>
        <div class="row-sub">${esc(m.label || tr("notatka"))} · ${new Date(m.updated_at).toLocaleDateString(hydraI18n.locale())}${m.enabled ? "" : " · wyłączona"}</div>
      </div>
      <button class="icon-btn" data-mem-del="${m.id}" title="Usuń">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 6l12 12M18 6 6 18"/></svg>
      </button>
    </div>`).join("") || '<div class="empty">Brak zapisanych faktów.</div>';
}

$("#mem-enabled")?.addEventListener("change", async (e) => {
  await api("/assistant/api/preferences", { method: "PUT", body: { memory_enabled: e.target.checked } });
  toast(e.target.checked ? "Pamięć włączona" : "Pamięć wyłączona");
});

document.addEventListener("click", async (e) => {
  const del = e.target.closest("[data-mem-del]");
  if (del) {
    if (!confirm("Usunąć ten fakt?")) return;
    await api(`/assistant/api/memories/${del.dataset.memDel}`, { method: "DELETE" });
    loadMemory();
  }
});

function memorySheet() {
  sheet(`
    <h3>Nowy fakt do zapamiętania</h3>
    <input id="nm-label" placeholder="Etykieta (np. projekt)" />
    <div style="height:8px"></div>
    <textarea id="nm-value" rows="3" placeholder="Co mam pamiętać?"></textarea>
    <div style="height:12px"></div>
    <button class="pill solid" id="nm-save" style="width:100%;justify-content:center">Zapisz</button>
  `, (root) => {
    root.querySelector("#nm-save").addEventListener("click", async () => {
      const value = root.querySelector("#nm-value").value.trim();
      if (value.length < 2) return toast("Wpisz treść");
      await api("/assistant/api/memories", { method: "POST", body: { label: root.querySelector("#nm-label").value, value } });
      closeSheet();
      loadMemory();
    });
  });
}

/* ---------- settings ---------- */
async function loadSettings() {
  const prefs = (await api("/assistant/api/preferences")).preferences || {};
  $("#set-model").value = prefs.default_model || "hydra-auto";
  $("#set-lang").value = prefs.language || "en";
  $("#set-behavior").value = prefs.behavior || "";
  $("#set-reserve").value = prefs.interactive_reserve_pct ?? 20;
  $("#set-session").textContent = "cookie sesyjne · 12 h";
  $("#set-about").innerHTML = `HYDRA · asystent na Raspberry Pi 5<br>model: ${esc(prefs.default_model || "hydra-auto")}<br>koszt API: 0.00 PLN`;
}

async function saveSettings() {
  await api("/assistant/api/preferences", {
    method: "PUT",
    body: {
      default_model: $("#set-model").value,
      language: $("#set-lang").value,
      behavior: $("#set-behavior").value,
      interactive_reserve_pct: Number($("#set-reserve").value) || 0,
    },
  });
  toast("Zapisano");
}

/* ---------- sheet ---------- */
function sheet(html, wire) {
  const host = $("#sheet");
  host.innerHTML = `<div class="sheet"><div class="sheet-card">${html}<div style="height:14px"></div>
    <button class="pill" id="sheet-close" style="width:100%;justify-content:center">Zamknij</button></div></div>`;
  host.querySelector("#sheet-close").addEventListener("click", closeSheet);
  host.querySelector(".sheet").addEventListener("click", (e) => { if (e.target.classList.contains("sheet")) closeSheet(); });
  if (wire) wire(host);
}
function closeSheet() { $("#sheet").innerHTML = ""; }

/* ---------- network / pwa ---------- */
function netState() {
  const off = !navigator.onLine;
  $("#offline").classList.toggle("on", off);
  const dot = $("#net-dot");
  if (dot) dot.classList.toggle("off", off);
}
window.addEventListener("online", () => { netState(); toast("Połączono"); });
window.addEventListener("offline", () => { netState(); });

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  state.installEvent = e;
  toast("Możesz zainstalować HYDRA");
});
$("#btn-install")?.addEventListener("click", async () => {
  if (state.installEvent) {
    state.installEvent.prompt();
    state.installEvent = null;
    return;
  }
  toast("Menu przeglądarki → Dodaj do ekranu głównego");
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/app/sw.js").catch(() => {}));
}

/* ---------- start ---------- */
(async function start() {
  netState();
})();


/* ================= Phase 5.1: memory, users, temporary chats ================= */

async function renderMemory() {
  const cats = ["episodic", "semantic", "behavioral", "decision", "project", "procedural"];
  const active = state.memCat || "";
  const [summary, prefs] = await Promise.all([
    api("/assistant/api/memories/summary"),
    api("/assistant/api/preferences"),
  ]);
  const list = await api(`/assistant/api/memories?category=${encodeURIComponent(active)}`);
  $("#mem-enabled").checked = String(prefs.preferences.memory_enabled ?? "true") !== "false";

  const chip = (id, label, n) => `<button class="pill" data-mcat="${id}" style="padding:7px 14px;font-size:12px;${active === id ? "border-color:var(--text);color:var(--text)" : ""}">${label}${n !== undefined ? ` <span style="color:var(--dim)">${n}</span>` : ""}</button>`;
  const counts = summary.by_category || {};
  const total = cats.reduce((a, c) => a + ((counts[c] || {}).total || 0), 0);

  $("#mem-list").innerHTML = `
    <div class="grid2" style="margin-bottom:14px">
      <div class="metric"><div class="k">Zapisane fakty</div><div class="v">${summary.total}</div><div class="s">lokalnie, na Pi</div></div>
      <div class="metric"><div class="k">Projekty</div><div class="v">${(summary.projects || []).filter((p) => p.project !== "(none)").length}</div><div class="s">z pamięci</div></div>
    </div>
    <div class="actions" style="justify-content:flex-start;margin-bottom:14px;gap:8px">
      ${chip("", "wszystko", total)}${cats.map((c) => chip(c, c, (counts[c] || {}).total || 0)).join("")}
    </div>
    ${(summary.projects || []).filter((p) => p.project !== "(none)").length ? `<div class="row-sub" style="margin-bottom:10px">${tr("projekty:")} ${summary.projects.filter((p) => p.project !== "(none)").map((p) => `${esc(p.project)} (${p.count})`).join(" · ")}</div>` : ""}
    <div class="actions" style="justify-content:flex-start;margin-bottom:14px;gap:8px">
      <button class="pill" data-memact="add">+ fakt</button>
      <button class="pill" data-memact="export">eksport</button>
      <button class="pill" data-memact="consolidate">konsoliduj</button>
      <button class="pill" data-memact="search">szukaj</button>
    </div>
    <div id="mem-search-host"></div>
    ${(list.memories || []).map((m) => `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${esc(m.value)}</div>
          <div class="row-sub">${esc(m.category)} · ${esc(m.origin)} · ${Math.round((m.confidence || 0) * 100)}% · ${esc(m.label || tr("notatka"))}${m.project ? " · " + esc(m.project) : ""}</div>
        </div>
        <button class="icon-btn" data-mem-edit="${m.id}" title="Edytuj">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M4 20h4l10-10-4-4L4 16z"/></svg>
        </button>
        <button class="icon-btn" data-mem-del="${m.id}" title="Usuń">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M6 6l12 12M18 6 6 18"/></svg>
        </button>
      </div>`).join("") || '<div class="empty">Brak pamięci w tej kategorii.</div>'}`;
}

document.addEventListener("click", async (e) => {
  const cat = e.target.closest("[data-mcat]");
  if (cat) { state.memCat = cat.dataset.mcat; return renderMemory(); }
  const memact = e.target.closest("[data-memact]");
  if (memact) return memoryAction(memact.dataset.memact);
  const edit = e.target.closest("[data-mem-edit]");
  if (edit) {
    const id = edit.dataset.memEdit;
    const value = prompt("Nowa treść (stara wersja zostanie oznaczona jako zastąpiona)");
    if (!value) return;
    await api(`/assistant/api/memories/${id}`, { method: "PATCH", body: { value } });
    return renderMemory();
  }
});

async function memoryAction(kind) {
  if (kind === "add") return memorySheet();
  if (kind === "export") {
    const ex = await api("/assistant/api/memories/export");
    const blob = new Blob([ex.markdown], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "hydra-memory.md";
    a.click();
    return;
  }
  if (kind === "consolidate") {
    const r = await api("/assistant/api/memories/consolidate", { method: "POST", body: {} });
    toast(`${tr("Scalono")} ${r.merged} ${tr("z")} ${r.scanned} ${tr("rekordów")}`);
    return renderMemory();
  }
  if (kind === "search") {
    const q = prompt("Szukaj w pamięci");
    if (!q) return;
    const r = await api(`/assistant/api/memories?q=${encodeURIComponent(q)}`);
    $("#mem-search-host").innerHTML = `<div class="row-sub" style="margin-bottom:10px">${tr("wyniki dla")} „${esc(q)}”: ${r.memories.length}</div>`;
    return;
  }
}

$("#btn-temp")?.addEventListener("click", async () => {
  const make = !state.temporary;
  const c = await api("/assistant/api/conversations", { method: "POST", body: { model: $("#model-select").value || "hydra-auto", temporary: make } });
  state.conversation = { id: c.id, title: c.title, model: c.model, temporary: make };
  state.temporary = make;
  state.messages = [];
  renderMessages();
  $("#chat-title").textContent = make ? "Rozmowa tymczasowa" : c.title;
  $("#chat-meta").textContent = make ? "bez pamięci" : "";
  toast(make ? "Tryb tymczasowy: nic nie trafi do pamięci" : "Tryb normalny");
});

$("#btn-context")?.addEventListener("click", () => {
  const mems = state.contextMemories || [];
  sheet(`<h3>Kontekst użyty w odpowiedzi</h3>` + (mems.length ? mems.map((m) => `
    <div class="row-item"><div class="row-main">
      <div class="row-title">${esc(m.value)}</div>
      <div class="row-sub">${esc(m.category)} · ${esc(m.origin)}${m.project ? " · " + esc(m.project) : ""}</div>
    </div></div>`).join("") : '<div class="empty">Brak pamięci użytych w tej odpowiedzi.</div>'));
});

async function usersSheet() {
  const data = await api("/assistant/api/users");
  sheet(`<h3>Użytkownicy</h3>
    ${data.users.map((u) => `
      <div class="row-item">
        <div class="row-main">
          <div class="row-title">${esc(u.username)} ${u.role === "admin" ? "· admin" : ""}${u.enabled ? "" : " · wyłączony"}</div>
          <div class="row-sub">${u.conversations} ${tr("rozmów")} · ${u.memories} ${tr("pamięci")} · ${u.tasks} ${tr("zadań")}</div>
        </div>
        <button class="pill" data-urole="${u.id}" data-current="${u.role}">${u.role === "admin" ? "→ user" : "→ admin"}</button>
        <button class="pill" data-utoggle="${u.id}" data-enabled="${u.enabled}">${u.enabled ? "wyłącz" : "włącz"}</button>
        <button class="icon-btn" data-udel="${u.id}" title="Usuń">×</button>
      </div>`).join("")}
    <div class="section-label">Nowy użytkownik</div>
    <input id="nu-name" placeholder="nazwa (a-z0-9._-)" />
    <div style="height:8px"></div>
    <input id="nu-pass" type="password" placeholder="hasło (min. 10 znaków)" />
    <div style="height:8px"></div>
    <select id="nu-role"><option value="user">user</option><option value="admin">admin</option></select>
    <div style="height:12px"></div>
    <button class="pill solid" id="nu-create" style="width:100%;justify-content:center">Utwórz</button>
  `, (root) => {
    root.addEventListener("click", async (ev) => {
      const role = ev.target.closest("[data-urole]");
      if (role) {
        await api(`/assistant/api/users/${role.dataset.urole}`, { method: "PATCH", body: { role: role.dataset.current === "admin" ? "user" : "admin" } });
        return usersSheet();
      }
      const tog = ev.target.closest("[data-utoggle]");
      if (tog) {
        await api(`/assistant/api/users/${tog.dataset.utoggle}`, { method: "PATCH", body: { enabled: tog.dataset.enabled !== "true" } });
        return usersSheet();
      }
      const del = ev.target.closest("[data-udel]");
      if (del) {
        if (!confirm("Usunąć użytkownika wraz z jego rozmowami, pamięcią i zadaniami?")) return;
        await api(`/assistant/api/users/${del.dataset.udel}`, { method: "DELETE" });
        return usersSheet();
      }
      if (ev.target.id === "nu-create") {
        const username = root.querySelector("#nu-name").value.trim();
        const password = root.querySelector("#nu-pass").value;
        try {
          await api("/assistant/api/users", { method: "POST", body: { username, password, role: root.querySelector("#nu-role").value } });
          toast(tr("Utworzono") + " " + username);
          usersSheet();
        } catch (err) { toast(String(err.message)); }
      }
    });
  });
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest('[data-action="users"], [data-action="context"]');
  if (!btn) return;
  if (btn.dataset.action === "users") usersSheet();
  if (btn.dataset.action === "context") $("#btn-context")?.click();
});

/* ================= Phase 5.2: embeddings + LLM extraction ================= */

document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-memact]");
  if (!btn) return;
  if (btn.dataset.memact === "reembed") {
    btn.disabled = true;
    try {
      const r = await api("/assistant/api/memories/reembed", { method: "POST", body: { limit: 100 } });
      toast(`Zaindeksowano ${r.embedded} rekordów (${r.model || "model"})`);
    } catch (err) { toast(String(err.message)); }
    btn.disabled = false;
    return renderMemory();
  }
});

const _origRenderMemory = renderMemory;
renderMemory = async function () {
  await _origRenderMemory();
  try {
    const st = await api("/assistant/api/embeddings/status");
    const host = document.querySelector("#mem-list .actions");
    if (host && !host.querySelector("[data-emb]")) {
      const chip = document.createElement("span");
      chip.dataset.emb = "1";
      chip.className = "row-sub";
      chip.style.marginLeft = "4px";
      chip.textContent = st.status === "ready" ? "embeddings: aktywne" : `embeddings: ${st.status}`;
      host.appendChild(chip);
      if (st.status === "ready") {
        const b = document.createElement("button");
        b.className = "pill";
        b.dataset.memact = "reembed";
        b.textContent = "indeksuj";
        host.appendChild(b);
      }
    }
  } catch { /* ignore */ }
};

/* ================= Phase 5.3: desktop sidebar ================= */

async function loadSidebar() {
  try {
    const data = await api("/assistant/api/conversations?limit=40");
    const items = (c) => `<button class="sb-item${state.conversation && state.conversation.id === c.id ? " active" : ""}" data-open="${c.id}" title="${esc(c.title)}">${esc(c.title)}</button>`;
    const pinned = data.conversations.filter((c) => c.pinned);
    const recent = data.conversations.filter((c) => !c.pinned);
    const pl = document.getElementById("sb-pinned-label");
    if (pl) pl.style.display = pinned.length ? "block" : "none";
    const pe = document.getElementById("sb-pinned");
    if (pe) pe.innerHTML = pinned.map(items).join("");
    const re = document.getElementById("sb-recent");
    if (re) re.innerHTML = recent.slice(0, 14).map(items).join("") || '<div class="row-sub" style="padding:6px 10px">Brak rozmów</div>';
    const b = state.bootstrap;
    const u = document.getElementById("sb-user");
    if (u && b) u.textContent = `${b.user.username}${b.user.role === "admin" ? " · admin" : ""}`;
  } catch { /* offline */ }
}

document.addEventListener("click", (e) => {
  const collapse = e.target.closest("#sb-collapse");
  if (collapse) {
    const sb = document.getElementById("sidebar");
    sb.classList.toggle("collapsed");
    try { localStorage.setItem("hydra_sb", sb.classList.contains("collapsed") ? "1" : "0"); } catch {}
    return;
  }
  const nav = e.target.closest(".sb-item[data-view]");
  if (nav) { setView(nav.dataset.view); return; }
});

try {
  if (localStorage.getItem("hydra_sb") === "1") document.getElementById("sidebar")?.classList.add("collapsed");
} catch {}

const _origSetView = setView;
setView = function (view) {
  _origSetView(view);
  if (window.innerWidth >= 900) loadSidebar();
};
const _origOpen = openConversation;
openConversation = async function (id) {
  await _origOpen(id);
  if (window.innerWidth >= 900) loadSidebar();
};
const _origNew = newConversation;
newConversation = async function () {
  await _origNew();
  if (window.innerWidth >= 900) loadSidebar();
};

/* Enter sends, Shift+Enter newline — on every layout */
$("#input")?.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    if (!state.streaming) send();
  }
});

/* keep composer above the virtual keyboard */
if (window.visualViewport) {
  const fit = () => {
    const vv = window.visualViewport;
    document.documentElement.style.setProperty("--kb", `${Math.max(0, window.innerHeight - vv.height - vv.offsetTop)}px`);
  };
  window.visualViewport.addEventListener("resize", fit);
  window.visualViewport.addEventListener("scroll", fit);
  fit();
}

/* ================= Phase 5.5: passwordless onboarding ================= */

function showOnboarding(enrollmentAllowed) {
  $("#login").classList.add("hidden");
  $("#shell").classList.add("hidden");
  $("#onboarding").classList.remove("hidden");
  const code = $("#onb-code");
  if (code) code.style.display = enrollmentAllowed ? "none" : "block";
  if (!enrollmentAllowed) {
    const sub = $("#onb-sub");
    if (sub) sub.textContent = "Podaj kod parowania od administratora lub z innego urządzenia.";
  }
  setTimeout(() => ($("#onb-name") || {}).focus?.(), 60);
}

async function doOnboarding() {
  const name = ($("#onb-name")?.value || "").trim();
  const code = ($("#onb-code")?.value || "").trim();
  if (!code && name.length < 2) { $("#onb-err").textContent = "Wpisz imię albo kod parowania."; return; }
  try {
    const r = await api("/assistant/api/onboarding", { method: "POST", body: { display_name: name, code } });
    if (!r.ok) throw new Error("onboarding failed");
    $("#onboarding").classList.add("hidden");
    showApp();
    await boot();
    setView("home");
  } catch (err) {
    $("#onb-err").textContent = "Nie udało się: " + String(err.message);
  }
}

$("#onb-go")?.addEventListener("click", doOnboarding);
$("#onb-code")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doOnboarding(); });
$("#onb-name")?.addEventListener("keydown", (e) => { if (e.key === "Enter") doOnboarding(); });
$("#onb-admin")?.addEventListener("click", () => {
  $("#onboarding").classList.add("hidden");
  showLogin();
});

async function startFlow() {
  try {
    const st = await (await fetch("/assistant/api/onboarding/status", { credentials: "same-origin" })).json();
    if (!st.needs_onboarding) {
      showApp();
      await boot();
      const hash = (location.hash || "").replace("#", "");
      if (hash === "chat") {
        const data = await api("/assistant/api/conversations?limit=1");
        if (data.conversations.length) await openConversation(data.conversations[0].id);
        else setView("home");
      } else {
        setView(["home", "history", "tasks", "limits", "memory", "settings"].includes(hash) ? hash : "home");
      }
      return;
    }
    const s = await (await fetch("/admin/api/session", { credentials: "same-origin" })).json().catch(() => ({ authenticated: false }));
    if (s.authenticated) { showApp(); await boot(); setView("home"); return; }
    showOnboarding(st.enrollment_allowed !== false);
  } catch {
    showLogin();
  }
}

const _origLoadSettings52 = loadSettings;
loadSettings = async function () {
  await _origLoadSettings52();
  try {
    const me = await api("/assistant/api/devices");
    const host = document.querySelector("#view-settings .center");
    if (!host || host.querySelector("#dev-block")) return;
    const div = document.createElement("div");
    div.id = "dev-block";
    div.innerHTML = `<div class="section-label">Urządzenia</div>
      ${(me.devices || []).map((d) => `<div class="row-item"><div class="row-main">
        <div class="row-title">${esc(d.label || "urządzenie")}${d.revoked ? " · unieważnione" : ""}</div>
        <div class="row-sub">${d.created_at ? new Date(d.created_at).toLocaleDateString(hydraI18n.locale()) : ""}${d.last_seen ? " · " + tr("ostatnio") + " " + new Date(d.last_seen).toLocaleString(hydraI18n.locale()) : ""}</div>
      </div>${d.revoked ? "" : `<button class="pill" data-dev-revoke="${d.id}">Unieważnij</button>`}</div>`).join("")}
      <div style="height:10px"></div>
      <button class="pill" data-dev-pair="1">Sparuj inne urządzenie</button>
      <div class="row-sub" id="pair-out" style="margin-top:8px"></div>`;
    host.appendChild(div);
  } catch { /* ignore */ }
};

document.addEventListener("click", async (e) => {
  const rev = e.target.closest("[data-dev-revoke]");
  if (rev) {
    if (!confirm("Unieważnić to urządzenie? Będzie trzeba sparować je ponownie.")) return;
    await api(`/assistant/api/devices/${rev.dataset.devRevoke}`, { method: "DELETE" });
    return loadSettings();
  }
  const pair = e.target.closest("[data-dev-pair]");
  if (pair) {
    const r = await api("/assistant/api/devices/pair-code", { method: "POST" });
    const out = $("#pair-out");
    if (out) out.textContent = `${tr("Kod:")} ${r.code} — ${tr("ważny")} ${r.expires_in_minutes} ${tr("min.")} ${tr("Wpisz go na nowym urządzeniu.")}`;
  }
});

startFlow();

/* ================= Phase 7: skills, railway briefing ================= */

async function renderBriefing() {
  const host = document.querySelector("#view-home .scroll");
  if (!host) return;
  let card = document.getElementById("briefing-card");
  if (!card) {
    card = document.createElement("div");
    card.id = "briefing-card";
    card.className = "card";
    card.style.cssText = "max-width:760px;margin:26px auto 0;text-align:left;width:100%";
    host.appendChild(card);
  }
  try {
    const b = await api("/assistant/api/briefing");
    const routes = b.routes || [];
    if (!routes.length) {
      card.innerHTML = `<h2>Kolej</h2><div class="row-sub">Dodaj trasę w Ustawieniach, aby widzieć najbliższe pociągi.</div>`;
      return;
    }
    card.innerHTML = `<h2>Najbliższe pociągi <span class="row-sub">${new Date().toLocaleTimeString(hydraI18n.locale(), { hour: "2-digit", minute: "2-digit" })}</span></h2>` +
      routes.map((r) => {
        const d = r.data || {};
        if (!d.available) {
          return `<div class="row-item"><div class="row-main">
            <div class="row-title">${esc(r.label)}</div>
            <div class="row-sub">${tr("niedostępne:")} ${esc(d.reason || "unknown")}${d.stale ? " · " + tr("dane sprzed") + " " + Math.round(d.stale.age_seconds / 60) + " " + tr("min") : ""}</div>
          </div><span class="tag bad">brak</span></div>`;
        }
        const rows = (d.departures || []).map((x) => {
          const mins = x.minutes_until;
          const delay = x.delay_minutes === null || x.delay_minutes === undefined ? "" : (x.delay_minutes > 0 ? `+${x.delay_minutes} min` : "punktualnie");
          const plat = x.platform ? ` · ${tr("peron")} ${esc(x.platform)}` : "";
          const when = x.expected_departure ? new Date(x.expected_departure).toLocaleTimeString(hydraI18n.locale(), { hour: "2-digit", minute: "2-digit" }) : "—";
          return `<div class="spread" style="padding:6px 0">
            <span class="mono">${esc(when)}${x.train ? " · " + esc(x.train) : ""}</span>
            <span class="row-sub">${esc(delay)}${plat}</span>
            <span class="mono" style="font-size:18px">${mins === null || mins === undefined ? "—" : mins + "'"}</span>
          </div>`;
        }).join("");
        return `<div class="row-item"><div class="row-main">
          <div class="row-title">${esc(r.label)}</div>
          <div class="row-sub">${esc(d.source || "")} · ${esc((d.sources || [{}])[0].status || "")}${d.cache && d.cache.hit ? " · z cache" : ""}</div>
          ${rows || '<div class="row-sub">Brak nadchodzących połączeń.</div>'}
        </div></div>`;
      }).join("");
  } catch (err) {
    card.innerHTML = `<h2>Kolej</h2><div class="row-sub">${esc(String(err.message)).slice(0, 160)}</div>`;
  }
}

const _origHome = loadHome;
loadHome = async function () {
  await _origHome();
  renderBriefing();
};

const _origSetView7 = setView;
setView = function (view) {
  _origSetView7(view);
  if (view === "home") renderBriefing();
};

async function saveRailway() {
  const from = ($("#rw-from")?.value || "").trim();
  const to = ($("#rw-to")?.value || "").trim();
  const walk = Number($("#rw-walk")?.value || 8);
  if (!from || !to) return toast("Podaj stację początkową i końcową");
  await api("/assistant/api/skills/railway", {
    method: "PUT",
    body: { routes: [{ from, to, label: `${from} → ${to}`, walk_minutes: walk }], walk_minutes: walk, count: 2 },
  });
  toast("Trasa zapisana");
  renderBriefing();
}

document.addEventListener("click", (e) => {
  if (e.target.closest("#rw-save")) saveRailway();
});

const _origSettings7 = loadSettings;
loadSettings = async function () {
  await _origSettings7();
  const host = document.querySelector("#view-settings .center");
  if (!host || host.querySelector("#rw-block")) return;
  const cfg = (await api("/assistant/api/skills")).skills.find((s) => s.id === "railway")?.config || {};
  const r0 = (cfg.routes || [])[0] || {};
  const div = document.createElement("div");
  div.id = "rw-block";
  div.innerHTML = `<div class="section-label">Kolej (PKP PLK)</div>
    <input id="rw-from" placeholder="Stacja początkowa" value="${esc(r0.from || "")}" />
    <div style="height:8px"></div>
    <input id="rw-to" placeholder="Stacja końcowa" value="${esc(r0.to || "")}" />
    <div style="height:8px"></div>
    <input id="rw-walk" type="number" min="0" max="60" placeholder="Droga do peronu (min)" value="${Number(cfg.walk_minutes || 8)}" />
    <div style="height:10px"></div>
    <button class="pill" id="rw-save">Zapisz trasę</button>
    <div class="row-sub" id="rw-status" style="margin-top:8px"></div>`;
  host.appendChild(div);
  const st = document.getElementById("rw-status");
  if (st) st.textContent = "Dane na żywo wymagają klucza API PKP PLK (Panel administratora).";
};

/* ================= Phase 7.1: admin data integrations + auto refresh ================= */

const _origSettings71 = loadSettings;
loadSettings = async function () {
  await _origSettings71();
  const b = state.bootstrap;
  const host = document.querySelector("#view-settings .center");
  if (!host || host.querySelector("#integr-block") || !b || b.user.role !== "admin") return;
  const div = document.createElement("div");
  div.id = "integr-block";
  div.innerHTML = `<div class="section-label">Integracje danych (administrator)</div>
    <div class="row-sub" style="margin-bottom:8px">PKP PLK Open Data — klucz jest szyfrowany i nigdy nie trafia do modeli ani do logów.</div>
    <input id="plk-key" type="password" placeholder="X-API-Key (Basic)" autocomplete="off" />
    <div style="height:10px"></div>
    <button class="pill" id="plk-save">Zapisz klucz</button>
    <div class="row-sub" id="plk-status" style="margin-top:8px"></div>`;
  host.appendChild(div);
  const st = document.getElementById("plk-status");
  const s = (await api("/assistant/api/skills")).skills.find((x) => x.id === "railway");
  if (st) st.textContent = s.credentials.railway ? "klucz zapisany" : "klucz nieustawiony — dane na żywo wyłączone";
};

document.addEventListener("click", async (e) => {
  if (!e.target.closest("#plk-save")) return;
  const input = $("#plk-key");
  const key = (input?.value || "").trim();
  if (key.length < 8) return toast("Wklej klucz API");
  try {
    await api("/assistant/api/skills/railway/credentials", { method: "PUT", body: { api_key: key } });
    input.value = "";
    const st = $("#plk-status");
    if (st) st.textContent = "klucz zapisany";
    toast("Klucz PKP PLK zapisany");
  } catch (err) { toast(String(err.message)); }
});

/* deterministic countdown refresh: local clock only, no API call */
setInterval(() => {
  const card = document.getElementById("briefing-card");
  if (!card) return;
  card.querySelectorAll("[data-dep-ts]").forEach((el) => {
    const ts = el.getAttribute("data-dep-ts");
    const mins = Math.floor((new Date(ts) - new Date()) / 60000);
    el.textContent = isNaN(mins) ? "—" : (mins >= 0 ? `${mins}'` : "odjechał");
  });
}, 30000);

/* ================= Phase 7.1: structured railway settings ================= */

async function renderRailwaySection() {
  const host = document.querySelector("#view-settings .center");
  if (!host) return;
  document.getElementById("rw-block")?.remove();
  if (host.querySelector("#railway-section")) return;

  const s = (await api("/assistant/api/skills")).skills.find((x) => x.id === "railway") || {};
  const cfg = s.config || {};
  const routes = cfg.routes || [];
  const b = await api("/assistant/api/briefing");
  const brief = b.briefing || {};
  const fwd = routes[0] || {};
  const rev = routes[1] || {};

  const details = document.createElement("details");
  details.id = "railway-section";
  details.style.cssText = "margin:18px 0;border:1px solid var(--line);border-radius:16px;padding:14px 16px";
  details.innerHTML = `
    <summary style="cursor:pointer;font-size:15px">Kolej i briefing poranny</summary>
    <div class="row-sub" style="margin:10px 0 6px">Status: ${s.credentials && s.credentials.railway ? "klucz zapisany" : "brak klucza"} ·
      ${esc((b.routes && b.routes[0] && b.routes[0].data && b.routes[0].data.reason) || "gotowe")}</div>

    <div class="section-label">Trasa do pracy</div>
    <label class="row-sub" for="rw-from">Stacja początkowa</label>
    <input id="rw-from" placeholder="np. Warszawa Ursus Północny" value="${esc(fwd.from || "")}" />

    <label class="row-sub" for="rw-to" style="display:block;margin-top:8px">Stacja docelowa</label>
    <input id="rw-to" placeholder="np. Warszawa Ochota" value="${esc(fwd.to || "")}" />

    <label class="row-sub" for="rw-walk" style="display:block;margin-top:8px">Droga na peron (minuty)</label>
    <input id="rw-walk" type="number" min="0" max="60" value="${Number(cfg.walk_minutes || 8)}" />

    <label class="row-sub" for="rw-count" style="display:block;margin-top:8px">Liczba połączeń (1–4)</label>
    <input id="rw-count" type="number" min="1" max="4" value="${Number(cfg.count || 2)}" />

    <label class="hstack" style="gap:8px;margin-top:12px;font-size:13px;color:var(--muted)">
      <input type="checkbox" id="rw-reverse" style="width:auto" ${rev.from ? "checked" : ""} /> Dodaj trasę powrotną
    </label>
    <div id="rw-rev-fields" style="display:${rev.from ? "block" : "none"}">
      <label class="row-sub" for="rw-rev-from" style="display:block;margin-top:8px">Powrót — stacja początkowa</label>
      <input id="rw-rev-from" value="${esc(rev.from || "")}" placeholder="np. Warszawa Ochota" />
      <label class="row-sub" for="rw-rev-to" style="display:block;margin-top:8px">Powrót — stacja docelowa</label>
      <input id="rw-rev-to" value="${esc(rev.to || "")}" placeholder="np. Warszawa Ursus Północny" />
    </div>

    <div class="section-label">Briefing poranny</div>
    <label class="hstack" style="gap:8px;font-size:13px;color:var(--muted)">
      <input type="checkbox" id="br-enabled" style="width:auto" ${brief.enabled ? "checked" : ""} /> Włącz briefing
    </label>
    <label class="row-sub" for="br-time" style="display:block;margin-top:8px">Godzina (HH:MM, czas lokalny)</label>
    <input id="br-time" type="time" value="${esc(brief.time || "07:00")}" />
    <label class="row-sub" for="br-days" style="display:block;margin-top:8px">Dni tygodnia (1 = poniedziałek)</label>
    <input id="br-days" placeholder="1,2,3,4,5" value="${(brief.weekdays || [1,2,3,4,5]).join(",")}" />
    <label class="hstack" style="gap:8px;margin-top:10px;font-size:13px;color:var(--muted)">
      <input type="checkbox" id="br-push" style="width:auto" /> Powiadomienia push o briefingu
    </label>

    <div style="height:12px"></div>
    <button class="pill" id="rw-save2">Zapisz ustawienia kolejowe</button>
    <div class="row-sub" id="rw-status2" style="margin-top:8px"></div>`;
  host.appendChild(details);

  details.querySelector("#rw-reverse").addEventListener("change", (e) => {
    const box = details.querySelector("#rw-rev-fields");
    if (box) box.style.display = e.target.checked ? "block" : "none";
  });
  details.querySelector("#rw-save2").addEventListener("click", async () => {
    const routesOut = [{
      from: details.querySelector("#rw-from").value.trim(),
      to: details.querySelector("#rw-to").value.trim(),
      label: "Do pracy",
      walk_minutes: Number(details.querySelector("#rw-walk").value || 8),
    }].filter((r) => r.from && r.to);
    if (details.querySelector("#rw-reverse").checked) {
      const rf = details.querySelector("#rw-rev-from").value.trim();
      const rt = details.querySelector("#rw-rev-to").value.trim();
      if (rf && rt) routesOut.push({ from: rf, to: rt, label: "Powrót", walk_minutes: Number(details.querySelector("#rw-walk").value || 8) });
    }
    if (!routesOut.length) return toast("Podaj stację początkową i docelową");
    const days = details.querySelector("#br-days").value.split(",").map((x) => Number(x.trim())).filter((x) => x >= 1 && x <= 7);
    await api("/assistant/api/skills/railway", {
      method: "PUT",
      body: { routes: routesOut, count: Number(details.querySelector("#rw-count").value || 2),
              walk_minutes: Number(details.querySelector("#rw-walk").value || 8) },
    });
    await api("/assistant/api/skills/briefing", {
      method: "PUT",
      body: { enabled: details.querySelector("#br-enabled").checked,
              time: details.querySelector("#br-time").value || "07:00",
              weekdays: days.length ? days : [1,2,3,4,5],
              modules: ["railway"] },
    });
    toast("Zapisano ustawienia kolejowe");
    renderBriefing();
  });
}

const _origSettings71b = loadSettings;
loadSettings = async function () {
  await _origSettings71b();
  await renderRailwaySection();
};
/* ================= host UI language (browser-side only) ================= */
window.addEventListener("hydra:lang", () => {
  try { closeSheet(); } catch (e) { /* ignore */ }
  try {
    ["#dev-block", "#integr-block", "#railway-section", "#rw-block", "#briefing-card"].forEach((sel) => {
      const el = document.querySelector(sel);
      if (el) el.remove();
    });
    if (state.view === "chat") renderMessages();
    setView(state.view || "home");
  } catch (e) { /* ignore */ }
});