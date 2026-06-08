"""
greedy_algorithm.py
====================
SmartRoute Bogor — Optimasi Rute Distribusi Barang Multi-Tujuan
Menggunakan Algoritma Greedy Nearest-Neighbor (NNA).

Dipanggil dari app.py:
    from greedy_algorithm import greedy_route
    route, total_distance = greedy_route(route_data)

Dikembangkan sebagai bagian dari proyek:
"Implementasi Algoritma Greedy untuk Optimasi Rute Distribusi Barang
Multi-Tujuan di Kota Bogor Berbasis Web"
"""

import json
import math
import os

# ─────────────────────────────────────────────────────────────
# LOAD DATASET (sekali saat module di-import)
# The loader is resilient to small structure changes in the uploaded
# JSON: it will use the provided distance_matrix when complete, and
# otherwise regenerate a distance matrix from coordinates using
# haversine() × road_factor found in metadata (fallback = 1.35).
# TIME_MATRIX is intentionally not used in runtime calculations —
# time is recomputed from distance + speed to stay consistent.
# ─────────────────────────────────────────────────────────────
_DATA_PATH = os.path.join(os.path.dirname(__file__), "bogor_logistics_dataset.json")
with open(_DATA_PATH, "r", encoding="utf-8") as _f:
    _DATA = json.load(_f)

# Basic dataset pieces
WAREHOUSE = _DATA.get("warehouse") or {"id": "W00", "name": "Gudang", "latitude": 0.0, "longitude": 0.0}
LOCATIONS_LIST = _DATA.get("locations", [])

# Build lookup by id for fast access
ALL_LOCATIONS = {loc["id"]: loc for loc in LOCATIONS_LIST}

# Read road factor from metadata if present
ROAD_FACTOR = 1.35
try:
    ROAD_FACTOR = float(_DATA.get("metadata", {}).get("road_factor", ROAD_FACTOR))
except Exception:
    ROAD_FACTOR = 1.35

