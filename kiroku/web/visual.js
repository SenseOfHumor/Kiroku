const $ = (id) => document.getElementById(id);
let file,
  id,
  manifest,
  busy = false,
  inspecting = false,
  timer,
  uploadController;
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
  for (const kind of ["html", "markdown", "json", "delete"])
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
        ready: "Visual transcript ready. Saved on this computer.",
        partial: "Partial result — review the worker warnings below.",
        cancelled: "Cancelled. Temporary media and frames have been removed.",
        cancelling: "Cancelling… Waiting for workers to release resources.",
      }[job.status] ||
        job.error ||
        `${job.status[0].toUpperCase() + job.status.slice(1)}…`,
    );
    $("visual-progress").replaceChildren();
    for (const [name, stage] of Object.entries(job.stages || {})) {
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
      $("visual-results").textContent = job.audio_preview;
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
function render() {
  if (!manifest) return;
  const query = $("visual-search").value.toLocaleLowerCase();
  const root = $("visual-results");
  root.replaceChildren();
  $("visual-result-title").textContent = manifest.source.filename;
  $("visual-frame-count").textContent =
    `${manifest.visual_segments.length} retained frame${manifest.visual_segments.length === 1 ? "" : "s"}`;
  $("visual-warning").textContent = manifest.processing.warnings.join(" ");
  const audioAvailable = manifest.assets.some((a) =>
    a.mime_type.startsWith("audio/"),
  );
  $("visual-export-audio").disabled = !audioAvailable;
  if (!audioAvailable) $("visual-export-audio").checked = false;
  exportEstimate();
  for (const segment of manifest.visual_segments) {
    if (query && !segment.text.toLocaleLowerCase().includes(query)) continue;
    const section = document.createElement("section");
    section.className = "visual-segment";
    const heading = document.createElement("h3");
    heading.textContent = `${time(segment.start_us)} – ${time(segment.end_us)}`;
    const reason = document.createElement("small");
    reason.textContent = `${segment.reason} · frame at ${time(segment.representative_frame_us)}`;
    const img = document.createElement("img");
    img.loading = "lazy";
    img.alt = `Original frame at ${time(segment.representative_frame_us)}`;
    img.src = `/api/visual/jobs/${id}/assets/${segment.image_asset_id}`;
    const p = document.createElement("p");
    p.textContent = segment.text || "No speech in this interval.";
    section.append(heading, reason, img, p);
    const audio = manifest.assets.find((a) => a.mime_type.startsWith("audio/"));
    if (audio) {
      const button = document.createElement("button");
      button.className = "secondary";
      button.textContent = "Play original audio from here";
      button.onclick = () => {
        let player = $("visual-player");
        if (!player) {
          player = document.createElement("audio");
          player.id = "visual-player";
          player.controls = true;
          player.src = `/api/visual/jobs/${id}/assets/${audio.id}`;
          root.prepend(player);
        }
        player.currentTime = Math.max(
          0,
          (segment.start_us - (audio.start_us || 0)) / 1e6,
        );
        player
          .play()
          .catch(() =>
            message("Use the audio player controls to start playback."),
          );
      };
      section.append(button);
    }
    root.append(section);
  }
  const unmatched = manifest.unmatched_speech.filter(
    (w) => !query || w.text.toLocaleLowerCase().includes(query),
  );
  if (unmatched.length) {
    const section = document.createElement("section");
    section.className = "visual-segment";
    const h = document.createElement("h3");
    h.textContent = "Speech outside visual coverage";
    section.append(h);
    for (const w of unmatched) {
      const p = document.createElement("p");
      p.textContent = `${time(w.start_us)} · ${w.text}`;
      section.append(p);
    }
    root.append(section);
  }
  if (!root.children.length) root.textContent = "No matching spoken words.";
}
$("visual-search").oninput = render;
for (const kind of ["html", "markdown", "json"])
  $("visual-" + kind).onclick = () => {
    if (!manifest) return;
    const link = document.createElement("a");
    link.href = `/api/visual/jobs/${id}/export/${kind}?audio=${$("visual-export-audio").checked}`;
    link.download = "";
    link.click();
  };
$("visual-delete").onclick = async () => {
  try {
    await api("/jobs/" + id, { method: "DELETE" });
    manifest = null;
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
    .reduce((sum, a) => sum + a.size_bytes, 0);
  $("visual-export-size").textContent =
    `Assets: ${(bytes / 1048576).toFixed(1)} MB · HTML: approximately ${((bytes * 4) / 3 / 1048576).toFixed(1)} MB. Embedded audio increases download size.${manifest.assets.some((a) => a.mime_type.startsWith("audio/")) ? "" : " Audio was not retained."}`;
}
$("visual-export-audio").onchange = exportEstimate;
