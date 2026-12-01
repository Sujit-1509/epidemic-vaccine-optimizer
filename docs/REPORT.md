# EpiRoute: Epidemic Containment and Vaccine Logistics Optimizer

*Design and Analysis of Algorithms project report*

## Abstract

During an outbreak, health authorities must decide which areas receive limited vaccine, how doses
travel over a road network with limited capacity, and which roads to close. EpiRoute models areas
and roads as a graph, simulates the outbreak with a metapopulation SEIR model, and combines more
than twenty classical algorithms into one planning pipeline:
- **Spread analysis:** BFS, DFS and Dijkstra.
- **Allocation:** greedy, dynamic programming, backtracking and lazy-greedy (CELF) optimisation.
- **Delivery:** minimum-cost flow.
- **Containment:** maximum-flow / minimum-cut.
- **NP-hard subproblems:** exact and approximation methods, compared side by side.

On the bundled datasets the network optimizer prevents 44–73% of the infections of an unchecked
outbreak (99% in one generated region where the outbreak is stopped at its source). That is 7.7–41%
fewer infections than the best simple allocation rule, with the same doses. In 60 randomised
outbreaks it still wins in 83% of runs. Every algorithm is implemented from scratch, compared
against brute force or a reference implementation, and covered by 498 automated tests.

## 1. Introduction

Most vaccine allocation plans rank areas by population or risk and divide the stock once. Outbreaks
move, though, and supply chains have limits. A dose is worth less in an area the virus reaches late,
or one it reaches only after the local peak. Doses spend days on the road, roads carry limited
volume, and clinics vaccinate a limited number of people per day. EpiRoute treats the plan as an
algorithmic problem on a graph and evaluates every policy on the same simulated outbreak.

## 2. Problem statement

Given:
- **A road network G = (V, E):** areas with population, risk (0–1) and dose need; roads with length
  and capacity (doses per day); a set of depots.
- **An outbreak origin and epidemic parameters:** R0, latent and infectious periods, mobility between
  areas.
- **A dose budget and logistics limits:** coverage ceiling, clinic throughput, truck speed.

Decide:
1. how many doses each area receives,
2. the day-by-day routing of doses from depots to clinics,
3. which roads to close and when,

so as to minimise infections and deaths, and explain the result: confidence, hospital load, and
who is protected.

## 3. Objectives

1. Model outbreak spread on a road network and forecast when each area is hit.
2. Allocate doses with several algorithms and compare their solution quality and running time.
3. Route doses through capacity-limited roads with flow algorithms.
4. Find the cheapest lockdown boundary with a minimum cut.
5. Show how exact algorithms become impractical on NP-hard problems, and how approximation algorithms
   with proven guarantees replace them.
6. Measure uncertainty, hospital capacity, group priorities, vaccine choice and supply speed.
7. Deliver it as an interactive web application that a non-programmer can use.

## 4. Background

| Concept | Where it appears |
|---|---|
| Graph traversal (BFS, DFS) | Infection waves, cut-off clusters, depot reachability |
| Greedy algorithms | Fractional knapsack, Dijkstra, Prim, Kruskal, CELF, set cover, k-center, deadline scheduling |
| Dynamic programming | 0/1 knapsack, Held–Karp TSP, knapsack FPTAS |
| Backtracking, branch and bound | Constrained allocation, exact graph colouring |
| Divide and conquer | Merge sort ranking, recursive regional split |
| Network flow | Max flow (Edmonds–Karp), min cut (cordon), min-cost flow (delivery) |
| NP-completeness | Knapsack, vertex cover, TSP, k-center, set cover, colouring |
| Approximation algorithms | Vertex cover 2-approx, k-center 2-approx, set cover ln n, knapsack FPTAS |

Each algorithm, with its complexity and correctness argument, is in [ALGORITHMS.md](ALGORITHMS.md).

## 5. System design

The system is a Python package (`core/`), a FastAPI server (`server.py`) and a JavaScript front end
(`web/`). Diagrams of the components, the request flow and the data model are in
[ARCHITECTURE.md](ARCHITECTURE.md). The planning pipeline:

