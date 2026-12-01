from fastapi.testclient import TestClient

from server import app

client = TestClient(app)


def test_pages_answer_get_and_head():
    for path in ("/", "/app"):
        assert client.get(path).status_code == 200
        assert client.head(path).status_code == 200


def test_favicon_served():
    res = client.get("/favicon.ico")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/svg+xml")


def test_static_assets_load():
    for path in ("/static/css/style.css", "/static/js/app.js", "/static/js/map.js", "/static/js/visualizer.js", "/static/js/risk.js",
                 "/static/js/scenarios.js", "/static/js/i18n.js", "/static/js/report.js"):
        assert client.get(path).status_code == 200
