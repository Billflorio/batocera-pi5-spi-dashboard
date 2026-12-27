const API_BASE = "http://127.0.0.1:2034";

const VIEWS = ["art", "stats", "info"];
const VIEW_LABELS = { art: "ART", stats: "STATS", info: "INFO" };
let currentViewIdx = 0;

let currentArtList = [];
let currentArtIdx = 0;
let toastTimer = null;
let lastRunningId = null;
let lastTouchSeq = -1;

function $(id) {
  return document.getElementById(id);
}

function bindTap(el, fn) {
  if (!el) return;
  let lastTap = 0;
  const handler = (ev) => {
    const now = Date.now();
    if (now - lastTap < 280) return;
    lastTap = now;
    if (ev.cancelable) ev.preventDefault();
    fn(ev);
  };
  el.addEventListener("pointerdown", handler);
  el.addEventListener("touchstart", handler, { passive: false });
  el.addEventListener("click", handler);
}

function showTapDot(x, y) {
  let dot = $("tap-dot");
  if (!dot) {
    dot = document.createElement("div");
    dot.id = "tap-dot";
    $("app").appendChild(dot);
  }
  dot.style.left = Math.round(x) + "px";
  dot.style.top = Math.round(y) + "px";
  dot.classList.remove("hidden");
  clearTimeout(dot._t);
  dot._t = setTimeout(() => dot.classList.add("hidden"), 900);
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 1800);
}

function setView(idx) {
  currentViewIdx = idx % VIEWS.length;
  const activeName = VIEWS[currentViewIdx];
  VIEWS.forEach((v) => {
    const sec = $("view-" + v);
    if (sec) sec.classList.toggle("active", v === activeName);
  });
  $("btn-view-lbl").textContent = VIEW_LABELS[activeName];
}

function renderArt() {
  const img = $("art-img");
  const placeholder = $("art-placeholder");
  const badge = $("art-badge");

  if (!currentArtList.length) {
    img.classList.add("hidden");
    badge.classList.add("hidden");
    placeholder.classList.remove("hidden");
    return;
  }

  const item = currentArtList[currentArtIdx % currentArtList.length];
  img.src = item.url;
  img.classList.remove("hidden");
  placeholder.classList.add("hidden");

  if (currentArtList.length > 1) {
    badge.textContent = item.label + " " + ((currentArtIdx % currentArtList.length) + 1) + "/" + currentArtList.length;
    badge.classList.remove("hidden");
  } else {
    badge.textContent = item.label;
    badge.classList.remove("hidden");
  }
}

function formatYear(raw) {
  if (!raw || raw.length < 4) return "";
  const y = raw.substring(0, 4);
  return /^\d{4}$/.test(y) && y !== "0000" ? y : "";
}

// Called natively by Batocera's batocera-backglass-window when a system is highlighted
window.onSystem = function (data) {
  const name = data.fullname || data.name || "System";
  currentArtList = [];
  currentArtIdx = 0;
  if (data.logo) {
    currentArtList.push({ label: "LOGO", url: data.logo });
  }
  renderArt();

  $("art-title").textContent = name;
  $("art-meta").textContent = "System • Browse games on HDMI";

  // Update Info view
  $("info-title").textContent = name;
  $("info-sub").textContent = "System selected";
  $("info-tags").innerHTML = "";
  $("info-desc").textContent = "Open this system on your HDMI screen to view game artwork, marquees, and details here.";
  if (data.logo) {
    $("info-thumb").src = data.logo;
    $("info-thumb").classList.remove("hidden");
  } else {
    $("info-thumb").classList.add("hidden");
  }
};

