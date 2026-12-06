import asyncio
import logging
import shutil
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from kiroku.config import APPLE, DATA, MAX_UPLOAD, MODEL_REPO
from kiroku.engines.whisper import download_model, model_location
from kiroku.jobs import Jobs
from kiroku.runtime import InferenceRuntime
from kiroku.storage import Store

store = Store(DATA)
runtime = InferenceRuntime()
jobs = Jobs(runtime, store)
runtime.pending_check = jobs.has_pending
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
    if request.url.path == "/api/jobs" and length:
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
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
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


app.mount(
    "/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web"
)
