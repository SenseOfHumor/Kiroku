"""Opt-in browser + installed-model integration check (no model downloads)."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:8765/#visual")
        expect(page.locator("#visual-workspace")).to_be_visible()
        probes = []
        page.route("**/api/visual/probe", lambda route: probes.append(route))
        page.locator("#visual-file").set_input_files(
            {"name": "first.mp4", "mimeType": "video/mp4", "buffer": b"fixture"}
        )
        expect(page.locator("#visual-file")).to_be_disabled()
        page.evaluate(
            """()=>{const transfer=new DataTransfer();transfer.items.add(new File(['fixture'],'second.mp4',{type:'video/mp4'}));document.getElementById('visual-drop').dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true}));}"""
        )
        expect(page.locator("#visual-filename")).to_have_text("first.mp4")
        assert len(probes) == 1
        probes[0].fulfill(
            json={
                "width": 160,
                "height": 120,
                "duration_us": 1000000,
                "audio_tracks": [],
            }
        )
        expect(page.locator("#visual-file")).to_be_enabled()
        page.unroute("**/api/visual/probe")
        page.locator("#visual-file").set_input_files("artifacts/smoke.mp4")
        expect(page.locator("#visual-start")).to_be_enabled(timeout=30000)
        page.locator("#visual-advanced-tab").click()
        page.locator("#visual-threshold").fill("0.2")
        page.locator("#visual-basic-tab").click()
        expect(page.locator("#visual-threshold")).to_be_hidden()
        page.locator("#visual-advanced-tab").click()
        expect(page.locator("#visual-threshold")).to_have_value("0.2")
        page.locator("#visual-threshold").fill("0.18")
        page.locator("#visual-audio").check()
        page.locator("#visual-start").click()
        expect(page.locator("#visual-status")).to_have_text(
            "Ready · saved on this computer.", timeout=180000
        )
        assert page.locator(".frame-tile").count() > 0
        assert page.locator("#visual-results").evaluate(
            "el=>el.scrollHeight<=el.clientHeight"
        )
        assert page.locator(".frame-tile").evaluate_all(
            "tiles=>tiles.every(tile=>{const r=tile.getBoundingClientRect();return r.width>0&&r.height>0})"
        )
        page.locator("#selected-open").click()
        expect(page.locator("#frame-detail")).to_be_visible()
        assert page.locator("#frame-detail-content img").count() == 1
        page.keyboard.press("Escape")
        expect(page.locator("#frame-detail")).to_be_hidden()
        assert "application" in page.locator("#visual-results").inner_text().lower()
        job_id = page.evaluate("localStorage.getItem('kiroku-visual-job')")
        job = page.request.get("http://127.0.0.1:8765/api/visual/jobs/" + job_id).json()
        Path("artifacts/visual-real-result.json").write_text(json.dumps(job, indent=2))
        print(json.dumps(job["manifest"]["processing"], indent=2))
        page.locator("#visual-search").fill("nothing-matches-this-phrase")
        expect(page.locator("#selected-text")).to_have_text("No matching spoken words.")
        page.locator("#visual-search").fill("")
        page.locator("#visual-export-audio").check()
        for kind in ("html", "markdown", "json"):
            with page.expect_download() as download:
                page.locator("#visual-export-kind").select_option(kind)
                page.locator("#visual-download").click()
            download.value.save_as(
                "artifacts/visual-export-"
                + kind
                + (".html" if kind == "html" else ".zip")
            )
        # Self-contained HTML loads offline, with no server asset requests.
        offline = browser.new_page()
        offline.goto(Path("artifacts/visual-export-html.html").resolve().as_uri())
        assert offline.locator("img").evaluate_all(
            "(images)=>images.every(i=>i.complete&&i.naturalWidth>0)"
        )
        assert offline.locator("audio").count() == 1
        offline.wait_for_function("() => document.querySelector('audio').readyState>=2")
        assert offline.locator("audio").evaluate(
            "a=>a.src.startsWith('data:audio/wav;base64,')"
        )
        offline.locator("[data-audio-start]").first.click()
        offline.wait_for_function(
            "() => !document.querySelector('audio').paused && document.querySelector('audio').currentTime>.1"
        )
        offline.locator("audio").evaluate("a=>a.currentTime=2")
        offline.wait_for_function(
            "() => document.querySelector('audio').currentTime>2.1"
        )
        offline.locator("audio").evaluate("a=>a.pause()")
        offline.locator("#search").fill("nothing-matches-this-phrase")
        assert offline.locator(".segment:visible").count() == 0
        offline.locator("#search").fill("")
        assert offline.locator(".segment:visible").count() > 0
        assert offline.locator("nav a").count() > 0
        offline.close()
        page.reload()
        expect(page.locator(".frame-tile").first).to_be_visible()
        for width, height in ((1366, 768), (1280, 720), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                width
            )
            if width > 900:
                assert page.locator("#visual-audio").evaluate(
                    "el=>el.getBoundingClientRect().bottom<=el.closest('.options').getBoundingClientRect().bottom+1"
                )
                page.wait_for_function(
                    "() => {const el=document.getElementById('visual-results');return el.scrollHeight<=el.clientHeight}"
                )
                assert page.evaluate(
                    "document.documentElement.scrollHeight<=innerHeight"
                ), width
        page.set_viewport_size({"width": 1366, "height": 768})
        expect(page.locator("#selected-announcement")).to_contain_text("Frame 1")
        page.once("dialog", lambda dialog: dialog.dismiss())
        page.locator("#visual-delete").click()
        assert (
            page.request.get("http://127.0.0.1:8765/api/visual/jobs/" + job_id).status
            == 200
        )
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#visual-delete").click()
        expect(page.locator("#visual-results")).to_have_text(
            "Visual transcript deleted."
        )
        expect(page.locator("#visual-player")).to_be_hidden()
        assert (
            page.request.get("http://127.0.0.1:8765/api/visual/jobs/" + job_id).status
            == 404
        )
        page.locator("#new").click()
        expect(page.locator(".workspace-content")).to_be_visible()
        expect(page.locator("#visual-workspace")).to_be_hidden()
        assert not errors, errors
        print(
            "Real ASR, visual viewer, search, offline HTML/audio, all exports, reload, desktop/mobile sizing and audio navigation passed."
        )
        browser.close()


if __name__ == "__main__":
    main()
