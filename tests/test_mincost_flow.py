from core.max_flow import edmonds_karp
from core.mincost_flow import MinCostFlow


def test_prefers_cheap_path_then_fills_expensive():
    m = MinCostFlow()
    m.add_edge("s", "a", 5, 1)
    m.add_edge("a", "t", 5, 1)      # cheap, cap 5
    m.add_edge("s", "b", 5, 4)
    m.add_edge("b", "t", 5, 4)      # dear, cap 5
    res = m.solve("s", "t", stop_when_unprofitable=False)
    assert res["flow"] == 10 and res["cost"] == 5 * 2 + 5 * 8


def test_negative_rewards_choose_urgent_sink():
    m = MinCostFlow()
    m.add_edge("s", "x", 4, 0)
    e1 = m.add_edge("x", "t", 4, -1)          # low value
    mid = m.add_edge("x", "t2", 4, -10)       # high value
    m.add_edge("t2", "t", 4, 0)
    m.solve("s", "t")
    assert m.flow_on(mid) == 4 and m.flow_on(e1) == 0


def test_stops_when_unprofitable():
    m = MinCostFlow()
    m.add_edge("s", "t", 5, 3)
    assert m.solve("s", "t")["flow"] == 0
    m2 = MinCostFlow()
    m2.add_edge("s", "t", 5, 3)
    assert m2.solve("s", "t", stop_when_unprofitable=False)["flow"] == 5


def test_flow_value_equals_max_flow():
    cap = {"s": {"a": 10, "b": 5}, "a": {"b": 15, "t": 5}, "b": {"t": 10}}
    m = MinCostFlow()
    for u, nb in cap.items():
        for v, c in nb.items():
            m.add_edge(u, v, c, 1)
    assert m.solve("s", "t", stop_when_unprofitable=False)["flow"] == edmonds_karp(cap, "s", "t")["value"]
