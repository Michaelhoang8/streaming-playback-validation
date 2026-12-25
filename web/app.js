/* Browser events are observations. Release decisions are calculated by the local server. */
"use strict";

const $ = (selector) => document.querySelector(selector);
const video = $("#video");
const descriptions = {
  baseline:
    "Every piece should arrive first time and the film should reach the end.",
  transient404:
    "The first time the player asks for this piece, it's told there's no such thing. It has to ask again, or take a blurrier one.",
  delay:
    "The piece is held up at the server. The player only keeps about two seconds in hand, so you can watch it run out and pick up again.",
  persistent404:
    "The piece is missing in all three sizes, however often the player asks. The film can't finish, and the checks have to say so.",
};
const names = {
  baseline: "Nothing went wrong",
  transient404: "One piece missing once",
  delay: "One piece late",
  persistent404: "One piece gone for good",
};
const recoveries = {
  "visible stall recovered": "The film stopped, then carried on.",
  "request retry; no post-start stall observed":
    "The player asked again and nobody watching would have noticed.",
  "unrecovered playback": "The film never reached the end.",
  "no retry or post-start stall observed": "It played straight through.",
};
const said = {
  attach: "Started",
  manifest: "Got the list",
  level: "Picture size",
  segment_loaded: "Got a piece",
  playing: "Playing",
  waiting: "Waiting",
  stalled: "No data",
  ended: "The end",
  seeking: "Skipping",
  seeked: "Skipped",
  pause: "Paused",
  error: "Problem",
  fatal: "Gave up",
  deadline: "Out of time",
  finish: "Finished",
};
const heights = ["240p", "480p", "720p"];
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
const seconds = (ms) => `${(ms / 1000).toFixed(2)} s`;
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
  $("#frame-count").textContent = decodedFrames;
  $("#media-time").textContent = `${clock(video.currentTime)} / 00:24`;
  $("#play-progress").style.width =
    `${Math.min(100, (video.currentTime / 24) * 100)}%`;
  $("#buffer-progress").style.width =
    `${Math.min(100, ((video.currentTime + buffer) / 24) * 100)}%`;
  $("#buffer").textContent = `${buffer.toFixed(1)} s`;
}

const pieceName = (index) => `${index * 2} to ${index * 2 + 2} s`;

function requestName(uri) {
  const piece = /^(\d+p)\/segment_(\d+)\.ts$/.exec(uri);
  if (piece) return `${piece[1]}, ${pieceName(Number(piece[2]))}`;
  const list = /^(\d+p)\//.exec(uri);
  return list ? `${list[1]}, list of pieces` : "List of sizes";
}

function renderEvents() {
  const container = $("#events");
  const nodes = events
    .slice()
    .reverse()
    .map((event) => {
      const row = node("div", `event-row ${event.type}`);
      let detail = event.detail || `${event.media_time.toFixed(1)} s in`;
      if (event.type === "segment_loaded") {
        const fragment = JSON.parse(event.detail);
        detail = `${heights[fragment.level]}, ${pieceName(fragment.segment)}, ${Math.round(fragment.bytes / 1000)} kB`;
      }
      row.append(
        node("time", "", seconds(event.t_ms)),
        node("strong", "", said[event.type] ?? event.type),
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
      requestName(request.uri),
    );
    label.title = `${request.uri}, try ${request.attempt}, ${request.bytes} bytes`;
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
      node(
        "span",
        "request-status",
        request.status === null
          ? "Waiting"
          : request.status === 404
            ? "Missing"
            : request.duration_ms < 10
              ? "At once"
              : seconds(request.duration_ms),
      ),
    );
    return row;
  });
  $("#waterfall").replaceChildren(...rows);
  $("#request-summary").textContent =
    `${requests.length} requests in ${(maximum / 1000).toFixed(1)} seconds, ${requests.filter((request) => request.status === 404).length || "none"} of them for something missing.`;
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
    report.verdict === "pass" ? "Yes" : "No";
  $("#verdict").className = `verdict ${report.verdict}`;
  $("#recovery").textContent =
    recoveries[report.metrics.recovery_classification] +
    (report.metrics.stall_total_ms
      ? ` It was stopped for ${seconds(report.metrics.stall_total_ms)}.`
      : "");
  $("#startup").textContent =
    report.metrics.startup_ms === null
      ? "Never did"
      : seconds(report.metrics.startup_ms);
  const rows = report.gates.map((gate) => {
    const row = node("div", "gate-row");
    const mark = node("i", gate.passed ? "" : "failed", gate.passed ? "✓" : "×");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", gate.passed ? "Yes" : "No");
    row.title = `Saw: ${JSON.stringify(gate.observed)}\nWanted: ${JSON.stringify(gate.expected)}`;
    row.append(
      mark,
      node("span", "", gate.label),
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
      report.verdict === "pass" ? "Finished" : "Never finished",
      report.verdict === "pass" ? "" : "failed",
    );
  } catch (error) {
    toast(error.message);
    setState("Couldn't save it", "failed");
  } finally {
    running = false;
    finishing = false;
    lockControls(false);
  }
}

