/* Browser events are observations. Release decisions are calculated by the local server. */
"use strict";

const $ = (selector) => document.querySelector(selector);
const video = $("#video");
const descriptions = {
  baseline:
    "No faults. Every segment request must succeed and playback must reach the end.",
  transient404:
    "The first request for the target segment returns 404. Later requests succeed; hls.js handles retries or rendition fallback.",
  delay:
    "One target-segment response is delayed. A two-second target buffer makes the resulting stall and recovery observable.",
  persistent404:
    "Every rendition of the target segment returns 404. The release gate should reject incomplete playback.",
};
const names = {
  baseline: "Clean playback",
  transient404: "One-shot 404",
  delay: "Delayed segment",
  persistent404: "Persistent outage",
};
let player = null;
let session = null;
let events = [];
let samples = [];
let requests = [];
let started = 0;
let running = false;
let finishing = false;
let timer = null;
let polling = false;
let completeRecord = null;
let toastTimer = null;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function toast(message) {
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    $("#toast").hidden = true;
  }, 4500);
}

async function api(path, body) {
  const response = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `HTTP ${response.status}`);
  return value;
}

function now() {
  return Math.round((performance.now() - started) * 100) / 100;
}
function clock(value) {
  return `00:${Math.floor(value).toString().padStart(2, "0")}`;
}

function addEvent(type, detail = "") {
  if (!running || events.length >= 1000) return;
  events.push({
    type,
    t_ms: now(),
    media_time: Number(video.currentTime.toFixed(3)),
    detail: String(detail).slice(0, 1000),
  });
  renderEvents();
}

function setState(text, kind = "") {
  $("#video-state").textContent = text;
  $("#video-state").className = `video-state ${kind}`;
  $("#status").textContent = text;
}

function bufferAhead() {
  for (let index = 0; index < video.buffered.length; index += 1) {
    if (
      video.currentTime >= video.buffered.start(index) &&
      video.currentTime <= video.buffered.end(index)
    ) {
      return Math.max(0, video.buffered.end(index) - video.currentTime);
    }
  }
  return 0;
}

function sample() {
  const quality = video.getVideoPlaybackQuality();
  const decodedFrames = video.webkitDecodedFrameCount;
  const buffer = bufferAhead();
  const value = {
    t_ms: now(),
    media_time: Number(video.currentTime.toFixed(3)),
    buffer_seconds: Number(buffer.toFixed(3)),
    decoded_frames: decodedFrames,
    dropped_frames: quality.droppedVideoFrames,
    level: player ? player.currentLevel : -1,
  };
  if (samples.length < 1000) samples.push(value);
  $("#frame-count").textContent = `${decodedFrames} frames decoded`;
  $("#media-time").textContent = `${clock(video.currentTime)} / 00:24`;
  $("#play-progress").style.width =
    `${Math.min(100, (video.currentTime / 24) * 100)}%`;
  $("#buffer-progress").style.width =
    `${Math.min(100, ((video.currentTime + buffer) / 24) * 100)}%`;
  $("#buffer").textContent = `${buffer.toFixed(2)}s`;
}

function renderEvents() {
  const container = $("#events");
  const nodes = events
    .slice()
    .reverse()
    .map((event) => {
      const row = node("div", `event-row ${event.type}`);
      let detail = event.detail || `media ${event.media_time.toFixed(2)}s`;
      if (event.type === "segment_loaded") {
        const fragment = JSON.parse(event.detail);
        detail = `#${fragment.segment} · level ${fragment.level} · ${fragment.bytes} bytes · ${fragment.load_ms}ms`;
      }
      row.append(
        node("time", "", `${Math.round(event.t_ms)}`),
        node(
          "strong",
          "",
          event.type === "segment_loaded" ? "segment" : event.type,
        ),
        node("span", "", detail),
      );
      return row;
    });
  container.replaceChildren(...nodes);
}

function renderRequests() {
  if (!requests.length) return;
  const maximum = Math.max(
    1000,
    ...requests.map((request) => request.end_ms || request.start_ms + 100),
  );
  const rows = requests.map((request) => {
    const row = node("div", `request-row ${request.fault ? "fault-row" : ""}`);
    const label = node(
      "span",
      "request-name",
      `${request.request_id.toString().padStart(2, "0")} ${request.uri}`,
    );
    label.title = `${request.uri} · attempt ${request.attempt} · ${request.bytes} bytes`;
    const chart = node("div", "request-chart");
    const kind =
      request.status === 404
        ? "failed"
        : request.fault === "delay"
          ? "delayed"
          : request.status === null
            ? "pending"
            : "";
    const bar = node("div", `request-bar ${kind}`);
    bar.style.left = `${(request.start_ms / maximum) * 98}%`;
    bar.style.width = `${Math.max(0.3, (((request.end_ms || maximum) - request.start_ms) / maximum) * 98)}%`;
    chart.append(bar);
    row.append(
      label,
      chart,
      node("span", "request-status", request.status ?? "…"),
      node(
        "span",
        "request-duration",
        request.duration_ms === null
          ? "…"
          : `${Math.round(request.duration_ms)}ms`,
      ),
    );
    return row;
  });
  $("#waterfall").replaceChildren(...rows);
  $("#request-summary").textContent =
    `${requests.length} requests · ${requests.filter((request) => request.status === 404).length} errors · ${(maximum / 1000).toFixed(2)}s observed`;
}

