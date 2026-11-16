/* Quiet Spot – admin/camera view publishing.
 * Loaded after detect.html's inline script. Adds an area picker and sends the
 * people count to the backend (POST /api/areas/{id}/readings) every few
 * seconds. Only counts leave the browser; frames never do.
 */
(function () {
  const API = window.QS_API ?? (location.protocol.startsWith("http") ? "" : "http://localhost:8000");
  const SEND_EVERY_MS = 3000;
  const baseReport = window.report;
  let areaId = localStorageGet("qs-area") || "";
  let lastSent = 0;
  let last = null;

  function localStorageGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function localStorageSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  // --- UI: small floating panel ---
  const panel = document.createElement("div");
  panel.className = "qs-panel";
  panel.innerHTML = `
    <label>Publishing to
      <select id="qs-area"><option value="">— not publishing —</option></select>
    </label>
    <span id="qs-status">Connecting to API…</span>`;
  document.body.appendChild(panel);
  const sel = panel.querySelector("#qs-area");
  const status = panel.querySelector("#qs-status");
  const setStatus = (t, ok) => { status.textContent = t; status.dataset.ok = ok ? "1" : "0"; };

  const css = document.createElement("style");
  css.textContent = `
    .qs-panel{position:fixed;right:16px;bottom:16px;z-index:50;display:flex;flex-direction:column;gap:6px;
      background:var(--surface,#fff);color:var(--ink,#1b1d1c);border:1px solid var(--line,#e3e0d8);
      border-radius:12px;padding:12px 14px;box-shadow:0 4px 16px rgba(0,0,0,.12);font-size:13px;max-width:280px}
    .qs-panel select{display:block;margin-top:4px;width:100%;padding:6px;border-radius:8px;font:inherit}
    #qs-status{color:var(--muted,#646a66)} #qs-status[data-ok="1"]{color:var(--low,#2e8b57)}`;
  document.head.appendChild(css);

  function setCapacity(cap) {
    try { capacity = cap; } catch (e) {}          // detect.html's top-level `let capacity`
    const input = [...document.querySelectorAll('input[type="number"]')]
      .find(i => /capacity/i.test(i.closest("label")?.textContent || ""));
    if (input) input.value = cap;
  }

  async function loadAreas() {
    try {
      const areas = await (await fetch(API + "/api/areas")).json();
      areas.forEach(a => {
        const o = document.createElement("option");
        o.value = a.id; o.textContent = `${a.building} · ${a.name}`; o.dataset.cap = a.capacity;
        sel.appendChild(o);
      });
      if (areaId && sel.querySelector(`option[value="${areaId}"]`)) {
        sel.value = areaId; setCapacity(+sel.selectedOptions[0].dataset.cap);
      }
      setStatus(areaId ? "Ready — start a camera" : "Pick the area this camera covers", true);
    } catch (e) {
      setStatus("API offline — counts stay local", false);
    }
  }

  sel.onchange = () => {
    areaId = sel.value; localStorageSet("qs-area", areaId);
    if (areaId) setCapacity(+sel.selectedOptions[0].dataset.cap);
    lastSent = 0;
    setStatus(areaId ? "Publishing…" : "Not publishing", !!areaId);
  };

  async function send(people) {
    const n = people.length;
    const avg = n ? people.reduce((s, p) => s + p.score, 0) / n : null;
    try {
      const r = await fetch(`${API}/api/areas/${areaId}/readings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ count: n, avg_conf: avg }),
      });
      if (!r.ok) throw new Error(r.status);
      setStatus(`Sent ${n} ${n === 1 ? "person" : "people"} · ${new Date().toLocaleTimeString()}`, true);
    } catch (e) {
      setStatus("Send failed — is the API running?", false);
    }
  }

  // Same name detect.html's processOnce() calls.
  window.report = function (people) {
    baseReport(people);
    last = people;
    const now = Date.now();
    if (areaId && now - lastSent >= SEND_EVERY_MS) { lastSent = now; send(people); }
  };

  loadAreas();
})();