# Distance matrix: may be missing or partial in the uploaded JSON.
# If incomplete, regenerate a full matrix from coordinates.
_raw_matrix = _DATA.get("distance_matrix")


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Hitung jarak lurus (km) antara dua koordinat GPS menggunakan Formula Haversine.
    """
    R = 6371  # Jari-jari bumi (km)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))


def _build_distance_matrix(nodes: dict, road_factor: float) -> dict:
    """Build a full nested dict distance matrix from nodes using haversine*road_factor."""
    mat = {}
    ids = list(nodes.keys())
    for a in ids:
        mat[a] = {}
        for b in ids:
            if a == b:
                mat[a][b] = 0.0
            else:
                na = nodes[a]
                nb = nodes[b]
                d = haversine(na["latitude"], na["longitude"], nb["latitude"], nb["longitude"]) * road_factor
                mat[a][b] = round(d, 2)
    return mat

# Compose nodes including warehouse
_nodes = {WAREHOUSE["id"]: WAREHOUSE, **ALL_LOCATIONS}

if isinstance(_raw_matrix, dict):
    # Quick sanity: check that matrix has entries for all node ids
    missing = False
    for nid in _nodes.keys():
        if nid not in _raw_matrix or not isinstance(_raw_matrix.get(nid), dict):
            missing = True
            break
    if missing:
        DISTANCE_MATRIX = _build_distance_matrix(_nodes, ROAD_FACTOR)
    else:
        DISTANCE_MATRIX = _raw_matrix
else:
    DISTANCE_MATRIX = _build_distance_matrix(_nodes, ROAD_FACTOR)


DEFAULT_SPEED_KMH = float(_DATA.get("metadata", {}).get("avg_vehicle_speed_kmh", 30))
DEFAULT_KM_PER_LITER = float(_DATA.get("metadata", {}).get("default_km_per_liter", 40)) if _DATA.get("metadata") else 40
DEFAULT_FUEL_PRICE = float(_DATA.get("metadata", {}).get("default_fuel_price", 13000)) if _DATA.get("metadata") else 13000


# ─────────────────────────────────────────────────────────────
# KELAS HASIL RUTE — list dengan atribut tambahan
# ─────────────────────────────────────────────────────────────
class RouteResult(list):
    """
    Subclass list biasa yang menyimpan atribut tambahan hasil optimasi.
    """

    def __init__(self, items=None):
        super().__init__(items or [])
        self.step_details = []
        self.total_time = 0.0
        self.speed_kmh = DEFAULT_SPEED_KMH
        self.estimated_fuel = 0.0
        self.estimated_cost = 0.0


def get_distance(id_a: str, id_b: str) -> float:
    """
    Ambil jarak (km) antara dua lokasi berdasarkan ID-nya.

    Strategi pencarian jarak (urutan prioritas):
    1. Cari di distance_matrix dari dataset JSON (data riil jalan raya).
    2. Fallback ke Haversine × ROAD_FACTOR jika pasangan tidak ada di matriks.
    """
    try:
        return DISTANCE_MATRIX[id_a][id_b]
    except Exception:
        nodes = {WAREHOUSE["id"]: WAREHOUSE, **ALL_LOCATIONS}
        if id_a in nodes and id_b in nodes:
            a, b = nodes[id_a], nodes[id_b]
            return round(haversine(a["latitude"], a["longitude"], b["latitude"], b["longitude"]) * ROAD_FACTOR, 2)
        return 0.0


def get_time(id_a: str, id_b: str, speed_kmh: float = DEFAULT_SPEED_KMH) -> float:
    dist = get_distance(id_a, id_b)
    return round((dist / speed_kmh) * 60, 1)


def estimate_time(distance_km: float, speed_kmh: float = DEFAULT_SPEED_KMH) -> float:
    return round((distance_km / speed_kmh) * 60, 1)


def estimate_fuel(distance_km: float, km_per_liter: float = DEFAULT_KM_PER_LITER) -> float:
    if km_per_liter <= 0:
        return 0.0
    return round(distance_km / km_per_liter, 2)


def estimate_cost(distance_km: float, km_per_liter: float = DEFAULT_KM_PER_LITER, fuel_price: float = DEFAULT_FUEL_PRICE) -> float:
    liter = estimate_fuel(distance_km, km_per_liter)
    return round(liter * fuel_price, 2)


def greedy_route(route_data: list, speed_kmh: float = DEFAULT_SPEED_KMH, km_per_liter: float = DEFAULT_KM_PER_LITER, fuel_price: float = DEFAULT_FUEL_PRICE) -> tuple:
    if not route_data:
        return RouteResult(), 0.0

    warehouse_id = WAREHOUSE["id"]

    start = WAREHOUSE.copy()
    start["is_warehouse"] = True
    start["stop_number"] = 0

    unvisited = [loc.copy() for loc in route_data]
    for loc in unvisited:
        loc["is_warehouse"] = False

    current = start
    visited = [start]
    total_dist = 0.0
    step_details = []
    stop_num = 1

    while unvisited:
        nearest = None
        nearest_dist = float("inf")
        for candidate in unvisited:
            d = get_distance(current["id"], candidate["id"])
            if d < nearest_dist:
                nearest_dist = d
                nearest = candidate

        seg_time = get_time(current["id"], nearest["id"], speed_kmh)

        step_details.append({
            "step": len(step_details) + 1,
            "from_id": current["id"],
            "from_name": current["name"],
            "to_id": nearest["id"],
            "to_name": nearest["name"],
            "distance_km": nearest_dist,
            "time_minutes": seg_time,
        })

        nearest["stop_number"] = stop_num
        stop_num += 1
        total_dist += nearest_dist
        current = nearest
        unvisited.remove(nearest)
        visited.append(nearest)

    return_dist = get_distance(current["id"], warehouse_id)
    return_time = get_time(current["id"], warehouse_id, speed_kmh)

    step_details.append({
        "step": len(step_details) + 1,
        "from_id": current["id"],
        "from_name": current["name"],
        "to_id": warehouse_id,
        "to_name": WAREHOUSE["name"],
        "distance_km": return_dist,
        "time_minutes": return_time,
    })

    total_dist += return_dist

    end = WAREHOUSE.copy()
    end["is_warehouse"] = True
    end["stop_number"] = stop_num
    visited.append(end)

    total_time = round(sum(step["time_minutes"] for step in step_details), 1)

    total_distance_rounded = round(total_dist, 2)
    fuel = estimate_fuel(total_distance_rounded, km_per_liter)
    cost = estimate_cost(total_distance_rounded, km_per_liter, fuel_price)

    result = RouteResult(visited)
    result.step_details = step_details
    result.total_time = total_time
    result.speed_kmh = speed_kmh
    result.estimated_fuel = fuel
    result.estimated_cost = cost

    return result, total_distance_rounded


def manual_route_distance(ordered_ids: list) -> float:
    warehouse_id = WAREHOUSE["id"]
    ids = [warehouse_id] + list(ordered_ids) + [warehouse_id]
    return round(sum(get_distance(ids[i], ids[i + 1]) for i in range(len(ids) - 1)), 2)


def get_route_steps(route_ids: list, speed_kmh: float = DEFAULT_SPEED_KMH) -> list:
    nodes = {WAREHOUSE["id"]: WAREHOUSE, **ALL_LOCATIONS}
    steps = []
    for i in range(len(route_ids) - 1):
        a_id, b_id = route_ids[i], route_ids[i + 1]
        a = nodes.get(a_id, {"name": a_id})
        b = nodes.get(b_id, {"name": b_id})
        dist = get_distance(a_id, b_id)
        steps.append({
            "step": i + 1,
            "from_id": a_id,
            "from_name": a.get("name", a_id),
            "to_id": b_id,
            "to_name": b.get("name", b_id),
            "distance_km": dist,
            "time_minutes": get_time(a_id, b_id, speed_kmh),
        })
    return steps


def saving_percentage(manual_dist: float, greedy_dist: float) -> float:
    if manual_dist <= 0:
        return 0.0
    return round((1 - greedy_dist / manual_dist) * 100, 2)


if __name__ == "__main__":
    sample_ids = ["L01", "L21", "L26", "L19", "L06"]
    sample_locs = [ALL_LOCATIONS[i] for i in sample_ids]

    print("=" * 60)
    print("  SmartRoute Bogor — TEST greedy_route()")
    print("=" * 60)
    print(f"Input  : {[l['name'] for l in sample_locs]}")
    print(f"Speed  : 30 km/h\n")

    route, dist = greedy_route(sample_locs, speed_kmh=30)

    print("Rute Greedy (Nearest-Neighbor):")
    for p in route:
        tag = " ← GUDANG" if p.get("is_warehouse") else ""
        print(f"  [{p['stop_number']}] {p['name']}{tag}")

    print(f"\nTotal jarak      : {dist} km")
    print(f"Total waktu      : {route.total_time} menit")
    print(f"Estimasi BBM     : {route.estimated_fuel} liter")
    print(f"Estimasi biaya   : Rp {route.estimated_cost:,.0f}")

    print("\nDetail segmen:")
    for s in route.step_details:
        print(f"  {s['step']}. {s['from_name']} → {s['to_name']}"
              f"  |  {s['distance_km']} km  |  {s['time_minutes']} mnt")

    man_dist = manual_route_distance(sample_ids)
    print(f"\nJarak manual     : {man_dist} km")
    print(f"Jarak greedy     : {dist} km")
    print(f"Penghematan      : {saving_percentage(man_dist, dist)}%")


def get_time(id_a: str, id_b: str, speed_kmh: float = DEFAULT_SPEED_KMH) -> float:
    """
    Hitung waktu tempuh (menit) dari dua lokasi berdasarkan jarak dan kecepatan.

    Waktu dihitung dari get_distance() dan kecepatan kendaraan agar selalu
    konsisten dengan step_details saat user mengubah kecepatan.

    Parameters
    ----------
    id_a : str
        ID lokasi asal.
    id_b : str
        ID lokasi tujuan.
    speed_kmh : float
        Kecepatan kendaraan dalam km/h (default: 30 km/h).

    Returns
    -------
    float
        Waktu tempuh dalam menit (dibulatkan 1 desimal).
    """
    dist = get_distance(id_a, id_b)
    return round((dist / speed_kmh) * 60, 1)


def estimate_time(distance_km: float, speed_kmh: float = DEFAULT_SPEED_KMH) -> float:
    """
    Konversi jarak (km) ke waktu tempuh (menit) berdasarkan kecepatan.

    Parameters
    ----------
    distance_km : float
        Jarak dalam kilometer.
    speed_kmh : float
        Kecepatan kendaraan dalam km/h (default: 30 km/h).

    Returns
    -------
    float
        Waktu tempuh dalam menit (dibulatkan 1 desimal).
    """
    return round((distance_km / speed_kmh) * 60, 1)


# ─────────────────────────────────────────────────────────────
# UTILITAS BAHAN BAKAR & BIAYA
# ─────────────────────────────────────────────────────────────
def estimate_fuel(distance_km: float, km_per_liter: float = DEFAULT_KM_PER_LITER) -> float:
    """
    Estimasi konsumsi bahan bakar minyak (BBM) berdasarkan total jarak tempuh.

    Parameters
    ----------
    distance_km : float
        Total jarak perjalanan dalam kilometer.
    km_per_liter : float
        Efisiensi kendaraan dalam km per liter (default: 40 km/liter).

    Returns
    -------
    float
        Estimasi BBM yang dibutuhkan dalam liter (dibulatkan 2 desimal).
    """
    if km_per_liter <= 0:
        return 0.0
    return round(distance_km / km_per_liter, 2)


def estimate_cost(
    distance_km: float,
    km_per_liter: float = DEFAULT_KM_PER_LITER,
    fuel_price: float = DEFAULT_FUEL_PRICE
) -> float:
    """
    Estimasi biaya bahan bakar (Rupiah) berdasarkan total jarak dan harga BBM.

    Menggunakan hasil estimate_fuel() untuk konsistensi perhitungan.

    Parameters
    ----------
    distance_km : float
        Total jarak perjalanan dalam kilometer.
    km_per_liter : float
        Efisiensi kendaraan dalam km per liter (default: 40 km/liter).
    fuel_price : float
        Harga BBM per liter dalam Rupiah (default: Rp 13.000/liter).

    Returns
    -------
    float
        Estimasi biaya BBM dalam Rupiah (dibulatkan 2 desimal).
    """
    liter = estimate_fuel(distance_km, km_per_liter)
    return round(liter * fuel_price, 2)


# ─────────────────────────────────────────────────────────────
# ALGORITMA GREEDY NEAREST-NEIGHBOR
# ─────────────────────────────────────────────────────────────
def greedy_route(
    route_data: list,
    speed_kmh: float = DEFAULT_SPEED_KMH,
    km_per_liter: float = DEFAULT_KM_PER_LITER,
    fuel_price: float = DEFAULT_FUEL_PRICE
) -> tuple:
    """
    Menghasilkan rute distribusi optimal menggunakan Algoritma Greedy Nearest-Neighbor.

    Prinsip kerja:
    Dari posisi saat ini, selalu pilih lokasi tujuan yang belum dikunjungi
    dengan jarak terpendek (nearest neighbor), lalu ulangi sampai semua
    tujuan selesai dikunjungi, kemudian kembali ke gudang asal.

    Parameters
    ----------
    route_data : list of dict
        Lokasi tujuan yang dipilih user dari form optimizer.
        Setiap dict minimal berisi:
            {"id": "L01", "name": "...", "latitude": ..., "longitude": ...}
    speed_kmh : float
        Kecepatan kendaraan (km/h). Dikirim dari form app.py
        via request.form.get("speed"). Default: 30 km/h.
    km_per_liter : float
        Efisiensi BBM kendaraan (km/liter). Default: 40 km/liter.
    fuel_price : float
        Harga BBM per liter (Rupiah). Default: Rp 13.000/liter.

    Returns
    -------
    tuple : (RouteResult, float)
        RouteResult
            List lokasi terurut hasil Greedy (gudang → tujuan → ... → gudang).
            Setiap item memiliki field Leaflet-ready:
                id, name, latitude, longitude, stop_number, is_warehouse.
            Atribut tambahan:
                .step_details    → detail tiap segmen perjalanan
                .total_time      → total waktu tempuh (menit)
                .speed_kmh       → kecepatan yang digunakan
                .estimated_fuel  → estimasi konsumsi BBM (liter)
                .estimated_cost  → estimasi biaya BBM (Rupiah)
        float
            Total jarak tempuh seluruh rute dalam kilometer.

    Kompleksitas Waktu: O(n²) — optimal untuk n ≤ 50 titik pengiriman.
    """

    if not route_data:
        return RouteResult(), 0.0

    # ── Inisialisasi: titik awal dan akhir selalu gudang ─────
    warehouse_id = WAREHOUSE["id"]   # Gunakan ID gudang dinamis dari dataset

    start = WAREHOUSE.copy()
    start["is_warehouse"] = True
    start["stop_number"]  = 0        # Nomor urut 0 = gudang keberangkatan

    # Salin seluruh lokasi tujuan agar data asli tidak termutasi
    unvisited = [loc.copy() for loc in route_data]
    for loc in unvisited:
        loc["is_warehouse"] = False  # Tandai bukan gudang

    current      = start
    visited      = [start]
    total_dist   = 0.0
    step_details = []
    stop_num     = 1  # Penomoran tujuan mulai dari 1

    # ── Implementasi Greedy Nearest-Neighbor ─────────────────
    while unvisited:

        # Cari lokasi terdekat yang belum dikunjungi
        nearest      = None
        nearest_dist = float("inf")

        for candidate in unvisited:
            d = get_distance(current["id"], candidate["id"])
            # Pilih kandidat dengan jarak terpendek (greedy choice)
            if d < nearest_dist:
                nearest_dist = d
                nearest      = candidate

        # Hitung waktu tempuh segmen ini sesuai kecepatan kendaraan
        seg_time = get_time(current["id"], nearest["id"], speed_kmh)

        # Simpan detail segmen untuk ditampilkan di tabel dan dashboard
        step_details.append({
            "step"         : len(step_details) + 1,
            "from_id"      : current["id"],
            "from_name"    : current["name"],
            "to_id"        : nearest["id"],
            "to_name"      : nearest["name"],
            "distance_km"  : nearest_dist,
            "time_minutes" : seg_time,
        })

        # Tandai nomor urut pengiriman pada lokasi ini (dipakai marker Leaflet)
        nearest["stop_number"] = stop_num
        stop_num   += 1
        total_dist += nearest_dist
        current     = nearest
        unvisited.remove(nearest)   # Hapus dari daftar yang belum dikunjungi
        visited.append(nearest)

    # ── Kembali ke gudang setelah semua tujuan selesai ───────
    return_dist = get_distance(current["id"], warehouse_id)
    return_time = get_time(current["id"], warehouse_id, speed_kmh)

    step_details.append({
        "step"         : len(step_details) + 1,
        "from_id"      : current["id"],
        "from_name"    : current["name"],
        "to_id"        : warehouse_id,
        "to_name"      : WAREHOUSE["name"],
        "distance_km"  : return_dist,
        "time_minutes" : return_time,
    })

    total_dist += return_dist

    # ── Gudang penutup (stop_number berbeda dari gudang awal) ─
    end = WAREHOUSE.copy()
    end["is_warehouse"] = True
    end["stop_number"]  = stop_num  # Nomor terakhir = gudang kedatangan
    visited.append(end)

    # ── Hitung total waktu dari akumulasi tiap segmen ─────────
    # Pendekatan ini menjamin konsistensi: total_time selalu sama
    # dengan jumlah time_minutes pada step_details yang tampil di tabel.
    total_time = round(sum(step["time_minutes"] for step in step_details), 1)

    # ── Hitung estimasi BBM dan biaya perjalanan ──────────────
    total_distance_rounded = round(total_dist, 2)
    fuel  = estimate_fuel(total_distance_rounded, km_per_liter)
    cost  = estimate_cost(total_distance_rounded, km_per_liter, fuel_price)

    # ── Bungkus semua hasil dalam RouteResult ─────────────────
    result                = RouteResult(visited)
    result.step_details   = step_details
    result.total_time     = total_time
    result.speed_kmh      = speed_kmh
    result.estimated_fuel = fuel
    result.estimated_cost = cost

    return result, total_distance_rounded


# ─────────────────────────────────────────────────────────────
# FUNGSI BANTU TAMBAHAN
# ─────────────────────────────────────────────────────────────
def manual_route_distance(ordered_ids: list) -> float:
    """
    Hitung total jarak rute manual berdasarkan urutan ID yang sudah ditentukan user.

    Rute selalu dimulai dan diakhiri di gudang menggunakan ID gudang dinamis
    dari dataset (bukan hardcoded), sehingga tetap berfungsi jika ID gudang berubah.

    Parameters
    ----------
    ordered_ids : list of str
        Urutan ID lokasi tujuan yang ingin dihitung jaraknya.

    Returns
    -------
    float
        Total jarak perjalanan dalam kilometer (dibulatkan 2 desimal).
    """
    # Gunakan ID gudang dinamis dari dataset, bukan hardcoded "W00"
    warehouse_id = WAREHOUSE["id"]
    ids = [warehouse_id] + list(ordered_ids) + [warehouse_id]
    return round(
        sum(get_distance(ids[i], ids[i + 1]) for i in range(len(ids) - 1)), 2
    )


def get_route_steps(route_ids: list, speed_kmh: float = DEFAULT_SPEED_KMH) -> list:
    """
    Bangun list detail langkah-langkah rute dari urutan ID lokasi.

    Berguna untuk mengisi tabel perjalanan di template HTML optimizer.

    Parameters
    ----------
    route_ids : list of str
        Urutan ID lokasi (sudah termasuk gudang awal dan akhir jika diperlukan).
    speed_kmh : float
        Kecepatan kendaraan dalam km/h. Default: 30 km/h.

    Returns
    -------
    list of dict
        Setiap dict berisi: step, from_id, from_name, to_id, to_name,
        distance_km, time_minutes.
    """
    nodes = {WAREHOUSE["id"]: WAREHOUSE, **ALL_LOCATIONS}
    steps = []
    for i in range(len(route_ids) - 1):
        a_id, b_id = route_ids[i], route_ids[i + 1]
        a    = nodes.get(a_id, {"name": a_id})
        b    = nodes.get(b_id, {"name": b_id})
        dist = get_distance(a_id, b_id)
        steps.append({
            "step"         : i + 1,
            "from_id"      : a_id,
            "from_name"    : a.get("name", a_id),
            "to_id"        : b_id,
            "to_name"      : b.get("name", b_id),
            "distance_km"  : dist,
            "time_minutes" : get_time(a_id, b_id, speed_kmh),
        })
    return steps


def saving_percentage(manual_dist: float, greedy_dist: float) -> float:
    """
    Hitung persentase penghematan jarak rute Greedy dibandingkan rute manual.

    Parameters
    ----------
    manual_dist : float
        Total jarak rute manual (km).
    greedy_dist : float
        Total jarak rute hasil algoritma Greedy (km).

    Returns
    -------
    float
        Persentase penghematan (%). Positif berarti Greedy lebih efisien.
        Mengembalikan 0.0 jika manual_dist tidak valid (<= 0).
    """
    if manual_dist <= 0:
        return 0.0
    return round((1 - greedy_dist / manual_dist) * 100, 2)


# ─────────────────────────────────────────────────────────────
# QUICK TEST  →  python greedy_algorithm.py
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    sample_ids  = ["L01", "L21", "L26", "L19", "L06"]
    sample_locs = [ALL_LOCATIONS[i] for i in sample_ids]

    print("=" * 60)
    print("  SmartRoute Bogor — TEST greedy_route()")
    print("=" * 60)
    print(f"Input  : {[l['name'] for l in sample_locs]}")
    print(f"Speed  : 30 km/h\n")

    route, dist = greedy_route(sample_locs, speed_kmh=30)

    print("Rute Greedy (Nearest-Neighbor):")
    for p in route:
        tag = " ← GUDANG" if p.get("is_warehouse") else ""
        print(f"  [{p['stop_number']}] {p['name']}{tag}")

    print(f"\nTotal jarak      : {dist} km")
    print(f"Total waktu      : {route.total_time} menit")
    print(f"Estimasi BBM     : {route.estimated_fuel} liter")
    print(f"Estimasi biaya   : Rp {route.estimated_cost:,.0f}")

    print("\nDetail segmen:")
    for s in route.step_details:
        print(f"  {s['step']}. {s['from_name']} → {s['to_name']}"
              f"  |  {s['distance_km']} km  |  {s['time_minutes']} mnt")

    man_dist = manual_route_distance(sample_ids)
    print(f"\nJarak manual     : {man_dist} km")
    print(f"Jarak greedy     : {dist} km")
    print(f"Penghematan      : {saving_percentage(man_dist, dist)}%")