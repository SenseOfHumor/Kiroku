import asyncio
import json
import logging
import shutil
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from kiroku.config import APPLE, DATA, MAX_UPLOAD, MAX_VISUAL_EXPORT, MODEL_REPO
from kiroku.engines.whisper import download_model, model_location
from kiroku.jobs import Jobs
from kiroku.runtime import InferenceRuntime
from kiroku.storage import Store
from kiroku.visual.audio import portable_audio
from kiroku.visual.export import export as visual_export
from kiroku.visual.export import export_name
from kiroku.visual.jobs import VisualJobs
from kiroku.visual.media import Settings, probe
from kiroku.visual.overview import create_overview

store = Store(DATA)
runtime = InferenceRuntime()
jobs = Jobs(runtime, store)
visual_jobs = VisualJobs(jobs, DATA / "visual", model_location)
runtime.pending_check = lambda: jobs.has_pending() or visual_jobs.pending()
uploads = DATA / "uploads"
uploads.mkdir(exist_ok=True)
model_state = {"status": "idle", "error": None}
model_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app):
    # Remove temporary media left by a previous interrupted process.
    for path in uploads.glob("*.media"):
        path.unlink(missing_ok=True)
    for path in uploads.glob("*.wav"):
        path.unlink(missing_ok=True)
    runtime.start_watchdog()
    yield
    jobs.pool.shutdown(wait=True)
    runtime.close()


