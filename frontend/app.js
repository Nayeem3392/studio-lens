"use strict";
/* Studio Lens frontend — no framework, no CDNs. Talks to the local API only. */

const $ = (selector) => document.querySelector(selector);
const HEADERS = { "X-Studio-Lens": "1" };
const JSON_HEADERS = { ...HEADERS, "Content-Type": "application/json" };
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

let lastResult = null;
let analyzing = false;

const esc = (value) =>
  String(value ?? "").replace(/[&<>"]/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));

/* Only allow plain hex colours into inline styles. */
const safeHex = (value) => (/^#[0-9a-f]{6}$/i.test(value || "") ? value : "#888888");
const safeUrl = (value) => (/^https?:\/\//i.test(value || "") ? value : "#");

const emptyState = (message) => `<p class="state state-empty">${esc(message)}</p>`;
const errorState = (message) => `<p class="state state-error" role="alert">${esc(message)}</p>`;

async function apiJson(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Could not reach the Studio Lens server. Is it still running? Try again.");
  }
  let data = {};
  try { data = await response.json(); } catch { /* non-JSON error body */ }
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "";
    throw new Error(detail || `Something went wrong (HTTP ${response.status}). Please try again.`);
  }
  return data;
}

function setBusy(button, busy, busyLabel) {
  if (!button) return;
  if (busy) {
    button.dataset.label = button.textContent;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    if (busyLabel) button.textContent = busyLabel;
  } else {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    if (button.dataset.label) button.textContent = button.dataset.label;
  }
}

/* ---------- Analyze ---------- */

async function analyze(file) {
  if (!file || analyzing) return;
  analyzing = true;
  const status = $("#status");
  const errorBox = $("#analyze-error");
  const loading = $("#analyze-loading");
  errorBox.hidden = true;
  loading.hidden = false;
  status.innerHTML = `<span class="spinner" aria-hidden="true"></span>Analyzing ${esc(file.name)} … measuring frames, cuts and audio. This can take a few seconds.`;
  $("#analyze").setAttribute("aria-busy", "true");

  const form = new FormData();
  form.append("file", file);
  try {
    const data = await apiJson("/api/analyze", { method: "POST", headers: HEADERS, body: form });
    lastResult = data;
    render(data);
    status.textContent = `✅ Done — ${data.name || file.name}`;
    loadHistory();
  } catch (error) {
    status.textContent = "";
    errorBox.textContent = `⚠️ ${error.message}`;
    errorBox.hidden = false;
  } finally {
    analyzing = false;
    loading.hidden = true;
    $("#analyze").removeAttribute("aria-busy");
    $("#file").value = ""; // allow re-choosing the same file
  }
}

function render(d) {
  $("#result").hidden = false;

  const stats = [
    [`${d.duration_seconds}s`, "Duration"],
    [`${d.fps} fps`, "Frame rate"],
    [d.dominant_color_style, "Colour style"],
    [d.pacing.label, "Pacing"],
    [`${d.pacing.cuts_per_minute}/min`, "Cuts"],
    [d.motion_label, "Motion"],
    [d.aspect.ratio, "Aspect"],
    [d.avg_brightness, "Brightness"],
    [d.avg_contrast, "Contrast"],
  ];
  $("#stats").innerHTML = stats
    .map(([value, label]) => `<div class="stat"><dd>${esc(value)}</dd><dt>${esc(label)}</dt></div>`)
    .join("");

  $("#palette").innerHTML = d.palette.length
    ? d.palette.map((p) =>
        `<div class="swatch" role="listitem" style="background:${safeHex(p.hex)};flex:${Math.max(p.share, 1)}" ` +
        `aria-label="Colour ${esc(p.hex)}, ${esc(p.share)} percent of sampled frames">` +
        `<span aria-hidden="true">${esc(p.hex)} ${esc(p.share)}%</span></div>`).join("")
    : emptyState("No palette could be measured from this video.");

  const thumbs = d.thumbnails.filter((t) => t.src);
  $("#thumbs").innerHTML = thumbs.length
    ? thumbs.map((t) =>
        `<figure><img src="${esc(t.src)}" alt="Sampled video frame at ${esc(t.time)} seconds" loading="lazy">` +
        `<figcaption>${esc(t.time)}s</figcaption></figure>`).join("")
    : emptyState("No scene thumbnails could be captured.");

  $("#cuts").innerHTML = d.cuts.length
    ? d.cuts.map((c) => `<span class="chip"><span aria-hidden="true">✂️</span> ${esc(c.time)}s · ${esc(c.type)}</span>`).join("")
    : emptyState("No hard cuts detected in the sampled frames — this looks like one continuous shot.");

  const a = d.audio;
  $("#audio").innerHTML = a
    ? `<span class="chip"><span aria-hidden="true">🔊</span> ${esc(a.loudness_dbfs ?? "—")} dBFS</span>` +
      `<span class="chip"><span aria-hidden="true">🤫</span> silence ${esc(a.silence_percent)}%</span>` +
      `<span class="chip">${a.speech_like ? "🗣️ speech-like" : "🎵 not speech-like"}</span>` +
      `<span class="chip"><span aria-hidden="true">🥁</span> ${a.tempo_bpm ? `${esc(a.tempo_bpm)} BPM` : "tempo n/a"}</span>` +
      `<p class="honest">${esc(a.tempo_note)}</p>`
    : emptyState("No audio track could be read (ffmpeg missing, or the file has no audio). The visual analysis above is still complete.");

  $("#blueprint").innerHTML = d.blueprint.length
    ? d.blueprint.map((card) =>
        `<article class="tile">` +
        (card.swatches
          ? `<div class="swatches" aria-hidden="true">${card.swatches.map((s) => `<i style="background:${safeHex(s)}"></i>`).join("")}</div>`
          : "") +
        `<h4>${esc(card.title)}</h4><p class="honest">${esc(card.why)}</p>` +
        `<ul>${card.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></article>`).join("")
    : emptyState("No blueprint cards for this video yet.");

  $("#honesty").textContent = d.honesty;
  drawChart(d.brightness_timeline);

  const title = $("#result-title");
  title.textContent = `Analysis result for ${d.name || "your video"}`;
  $("#result").scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth" });
  title.focus({ preventScroll: true });
}

function drawChart(timeline) {
  const canvas = $("#chart");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!timeline.length) {
    canvas.setAttribute("aria-label", "Brightness timeline: no data measured.");
    return;
  }
  const values = timeline.map((p) => p.v);
  const max = Math.max(...values, 1);
  const min = Math.min(...values);
  canvas.setAttribute(
    "aria-label",
    `Line chart of measured brightness over ${timeline[timeline.length - 1].t} seconds. ` +
    `Brightness ranges from ${min} to ${Math.max(...values)} out of 255.`
  );
  ctx.strokeStyle = "#c6281c";
  ctx.lineWidth = 4;
  ctx.lineJoin = "round";
  ctx.beginPath();
  timeline.forEach((point, i) => {
    const x = (i / (timeline.length - 1 || 1)) * (canvas.width - 30) + 15;
    const y = canvas.height - 15 - (point.v / max) * (canvas.height - 30);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
}

/* Drop zone: click, keyboard and drag-and-drop all reach the same path. */
const drop = $("#drop");
const fileInput = $("#file");
drop.addEventListener("click", () => fileInput.click());
drop.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener("change", (event) => analyze(event.target.files[0]));
["dragenter", "dragover", "dragleave", "drop"].forEach((name) => {
  drop.addEventListener(name, (event) => {
    event.preventDefault();
    drop.classList.toggle("over", name === "dragenter" || name === "dragover");
    if (name === "drop") analyze(event.dataTransfer.files[0]);
  });
});
/* Stop the browser opening a video dropped outside the zone. */
["dragover", "drop"].forEach((name) =>
  document.addEventListener(name, (event) => event.preventDefault()));

/* ---------- Link inspection (metadata only) ---------- */

$("#link-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const url = $("#url").value.trim();
  const out = $("#linkOut");
  if (!url) {
    out.innerHTML = errorState("Paste a video link first — or drop the file above for full analysis.");
    $("#url").focus();
    return;
  }
  const button = $("#linkBtn");
  setBusy(button, true, "Inspecting…");
  out.innerHTML = `<p class="status"><span class="spinner" aria-hidden="true"></span>Inspecting link metadata…</p>`;
  try {
    const d = await apiJson("/api/link-info", {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ url }),
    });
    out.innerHTML =
      `<article class="tile"><h4>${esc(d.title)}</h4>` +
      `<p>${esc(d.uploader)}${d.duration ? ` · ${Math.round(d.duration)}s` : ""}` +
      `${d.view_count != null ? ` · ${Number(d.view_count).toLocaleString()} views` : ""}</p>` +
      `<p class="honest">${esc(d.note)}</p></article>`;
  } catch (error) {
    out.innerHTML = errorState(`⚠️ ${error.message}`);
  } finally {
    setBusy(button, false);
  }
});

