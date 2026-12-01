# Architecture

EpiRoute is a Python package (`core/`) with a thin FastAPI web layer (`server.py`) and a plain
JavaScript front end (`web/`). Every algorithm is written by hand in `core/`; numpy is only used for
array arithmetic in the epidemic simulator.

## System overview

```mermaid
flowchart LR
    subgraph Browser["Browser (web/)"]
        UI["Planner UI<br/>app.js · map.js · charts.js"]
        TABS["Tabs: Algorithms · Risk & capacity<br/>Scenarios · Visualizer"]
        REP["Printable report<br/>report.html"]
    end
    subgraph Server["FastAPI (server.py)"]
        API["JSON API<br/>/api/run · /api/model · /api/lab<br/>/api/trace · /api/scenarios · /api/import/csv"]
        CACHE["LRU result cache<br/>core/cache.py"]
    end
    subgraph Core["core/ (pure Python + numpy)"]
        SVC["service.py · model_lab.py<br/>lab_planning.py · trace.py"]
        ALG["Algorithms<br/>graphs · flows · DP · greedy<br/>backtracking · routing · NP-hard"]
        SIM["SEIR simulator<br/>epidemic.py"]
    end
    DATA[("data/*.json<br/>datasets")]
    DB[("instance/scenarios.db<br/>SQLite")]
    UI --> API
    TABS --> API
    REP --> API
    API --> CACHE --> SVC
    SVC --> ALG
    SVC --> SIM
    SVC --> DATA
    API --> DB
```

## What happens when you press "Run analysis"

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as server.py
    participant C as LRU cache
    participant V as service.run
    B->>S: POST /api/run {dataset, scenario}
    S->>S: validate network (no negative roads, populations > 0, ...) and clamp scenario
    S->>C: key = JSON(network, scenario)
    alt seen before
        C-->>S: cached result (5–40 ms)
    else new request
        C->>V: run(network, scenario)
        V->>V: build SEIR model + delivery profile (Dijkstra, widest path)
        loop 5 policies
            V->>V: allocate doses (baseline rule or CELF optimizer)
            V->>V: route deliveries (min-cost flow phases)
            V->>V: simulate outbreak with that schedule
        end
        V->>V: spread (BFS, Dijkstra ETA, DFS), action plan, cordon (min cut), insights
        V-->>C: result (~200–350 ms)
    end
    S-->>B: JSON → maps, charts, tables
```

## The planning pipeline

```mermaid
flowchart TD
    N["Road network + scenario"] --> M["Model the outbreak<br/>SEIR on the graph · gravity mobility"]
    M --> F["Forecast arrival<br/>BFS waves · Dijkstra ETA · DFS clusters"]
    M --> O["Optimize allocation<br/>CELF lazy greedy + exchange search"]
    O --> R["Route deliveries<br/>min-cost flow phases · Dijkstra lag"]
    R --> S["Simulate the campaign<br/>same outbreak for every policy"]
    M --> C["Contain<br/>max-flow / min-cut cordon"]
    S --> P["Action plan · KPIs · insights"]
    C --> P
    S --> X["Risk & capacity<br/>Monte Carlo · hospitals · groups · vaccines · supply"]
```

## Module map

| Layer | Module | Responsibility |
|---|---|---|
| Data | `models.py` | `Area`, `Road`, `Network` (adjacency list), JSON I/O, knapsack `Item`, `AllocationResult` |
| | `scenario.py` | Scenario parameters with validation and clamping |
| | `generator.py`, `data/build_datasets.py` | Random networks; bundled datasets (estimated roads by k-nearest + Kruskal) |
| | `csv_import.py` | Spreadsheet import/export with line-numbered errors |
| Simulation | `epidemic.py` | Batched metapopulation SEIR; optional Monte Carlo parameters, binomial noise, second doses |
| | `uncertainty.py`, `hospital.py`, `groups.py`, `vaccines.py`, `calibration.py` | Risk & capacity analyses |
| Optimization | `optimizer.py` | Baseline policies; CELF lazy greedy + exchange local search |
| | `logistics.py`, `mincost_flow.py`, `shortest_path.py` | Delivery campaign: min-cost flow phases, Dijkstra, widest path, optional factory level |
| | `containment.py`, `max_flow.py` | Arrival forecast; cordon by min cut |
| Classic algorithms | `traversal.py`, `greedy.py`, `knapsack_dp.py`, `backtracking.py`, `divide_conquer.py`, `np_complete.py`, `graph_structure.py`, `routing.py`, `facility.py`, `assignment.py`, `scheduling.py` | See [ALGORITHMS.md](ALGORITHMS.md) |
| Glue | `service.py` | Main run: policies, spread, action plan, containment, insights |
| | `lab_planning.py`, `model_lab.py`, `trace.py`, `benchmark.py` | Algorithm lab, risk tab, visualizer frames, timing |
| | `scenario_store.py`, `cache.py` | Saved scenarios (SQLite); LRU result cache |
| Web | `server.py` | Validation, endpoints, error mapping (400 vs 500), static files |
| | `web/js/*.js` | `app.js` (tabs, maps, charts), `visualizer.js`, `risk.js`, `scenarios.js`, `i18n.js`, `report.js` |

## Data model

```mermaid
classDiagram
    class Network {
        areas : map of id to Area
        roads : list of Road
        warehouses : list of ids
        geo : bool
        adj : adjacency list
    }
    class Area {
        id, name
        population : int
        risk : 0 to 1
        doses_required : thousands
        x, y : lon, lat when geo
        priority : population x risk
    }
    class Road {
        u, v : area ids
        distance_km
        capacity : thousand doses per day
    }
    class Scenario {
        seeds, r0, mobility, horizon
        budget_pct, efficacy, max_coverage
        admin_rate, speed_kmpd, closure_day
    }
    Network "1" o-- "*" Area
    Network "1" o-- "*" Road
```

## Quality gates

- **CI** (GitHub Actions, every pull request): ruff lint; 498 tests on Python 3.11 and 3.13; a Docker
  build that starts the container and calls the API; Playwright browser smoke tests.
- **Branch protection**: `main` only changes through pull requests whose CI passes.
- **Tests** combine hand-made cases, brute-force comparisons on random inputs, property-based tests
  (Hypothesis), API tests, and browser tests. See the testing section of [REPORT.md](REPORT.md).
