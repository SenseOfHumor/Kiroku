const $ = (id) => document.getElementById(id);
let file = null,
  activeId = null,
  dirty = false,
  busy = false,
  status = null,
  edit = false;
let revision = 0,
  debounce,
  toastTimer,
  saveChain = Promise.resolve();
try {
  $("autosave").checked = localStorage.getItem("kiroku-autosave") === "true";
} catch {}
const labels = {
  queued: "Waiting in the local queue…",
  preparing: "Preparing the audio track…",
  transcribing: "Listening closely. Longer recordings take more time…",
};
function audioTime(seconds) {
  const value = Math.max(0, Math.floor(seconds || 0));
  return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, "0")}`;
}
function updateProgress(result) {
  $("progress-area").hidden = false;
  const known = result.duration_seconds > 0;
  if (known) $("progress-bar").value = result.progress;
  else $("progress-bar").removeAttribute("value");
  $("progress-stage").textContent =
    {
      queued: "Queued",
      preparing: "Preparing audio",
      transcribing: "Transcribing",
      complete: "Complete",
      failed: "Interrupted",
    }[result.status] || "Uploading";
  $("progress-value").textContent = known ? `${result.progress}%` : "";
  $("progress-time").textContent = known
    ? `${audioTime(result.processed_seconds)} / ${audioTime(result.duration_seconds)} of audio processed`
    : "Progress appears once the audio is ready.";
}
function streamDocument(result) {
  if (
    !result.markdown ||
    ($("editor").value === result.markdown && activeId === result.id)
  )
    return;
  if (activeId !== result.id) {
    showDocument(result.id, result.title, result.markdown);
    setView(false);
  } else {
    const preview = $("preview");
    const follow =
      preview.scrollHeight - preview.scrollTop - preview.clientHeight < 80;
    $("editor").value = result.markdown;
    render();
    if (follow) preview.scrollTop = preview.scrollHeight;
  }
  $("save").disabled = true;
  $("export").disabled = false;
  $("copy").disabled = false;
  $("document-title").disabled = true;
  $("editor").readOnly = true;
  $("save-status").textContent = "Live preview · still transcribing";
}
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 6500);
}
async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = typeof body.detail === "string" ? body.detail : message;
    } catch {}
    throw Error(message);
  }
  return response.status === 204 ? null : response.json();
}
function updateButton() {
  $("transcribe").disabled =
    !file || busy || !status?.model_ready || !status?.ffmpeg;
}
async function refreshStatus() {
  try {
    status = await api("/status");
    $("model-status").textContent = status.model_ready
      ? "Whisper large-v3 · local"
      : "Model setup needed";
    $("engine").textContent = `Inference engine: ${status.engine}`;
    $("model-memory").textContent = status.model_memory?.resident
      ? "Model in memory · released after 5 idle minutes."
      : "Model memory released · loads automatically for your next recording.";
    $("model-detail").textContent = status.model_ready
      ? "Whisper large-v3 is installed and ready. Transcription works offline."
      : "Download the local model once. After setup, no internet connection is required for transcription.";
    $("storage-path").textContent = status.autosave_directory;
    const downloading = status.download.status === "downloading";
    $("download-model").hidden = status.model_ready;
    $("download-model").disabled = downloading;
    $("download-model").textContent = downloading
      ? "Downloading model…"
      : "Download Whisper large-v3 · ~3 GB";
    $("download-status").textContent = downloading
      ? "Downloading from Hugging Face. Keep Kiroku running; this may take several minutes."
      : status.download.error || "";
    if (!status.model_ready || !status.ffmpeg)
      $("settings-panel").hidden = false;
    if (!status.ffmpeg)
      $("job-status").textContent =
        "FFmpeg is missing. Install it using the README instructions, then restart.";
    updateButton();
  } catch (error) {
    $("model-status").textContent = "Local service unavailable";
    status = null;
    updateButton();
  }
}
$("settings").onclick = () => {
  $("settings-panel").hidden = !$("settings-panel").hidden;
};
$("close-settings").onclick = () => ($("settings-panel").hidden = true);
$("download-model").onclick = async () => {
  try {
    await api("/model/download", { method: "POST" });
    await refreshStatus();
  } catch (e) {
    toast(e.message);
  }
};
function selectFile(selected) {
  if (!selected || busy) return;
  if (status && selected.size > status.max_upload_mb * 1024 * 1024) {
    toast(`Choose a file smaller than ${status.max_upload_mb} MB.`);
    return;
  }
  file = selected;
  $("file-title").textContent = selected.name;
  $("file-description").textContent =
    `${(selected.size / 1024 / 1024).toFixed(1)} MB · click to replace`;
  $("job-status").textContent = "Ready when you are.";
  updateButton();
}
$("file").onchange = (event) => selectFile(event.target.files[0]);
for (const type of ["dragenter", "dragover"])
  $("dropzone").addEventListener(type, (event) => {
    event.preventDefault();
    $("dropzone").classList.add("dragging");
  });
for (const type of ["dragleave", "drop"])
  $("dropzone").addEventListener(type, (event) => {
    event.preventDefault();
    $("dropzone").classList.remove("dragging");
    if (type === "drop") selectFile(event.dataTransfer.files[0]);
  });
function render() {
  // Deliberately small, safe Markdown subset. User text never enters innerHTML.
  const article = $("preview");
  article.replaceChildren();
  let paragraph = [];
  function flush() {
    if (paragraph.length) {
      const p = document.createElement("p");
      p.textContent = paragraph
        .join("\n")
        .replace(/\\([\\`*_{}\[\]<>#+!|])/g, "$1");
      article.append(p);
      paragraph = [];
    }
  }
  for (const line of $("editor").value.split("\n")) {
    const heading = line.match(/^(#{1,3})\s+(.*)$/);
    if (heading) {
      flush();
      const h = document.createElement(`h${heading[1].length}`);
      h.textContent = heading[2].replace(/\\([\\`*_{}\[\]<>#+!|])/g, "$1");
      article.append(h);
    } else if (!line.trim()) flush();
    else paragraph.push(line);
  }
  flush();
}
function setView(value) {
  edit = value;
  $("editor").hidden = !edit;
  $("preview").hidden = edit;
  $("edit-tab").setAttribute("aria-pressed", String(edit));
  $("preview-tab").setAttribute("aria-pressed", String(!edit));
}
$("edit-tab").onclick = () => setView(true);
$("preview-tab").onclick = () => {
  render();
  setView(false);
};
function showDocument(id, title, markdown, saved = false) {
  clearTimeout(debounce);
  activeId = id;
  dirty = !saved;
  revision++;
  $("document-title").value = title;
  $("editor").value = markdown;
  $("empty-transcript").hidden = true;
  $("document-area").hidden = false;
  $("save").disabled = false;
  $("export").disabled = false;
  $("copy").disabled = false;
  $("delete").hidden = !saved;
  $("save-status").textContent = saved
    ? "Saved on this computer"
    : "Unsaved · download or save to keep";
  render();
}
function canLeave() {
  return (
    !dirty ||
    confirm("This transcript has unsaved changes. Leave without saving?")
  );
}
async function loadLibrary() {
  const docs = await api("/documents");
  $("count").textContent = docs.length;
  $("library").replaceChildren();
  if (!docs.length) {
    const p = document.createElement("p");
    p.className = "library-empty";
    p.textContent = "Saved words will find a home here.";
    $("library").append(p);
  }
  for (const doc of docs) {
    const button = document.createElement("button");
    button.className = `library-item${doc.id === activeId ? " selected" : ""}`;
    button.textContent = doc.title;
    button.title = doc.title;
    const date = document.createElement("small");
    date.textContent = new Date(doc.updated).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
    button.append(date);
    button.onclick = async () => {
      if (busy) {
        toast("Let the current transcription finish first.");
        return;
      }
      if (!canLeave()) return;
      try {
        const item = await api(`/documents/${doc.id}`);
        showDocument(item.id, item.title, item.markdown, true);
        await loadLibrary();
      } catch (e) {
        toast(e.message);
      }
    };
    $("library").append(button);
  }
}
function saveDocument() {
  if (!activeId) return Promise.resolve();
  clearTimeout(debounce);
  const snapshot = {
    id: activeId,
    title: $("document-title").value.trim() || "Untitled",
    markdown: $("editor").value,
    revision,
  };
  $("save-status").textContent = "Saving…";
  saveChain = saveChain
    .catch(() => {})
    .then(async () => {
      await api(`/documents/${snapshot.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(snapshot),
      });
      if (activeId === snapshot.id && revision === snapshot.revision) {
        dirty = false;
        $("save-status").textContent = "Saved on this computer";
        $("delete").hidden = false;
      }
      await loadLibrary();
    });
  return saveChain.catch((error) => {
    $("save-status").textContent = "Save failed · download a copy";
    toast(error.message);
  });
}
function changed() {
  dirty = true;
  revision++;
  $("save-status").textContent = "Unsaved changes";
  clearTimeout(debounce);
  if ($("autosave").checked) debounce = setTimeout(saveDocument, 750);
}
$("editor").oninput = changed;
$("document-title").oninput = changed;
$("autosave").onchange = () => {
  try {
    localStorage.setItem("kiroku-autosave", String($("autosave").checked));
  } catch {}
  clearTimeout(debounce);
  if ($("autosave").checked && activeId) saveDocument();
};
$("save").onclick = saveDocument;
$("copy").onclick = async () => {
  const button = $("copy");
  try {
    await navigator.clipboard.writeText($("editor").value);
    button.textContent = "Copied!";
    toast("Transcript copied as Markdown.");
    setTimeout(() => {
      button.textContent = "Copy transcript";
    }, 1800);
  } catch {
    setView(true);
    $("editor").focus();
    $("editor").select();
    toast(
      "Clipboard access is blocked. The transcript is selected; press Ctrl+C or ⌘C to copy.",
    );
  }
};
$("export").onclick = () => {
  const blob = new Blob([$("editor").value], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download =
    ($("document-title")
      .value.replace(/[^\p{L}\p{N} _.-]/gu, "")
      .trim() || "transcript") + ".md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  $("save-status").textContent = "Markdown downloaded";
};
$("delete").onclick = async () => {
  if (!confirm("Delete this saved transcript and its local Markdown file?"))
    return;
  try {
    clearTimeout(debounce);
    await saveChain.catch(() => {});
    await api(`/documents/${activeId}`, { method: "DELETE" });
    dirty = false;
    reset();
    await loadLibrary();
  } catch (e) {
    toast(e.message);
  }
};
function reset() {
  clearTimeout(debounce);
  activeId = null;
  dirty = false;
  $("progress-area").hidden = true;
  revision++;
  $("document-area").hidden = true;
  $("empty-transcript").hidden = false;
  $("save").disabled = true;
  $("export").disabled = true;
  $("copy").disabled = true;
  $("delete").hidden = true;
  $("save-status").textContent = "Markdown, made to travel.";
}
$("new").onclick = () => {
  if (busy) {
    toast("Your recording is still being transcribed.");
    return;
  }
  if (!canLeave()) return;
  reset();
  file = null;
  $("file").value = "";
  $("file-title").textContent = "Drop a recording here";
  $("file-description").textContent = "or click to choose a file";
  $("job-status").textContent = "Choose a file to begin.";
  updateButton();
  loadLibrary().catch((e) => toast(e.message));
};
$("transcribe").onclick = async () => {
  if (!file || busy || !canLeave()) return;
  busy = true;
  updateButton();
  $("autosave").disabled = true;
  $("file").disabled = true;
  $("job-status").textContent = "Uploading to your local workspace…";
  updateProgress({ status: "uploading" });
  try {
    const data = new FormData();
    data.append("file", file);
    data.append("language", $("language").value);
    data.append("hint", $("hint").value);
    data.append("timestamps", String($("timestamps").checked));
    data.append("autosave", String($("autosave").checked));
    const job = await api("/jobs", { method: "POST", body: data });
    reset();
    updateProgress({ status: "queued" });
    for (;;) {
      const result = await api(`/jobs/${job.id}`);
      updateProgress(result);
      if (result.status !== "complete") streamDocument(result);
      if (result.status === "failed") throw Error(result.error);
      if (result.status === "complete") {
        showDocument(result.id, result.title, result.markdown, result.saved);
        $("job-status").textContent =
          "Transcription complete. Take a moment to review names and details.";
        await loadLibrary();
        break;
      }
      $("job-status").textContent = labels[result.status] || "Working…";
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  } catch (e) {
    $("job-status").textContent = e.message;
    toast(e.message);
  } finally {
    busy = false;
    $("autosave").disabled = false;
    $("file").disabled = false;
    $("document-title").disabled = false;
    $("editor").readOnly = false;
    if (activeId) $("save").disabled = false;
    updateButton();
  }
};
window.addEventListener("beforeunload", (event) => {
  if (dirty || busy) {
    event.preventDefault();
    event.returnValue = "";
  }
});
await refreshStatus();
await loadLibrary().catch((e) => toast(e.message));
setInterval(refreshStatus, 5000);

// Report real interaction, never background status polls, as activity.
let lastActivityReport = 0,
  activityTimer;
function reportActivity() {
  if (document.visibilityState !== "visible") return;
  lastActivityReport = Date.now();
  fetch("/api/activity", { method: "POST", keepalive: true }).catch(() => {});
}
function userActivity() {
  if (Date.now() - lastActivityReport >= 15000) reportActivity();
  clearTimeout(activityTimer);
  activityTimer = setTimeout(reportActivity, 2000);
}
for (const event of ["pointerdown", "keydown", "scroll", "pointermove"]) {
  document.addEventListener(event, userActivity, {
    passive: true,
    capture: true,
  });
}
window.addEventListener("focus", userActivity);
reportActivity();
