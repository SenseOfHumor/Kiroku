"""Portable exports from a single manifest, without additional inference."""

import base64
import hashlib
import html
import json
import re
import zipfile
from pathlib import Path

from kiroku.config import MAX_VISUAL_EXPORT
from kiroku.visual.audio import portable_audio

OFFLINE_SCRIPT = """const search=document.getElementById('search');
search.addEventListener('input',()=>{const q=search.value.toLocaleLowerCase();
document.querySelectorAll('.segment,.unmatched').forEach(el=>{
el.hidden=!(el.querySelector('.spoken')||el).textContent.toLocaleLowerCase().includes(q);});});
document.querySelectorAll('[data-audio-start]').forEach(button=>button.addEventListener('click',()=>{
const player=document.getElementById('original-audio');if(player){const play=()=>{player.currentTime=Number(button.dataset.audioStart);player.play().catch(()=>{document.getElementById('audio-status').textContent='Use the audio controls to start playback.';});};if(player.readyState>=1)play();else{player.addEventListener('loadedmetadata',play,{once:true});player.load();}}}));"""
SCRIPT_HASH = base64.b64encode(
    hashlib.sha256(OFFLINE_SCRIPT.encode()).digest()
).decode()


def timestamp(us):
    if us is None:
        return "unknown end"
    seconds = us / 1e6
    return (
        f"{int(seconds // 3600):02}:{int(seconds // 60) % 60:02}:{seconds % 60:06.3f}"
    )


def markdown_text(text):
    return re.sub(
        r"([\\`*_{}\[\]()#+.!|>~-])",
        r"\\\1",
        text.replace("&", "&amp;").replace("<", "&lt;"),
    )


def export_name(kind, include_audio):
    return (
        f"transcript-{kind}-{int(include_audio)}.{'html' if kind == 'html' else 'zip'}"
    )


