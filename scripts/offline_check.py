"""Exercise the downloadable sample's real offline media in Chromium and WebKit."""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "file", nargs="?", type=Path, default=Path("docs/demo/kiroku-sample.html")
    )
    args = parser.parse_args()
    with sync_playwright() as p:
        for name in ("chromium", "webkit"):
            browser = getattr(p, name).launch()
            page = browser.new_page()
            errors = []
            external = []
            page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
            page.on(
                "request",
                lambda request, external=external: (
                    external.append(request.url)
                    if request.url.startswith(("https:", "http:"))
                    else None
                ),
            )
            page.goto(args.file.resolve().as_uri())
            page.wait_for_function(
                "() => document.querySelector('audio').readyState>=1"
            )
            assert page.locator("audio").evaluate(
                "a=>a.src.startsWith('data:audio/wav;base64,')"
            )
            button = page.locator("[data-audio-start]").last
            start = float(button.get_attribute("data-audio-start"))
            button.click()
            page.wait_for_function(
                "start => !document.querySelector('audio').paused && document.querySelector('audio').currentTime>start+.1",
                arg=start,
            )
            assert page.locator("img").evaluate_all(
                "images=>images.every(image=>image.complete&&image.naturalWidth>0)"
            )
            page.locator("#search").fill("no-matching-phrase")
            assert page.locator(".segment:visible").count() == 0
            page.locator("#search").fill("")
            assert page.locator(".segment:visible").count() > 0
            assert not errors, errors
            assert not external, external
            print(
                f"{name}: offline images, embedded WAV playback, timestamp seeking, search and no external requests passed."
            )
            browser.close()


if __name__ == "__main__":
    main()
