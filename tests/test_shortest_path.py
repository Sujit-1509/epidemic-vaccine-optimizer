import math

from core.generator import random_network
from core.shortest_path import dijkstra, path_to, widest_path


def floyd(net):
    ids = list(net.areas)
    d = {a: {b: (0 if a == b else math.inf) for b in ids} for a in ids}
    for r in net.roads:
        d[r.u][r.v] = min(d[r.u][r.v], r.distance_km)
        d[r.v][r.u] = min(d[r.v][r.u], r.distance_km)
    for k in ids:
        for i in ids:
            for j in ids:
                d[i][j] = min(d[i][j], d[i][k] + d[k][j])
    return d


def test_dijkstra_matches_floyd_warshall():
    for seed in range(5):
        net = random_network(15, seed=seed)
        ref = floyd(net)
        res = dijkstra(net, ["A0"])
        for a in net.areas:
            assert math.isclose(res["dist"][a], ref["A0"][a], abs_tol=1e-9)


def test_multi_source_takes_nearest(line_graph):
    res = dijkstra(line_graph, ["S", "C"])
    assert res["dist"]["A"] == 1 and res["dist"]["B"] == 1
    assert res["dist"]["D"] == math.inf


def test_path_reconstruction(line_graph):
    res = dijkstra(line_graph, ["S"])
    assert path_to(res["parent"], "C") == ["S", "A", "B", "C"]


def test_widest_path_is_bottleneck(small_city):
    w = widest_path(small_city, ["WH"])["width"]
    assert w["A"] == 15            # direct road WH-A
    assert w["B"] == 8             # best route WH-A-B is limited by A-B (8)
    assert w["G"] == 0             # cut-off cluster
