/* Quiet Spot admin: displays YOLO feeds and statistics from app.py --serve.
 * app.py detects people and publishes counts; this page only displays results.
 */
(function () {
  const API = window.QS_API ?? (location.protocol.startsWith("http") ? "" : "http://localhost:8000");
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
  let areasReady = false;
  let savingArea = false;
  let areaVersion = 0;
  let areaError = "";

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

  // ---------- area card (was a floating panel; now part of the right column) ----------
  const aside = $("aside");
  const areaCard = document.createElement("div");
  areaCard.className = "card qs-card";
  areaCard.innerHTML = `
    <label for="qs-area">This camera counts for</label>
    <select id="qs-area" disabled><option value="">Not sending counts</option></select>
    <span class="qs-note" id="qs-status" role="status">Connecting to the server</span>`;
  aside ? aside.prepend(areaCard) : document.body.appendChild(areaCard);
  const sel = $("#qs-area");
  const note = $("#qs-status");
  const setNote = (t, ok) => {
    if (note.textContent !== t) note.textContent = t;
    note.dataset.ok = ok ? "1" : "0";
  };

  function setCapacity(cap) {
    try { capacity = cap; } catch (e) {}  // detect.html's top-level `let capacity`
  }

  function optionFor(id) { return id ? sel.querySelector(`option[value="${CSS.escape(id)}"]`) : null; }
  function areaLabel(id) { return optionFor(id)?.textContent || id || "no area"; }

  async function loadAreas() {
    try {
      const areas = await (await fetch(API + "/api/areas")).json();
      for (const a of areas) {
        const o = document.createElement("option");
        o.value = a.id; o.textContent = `${a.building}, ${a.name}`;
        sel.appendChild(o);
      }
      areasReady = true;
      if (yolo) { pollYolo(); return; }
      setNote("Waiting for the YOLO camera", false);
    } catch (e) {
      setNote("Server unavailable: waiting to reconnect", false);
    }
  }

  sel.onchange = () => { if (yolo) changeYoloArea(); };

  // ---------- YOLO mode ----------
  const stage = $("#procStage");
  const empty = $("#empty");
  const fpsLabel = $("#fps");
  const levelEl = $("#level");
  const capLabel = $("#capLabel");
  const feedBar = $("#qs-feeds");
  const feedPicker = $("#qs-feed");
  const originalView = $("#origView");
  const originalStage = $("#origStage");
  let yoloImg = document.getElementById("qs-yolo");
  let originalImg = null;
  let feed = store.get("qs-feed") === "2" ? "2" : "1";

  function updateFeedOptions(feeds) {
    if (feeds) {
      for (const option of feedPicker.options) option.disabled = !feeds.includes(option.value);
    }
    feedPicker.value = feed;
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
    areaError = "";
    sel.disabled = true;
    store.set("qs-feed", feed, true);
    updateFeedOptions();
    if (yoloImg) setStream(yoloImg, "processed");
    updateOriginal();
    pollYolo();
  }
  feedPicker.onchange = () => switchFeed(feedPicker.value);
  $("#viewBtn").addEventListener("click", updateOriginal);

  async function changeYoloArea() {
    const targetFeed = feed;
    savingArea = true;
    areaVersion++;
    areaError = "";
    sel.disabled = true;
    setNote("Updating camera area…", false);
    try {
      const response = await fetch(`${API}/api/camera?feed=${targetFeed}`, {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({area_id: sel.value || null}),
      });
      if (!response.ok) throw new Error("Camera area update failed");
    } catch (e) {
      if (targetFeed === feed) areaError = "Couldn't change the camera area. Try again.";
    } finally {
      savingArea = false;
      await pollYolo();
    }
  }

  function enterYolo(s) {
    yolo = true;
    document.body.classList.add("qs-yolo");
    feedBar.hidden = false;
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
    if (empty) empty.style.display = "none";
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
    if (empty) empty.style.display = "";
    sel.disabled = true;
    areaError = "";
    if (fpsLabel) fpsLabel.textContent = "";
    store.set(MEMORY_KEY, null, true);
    baseReport([]);
    if (levelEl) { levelEl.className = "level"; levelEl.textContent = "Waiting for YOLO"; }
    if (capLabel) capLabel.textContent = "100% busy";
    pageStatus?.("", "Waiting for YOLO");
    setNote("Waiting for the YOLO camera", false);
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
    sel.disabled = !s.can_change_area || !areasReady;
    setNote(areaError || (s.area_id ? `Sending counts for ${where}` : "Not sending counts"), !areaError && !!s.area_id);
    store.set(MEMORY_KEY, {area_id: s.area_id, where, t: Date.now()}, true);
  }

  async function pollYolo() {
    if (savingArea) return;
    const requested = feed;
    const version = areaVersion;
    try {
      const r = await fetch(`${API}/api/camera?feed=${requested}`, {cache: "no-store"});
      const s = r.ok ? await r.json() : {active: false};
      if (requested !== feed || version !== areaVersion) return;
      updateFeedOptions(s.feeds || []);
      // The chosen feed stopped but another is running: show that one instead.
      if (!s.active) {
        const available = s.feeds?.find(id => id !== requested);
        if (available) { switchFeed(available); return; }
      }
      if (s.active && !yolo) enterYolo(s);
      else if (!s.active) exitYolo();
      else if (yolo) applyYolo(s);
    } catch (e) {
      if (requested === feed && version === areaVersion) {
        exitYolo();
        pageStatus?.("", "Server unavailable");
        setNote("Server unavailable: waiting to reconnect", false);
      }
    }
  }

  // Coming back from the student page while YOLO was live: show YOLO mode straight away
  // instead of flashing the waiting state first. The first poll confirms it.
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
