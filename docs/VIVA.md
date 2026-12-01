# Viva preparation

Likely questions with short answers. Each answer points to where the evidence is in the code or docs.

## The project

**What problem does EpiRoute solve?**
Deciding how many vaccine doses each area gets, how they travel over capacity-limited roads, and
which roads to close, so that a simulated outbreak causes the fewest infections. Every policy is
judged on the same outbreak, budget and routing.

**Why not just rank areas by population or risk?**
A static ranking ignores *where the virus goes next* and *when doses arrive*. A dose that lands
after the local peak is mostly wasted. With the same doses, the optimizer beats the best simple
rule by 7.7–41% (RESULTS.md).

**Why does the generated 40-area region show 99% averted?**
The outbreak starts one day's drive from a depot and spreads slowly. The optimizer vaccinates the
origin area first and stops the outbreak at its source (ring vaccination). It's a special case, and
the report says so.

## Algorithms

**Why BFS for infection waves rather than Dijkstra?**
A wave counts hops, not kilometres, so all edges have equal weight, and BFS finds fewest hops in
O(V + E). Dijkstra is used where weights differ: travel time, and infection delay.

**Why does Dijkstra fail with negative weights, and how do you prevent it?**
Its greedy step assumes a settled distance can never improve, which needs non-negative weights. An
undirected negative road is a negative cycle, so it never terminates. The API rejects negative road
lengths with a 400 error (`service.validate_network`); a review found this bug.

**Why is 0/1 knapsack DP "pseudo-polynomial" and why does that matter?**
O(n·W) grows with the *value* of W, which is exponential in the number of bits used to write W. So
it doesn't contradict knapsack being NP-complete. The FPTAS fixes that: (1 − ε)·OPT in O(n³/ε),
independent of W.

**Prove the FPTAS bound.**
Values are rounded down to multiples of K = ε·vmax/n. Each item loses less than K, so any set loses
less than nK = ε·vmax ≤ ε·OPT. The DP is exact on the rounded values, so its answer is
≥ OPT − ε·OPT.

**Why is greedy optimal for fractional knapsack but not for 0/1?**
Exchange argument: moving any amount from a higher-ratio item to a lower-ratio one cannot increase
value, so filling by ratio is optimal when items can be split. With whole items, greedy can leave
capacity unused. Weights 10/20/30, values 60/100/120, capacity 50: greedy 160, optimum 220.

**What does branch and bound prune, and why is it safe?**
It prunes when a branch breaks a constraint, or when the branch's fractional-greedy upper bound
can't beat the best solution found. The bound never underestimates, so the optimum is never pruned.
On Maharashtra it explores 29 nodes instead of 32,767.

**Explain CELF.**
Doses are split into chunks, and each chunk goes to the area with the biggest simulated reduction
in infections per dose. Gains only shrink as coverage grows, so a stale heap entry is an upper
bound. If the top entry, re-scored, still beats every other upper bound, it is the true best, and
nothing else needs re-scoring. For monotone submodular objectives greedy achieves (1 − 1/e). Our
objective is only approximately submodular, so an exchange local search follows.

**State and use the max-flow min-cut theorem.**
The maximum flow from s to t equals the minimum capacity of a cut separating them. When
Edmonds–Karp finds no augmenting path, the areas still reachable in the residual graph form a cut
whose capacity equals the flow, so both are optimal. EpiRoute uses it to find bottleneck roads for
deliveries and the cheapest lockdown boundary.

**Why Edmonds–Karp and not plain Ford–Fulkerson?**
Choosing the *shortest* augmenting path (BFS) bounds the augmentations by O(VE), giving O(V·E²)
whatever the capacities. Plain Ford–Fulkerson depends on the capacity values, and with irrational
capacities it may not terminate.

**How is the cordon modelled as a cut?**
Outbreak areas are joined to the source with infinite capacity. Every other area is joined to the
sink with capacity = value of protecting it, and roads have capacity = cost of closing them. Any
cut pays for the closed roads plus the areas left on the outbreak side; the minimum cut is the
cheapest boundary (`containment.py`, checked against brute force).

**Why min-cost flow for deliveries, and why SPFA instead of Dijkstra?**
It respects every road's capacity while sending doses to the most urgent clinics first (urgency is
a negative-cost reward). Reverse residual edges have negative costs, so Bellman–Ford/SPFA finds the
shortest paths.

**Held–Karp: complexity and limit?**
O(n²·2ⁿ) time and O(n·2ⁿ) space, a DP over subsets. Exact up to 13 stops here. Beyond that,
nearest neighbour + 2-opt, which comes within 2% of optimal on Maharashtra.

**Prove k-center farthest-first is a 2-approximation.**
If the greedy radius were more than 2r*, the k hubs plus the farthest area would be k + 1 points
pairwise more than 2r* apart. Two of them would share an optimal centre, which puts them within 2r*
of each other: a contradiction.

**Why is the deadline-scheduling greedy optimal?**
The feasible sets of batches form a matroid, and greedy by value is optimal on matroids. A
union-find over days finds the latest free day in almost O(1).

**What do Tarjan's low-link values mean?**
`low[u]` = earliest discovery time reachable from u's DFS subtree using one back edge. If a child's
`low` is greater than the parent's discovery time, no back edge jumps over the tree edge, so it is
a bridge.

**Kruskal correctness?**
Cut property: the lightest edge crossing any cut is in some MST. Kruskal adds the lightest edge
that joins two different components, and union-find checks that in near-constant time.

**Why is vertex cover's 2-approximation correct?**
The chosen edges form a matching (no shared endpoints). Any cover needs at least one endpoint of
each matched edge, and we take both, so the result is at most 2 × OPT.

**Golden-section search: when does it work?**
On a unimodal function. Each step shrinks the bracket by 0.618 and needs one new evaluation, so
O(log 1/tol) simulations (21 here). The batched grid profile checks that the error curve has one dip.

## Model and results

**How confident are the results?**
The Monte Carlo runs 60 outbreaks with random R0 (P10–P90 of 1.51–2.20), disease periods, seed
size and chance. The optimizer wins in 83% of them. Every policy faces the same draws (common
random numbers), so the comparison is fair.

**What are the main limitations?**
- Illustrative inputs: risk scores, capacities, fatality and vaccine figures.
- A deterministic, homogeneous-mixing SEIR by default.
- A post-hoc priority-group split.
- Estimated roads in the 36-district and India datasets.

**How did you test correctness?**
498 tests:
- Brute-force comparisons on random inputs.
- Property-based tests (Hypothesis): max flow = min cut, Dijkstra consistency, greedy ≤ DP ≤
  fractional, and others.
- Regression snapshots of every dataset before model changes.
- API validation and browser tests.

CI runs them on every pull request.

**What bugs did testing find?**
- A negative road made Dijkstra loop forever.
- Zero populations crashed the model.
- A depot's own doses waited behind outbound trucks.
- Doses arriving after the horizon were counted as given.
- A road-less network couldn't be re-imported from CSV (found by Hypothesis).

All are fixed, each with a test.

**What would you do next?**
- Real OpenStreetMap routing distances.
- Age-structured SEIR inside the simulator.
- Robust optimisation over the Monte Carlo ensemble.
- A hosted demo.