1. **Model:** build the SEIR model and a gravity mobility matrix from the roads.
2. **Forecast:** BFS waves, Dijkstra infection-arrival times, DFS clusters.
3. **Optimize:** CELF lazy greedy chooses where each chunk of doses prevents the most simulated
   infections; an exchange local search refines it.
4. **Route:** minimum-cost flow, solved in constant-rate phases, delivers doses with urgent clinics
   first; Dijkstra gives travel lag.
5. **Contain:** the minimum cut gives the lockdown boundary with the lowest closure cost plus lost
   protection.
6. **Explain:** Monte Carlo bands, hospital demand with max-flow patient transfers, priority groups,
   vaccine products, factory speed, calibration to case data.

Five policies are compared on the same outbreak, budget and routing engine: no vaccination,
population share, highest risk first, largest burden first, and the network optimizer.

## 6. Algorithms

Summary of the main choices (full detail in [ALGORITHMS.md](ALGORITHMS.md)):

| Task | Algorithm | Complexity | Why this one |
|---|---|---|---|
| Spread waves | BFS | O(V + E) | Hop distance is exactly BFS level |
| Travel time, infection path | Dijkstra (heap) | O((V + E) log V) | Non-negative weights; multi-source from all depots |
| Allocation | CELF lazy greedy + exchange | batched simulations | Diminishing returns make lazy re-scoring safe; scores by simulated benefit |
| Allocation baselines | Greedy, knapsack DP, FPTAS, branch and bound | O(n log n) … O(2ⁿ) | Shows optimal vs fast trade-offs |
| Delivery | Min-cost flow (SSP + SPFA) | O(F · V · E) per phase | Respects road capacity, prioritises urgency |
| Cordon | Max flow / min cut | O(V · E²) | Max-flow min-cut theorem gives the optimal boundary |
| Weak points | Tarjan | O(V + E) | One DFS finds every bridge and articulation point |
| Backbone | Kruskal + union-find, Prim | O(E log E) | Cut property |
| Truck tour | Held–Karp vs 2-opt | O(n² 2ⁿ) vs O(n²) per pass | Exact for ≤ 13 stops; heuristic beyond |
| Fleet | Clarke–Wright | O(n² log n) | Standard savings heuristic with load limits |
| Hubs, checkpoints | k-center, set cover (greedy) | O(k n), O(n · sets) | Proven approximation ratios |
| Teams | Hungarian | O(n² m) | Exact assignment |
| Expiry | Job sequencing + union-find | O(n log n) | Matroid greedy is optimal |
| Calibration | Golden-section search | O(log 1/tol) | One-parameter unimodal fit |

## 7. Implementation

- **Language and libraries:** Python 3.11+ with numpy (array arithmetic only), FastAPI and uvicorn,
  plain JavaScript and SVG charts, Leaflet with OpenStreetMap tiles for the map.
- **Size:** 35 modules in `core/`, 24 test files, 9 front-end scripts.
- **Datasets:**

  | Dataset | Contents |
  |---|---|
  | Small city | 9 wards, with a cut-off cluster |
  | Maharashtra | 16 districts, and a version with all 36 districts |
  | Kerala | 14 districts |
  | India | 28 states and 8 union territories |
  | Large region | 40 generated areas |

  Populations are approximate Census 2011 figures. Risk scores are illustrative. Roads for the two
  largest datasets are estimated (3 nearest neighbours plus Kruskal links, straight line × 1.3).
- **Interface:** 10 tabs, including an algorithm **Visualizer** that steps through real runs of BFS,
  Dijkstra, Kruskal, max flow and the knapsack table. Also: saved scenarios with side-by-side
  comparison, CSV import and export, a printable PDF report, Hindi and Marathi labels, dark mode, a
  phone layout, and an offline map fallback.
- **Engineering:** input validation on every endpoint (negative road lengths, zero populations,
  oversized requests are rejected with a clear message); an LRU cache serves repeated analyses in
  5–40 ms; Docker image; CI on every pull request; protected `main` branch.

## 8. Results

