# Algorithms

Every algorithm below is implemented by hand in `core/`. For each one: the question it answers in
EpiRoute, how it works, its cost, why it gives the right answer, and how the tests check it.
V = areas, E = roads, n = items, W = dose supply, T = days simulated.

Contents: [Graphs](#1-graph-traversal-and-shortest-paths) ·
[Network structure](#2-network-structure) · [Flows and cuts](#3-flows-and-cuts) ·
[Allocation](#4-dose-allocation) · [Divide and conquer](#5-divide-and-conquer) ·
[Routing](#6-routing) · [Hubs, teams, expiry](#7-hubs-teams-and-expiry) ·
[NP-hardness](#8-np-hardness-and-approximation) · [Simulation and fitting](#9-simulation-search-and-fitting) ·
[Summary table](#summary)

---

## 1. Graph traversal and shortest paths

### Breadth-first search (BFS) — `traversal.py`
- **Question:** in which "wave" (number of road hops) does the outbreak reach each area?
- **Method:** a FIFO queue from the outbreak area; an area's level is set when it is first discovered.
- **Cost:** O(V + E) time, O(V) space.
- **Correctness:** the queue holds areas in non-decreasing level order (levels in the queue differ by at
  most 1). So when v is first discovered from u, no shorter route to v exists; otherwise v would have
  been discovered from an earlier, lower-level area. By induction on level, `level[v]` = fewest hops.
- **Tests:** known levels on a line graph and on the small city; unreachable areas reported; the
  visualizer's final frame equals the true levels.

### Depth-first search (DFS) — `traversal.py`
- **Question:** which areas are cut off, and which can a depot reach at all?
- **Method:** iterative DFS with an explicit stack (no recursion limit), repeated from every
  unvisited area to list the connected components.
- **Cost:** O(V + E). **Tests:** the small city's flooded cluster G–H is found; depot reachability.

### Dijkstra (binary heap, multi-source) — `shortest_path.py`
- **Questions:** truck travel time from the nearest depot; the most likely infection path (on
  "infection delay" weights, in `containment.py`).
- **Method:** all sources start at distance 0. Repeatedly settle the unsettled area with the smallest
  tentative distance (popped from a min-heap) and relax its roads. Outdated heap entries are skipped
  when popped (lazy deletion).
- **Cost:** O((V + E) log V).
- **Correctness:** with non-negative weights, the smallest tentative distance cannot be improved later,
  because any other route must leave the settled set through an area that is already at least as far.
  This is why the API **rejects negative road lengths**: one would be a negative cycle, and the
  algorithm would never finish (a bug found in review and fixed).
- **Tests:** checked against networkx on 300 random multigraphs during review; a property test checks
  that no road can shorten any settled distance and that every parent lies on a shortest path.

### Widest (bottleneck) path — `shortest_path.py`
- **Question:** the most doses per day any single route can carry to an area.
- **Method:** Dijkstra with "max of min capacity" instead of "min of sum". **Correctness:** a path's
  bottleneck can only fall as it gets longer, which is the same monotonicity Dijkstra needs.
- **Tests:** checked against brute-force bottleneck search during review.

## 2. Network structure

### Bridges and articulation points (Tarjan) — `graph_structure.py`
- **Question:** which single road or area, if lost, cuts part of the network off?
- **Method:** one DFS records `disc[u]` (discovery time) and `low[u]` (earliest discovery time reachable
  from u's subtree using one back edge). A tree edge (p, u) is a **bridge** if `low[u] > disc[p]`. A
  non-root p is an **articulation point** if some child has `low[u] ≥ disc[p]`. The root is one if it
  has two or more DFS children. Road ids keep parallel roads from counting as bridges.
- **Cost:** O(V + E). **Tests:** compared with brute force (remove each road or area, count
  components) on 25 random graphs.

### Minimum spanning tree: Kruskal and Prim — `graph_structure.py`
- **Question:** the shortest set of roads that keeps every area connected (the cold-chain backbone to
  keep open in a lockdown).
- **Kruskal:** sort roads by length and keep a road if its ends are in different trees. **Union-find**
  with path halving and union by rank makes each check almost O(1) (inverse Ackermann).
  Total O(E log E).
- **Prim:** grow a tree from each unvisited area, always adding the shortest road leaving it (heap).
  O(E log V).
- **Correctness (cut property):** the lightest road crossing any cut belongs to some MST. Both
  algorithms only ever add such a road.
- **Tests:** Kruskal = Prim = brute force over all spanning trees; property test on random graphs;
  minimum spanning *forest* on disconnected graphs.

### Graph colouring (staggered lockdowns) — `graph_structure.py`
- **Question:** schedule lockdown rounds so neighbouring districts are never closed together.
- **Greedy (largest-degree-first, DSatur):** each area takes the smallest round no neighbour uses.
  DSatur always colours the area whose neighbours already use the most distinct rounds. At most
  Δ + 1 rounds; O(V²) here.
- **Exact:** backtracking over k = 1, 2, … with symmetry breaking. Exponential, because colouring is
  NP-hard. Used up to 12 areas.
- **Tests:** every colouring is proper; greedy ≥ exact; exact really is minimal (no colouring with
  one round fewer exists, by exhaustive check); a 5-cycle needs 3.

## 3. Flows and cuts

### Maximum flow (Ford–Fulkerson, Edmonds–Karp) — `max_flow.py`
- **Question:** how many doses per day can actually reach clinics through limited roads?
- **Network:** super-source → depots; each road in both directions with its capacity; each clinic →
  super-sink with its demand.
- **Method:** repeatedly find the **shortest** augmenting path in the residual graph (BFS) and push its
  bottleneck. Pushing flow u→v adds residual capacity v→u, so later paths can undo earlier choices.
- **Cost:** O(V · E²). Shortest augmenting paths bound the number of augmentations by O(VE),
  whatever the capacities are.
- **Correctness (max-flow min-cut theorem):** when no augmenting path remains, the areas still
  reachable in the residual graph form a cut whose capacity equals the flow. No flow can exceed any
  cut, so this flow is maximum and this cut is minimum. The cut shows the bottleneck roads.
- **Tests:** a textbook network (value 23); flow = cut capacity; property test on random digraphs
  (flow = min cut, capacities respected, conservation at every inner node).

### Lockdown cordon (minimum cut) — `containment.py`
- **Question:** which roads to close to seal the outbreak, given that closing a busy road is costly and
  leaving an area unprotected is costly too?
- **Model:** outbreak areas are joined to the source with infinite capacity. Every other area is joined
  to the sink with capacity = value of protecting it, and each road's capacity = cost of closing it.
  A cut then pays for the closed roads plus the areas left on the outbreak side.
- **Correctness:** by max-flow/min-cut, the minimum cut is the cheapest boundary. It may give up a
  low-value area rather than close many busy roads.
- **Tests:** equals brute force over all cuts of a small graph.

### Minimum-cost flow (successive shortest paths) — `mincost_flow.py`, used by `logistics.py`
- **Question:** each day, which roads carry how many doses so that urgent clinics are served first?
- **Method:** repeatedly augment along the cheapest residual path, found with **Bellman–Ford / SPFA**
  because reverse edges carry negative costs (urgency is a negative-cost reward on clinic → sink
  edges).
- **Phases:** the campaign is a short list of constant-rate phases (until some clinic finishes or stock
  runs out) instead of one solve per day. An optional factory level caps total shipments at the
  production rate once the depots are empty.
- **Correctness:** augmenting along a shortest path keeps the flow cost-optimal for its value (no
  negative-cost cycle appears in the residual graph).
- **Tests:** checked against a linear-programming solution on ~400 random graphs during review;
  property test: it moves the same total as Edmonds–Karp; production limits never exceeded.

## 4. Dose allocation

Each area is an item: weight = doses it needs, value = population × risk.

### Greedy (0/1 and fractional) — `greedy.py`
- **Method:** sort by value per dose and take areas while they fit. O(n log n).
- **Fractional** (an area may be partly vaccinated) is **optimal** by an exchange argument: swapping
  any dose to a lower-ratio area cannot increase value. **0/1 greedy is not optimal.** Counterexample
  (weights 10, 20, 30; values 60, 100, 120; capacity 50): greedy gets 160, the optimum is 220.
- **Tests:** that counterexample; greedy ≤ DP ≤ fractional on random inputs (property test).

### 0/1 knapsack by dynamic programming — `knapsack_dp.py`
- **Recurrence:** `dp[i][w] = max(dp[i-1][w], dp[i-1][w - wᵢ] + vᵢ)` (skip or take area i).
- **Cost:** O(n · W) time and space. This is **pseudo-polynomial**, because it grows with the *value* of
  W, not with the number of digits needed to write it. That is why it does not contradict knapsack
  being NP-complete. The API caps W at 100,000 units (a review found that a huge supply could take
  minutes).
- **Correctness:** optimal substructure. The best set from the first i areas either skips area i (best
  of the first i − 1 at the same budget) or takes it (best of the first i − 1 at budget w − wᵢ).
  The chosen areas are recovered by walking back up the table.
- **Tests:** equals brute force on random inputs; property test.

### Knapsack FPTAS — `knapsack_dp.py`
- **Method:** round each value down to a multiple of K = ε·vmax / n, then run the *value-indexed* DP:
  `minw[i][p]` = fewest doses that reach scaled value p.
- **Cost:** O(n³ / ε), independent of W.
- **Guarantee:** value ≥ (1 − ε)·OPT. Rounding loses less than K per item, so less than nK = ε·vmax in
  total, and OPT ≥ vmax.
- **Tests:** within (1 − ε) of brute force on random inputs; the table size does not change when W
  grows 100×.

### Backtracking with branch and bound — `backtracking.py`
- **Question:** the best allocation that *also* serves every high-risk area and uses at most k teams.
- **Method:** include/exclude tree, best ratio first. Prune a branch if it breaks a constraint, or if
  its **fractional-greedy upper bound** cannot beat the best solution so far.
- **Correctness:** the bound is admissible (it never underestimates what a branch can reach), so
  pruning never discards the optimum. Worst case O(2ⁿ); pruning cuts it drastically (29 nodes instead
  of 32,767 for the 14 Maharashtra districts with default settings).
- **Tests:** equals DP without constraints; must-include and team limits respected; infeasible cases
  reported; pruning actually happens.

### CELF lazy greedy + exchange search (the optimizer) — `optimizer.py`
- **Question:** where should each chunk of doses go so the *simulated* outbreak is smallest?
- **Method:** split the budget into 40 chunks. Repeatedly give a chunk to the area with the best
  simulated reduction in infections per dose. Gains are kept in a max-heap, and an entry is
  re-scored only when it reaches the top and is stale (**CELF**, lazy evaluation). Then an exchange
  local search moves chunks between areas while that lowers infections.
- **Why lazy evaluation is safe:** gains only shrink as coverage grows (diminishing returns). If a
  refreshed top entry still beats every other entry's older, larger upper bound, it is the true best.
  For monotone submodular objectives greedy is within (1 − 1/e) of optimal. Here the objective is
  only *approximately* submodular, which is why the exchange search follows.
- **Cost:** candidates are scored in batches, one batched simulation per round. About 500–600
  simulations in ~0.2 s.
- **Tests:** beats every simple rule on the bundled scenarios; Monte Carlo: wins in 83–98% of random
  outbreaks.

## 5. Divide and conquer

### Merge sort — `divide_conquer.py`
- Ranks areas by priority. T(n) = 2T(n/2) + O(n) = **O(n log n)**; stable (ties keep their order).
- **Tests:** equals `sorted`; stable; comparisons ≤ n⌈log₂ n⌉ (property test).

### Recursive regional split — `divide_conquer.py`
- Splits areas at the median longitude into west/east halves recursively, then combines demand totals
  and the riskiest area in O(1) per node. Gives vaccination zones; the visualizer draws it as a tree.

## 6. Routing

Distances between stops are road distances (Dijkstra from every stop), not straight lines.

### Travelling Salesman: Held–Karp — `routing.py`
- **Recurrence:** `best[S, j]` = shortest path from the depot visiting exactly set S and ending at j;
  `best[S ∪ {k}, k] = minⱼ best[S, j] + d(j, k)`.
- **Cost:** O(n² · 2ⁿ) time, O(n · 2ⁿ) space. Exact; TSP is NP-hard, so it is used up to 13 stops.
- **Tests:** equals brute force over all permutations.

### Nearest neighbour + 2-opt — `routing.py`
- Nearest neighbour: O(n²), no guarantee. **2-opt:** reverse a segment whenever that makes the tour
  shorter. It terminates because the length strictly decreases and there are finitely many tours.
- On Maharashtra, 2-opt brings the tour from 25% above optimal down to 2%.
- **Tests:** valid tours, never shorter than Held–Karp, 2-opt ≤ nearest neighbour (property test).

### Vehicle routing: Clarke–Wright savings — `routing.py`
- Start with one round trip per clinic and merge routes in order of **saving**
  s(i, j) = d(0, i) + d(0, j) − d(i, j), while the truck load fits. O(n² log n). Heuristic.
- Maharashtra: 6 routes, 4,080 km vs 8,910 km for separate trips.
- **Tests:** everyone visited, capacity respected, never worse than separate trips, oversized stops
  reported.

## 7. Hubs, teams and expiry

### k-center (vaccination hubs) — `facility.py`
- Minimise the largest distance from any area to its nearest hub. NP-hard.
- **Farthest-first greedy** (Gonzalez): open the currently worst-served area. O(k · n).
  **2-approximation:** suppose the greedy radius were more than 2r*. Then the k hubs plus the
  farthest area would be k + 1 points more than 2r* apart from each other. Two of them must share an
  optimal hub, which puts them within 2r* of each other: a contradiction.
- **Tests:** exact ≤ greedy ≤ 2 × exact on random inputs.

### Set cover (screening checkpoints) — `facility.py`
- Each candidate site covers areas within a radius. **Greedy** picks the site covering the most
  uncovered areas, giving at most H(max set size) ≤ ln n + 1 times the optimum.
- **Tests:** exact ≤ greedy ≤ exact × harmonic bound.

### Hungarian method (team assignment) — `assignment.py`
- Assign n medical teams to n of m districts with the least total travel. A dual potential is kept
  for every row and column, and a shortest augmenting path is grown one team at a time.
- **Cost:** O(n² · m), exact, versus m!/(m − n)! assignments for brute force.
- Kerala: 598 km vs 739 km for "nearest free district" greedy.
- **Tests:** equals brute force over permutations (property test); greedy is never better.

### Job sequencing with deadlines (shipping before expiry) — `scheduling.py`
- One dispatch per day; batch i is worth vᵢ only if it leaves by day dᵢ. Take batches from most to
  least valuable and put each in the **latest free day** on or before its deadline. A **union-find
  over days** finds that day in almost O(1), so the run is O(n log n) for the sort.
- **Correctness:** the feasible batch sets form a matroid, so the value-greedy is optimal.
  Earliest-deadline-first ships as many batches, but ignores value (48% vs 79% of value in Kerala).
- **Tests:** equals brute force (property test); one batch per day; every deadline met.

## 8. NP-hardness and approximation

### Vertex cover (checkpoints on every road) — `np_complete.py`
- **Exact:** try subsets by size, O(2ⁿ · E). **2-approximation:** take any uncovered road and add both
  ends. The chosen roads share no endpoints (they form a matching), and any cover needs at least one
  end of each, so the result is at most 2 × optimum. O(V + E).
- Measured: the exact time grows about 5× for every two extra areas; the approximation stays near 0.01 ms.

| Problem | Exact method | Fast method | Guarantee |
|---|---|---|---|
| Knapsack | DP O(nW) | FPTAS O(n³/ε) | ≥ (1 − ε)·OPT |
| Vertex cover | subsets O(2ⁿE) | matching O(V + E) | ≤ 2·OPT |
| k-center | combinations | farthest-first | ≤ 2·OPT (best possible unless P = NP) |
| Set cover | subsets | greedy | ≤ (ln n + 1)·OPT |
| TSP | Held–Karp O(n²2ⁿ) | nearest + 2-opt | none (2% above optimal here) |
| Colouring | backtracking | DSatur | ≤ Δ + 1 rounds |

## 9. Simulation, search and fitting

### Metapopulation SEIR — `epidemic.py`
- Each area has Susceptible, Exposed, Infectious, Recovered and Vaccinated groups. Infection pressure
  mixes the area's own infectious share with its neighbours', through a gravity mobility matrix built
  from the roads. Discrete daily steps: **O(T · B · V²)** for B plans scored at once (batched numpy).
- Optional: a batch of parameter draws (Monte Carlo), binomial noise, and second doses.
- **Tests:** it stays physical (no negative groups, nobody infected twice, cumulative infections never
  fall) on random networks and parameters (property test).

### Monte Carlo with common random numbers — `uncertainty.py`
- K draws of R0, latent and infectious periods and seed size; every policy faces the **same** draws and
  the same random stream. Differences then come from the policies, not luck (variance reduction).
- **Tests:** with no spread and no noise it equals the deterministic run; identical policies tie;
  results are reproducible.

### Hospital demand — `hospital.py`
- Bed occupancy is a sliding-window sum of admissions over the length of stay. With prefix sums that
  is O(T · V). Overflow patients are moved by **max flow** to neighbours with spare beds.

### Golden-section search (calibration) — `calibration.py`
- Find the R0 that best explains reported cases. For a fixed R0, the best reporting rate has a closed
  form (least squares), so the search is over one number. If the error is unimodal, each step shrinks
  the bracket by 0.618: **O(log(1/tol))** simulations (21 to reach ±0.001). A batched grid profile
  confirms the curve has one dip.
- **Tests:** recovers R0 = 2.2 and 30% reporting from demo data; rejects bad inputs.

### LRU cache — `cache.py`
- An ordered dictionary gives O(1) lookup, refresh and eviction of the least recently used result.
  Repeated analyses drop from 120–730 ms to 5–40 ms.

---

## Summary

| Algorithm | Paradigm | Complexity | Where |
|---|---|---|---|
| BFS / DFS | graph traversal | O(V + E) | `traversal.py` |
| Dijkstra / widest path | greedy | O((V + E) log V) | `shortest_path.py` |
| Tarjan bridges & articulation | DFS | O(V + E) | `graph_structure.py` |
| Kruskal + union-find / Prim | greedy | O(E log E) / O(E log V) | `graph_structure.py` |
| DSatur / exact colouring | greedy / backtracking | O(V²) / exponential | `graph_structure.py` |
| Edmonds–Karp max flow, min cut | augmenting paths | O(V · E²) | `max_flow.py`, `containment.py` |
| Min-cost flow (SSP + SPFA) | augmenting paths | O(F · V · E) | `mincost_flow.py` |
| Greedy 0/1, fractional | greedy | O(n log n) | `greedy.py` |
| 0/1 knapsack | dynamic programming | O(n · W) | `knapsack_dp.py` |
| Knapsack FPTAS | DP + scaling | O(n³ / ε) | `knapsack_dp.py` |
| Branch and bound | backtracking | O(2ⁿ) worst | `backtracking.py` |
| CELF + exchange search | lazy greedy + local search | batched simulations | `optimizer.py` |
| Merge sort, regional split | divide and conquer | O(n log n) | `divide_conquer.py` |
| Held–Karp | DP over subsets | O(n² 2ⁿ) | `routing.py` |
| Nearest neighbour + 2-opt | greedy + local search | O(n²) per pass | `routing.py` |
| Clarke–Wright | greedy | O(n² log n) | `routing.py` |
| k-center farthest-first | greedy, 2-approx | O(k · n) | `facility.py` |
| Greedy set cover | greedy, ln n-approx | O(n · sets) | `facility.py` |
| Hungarian | primal-dual | O(n² · m) | `assignment.py` |
| Job sequencing + union-find | matroid greedy | O(n log n) | `scheduling.py` |
| Vertex cover exact / 2-approx | brute force / matching | O(2ⁿ E) / O(V + E) | `np_complete.py` |
| SEIR simulation | numerical simulation | O(T · B · V²) | `epidemic.py` |
| Golden-section search | search on unimodal function | O(log 1/tol) | `calibration.py` |
| LRU cache | hashing + ordered list | O(1) per operation | `cache.py` |
