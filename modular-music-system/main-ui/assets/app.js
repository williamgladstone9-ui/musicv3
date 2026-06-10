/* Modular Music System — Main Control UI logic
 * Talks to the FastAPI server on the same host. Uses a WebSocket for live state
 * and falls back to REST polling if the socket drops. Designed to run on the
 * Surface RT's own screen (also works in any browser for testing).
 */
(() => {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => document.querySelectorAll(s);

  // When served by the backend, same-origin. For standalone preview we still
  // build a base so the UI renders even with no server.
  const API = location.origin.startsWith("http") ? location.origin : "";
  let ws = null, wsAlive = false, pollTimer = null;
  let seeking = false, volChanging = false;
  let lastState = null;

  /* ---------- helpers ---------- */
  const fmt = (s) => {
    s = Math.max(0, Math.floor(s || 0));
    const m = Math.floor(s / 60), ss = String(s % 60).padStart(2, "0");
    return `${m}:${ss}`;
  };
  async function post(path, body) {
    try {
      const r = await fetch(API + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
      });
      return await r.json();
    } catch (e) { return null; }
  }
  async function get(path) {
    try { return await (await fetch(API + path)).json(); }
    catch (e) { return null; }
  }

  /* ---------- navigation ---------- */
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => {
    $$(".nav-item").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    const v = b.dataset.view;
    $$(".view").forEach((x) => x.classList.remove("active"));
    $("#view-" + v).classList.add("active");
    if (v === "library") loadLibrary();
    if (v === "downloads") loadDownloads();
  }));

  /* ---------- transport ---------- */
  $("#playBtn").addEventListener("click", () => sendOrPost({ action: "playpause" }, "/api/playpause"));
  $("#nextBtn").addEventListener("click", () => sendOrPost({ action: "next" }, "/api/next"));
  $("#prevBtn").addEventListener("click", () => sendOrPost({ action: "previous" }, "/api/previous"));
  $("#muteBtn").addEventListener("click", () => sendOrPost({ action: "mute" }, "/api/mute"));

  $("#shuffleBtn").addEventListener("click", () => {
    const on = !(lastState && lastState.shuffle);
    post("/api/shuffle", { on });
  });
  $("#repeatBtn").addEventListener("click", () => {
    const on = !(lastState && lastState.repeat);
    post("/api/repeat", { on });
  });

  // seek
  const seekBar = $("#seekBar");
  seekBar.addEventListener("input", () => {
    seeking = true;
    if (lastState) $("#curTime").textContent = fmt(seekBar.value / 100 * lastState.track.duration);
  });
  seekBar.addEventListener("change", () => {
    if (lastState) {
      const pos = seekBar.value / 100 * lastState.track.duration;
      sendOrPost({ action: "seek", position: pos }, "/api/seek", { position: pos });
    }
    setTimeout(() => (seeking = false), 400);
  });

  // volume
  const volBar = $("#volBar");
  volBar.addEventListener("input", () => {
    volChanging = true;
    $("#volVal").textContent = volBar.value;
  });
  volBar.addEventListener("change", () => {
    sendOrPost({ action: "volume", value: +volBar.value }, "/api/volume", { value: +volBar.value });
    setTimeout(() => (volChanging = false), 400);
  });

  // source switch
  $$(".ss").forEach((b) => b.addEventListener("click", () => {
    post("/api/source", { source: b.dataset.src });
    $$(".ss").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
  }));

  function sendOrPost(wsMsg, restPath, restBody) {
    if (wsAlive && ws && ws.readyState === 1) ws.send(JSON.stringify(wsMsg));
    else post(restPath, restBody);
  }

  /* ---------- state rendering ---------- */
  function render(state, downloads) {
    lastState = state;
    const t = state.track || {};

    // now playing
    $("#npTitle").textContent = t.title || "Nothing playing";
    $("#npArtist").textContent = t.artist || "—";
    $("#npSource").textContent = (state.source || "none").toUpperCase();
    $("#playBtn").textContent = state.is_playing ? "⏸" : "▶";

    // artwork
    const art = $("#npArt");
    if (t.artwork_url) {
      art.innerHTML = `<img src="${t.artwork_url}" alt="" onerror="this.remove()"/>`;
    } else if (!art.querySelector("#npArtGlyph")) {
      art.innerHTML = `<span id="npArtGlyph">♪</span>`;
    }

    // seek
    if (!seeking) {
      const dur = t.duration || 0;
      seekBar.value = dur ? (state.position / dur * 100) : 0;
      $("#curTime").textContent = fmt(state.position);
      $("#durTime").textContent = fmt(dur);
    }

    // volume
    if (!volChanging) {
      volBar.value = state.volume >= 0 ? state.volume : 50;
      $("#volVal").textContent = state.volume >= 0 ? state.volume : "—";
    }
    $("#muteBtn").textContent = state.muted ? "🔇" : "🔊";

    // toggles
    $("#shuffleBtn").classList.toggle("active", !!state.shuffle);
    $("#repeatBtn").classList.toggle("active", !!state.repeat);

    // net + source pill
    const netDot = $("#netDot"), netLabel = $("#netLabel");
    netDot.className = "dot " + (state.online ? "on" : "off");
    netLabel.textContent = state.online ? "Online" : "Offline";
    const pill = $("#srcPill");
    pill.textContent = (state.source || "none").toUpperCase();
    pill.className = "src-pill " + (state.source || "");

    // settings tab
    $("#setNet").textContent = state.online ? "Connected" : "Offline";
    $("#setSpot").textContent = state.online ? "Available" : "Unavailable (offline)";
    $("#setSrc").textContent = (state.source || "none").toUpperCase();
    $("#setVol").textContent = (state.volume >= 0 ? state.volume : "—") + (state.muted ? " (muted)" : "");

    if (downloads) renderDownloads(downloads);
  }

  /* ---------- websocket ---------- */
  function connectWS() {
    try {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws`);
      ws.onopen = () => { wsAlive = true; stopPolling(); };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "state") render(msg.state, msg.downloads);
      };
      ws.onclose = () => { wsAlive = false; startPolling(); setTimeout(connectWS, 3000); };
      ws.onerror = () => { try { ws.close(); } catch (e) {} };
    } catch (e) { startPolling(); }
  }
  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      const d = await get("/api/state");
      if (d) render(d.state, d.downloads);
    }, 1500);
  }
  function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } }

  /* ---------- library ---------- */
  let libCache = [];
  async function loadLibrary() {
    const d = await get("/api/library");
    libCache = (d && d.tracks) || [];
    renderTracks(libCache);
  }
  function renderTracks(tracks) {
    const list = $("#trackList");
    if (!tracks.length) {
      list.innerHTML = `<div class="empty">No local tracks yet. Download some from the Downloads tab.</div>`;
      return;
    }
    list.innerHTML = tracks.map((t, i) => `
      <div class="track" data-uri="${encodeURIComponent(t.uri)}">
        <div class="t-idx">${i + 1}</div>
        <div class="t-play">▶</div>
        <div class="t-main">
          <div class="t-title">${esc(t.title)}</div>
          <div class="t-artist">${esc(t.artist)}</div>
        </div>
        <div class="t-dur">${fmt(t.duration)}</div>
      </div>`).join("");
    list.querySelectorAll(".track").forEach((row) =>
      row.addEventListener("click", () =>
        post("/api/library/play", { uri: decodeURIComponent(row.dataset.uri) })));
  }
  $("#libSearch").addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase();
    renderTracks(libCache.filter((t) =>
      (t.title + t.artist + t.album).toLowerCase().includes(q)));
  });
  $("#playAllBtn").addEventListener("click", () => post("/api/library/playall"));
  $("#rescanBtn").addEventListener("click", async () => {
    await post("/api/library/rescan"); setTimeout(loadLibrary, 1200);
  });

  /* ---------- downloads ---------- */
  async function loadDownloads() {
    const d = await get("/api/downloads");
    if (d) {
      renderDownloads(d.downloads);
      const hint = $("#dlHint");
      if (!d.online) { hint.classList.add("warn"); hint.textContent = "⚠ Offline — connect to the internet to download new music."; }
      else { hint.classList.remove("warn"); hint.textContent = "Downloads need internet. Music is saved to the RT and plays offline forever."; }
    }
  }
  function renderDownloads(jobs) {
    const list = $("#dlList");
    if (!jobs || !jobs.length) {
      list.innerHTML = `<div class="empty">No downloads queued.</div>`;
      return;
    }
    list.innerHTML = jobs.map((j) => `
      <div class="dl-item">
        <div class="dl-top">
          <div class="dl-url">${esc(j.title || j.url)}</div>
          <div class="dl-state ${j.status}">${j.status}</div>
        </div>
        <div class="dl-bar"><div class="dl-fill" style="width:${j.progress || 0}%"></div></div>
        <div class="dl-msg">${esc(j.message || "")}</div>
      </div>`).join("");
  }
  $("#dlAddBtn").addEventListener("click", addDownload);
  $("#dlUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") addDownload(); });
  async function addDownload() {
    const url = $("#dlUrl").value.trim();
    if (!url) return;
    const r = await post("/api/downloads", { url });
    if (r && r.ok) { $("#dlUrl").value = ""; loadDownloads(); }
    else if (r && r.error) {
      const hint = $("#dlHint"); hint.classList.add("warn"); hint.textContent = "⚠ " + r.error;
    }
  }
  $("#clearDoneBtn").addEventListener("click", async () => {
    await post("/api/downloads/clear"); loadDownloads();
  });

  const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* ---------- network mode (single radio: hotspot <-> online) ---------- */
  let curMode = "hotspot";
  async function loadNetMode() {
    const d = await get("/api/netmode");
    if (d) applyNetMode(d.mode);
  }
  function applyNetMode(mode) {
    curMode = mode || "hotspot";
    document.querySelectorAll(".nm").forEach((b) =>
      b.classList.toggle("active", b.dataset.mode === curMode));
    const banner = $("#modeBanner");
    if (banner) {
      const online = curMode === "online";
      banner.classList.toggle("online", online);
      $("#mbTitle").textContent = online ? "You're Online" : "You're in Hotspot mode";
      $("#mbSub").textContent = online
        ? "The RT is on your Wi-Fi for downloads. The phone remotes are offline until you switch back to Hotspot."
        : "The phones are connected but there's no internet. Switch online to download (the remotes drop until you switch back).";
      $("#mbToggle").textContent = online ? "📶 Back to Hotspot" : "🌐 Go online";
    }
    const setMode = $("#setMode");
    if (setMode) setMode.textContent = curMode === "online" ? "Online (client)" : "Hotspot (access point)";
  }
  async function switchMode(mode) {
    if (mode === "online") {
      // ask for credentials if we have none saved
      const info = await get("/api/netmode");
      const known = (info && info.known_networks) || [];
      let ssid = null, password = null;
      if (!known.length) {
        ssid = prompt("Wi-Fi network name (SSID) to go online:");
        if (!ssid) return;
        password = prompt("Wi-Fi password for “" + ssid + "”:");
        if (password === null) return;
      }
      flagBusy(true);
      await post("/api/netmode", { mode: "online", ssid, password });
    } else {
      flagBusy(true);
      await post("/api/netmode", { mode: "hotspot" });
    }
    setTimeout(() => { flagBusy(false); loadNetMode(); }, 2500);
  }
  function flagBusy(b) {
    document.querySelectorAll(".nm").forEach((x) => x.classList.toggle("busy", b));
  }
  document.querySelectorAll(".nm").forEach((b) =>
    b.addEventListener("click", () => switchMode(b.dataset.mode)));
  const mbToggle = $("#mbToggle");
  if (mbToggle) mbToggle.addEventListener("click", () =>
    switchMode(curMode === "online" ? "hotspot" : "online"));

  /* ---------- boot ---------- */
  connectWS();
  startPolling();
  loadNetMode();
  setInterval(loadNetMode, 8000);
})();