app = FastAPI(title="Kiroku local API", lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Prevent other websites from writing to this unauthenticated local service.
    host = request.headers.get("host", "").split(":")[0]
    origin = request.headers.get("origin")
    length = request.headers.get("content-length")
    if (
        request.url.path in ("/api/jobs", "/api/visual/jobs", "/api/visual/probe")
        and length
    ):
        try:
            if int(length) > MAX_UPLOAD + 1024 * 1024:
                return JSONResponse(
                    {"detail": "Upload exceeds the configured size limit."},
                    status_code=413,
                )
        except ValueError:
            return JSONResponse({"detail": "Invalid content length."}, status_code=400)
    if host not in ("127.0.0.1", "localhost", "testserver"):
        return JSONResponse(
            {"detail": "Kiroku only accepts localhost requests."}, status_code=403
        )
    if origin and origin not in (
        f"http://{request.headers.get('host')}",
        f"https://{request.headers.get('host')}",
    ):
        return JSONResponse(
            {"detail": "Cross-origin requests are blocked."}, status_code=403
        )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path in ("/", "/index.html", "/favicon.ico"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; media-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return response


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return RedirectResponse("/favicon-owl-a1.png", status_code=307)


@app.get("/api/status")
def status():
    return {
        "model_ready": bool(model_location()),
        "model_memory": runtime.status(),
        "model": MODEL_REPO,
        "engine": "MLX · Apple GPU" if APPLE else "faster-whisper · CPU",
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "download": dict(model_state),
        "max_upload_mb": MAX_UPLOAD // 1024 // 1024,
        "max_visual_export_mb": MAX_VISUAL_EXPORT // 1024 // 1024,
        "autosave_directory": str(DATA / "transcripts"),
    }


@app.post("/api/activity", status_code=204)
def activity():
    runtime.touch()


@app.post("/api/model/download", status_code=202)
def download():
    with model_lock:
        if model_state["status"] == "downloading":
            return dict(model_state)
        model_state.update(status="downloading", error=None)

    def run():
        try:
            download_model()
            model_state.update(status="complete", error=None)
        except Exception as exc:
            logging.getLogger(__name__).exception("Model download failed")
            model_state.update(status="failed", error=str(exc)[:500])

    threading.Thread(target=run, daemon=True).start()
    return dict(model_state)


@app.post("/api/jobs", status_code=202)
async def create_job(
    file: Annotated[UploadFile, File()],
    language: str = Form("en"),
    hint: str = Form(""),
    timestamps: bool = Form(True),
    autosave: bool = Form(False),
):
    if not await asyncio.to_thread(model_location):
        raise HTTPException(409, "Download the model before transcribing.")
    if not shutil.which("ffmpeg"):
        raise HTTPException(503, "Install FFmpeg and restart Kiroku.")
    if (
        language not in ("en", "auto", "ja", "es", "fr", "de", "hi", "zh", "ar", "pt")
        or len(hint) > 1000
    ):
        raise HTTPException(
            422, "Invalid language or vocabulary hint (maximum 1,000 characters)."
        )
    if not jobs.slots.acquire(blocking=False):
        raise HTTPException(
            429, "The queue is full. Wait for a transcription to finish."
        )
    runtime.touch()
    id = str(uuid.uuid4())
    path = uploads / f"{id}.media"
    try:
        size = 0
        with path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(
                        413, f"File exceeds {MAX_UPLOAD // 1024 // 1024} MB."
                    )
                await asyncio.to_thread(out.write, chunk)
        if size == 0:
            raise HTTPException(422, "The selected file is empty.")
        title = Path((file.filename or "Untitled").replace("\\", "/")).stem[:200]
        jobs.submit(id, path, title, language, hint, timestamps, autosave)
    except BaseException:
        path.unlink(missing_ok=True)
        jobs.slots.release()
        raise
    finally:
        await file.close()
    return {"id": id}


@app.get("/api/jobs/{id}")
def get_job(id: uuid.UUID):
    item = jobs.get(str(id))
    if not item:
        raise HTTPException(
            404, "Job not found. Unsaved jobs are cleared when Kiroku restarts."
        )
    return item


class Document(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    markdown: str = Field(max_length=5_000_000)


@app.put("/api/documents/{id}")
def save(id: uuid.UUID, document: Document):
    store.save(str(id), document.title, document.markdown)
    return {"saved": True}


@app.get("/api/documents")
def documents():
    return store.list()


@app.get("/api/documents/{id}")
def document(id: uuid.UUID):
    item = store.get(str(id))
    if not item:
        raise HTTPException(404, "Transcript not found.")
    return item


@app.delete("/api/documents/{id}", status_code=204)
def delete(id: uuid.UUID):
    store.delete(str(id))


async def receive_visual(file):
    id = str(uuid.uuid4())
    path = uploads / f"{id}.media"
    try:
        size = 0
        with path.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "Upload exceeds the configured limit.")
                await asyncio.to_thread(output.write, chunk)
        if not size:
            raise HTTPException(422, "Select a nonempty video.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return id, path


@app.post("/api/visual/probe")
async def inspect_visual(file: Annotated[UploadFile, File()]):
    if not shutil.which("ffprobe"):
        raise HTTPException(
            503, "Install FFmpeg (including ffprobe) and restart Kiroku."
        )
    id, path = await receive_visual(file)
    try:
        return await asyncio.to_thread(probe, path, threading.Event())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        path.unlink(missing_ok=True)


@app.post("/api/visual/jobs", status_code=202)
async def create_visual(
    file: Annotated[UploadFile, File()],
    settings: str = Form("{}"),
    language: str = Form("en"),
    hint: str = Form(""),
):
    from pydantic import ValidationError

    try:
        options = Settings.model_validate_json(settings)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, "Invalid visual detection settings.") from exc
    if (
        language not in ("en", "auto", "ja", "es", "fr", "de", "hi", "zh", "ar", "pt")
        or len(hint) > 1000
    ):
        raise HTTPException(422, "Invalid language or vocabulary hint.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise HTTPException(503, "Install FFmpeg and ffprobe before processing video.")
    if not jobs.slots.acquire(blocking=False):
        raise HTTPException(429, "The shared transcription queue is full.")
    try:
        filename = Path((file.filename or "Recording").replace("\\", "/")).name[:200]
        id, path = await receive_visual(file)
        visual_jobs.submit(id, path, filename, options, language, hint)
        runtime.touch()
    except BaseException:
        jobs.slots.release()
        raise
    return {"id": id}


@app.get("/api/visual/jobs/{id}")
def visual_job(id: uuid.UUID):
    result = visual_jobs.get(str(id))
    if not result:
        raise HTTPException(404, "Visual job not found.")
    return result


@app.post("/api/visual/jobs/{id}/cancel", status_code=202)
def cancel_visual(id: uuid.UUID):
    if not visual_jobs.get(str(id)):
        raise HTTPException(404, "Visual job not found.")
    visual_jobs.cancel(str(id))
    return {"status": "cancellation requested"}


@app.get("/api/visual/jobs/{id}/overview")
def visual_overview(id: uuid.UUID):
    item = visual_jobs.get(str(id))
    if not item or not item.get("manifest"):
        raise HTTPException(404, "Visual result not found.")
    try:
        with visual_jobs.export_lock:
            path = create_overview(visual_jobs.root / str(id), item["manifest"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return FileResponse(path, media_type="image/webp")


@app.get("/api/visual/jobs/{id}/assets/{asset_id}")
def visual_asset(id: uuid.UUID, asset_id: str):
    item = visual_jobs.get(str(id))
    if item and item.get("manifest"):
        for asset in item["manifest"]["assets"]:
            if asset["id"] == asset_id:
                directory = visual_jobs.root / str(id)
                if asset["mime_type"].startswith("audio/"):
                    try:
                        with visual_jobs.export_lock:
                            asset = portable_audio(directory, asset)
                    except ValueError as exc:
                        raise HTTPException(422, str(exc)) from exc
                return FileResponse(
                    directory / asset["path"], media_type=asset["mime_type"]
                )
    raise HTTPException(404, "Asset not found.")


def prepare_visual_export(id, kind, audio):
    if kind not in ("html", "markdown", "json"):
        raise HTTPException(422, "Choose HTML, Markdown or JSON.")
    item = visual_jobs.get(str(id))
    if not item or not item.get("manifest"):
        raise HTTPException(409, "Wait for the visual transcript to finish.")
    try:
        # Serialize exports so repeated clicks cannot race atomic output writes.
        with visual_jobs.export_lock:
            path = visual_export(
                visual_jobs.root / str(id), item["manifest"], kind, audio
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return path


@app.get("/api/visual/jobs/{id}/export/{kind}")
def export_visual(id: uuid.UUID, kind: str, audio: bool = False):
    path = prepare_visual_export(id, kind, audio)
    return FileResponse(path, filename=f"kiroku-{kind}{path.suffix}")


@app.post("/api/visual/jobs/{id}/export/{kind}")
def prepare_download(id: uuid.UUID, kind: str, audio: bool = False):
    prepare_visual_export(id, kind, audio)
    return {"url": f"/api/visual/jobs/{id}/download/{kind}?audio={str(audio).lower()}"}


@app.get("/api/visual/jobs/{id}/download/{kind}")
def download_visual(id: uuid.UUID, kind: str, audio: bool = False):
    if kind not in ("html", "markdown", "json"):
        raise HTTPException(422, "Choose HTML, Markdown or JSON.")
    path = visual_jobs.root / str(id) / "exports" / export_name(kind, audio)
    if not path.is_file():
        raise HTTPException(404, "Prepare the export before downloading it.")
    return FileResponse(path, filename=f"kiroku-{kind}{path.suffix}")


@app.get("/api/visual/library")
def visual_library():
    return [
        {
            "id": p.parent.name,
            "filename": json.loads(p.read_text())["source"]["filename"],
        }
        for p in sorted(
            visual_jobs.root.glob("*/manifest.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    ]


@app.delete("/api/visual/jobs/{id}", status_code=204)
def delete_visual(id: uuid.UUID):
    if not visual_jobs.get(str(id)):
        raise HTTPException(404, "Visual job not found.")
    with visual_jobs.lock:
        if str(id) in visual_jobs.items and visual_jobs.items[str(id)][
            "status"
        ] not in ("ready", "partial", "failed", "cancelled"):
            raise HTTPException(
                409, "Cancel the job and wait for cleanup before deleting."
            )
        shutil.rmtree(visual_jobs.root / str(id), ignore_errors=True)
        visual_jobs.items.pop(str(id), None)
        visual_jobs.cancels.pop(str(id), None)


app.mount(
    "/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web"
)
