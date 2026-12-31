"""Open the enriched observable in the web interface and take pictures of it."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

observable = Path("e2e/log/url-id.txt").read_text()
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1500, "height": 2000})
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto("http://localhost:8080/dashboard")
    page.locator("input[name=email]").fill("admin@example.com")
    page.locator("input[name=password]").fill(os.environ["RUN_PASSWORD"])
    page.keyboard.press("Enter")
    page.wait_for_timeout(8000)
    base = f"http://localhost:8080/dashboard/observations/observables/{observable}"
    links = []
    for name in ("", "/files"):
        page.goto(base + name)
        page.wait_for_timeout(8000)
        links += page.eval_on_selector_all("a", "all => all.map(a => a.href)")
        if not name:
            assert page.get_by_text("Sign in to your account").first.is_visible()
        page.screenshot(
            path=f"e2e/log/page{name.replace('/', '-')}.png", full_page=True
        )
    outside = [url for url in asked if "tracker.png" in url]
    print("requests to the picture inside the page text:", outside)
    links = [
        url for url in links
        if url.split("/")[2:3] in (["login.example.com"], ["automatio-api"])
    ]
    print("links to the enriched address or inside it:", links)
    browser.close()
raise SystemExit(1 if outside or links else 0)
