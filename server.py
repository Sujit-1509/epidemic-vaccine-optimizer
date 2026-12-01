"""Web server: JSON API + the landing page and dashboard.   Run: python server.py"""
from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from core import csv_import, hospital_portal, model_lab, scenario_store, service
from core.cache import LRUCache
from core.scenario import Scenario
from core.trace import build_trace

WEB = Path(__file__).parent / "web"
app = FastAPI(title="Epidemic Containment & Vaccine Logistics Optimizer")
# results depend only on the (validated) request, so repeats - report page, saved scenario, tab
# revisits - are served from memory. The timing benchmark is never cached.
RESULTS = LRUCache(maxsize=32)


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
    key = RESULTS.key("run", net.to_dict(), sc.__dict__)
    return RESULTS.get_or_compute(key, lambda: service.run(net, sc))


def _scenario(payload: dict) -> Scenario:
    try:
        return Scenario.from_dict(payload.get("scenario"))
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Bad scenario: {e}")


@app.post("/api/model")
def model(payload: dict = Body(default={})):
    net, sc = _network(payload), _scenario(payload)
    try:
        params = payload.get("model") or {}
        key = RESULTS.key("model", net.to_dict(), sc.__dict__, params)
        return RESULTS.get_or_compute(key, lambda: model_lab.analyse(net, sc, params))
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
        params = payload.get("lab") or {}
        return RESULTS.get_or_compute(RESULTS.key("lab", net.to_dict(), params), lambda: service.lab(net, params))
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


@app.get("/api/hospital/accounts")
def hospital_accounts():
    return {"accounts": hospital_portal.list_accounts(), "registry": hospital_portal.registry_summary()}


@app.post("/api/hospital/login")
def hospital_login(payload: dict = Body(default={})):
    try:
        return hospital_portal.login(payload.get("hospital_id", ""), payload.get("pin", ""))
    except ValueError as e:
        raise HTTPException(401, str(e))


@app.post("/api/hospital/register")
def hospital_register(payload: dict = Body(default={})):
    try:
        return hospital_portal.register(payload.get("hospital_id", ""), payload.get("pin", ""), payload.get("name", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/hospital/submit")
def hospital_submit(payload: dict = Body(default={}), x_hospital_token: str | None = Header(default=None)):
    try:
        res = hospital_portal.submit_hospital_data(x_hospital_token, payload)
        RESULTS.clear()
        return res
    except PermissionError as e:
        raise HTTPException(401, str(e))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


# HEAD is allowed so uptime checks and `curl -I` get 200 instead of 405
# ------------------------------------------------------------------ saved scenarios
def _store(fn, *args):
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(404, "No saved scenario with that id")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/scenarios")
def scenarios_list():
    return scenario_store.list_all()


@app.post("/api/scenarios")
def scenarios_save(payload: dict = Body(default={})):
    request = payload.get("request") or {}
    if not isinstance(request, dict):
        raise HTTPException(400, "request must be an object")
    request = {k: request[k] for k in ("dataset", "network", "generate", "scenario") if k in request}
    _store(scenario_store.check_name, payload.get("name", ""))   # before the analysis, not after
    result = run(dict(request))
    return _store(scenario_store.save, payload.get("name", ""), request, result)


@app.get("/api/scenarios/compare")
def scenarios_compare(ids: str = ""):
    try:
        id_list = [int(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(400, "ids must be a comma-separated list of numbers")
    return _store(scenario_store.compare, id_list)


@app.get("/api/scenarios/{sid}")
def scenarios_get(sid: int):
    return _store(scenario_store.get, sid)


@app.delete("/api/scenarios/{sid}")
def scenarios_delete(sid: int):
    _store(scenario_store.delete, sid)
    return {"deleted": sid}


# ------------------------------------------------------------------ spreadsheet import / export
@app.post("/api/import/csv")
def import_csv(payload: dict = Body(default={})):
    try:
        net = csv_import.parse(str(payload.get("areas_csv") or ""), str(payload.get("roads_csv") or ""),
                               str(payload.get("name") or "Imported network")[:80])
        service.validate_network(net)
    except csv_import.CSVImportError as e:
        return JSONResponse({"detail": str(e), "errors": e.errors}, status_code=400)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if len(net.areas) > service.MAX_AREAS or len(net.roads) > service.MAX_ROADS:
        raise HTTPException(400, f"Networks are limited to {service.MAX_AREAS} areas and {service.MAX_ROADS} roads")
    return {"network": net.to_dict()}


@app.post("/api/export/csv")
def export_csv(payload: dict = Body(default={})):
    return csv_import.to_csv(_network(payload))


@app.api_route("/", methods=["GET", "HEAD"])
def landing():
    return FileResponse(WEB / "index.html")


@app.api_route("/app", methods=["GET", "HEAD"])
def dashboard():
    return FileResponse(WEB / "app.html")


@app.api_route("/report", methods=["GET", "HEAD"])
def report():
    return FileResponse(WEB / "report.html")


@app.api_route("/hospital", methods=["GET", "HEAD"])
def hospital_page():
    return FileResponse(WEB / "hospital.html")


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
    if request.url.path.startswith("/static") or request.url.path in ("/", "/app", "/report", "/hospital"):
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
