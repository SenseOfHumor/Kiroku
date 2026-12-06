"""Real-model streaming smoke check; requires artifacts/stream-check.wav (65s)."""

import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    source = Path("artifacts/stream-check.wav")
    if not source.exists():
        raise SystemExit(
            "Create the 65-second synthetic WAV described in docs/validation.md."
        )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1160})
        errors = []
        updates = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def record(response):
            if "/api/jobs/" in response.url and response.ok:
                updates.append(response.json())

        page.on("response", record)
        page.goto("http://127.0.0.1:8765")
        assert not re.search(
            r"[\u3040-\u30ff\u4e00-\u9fff]", page.locator("body").inner_text()
        )
        page.locator("#file").set_input_files(source)
        page.locator(".advanced summary").click()
        page.locator("#hint").fill("Kiroku")
        page.locator("#transcribe").click()
        page.locator("#document-area").wait_for(state="visible", timeout=180000)
        assert page.locator("#job-status").inner_text() != "Transcription complete."
        assert page.locator("#editor").get_attribute("readonly") is not None
        page.screenshot(path="artifacts/live-desktop.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path="artifacts/live-mobile.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator("#job-status")).to_have_text(
            re.compile("^Transcription complete"), timeout=180000
        )
        assert page.locator("#progress-bar").get_attribute("value") == "100"
        assert "1:05 / 1:05" in page.locator("#progress-time").inner_text()
        partial = [
            u
            for u in updates
            if u["status"] == "transcribing"
            and 0 < u["progress"] < 100
            and u["markdown"]
        ]
        assert partial, "No intermediate text and progress observed"
        assert all(
            a["progress"] <= b["progress"]
            for a, b in zip(updates, updates[1:], strict=False)
        )
        assert "application" in page.locator("#editor").input_value().lower()
        assert not errors, errors
        print("Live batches observed:", sorted({u["progress"] for u in partial}))
        print(
            "English-only UI, streaming preview, audio duration, read-only partials, 100% completion and mobile layout passed."
        )
        browser.close()


if __name__ == "__main__":
    main()
