from flask import Flask, render_template, request, redirect, url_for
import json
import os

from greedy_algorithm import (
    greedy_route,
    manual_route_distance,
    get_route_steps,
    saving_percentage,
    estimate_time,
    estimate_fuel,
    estimate_cost,
    DEFAULT_SPEED_KMH,
    DEFAULT_KM_PER_LITER,
    DEFAULT_FUEL_PRICE,
)

app = Flask(__name__)

# =========================
# LOAD DATASET
# =========================
_DATA_PATH = os.path.join(os.path.dirname(__file__), "bogor_logistics_dataset.json")
with open(_DATA_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

locations = data.get("locations", [])
warehouse = data.get("warehouse", {})
metadata = data.get("metadata", {})


# =========================
# LANDING PAGE
# =========================
@app.route("/")
def index():
    return render_template("index.html")


# =========================
# HALAMAN OPTIMIZER
# =========================
@app.route("/optimizer")
def optimizer():
    return render_template(
        "optimizer.html",
        locations=locations,
        warehouse=warehouse,
        default_speed=DEFAULT_SPEED_KMH,
        default_km_per_liter=DEFAULT_KM_PER_LITER,
        default_fuel_price=DEFAULT_FUEL_PRICE,
    )


# Backwards-compatible route: allow accessing /optimizer.html (some users open that URL)
@app.route('/optimizer.html')
def optimizer_html():
    return redirect(url_for('optimizer'))


# =========================
# PROSES GREEDY
# =========================
@app.route("/optimize", methods=["POST"])
def optimize():
    selected_ids  = request.form.getlist("locations")
    speed         = float(request.form.get("speed",         DEFAULT_SPEED_KMH))
    km_per_liter  = float(request.form.get("km_per_liter",  DEFAULT_KM_PER_LITER))
    fuel_price    = float(request.form.get("fuel_price",    DEFAULT_FUEL_PRICE))

    # ── Validasi input ────────────────────────────────────────
    if len(selected_ids) == 0:
        return render_template(
            "optimizer.html",
            locations=locations,
            warehouse=warehouse,
            default_speed=DEFAULT_SPEED_KMH,
            default_km_per_liter=DEFAULT_KM_PER_LITER,
            default_fuel_price=DEFAULT_FUEL_PRICE,
            error="Pilih minimal satu lokasi tujuan.",
        )

    if speed <= 0:
        return render_template(
            "optimizer.html",
            locations=locations,
            warehouse=warehouse,
            default_speed=DEFAULT_SPEED_KMH,
            default_km_per_liter=DEFAULT_KM_PER_LITER,
            default_fuel_price=DEFAULT_FUEL_PRICE,
            error="Kecepatan harus lebih dari 0 km/h.",
        )

    if km_per_liter <= 0:
        return render_template(
            "optimizer.html",
            locations=locations,
            warehouse=warehouse,
            default_speed=speed,
            default_km_per_liter=DEFAULT_KM_PER_LITER,
            default_fuel_price=fuel_price,
            error="Efisiensi BBM harus lebih dari 0 km/liter.",
        )

    if fuel_price < 0:
        return render_template(
            "optimizer.html",
            locations=locations,
            warehouse=warehouse,
            default_speed=speed,
            default_km_per_liter=km_per_liter,
            default_fuel_price=DEFAULT_FUEL_PRICE,
            error="Harga BBM tidak boleh negatif.",
        )

    # ── Kumpulkan data lokasi yang dipilih ────────────────────
    route_data = [loc for loc in locations if loc["id"] in selected_ids]

    # ── Rute Manual (urutan asli sesuai pilihan user di form) ─
    manual_ids   = selected_ids
    manual_dist  = manual_route_distance(manual_ids)
    manual_time  = estimate_time(manual_dist, speed)
    manual_fuel  = estimate_fuel(manual_dist, km_per_liter)   # liter BBM rute manual
    manual_cost  = estimate_cost(manual_dist, km_per_liter, fuel_price)  # biaya rute manual
    # Build manual route sequence (warehouse -> selected in given order -> warehouse)
    nodes = {warehouse['id']: warehouse, **{loc['id']: loc for loc in locations}}
    manual_route = []
    # start warehouse
    start_wh = warehouse.copy()
    start_wh['is_warehouse'] = True
    start_wh['stop_number'] = 0
    manual_route.append(start_wh)
    # stops in user order
    for idx, mid in enumerate(manual_ids, start=1):
        node = nodes.get(mid, {}).copy()
        node['is_warehouse'] = False
        node['stop_number'] = idx
        manual_route.append(node)
    # end warehouse
    end_wh = warehouse.copy()
    end_wh['is_warehouse'] = True
    end_wh['stop_number'] = len(manual_ids) + 1
    manual_route.append(end_wh)
    manual_coords = [[p.get('latitude'), p.get('longitude')] for p in manual_route]
    manual_names = [p.get('name') for p in manual_route]
    manual_step_details = get_route_steps([warehouse['id']] + manual_ids + [warehouse['id']], speed_kmh=speed)

    # ── Rute Greedy (dioptimasi Nearest-Neighbor) ─────────────
    route, greedy_dist = greedy_route(
        route_data,
        speed_kmh=speed,
        km_per_liter=km_per_liter,
        fuel_price=fuel_price,
    )
    greedy_time = route.total_time       # total waktu terakumulasi dari step_details
    greedy_fuel = route.estimated_fuel   # estimasi BBM hasil Greedy (liter)
    greedy_cost = route.estimated_cost   # estimasi biaya BBM hasil Greedy (Rupiah)

    # ── Statistik penghematan (Greedy vs Manual) ──────────────
    saved_km   = round(manual_dist  - greedy_dist, 2)
    saved_min  = round(manual_time  - greedy_time, 1)
    saved_fuel = round(manual_fuel  - greedy_fuel, 2)   # liter BBM yang dihemat
    saved_cost = round(manual_cost  - greedy_cost, 2)   # Rupiah yang dihemat
    saved_pct  = saving_percentage(manual_dist, greedy_dist)

    # ── Koordinat & label untuk Leaflet.js ───────────────────
    route_coords = [[p["latitude"], p["longitude"]] for p in route]
    route_names  = [p["name"] for p in route]

    return render_template(
        "optimizer.html",

        # Data statis
        locations=locations,
        warehouse=warehouse,

        # Nilai default form (dikembalikan agar form tidak reset)
        default_speed=speed,
        default_km_per_liter=km_per_liter,
        default_fuel_price=fuel_price,

        # Input user
        selected_ids=selected_ids,
        speed=speed,
        km_per_liter=km_per_liter,
        fuel_price=fuel_price,

        # Hasil Greedy
        route=route,                         # RouteResult — list of dict (Leaflet-ready)
        route_coords=route_coords,           # [[lat, lon], ...] untuk polyline Leaflet
        route_names=route_names,             # ["Gudang", "Toko A", ...] untuk label popup
        step_details=route.step_details,     # detail tiap segmen untuk tabel
        total_distance=round(greedy_dist, 2),
        estimated_time=round(greedy_time, 1),
        estimated_fuel=greedy_fuel,          # liter BBM rute Greedy
        estimated_cost=greedy_cost,          # biaya BBM rute Greedy (Rupiah)

        # Rute Manual (pembanding)
        manual_distance=manual_dist,
        manual_time=manual_time,
        manual_fuel=manual_fuel,             # liter BBM rute manual
        manual_cost=manual_cost,             # biaya BBM rute manual (Rupiah)
        manual_route=manual_route,
        manual_coords=manual_coords,
        manual_names=manual_names,
        manual_step_details=manual_step_details,

        # Statistik penghematan
        saved_km=saved_km,
        saved_min=saved_min,
        saved_fuel=saved_fuel,               # liter BBM yang dihemat
        saved_cost=saved_cost,               # Rupiah yang dihemat
        saved_pct=saved_pct,
        is_optimized=saved_km > 0,
    )


# =========================
# ERROR PAGES
# =========================
@app.errorhandler(404)
def page_not_found(error):
    return render_template("404.html"), 404


# =========================
# RUN
# =========================
if __name__ == "__main__":
    app.run(debug=True)