All numbers below come from `python -m docs.build_figures` with the planner's default settings
(R0 1.8, doses for 25% of the population, 160 days); see [RESULTS.md](RESULTS.md) for every table.

### 8.1 Policies compared

![Policies on Maharashtra](img/policies.png)

| Dataset | No vaccination | Best simple rule | Optimizer | Averted | Better than best rule |
|---|---|---|---|---|---|
| Small city (9) | 349.8k | 212.8k | 196.3k | 44% | 7.7% |
| Maharashtra (16) | 62.62M | 34.21M | 30.83M | 51% | 9.9% |
| Kerala (14) | 26.78M | 13.56M | 10.76M | 60% | 20.7% |
| Maharashtra (36) | 66.36M | 30.23M | 19.22M | 71% | 36.4% |
| India (36 states/UTs) | 759.47M | 349.19M | 205.08M | 73% | 41.3% |
| Large region (40, generated) | 1.68M | 270.6k | 12.1k | 99% | 95.5% |

The gain over simple rules grows with network size: the more areas there are, the more it matters
*where* and *when* doses land. In the generated region the outbreak starts one day's drive from a
depot and spreads slowly. The optimizer sends 16% of all doses there from day 1, and only 3.5% of
that area is infected instead of 87%. This is **ring vaccination**, stopping the outbreak at its
source, so that row is not a typical gain.

### 8.2 Uncertainty and hospital capacity

![Monte Carlo bands and hospital beds](img/uncertainty_hospital.png)

- **Monte Carlo:** in 60 randomised outbreaks (R0 between 1.51 and 2.20, P10–P90, plus random
  chance), the optimizer has fewer infections than the best simple rule in **83%** of runs. Median
  extra infections averted: 1.60M.
- **Hospitals:**
  - Peak bed demand is 255.9k without vaccination and 120.9k with the optimized plan, against 103.3k
    beds. Vaccination cuts the shortfall at the peak from 152.6k beds to 17.6k, but does not remove it.
  - At the peak, max-flow transfers move 47.1k patients to neighbouring districts. 17.5k remain
    without a bed, so the region as a whole is short of capacity.
- **Priority groups:** vaccinating people aged 60+ first gives 168.0k deaths, against 246.6k when
  everyone is vaccinated equally. That is 32% fewer deaths from the same doses.
- **Vaccine products:**

  | Product | Infections averted |
  |---|---|
  | Single-dose | 22.63M |
  | Ultra-cold two-dose mRNA | 18.96M |
  | Two-dose viral vector | 16.61M |

  Two-dose products protect half as many people with the same doses, and the ultra-cold vaccine
  spoils on long trips.
- **Supply:** if the factory needs 30 days to produce the whole budget, the campaign length is
  unchanged (53 days). 60, 90 and 120 days stretch it to 67, 96 and 120 days.

### 8.3 Exact versus fast algorithms

| Problem (Maharashtra) | Fast method | Exact / optimal | Gap |
|---|---|---|---|
| Truck tour | nearest neighbour 3,015 km → 2-opt 2,460 km | Held–Karp 2,415 km | 2-opt is 2% above optimal |
| Team assignment | greedy 1,890 km | Hungarian 1,820 km | greedy +4% (Kerala: +24%) |
| Hubs (k = 3) | farthest-first 395 km | exact 320 km | within the 2× guarantee |
| Expiry | EDF 62% of value | value greedy 75% | the greedy is provably optimal |
| Fleet | Clarke–Wright 6 routes, 4,080 km | (vs separate trips 8,910 km) | 54% shorter |

### 8.4 Running time

![Running time](img/benchmark.png)

Measured times follow the predicted complexities. Linear-time traversals stay below 0.1 ms at 160
areas. The knapsack DP grows with the supply W, which is pseudo-polynomial. Exact vertex cover
grows about 5× for every two extra areas, while its 2-approximation stays near 0.01 ms. Held–Karp
is only practical up to about a dozen stops.

### 8.5 Calibration

![Calibration](img/calibration.png)

From demo case data generated with R0 = 2.2 and 30% reporting, golden-section search recovers
R0 = 2.200 and 30.0% reporting (R² = 1.000) in 21 simulations.

