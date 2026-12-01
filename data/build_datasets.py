"""Builds the sample datasets in this folder. Run: python -m data.build_datasets"""
import math
from pathlib import Path

from core.generator import random_network
from core.models import Area, Network, Road

HERE = Path(__file__).parent


def small_city() -> Network:
    A = Area
    areas = [
        A("WH", "Central Medical Store", 20_000, 0.10, 0, 50, 50),
        A("A", "Old Town", 85_000, 0.80, 12, 35, 70),
        A("B", "Riverside", 60_000, 0.65, 9, 20, 85),
        A("C", "Market Hub", 120_000, 0.70, 18, 60, 75),
        A("D", "Hillview", 30_000, 0.30, 5, 45, 95),
        A("E", "Industrial Zone", 70_000, 0.55, 10, 75, 35),
        A("F", "University Area", 45_000, 0.45, 7, 85, 60),
        A("G", "Outer Village", 15_000, 0.90, 3, 10, 20),
        A("H", "Island Colony", 8_000, 0.75, 2, 25, 10),
    ]
    R = Road
    roads = [
        R("WH", "A", 3, 15), R("WH", "C", 4, 20), R("WH", "E", 6, 10),
        R("A", "B", 2, 8), R("A", "C", 3, 10), R("C", "D", 5, 6),
        R("C", "F", 4, 8), R("E", "F", 3, 6), R("B", "D", 4, 5),
        R("G", "H", 2, 4),  # G-H cluster is cut off (flooded road) -> DFS demo
    ]
    return Network({a.id: a for a in areas}, roads, ["WH"], "Small City (9 areas)")


def maharashtra() -> Network:
    # Populations: approx. Census 2011. Risk scores are hypothetical (for demo only).
    # doses_required = priority-group campaign size in units of 1,000 doses.
    # x, y = longitude, latitude.
    A = Area
    areas = [
        A("PUN", "Pune (Warehouse)", 9_430_000, 0.40, 0, 73.86, 18.52),
        A("NAG", "Nagpur (Warehouse)", 4_650_000, 0.35, 0, 79.09, 21.15),
        A("MUM", "Mumbai", 12_440_000, 0.85, 250, 72.88, 19.08),
        A("THA", "Thane", 11_060_000, 0.75, 220, 72.97, 19.20),
        A("NAS", "Nashik", 6_110_000, 0.55, 120, 73.79, 20.00),
        A("AUR", "Aurangabad", 3_700_000, 0.60, 75, 75.34, 19.88),
        A("SOL", "Solapur", 4_320_000, 0.45, 85, 75.91, 17.66),
        A("KOL", "Kolhapur", 3_880_000, 0.35, 80, 74.24, 16.70),
        A("AMR", "Amravati", 2_890_000, 0.50, 60, 77.75, 20.93),
        A("NAN", "Nanded", 3_360_000, 0.40, 65, 77.32, 19.15),
        A("SAT", "Satara", 3_000_000, 0.30, 60, 74.00, 17.68),
        A("AHM", "Ahmednagar", 4_540_000, 0.50, 90, 74.74, 19.09),
        A("JAL", "Jalgaon", 4_230_000, 0.45, 85, 75.56, 21.00),
        A("LAT", "Latur", 2_450_000, 0.55, 50, 76.56, 18.40),
        A("RAT", "Ratnagiri", 1_620_000, 0.25, 30, 73.30, 16.99),
        A("AKO", "Akola", 1_810_000, 0.60, 35, 77.00, 20.70),
    ]
    R = Road
    roads = [
        R("MUM", "THA", 25, 120), R("MUM", "PUN", 150, 100), R("THA", "NAS", 150, 80),
        R("PUN", "NAS", 210, 60), R("PUN", "AHM", 120, 70), R("PUN", "SAT", 110, 80),
        R("SAT", "KOL", 125, 70), R("KOL", "RAT", 130, 30), R("MUM", "RAT", 330, 40),
        R("PUN", "SOL", 250, 70), R("SOL", "LAT", 110, 40), R("LAT", "NAN", 140, 40),
        R("AHM", "AUR", 115, 60), R("NAS", "AUR", 180, 50), R("AUR", "JAL", 160, 50),
        R("AUR", "NAN", 270, 40), R("JAL", "AKO", 230, 40), R("AKO", "AMR", 100, 60),
        R("AMR", "NAG", 155, 80), R("AHM", "SOL", 230, 40), R("NAS", "JAL", 250, 40),
        R("AKO", "NAN", 250, 30),
    ]
    return Network({a.id: a for a in areas}, roads, ["PUN", "NAG"], "Maharashtra Districts (16)", geo=True)