def export(directory: Path, manifest: dict, kind: str, include_audio=False):
    if include_audio and not any(
        a["mime_type"].startswith("audio/") for a in manifest["assets"]
    ):
        raise ValueError(
            "Audio was not retained. Process the recording with audio retention enabled."
        )
    assets = [
        a
        for a in manifest["assets"]
        if include_audio or not a["mime_type"].startswith("audio/")
    ]
    assets = [
        portable_audio(directory, a) if a["mime_type"].startswith("audio/") else dict(a)
        for a in assets
    ]
    size = sum(a["size_bytes"] for a in assets)
    estimated = (size * 4 // 3 if kind == "html" else size) + len(
        json.dumps(manifest).encode()
    )
    if estimated > MAX_VISUAL_EXPORT:
        raise ValueError(
            "Export exceeds the configured size budget. Disable audio or process a shorter recording."
        )
    output = directory / "exports"
    output.mkdir(exist_ok=True)
    target = output / export_name(kind, include_audio)
    temp = target.with_suffix(".tmp")
    document = json.loads(json.dumps(manifest))
    document["assets"] = assets
    document["processing"]["audio_included"] = include_audio
    title = manifest["source"]["filename"]
    by_id = {a["id"]: a for a in assets}

    def safe_asset(asset):
        path = directory / asset["path"]
        if not path.resolve().is_relative_to(directory.resolve()) or not path.is_file():
            raise ValueError("Invalid asset path")
        return path

    try:
        if kind == "html":
            with temp.open("w", encoding="utf-8") as out:
                out.write(
                    '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; media-src data:; script-src SCRIPT_HASH_PLACEHOLDER; style-src \'unsafe-inline\'; base-uri \'none\'"><title>Kiroku visual transcript</title><style>body{background:#ffffff;color:#292a2e;font:16px system-ui;max-width:960px;margin:40px auto;padding:16px}img{max-width:100%;height:auto}section{margin:40px 0}p{white-space:pre-wrap;line-height:1.7}small{color:#60646c}audio{width:100%}input,button{font:inherit;padding:8px;margin:8px 0}nav{display:flex;gap:12px;flex-wrap:wrap}a{color:#1868db}button,input{border:1px solid #e4e2e7;border-radius:14px;background:#ffffff;color:#292a2e}button{cursor:pointer}img{border-radius:14px}pre{white-space:pre-wrap;overflow-wrap:anywhere}section{border-bottom:1px solid #e4e2e7;padding-bottom:24px}section[hidden],p[hidden]{display:none}</style>'.replace(
                        "SCRIPT_HASH_PLACEHOLDER", "'sha256-" + SCRIPT_HASH + "'"
                    )
                )
                out.write(
                    f"<h1>{html.escape(title)}</h1><p>Original visual evidence · ASR timestamps are estimates.</p>"
                )
                out.write(
                    "<p>"
                    + html.escape("; ".join(document["processing"]["warnings"]))
                    + "</p>"
                )
                language = (
                    document["raw_asr"].get("language") or "Not detected / no audio"
                )
                out.write(
                    "<p>Language: "
                    + html.escape(language)
                    + '</p><label for="search">Search spoken text</label><input id="search" type="search"><nav aria-label="Visual timeline">'
                )
                for v in document["visual_segments"]:
                    out.write(
                        f'<a href="#{html.escape(v["id"], quote=True)}">{timestamp(v["start_us"])}</a>'
                    )
                out.write(
                    "</nav><details><summary>Source & processing provenance</summary><pre>"
                    + html.escape(
                        json.dumps(
                            {
                                "source": document["source"],
                                "processing": document["processing"],
                            },
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
                    + "</pre></details>"
                )
                audio_asset = next(
                    (a for a in assets if a["mime_type"].startswith("audio/")), None
                )
                for a in assets:
                    if a["mime_type"].startswith("audio/"):
                        out.write(
                            f'<p>Original audio · select a timestamp to listen.</p><audio id="original-audio" controls preload="metadata" src="data:{a["mime_type"]};base64,'
                        )
                        with safe_asset(a).open("rb") as audio:
                            while chunk := audio.read(3 * 16384):
                                out.write(base64.b64encode(chunk).decode())
                        out.write('"></audio><p id="audio-status" role="status"></p>')
                for v in document["visual_segments"]:
                    a = by_id[v["image_asset_id"]]
                    out.write(
                        f'<section class="segment" id="{html.escape(v["id"], quote=True)}"><h2>{timestamp(v["start_us"])} – {timestamp(v["end_us"])}</h2><small>{html.escape(v["reason"])}</small><img alt="Original representative video frame" src="data:{a["mime_type"]};base64,'
                    )
                    # Chunk boundaries divisible by 3 keep concatenated base64 valid.
                    with safe_asset(a).open("rb") as image:
                        while chunk := image.read(3 * 16384):
                            out.write(base64.b64encode(chunk).decode())
                    out.write(
                        f'"><p class="spoken">{html.escape(v["text"] or "No speech in this interval.")}</p>'
                    )
                    if audio_asset:
                        audio_start = max(
                            0,
                            (v["start_us"] - (audio_asset.get("start_us") or 0)) / 1e6,
                        )
                        out.write(
                            f'<button type="button" data-audio-start="{audio_start}">Play original audio from here</button>'
                        )
                    out.write("</section>")
                out.write(
                    "<h2>Unmatched speech</h2>"
                    + "".join(
                        f'<p class="unmatched">{timestamp(w["start_us"])} {html.escape(w["text"])}</p>'
                        for w in document["unmatched_speech"]
                    )
                )
                out.write(
                    "<p>Produced locally by Kiroku · ssim-reference-v1 · schema 1.0</p><script>"
                    + OFFLINE_SCRIPT
                    + "</script></html>"
                )
        else:
            with zipfile.ZipFile(
                temp, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.writestr(
                    "manifest.json", json.dumps(document, ensure_ascii=False, indent=2)
                )
                if kind == "markdown":
                    lines = [
                        "# " + markdown_text(title.replace("\n", " ")),
                        "",
                        "Original frames; timestamps are ASR estimates.",
                        "",
                    ]
                    for v in document["visual_segments"]:
                        lines += [
                            f"## {timestamp(v['start_us'])} – {timestamp(v['end_us'])}",
                            "",
                            f"![Original frame]({by_id[v['image_asset_id']]['path']})",
                            "",
                            markdown_text(v["text"]) or "No speech in this interval.",
                            "",
                        ]
                    lines += [
                        "## Unmatched speech",
                        "",
                        *[
                            markdown_text(w["text"])
                            for w in document["unmatched_speech"]
                        ],
                    ]
                    for a in assets:
                        if a["mime_type"].startswith("audio/"):
                            lines += ["", f"[Original audio]({a['path']})"]
                    archive.writestr("report.md", "\n".join(lines))
                for a in assets:
                    archive.write(safe_asset(a), a["path"])
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target
