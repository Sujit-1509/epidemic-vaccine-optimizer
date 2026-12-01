# EpiRoute: Epidemic Containment & Vaccine Logistics Optimizer

[![CI](https://github.com/Sujit-1509/epidemic-vaccine-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/Sujit-1509/epidemic-vaccine-optimizer/actions/workflows/ci.yml)

A Design and Analysis of Algorithms (DAA) project. An outbreak spreads along a road network; vaccines
travel along the same roads under capacity limits. EpiRoute simulates the outbreak, decides where each dose
prevents the most infections, routes the doses through the roads, and finds the cheapest lockdown boundary.
All algorithms are implemented by hand in `core/` (numpy is used only for array arithmetic in the simulator).

> Educational decision-support model. Results need validation before any real public-health use.

**Submission pack:** [report](docs/REPORT.md) · [algorithms with complexity and proofs](docs/ALGORITHMS.md) · [architecture](docs/ARCHITECTURE.md) · [results](docs/RESULTS.md) · [slides](docs/SLIDES.md) · [viva questions](docs/VIVA.md)

## Run

Requires Python 3.11 or newer.

```bash
pip install -r requirements-dev.txt   # app + test/lint tools (requirements.txt alone is enough to run the app)
python server.py              # landing page http://127.0.0.1:8000  ·  dashboard http://127.0.0.1:8000/app
python -m pytest              # tests
ruff check .                  # lint
python -m pytest tests/test_browser.py   # browser smoke tests (needs: pip install playwright && playwright install chromium)
python -m core.benchmark      # timing table in the terminal
```

Or with Docker:

```bash
docker build -t epiroute .
docker run -p 8000:8000 epiroute
```

## Contributing

`main` is protected: open a pull request from a branch, and it can be merged once the CI checks (lint, tests on
Python 3.11 and 3.13, Docker build) pass. Run `ruff check .` and `python -m pytest` locally first.

## What it does (and why it is more than a static ranking)

| Stage | Question | Algorithm(s) | File |
|---|---|---|---|
| Model | How does the outbreak move between areas? | SEIR metapopulation on the road graph, gravity-style mobility, batched numpy simulation | `core/epidemic.py` |
| Predict | Which areas are hit, and when? | BFS (hop waves), multi-source Dijkstra on infection-delay weights, DFS (cut-off clusters, depot reachability) | `core/traversal.py`, `core/containment.py`, `core/shortest_path.py` |
| Optimize | Where should each dose go? | CELF lazy greedy over *simulated* infections avoided (max-heap) + exchange local search | `core/optimizer.py` |
| Route | How do doses physically reach clinics? | Min-cost flow (successive shortest paths / SPFA) in constant-rate phases, Dijkstra travel lag, widest-path capacity | `core/logistics.py`, `core/mincost_flow.py` |
| Contain | Which roads should close? | Max-flow / min-cut (Edmonds-Karp) with protection value vs closure cost; lockdown-timing sweep | `core/containment.py`, `core/max_flow.py` |
| Surveillance | Where do screening checkpoints go? | Vertex cover: exact brute force vs 2-approximation (NP-complete) | `core/np_complete.py` |
| Algorithm lab | How do the textbook algorithms compare on this data? | Greedy 0/1 and fractional, knapsack DP and FPTAS, backtracking + branch-and-bound, merge sort, recursive regional split, benchmark | `core/greedy.py`, `core/knapsack_dp.py`, `core/backtracking.py`, `core/divide_conquer.py`, `core/benchmark.py` |
| Network weak points | Which single road or area cuts the network if lost? Which roads form the cheapest backbone? How to stagger lockdowns? | Tarjan bridges and articulation points, Kruskal (union-find) and Prim MST, DSatur colouring vs exact | `core/graph_structure.py` |
| Truck routing | In what order should trucks visit clinics? | Held-Karp TSP (exact DP) vs nearest neighbour + 2-opt; Clarke-Wright vehicle routing | `core/routing.py` |
| Hubs and checkpoints | Where should k hubs or screening checkpoints go? | k-center farthest-first (2-approx) vs exact; greedy set cover vs exact | `core/facility.py` |
| Teams and expiry | Which team goes where? Which batches ship before they expire? | Hungarian method vs greedy; job sequencing with deadlines (union-find) vs EDF | `core/assignment.py`, `core/scheduling.py` |
| Uncertainty | How sure is each result? | Batched Monte Carlo over R0, disease periods and seed size, with binomial noise and common random numbers | `core/uncertainty.py` |
| Hospitals | Do beds run out, and can patients be moved? | Bed/ICU demand from the infection curve (sliding-window sum); max-flow patient transfers | `core/hospital.py` |
| Priority groups | Who should be vaccinated first? | Health workers / 60+ / others with exposure and fatality weights | `core/groups.py` |
| Vaccine products | Which vaccine protects most people? | Single vs two-dose, vial wastage, cold-chain transit limit, second doses in the simulator | `core/vaccines.py` |
| Calibration | Does the model fit real case data? | Golden-section search over R0 with a closed-form reporting rate; batched grid profile | `core/calibration.py` |
| Supply | How fast must the factory be? | Optional factory level in the min-cost-flow campaign (production rate, initial stock) | `core/logistics.py` |
| Visualizer | How does each algorithm actually work? | Step-by-step frames from the real BFS, Dijkstra, Kruskal, max-flow and knapsack code | `core/trace.py`, `web/js/visualizer.js` |

### Key modelling ideas

- **Doses are scored by simulation, not by a formula.** A dose in an area the virus reaches late, or one that arrives
  after the local peak, is worth less. Value falls as coverage rises (diminishing returns), so the optimizer
  spreads doses where they pay off most rather than piling them on the biggest or riskiest area.
- **Logistics are part of the objective.** Doses are applied only after they travel (Dijkstra lag), roads carry a
  limited volume per day (min-cost flow), clinics vaccinate a limited share of their population per day, and doses given to
  people who are already infected or immune are wasted.
- **Every policy is judged the same way:** same outbreak, same budget, same network, same routing engine. Only the
  allocation rule and urgency order differ (no vaccination, population share, highest risk, largest burden, optimizer).
- **The lockdown boundary is optimal for its cost model.** `tests/test_containment_api.py` checks the min cut
  against brute force over all cuts of a small graph.

## Planner UI

A light, report-style interface. Districts are drawn on a real map (Leaflet with OpenStreetMap tiles, needs internet;
datasets without coordinates fall back to a schematic network). The **Action plan** tab gives a prioritised dispatch
schedule (doses, route from depot, dispatch/first/last dose day, infection arrival, status) with CSV download and print.
**Import** loads your own network: a JSON file, or two spreadsheets chosen together (`areas.csv` with
`id, name, population, risk, doses_required, x, y, warehouse` and `roads.csv` with `from, to, distance_km, capacity`;
use `lon, lat` instead of `x, y` to place the areas on a real map).
Problems are listed with their file and line number. **Export ▾** saves the current network as JSON or as those two
CSV files, which double as a template. **Report (PDF)** opens a printable report (scenario, policies, action plan,
containment, findings) to save as PDF from the browser's print dialog.

The header also switches the interface language (English, हिन्दी, मराठी: tabs, controls and buttons; explanations stay
in English, and the translations should be checked by a native speaker) and dark mode. Both choices are remembered.
The layout works on phones. Without internet, the map drops its background tiles and keeps the areas and roads.

## Tabs

- **Command center:** KPIs, animated outbreak map (infected / ever infected / immune layers), curves for all
  policies, auto-generated insights, comparison table. Click an area to move the outbreak origin.
- **Spread forecast:** BFS waves, Dijkstra ETA vs simulated arrival, and the race between infection and first dose.
- **Dose allocation:** coverage per area per policy, the optimizer's greedy log and search statistics.
- **Logistics:** phase-by-phase animated dose flow, delivery windows, saturated bottleneck roads.
- **Containment:** min-cut cordon, strategies compared, the cost of waiting, checkpoint placement.
- **Algorithm lab:** each classical algorithm run on the selected dataset, with exact methods next to heuristics and
  approximations (solution quality and time), plus a timing benchmark.
- **Risk & capacity:** Monte Carlo bands (P10–P90) for every policy and how often the optimizer wins, hospital beds
  needed vs available with max-flow transfers, deaths under different group priorities, vaccine products compared,
  factory speed vs campaign length, and calibration to an uploaded case CSV (or demo data).
- **Scenarios:** save the current region and settings with their results, load one back, or compare up to four side
  by side (settings that differ first, best value in each row highlighted). Stored in SQLite at
  `instance/scenarios.db` (set `EPIROUTE_DB` to move it).
- **Visualizer:** play, pause or step through BFS, Dijkstra, Kruskal, max flow and the knapsack DP table on the
  selected dataset.

Scenario controls (R0, mobility, budget, efficacy, clinic speed, truck speed, lockdown day, protection value) are in the
left panel. A random region of up to 70 areas can be generated, or a network JSON can be posted to `/api/run`.

## Data model

- **Area:** population, risk (0-1, scales local transmissibility 0.7x-1.3x), `doses_required` (units of 1,000; used by the algorithm lab), x/y.
- **Road:** distance (km) and capacity (thousand doses/day). Also drives mobility.
- **Warehouses** are vaccine depots (flow sources). Datasets: `small_city` (9 wards, one cut-off cluster),
  `maharashtra_districts` (16 districts, approximate Census 2011 populations, made-up risk scores),
  `kerala_districts` (14 districts, 3 depots, Census 2011 populations, illustrative risk scores), `large_region` (40 generated areas), `maharashtra_all_districts` (all 36 districts, 3 depots) and `india_states` (28
  states and 8 union territories, 4 depots; Andaman & Nicobar and Lakshadweep have no road link). The last two use
  approximate Census 2011 populations, illustrative risk scores and *estimated* roads (each area linked to its 3
  nearest neighbours plus Kruskal links for connectivity; distance = straight line × 1.3).
  `python -m data.build_datasets` regenerates them.

## API

`GET /api/datasets` · `POST /api/network` · `POST /api/run` · `POST /api/lab` · `POST /api/trace` · `POST /api/model` · `POST /api/calibrate` · `POST /api/benchmark` ·
`GET/POST /api/scenarios` · `GET /api/scenarios/compare?ids=1,2` · `GET/DELETE /api/scenarios/{id}` ·
`POST /api/import/csv` · `POST /api/export/csv` · `GET /report`.
`/api/run` accepts `{dataset | network | generate, scenario: {...}}`. `/api/trace` accepts the same network fields plus
`algorithm` (`bfs`, `dijkstra`, `kruskal`, `max_flow`, `knapsack`) and an optional `start` area.
`/api/model` takes `{..., scenario, model: {runs, spread, noise, elderly_share, worker_share, hospital: {...}}}`.
`/api/calibrate` takes `{..., scenario, cases: [daily counts]}` or `{..., demo: {r0, rho, days}}`.

## Complexity summary

| Piece | Cost |
|---|---|
| SEIR simulation | O(T · B · V²) for B plans scored at once |
| CELF greedy | O(rounds · stale-batch simulations); typically a few hundred simulations in under a second |
| Min-cost flow phase | O(F · V · E) with at most V + W phases per campaign |
| Dijkstra / widest path | O((V + E) log V) |
| Edmonds-Karp min cut | O(V · E²) |
| Knapsack DP | O(n · W), pseudo-polynomial |
| Vertex cover | O(2ⁿ · E) exact, O(V + E) 2-approximation |
| Knapsack FPTAS | O(n³ / ε), value ≥ (1 − ε) × optimum |
| Bridges / articulation points (Tarjan) | O(V + E) |
| MST: Kruskal / Prim | O(E log E) / O(E log V) |
| Colouring | O(V²) DSatur, exponential exact |
| TSP | O(n² · 2ⁿ) Held-Karp, O(n²) per 2-opt pass |
| Vehicle routing (Clarke-Wright) | O(n² log n) |
| k-center | O(k · n) greedy (2-approx), O(C(n, k) · k · n) exact |
| Set cover | greedy within H(max set) ≤ ln n + 1, exponential exact |
| Hungarian assignment | O(n² · m) |
| Deadline scheduling | O(n log n) |
| Monte Carlo | O(T · K · V²) for K runs, batched |
| Hospital demand | O(T · V) (prefix sums) |
| Calibration | O(log(1/tol)) simulations (golden section) |