async function start() {
  if (!Hls.isSupported() || typeof video.webkitDecodedFrameCount !== "number") {
    toast(
      "This needs Chrome or Edge, because it counts every picture the browser shows.",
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
  $("#verdict").textContent = "Playing";
  $("#verdict").className = "verdict neutral";
  $("#gates").replaceChildren(
    node("p", "", "Each check fills in when the film stops."),
  );
  $("#events").replaceChildren();
  $("#waterfall").replaceChildren();
  $("#recovery").textContent = "";
  $("#startup").textContent = "";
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
    setState("Fetching the list");
    addEvent("attach", names[scenario]);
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
      addEvent("manifest", `${player.levels.length} picture sizes`);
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
        `${current.width} by ${current.height}`,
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
      $("#startup").textContent = seconds(first.t_ms);
    }
    if (type === "waiting") setState("Ran out, waiting", "waiting");
    if (type === "ended") finish("ended");
  });
}

$("#run").addEventListener("click", start);
$("#stop").addEventListener("click", () => finish("stopped by hand"));
$("#pause").addEventListener("click", () => {
  if (video.paused) video.play();
  else video.pause();
});
$("#audio").addEventListener("click", () => {
  video.muted = !video.muted;
  $("#audio").setAttribute(
    "aria-label",
    video.muted ? "Turn the sound on" : "Turn the sound off",
  );
  toast(video.muted ? "Sound off" : "Sound on");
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
    `${report.check_count} checks, ${report.failed_count || "none"} failed`;
  $("#package-verdict").className = `verdict ${report.verdict}`;
  $("#renditions").replaceChildren(
    ...report.renditions.map((rendition) => {
      const row = node("div", "package-row");
      row.setAttribute("role", "row");
      row.append(
        node("span", "", `${rendition.name}, ${rendition.resolution}`),
        node("span", "", rendition.segments.length),
        node("span", "", `${rendition.duration.toFixed(0)} seconds`),
        node(
          "span",
          "",
          `${(rendition.peak_bits_per_second / 1e6).toFixed(1)} megabits a second`,
        ),
        node("span", "", "Yes"),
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
          `${record.report.verdict === "fail" ? "Not good enough" : "Good enough"}, ${record.requests.length} requests`,
        ),
      );
      button.addEventListener("click", () => {
        if (running) {
          toast("Let this one finish, or stop it, first.");
          return;
        }
        completeRecord = record;
        events = record.report.observations.events;
        requests = record.requests;
        renderEvents();
        renderRequests();
        renderReport(record.report);
        setState("From before, not playing now");
        toast(
          `${names[record.plan.scenario]}: these are the notes from that play. The film isn't playing.`,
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