/* ---------- Export ---------- */

$("#exportBtn").addEventListener("click", () => {
  if (!lastResult) return;
  const d = lastResult;
  const text =
    `STUDIO LENS REPORT\n${d.name}\n` +
    `Duration ${d.duration_seconds}s · ${d.fps}fps · ${d.width}x${d.height}\n` +
    `Colour ${d.dominant_color_style} · Pacing ${d.pacing.label} (${d.pacing.cuts_per_minute} cuts/min)\n` +
    `Palette ${d.palette.map((p) => p.hex).join(" ")}\n` +
    `Cuts ${d.cuts.map((c) => `${c.time}s ${c.type}`).join(", ") || "none"}\n\nBLUEPRINT\n` +
    d.blueprint.map((c) => `\n## ${c.title}\n${c.why}\n${c.steps.map((s) => `- ${s}`).join("\n")}`).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = "studio-lens-report.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});

/* ---------- Style library + resources ---------- */

async function loadStyles() {
  const grid = $("#styleGrid");
  grid.innerHTML = `<div class="skeleton skeleton-bar" aria-hidden="true"></div>`;
  try {
    const d = await apiJson("/api/styles");
    const draw = (query) => {
      const matches = d.styles.filter((s) =>
        JSON.stringify(s).toLowerCase().includes(query));
      grid.innerHTML = matches.length
        ? matches.map((s) =>
            `<article class="tile">` +
            `<div class="swatches" aria-hidden="true">${s.swatches.map((x) => `<i style="background:${safeHex(x)}"></i>`).join("")}</div>` +
            `<h4>${esc(s.name)}</h4><p>${esc(s.vibe)} · best for ${esc(s.best_for)}</p>` +
            `<ul>${s.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></article>`).join("")
        : emptyState(`No styles match “${query}”. Try “warm”, “neon” or “vintage”.`);
    };
    draw("");
    $("#styleSearch").addEventListener("input", (event) =>
      draw(event.target.value.trim().toLowerCase()));
    $("#resources").innerHTML = d.resources.length
      ? d.resources.map((r) =>
          `<article class="tile"><small>${esc(r.group)}</small>` +
          `<h4><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.name)}</a></h4>` +
          `<p>${esc(r.note)}</p></article>`).join("")
      : emptyState("No resources listed right now.");
  } catch (error) {
    grid.innerHTML = errorState(`⚠️ Could not load the style library. ${error.message}`);
    $("#resources").innerHTML = "";
  }
}

/* ---------- History ---------- */

async function loadHistory() {
  const list = $("#historyList");
  try {
    const d = await apiJson("/api/history");
    list.innerHTML = d.items.length
      ? d.items.map((item) => {
          const s = item.summary || {};
          const pacing = (s.pacing || {}).label || "—";
          const when = item.created
            ? new Date(item.created * 1000).toLocaleDateString(undefined,
                { day: "numeric", month: "short", year: "numeric" })
            : "";
          return `<div class="history-row"><p class="history-meta">` +
            `<span aria-hidden="true">🎞️</span> <strong>${esc(item.name)}</strong> · ` +
            `${esc(s.dominant_color_style || "—")} · ${esc(pacing)} · ${esc(s.duration_seconds ?? "—")}s` +
            (when ? ` · <time datetime="${new Date(item.created * 1000).toISOString()}">${esc(when)}</time>` : "") +
            `</p><button type="button" class="ghost" data-delete-history="${esc(item.id)}" ` +
            `aria-label="Delete history entry for ${esc(item.name)}">Delete</button></div>`;
        }).join("")
      : emptyState("No analyses yet. Drop your first video above and it will live here — summary only, never the video itself.");
  } catch (error) {
    list.innerHTML = errorState(`⚠️ Could not load history. ${error.message}`);
  }
}

$("#historyList").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-delete-history]");
  if (!button) return;
  setBusy(button, true, "Deleting…");
  try {
    await apiJson(`/api/history/${button.dataset.deleteHistory}`,
      { method: "DELETE", headers: HEADERS });
    await loadHistory();
  } catch (error) {
    setBusy(button, false);
    $("#historyList").insertAdjacentHTML("afterbegin", errorState(`⚠️ ${error.message}`));
  }
});

/* ---------- Assistant ---------- */

function addMessage(who, text) {
  const chat = $("#chat");
  const div = document.createElement("div");
  div.className = `msg ${who === "You" ? "me" : "bot"}`;
  const label = document.createElement("span");
  label.className = "who";
  label.textContent = who;
  div.append(label, document.createTextNode(text));
  chat.append(div);
  return div;
}

$("#ask-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("#q");
  const question = input.value.trim();
  if (!question) {
    input.focus();
    return;
  }
  input.value = "";
  addMessage("You", question);
  const pending = addMessage("Assistant", "Thinking…");
  const button = $("#askBtn");
  setBusy(button, true, "Asking…");
  try {
    const d = await apiJson("/api/ask", {
      method: "POST", headers: JSON_HEADERS,
      body: JSON.stringify({ question, result: lastResult }),
    });
    pending.lastChild.textContent = d.answer;
  } catch (error) {
    pending.lastChild.textContent = `⚠️ ${error.message}`;
  } finally {
    setBusy(button, false);
    input.focus();
  }
});

/* ---------- Boot ---------- */

loadStyles();
loadHistory();
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/static/sw.js").catch(() => { /* offline cache is optional */ });
}