def kerala() -> Network:
    # Populations: approx. Census 2011. Risk scores are illustrative, not measured.
    A = Area
    d = [
        ("TVM", "Thiruvananthapuram", 3_301_427, 0.62, 8.52, 76.94), ("KLM", "Kollam", 2_635_375, 0.48, 8.89, 76.61),
        ("PTA", "Pathanamthitta", 1_197_412, 0.35, 9.26, 76.79), ("ALP", "Alappuzha", 2_127_789, 0.52, 9.49, 76.34),
        ("KTM", "Kottayam", 1_974_551, 0.45, 9.59, 76.52), ("IDK", "Idukki", 1_108_974, 0.30, 9.85, 76.97),
        ("EKM", "Ernakulam", 3_282_388, 0.78, 9.98, 76.28), ("TSR", "Thrissur", 3_121_200, 0.58, 10.52, 76.21),
        ("PLK", "Palakkad", 2_809_934, 0.50, 10.78, 76.65), ("MLP", "Malappuram", 4_112_920, 0.66, 11.07, 76.07),
        ("KZH", "Kozhikode", 3_086_293, 0.72, 11.26, 75.78), ("WYD", "Wayanad", 817_420, 0.38, 11.69, 76.08),
        ("KNR", "Kannur", 2_523_003, 0.55, 11.87, 75.37), ("KSD", "Kasaragod", 1_307_375, 0.46, 12.50, 74.99),
    ]
    depots = {"TVM", "EKM", "KZH"}
    areas = [A(i, n + (" (Depot)" if i in depots else ""), p, r, 0 if i in depots else round(p * 0.2 / 1000),
               lon, lat) for i, n, p, r, lat, lon in d]
    by = {a.id: a for a in areas}
    links = ["TVM-KLM", "KLM-PTA", "KLM-ALP", "PTA-KTM", "PTA-IDK", "ALP-KTM", "ALP-EKM", "KTM-EKM", "KTM-IDK",
             "IDK-EKM", "EKM-TSR", "TSR-PLK", "TSR-MLP", "PLK-MLP", "PLK-EKM", "MLP-KZH", "KZH-WYD", "KZH-KNR",
             "KNR-KSD", "WYD-KNR", "WYD-MLP", "TVM-PTA"]
    roads = []
    for link in links:
        u, v = link.split("-")
        a, b = by[u], by[v]
        km = 6371 * 2 * math.asin(math.sqrt(math.sin(math.radians(b.y - a.y) / 2) ** 2 + math.cos(math.radians(a.y))
                                           * math.cos(math.radians(b.y)) * math.sin(math.radians(b.x - a.x) / 2) ** 2))
        roads.append(Road(u, v, round(km * 1.3), 10 + round(min(a.population, b.population) / 1e6 * 25)))
    return Network({a.id: a for a in areas}, roads, sorted(depots), "Kerala Districts (14)", geo=True)


# ------------------------------------------------------------------ larger real-place datasets
def haversine_km(a: Area, b: Area) -> float:
    dlat, dlon = math.radians(b.y - a.y), math.radians(b.x - a.x)
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a.y)) * math.cos(math.radians(b.y)) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def estimated_roads(areas: list[Area], k: int = 3, detour: float = 1.3, no_road: set[str] = frozenset()) -> list[Road]:
    """Road links where no road data is bundled: each area joins its k nearest neighbours, then
    the cheapest links between leftover pieces are added (Kruskal) so the network is connected.
    Distance = straight line x `detour` (roads are rarely straight); capacity grows with the
    smaller population. Areas in `no_road` (islands) get no roads at all."""
    from core.graph_structure import UnionFind
    land = [a for a in areas if a.id not in no_road]
    pairs: set[tuple[str, str]] = set()
    for a in land:
        near = sorted((b for b in land if b.id != a.id), key=lambda b: haversine_km(a, b))[:k]
        pairs.update(tuple(sorted((a.id, b.id))) for b in near)
    by = {a.id: a for a in land}
    uf = UnionFind(by)
    for u, v in pairs:
        uf.union(u, v)
    for u, v in sorted(((x.id, y.id) for i, x in enumerate(land) for y in land[i + 1:]),
                       key=lambda e: haversine_km(by[e[0]], by[e[1]])):
        if uf.union(u, v):
            pairs.add((u, v))
    roads = []
    for u, v in sorted(pairs):
        a, b = by[u], by[v]
        roads.append(Road(u, v, round(haversine_km(a, b) * detour), 10 + round(min(a.population, b.population) / 1e6 * 25)))
    return roads