// Called natively by Batocera's batocera-backglass-window when a game is highlighted
window.onGame = function (data) {
  const title = data.name || "Unknown Game";
  const artPriority = [
    ["marquee", "MARQUEE"],
    ["wheel", "WHEEL"],
    ["image", "IMAGE"],
    ["boxart", "BOXART"],
    ["fanart", "FANART"],
    ["titleshot", "TITLE"],
    ["mix", "MIX"],
    ["thumbnail", "THUMB"],
    ["systemLogo", "SYSTEM"]
  ];

  currentArtList = [];
  currentArtIdx = 0;
  const seen = new Set();
  for (const [key, label] of artPriority) {
    if (data[key] && !seen.has(data[key])) {
      seen.add(data[key]);
      currentArtList.push({ label, url: data[key] });
    }
  }
  renderArt();

  const year = formatYear(data.releasedate);
  const metaParts = [];
  if (data.systemFullname || data.systemName) metaParts.push(data.systemFullname || data.systemName.toUpperCase());
  if (year) metaParts.push(year);
  if (data.genre) metaParts.push(data.genre);
  if (data.players) metaParts.push(data.players + "P");
  if (data.developer) metaParts.push(data.developer);

  $("art-title").textContent = title;
  $("art-meta").textContent = metaParts.join(" • ") || "Game selected";

  // Update Info view
  $("info-title").textContent = title;
  $("info-sub").textContent = [data.developer, data.publisher, year].filter(Boolean).join(" • ") || "Game Details";
  const tagsEl = $("info-tags");
  tagsEl.innerHTML = "";
  const tags = [];
  if (data.genre) tags.push(data.genre);
  if (data.players) tags.push(data.players + " Players");
  if (data.rating) {
    const pct = Math.round(parseFloat(data.rating) * 100);
    if (!isNaN(pct) && pct > 0) tags.push("★ " + pct + "%");
  }
  tags.forEach((t) => {
    const sp = document.createElement("span");
    sp.className = "tag";
    sp.textContent = t;
    tagsEl.appendChild(sp);
  });

  const thumbUrl = data.thumbnail || data.boxart || data.image || data.marquee || "";
  if (thumbUrl) {
    $("info-thumb").src = thumbUrl;
    $("info-thumb").classList.remove("hidden");
  } else {
    $("info-thumb").classList.add("hidden");
  }

  $("info-desc").textContent = data.desc || "No description available for this game.";
};

function tempClass(t) {
  if (t >= 72) return "hot";
  if (t >= 60) return "warn";
  return "ok";
}

function updateVolumeUI(vol, muted) {
  const pill = $("pill-vol");
  const muteBtn = $("btn-mute");
  if (muted) {
    pill.textContent = "MUTE";
    pill.className = "pill pill-vol muted";
    muteBtn.classList.add("active-mute");
  } else {
    pill.textContent = "VOL " + vol + "%";
    pill.className = "pill pill-vol";
    muteBtn.classList.remove("active-mute");
  }
}

async function pollStats() {
  try {
    const res = await fetch(API_BASE + "/stats");
    if (!res.ok) return;
    const s = await res.json();

    // Top bar
    const tc = tempClass(s.temp_c);
    const pt = $("pill-temp");
    pt.textContent = s.temp_c.toFixed(1) + "°C";
    pt.className = "pill " + tc;

    $("pill-cpu").textContent = "CPU " + Math.round(s.cpu_pct) + "%";
    $("pill-ram").textContent = "RAM " + Math.round(s.ram_pct) + "%";
    $("clock").textContent = s.time || "--:--";
    updateVolumeUI(s.volume, s.muted);

    // Welcome IP hint
    if (s.ip && $("welcome-ip")) {
      $("welcome-ip").textContent = "IP: " + s.ip + " • Browse games on HDMI";
    }

    // Stats View
    $("s-temp").textContent = s.temp_c.toFixed(1) + "°C";
    const bt = $("b-temp");
    bt.style.width = Math.min(100, Math.max(5, Math.round((s.temp_c / 85) * 100))) + "%";
    bt.className = "bar-fill " + tc;

    $("s-cpu").innerHTML = Math.round(s.cpu_pct) + "% <small>" + s.cpu_ghz.toFixed(2) + " GHz</small>";
    $("b-cpu").style.width = Math.min(100, Math.round(s.cpu_pct)) + "%";

    const ramUsedGb = (s.ram_used_mb / 1024).toFixed(1);
    const ramTotGb = (s.ram_total_mb / 1024).toFixed(1);
    $("s-ram").textContent = ramUsedGb + " / " + ramTotGb + " GB";
    $("b-ram").style.width = Math.min(100, Math.round(s.ram_pct)) + "%";

    $("s-disk").textContent = s.disk_free_gb + " GB free";
    $("b-disk").style.width = Math.min(100, Math.round(s.disk_pct)) + "%";

    if (s.fan_rpm !== null && s.fan_rpm !== undefined) {
      $("s-fan").textContent = s.fan_rpm + " RPM";
    } else if (s.fan_state !== null && s.fan_state !== undefined) {
      $("s-fan").textContent = "Level " + s.fan_state;
    } else {
      $("s-fan").textContent = "Auto PWM";
    }
    $("s-uptime").textContent = "Uptime: " + s.uptime;
    $("s-ip").textContent = s.ip || "Offline";
  } catch (e) {
    // API starting up
  }
}

