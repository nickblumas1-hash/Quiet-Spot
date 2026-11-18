/* Quiet Spot – admin/camera view add-on.
 * Loaded after detect.html's inline script.
 *
 * Browser-camera mode (Jacob's original): pick the area this camera covers and
 * the people count is sent to the backend (POST /api/areas/{id}/readings).
 *
 * YOLO mode: when app.py runs with --serve, this page shows YOLO's boxed video
 * (GET /api/stream), feed controls and stats (GET /api/camera). app.py
 * publishes those counts itself.
 *
 * Only counts leave the browser; frames never do.
 */
(function () {
  const API = window.QS_API ?? (location.protocol.startsWith("http") ? "" : "http://localhost:8000");
  const SEND_EVERY_MS = 3000;
  const YOLO_POLL_MS = 1000;
  const MEMORY_KEY = "qs-yolo-last";  // remembers YOLO mode across page switches (no flicker)
  const baseReport = window.report;
  const pageStatus = window.setStatus;  // detect.html's top-right status line
  const $ = sel => document.querySelector(sel);

  const store = {
    get(k) { try { return JSON.parse(sessionStorage.getItem(k) || localStorage.getItem(k)); } catch (e) { return null; } },
    set(k, v, session) { try { (session ? sessionStorage : localStorage).setItem(k, JSON.stringify(v)); } catch (e) {} },
  };

  let yolo = false;
  let areaId = store.get("qs-area") || "";
  let lastSent = 0;

  // ---------- look ----------
  // Look: admin-theme.css. The server links it in <head> so the page paints themed;
  // add it here too in case the page was opened some other way.
  if (!document.querySelector('link[href^="admin-theme.css"]')) {
    const link = document.createElement("link");
    link.rel = "stylesheet"; link.href = "admin-theme.css";
    document.head.appendChild(link);
  }

  // Header: toggle on the right like the student page; "User view" goes to the map page.
  (function alignHeader() {
    const bar = $("header .bar");
    const nav = bar?.querySelector(".views-nav");
    const status = $("#status");
    if (!bar || !status) return;
    const right = document.createElement("div");
    right.className = "qs-right";
    bar.appendChild(right);
    right.append(status);
    if (nav) {
      right.append(nav);
      const studentLink = nav.querySelector('a[href="index.html"]');
      if (studentLink) { studentLink.setAttribute("href", "/"); studentLink.textContent = "User view"; }
      const adminLink = nav.querySelector('a[href="detect.html"]');
      if (adminLink) adminLink.textContent = "Admin";
    }
  })();

  // The browser-camera settings (room capacity, minimum confidence) don't apply to YOLO.
  const capInput = $("#cap");
  capInput?.closest(".card")?.classList.add("qs-browser-only");

  // ---------- area card (was a floating panel; now part of the right column) ----------
  const aside = $("aside");
  const areaCard = document.createElement("div");
  areaCard.className = "card qs-card";
  areaCard.innerHTML = `
    <label for="qs-area">This camera counts for</label>
    <select id="qs-area"><option value="">Not sending counts</option></select>
    <span class="qs-note" id="qs-status">Connecting to the server</span>`;
  aside ? aside.prepend(areaCard) : document.body.appendChild(areaCard);
  const sel = $("#qs-area");
  const note = $("#qs-status");
  const setNote = (t, ok) => { note.textContent = t; note.dataset.ok = ok ? "1" : "0"; };

  function setCapacity(cap) {
    try { capacity = cap; } catch (e) {}  // detect.html's top-level `let capacity`
    if (capInput) capInput.value = cap;
  }

  function optionFor(id) { return id ? sel.querySelector(`option[value="${CSS.escape(id)}"]`) : null; }
  function areaLabel(id) { return optionFor(id)?.textContent || id || "no area"; }

  async function loadAreas() {
    try {
      const areas = await (await fetch(API + "/api/areas")).json();
      for (const a of areas) {
        const o = document.createElement("option");
        o.value = a.id; o.textContent = `${a.building}, ${a.name}`; o.dataset.cap = a.capacity;
        sel.appendChild(o);
      }
      if (!yolo && optionFor(areaId)) { sel.value = areaId; setCapacity(+optionFor(areaId).dataset.cap); }
      if (!yolo) setNote(areaId ? "Ready: start the camera" : "Pick the area this camera covers", true);
    } catch (e) {
      setNote("Server offline: counts stay on this page", false);
    }
  }

  sel.onchange = () => {
    areaId = sel.value; store.set("qs-area", areaId);
    if (areaId) setCapacity(+optionFor(areaId).dataset.cap);
    lastSent = 0;
    setNote(areaId ? "Sending counts" : "Not sending counts", !!areaId);
  };

  async function send(people) {
    const n = people.length;
    const avg = n ? people.reduce((s, p) => s + p.score, 0) / n : null;
    try {
      const r = await fetch(`${API}/api/areas/${areaId}/readings`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({count: n, avg_conf: avg}),
      });
      if (!r.ok) throw new Error(r.status);
      setNote(`Sent ${n} ${n === 1 ? "person" : "people"} at ${new Date().toLocaleTimeString()}`, true);
    } catch (e) {
      setNote("Couldn't send: is the server running?", false);
    }
  }

  // Same name detect.html's processOnce() calls.
  window.report = function (people) {
    baseReport(people);
    if (yolo) return;  // app.py is publishing; the browser camera is idle
    const now = Date.now();
    if (areaId && now - lastSent >= SEND_EVERY_MS) { lastSent = now; send(people); }
  };

  // While YOLO runs, detect.html's own status messages ("Model ready"…) would flicker over ours.
  window.setStatus = function (cls, text) { if (!yolo) pageStatus?.(cls, text); };

  // ---------- YOLO mode ----------
  const stage = $("#procStage");
  const canvas = $("#out");
  const empty = $("#empty");
  const camBtn = $("#camBtn");
  const fpsLabel = $("#fps");
  const levelEl = $("#level");
  const capLabel = $("#capLabel");
  const feedBar = $("#qs-feeds");
  const feedButtons = [...feedBar.querySelectorAll("button")];
  const originalView = $("#origView");
  const originalStage = $("#origStage");
  let yoloImg = null;
  let originalImg = null;
  let feed = store.get("qs-feed") === "2" ? "2" : "1";

  function updateFeedButtons(feeds) {
    for (const button of feedButtons) {
      const id = button.dataset.feed;
      button.setAttribute("aria-pressed", String(id === feed));
      if (feeds) button.disabled = !feeds.includes(id);
      button.title = button.disabled ? "This feed is offline or starting" : "";
    }
  }

  function setStream(image, view) {
    if (image.dataset.feed === feed) return;
    image.dataset.feed = feed;
    image.src = `${API}/api/stream?feed=${feed}&view=${view}&t=${Date.now()}`;
  }

  function clearOriginal() {
    originalImg?.removeAttribute("src");
    originalImg?.remove();
    originalImg = null;
  }

  function updateOriginal() {
    if (!yolo) return;
    if (originalView.hidden) { clearOriginal(); return; }
    if (!originalImg) {
      originalImg = document.createElement("img");
      originalImg.alt = "Original camera feed without detection boxes";
      originalStage.appendChild(originalImg);
    }
    setStream(originalImg, "original");
  }

  function switchFeed(next) {
    if (next === feed) return;
    feed = next;
    store.set("qs-feed", feed, true);
    updateFeedButtons();
    if (yoloImg) setStream(yoloImg, "processed");
    updateOriginal();
    pollYolo();
  }
  for (const button of feedButtons) button.onclick = () => switchFeed(button.dataset.feed);
  $("#viewBtn").addEventListener("click", updateOriginal);

  function enterYolo(s) {
    yolo = true;
    document.body.classList.add("qs-yolo");
    feedBar.hidden = false;
    try { if (typeof stopAll === "function") stopAll(); } catch (e) {}  // free the browser camera
    originalStage.replaceChildren();
    yoloImg = yoloImg || document.getElementById("qs-yolo");  // the server may have sent it already
    if (!yoloImg) {
      yoloImg = document.createElement("img");
      yoloImg.id = "qs-yolo";
      yoloImg.alt = "YOLO11n live view with a box around each detected person";
      stage?.appendChild(yoloImg);
    }
    setStream(yoloImg, "processed");
    updateOriginal();
    if (canvas) canvas.style.visibility = "hidden";
    if (empty) empty.style.display = "none";
    if (camBtn) camBtn.disabled = true;
    sel.disabled = true;
    applyYolo(s);
  }

  function exitYolo() {
    yolo = false;
    document.body.classList.remove("qs-yolo");
    feedBar.hidden = true;
    yoloImg?.removeAttribute("src");
    yoloImg?.remove();
    yoloImg = null;
    clearOriginal();
    if (canvas) canvas.style.visibility = "";
    if (empty) empty.style.display = "";
    if (camBtn) camBtn.disabled = false;
    sel.disabled = false;
    if (fpsLabel) fpsLabel.textContent = "";
    store.set(MEMORY_KEY, null, true);
    pageStatus?.("", "Camera stopped");
    setNote(areaId ? "Ready: start the camera" : "Pick the area this camera covers", true);
  }

  function applyYolo(s) {
    const area = s.area;
    if (area?.busiest) setCapacity(area.busiest);  // detect.html's bar = count / busiest seen
    // Per-person scores when they line up with the (smoothed) count, else the average.
    const n = s.count || 0;
    const scores = Array.isArray(s.confidences) && s.confidences.length === n
      ? s.confidences : Array.from({length: n}, () => s.confidence ?? 0);
    baseReport(scores.map(score => ({score})));
    if (area?.level && levelEl) {
      levelEl.className = `level ${area.level.key}`;
      levelEl.textContent = `${area.level.label}${area.busyness != null ? `, ${area.busyness}% busy` : ""}`;
    }
    const fill = $("#fill");
    if (fill && area?.busyness != null) { fill.style.width = `${area.busyness}%`; fill.className = area.level.key; }
    if (capLabel?.previousElementSibling) capLabel.previousElementSibling.textContent = "0%";
    if (area?.busiest && capLabel) capLabel.textContent = `100% = ${area.busiest} ${area.busiest === 1 ? "person" : "people"}`;
    if (fpsLabel) fpsLabel.textContent = `${Math.round(s.fps || 0)} fps`;
    const where = area ? `${area.building}, ${area.name}` : areaLabel(s.area_id);
    pageStatus?.("ready", `Camera live: ${where}`);
    sel.value = optionFor(s.area_id) ? s.area_id : "";
    setNote(s.area_id ? `YOLO is sending counts for ${where}` : "YOLO is running without --area, so no counts are sent", !!s.area_id);
    store.set(MEMORY_KEY, {area_id: s.area_id, where, t: Date.now()}, true);
  }

  async function pollYolo() {
    const requested = feed;
    try {
      const r = await fetch(`${API}/api/camera?feed=${requested}`, {cache: "no-store"});
      const s = r.ok ? await r.json() : {active: false};
      if (requested !== feed) return;
      updateFeedButtons(s.feeds || []);
      // The chosen feed stopped but another is running: show that one instead.
      if (!s.active) {
        const available = s.feeds?.find(id => id !== requested);
        if (available) { switchFeed(available); return; }
      }
      if (s.active && !yolo) enterYolo(s);
      else if (!s.active && yolo) exitYolo();
      else if (yolo) applyYolo(s);
    } catch (e) {
      if (yolo && requested === feed) exitYolo();
    }
  }

  // Coming back from the student page while YOLO was live: show YOLO mode straight away
  // instead of flashing "Loading detection model…" first. The first poll confirms it.
  const remembered = store.get(MEMORY_KEY);
  if (remembered && Date.now() - remembered.t < 15000) {
    enterYolo({area_id: remembered.area_id, count: 0});
    pageStatus?.("ready", `Camera live: ${remembered.where}`);
  }

  // ---------- public link: QR code for judges' phones (app.py --public) ----------
  let shareCard = null;
  async function pollShare() {
    try {
      const s = await (await fetch(`${API}/api/share`, {cache: "no-store"})).json();
      if (s.url && !shareCard) {
        shareCard = document.createElement("div");
        shareCard.className = "card qs-share";
        shareCard.innerHTML = `<small>Scan to open Quiet Spot on your phone</small>
          <div class="qs-qr">${s.qr_svg || ""}</div>
          <a class="qs-url" href="${s.url}" target="_blank" rel="noopener">${s.url.replace("https://", "")}</a>
          <button type="button" class="btn qs-copy">Copy link</button>`;
        shareCard.querySelector(".qs-copy").onclick = async e => {
          try { await navigator.clipboard.writeText(s.url); e.target.textContent = "Link copied"; } catch (err) {}
        };
        (aside || document.body).appendChild(shareCard);
      } else if (!s.url && shareCard) {
        shareCard.remove();
        shareCard = null;
      }
    } catch (e) {}
  }

  pollYolo();
  setInterval(pollYolo, YOLO_POLL_MS);
  loadAreas();
  pollShare();
  setInterval(pollShare, 5000);
})();