def maharashtra_all() -> Network:
    # All 36 districts. Populations: approx. Census 2011 (Thane and Palghar split as in 2014).
    # Risk scores are illustrative (higher in dense urban districts), not measured.
    # Road distances are estimated (straight line x 1.3), not taken from road data.
    d = [
        ("MUC", "Mumbai City", 3_085_411, 0.85, 18.94, 72.83), ("MUS", "Mumbai Suburban", 9_356_962, 0.85, 19.13, 72.89),
        ("THA", "Thane", 8_070_032, 0.75, 19.20, 72.97), ("PAL", "Palghar", 2_990_116, 0.50, 19.70, 72.77),
        ("RAI", "Raigad", 2_634_200, 0.48, 18.64, 72.87), ("RAT", "Ratnagiri", 1_615_069, 0.30, 16.99, 73.30),
        ("SIN", "Sindhudurg", 849_651, 0.25, 16.12, 73.68), ("PUN", "Pune", 9_429_408, 0.70, 18.52, 73.86),
        ("SAT", "Satara", 3_003_741, 0.35, 17.68, 74.00), ("SAN", "Sangli", 2_822_143, 0.38, 16.85, 74.58),
        ("KOL", "Kolhapur", 3_876_001, 0.40, 16.70, 74.24), ("SOL", "Solapur", 4_317_756, 0.45, 17.66, 75.91),
        ("AHM", "Ahmednagar", 4_543_159, 0.45, 19.09, 74.74), ("NAS", "Nashik", 6_107_187, 0.55, 20.00, 73.79),
        ("DHU", "Dhule", 2_050_862, 0.40, 20.90, 74.77), ("NDB", "Nandurbar", 1_648_295, 0.35, 21.37, 74.24),
        ("JAL", "Jalgaon", 4_229_917, 0.45, 21.00, 75.56), ("AUR", "Aurangabad", 3_701_282, 0.60, 19.88, 75.34),
        ("JLN", "Jalna", 1_959_046, 0.40, 19.84, 75.88), ("BEE", "Beed", 2_585_049, 0.40, 18.99, 75.76),
        ("OSM", "Osmanabad", 1_657_576, 0.38, 18.18, 76.04), ("LAT", "Latur", 2_454_196, 0.45, 18.40, 76.56),
        ("PAR", "Parbhani", 1_836_086, 0.40, 19.27, 76.77), ("HIN", "Hingoli", 1_177_345, 0.35, 19.72, 77.15),
        ("NAN", "Nanded", 3_361_292, 0.42, 19.15, 77.32), ("BUL", "Buldhana", 2_586_258, 0.38, 20.53, 76.18),
        ("AKO", "Akola", 1_813_906, 0.50, 20.70, 77.00), ("WAS", "Washim", 1_197_160, 0.35, 20.11, 77.13),
        ("AMR", "Amravati", 2_888_445, 0.48, 20.93, 77.75), ("YAV", "Yavatmal", 2_772_348, 0.40, 20.39, 78.12),
        ("WAR", "Wardha", 1_300_774, 0.38, 20.74, 78.60), ("NAG", "Nagpur", 4_653_570, 0.60, 21.15, 79.09),
        ("BHA", "Bhandara", 1_200_334, 0.35, 21.17, 79.65), ("GON", "Gondia", 1_322_507, 0.35, 21.46, 80.20),
        ("CHA", "Chandrapur", 2_204_307, 0.40, 19.95, 79.30), ("GAD", "Gadchiroli", 1_072_942, 0.30, 20.18, 80.00),
    ]
    depots = {"PUN", "NAG", "AUR"}
    areas = [Area(i, n + (" (Depot)" if i in depots else ""), p, r, 0 if i in depots else round(p * 0.02 / 1000), lon, lat)
             for i, n, p, r, lat, lon in d]
    return Network({a.id: a for a in areas}, estimated_roads(areas), sorted(depots),
                   "Maharashtra, all 36 districts (estimated roads)", geo=True)