async function poll() {
  if (!session || polling) return;
  polling = true;
  try {
    const record = await api(`/api/sessions/${session.id}`);
    requests = record.requests;
    renderRequests();
  } catch (error) {
    toast(error.message);
  } finally {
    polling = false;
  }
}

function renderReport(report) {
  $("#verdict").textContent =
    report.verdict === "pass" ? "Pass" : "Release blocked";
  $("#verdict").className = `verdict ${report.verdict}`;
  $("#recovery").textContent =
    `${report.metrics.recovery_classification}. ${report.metrics.stall_total_ms.toFixed(0)}ms total observed stall.`;
  $("#startup").textContent =
    report.metrics.startup_ms === null
      ? "—"
      : `${Math.round(report.metrics.startup_ms)}ms`;
  const rows = report.gates.map((gate) => {
    const row = node("div", "gate-row");
    row.title = `Observed: ${JSON.stringify(gate.observed)}\nExpected: ${JSON.stringify(gate.expected)}`;
    row.append(
      node("span", gate.passed ? "passed" : "failed", gate.passed ? "✓" : "×"),
      node("span", "", gate.label),
      node("span", "gate-value", gate.passed ? "PASS" : "FAIL"),
    );
    return row;
  });
  $("#gates").replaceChildren(...rows);
  $("#export").disabled = false;
}

function lockControls(locked) {
  for (const id of ["run", "scenario", "rendition", "segment", "delay"])
    $(`#${id}`).disabled = locked;
  $("#stop").disabled = !locked;
  $("#pause").disabled = !locked;
}

