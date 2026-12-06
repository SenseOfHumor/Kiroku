"""A bounded contact sheet for preview; original export assets are unchanged."""

import math
from pathlib import Path

from PIL import Image, ImageOps


def create_overview(directory: Path, manifest: dict) -> Path:
    target = directory / "overview.webp"
    if target.exists():
        return target
    segments = manifest["visual_segments"]
    if not segments:
        raise ValueError("This result has no visual frames.")
    columns = math.ceil(math.sqrt(len(segments)))
    rows = math.ceil(len(segments) / columns)
    width, height = 1280, 720
    tile_width, tile_height = width / columns, height / rows
    atlas = Image.new("RGB", (width, height), "#f0f1f2")
    assets = {a["id"]: a for a in manifest["assets"]}
    for index, segment in enumerate(segments):
        path = directory / assets[segment["image_asset_id"]]["path"]
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError("Invalid frame asset path.")
        with Image.open(path) as source:
            frame = ImageOps.contain(
                source.convert("RGB"),
                (max(1, round(tile_width) - 8), max(1, round(tile_height) - 8)),
            )
            x = round(index % columns * tile_width + (tile_width - frame.width) / 2)
            y = round(index // columns * tile_height + (tile_height - frame.height) / 2)
            atlas.paste(frame, (x, y))
    temp = directory / "overview.tmp.webp"
    try:
        atlas.save(temp, quality=85)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target
