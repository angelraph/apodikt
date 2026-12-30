"""Draw the README pictures: python docs/source/draw.py (needs playwright, Chrome and site/node_modules)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1400, "height": 1400}, device_scale_factor=2)
    page.goto((here / "diagrams.html").as_uri())
    page.evaluate("document.fonts.ready.then(() => 0)")
    for theme in ("light", "dark"):
        page.evaluate("t => { document.documentElement.className = t }", theme)
        for name in ("architecture", "round"):
            page.locator(f"#{name}").screenshot(path=here.parent / "images" / f"{name}-{theme}.png", omit_background=True)
    browser.close()
