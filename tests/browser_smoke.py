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
    for tab, size in [
        ("carbon", 4),
        ("hydro-ep", 3),
        ("credit-risk", 3),
        ("historical-backtest", 3),
    ]:
        page.click(f'[data-tab="{tab}"]')
        page.wait_for_selector(f'[data-tab="{tab}"][aria-pressed=true]')
        page.wait_for_selector(".kpis")
        for n in range(size):
            page.select_option(
                "#preset", label=page.locator("#preset option").nth(n).inner_text()
            )
            assert not page.is_visible("#error"), page.inner_text("#error")
            assert "NaN" not in page.inner_text("#results")
            if tab == "historical-backtest":
                assert page.locator("#results svg.chart").count() == 2
                assert "Residual Basis Risk & Evidence Boundary" in page.inner_text(
                    ".replay-boundary"
                )
                assert ["ACR260", "Shasta", "VCS844"][n] in page.inner_text("#results")
                for width in [360, 390, 768, 1024, 1440]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert (
                        page.evaluate("document.documentElement.scrollWidth") <= width
                    )
                control = [
                    "fire_frequency_multiplier",
                    "meter_tolerance_pct",
                    "plantation_contamination_pct",
                ][n]
                page.locator("#" + control).press("End")
                assert ["14,502,980", "0 / 12", "11 / 11"][n] in page.inner_text(
                    "#results"
                )
                if n == 1:
                    page.check("#dual_chloride_trigger")
                    assert "0 / 3" in page.inner_text("#results")
                if n == 2:
                    page.select_option("#calibration_mode", "uncalibrated_gedi")
                    assert "65.34%" in page.inner_text("#results")
                with page.expect_download() as export:
                    page.click("#export")
                replay = json.loads(export.value.path().read_bytes())
                assert (
                    replay["inputs"]["case"]
                    == replay["results"]["case"]
                    == ["carb_2020_2021", "water_oot_2022", "eudr_vm0047"][n]
                )
                assert replay["inputs"][control] == [4, 5, 50][n]
                page.click("#reset")
                assert ["884,411", "9 / 12", "9 / 11"][n] in page.inner_text("#results")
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
        assert report["version"] == "1.1.0"
        for width in [360, 390, 768, 1024, 1440]:
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (
                tab,
                width,
            )
    assert not errors, errors
    browser.close()
