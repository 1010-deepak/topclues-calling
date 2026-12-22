DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>TopClues AI Calling — Control Panel</title>
<style>
  :root {
    --bg: #070b14;
    --bg2: #0d1424;
    --card: #111a2e;
    --card2: #16213a;
    --border: #22304d;
    --text: #e8eefc;
    --muted: #8ea0c0;
    --accent: #4f8cff;
    --accent2: #22d3ee;
    --green: #22c55e;
    --amber: #f59e0b;
    --red: #ef4444;
    --violet: #a78bfa;
    --radius: 14px;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); }
  body {
    font-family: Inter, "Segoe UI", Roboto, Arial, sans-serif;
    min-height: 100vh;
    background:
      radial-gradient(1200px 600px at 80% -10%, rgba(79,140,255,.16), transparent 60%),
      radial-gradient(900px 500px at -10% 20%, rgba(34,211,238,.10), transparent 55%),
      var(--bg);
  }
  .topbar {
    position: sticky; top: 0; z-index: 20;
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
    padding: 14px 22px;
    background: rgba(7,11,20,.82);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
  }
  .brand { display: flex; align-items: center; gap: 12px; font-weight: 800; font-size: 18px; letter-spacing: .2px; }
  .brand-logo {
    width: 36px; height: 36px; border-radius: 10px;
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    display: grid; place-items: center; color: #04101f; font-weight: 900; font-size: 16px;
  }
  .brand small { display: block; font-size: 11px; font-weight: 500; color: var(--muted); margin-top: 2px; }
  .header-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .pill {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 6px 10px; border-radius: 999px; font-size: 12px;
    background: var(--card); border: 1px solid var(--border); color: var(--muted); white-space: nowrap;
  }
  .pill .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--muted); }
  .pill.ok { color: #b9f6ca; border-color: rgba(34,197,94,.35); }
  .pill.ok .dot { background: var(--green); box-shadow: 0 0 10px rgba(34,197,94,.8); }
  .pill.warn { color: #fde68a; border-color: rgba(245,158,11,.35); }
  .pill.warn .dot { background: var(--amber); }
  .btn {
    appearance: none; border: 1px solid var(--border); background: var(--card2); color: var(--text);
    padding: 9px 14px; border-radius: 10px; font-size: 13px; font-weight: 600; cursor: pointer;
    transition: transform .08s ease, background .2s ease, border-color .2s ease;
    min-height: 38px;
  }
  .btn:hover { border-color: var(--accent); background: #1a2948; }
  .btn:active { transform: scale(.97); }
  .btn.primary { background: linear-gradient(135deg, var(--accent), #3b6fe0); border-color: transparent; color: #fff; }
  .btn.small { padding: 8px 10px; min-height: 34px; font-size: 12px; }
  .btn.ghost { background: transparent; }
  .btn.danger { border-color: rgba(239,68,68,.45); color: #fecaca; }
  .btn:disabled { opacity: .5; cursor: not-allowed; }
  .switch { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); cursor: pointer; user-select: none; }
  .switch input { accent-color: var(--accent); width: 16px; height: 16px; }
  .container { max-width: 1280px; margin: 0 auto; padding: 20px; display: flex; flex-direction: column; gap: 16px; }
  .banner {
    border: 1px solid rgba(245,158,11,.45); background: rgba(245,158,11,.08);
    border-radius: var(--radius); padding: 12px 14px; font-size: 13px; color: #fde68a;
  }
  .banner strong { color: #fff; }
  .banner .keys { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .key-chip {
    font-size: 11px; padding: 3px 8px; border-radius: 999px;
    background: rgba(245,158,11,.12); border: 1px solid rgba(245,158,11,.35); color: #fde68a;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
  .kpi {
    position: relative; overflow: hidden; cursor: pointer;
    background: linear-gradient(180deg, var(--card), var(--bg2));
    border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px;
    transition: transform .12s ease, border-color .2s ease;
  }
  .kpi:hover { transform: translateY(-2px); border-color: rgba(79,140,255,.55); }
  .kpi .label { font-size: 12px; color: var(--muted); letter-spacing: .3px; text-transform: uppercase; }
  .kpi .value { font-size: 28px; font-weight: 800; margin-top: 8px; letter-spacing: -.5px; }
  .kpi .sub { font-size: 11px; color: var(--muted); margin-top: 4px; }
  .kpi::after {
    content: ""; position: absolute; right: -30px; top: -30px; width: 90px; height: 90px; border-radius: 50%;
    background: radial-gradient(circle, rgba(79,140,255,.22), transparent 70%);
  }
  .kpi.red::after { background: radial-gradient(circle, rgba(239,68,68,.25), transparent 70%); }
  .kpi.green::after { background: radial-gradient(circle, rgba(34,197,94,.22), transparent 70%); }
  .kpi.amber::after { background: radial-gradient(circle, rgba(245,158,11,.22), transparent 70%); }
  .grid-2 { display: grid; grid-template-columns: 1.3fr 1fr; gap: 16px; }
  .card {
    background: linear-gradient(180deg, rgba(17,26,46,.92), rgba(13,20,36,.92));
    border: 1px solid var(--border); border-radius: var(--radius); padding: 16px;
    box-shadow: 0 12px 30px rgba(0,0,0,.18);
  }
  .card h3 { margin: 0 0 12px; font-size: 15px; font-weight: 700; }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
  .card-head h3 { margin: 0; }
  .count-badge {
    font-size: 12px; padding: 3px 9px; border-radius: 999px; border: 1px solid var(--border);
    background: var(--card2); color: var(--muted);
  }
  .bars { display: flex; flex-direction: column; gap: 10px; }
  .bar-row { cursor: pointer; padding: 4px 0; border-radius: 8px; }
  .bar-row:hover .bar-label { color: #fff; }
  .bar-label { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--muted); margin-bottom: 5px; }
  .bar-label b { color: var(--text); }
  .bar-track { height: 9px; border-radius: 999px; background: #0a1222; overflow: hidden; border: 1px solid rgba(255,255,255,.04); }
  .bar-fill { height: 100%; border-radius: 999px; transition: width .5s ease; min-width: 2px; }
  .donut-wrap { display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
  .donut {
    width: 150px; height: 150px; border-radius: 50%; position: relative; flex: 0 0 auto;
    background: conic-gradient(var(--card2) 0 100%);
    transition: background .5s ease;
  }
  .donut::after {
    content: attr(data-total); position: absolute; inset: 22px; border-radius: 50%;
    background: var(--bg2); display: grid; place-items: center; text-align: center;
    font-weight: 800; font-size: 20px; color: var(--text);
  }
  .legend { display: flex; flex-direction: column; gap: 8px; font-size: 12px; color: var(--muted); flex: 1; min-width: 150px; }
  .legend-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .legend-left { display: flex; align-items: center; gap: 8px; }
  .swatch { width: 10px; height: 10px; border-radius: 3px; }
  .filters { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .filters input, .filters select {
    background: var(--bg2); border: 1px solid var(--border); color: var(--text);
    border-radius: 10px; padding: 9px 10px; font-size: 13px; outline: none; min-height: 38px;
  }
  .filters input:focus, .filters select:focus { border-color: var(--accent); }
  .filters input { width: 220px; }
  .leads-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 12px; }
  .lead-card {
    background: var(--bg2); border: 1px solid var(--border); border-radius: 12px; padding: 13px;
    display: flex; flex-direction: column; gap: 10px; transition: border-color .2s ease, transform .12s ease;
  }
  .lead-card:hover { border-color: rgba(79,140,255,.45); transform: translateY(-1px); }
  .lead-top { display: flex; justify-content: space-between; gap: 8px; align-items: flex-start; }
  .lead-name { font-weight: 700; font-size: 15px; line-height: 1.25; }
  .lead-phone { font-size: 12px; color: var(--muted); margin-top: 3px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
  .badges { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
  .badge { font-size: 10px; font-weight: 700; letter-spacing: .4px; padding: 4px 8px; border-radius: 999px; white-space: nowrap; text-transform: uppercase; }
  .b-new { background: rgba(142,160,192,.14); color: #c9d6ee; border: 1px solid rgba(142,160,192,.35); }
  .b-wa { background: rgba(34,211,238,.12); color: #a5f3fc; border: 1px solid rgba(34,211,238,.35); }
  .b-trig { background: rgba(245,158,11,.14); color: #fde68a; border: 1px solid rgba(245,158,11,.35); }
  .b-prog { background: rgba(167,139,250,.14); color: #ddd6fe; border: 1px solid rgba(167,139,250,.35); }
  .b-done { background: rgba(34,197,94,.14); color: #bbf7d0; border: 1px solid rgba(34,197,94,.35); }
  .b-hot { background: rgba(239,68,68,.16); color: #fecaca; border: 1px solid rgba(239,68,68,.4); }
  .b-warm { background: rgba(245,158,11,.16); color: #fde68a; border: 1px solid rgba(245,158,11,.4); }
  .b-cold { background: rgba(142,160,192,.14); color: #cbd5e1; border: 1px solid rgba(142,160,192,.35); }
  .lead-meta { display: flex; flex-wrap: wrap; gap: 6px 12px; font-size: 11px; color: var(--muted); }
  .lead-meta span b { color: #cbd7ee; font-weight: 600; }
  .remark {
    font-size: 12.5px; line-height: 1.5; color: #c7d4ea; background: rgba(7,11,20,.55);
    border: 1px solid rgba(255,255,255,.05); border-radius: 9px; padding: 9px 10px; white-space: pre-wrap;
    max-height: 108px; overflow: auto;
  }
  .remark.empty { color: var(--muted); font-style: italic; }
  .lead-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .lead-actions .spacer { flex: 1; }
  .rec-link { font-size: 11px; color: var(--accent2); text-decoration: none; }
  .rec-link:hover { text-decoration: underline; }
  .failure-list { display: flex; flex-direction: column; gap: 9px; max-height: 360px; overflow: auto; padding-right: 4px; }
  .failure-item {
    display: flex; gap: 10px; align-items: flex-start; justify-content: space-between;
    background: rgba(239,68,68,.06); border: 1px solid rgba(239,68,68,.25);
    border-radius: 10px; padding: 10px 12px;
  }
  .failure-main { font-size: 12.5px; color: #fecaca; line-height: 1.45; word-break: break-word; }
  .failure-meta { font-size: 11px; color: var(--muted); margin-top: 4px; word-break: break-word; }
  .stage-tag {
    font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .4px;
    padding: 4px 8px; border-radius: 999px; background: rgba(239,68,68,.15); color: #fecaca;
    border: 1px solid rgba(239,68,68,.35); white-space: nowrap;
  }
  .empty { text-align: center; color: var(--muted); font-size: 13px; padding: 26px 10px; border: 1px dashed var(--border); border-radius: 12px; }
  .hidden { display: none !important; }
  .toast {
    position: fixed; bottom: 18px; left: 50%; transform: translate(-50%, 20px);
    background: #101c33; border: 1px solid var(--border); color: var(--text);
    padding: 11px 16px; border-radius: 12px; font-size: 13px; box-shadow: 0 12px 40px rgba(0,0,0,.45);
    opacity: 0; pointer-events: none; transition: all .25s ease; z-index: 60; max-width: min(92vw, 520px);
  }
  .toast.show { opacity: 1; transform: translate(-50%, 0); }
  .toast.ok { border-color: rgba(34,197,94,.5); }
  .toast.err { border-color: rgba(239,68,68,.55); }
  .overlay {
    position: fixed; inset: 0; z-index: 80; background: rgba(3,6,12,.78);
    display: grid; place-items: center; padding: 18px;
  }
  .auth-box { width: 100%; max-width: 400px; background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 20px; }
  .auth-box h3 { margin: 0 0 8px; }
  .auth-box p { color: var(--muted); font-size: 12.5px; line-height: 1.5; margin: 0 0 12px; }
  .auth-box input { width: 100%; background: var(--bg2); border: 1px solid var(--border); color: var(--text); border-radius: 10px; padding: 10px 12px; font-size: 13px; margin-bottom: 10px; }
  .footer-note { text-align: center; color: var(--muted); font-size: 11px; padding: 8px 0 20px; }
  @media (max-width: 980px) {
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .grid-2 { grid-template-columns: 1fr; }
  }
  @media (max-width: 640px) {
    .topbar { padding: 12px 14px; }
    .brand { font-size: 16px; }
    .container { padding: 14px; gap: 12px; }
    .kpi .value { font-size: 24px; }
    .leads-grid { grid-template-columns: 1fr; }
    .filters { width: 100%; }
    .filters input { width: 100%; flex: 1 1 100%; }
    .filters select { flex: 1 1 calc(50% - 4px); }
    .donut-wrap { justify-content: center; }
    .lead-actions .btn { flex: 1; }
    .pill { font-size: 11px; padding: 5px 8px; }
  }
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <div class="brand-logo">TC</div>
    <div>TopClues AI Calling<small>Control Panel &amp; Live Usage Dashboard</small></div>
  </div>
  <div class="header-actions">
    <span id="clockPill" class="pill"><span class="dot"></span><span id="clockText">--</span></span>
    <span id="hoursPill" class="pill warn"><span class="dot"></span><span id="hoursText">Checking hours...</span></span>
    <label class="switch"><input type="checkbox" id="autoRefresh" /> Auto 30s</label>
    <button id="tokenBtn" class="btn ghost small" title="Set dashboard token">Token</button>
    <button id="refreshBtn" class="btn primary small">Refresh</button>
  </div>
</header>

<main class="container">
  <div id="configBanner" class="banner hidden"></div>

  <section class="kpis" id="kpiGrid"></section>

  <section class="grid-2">
    <div class="card">
      <div class="card-head"><h3>Calling Pipeline</h3><span class="count-badge" id="pipelineTotal">0 leads</span></div>
      <div class="bars" id="statusBars"></div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Lead Intent</h3><span class="count-badge" id="intentTotal">0 classified</span></div>
      <div class="donut-wrap">
        <div class="donut" id="intentDonut" data-total="0"></div>
        <div class="legend" id="intentLegend"></div>
      </div>
    </div>
  </section>

  <section class="card">
    <div class="card-head">
      <h3>Leads &amp; AI Remarks</h3>
      <div class="filters">
        <input id="searchInput" type="search" placeholder="Search name, phone, interest, remark" />
        <select id="statusFilter">
          <option value="ALL">All statuses</option>
          <option value="NEW">NEW</option>
          <option value="WA_SENT">WA_SENT</option>
          <option value="CALL_TRIGGERED">CALL_TRIGGERED</option>
          <option value="CALL_IN_PROGRESS">CALL_IN_PROGRESS</option>
          <option value="COMPLETED">COMPLETED</option>
        </select>
        <select id="intentFilter">
          <option value="ALL">All intents</option>
          <option value="Hot">Hot</option>
          <option value="Warm">Warm</option>
          <option value="Cold">Cold</option>
        </select>
        <select id="sortSelect">
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="duration">Longest call</option>
          <option value="status">By status</option>
        </select>
      </div>
    </div>
    <div id="leadsContainer" class="leads-grid"></div>
    <div id="leadsEmpty" class="empty hidden">No leads match your filters.</div>
  </section>

  <section class="card">
    <div class="card-head"><h3>Failed Events</h3><span class="count-badge" id="failureCount">0</span></div>
    <div id="failuresContainer" class="failure-list"></div>
  </section>

  <div class="footer-note">TopClues AI Calling Control Panel • Data source: Google Sheets live pipeline</div>
</main>

<div id="toast" class="toast"></div>

<div id="authOverlay" class="overlay hidden">
  <div class="auth-box">
    <h3>Dashboard token required</h3>
    <p>This control panel is protected. Enter the <b>DASHBOARD_TOKEN</b> configured in your environment to load live data.</p>
    <input id="tokenInput" type="password" placeholder="DASHBOARD_TOKEN" />
    <div style="display:flex;gap:8px">
      <button id="saveTokenBtn" class="btn primary" style="flex:1">Unlock dashboard</button>
      <button id="clearTokenBtn" class="btn ghost">Clear</button>
    </div>
  </div>
</div>

<script>
(function () {
  const STATE = {
    data: null,
    leads: [],
    failures: [],
    search: "",
    status: "ALL",
    intent: "ALL",
    sort: "newest",
    auto: false,
    timer: null,
    loading: false
  };
  const TOKEN_KEY = "topclues_dashboard_token";
  const STATUS_ORDER = ["NEW", "WA_SENT", "CALL_TRIGGERED", "CALL_IN_PROGRESS", "COMPLETED"];
  const STATUS_COLORS = {
    NEW: "#8ea0c0",
    WA_SENT: "#22d3ee",
    CALL_TRIGGERED: "#f59e0b",
    CALL_IN_PROGRESS: "#a78bfa",
    COMPLETED: "#22c55e"
  };
  const STATUS_BADGE = {
    NEW: "b-new",
    WA_SENT: "b-wa",
    CALL_TRIGGERED: "b-trig",
    CALL_IN_PROGRESS: "b-prog",
    COMPLETED: "b-done"
  };
  const INTENT_COLORS = { Hot: "#ef4444", Warm: "#f59e0b", Cold: "#8ea0c0" };

  const $ = (id) => document.getElementById(id);
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }
  function getToken() { return localStorage.getItem(TOKEN_KEY) || ""; }
  function showToast(message, type) {
    const el = $("toast");
    el.textContent = message;
    el.className = "toast show" + (type ? " " + type : "");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { el.className = "toast"; }, 3200);
  }
  function showAuth(show) { $("authOverlay").classList.toggle("hidden", !show); }

  async function api(path, options) {
    const headers = Object.assign({}, (options && options.headers) || {});
    const token = getToken();
    if (token) headers["Authorization"] = "Bearer " + token;
    if (options && options.body) headers["Content-Type"] = "application/json";
    const resp = await fetch(path, Object.assign({}, options || {}, { headers }));
    if (resp.status === 401) {
      showAuth(true);
      throw new Error("Dashboard token required");
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || ("Request failed (" + resp.status + ")"));
    return data;
  }

  function formatDuration(sec) {
    sec = Number(sec || 0);
    if (!sec) return "0s";
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return m ? (m + "m " + s + "s") : (s + "s");
  }
  function formatDateTime(value) {
    if (!value) return "—";
    const str = String(value);
    const parsed = Date.parse(str.replace(" IST", "+05:30").replace(" ", "T"));
    if (isNaN(parsed)) return str;
    return new Date(parsed).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
  }

  function renderKPIs(data) {
    const u = data.usage || {};
    const cards = [
      { label: "Total Leads", value: u.total_leads || 0, sub: (u.new_leads || 0) + " awaiting first WhatsApp", cls: "", filter: "ALL" },
      { label: "WhatsApp Sent", value: u.whatsapp_sent || 0, sub: "Fast2SMS template delivered flow", cls: "amber", filter: "WA_SENT" },
      { label: "Calls Triggered", value: u.calls_triggered || 0, sub: (u.calls_in_progress || 0) + " in progress now", cls: "", filter: "CALL_TRIGGERED" },
      { label: "Completed", value: u.completed || 0, sub: (u.completion_rate || 0) + "% of total leads", cls: "green", filter: "COMPLETED" },
      { label: "Hot Leads", value: u.hot || 0, sub: (u.warm || 0) + " warm • " + (u.cold || 0) + " cold", cls: "red", filterAllIntent: "ALL" },
      { label: "Failed Events", value: u.failed_events || 0, sub: "WhatsApp, call & outcome errors", cls: "red", action: "failures" },
      { label: "Talk Time", value: ((u.total_talk_seconds || 0) / 60).toFixed(1) + "m", sub: "Total connected call duration", cls: "green", action: "failures" },
      { label: "Avg Call", value: formatDuration(u.avg_call_seconds || 0), sub: "Per completed call", cls: "", filter: "COMPLETED" }
    ];
    $("kpiGrid").innerHTML = cards.map((c, idx) => (
      '<div class="kpi ' + c.cls + '" data-idx="' + idx + '">' +
        '<div class="label">' + esc(c.label) + '</div>' +
        '<div class="value">' + esc(c.value) + '</div>' +
        '<div class="sub">' + esc(c.sub) + '</div>' +
      '</div>'
    )).join("");
    Array.from(document.querySelectorAll(".kpi")).forEach((el) => {
      el.addEventListener("click", () => {
        const card = cards[Number(el.getAttribute("data-idx"))];
        if (!card) return;
        if (card.filter) setStatusFilter(card.filter);
        else if (card.action === "failures") {
          document.getElementById("failureCount").closest(".card").scrollIntoView({ behavior: "smooth", block: "start" });
        } else setStatusFilter("ALL");
      });
    });
  }

  function renderStatusBars(data) {
    const byStatus = (data.stats && data.stats.by_status) || {};
    const total = Object.values(byStatus).reduce((a, b) => a + b, 0);
    const max = Math.max(1, ...STATUS_ORDER.map((s) => byStatus[s] || 0));
    $("pipelineTotal").textContent = total + " lead" + (total === 1 ? "" : "s");
    $("statusBars").innerHTML = STATUS_ORDER.map((s) => {
      const count = byStatus[s] || 0;
      const pct = Math.round((count / max) * 100);
      return (
        '<div class="bar-row" data-status="' + esc(s) + '" title="Click to filter ' + esc(s) + '">' +
          '<div class="bar-label"><span>' + esc(s) + '</span><b>' + count + '</b></div>' +
          '<div class="bar-track"><div class="bar-fill" style="width:' + pct + '%;background:' + (STATUS_COLORS[s] || "#4f8cff") + '"></div></div>' +
        '</div>'
      );
    }).join("");
    Array.from(document.querySelectorAll(".bar-row")).forEach((el) => {
      el.addEventListener("click", () => setStatusFilter(el.getAttribute("data-status")));
    });
  }

  function renderIntent(data) {
    const byIntent = (data.stats && data.stats.by_intent) || {};
    const hot = byIntent.Hot || 0;
    const warm = byIntent.Warm || 0;
    const cold = byIntent.Cold || 0;
    const classified = hot + warm + cold;
    const other = Math.max(0, (data.usage && data.usage.total_leads ? data.usage.total_leads - classified : 0));
    $("intentTotal").textContent = classified + " classified";
    const segments = [
      { label: "Hot", value: hot, color: INTENT_COLORS.Hot },
      { label: "Warm", value: warm, color: INTENT_COLORS.Warm },
      { label: "Cold", value: cold, color: INTENT_COLORS.Cold },
      { label: "Unclassified", value: other, color: "#22304d" }
    ];
    const total = segments.reduce((a, s) => a + s.value, 0);
    const donut = $("intentDonut");
    donut.setAttribute("data-total", String(total));
    if (!total) {
      donut.style.background = "conic-gradient(#22304d 0 100%)";
    } else {
      let acc = 0;
      const stops = segments.filter((s) => s.value > 0).map((s) => {
        const start = (acc / total) * 100;
        acc += s.value;
        const end = (acc / total) * 100;
        return s.color + " " + start.toFixed(2) + "% " + end.toFixed(2) + "%";
      }).join(", ");
      donut.style.background = "conic-gradient(" + stops + ")";
    }
    $("intentLegend").innerHTML = segments.map((s) => (
      '<div class="legend-row" data-intent="' + esc(s.label) + '">' +
        '<span class="legend-left"><span class="swatch" style="background:' + s.color + '"></span>' + esc(s.label) + '</span>' +
        '<b>' + s.value + '</b>' +
      '</div>'
    )).join("");
    Array.from(document.querySelectorAll(".legend-row")).forEach((el) => {
      el.style.cursor = "pointer";
      el.addEventListener("click", () => {
        const intent = el.getAttribute("data-intent");
        $("intentFilter").value = intent === "Unclassified" ? "ALL" : intent;
        STATE.intent = $("intentFilter").value;
        renderLeads();
      });
    });
  }

  function applyFilters(leads) {
    const q = STATE.search.trim().toLowerCase();
    let out = leads.filter((lead) => {
      if (STATE.status !== "ALL" && String(lead.status).toUpperCase() !== STATE.status) return false;
      if (STATE.intent !== "ALL" && String(lead.intent || "") !== STATE.intent) return false;
      if (!q) return true;
      return [lead.name, lead.phone, lead.interest, lead.ai_remark, lead.intent, lead.status]
        .join(" ").toLowerCase().includes(q);
    });
    out.sort((a, b) => {
      if (STATE.sort === "duration") return Number(b.call_duration_sec || 0) - Number(a.call_duration_sec || 0);
      if (STATE.sort === "status") return STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status);
      if (STATE.sort === "oldest") return String(a.timestamp || "").localeCompare(String(b.timestamp || ""));
      return String(b.timestamp || "").localeCompare(String(a.timestamp || ""));
    });
    return out;
  }

  function renderLeads() {
    const leads = applyFilters(STATE.leads || []);
    const container = $("leadsContainer");
    const empty = $("leadsEmpty");
    if (!leads.length) {
      container.innerHTML = "";
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    container.innerHTML = leads.map((lead) => {
      const status = String(lead.status || "NEW");
      const intent = String(lead.intent || "");
      const badgeCls = STATUS_BADGE[status] || "b-new";
      const intentCls = intent ? ("b-" + intent.toLowerCase()) : "";
      const remark = lead.ai_remark ? esc(lead.ai_remark) : "No AI remark yet.";
      const callDisabled = status === "CALL_IN_PROGRESS" ? " disabled" : "";
      return (
        '<article class="lead-card" data-phone="' + esc(lead.phone) + '">' +
          '<div class="lead-top">' +
            '<div><div class="lead-name">' + esc(lead.name || "Unnamed lead") + '</div>' +
            '<div class="lead-phone">' + esc(lead.phone || "—") + '</div></div>' +
            '<div class="badges">' +
              '<span class="badge ' + badgeCls + '">' + esc(status) + '</span>' +
              (intent ? '<span class="badge ' + intentCls + '">' + esc(intent) + '</span>' : '') +
            '</div>' +
          '</div>' +
          '<div class="lead-meta">' +
            '<span><b>Interest:</b> ' + esc(lead.interest || "—") + '</span>' +
            '<span><b>Received:</b> ' + esc(formatDateTime(lead.timestamp)) + '</span>' +
            '<span><b>Call:</b> ' + esc(formatDuration(lead.call_duration_sec)) + '</span>' +
            (lead.wa_sent_at ? '<span><b>WA sent:</b> ' + esc(formatDateTime(lead.wa_sent_at)) + '</span>' : '') +
          '</div>' +
          '<div class="remark ' + (lead.ai_remark ? '' : 'empty') + '">' + remark + '</div>' +
          '<div class="lead-actions">' +
            '<button class="btn small primary act-call" data-phone="' + esc(lead.phone) + '" data-name="' + esc(lead.name || "") + '"' + callDisabled + '>Call Now</button>' +
            '<button class="btn small act-wa" data-phone="' + esc(lead.phone) + '" data-name="' + esc(lead.name || "") + '">Send WhatsApp</button>' +
            '<span class="spacer"></span>' +
            (lead.recording_url ? '<a class="rec-link" href="' + esc(lead.recording_url) + '" target="_blank" rel="noopener">Recording</a>' : '') +
          '</div>' +
        '</article>'
      );
    }).join("");

    Array.from(container.querySelectorAll(".act-call")).forEach((btn) => {
      btn.addEventListener("click", () => runAction(btn, "call"));
    });
    Array.from(container.querySelectorAll(".act-wa")).forEach((btn) => {
      btn.addEventListener("click", () => runAction(btn, "whatsapp"));
    });
  }

  async function runAction(btn, kind) {
    const phone = btn.getAttribute("data-phone");
    const name = btn.getAttribute("data-name") || phone;
    const label = kind === "call" ? "Trigger AI call to " : "Send WhatsApp template to ";
    if (!window.confirm(label + name + " (" + phone + ")?")) return;
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Working...";
    try {
      const path = "/api/dashboard/leads/" + encodeURIComponent(phone) + "/" + (kind === "call" ? "call" : "whatsapp");
      const res = await api(path, { method: "POST" });
      const result = (res && res.result) || res || {};
      if (result.status === "call_triggered" || result.status === "wa_sent") {
        showToast(kind === "call" ? "Call triggered for " + name : "WhatsApp sent to " + name, "ok");
      } else if (result.status === "skipped_pending_credentials" || result.status === "call_skipped_pending_credentials" || result.status === "wa_skipped_pending_credentials") {
        showToast("API keys pending — configure credentials in Vercel to send.", "err");
      } else {
        showToast("Result: " + (result.status || "unknown") + (result.reason ? " (" + result.reason + ")" : ""), "err");
      }
      await load(true);
    } catch (err) {
      showToast(err.message || "Action failed", "err");
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  }

  function renderFailures() {
    const failures = STATE.failures || [];
    $("failureCount").textContent = String(failures.length);
    const container = $("failuresContainer");
    if (!failures.length) {
      container.innerHTML = '<div class="empty">No failed events recorded. Failures from WhatsApp sends, call triggers and call outcomes will appear here.</div>';
      return;
    }
    container.innerHTML = failures.map((f) => (
      '<div class="failure-item">' +
        '<div>' +
          '<div class="failure-main"><b>' + esc(f.name || "Unknown lead") + '</b> • ' + esc(f.phone || "—") + '</div>' +
          '<div class="failure-meta">' + esc(f.error || "Unknown error") + '</div>' +
          '<div class="failure-meta">' + esc(formatDateTime(f.timestamp)) + '</div>' +
        '</div>' +
        '<span class="stage-tag">' + esc(f.stage || "error") + '</span>' +
      '</div>'
    )).join("");
  }

  function renderConfigBanner(data) {
    const banner = $("configBanner");
    const pending = data.pending_api_keys || [];
    if (!pending.length && data.sheet_configured) {
      banner.classList.add("hidden");
      return;
    }
    banner.classList.remove("hidden");
    const parts = [];
    if (!data.sheet_configured) parts.push("Google Sheets is not connected yet, so leads/failures are empty.");
    if (pending.length) parts.push("Pending API credentials: " + pending.length + " key(s) still needed for live calling.");
    banner.innerHTML = '<strong>Setup notice:</strong> ' + esc(parts.join(" ")) +
      '<div class="keys">' + pending.map((k) => '<span class="key-chip">' + esc(k) + '</span>').join("") + '</div>';
  }

  function renderAll() {
    const data = STATE.data || {};
    STATE.leads = data.leads || [];
    STATE.failures = data.failures || [];
    $("clockText").textContent = data.ist_time || "—";
    const hoursPill = $("hoursPill");
    const within = !!data.within_calling_hours;
    hoursPill.className = "pill " + (within ? "ok" : "warn");
    $("hoursText").textContent = within ? "Calling window open (IST)" : "Outside calling hours (IST)";
    renderConfigBanner(data);
    renderKPIs(data);
    renderStatusBars(data);
    renderIntent(data);
    renderLeads();
    renderFailures();
  }

  async function load(silent) {
    if (STATE.loading) return;
    STATE.loading = true;
    try {
      const data = await api("/api/dashboard/summary");
      STATE.data = data;
      renderAll();
      showAuth(false);
    } catch (err) {
      if (!silent) showToast(err.message || "Failed to load dashboard", "err");
    } finally {
      STATE.loading = false;
    }
  }

  function setStatusFilter(status) {
    STATE.status = status;
    $("statusFilter").value = status;
    renderLeads();
    document.querySelector("#leadsContainer").closest(".card").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function setAuto(enabled) {
    STATE.auto = enabled;
    if (STATE.timer) { clearInterval(STATE.timer); STATE.timer = null; }
    if (enabled) STATE.timer = setInterval(() => load(true), 30000);
  }

  $("searchInput").addEventListener("input", (e) => { STATE.search = e.target.value; renderLeads(); });
  $("statusFilter").addEventListener("change", (e) => { STATE.status = e.target.value; renderLeads(); });
  $("intentFilter").addEventListener("change", (e) => { STATE.intent = e.target.value; renderLeads(); });
  $("sortSelect").addEventListener("change", (e) => { STATE.sort = e.target.value; renderLeads(); });
  $("refreshBtn").addEventListener("click", () => load(false));
  $("autoRefresh").addEventListener("change", (e) => setAuto(e.target.checked));
  $("tokenBtn").addEventListener("click", () => { $("tokenInput").value = getToken(); showAuth(true); });
  $("saveTokenBtn").addEventListener("click", () => {
    const val = $("tokenInput").value.trim();
    if (val) localStorage.setItem(TOKEN_KEY, val); else localStorage.removeItem(TOKEN_KEY);
    showAuth(false);
    load(false);
  });
  $("clearTokenBtn").addEventListener("click", () => {
    localStorage.removeItem(TOKEN_KEY);
    $("tokenInput").value = "";
  });
  $("tokenInput").addEventListener("keydown", (e) => { if (e.key === "Enter") $("saveTokenBtn").click(); });

  load(false);
})();
</script>
</body>
</html>
"""
