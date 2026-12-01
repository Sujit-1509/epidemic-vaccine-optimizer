---
marp: true
paginate: true
title: EpiRoute — Epidemic Containment & Vaccine Logistics Optimizer
---

# EpiRoute
## Epidemic containment and vaccine logistics optimizer

Design and Analysis of Algorithms project

*Decide where vaccines go, how they get there, and which roads to close.*

<!-- Slides in plain Markdown: they read fine on GitHub, and `npx @marp-team/marp-cli docs/SLIDES.md --pptx` turns them into PowerPoint. -->

---

## The problem

- An outbreak spreads along a **road network**; vaccine travels along the **same roads**
- Doses are limited, roads carry limited volume, clinics vaccinate limited people per day
- Usual plans rank areas by population or risk and split the stock **once**
- But a dose is worth less where the virus arrives late, or after the local peak

**Question:** how many doses per area, routed how, and which roads to close?

---

## Model

- Graph **G = (V, E)**: areas (population, risk, dose need), roads (km, capacity/day), depots
- **Metapopulation SEIR** in every area, coupled by travel along roads
- Every policy is judged on the **same outbreak, budget and routing engine**

Policies: no vaccination · population share · highest risk first · largest burden first · **network optimizer**

---

## Pipeline: one classical algorithm per stage

| Stage | Algorithm | Cost |
|---|---|---|
| Forecast spread | BFS waves, Dijkstra ETA, DFS clusters | O(V + E), O((V+E) log V) |
| Allocate doses | **CELF lazy greedy** + exchange search | batched simulations |
| Route deliveries | **Min-cost flow** (SSP + SPFA) | O(F · V · E) per phase |
| Draw the cordon | **Max-flow / min-cut** (Edmonds–Karp) | O(V · E²) |
| Explain | Monte Carlo, hospital max flow, calibration | — |

---

## Allocation: four paradigms on one problem

Areas are knapsack items (weight = doses, value = population × risk)

- **Greedy** by value/dose: O(n log n), *not* optimal (160 vs 220 counterexample)
- **Fractional greedy**: optimal for the relaxation (upper bound)
- **0/1 knapsack DP**: exact, O(n·W), pseudo-polynomial
- **FPTAS**: ≥ (1 − ε)·OPT in O(n³/ε), independent of W
- **Branch and bound**: exact under extra constraints; 29 nodes instead of 32,767

---

## Flows: moving doses and sealing the outbreak

- **Max flow:** most doses/day the roads can carry; the **min cut** shows bottleneck roads
- **Max-flow min-cut theorem:** no flow exceeds any cut, so when no augmenting path is left, both are optimal
- **Cordon:** areas → sink with capacity = value of protecting them; roads = cost of closing them
  → the cheapest cut is the optimal lockdown boundary
- **Min-cost flow:** urgent clinics first, every road within capacity

---

## NP-hard problems: exact vs approximation

| Problem | Exact | Fast | Guarantee |
|---|---|---|---|
| TSP (truck tour) | Held–Karp O(n²2ⁿ) | nearest + 2-opt | 2% above optimal here |
| Vertex cover | subsets O(2ⁿE) | matching | ≤ 2·OPT |
| k-center (hubs) | combinations | farthest-first | ≤ 2·OPT |
| Set cover (checkpoints) | subsets | greedy | ≤ (ln n + 1)·OPT |
| Colouring (lockdown rounds) | backtracking | DSatur | ≤ Δ + 1 |

Plus exact polynomial: Tarjan bridges, Kruskal/Prim, Hungarian, deadline scheduling with union-find

---

## Results: same doses, fewer infections

![w:1000](img/policies.png)

| Dataset | Averted vs none | Better than best simple rule |
|---|---|---|
| Maharashtra (16) | 51% | 9.9% |
| Kerala (14) | 60% | 20.7% |
| India (36 states/UTs) | 73% | 41.3% |

---

## How sure are we?

![w:1000](img/uncertainty_hospital.png)

- 60 randomised outbreaks: optimizer wins in **83%** of them (same draws for every policy)
- Peak beds 120.9k vs 103.3k available; max flow transfers 47.1k patients, 17.5k still unplaced
- 60+ first: **32% fewer deaths** than vaccinating everyone equally

---

## Running time matches the theory

![w:1000](img/benchmark.png)

Linear traversals < 0.1 ms at n = 160 · exact vertex cover ×5 per two extra areas · approximation flat

---

## Calibration to real data

![w:1000](img/calibration.png)

Golden-section search over R0 recovers **R0 = 2.200** and **30% reporting** from demo data in **21 simulations**

---

## Engineering

- **Planner UI** with 10 tabs; **Visualizer** steps through real runs of BFS, Dijkstra, Kruskal, max flow, knapsack DP
- Saved scenarios, CSV import, PDF report, Hindi/Marathi labels, dark mode, phone layout, offline map
- **498 tests:** brute-force comparisons, property-based (Hypothesis), API, browser (Playwright)
- CI on every pull request, protected `main`, Docker image, LRU cache (repeats in 5–40 ms)
- Tests found real bugs: negative road → Dijkstra never finished; road-less CSV couldn't re-import

---

## Limits and future work

**Limits:** illustrative risk, capacities and vaccine figures · deterministic SEIR by default · estimated roads in the largest datasets

**Next:** real OpenStreetMap routing · age-structured SEIR · robust optimisation over the Monte Carlo ensemble · hosted demo

---

# Thank you

Repository: github.com/Sujit-1509/epidemic-vaccine-optimizer

Questions?