def india_states() -> Network:
    # 28 states and 8 union territories. Populations: approx. Census 2011, mapped to today's units
    # (Andhra Pradesh / Telangana split, J&K / Ladakh split). Points are capitals or centres.
    # Risk scores are illustrative. Andaman & Nicobar and Lakshadweep are islands with no road.
    d = [
        ("UP", "Uttar Pradesh", 199_812_341, 0.65, 26.85, 80.95), ("MH", "Maharashtra", 112_374_333, 0.75, 19.08, 72.88),
        ("BR", "Bihar", 104_099_452, 0.60, 25.59, 85.14), ("WB", "West Bengal", 91_276_115, 0.65, 22.57, 88.36),
        ("MP", "Madhya Pradesh", 72_626_809, 0.45, 23.26, 77.41), ("TN", "Tamil Nadu", 72_147_030, 0.60, 13.08, 80.27),
        ("RJ", "Rajasthan", 68_548_437, 0.45, 26.91, 75.79), ("KA", "Karnataka", 61_095_297, 0.60, 12.97, 77.59),
        ("GJ", "Gujarat", 60_439_692, 0.60, 23.22, 72.65), ("AP", "Andhra Pradesh", 49_386_799, 0.50, 16.51, 80.52),
        ("OD", "Odisha", 41_974_218, 0.40, 20.30, 85.82), ("TG", "Telangana", 35_003_674, 0.55, 17.39, 78.49),
        ("KL", "Kerala", 33_406_061, 0.70, 8.52, 76.94), ("JH", "Jharkhand", 32_988_134, 0.40, 23.34, 85.31),
        ("AS", "Assam", 31_205_576, 0.45, 26.14, 91.79), ("PB", "Punjab", 27_743_338, 0.55, 30.90, 75.85),
        ("CG", "Chhattisgarh", 25_545_198, 0.35, 21.25, 81.63), ("HR", "Haryana", 25_351_462, 0.55, 29.06, 76.09),
        ("DL", "Delhi", 16_787_941, 0.85, 28.61, 77.21), ("JK", "Jammu and Kashmir", 12_267_032, 0.35, 34.08, 74.80),
        ("UK", "Uttarakhand", 10_086_292, 0.35, 30.32, 78.03), ("HP", "Himachal Pradesh", 6_864_602, 0.30, 31.10, 77.17),
        ("TR", "Tripura", 3_673_917, 0.35, 23.83, 91.29), ("ML", "Meghalaya", 2_966_889, 0.30, 25.58, 91.89),
        ("MN", "Manipur", 2_855_794, 0.30, 24.82, 93.94), ("NL", "Nagaland", 1_978_502, 0.30, 25.67, 94.11),
        ("GA", "Goa", 1_458_545, 0.55, 15.49, 73.83), ("AR", "Arunachal Pradesh", 1_383_727, 0.25, 27.08, 93.61),
        ("PY", "Puducherry", 1_247_953, 0.55, 11.94, 79.81), ("MZ", "Mizoram", 1_097_206, 0.25, 23.73, 92.72),
        ("CH", "Chandigarh", 1_055_450, 0.70, 30.73, 76.78), ("SK", "Sikkim", 610_577, 0.25, 27.33, 88.61),
        ("DN", "Dadra and Nagar Haveli and Daman and Diu", 585_764, 0.45, 20.42, 72.83),
        ("AN", "Andaman and Nicobar Islands", 380_581, 0.30, 11.62, 92.73),
        ("LA", "Ladakh", 274_289, 0.20, 34.15, 77.58), ("LD", "Lakshadweep", 64_473, 0.25, 10.57, 72.64),
    ]
    depots = {"MH", "TG", "DL", "WB"}          # e.g. vaccine makers around Pune and Hyderabad, plus hubs
    areas = [Area(i, n + (" (Depot)" if i in depots else ""), p, r, 0 if i in depots else round(p * 0.02 / 1000), lon, lat)
             for i, n, p, r, lat, lon in d]
    return Network({a.id: a for a in areas}, estimated_roads(areas, no_road={"AN", "LD"}), sorted(depots),
                   "India, states and union territories (estimated roads)", geo=True)


def large_region() -> Network:
    net = random_network(40, seed=7, n_warehouses=2)
    net.name = "Large Region (40 areas, generated)"
    return net


if __name__ == "__main__":
    small_city().to_json(HERE / "small_city.json")
    maharashtra().to_json(HERE / "maharashtra_districts.json")
    large_region().to_json(HERE / "large_region.json")
    kerala().to_json(HERE / "kerala_districts.json")
    maharashtra_all().to_json(HERE / "maharashtra_all_districts.json")
    india_states().to_json(HERE / "india_states.json")
    print("Datasets written to", HERE)
