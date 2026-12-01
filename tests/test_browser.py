"""Browser smoke tests: start the real server, open every tab in headless Chromium, and fail on
any JavaScript error. Needs Playwright (`pip install playwright && playwright install chromium`);
skipped when it isn't installed, so they run in CI's "browser" job rather than on every machine."""
import socket
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")

TABS = ["overview", "plan", "spread", "alloc", "logi", "contain", "lab", "risk", "scen", "viz"]
# map tiles and the Leaflet CDN come from the internet; their failures are not app errors
IGNORED = ("tile.openstreetmap.org", "unpkg.com", "net::ERR_", "favicon")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    import os
    os.environ["EPIROUTE_DB"] = str(tmp_path_factory.mktemp("db") / "scenarios.db")
    from server import app
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def errors():
    return []


@pytest.fixture
def page(base_url, errors):
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1400, "height": 900})
        pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        pg.on("console", lambda m: m.type == "error" and not any(x in m.text for x in IGNORED)
              and errors.append(f"console: {m.text}"))
        yield pg
        browser.close()


def wait_ready(page):
    # app.js declares `const S` at top level, which is a global binding but NOT a property of
    # window, so test for `S` itself rather than `window.S`
    page.wait_for_function("() => typeof S !== 'undefined' && S.data && document.querySelector('#run')"
                           " && !document.querySelector('#run').disabled", timeout=60_000)


def test_every_tab_renders_without_errors(page, errors, base_url):
    page.goto(f"{base_url}/app")
    wait_ready(page)
    for tab in TABS:
        page.click(f".tab[data-v={tab}]")
        page.wait_for_timeout(2500 if tab in ("lab", "risk") else 800)
        text = page.inner_text(f"#view-{tab}")
        assert len(text) > 50, f"{tab} tab is empty"
        assert "undefined" not in text and "NaN" not in text, f"{tab} tab shows undefined/NaN"
    assert errors == []


def test_visualizer_steps_and_scenarios_compare(page, errors, base_url):
    page.goto(f"{base_url}/app")
    wait_ready(page)
    page.click(".tab[data-v=viz]")
    page.wait_for_selector("#vizStage svg")
    page.click("#vizNext")
    assert page.inner_text("#vizCount").startswith("Step 2")
    page.click(".tab[data-v=scen]")
    for name in ("one", "two"):
        page.fill("#scnName", name)
        page.click("#scnSave")
        page.wait_for_function(f"() => document.querySelectorAll('#scnList tbody tr').length >= {1 if name == 'one' else 2}",
                               timeout=60_000)
    for box in page.query_selector_all("#scnList [data-pick]"):
        box.check()
    page.click("#scnCompare")
    page.wait_for_selector("#scnCmp table")
    assert errors == []


def test_language_theme_and_report(page, errors, base_url):
    page.goto(f"{base_url}/app")
    wait_ready(page)
    page.select_option("#lang", "hi")
    assert page.inner_text(".tab[data-v=overview]") == "अवलोकन"
    page.click("#themeBtn")
    theme = page.evaluate("document.documentElement.dataset.theme")
    page.click("#themeBtn")
    assert page.evaluate("document.documentElement.dataset.theme") != theme
    page.evaluate("localStorage.setItem('epiroute_report', JSON.stringify({dataset: 'small_city'}))")
    page.goto(f"{base_url}/report")
    page.wait_for_selector("#sheet h2", timeout=60_000)
    assert page.locator(".sheet h2").count() == 5
    assert errors == []


def test_phone_width_has_no_sideways_scroll(base_url):
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 375, "height": 812})
        pg.goto(f"{base_url}/app")
        wait_ready(pg)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 376
        browser.close()


def test_csv_import_with_district_column(page, errors, base_url):
    # "district" is a supported alias for the name column; the old file detection mistook any
    # header containing "dist" for roads.csv and rejected the pair
    page.goto(f"{base_url}/app")
    wait_ready(page)
    areas = b"id,district,population,risk,lon,lat,warehouse\nP,Pune,100000,0.4,73.86,18.52,yes\nM,Mumbai,200000,0.8,72.88,19.08,\n"
    roads = b"from,to,distance_km,capacity\nP,M,150,50\n"
    page.set_input_files("#importFile", files=[
        {"name": "areas.csv", "mimeType": "text/csv", "buffer": areas},
        {"name": "roads.csv", "mimeType": "text/csv", "buffer": roads}])
    page.wait_for_function("() => typeof S !== 'undefined' && S.data && S.data.areas.length === 2", timeout=60_000)
    assert page.eval_on_selector("#dataset", "el => el.selectedOptions[0].textContent").startswith("Imported")
    assert errors == []