async function finish(reason) {
  if (!running || finishing) return;
  finishing = true;
  addEvent("finish", reason);
  sample();
  clearInterval(timer);
  if (player) player.stopLoad();
  video.pause();
  // An injected delayed response may still be completing on the server after abort.
  for (let attempt = 0; attempt < 30; attempt += 1) {
    await poll();
    if (requests.every((request) => request.status !== null)) break;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  try {
    const report = await api(`/api/sessions/${session.id}/finish`, {
      events,
      samples,
      environment: {
        user_agent: navigator.userAgent,
        hls_version: Hls.version,
        playback_rate: video.playbackRate,
      },
    });
    completeRecord = await api(`/api/sessions/${session.id}`);
    renderReport(report);
    setState(
      report.verdict === "pass" ? "Run passed" : "Release blocked",
      report.verdict === "pass" ? "" : "failed",
    );
    $("#connection").lastChild.textContent = " Finished";
  } catch (error) {
    toast(error.message);
    setState("Evidence error", "failed");
  } finally {
    running = false;
    finishing = false;
    lockControls(false);
  }
}

async function start() {
  if (!Hls.isSupported() || typeof video.webkitDecodedFrameCount !== "number") {
    toast(
      "Use a Chromium browser with MediaSource and decoded-frame counters for this qualification profile.",
    );
    return;
  }
  if (running) return;
  if (player) {
    player.destroy();
    player = null;
  }
  video.removeAttribute("src");
  video.load();
  video.playbackRate = 1;
  events = [];
  samples = [];
  requests = [];
  completeRecord = null;
  $("#export").disabled = true;
  $("#verdict").textContent = "Running";
  $("#verdict").className = "verdict neutral";
  $("#gates").replaceChildren(
    node("p", "empty", "Collecting playback evidence…"),
  );
  $("#events").replaceChildren();
  $("#waterfall").replaceChildren();
  $("#recovery").textContent =
    "The origin and player clocks are measured separately.";
  $("#startup").textContent = "—";
  const scenario = $("#scenario").value;
  try {
    session = await api("/api/sessions", {
      scenario,
      segment: Number($("#segment").value),
      delay_ms: scenario === "delay" ? Number($("#delay").value) : 0,
    });
    running = true;
    finishing = false;
    started = performance.now();
    lockControls(true);
    $("#connection").lastChild.textContent = " Recording";
    setState("Loading manifest");
    addEvent("attach", `${scenario}; target segment ${session.plan.segment}`);
    const level = Number($("#rendition").value);
    player = new Hls({
      startLevel: level < 0 ? 0 : level,
      maxBufferLength: 2,
      maxMaxBufferLength: 4,
      maxBufferSize: 0,
      maxBufferHole: 0.1,
      enableWorker: true,
      fragLoadPolicy: {
        default: {
          maxTimeToFirstByteMs: 9000,
          maxLoadTimeMs: 12000,
          timeoutRetry: {
            maxNumRetry: 1,
            retryDelayMs: 250,
            maxRetryDelayMs: 500,
          },
          errorRetry: {
            maxNumRetry: 2,
            retryDelayMs: 250,
            maxRetryDelayMs: 500,
          },
        },
      },
    });
    player.on(Hls.Events.MANIFEST_PARSED, () => {
      if (level >= 0) player.currentLevel = level;
      addEvent("manifest", `${player.levels.length} renditions`);
      video.play().catch((error) => {
        addEvent("fatal", error.message);
        finish("play rejected");
      });
    });
    player.on(Hls.Events.LEVEL_SWITCHED, (_event, data) => {
      const current = player.levels[data.level];
      $("#quality").textContent = `${current.height}p`;
      addEvent(
        "level",
        `${current.width}×${current.height}; index ${data.level}`,
      );
    });
    player.on(Hls.Events.FRAG_LOADED, (_event, data) => {
      addEvent(
        "segment_loaded",
        JSON.stringify({
          segment: data.frag.sn,
          level: data.frag.level,
          // Workers may detach the payload buffer before later event listeners run.
          bytes: data.frag.stats.loaded,
          load_ms:
            Math.round(
              (data.frag.stats.loading.end - data.frag.stats.loading.start) *
                100,
            ) / 100,
        }),
      );
    });
    player.on(Hls.Events.ERROR, (_event, data) => {
      addEvent(
        "error",
        `${data.details}; HTTP ${data.response?.code || "—"}; fatal=${data.fatal}`,
      );
      if (data.fatal) {
        addEvent("fatal", data.details);
        finish("fatal player error");
      }
    });
    player.attachMedia(video);
    player.loadSource(session.manifest);
    timer = setInterval(() => {
      sample();
      poll();
      if (now() > 45000) {
        addEvent("deadline", "45-second qualification limit");
        finish("deadline");
      }
    }, 250);
  } catch (error) {
    toast(error.message);
    lockControls(false);
  }
}

for (const type of [
  "playing",
  "waiting",
  "stalled",
  "ended",
  "seeking",
  "seeked",
  "pause",
]) {
  video.addEventListener(type, () => {
    addEvent(type);
    if (!running || finishing) return;
    if (type === "playing") {
      setState("Playing");
      const first = events.find((event) => event.type === "playing");
      $("#startup").textContent = `${Math.round(first.t_ms)}ms`;
    }
    if (type === "waiting") setState("Waiting for segment", "waiting");
    if (type === "ended") finish("ended");
  });
}

$("#run").addEventListener("click", start);
$("#stop").addEventListener("click", () => finish("operator stopped"));
$("#pause").addEventListener("click", () => {
  if (video.paused) video.play();
  else video.pause();
});
$("#audio").addEventListener("click", () => {
  video.muted = !video.muted;
  $("#audio").setAttribute(
    "aria-label",
    video.muted ? "Enable audio" : "Mute audio",
  );
  toast(video.muted ? "Audio muted" : "Audio enabled");
});
$("#scenario").addEventListener("change", () => {
  $("#scenario-description").textContent = descriptions[$("#scenario").value];
  $("#delay-control").hidden = $("#scenario").value !== "delay";
});
$("#export").addEventListener("click", () => {
  if (!completeRecord) return;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(completeRecord, null, 2)], {
      type: "application/json",
    }),
  );
  const link = node("a");
  link.href = url;
  link.download = `playback-${completeRecord.plan.scenario}-${completeRecord.id || "recorded"}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

async function loadPackage() {
  const report = await api("/api/package");
  $("#package-verdict").textContent =
    `${report.check_count} checks / ${report.failed_count} failures`;
  $("#package-verdict").className = `verdict ${report.verdict}`;
  $("#renditions").replaceChildren(
    ...report.renditions.map((rendition) => {
      const row = node("div", "package-row");
      row.setAttribute("role", "row");
      row.append(
        node("span", "", `${rendition.name} / ${rendition.resolution}`),
        node("span", "", rendition.segments.length),
        node("span", "", `${rendition.duration.toFixed(2)}s`),
        node(
          "span",
          "",
          `${(rendition.peak_bits_per_second / 1000).toFixed(0)} kbps`,
        ),
        node("span", "aligned", "✓ aligned"),
      );
      return row;
    }),
  );
}

async function loadExamples() {
  const examples = await api("/api/examples");
  if (!examples.length) return;
  $("#examples").replaceChildren(
    ...examples.map((record) => {
      const button = node(
        "button",
        `example ${record.report.verdict === "fail" ? "failed" : ""}`,
      );
      button.append(
        node("strong", "", names[record.plan.scenario]),
        node(
          "span",
          "",
          `${record.report.verdict.toUpperCase()} · ${record.requests.length} requests`,
        ),
      );
      button.addEventListener("click", () => {
        if (running) {
          toast("Finish the active run before opening recorded evidence.");
          return;
        }
        completeRecord = record;
        events = record.report.observations.events;
        requests = record.requests;
        renderEvents();
        renderRequests();
        renderReport(record.report);
        setState("Recorded evidence / video not replayed");
        $("#connection").lastChild.textContent = " Recorded run";
        toast(
          `Loaded recorded evidence: ${names[record.plan.scenario]}. The video is not replayed.`,
        );
        $("#trace-title").scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      });
      return button;
    }),
  );
}

$("#hls-version").textContent = Hls.version;
Promise.all([loadPackage(), loadExamples()]).catch((error) =>
  toast(error.message),
);
