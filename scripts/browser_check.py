"""Opt-in real-model browser smoke check against a running local Kiroku."""

import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    source = Path("artifacts/smoke.mp4")
    if not source.exists():
        raise SystemExit(
            "Generate the synthetic smoke.mp4 fixture first (see docs/validation.md)."
        )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://127.0.0.1:8765")
        page.locator("#file").set_input_files(source)
        page.locator("#audio-advanced-tab").click()
        page.locator("#hint").fill("Kiroku")
        page.locator("#autosave").check()
        page.locator("#transcribe").click()
        expect(page.locator("#job-status")).to_have_text(
            re.compile("^Transcription complete"), timeout=180000
        )
        assert "application" in page.locator("#editor").input_value().lower()
        page.locator("#edit-tab").click()
        page.locator("#editor").fill(
            "# Browser check\n\nA locally saved transcript.\n\n<script>window.bad=true</script>"
        )
        expect(page.locator("#save-status")).to_have_text("Saved on this computer")
        page.locator("#preview-tab").click()
        assert page.evaluate("window.bad") is None
        with page.expect_download() as download:
            page.locator("#export").click()
        download.value.save_as("artifacts/browser-export.md")
        assert (
            "A locally saved transcript."
            in Path("artifacts/browser-export.md").read_text()
        )
        preserved = page.locator("#editor").input_value()
        selected_file = page.locator("#file-title").inner_text()
        page.locator("#visual-tool").click()
        page.locator("#new").click()
        expect(page.locator("#document-area")).to_be_visible()
        expect(page.locator("#editor")).to_have_value(preserved)
        expect(page.locator("#file-title")).to_have_text(selected_file)
        page.screenshot(path="artifacts/editor.png", full_page=True)
        page.reload()
        page.locator("#visual-tool").click()
        expect(page.locator("#visual-workspace")).to_be_visible()
        page.locator(".library-item", has_text="smoke").first.click()
        expect(page.locator(".workspace-content")).to_be_visible()
        expect(page.locator("#editor")).to_have_value(
            re.compile(r"A locally saved transcript\.", re.DOTALL)
        )
        page.on("dialog", lambda dialog: dialog.accept())
        page.locator("#delete").click()
        expect(page.locator("#document-area")).to_be_hidden()
        assert not errors, errors
        # Exercise first-run UI without changing the user's installed model.
        page.route(
            "**/api/status",
            lambda route: route.fulfill(
                json={
                    "model_ready": False,
                    "model": "Whisper large-v3",
                    "engine": "MLX · Apple GPU",
                    "ffmpeg": True,
                    "download": {"status": "idle", "error": None},
                    "max_upload_mb": 2048,
                    "autosave_directory": "~/.local/share/kiroku/transcripts",
                }
            ),
        )
        page.reload()
        page.locator("#download-model").wait_for(state="visible")
        assert page.locator("#transcribe").is_disabled()
        page.screenshot(path="artifacts/model-setup.png", full_page=True)
        browser.close()
        print(
            "Video upload, inference, autosave, safe preview, download, reload, deletion, and missing-model setup passed."
        )


if __name__ == "__main__":
    main()