async function postAction(endpoint) {
  const res = await fetch(API_BASE + endpoint, { method: "POST" });
  return res.json();
}

async function pollRunningGame() {
  try {
    const res = await fetch(API_BASE + "/running_game");
    if (!res.ok) return;
    const data = await res.json();
    const g = data.game;
    if (g && g.name) {
      const key = (g.id || g.path || g.name);
      if (key !== lastRunningId) {
        lastRunningId = key;
        window.onGame(g);
      }
    } else {
      lastRunningId = null;
    }
  } catch (e) {}
}

async function pollTouch() {
  try {
    const res = await fetch(API_BASE + "/touch?since=" + Math.max(0, lastTouchSeq));
    if (!res.ok) return;
    const data = await res.json();
    if (lastTouchSeq < 0) {
      lastTouchSeq = typeof data.seq === "number" ? data.seq : 0;
      return;
    }
    if (Array.isArray(data.events)) {
      for (const ev of data.events) {
        lastTouchSeq = Math.max(lastTouchSeq, ev.seq);
        showTapDot(ev.x, ev.y);
        const target = document.elementFromPoint(ev.x, ev.y);
        const btn = target ? target.closest("button, #art-box") : null;
        if (btn) {
          btn.click();
        } else {
          showToast("Tap (" + ev.x + ", " + ev.y + ")");
        }
      }
    }
  } catch (e) {}
}

document.addEventListener("DOMContentLoaded", () => {
  // Visual tap feedback anywhere on screen
  document.addEventListener("pointerdown", (e) => showTapDot(e.clientX, e.clientY));
  document.addEventListener("touchstart", (e) => {
    if (e.touches && e.touches[0]) {
      showTapDot(e.touches[0].clientX, e.touches[0].clientY);
    }
  }, { passive: true });

  // Tap artwork to cycle marquee/boxart/fanart
  bindTap($("art-box"), () => {
    if (currentArtList.length > 1) {
      currentArtIdx = (currentArtIdx + 1) % currentArtList.length;
      renderArt();
      showToast("Art: " + currentArtList[currentArtIdx].label);
    }
  });

  bindTap($("btn-voldown"), async () => {
    try {
      const r = await postAction("/action/vol_down");
      updateVolumeUI(r.volume, r.muted);
      showToast("Volume " + r.volume + "%");
    } catch (e) {}
  });

  bindTap($("btn-volup"), async () => {
    try {
      const r = await postAction("/action/vol_up");
      updateVolumeUI(r.volume, r.muted);
      showToast("Volume " + r.volume + "%");
    } catch (e) {}
  });

  bindTap($("btn-mute"), async () => {
    try {
      const r = await postAction("/action/mute");
      updateVolumeUI(r.volume, r.muted);
      showToast(r.muted ? "Audio Muted" : "Volume " + r.volume + "%");
    } catch (e) {}
  });

  bindTap($("btn-snap"), async () => {
    showToast("Capturing HDMI...");
    try {
      const r = await postAction("/action/screenshot");
      showToast(r.ok ? "Saved: " + r.file : "Screenshot failed");
    } catch (e) {
      showToast("Screenshot error");
    }
  });

  bindTap($("btn-exit"), async () => {
    showToast("Exiting game...");
    try {
      const r = await postAction("/action/exit_game");
      showToast(r.code === 21 ? "No game running" : (r.ok ? "Returned to menu" : "Exit error"));
    } catch (e) {
      showToast("Exit error");
    }
  });

  bindTap($("btn-view"), () => {
    setView(currentViewIdx + 1);
  });

  pollStats();
  pollRunningGame();
  pollTouch();
  setInterval(pollStats, 2500);
  setInterval(pollRunningGame, 3000);
  setInterval(pollTouch, 120);
});
