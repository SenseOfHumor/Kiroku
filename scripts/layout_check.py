"""Browser check for compact layout, clipboard, and independent pane scroll."""

import re
import uuid

import httpx
from playwright.sync_api import expect, sync_playwright


def contrast(foreground: str, background: str) -> float:
    def luminance(color):
        channels = [int(v) / 255 for v in re.findall(r"\d+", color)[:3]]
        linear = [
            v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
            for v in channels
        ]
        return sum(
            v * weight
            for v, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True)
        )

    light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def main():
    id = str(uuid.uuid4())
    markdown = "# Clipboard check\n\n" + (
        "A clean transcript with all the words intact.\n\n" * 120
    )
    api = httpx.Client(base_url="http://127.0.0.1:8765")
    api.put(
        "/api/documents/" + id, json={"title": "Clipboard check", "markdown": markdown}
    ).raise_for_status()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            context = b.new_context(
                permissions=["clipboard-read", "clipboard-write"],
                viewport={"width": 1366, "height": 768},
            )
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto("http://127.0.0.1:8765")
            page.locator(".library-item", has_text="Clipboard check").click()
            expect(page.locator("#editor")).to_have_value(markdown)
            primary = page.locator("#transcribe")
            primary.evaluate("el => el.disabled = false")
            for state in ("default", "hover"):
                if state == "hover":
                    primary.hover()
                colors = primary.evaluate(
                    "el => { const s=getComputedStyle(el); return [s.color,s.backgroundColor]; }"
                )
                ratio = contrast(*colors)
                assert ratio >= 4.5, (state, colors, ratio)
                print(f"Primary {state} contrast: {ratio:.2f}:1")
            primary.evaluate("el => el.disabled = true")
            page.locator("#copy").click()
            assert page.evaluate("navigator.clipboard.readText()") == markdown
            expect(page.locator("#copy")).to_have_text("Copied!")
            for width, height in [
                (1366, 768),
                (1280, 720),
                (1440, 900),
                (1024, 768),
                (1920, 1080),
            ]:
                page.set_viewport_size({"width": width, "height": height})
                dimensions = page.evaluate(
                    '({h:innerHeight, w:innerWidth, page:document.documentElement.scrollHeight, wide:document.documentElement.scrollWidth, inner:document.getElementById("preview").scrollHeight, box:document.getElementById("preview").clientHeight})'
                )
                assert dimensions["page"] <= height, (width, height, dimensions)
                assert dimensions["wide"] <= width, (width, height, dimensions)
                assert dimensions["inner"] > dimensions["box"]
                for selector in ["#copy", "#save", "#export", "#transcribe"]:
                    expect(page.locator(selector)).to_be_in_viewport()
                print("Viewport fits:", width, height)
            page.set_viewport_size({"width": 1366, "height": 768})
            page.screenshot(path="artifacts/compact-transcript.png", full_page=True)
            page.evaluate(
                '() => { navigator.clipboard.writeText = async () => { throw new Error("blocked"); }; }'
            )
            page.locator("#copy").click()
            expect(page.locator("#editor")).to_be_visible()
            assert page.locator("#editor").evaluate(
                "(el) => el.selectionEnd-el.selectionStart"
            ) == len(markdown)
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path="artifacts/compact-mobile.png", full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            assert api.post("/api/activity").status_code == 204
            b.close()
    finally:
        api.delete("/api/documents/" + id)
        api.close()
    print(
        "Compact desktop, mobile, copy, fallback selection and activity endpoint passed."
    )


if __name__ == "__main__":
    main()
