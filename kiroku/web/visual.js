const $ = (id) => document.getElementById(id);
let file,
  id,
  manifest,
  busy = false,
  inspecting = false,
  timer,
  uploadController,
  selectedIndex = 0,
  exportJob;
const terminal = ["ready", "partial", "failed", "cancelled"];
const presets = {
  presentation: [2, 0.18, 0.5, 60],
  screen: [4, 0.15, 0.5, 30],
  motion: [5, 0.25, 0.4, 10],
};
const time = (us) => {
  if (us === null) return "unknown end";
  const s = Math.max(0, (us || 0) / 1e6);
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
};
async function api(path, options = {}) {
  const response = await fetch("/api/visual" + path, options);
  if (!response.ok) {
    const body = await response.json();
    const error = Error(
      typeof body.detail === "string"
        ? body.detail
        : "The request failed. Check the selected settings.",
    );
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}
function message(text) {
  $("visual-status").textContent = text;
}
function controls() {
  $("visual-start").disabled = !file || busy || inspecting;
  $("visual-file").disabled = busy || inspecting;
  $("visual-cancel").hidden = !busy;
}
function showVisual(show) {
  document.querySelector(".workspace-content").hidden = show;
  $("visual-workspace").hidden = !show;
  $("visual-tool").classList.toggle("active", show);
  $("new").classList.toggle("active", !show);
  $("visual-tool").setAttribute("aria-pressed", String(show));
  $("new").setAttribute("aria-pressed", String(!show));
  if (show) library();
}
window.addEventListener("kiroku:audio-document", () => {
  location.hash = "audio";
  showVisual(false);
});
$("visual-tool").onclick = () => {
  location.hash = "visual";
  showVisual(true);
};
$("new").addEventListener("click", () => {
  location.hash = "audio";
  showVisual(false);
});
$("visual-preset").onchange = () => {
  const [fps, threshold, stability, periodic] =
    presets[$("visual-preset").value];
  for (const [name, value] of Object.entries({
    fps,
    threshold,
    stability,
    periodic,
  }))
    $("visual-" + name).value = value;
};
async function select(selected) {
  if (!selected || busy || inspecting) return;
  file = selected;
  inspecting = true;
  controls();
  $("visual-filename").textContent = file.name;
  message("Validating video streams…");
  const data = new FormData();
  data.append("file", file);
  try {
    const meta = await api("/probe", { method: "POST", body: data });
    $("visual-metadata").textContent =
      `${meta.width} × ${meta.height} · ${meta.duration_us ? time(meta.duration_us) : "Unknown duration"} · ${meta.audio_tracks.length} audio track(s)`;
    $("visual-track").replaceChildren();
    meta.audio_tracks.forEach((track, index) => {
      const option = document.createElement("option");
      option.value = index;
      option.textContent = `Track ${index + 1} · ${track.language}`;
      $("visual-track").append(option);
    });
    if (!meta.audio_tracks.length) {
      const option = document.createElement("option");
      option.value = 0;
      option.textContent = "No audio · visual only";
      $("visual-track").append(option);
    }
    message("Ready. Visual results are saved locally until you delete them.");
  } catch (error) {
    file = null;
    message(error.message);
  } finally {
    inspecting = false;
    controls();
  }
}
$("visual-file").onchange = (event) => select(event.target.files[0]);
$("visual-drop").ondragover = (event) => event.preventDefault();
$("visual-drop").ondrop = (event) => {
  event.preventDefault();
  select(event.dataTransfer.files[0]);
};
$("visual-start").onclick = async () => {
  if (!file || busy) return;
  const settings = {
    preset: $("visual-preset").value,
    audio_track: Number($("visual-track").value),
    include_audio: $("visual-audio").checked,
    sequential: $("visual-sequential").checked,
  };
  for (const name of [
    "fps",
    "threshold",
    "minimum",
    "stability",
    "periodic",
    "quality",
  ]) {
    const input = $("visual-" + name);
    if (!input.reportValidity()) return;
    settings[name] = Number(input.value);
  }
  busy = true;
  id = null;
  uploadController = new AbortController();
  controls();
  manifest = null;
  exportControls(false);
  $("visual-player").pause();
  $("visual-player").hidden = true;
  $("visual-results").replaceChildren();
  $("visual-warning").textContent = "";
  $("visual-progress").replaceChildren();
  message("Uploading video…");
  const data = new FormData();
  data.append("file", file);
  data.append("settings", JSON.stringify(settings));
  data.append("language", $("visual-language").value);
  data.append("hint", $("visual-hint").value);
  try {
    const result = await api("/jobs", {
      method: "POST",
      body: data,
      signal: uploadController.signal,
    });
    uploadController = null;
    id = result.id;
    location.hash = "visual/" + id;
    try {
      localStorage.setItem("kiroku-visual-job", id);
    } catch {}
    poll();
  } catch (error) {
    message(error.name === "AbortError" ? "Upload cancelled." : error.message);
    uploadController = null;
    busy = false;
    controls();
  }
};
$("visual-cancel").onclick = async () => {
  if (!id) {
    uploadController?.abort();
    return;
  }
  try {
    await api(`/jobs/${id}/cancel`, { method: "POST" });
    message(
      "Cancelling… An in-flight inference window may finish before cleanup.",
    );
  } catch (error) {
    message(error.message);
  }
};
function exportControls(enabled) {
  for (const kind of ["download", "delete"])
    $("visual-" + kind).disabled = !enabled;
}
async function poll() {
  clearTimeout(timer);
  try {
    const job = await api("/jobs/" + id);
    busy = !terminal.includes(job.status);
    controls();
    message(
      {
        ready: "Ready · saved on this computer.",
        partial: "Partial result — review the worker warnings below.",
        cancelled: "Cancelled. Temporary media and frames have been removed.",
        cancelling: "Cancelling… Waiting for workers to release resources.",
      }[job.status] ||
        job.error ||
        `${job.status[0].toUpperCase() + job.status.slice(1)}…`,
    );
    $("visual-progress").replaceChildren();
    for (const [name, stage] of Object.entries(busy ? job.stages || {} : {})) {
      const row = document.createElement("div");
      row.className = "visual-stage";
      const label = document.createElement("span");
      label.textContent = `${name}: ${stage.status}${stage.total_us ? " · " + time(stage.processed_us) + " / " + time(stage.total_us) : ""}${stage.retained_frames !== undefined ? " · " + stage.retained_frames + " frames" : ""}`;
      const bar = document.createElement("progress");
      bar.max = 1;
      bar.setAttribute("aria-label", name + " progress");
      if (stage.fraction !== null) bar.value = stage.fraction;
      row.append(label, bar);
      if (stage.error) {
        const p = document.createElement("p");
        p.textContent = stage.error;
        row.append(p);
      }
      $("visual-progress").append(row);
    }
    if (job.manifest) {
      manifest = job.manifest;
      render();
      exportControls(true);
      library();
    } else if (job.audio_preview) {
      $("visual-results").textContent =
        "Live transcript: " + job.audio_preview.slice(-1200);
    }
    if (busy) timer = setTimeout(poll, 800);
  } catch (error) {
    if (error.status === 404) {
      busy = false;
      controls();
      exportControls(false);
      message(error.message);
      return;
    }
    message(error.message + " Reconnecting…");
    timer = setTimeout(poll, 3000);
  }
}
function openDetail(segment) {
  const content = $("frame-detail-content");
  content.replaceChildren();
  $("frame-detail-title").textContent = segment
    ? `${time(segment.start_us)} – ${time(segment.end_us)}`
    : "Speech outside visual coverage";
  if (segment) {
    const image = document.createElement("img");
    image.src = `/api/visual/jobs/${id}/assets/${segment.image_asset_id}`;
    image.alt = `Original frame at ${time(segment.representative_frame_us)}`;
    const note = document.createElement("small");
    note.textContent = `${segment.reason} · original representative frame at ${time(segment.representative_frame_us)}`;
    const text = document.createElement("p");
    text.textContent = segment.text || "No speech in this interval.";
    content.append(image, note, text);
  } else {
    for (const speech of manifest.unmatched_speech) {
      const text = document.createElement("p");
      text.textContent = `${time(speech.start_us)} · ${speech.text}`;
      content.append(text);
    }
  }
  $("frame-detail").showModal();
}
async function playSegment(segment) {
  const player = $("visual-player");
  const asset = manifest.assets.find((a) => a.mime_type.startsWith("audio/"));
  if (!asset) return;
  try {
    if (player.readyState < 1)
      await new Promise((resolve, reject) => {
        player.addEventListener("loadedmetadata", resolve, { once: true });
        player.addEventListener(
          "error",
          () =>
            reject(
              Error(
                "Audio could not load. Download the HTML or process the file again.",
              ),
            ),
          { once: true },
        );
        player.load();
      });
    player.currentTime = Math.max(
      0,
      (segment.start_us - (asset.start_us || 0)) / 1e6,
    );
    await player.play();
  } catch (error) {
    message(error.message);
  }
}
function fitOverview() {
  const root = $("visual-results");
  const board = root.querySelector(".frame-board");
  if (!board) return;
  const style = getComputedStyle(root);
  const children = [...root.children];
  const other = children
    .filter((child) => child !== board)
    .reduce((sum, child) => sum + child.getBoundingClientRect().height, 0);
  const gaps = parseFloat(style.rowGap) * (children.length - 1);
  const available =
    root.clientHeight -
    parseFloat(style.paddingTop) -
    parseFloat(style.paddingBottom) -
    other -
    gaps;
  board.style.width =
    Math.max(
      1,
      Math.min(
        root.clientWidth -
          parseFloat(style.paddingLeft) -
          parseFloat(style.paddingRight),
        440,
        (available * 16) / 9,
      ),
    ) + "px";
}
new ResizeObserver(fitOverview).observe($("visual-results"));
document.fonts.ready.then(fitOverview);
function selectSegment(index) {
  selectedIndex = index;
  const segment = manifest.visual_segments[index];
  if (!segment) return;
  for (const [i, button] of [
    ...document.querySelectorAll(".frame-tile"),
  ].entries()) {
    button.setAttribute("aria-pressed", String(i === index));
    button.tabIndex = i === index ? 0 : -1;
  }
  $("selected-time").textContent =
    `${time(segment.start_us)} – ${time(segment.end_us)}`;
  $("selected-announcement").textContent =
    `Frame ${index + 1}, ${time(segment.start_us)} to ${time(segment.end_us)}. ${(segment.text || "No speech in this interval.").slice(0, 200)}`;
  $("selected-text").textContent =
    segment.text || "No speech in this interval.";
  $("selected-open").onclick = () => openDetail(segment);
  $("selected-play").onclick = () => playSegment(segment);
  requestAnimationFrame(fitOverview);
}
function render() {
  if (!manifest) return;
  const query = $("visual-search").value.toLocaleLowerCase();
  const root = $("visual-results");
  root.replaceChildren();
  $("visual-result-title").textContent = manifest.source.filename;
  const segments = manifest.visual_segments;
  $("visual-frame-count").textContent =
    `${segments.length} frame${segments.length === 1 ? "" : "s"}`;
  $("visual-warning").textContent = manifest.processing.warnings.join(" ");
  $("visual-warning").hidden = !manifest.processing.warnings.length;
  const audio = manifest.assets.find((a) => a.mime_type.startsWith("audio/"));
  $("visual-export-audio").disabled = !audio;
  if (exportJob !== id) {
    $("visual-export-audio").checked = Boolean(audio);
    exportJob = id;
  }
  if (!audio) $("visual-export-audio").checked = false;
  const player = $("visual-player");
  if (audio && player.dataset.job !== id) {
    player.pause();
    player.src = `/api/visual/jobs/${id}/assets/${audio.id}`;
    player.dataset.job = id;
  }
  player.hidden = !audio;
  exportEstimate();
  const matches = segments
    .map((segment, index) =>
      segment.text.toLocaleLowerCase().includes(query) ? index : -1,
    )
    .filter((index) => index >= 0);
  const caption = document.createElement("div");
  caption.className = "overview-caption";
  const hint = document.createElement("span");
  hint.textContent = "All frames in view · select to inspect";
  const count = document.createElement("span");
  count.id = "visual-match-count";
  count.setAttribute("role", "status");
  count.textContent = query
    ? `${matches.length} match${matches.length === 1 ? "" : "es"}`
    : "Overview preview";
  caption.append(hint, count);
  root.append(caption);
  if (segments.length) {
    const board = document.createElement("div");
    board.className = "frame-board";
    const image = document.createElement("img");
    image.alt = "Contact sheet containing every retained original frame";
    image.src = `/api/visual/jobs/${id}/overview`;
    board.append(image);
    const tiles = document.createElement("div");
    tiles.className = "frame-tiles" + (segments.length > 24 ? " dense" : "");
    tiles.setAttribute("role", "group");
    tiles.setAttribute("aria-label", "Visual timeline overview");
    const columns = Math.ceil(Math.sqrt(segments.length));
    tiles.style.gridTemplateColumns = `repeat(${columns}, minmax(0,1fr))`;
    tiles.style.gridTemplateRows = `repeat(${Math.ceil(segments.length / columns)}, minmax(0,1fr))`;
    segments.forEach((segment, index) => {
      const tile = document.createElement("button");
      tile.className = "frame-tile";
      tile.classList.toggle("nonmatch", query && !matches.includes(index));
      tile.setAttribute(
        "aria-label",
        `Frame ${index + 1}, ${time(segment.start_us)} to ${time(segment.end_us)}`,
      );
      tile.title = `${time(segment.start_us)} · ${segment.text || "No speech"}`;
      tile.onclick = () => selectSegment(index);
      tile.onkeydown = (event) => {
        const delta = {
          ArrowRight: 1,
          ArrowLeft: -1,
          ArrowDown: columns,
          ArrowUp: -columns,
        }[event.key];
        if (!delta) return;
        event.preventDefault();
        const next = Math.max(0, Math.min(segments.length - 1, index + delta));
        selectSegment(next);
        tiles.children[next].focus();
      };
      const label = document.createElement("span");
      label.textContent = time(segment.start_us);
      tile.append(label);
      tiles.append(tile);
    });
    board.append(tiles);
    root.append(board);
    const selected = document.createElement("section");
    selected.className = "selected-segment";
    selected.setAttribute("aria-label", "Selected frame transcript");
    const heading = document.createElement("h3");
    heading.id = "selected-time";
    const text = document.createElement("p");
    text.id = "selected-text";
    const announcement = document.createElement("p");
    announcement.id = "selected-announcement";
    announcement.className = "sr-only";
    announcement.setAttribute("role", "status");
    announcement.setAttribute("aria-live", "polite");
    announcement.setAttribute("aria-atomic", "true");
    const actions = document.createElement("div");
    actions.className = "selected-actions";
    const open = document.createElement("button");
    open.id = "selected-open";
    open.className = "text-button";
    open.textContent = "Open full frame & transcript";
    const play = document.createElement("button");
    play.id = "selected-play";
    play.className = "text-button";
    play.textContent = "Play from here";
    play.hidden = !audio;
    actions.append(open, play);
    selected.append(heading, text, actions, announcement);
    root.append(selected);
    selectSegment(
      query && matches.length
        ? matches[0]
        : Math.min(selectedIndex, segments.length - 1),
    );
    if (query && !matches.length)
      $("selected-text").textContent = "No matching spoken words.";
  } else {
    const text = document.createElement("p");
    text.textContent = "No visual frames are available in this partial result.";
    root.append(text);
  }
  if (manifest.unmatched_speech.length) {
    const button = document.createElement("button");
    button.className = "text-button";
    button.textContent = `Speech outside visual coverage (${manifest.unmatched_speech.length})`;
    button.onclick = () => openDetail(null);
    root.append(button);
  }
  fitOverview();
}
$("visual-search").oninput = render;
$("visual-download").onclick = async () => {
  if (!manifest) return;
  const kind = $("visual-export-kind").value;
  const button = $("visual-download");
  button.disabled = true;
  button.textContent = "Preparing…";
  try {
    const prepared = await api(
      `/jobs/${id}/export/${kind}?audio=${$("visual-export-audio").checked}`,
      { method: "POST" },
    );
    const link = document.createElement("a");
    link.href = prepared.url;
    link.download = "";
    link.click();
  } catch (error) {
    message(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Download";
  }
};
$("visual-delete").onclick = async () => {
  if (
    !confirm(
      "Delete this visual transcript, its retained frames and audio, and all its exports?",
    )
  )
    return;
  try {
    await api("/jobs/" + id, { method: "DELETE" });
    manifest = null;
    const player = $("visual-player");
    player.pause();
    player.removeAttribute("src");
    player.load();
    player.hidden = true;
    $("visual-frame-count").textContent = "";
    $("visual-result-title").textContent = "Your visual overview";
    $("visual-warning").hidden = true;
    $("visual-export-size").textContent =
      "A compact preview. A complete export.";
    message("Visual transcript deleted.");
    location.hash = "visual";
    $("visual-results").textContent = "Visual transcript deleted.";
    exportControls(false);
    try {
      localStorage.removeItem("kiroku-visual-job");
    } catch {}
    library();
  } catch (error) {
    message(error.message);
  }
};
async function library() {
  try {
    const entries = await api("/library");
    $("visual-library").replaceChildren();
    for (const entry of entries) {
      const button = document.createElement("button");
      button.className = "text-button";
      button.textContent = entry.filename;
      button.disabled = busy;
      button.onclick = () => {
        id = entry.id;
        location.hash = "visual/" + id;
        poll();
      };
      $("visual-library").append(button);
    }
  } catch (error) {
    message(error.message);
  }
}
const deepId = location.hash.match(/^#visual\/([a-f0-9-]{36})$/)?.[1];
try {
  id = deepId || localStorage.getItem("kiroku-visual-job");
} catch {
  id = deepId;
}
if (id) poll();
if (location.hash.startsWith("#visual")) showVisual(true);

function exportEstimate() {
  if (!manifest) return;
  const bytes = manifest.assets
    .filter(
      (a) =>
        $("visual-export-audio").checked || !a.mime_type.startsWith("audio/"),
    )
    .reduce(
      (sum, a) =>
        sum +
        (a.mime_type.startsWith("audio/") && a.mime_type !== "audio/wav"
          ? Math.max(
              a.size_bytes,
              (Math.max(
                0,
                (manifest.source.duration_us || 0) - (a.start_us || 0),
              ) /
                1e6) *
                32000 +
                44,
            )
          : a.size_bytes),
      0,
    );
  $("visual-export-size").textContent =
    `Assets: ${(bytes / 1048576).toFixed(1)} MB · HTML: approximately ${((bytes * 4) / 3 / 1048576).toFixed(1)} MB. Audio is embedded when included.${manifest.assets.some((a) => a.mime_type.startsWith("audio/")) ? "" : " Audio was not retained."}`;
}
$("visual-export-audio").onchange = exportEstimate;