## 9. Testing and validation

498 automated tests run on every pull request (Python 3.11 and 3.13), plus Playwright browser tests:

| Kind | Examples |
|---|---|
| Hand-made cases | Textbook max flow (23); greedy counterexample (160 vs 220); 5-cycle needs 3 colours |
| Brute force on random inputs | Knapsack DP, branch and bound, Held–Karp, Hungarian, deadline scheduling, MST, bridges, k-center, set cover, min cut |
| Property-based (Hypothesis) | Max flow = min cut; Dijkstra consistency; Kruskal = Prim; greedy ≤ DP ≤ fractional; merge sort stable; simulator stays physical; CSV round trip |
| API and input validation | Negative roads, zero populations, oversized requests → 400 with a clear message |
| Regression | Bundled-dataset results saved before each model change and checked after |
| Browser (Playwright) | Every tab renders without JS errors; visualizer; scenarios; report; phone width |

The tests found real bugs. A review found nine input-validation and planning bugs; the worst was a
negative road length that made Dijkstra loop forever. Property-based testing found that a network
without roads could not be re-imported from CSV.

## 10. Limitations

- **Illustrative inputs:** risk scores, road capacities, clinic throughput, bed counts, fatality risks
  and vaccine figures are illustrative round numbers. Validate against local data before any
  operational use.
- **The SEIR model is a simplification:** it is deterministic by default, with homogeneous mixing
  inside each area and a gravity model of travel.
- **Priority groups are a post-hoc split:** they change who is infected, not how many.
- **Estimated roads:** the 36-district and India datasets use estimated road distances.
- **Translations:** the Hindi and Marathi labels are first drafts.

## 11. Conclusion

EpiRoute shows how standard DAA techniques combine into a working decision-support tool. Graph
algorithms forecast spread, flow algorithms move doses and draw cordons, and dynamic programming,
greedy and backtracking methods allocate doses. Comparing exact and approximation algorithms side by
side makes the practical meaning of NP-hardness visible. On every bundled dataset the
simulation-guided optimizer beats the usual allocation rules with the same doses, and the advantage
holds across uncertain outbreaks.

## 12. Future work

- Real road distances and travel times from OpenStreetMap routing.
- Age-structured SEIR inside the simulator, instead of a post-hoc group split.
- Optimise allocation over the Monte Carlo ensemble (robust optimisation), not one expected outbreak.
- District boundary maps (needs an openly licensed boundary dataset).
- A hosted public demo.

## References

1. T. H. Cormen, C. E. Leiserson, R. L. Rivest, C. Stein. *Introduction to Algorithms*, 3rd ed. MIT Press, 2009.
2. W. O. Kermack, A. G. McKendrick. A contribution to the mathematical theory of epidemics. *Proc. R. Soc. A* 115, 1927.
3. J. Leskovec et al. Cost-effective outbreak detection in networks (CELF). *KDD*, 2007.
4. J. Edmonds, R. M. Karp. Theoretical improvements in algorithmic efficiency for network flow problems. *JACM* 19(2), 1972.
5. L. R. Ford, D. R. Fulkerson. Maximal flow through a network. *Canadian J. Math.* 8, 1956.
6. M. Held, R. M. Karp. A dynamic programming approach to sequencing problems. *J. SIAM* 10(1), 1962.
7. G. Clarke, J. W. Wright. Scheduling of vehicles from a central depot to a number of delivery points. *Operations Research* 12(4), 1964.
8. H. W. Kuhn. The Hungarian method for the assignment problem. *Naval Research Logistics Quarterly* 2, 1955.
9. T. F. Gonzalez. Clustering to minimize the maximum intercluster distance. *Theoretical Computer Science* 38, 1985.
10. R. E. Tarjan. Depth-first search and linear graph algorithms. *SIAM J. Computing* 1(2), 1972.
11. V. V. Vazirani. *Approximation Algorithms*. Springer, 2001.
12. J. Kiefer. Sequential minimax search for a maximum. *Proc. AMS* 4, 1953.
13. Census of India 2011, Office of the Registrar General & Census Commissioner, India.
