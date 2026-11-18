/* Quiet Spot – student view live data.
 * Loaded after index.html's inline script. Swaps the sample-data tick() for
 * data from the backend (GET /api/campus), and falls back to the original
 * simulation if the API isn't reachable, so the page still demos offline.
 */
(function () {
  const API = window.QS_API ?? (location.protocol.startsWith("http") ? "" : "http://localhost:8000");
  const simTick = window.tick;
  const baseRender = window.render;
  let latest = null;
  let online = false;

  function apply() {
    if (!latest) return;
    const byId = {};
    latest.buildings.forEach(b => b.areas.forEach(a => (byId[a.id] = a)));
    CAMPUS.forEach(b => b.areas.forEach(a => {
      const s = byId[a.id];
      if (!s) return;
      a.count = s.count;
      a.capacity = s.capacity;
      a.history = s.history;
      a.live = s.live;
      a.quietest = s.quietest_later;
    }));
  }

  async function refresh() {
    try {
      const r = await fetch(API + "/api/campus", { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      latest = await r.json();
      online = true;
      apply();
      window.render();
    } catch (e) {
      online = false;
    }
  }

  // Same name the page's setInterval calls, so no edits to index.html's logic.
  window.tick = function () {
    if (online) apply(); else simTick();
  };

  // Decorate cards after every render: live camera badge + "quieter later" hint.
  window.render = function () {
    baseRender();
    const up = document.getElementById("updated");
    if (up) {
      const base = online ? up.textContent.replace(/\s*·\s*sample data/i, "") : up.textContent;
      up.textContent = (online ? "Live · " : "Offline demo · ") + base;
    }
    CAMPUS.forEach(b => b.areas.forEach(a => {
      const card = document.querySelector(`.card[data-id="${a.id}"]`);
      if (!card) return;
      card.querySelectorAll(".qs-extra").forEach(n => n.remove());
      if (a.live) {
        const tag = document.createElement("span");
        tag.className = "qs-extra qs-live";
        tag.textContent = "● Live camera";
        card.appendChild(tag);
      }
      if (a.quietest && a.count / a.capacity >= 0.4) {
        const hint = document.createElement("small");
        hint.className = "qs-extra qs-hint";
        hint.textContent = `Usually quieter around ${a.quietest.label} (~${a.quietest.typical_percent}%)`;
        card.appendChild(hint);
      }
    }));
  };

  const css = document.createElement("style");
  css.textContent = `
    .qs-live{display:inline-block;margin-top:8px;font-size:12px;font-weight:600;color:var(--high,#c0392b);
      animation:qs-pulse 1.6s ease-in-out infinite}
    .qs-hint{display:block;margin-top:6px;font-size:12px;color:var(--muted,#646a66)}
    @keyframes qs-pulse{50%{opacity:.45}}
    /* The header's .bar padding wiped out the page's side margins; restore them so the
       logo and toggle line up with the content and with the admin page. */
    header .wrap.bar{padding-left:16px;padding-right:16px}
    @media(min-width:768px){header .wrap.bar{padding-left:32px;padding-right:32px}}`;
  document.head.appendChild(css);

  // The page's intro says counts update every 30 seconds; with the backend it's every 3.
  document.querySelectorAll(".intro p, main p").forEach(p => {
    if (p.textContent.includes("every 30 seconds")) p.textContent = p.textContent.replace("every 30 seconds", "every few seconds");
  });

  refresh();
  setInterval(refresh, 3000);
})();
