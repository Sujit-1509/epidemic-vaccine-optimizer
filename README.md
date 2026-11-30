# EpiRoute: Epidemic Containment & Vaccine Logistics Optimizer

[![CI](https://github.com/Sujit-1509/epidemic-vaccine-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/Sujit-1509/epidemic-vaccine-optimizer/actions/workflows/ci.yml)

A Design and Analysis of Algorithms (DAA) project. An outbreak spreads along a road network; vaccines
travel along the same roads under capacity limits. EpiRoute simulates the outbreak, decides where each dose
prevents the most infections, routes the doses through the roads, and finds the cheapest lockdown boundary.
All algorithms are implemented by hand in `core/` (numpy is used only for array arithmetic in the simulator).

> Educational decision-support model. Results need validation before any real public-health use.

## Run

Requires Python 3.11 or newer.

```bash
pip install -r requirements-dev.txt   # app + test/lint tools (requirements.txt alone is enough to run the app)
python server.py              # landing page http://127.0.0.1:8000  ·  dashboard http://127.0.0.1:8000/app
python -m pytest              # tests
ruff check .                  # lint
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
| Algorithm lab | How do the textbook algorithms compare on this data? | Greedy 0/1 and fractional, knapsack DP, backtracking + branch-and-bound, merge sort, recursive regional split, benchmark | `core/greedy.py`, `core/knapsack_dp.py`, `core/backtracking.py`, `core/divide_conquer.py`, `core/benchmark.py` |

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
Use **Import network** / **Export network** to load your own areas and roads as JSON.

## Tabs

- **Command center:** KPIs, animated outbreak map (infected / ever infected / immune layers), curves for all
  policies, auto-generated insights, comparison table. Click an area to move the outbreak origin.
- **Spread forecast:** BFS waves, Dijkstra ETA vs simulated arrival, and the race between infection and first dose.
- **Dose allocation:** coverage per area per policy, the optimizer's greedy log and search statistics.
- **Logistics:** phase-by-phase animated dose flow, delivery windows, saturated bottleneck roads.
- **Containment:** min-cut cordon, strategies compared, the cost of waiting, checkpoint placement.
- **Algorithm lab:** each classical algorithm run on the selected dataset, plus a timing benchmark.

Scenario controls (R0, mobility, budget, efficacy, clinic speed, truck speed, lockdown day, protection value) are in the
left panel. A random region of up to 70 areas can be generated, or a network JSON can be posted to `/api/run`.

## Data model

- **Area:** population, risk (0-1, scales local transmissibility 0.7x-1.3x), `doses_required` (units of 1,000; used by the algorithm lab), x/y.
- **Road:** distance (km) and capacity (thousand doses/day). Also drives mobility.
- **Warehouses** are vaccine depots (flow sources). Datasets: `small_city` (9 wards, one cut-off cluster),
  `maharashtra_districts` (16 districts, approximate Census 2011 populations, made-up risk scores),
  `kerala_districts` (14 districts, 3 depots, Census 2011 populations, illustrative risk scores), `large_region` (40 generated areas). `python -m data.build_datasets` regenerates them.

## API

`GET /api/datasets` · `POST /api/network` · `POST /api/run` · `POST /api/lab` · `POST /api/benchmark`.
`/api/run` accepts `{dataset | network | generate, scenario: {...}}`.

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
