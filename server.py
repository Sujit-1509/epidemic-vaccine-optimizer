"""Web server: JSON API + the landing page and dashboard.   Run: python server.py"""
from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from core import service
from core.scenario import Scenario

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


@app.post("/api/lab")
def lab(payload: dict = Body(default={})):
    return service.lab(_network(payload), payload.get("lab") or {})


@app.post("/api/benchmark")
def benchmark(payload: dict = Body(default={})):
    return service.benchmark(payload.get("sizes"))


@app.get("/")
def landing():
    return FileResponse(WEB / "index.html")


@app.get("/app")
def dashboard():
    return FileResponse(WEB / "app.html")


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
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
