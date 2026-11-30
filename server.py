"""Web server: JSON API + the landing page and dashboard.   Run: python server.py"""
from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from core import model_lab, service
from core.scenario import Scenario
from core.trace import build_trace

WEB = Path(__file__).parent / "web"
app = FastAPI(title="Epidemic Containment & Vaccine Logistics Optimizer")


def _network(payload: dict):
    try:
        return service.network_from_payload(payload)
    except KeyError as e:
        raise HTTPException(404, f"Unknown dataset {e}")
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/datasets")
def datasets():
    return service.list_datasets()


@app.post("/api/network")
def network(payload: dict = Body(default={})):
    net = _network(payload)
    return {"network": service.network_view(net), "default_seed": service.default_seed(net)}


@app.post("/api/run")
def run(payload: dict = Body(default={})):
    net = _network(payload)
    try:
        sc = Scenario.from_dict(payload.get("scenario"))
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Bad scenario: {e}")
    return service.run(net, sc)


def _scenario(payload: dict) -> Scenario:
    try:
        return Scenario.from_dict(payload.get("scenario"))
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Bad scenario: {e}")


@app.post("/api/model")
def model(payload: dict = Body(default={})):
    net, sc = _network(payload), _scenario(payload)
    try:
        return model_lab.analyse(net, sc, payload.get("model") or {})
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/calibrate")
def calibrate(payload: dict = Body(default={})):
    net, sc = _network(payload), _scenario(payload)
    try:
        return model_lab.calibrate(net, sc, payload)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/lab")
def lab(payload: dict = Body(default={})):
    net = _network(payload)
    try:
        return service.lab(net, payload.get("lab") or {})
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/trace")
def trace(payload: dict = Body(default={})):
    net = _network(payload)
    try:
        return build_trace(net, str(payload.get("algorithm", "bfs")), payload.get("start"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/benchmark")
def benchmark(payload: dict = Body(default={})):
    try:
        return service.benchmark(payload.get("sizes"))
    except ValueError as e:
        raise HTTPException(400, str(e))


# HEAD is allowed so uptime checks and `curl -I` get 200 instead of 405
@app.api_route("/", methods=["GET", "HEAD"])
def landing():
    return FileResponse(WEB / "index.html")


@app.api_route("/app", methods=["GET", "HEAD"])
def dashboard():
    return FileResponse(WEB / "app.html")


# browsers request /favicon.ico on their own; serve the same icon the pages embed
FAVICON = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
           "<rect width='32' height='32' rx='6' fill='#1f4e8c'/></svg>")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(FAVICON, media_type="image/svg+xml")


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def no_cache_static(request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/static") or request.url.path in ("/", "/app"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(Exception)
async def unhandled(_, exc: Exception):
    return JSONResponse({"detail": f"{type(exc).__name__}: {exc}"}, status_code=500)


if __name__ == "__main__":
    import os

    import uvicorn
    # HOST=0.0.0.0 is needed inside Docker; the default keeps the server private to this machine
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
