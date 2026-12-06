"""Deterministic formatting: preserve spoken content; never invent summaries."""

import re


def timestamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"


def plain(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>#+!|])", r"\\\1", " ".join(text.split()))


def render(title: str, result: dict, timestamps: bool = True) -> str:
    lines = [
        f"# {plain(title)}",
        "",
        f"Language: {plain(result.get('language', 'en'))} · Transcribed locally with Whisper large-v3",
        "",
        "## Transcript",
        "",
    ]
    paragraph, start = [], 0.0
    for segment in result.get("segments", []):
        text = segment["text"].strip()
        if not text:
            continue
        if not paragraph:
            start = float(segment["start"])
        paragraph.append(text)
        if float(segment["end"]) - start >= 45 or sum(map(len, paragraph)) >= 600:
            lines.extend(
                ([f"### {timestamp(start)}", ""] if timestamps else [])
                + [plain(" ".join(paragraph)), ""]
            )
            paragraph = []
    if paragraph:
        lines.extend(
            ([f"### {timestamp(start)}", ""] if timestamps else [])
            + [plain(" ".join(paragraph)), ""]
        )
    if not any(s.get("text", "").strip() for s in result.get("segments", [])):
        lines.extend(["No speech detected.", ""])
    return "\n".join(lines)
