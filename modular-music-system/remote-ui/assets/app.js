/* Music Remote — phone web app logic.
 * Targets Safari 12 (iPhone 5s / iOS 12): ES5-safe, no optional chaining,
 * no async/await, WebSocket with REST polling fallback.
 *
 * It is served BY the RT, so by default it talks to the same origin it was
 * loaded from -- meaning if you opened http://music.local:8000/remote/ on the
 * phone, it just works with zero configuration. The settings sheet only matters
 * if you load it some other way.
 */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  // ---- target host -------------------------------------------------------
  // Default to the origin that served this page (the RT).
  var savedHost = localStorage.getItem("rt_host");
  var savedPort = localStorage.getItem("rt_port");
  var defHost = location.hostname || "music.local";
  var defPort = location.port || "8000";
  var host = savedHost || defHost;
  var port = savedPort || defPort;

  function base() { return "http://" + host + ":" + port; }
  function wsUrl() { return "ws://" + host + ":" + port + "/ws"; }

  var ws = null, wsAlive = false, pollTimer = null;
  var seeking = false, voling = false, lastDur = 0;

  // ---- helpers -----------------------------------------------------------
  function mmss(s) {
    s = Math.max(0, Math.floor(s || 0));
    var m = Math.floor(s / 60), ss = s % 60;
    return m + ":" + (ss < 10 ? "0" + ss : ss);
  }
  function post(path, body) {
    var x = new XMLHttpRequest();
    try {
      x.open("POST", base() + path, true);
      x.setRequestHeader("Content-Type", "application/json");
      x.timeout = 4000;
      x.send(JSON.stringify(body || {}));
    } catch (e) {}
  }
  function getState() {
    var x = new XMLHttpRequest();
    x.open("GET", base() + "/api/state", true);
    x.timeout = 4000;
    x.onreadystatechange = function () {
      if (x.readyState === 4) {
        if (x.status >= 200 && x.status < 300) {
          setConnected(true);
          try { var d = JSON.parse(x.responseText); render(d.state); } catch (e) {}
        } else { setConnected(false); }
      }
    };
    x.ontimeout = function () { setConnected(false); };
    x.onerror = function () { setConnected(false); };
    try { x.send(); } catch (e) { setConnected(false); }
  }

  function sendCmd(wsMsg, restPath, restBody) {
    if (wsAlive && ws && ws.readyState === 1) ws.send(JSON.stringify(wsMsg));
    else post(restPath, restBody);
  }

  // ---- rendering ---------------------------------------------------------
  function render(s) {
    if (!s) return;
    var t = s.track || {};
    lastDur = t.duration || 0;

    $("src").textContent = (s.source || "none").toUpperCase();
    $("src").style.color = s.source === "spotify" ? "#1db954" : "#5b8def";
    $("title").textContent = t.title || "Nothing playing";
    $("artist").textContent = t.artist || "\u2014";
    $("play").innerHTML = s.is_playing ? "&#10074;&#10074;" : "&#9654;";

    if (!seeking) {
      $("seek").value = lastDur ? (s.position / lastDur * 100) : 0;
      $("cur").textContent = mmss(s.position);
      $("dur").textContent = mmss(lastDur);
    }
    if (!voling) {
      $("vol").value = s.volume >= 0 ? s.volume : 50;
    }
    $("mute").innerHTML = s.muted ? "&#128263;" : "&#128266;";

    // artwork
    var art = $("art"), glyph = $("glyph");
    if (t.artwork_url) {
      if (!art.querySelector("img")) {
        var img = document.createElement("img");
        img.onerror = function () { this.parentNode && this.parentNode.removeChild(this); glyph.style.display = ""; };
        art.appendChild(img);
      }
      art.querySelector("img").src = t.artwork_url;
      glyph.style.display = "none";
    } else {
      var ex = art.querySelector("img");
      if (ex) ex.parentNode.removeChild(ex);
      glyph.style.display = "";
    }
  }

  function setConnected(v) {
    $("dot").className = "dot " + (v ? "on" : "off");
    $("statusText").textContent = v ? "Connected" : "Searching for music box\u2026";
  }

  // ---- websocket ---------------------------------------------------------
  function connectWS() {
    try {
      ws = new WebSocket(wsUrl());
      ws.onopen = function () { wsAlive = true; setConnected(true); stopPoll(); };
      ws.onmessage = function (ev) {
        try { var m = JSON.parse(ev.data); if (m.type === "state") { setConnected(true); render(m.state); } } catch (e) {}
      };
      ws.onclose = function () { wsAlive = false; startPoll(); setTimeout(connectWS, 3000); };
      ws.onerror = function () { try { ws.close(); } catch (e) {} };
    } catch (e) { startPoll(); }
  }
  function startPoll() { if (!pollTimer) { pollTimer = setInterval(getState, 1000); } }
  function stopPoll() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } }

  // ---- controls ----------------------------------------------------------
  $("play").addEventListener("click", function () { sendCmd({ action: "playpause" }, "/api/playpause"); });
  $("next").addEventListener("click", function () { sendCmd({ action: "next" }, "/api/next"); });
  $("prev").addEventListener("click", function () { sendCmd({ action: "previous" }, "/api/previous"); });
  $("mute").addEventListener("click", function () { sendCmd({ action: "mute" }, "/api/mute"); });

  var seek = $("seek");
  seek.addEventListener("input", function () { seeking = true; $("cur").textContent = mmss(seek.value / 100 * lastDur); });
  seek.addEventListener("change", function () {
    var pos = seek.value / 100 * lastDur;
    sendCmd({ action: "seek", position: pos }, "/api/seek", { position: pos });
    setTimeout(function () { seeking = false; }, 400);
  });

  var vol = $("vol");
  vol.addEventListener("input", function () { voling = true; });
  vol.addEventListener("change", function () {
    sendCmd({ action: "volume", value: parseInt(vol.value, 10) }, "/api/volume", { value: parseInt(vol.value, 10) });
    setTimeout(function () { voling = false; }, 400);
  });

  // ---- settings sheet ----------------------------------------------------
  $("gearBtn").addEventListener("click", function () {
    $("hostInput").value = host; $("portInput").value = port;
    $("sheet").className = "sheet open";
  });
  $("sheetCancel").addEventListener("click", function () { $("sheet").className = "sheet"; });
  $("sheetSave").addEventListener("click", function () {
    var h = $("hostInput").value.replace(/\s/g, "");
    var p = $("portInput").value.replace(/\s/g, "");
    if (h) { host = h; localStorage.setItem("rt_host", h); }
    if (p) { port = p; localStorage.setItem("rt_port", p); }
    $("sheet").className = "sheet";
    try { if (ws) ws.close(); } catch (e) {}
    connectWS(); getState();
  });

  // ---- boot --------------------------------------------------------------
  setConnected(false);
  connectWS();
  startPoll();
  getState();
})();
