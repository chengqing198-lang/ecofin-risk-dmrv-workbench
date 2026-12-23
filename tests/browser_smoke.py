import json
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as play:
    browser = play.chromium.launch(
        headless=True,
        args=[
            "--disable-background-networking",
            "--no-first-run",
            "--disable-breakpad",
            "--disable-crash-reporter",
        ],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 980})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(3500)
    page.goto(Path("docs/index.html").resolve().as_uri())
    for tab, size in [("carbon", 4), ("hydro-ep", 3), ("credit-risk", 3)]:
        page.click(f'[data-tab="{tab}"]')
        page.wait_for_selector(f'[data-tab="{tab}"][aria-pressed=true]')
        page.wait_for_selector(".kpis")
        for n in range(size):
            page.select_option("#preset", index=n)
            assert not page.is_visible("#error"), page.inner_text("#error")
            assert "NaN" not in page.inner_text("#results")
        if tab == "carbon":
            page.click("#optimize")
            assert page.input_value("#plots") != "4"
            page.locator("circle[data-plots]").first.click()
            assert page.input_value("#plots") == "0"
            page.click("#reset")
            page.click("summary")
            page.fill("#polygon", "{}")
            page.click("#apply")
            assert page.is_disabled("#export")
            page.fill(
                "#polygon",
                json.dumps(
                    {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]],
                    }
                ),
            )
            page.click("#apply")
            assert abs(float(page.input_value("#area_ha")) - 1236371.8) < 1
            page.click("#corsia")
            assert page.locator(".kpis strong").first.inner_text() == "0"
            page.click("#ca")
            assert page.locator(".kpis strong").first.inner_text() != "0"
        if tab == "hydro-ep":
            prev = page.inner_text("#results")
            page.fill("#attachment", "0")
            assert prev != page.inner_text("#results")
        if tab == "credit-risk":
            page.fill("#assets", "0")
            assert page.is_disabled("#export")
            page.fill("#assets", "650000000")
        with page.expect_download() as event:
            page.click("#export")
        report = json.loads(event.value.path().read_bytes())
        assert report["model"] == tab
        for width in [360, 390, 768, 1024, 1440]:
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (
                tab,
                width,
            )
    assert not errors, errors
    browser.close()
