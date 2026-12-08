from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import csv
import io
import math
import random
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DB = ROOT / "apix.db"
ROUTES = [
    ("DEL-BOM", "DEL", "BOM", "Delhi", "Mumbai", 5920, 1.25),
    ("BLR-DEL", "BLR", "DEL", "Bengaluru", "Delhi", 7480, 1.10),
    ("BOM-GOI", "BOM", "GOI", "Mumbai", "Goa", 4260, .82),
    ("HYD-MAA", "HYD", "MAA", "Hyderabad", "Chennai", 3890, .75),
]
SOURCES = [("Simulated Airline API A", "airline"), ("Simulated Airline API B", "airline"), ("Simulated Airline API C", "airline"), ("Simulated OTA API", "ota")]
BOOKING_WINDOWS = (1, 7, 15, 30, 45)


def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY, route_id TEXT, source TEXT, source_type TEXT,
            travel_date TEXT, observed_at TEXT, total_fare REAL, base_fare REAL,
            taxes REAL, booking_window INTEGER, scenario_note TEXT DEFAULT '')""")
        columns = {row[1] for row in db.execute("PRAGMA table_info(observations)")}
        if "scenario_note" not in columns:
            db.execute("ALTER TABLE observations ADD COLUMN scenario_note TEXT DEFAULT ''")
        db.execute("CREATE INDEX IF NOT EXISTS idx_observations_date ON observations(observed_at)")
        db.execute("CREATE TABLE IF NOT EXISTS route_weights (route_id TEXT PRIMARY KEY, weight REAL NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS dgca_reference (month TEXT NOT NULL, route_id TEXT NOT NULL, average_fare REAL NOT NULL, PRIMARY KEY(month, route_id))")
        for route in ROUTES:
            db.execute("INSERT OR IGNORE INTO route_weights(route_id,weight) VALUES(?,?)", (route[0], route[6] * 25))
        if db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]:
            return
        # Simulated airline API dataset: 365 days × 4 routes × 4 sources × 5 booking windows.
        rng = random.Random(20261208)
        today = date.today()
        start = today - timedelta(days=364)
        now = datetime.now().astimezone()
        events = [
            (date(2025, 12, 25), "Christmas holiday travel demand", .15),
            (date(2026, 1, 1), "New Year holiday travel demand", .16),
            (date(2026, 3, 4), "Holi travel demand", .13),
            (date(2026, 10, 20), "Dussehra travel demand", .13),
            (date(2026, 11, 8), "Diwali (Deepavali) travel demand", .18),
            (date(2026, 12, 25), "Christmas holiday travel demand", .15),
            (date(2027, 1, 1), "New Year holiday travel demand", .16),
        ]
        route_patterns = {
            # Distinct annual demand signatures by market: business, family, leisure, and regional-festival routes.
            "DEL-BOM": {"wave": .035, "phase": 15, "monthly": {10:.035, 11:.045, 12:.015}},
            "BLR-DEL": {"wave": .075, "phase": 85, "monthly": {5:.075, 6:.085, 10:.025, 11:.055}},
            "BOM-GOI": {"wave": .12, "phase": 255, "monthly": {5:.06, 6:.03, 7:-.075, 8:-.065, 9:-.025, 12:.11, 1:.08}},
            "HYD-MAA": {"wave": .065, "phase": 155, "monthly": {1:.07, 3:.025, 10:.045, 11:.065}},
        }
        event_sensitivity = {
            "Diwali (Deepavali) travel demand": {"DEL-BOM":1.0,"BLR-DEL":1.15,"BOM-GOI":.55,"HYD-MAA":1.3},
            "Dussehra travel demand": {"DEL-BOM":.75,"BLR-DEL":.95,"BOM-GOI":.55,"HYD-MAA":1.2},
            "Holi travel demand": {"DEL-BOM":.7,"BLR-DEL":.9,"BOM-GOI":.4,"HYD-MAA":1.25},
            "Christmas holiday travel demand": {"DEL-BOM":.7,"BLR-DEL":.8,"BOM-GOI":1.45,"HYD-MAA":.6},
            "New Year holiday travel demand": {"DEL-BOM":.75,"BLR-DEL":.85,"BOM-GOI":1.5,"HYD-MAA":.65},
        }
        for day_no in range(365):
            observed_day = start + timedelta(days=day_no)
            seasonal = {1: .02, 2: -.02, 3: -.01, 4: -.03, 5: .10, 6: .12,
                        7: -.08, 8: -.09, 9: -.04, 10: .05, 11: .09, 12: .14}[observed_day.month]
            for route_id, origin, dest, city_a, city_b, baseline, weight in ROUTES:
                profile = route_patterns[route_id]
                route_wave = profile["wave"] * math.sin(2 * math.pi * (day_no + profile["phase"]) / 365)
                route_month = profile["monthly"].get(observed_day.month, 0)
                for source, source_type in SOURCES:
                    source_bias = {"Simulated Airline API A": -80, "Simulated Airline API B": 40,
                                   "Simulated Airline API C": 115, "Simulated OTA API": -25}[source]
                    for window in BOOKING_WINDOWS:
                        travel_day = observed_day + timedelta(days=window)
                        weekday_factor = .035 if travel_day.weekday() in (4, 5, 6) else 0
                        lead_factor = {1: .27, 7: .16, 15: .08, 30: .015, 45: -.035}[window]
                        event_factor, event_note = 0, None
                        for event_date, event_name, event_lift in events:
                            distance = abs((travel_day - event_date).days)
                            if distance <= 12 and (event_note is None or distance < event_note[1]):
                                sensitivity = event_sensitivity.get(event_name, {}).get(route_id, 1.0)
                                event_factor = event_lift * (1 - distance / 18) * sensitivity
                                event_note = (event_name, distance)
                        if event_note:
                            driver = event_note[0]
                        elif travel_day.month in (5, 6):
                            driver = "Summer vacation travel demand"
                        elif travel_day.weekday() in (4, 5, 6):
                            driver = "Weekend travel demand"
                        elif window <= 7:
                            driver = "Short booking lead time"
                        elif travel_day.month in (7, 8):
                            driver = "Monsoon-season lower demand"
                        else:
                            driver = "Seasonal demand and seat availability"
                        summer_route_lift = {"DEL-BOM":.025,"BLR-DEL":.09,"BOM-GOI":.08,"HYD-MAA":.035}[route_id]
                        summer_lift = summer_route_lift if travel_day.month in (5, 6) else 0
                        monsoon_lift = {"DEL-BOM":-.01,"BLR-DEL":-.015,"BOM-GOI":-.06,"HYD-MAA":-.02}[route_id] if travel_day.month in (7, 8) else 0
                        fare = baseline * (1 + seasonal + route_wave + route_month + weekday_factor + lead_factor + event_factor + summer_lift + monsoon_lift)
                        fare += source_bias + rng.uniform(-170, 170)
                        fare = round(max(1800, fare), 2)
                        observed_at = (datetime.combine(observed_day, datetime.min.time(), tzinfo=now.tzinfo)
                                       + timedelta(hours=9, minutes=(day_no + window) % 60)).isoformat(timespec="seconds")
                        db.execute("""INSERT INTO observations
                            (route_id,source,source_type,travel_date,observed_at,total_fare,base_fare,taxes,booking_window,scenario_note)
                            VALUES(?,?,?,?,?,?,?,?,?,?)""",
                            (route_id, source, source_type, travel_day.isoformat(), observed_at,
                             fare, round(fare*.82, 2), round(fare*.18, 2), window, driver))



def observations(db, route=None, source_type=None, days=30):
    since = (date.today() - timedelta(days=days-1)).isoformat()
    sql = "SELECT * FROM observations WHERE date(observed_at) >= ?"
    args = [since]
    if route and route != "all":
        sql += " AND route_id = ?"; args.append(route)
    if source_type and source_type != "all":
        sql += " AND source_type = ?"; args.append(source_type)
    sql += " ORDER BY observed_at"
    return [dict(row) for row in db.execute(sql, args).fetchall()]


def configured_weights(db):
    stored = {row["route_id"]: float(row["weight"]) for row in db.execute("SELECT route_id,weight FROM route_weights")}
    total = sum(stored.values()) or 1
    return {route[0]: stored.get(route[0], 0) / total for route in ROUTES}


def api_data(query):
    route = query.get("route", ["all"])[0]
    source = query.get("source", ["all"])[0]
    days = int(query.get("days", ["30"])[0])
    freq = query.get("frequency", ["daily"])[0]
    days = days if freq == "daily" else (days if freq == "weekly" else max(days, 30))
    with connect() as db:
        rows = observations(db, route, source, days)
        weights = configured_weights(db)
    if not rows:
        return {"observations": [], "summary": {"index": None, "average_fare": None, "quotes": 0, "change_pct": None}, "series": [], "routes": [], "weights": weights, "mode": "simulated airline API"}
    grouped = {}
    for row in rows:
        key = row["observed_at"][:10]
        grouped.setdefault(key, {}).setdefault(row["route_id"], []).append(row)
    points = []
    for day, route_groups in grouped.items():
        all_values = [value for values in route_groups.values() for value in values]
        notes = [v.get("scenario_note", "") for v in all_values if v.get("scenario_note")]
        priority = ("Diwali (Deepavali) travel demand", "Dussehra travel demand", "Holi travel demand",
                    "Christmas holiday travel demand", "New Year holiday travel demand",
                    "Summer vacation travel demand", "Weekend travel demand", "Short booking lead time",
                    "Monsoon-season lower demand", "Seasonal demand and seat availability")
        dominant = next((name for name in priority if name in notes), "No scenario note")
        route_means = {rid: sum(v["total_fare"] for v in values)/len(values) for rid, values in route_groups.items()}
        applied = {rid: weights.get(rid, 0) for rid in route_means}
        weight_total = sum(applied.values()) or 1
        weighted_fare = sum(route_means[rid] * applied[rid] for rid in route_means) / weight_total
        points.append({"date": day, "fare": round(weighted_fare, 2), "quotes": len(all_values), "driver": dominant})
    points.sort(key=lambda x: x["date"])
    # Weekly/monthly controls aggregate actual stored observations by calendar bucket.
    if freq in ("weekly", "monthly"):
        buckets = {}
        for point in points:
            d = date.fromisoformat(point["date"])
            key = d.strftime("%Y-%W") if freq == "weekly" else d.strftime("%Y-%m")
            b = buckets.setdefault(key, {"date": point["date"], "fares": [], "quotes": 0, "drivers": []})
            b["date"] = point["date"]; b["fares"].append(point["fare"]); b["quotes"] += point["quotes"]; b["drivers"].append(point.get("driver", ""))
        driver_priority = ("Diwali (Deepavali) travel demand", "Dussehra travel demand", "Holi travel demand",
                          "Christmas holiday travel demand", "New Year holiday travel demand",
                          "Summer vacation travel demand", "Weekend travel demand", "Short booking lead time",
                          "Monsoon-season lower demand", "Seasonal demand and seat availability")
        points = [{"date":b["date"],"fare":round(sum(b["fares"])/len(b["fares"]),2),"quotes":b["quotes"],"driver":next((name for name in driver_priority if name in b["drivers"]), "Seasonal demand and seat availability")} for b in buckets.values()]
    current = points[-1]["fare"]
    first = points[0]["fare"]
    index = round(current / first * 100, 1) if first else 100
    change = round((current / first - 1) * 100, 1) if first else 0
    all_fares = [r["total_fare"] for r in rows]
    route_summaries = []
    route_ids = [r[0] for r in ROUTES] if route == "all" else [route]
    for rid in route_ids:
        route_rows = [r for r in rows if r["route_id"] == rid]
        if route_rows:
            meta = next(r for r in ROUTES if r[0] == rid)
            route_summaries.append({"id":rid,"origin":meta[1],"destination":meta[2],"name":f"{meta[3]} – {meta[4]}","fare":round(sum(r["total_fare"] for r in route_rows)/len(route_rows)),"quotes":len(route_rows),"weight_pct":round(weights.get(rid,0)*100,1)})
    return {"observations":rows,"summary":{"index":index,"average_fare":round(sum(all_fares)/len(all_fares)),"quotes":len(rows),"change_pct":change},"series":points,"routes":route_summaries,"weights":weights,"updated_at":max(r["observed_at"] for r in rows),"mode":"simulated airline API"}


def api_backtest(query):
    route = query.get("route", [""])[0].upper()
    if route not in {item[0] for item in ROUTES}:
        return {"ok":False,"error":"Choose one supported route for a DGCA comparison."}
    with connect() as db:
        rows = observations(db, route, "all", 365)
        reference = {row["month"]: float(row["average_fare"]) for row in db.execute("SELECT month,average_fare FROM dgca_reference WHERE route_id=?", (route,))}
    monthly = {}
    for row in rows:
        month = row["observed_at"][:7]
        monthly.setdefault(month, []).append(float(row["total_fare"]))
    results = []
    for month, fares in sorted(monthly.items()):
        if month not in reference:
            continue
        apix_fare = sum(fares) / len(fares)
        dgca_fare = reference[month]
        difference = apix_fare - dgca_fare
        results.append({"month":month,"apix_fare":round(apix_fare,2),"dgca_fare":round(dgca_fare,2),"difference":round(difference,2),"error_pct":round(abs(difference)/dgca_fare*100,2) if dgca_fare else 0})
    mean_error = sum(row["error_pct"] for row in results) / len(results) if results else 0
    return {"ok":True,"route":route,"rows":results,"mean_absolute_percentage_error":round(mean_error,2)}


class Handler(BaseHTTPRequestHandler):
    def send(self, body, status=200, content_type="application/json; charset=utf-8"):
        payload = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status); self.send_header("Content-Type", content_type); self.send_header("Content-Length", str(len(payload))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(payload)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/dashboard":
            try: self.send(json.dumps(api_data(parse_qs(parsed.query))))
            except Exception as exc: self.send(json.dumps({"error":str(exc)}), 400)
        elif parsed.path == "/api/config/weights":
            with connect() as db:
                weights = configured_weights(db)
            routes = [{"id":r[0],"origin":r[1],"destination":r[2],"name":f"{r[3]} – {r[4]}","weight":round(weights[r[0]]*100,1)} for r in ROUTES]
            self.send(json.dumps({"routes":routes,"total":100}))
        elif parsed.path == "/api/backtest":
            try: self.send(json.dumps(api_backtest(parse_qs(parsed.query))))
            except Exception as exc: self.send(json.dumps({"ok":False,"error":str(exc)}), 400)
        elif parsed.path == "/api/template.csv":
            template = "route_id,source,source_type,travel_date,observed_at,total_fare,base_fare,taxes,booking_window\n"
            self.send(template, content_type="text/csv; charset=utf-8")
        elif parsed.path == "/api/health":
            with connect() as db: count = db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            self.send(json.dumps({"status":"ok","stored_observations":count,"data_mode":"simulated airline API","live_sources_connected":False,"scheduled_jobs_configured":False}))
        elif parsed.path in ("/", "/index.html"):
            self.send((ROOT/"index.html").read_bytes(), content_type="text/html; charset=utf-8")
        elif parsed.path == "/app.js": self.send((ROOT/"app.js").read_bytes(), content_type="text/javascript; charset=utf-8")
        elif parsed.path == "/styles.css": self.send((ROOT/"styles.css").read_bytes(), content_type="text/css; charset=utf-8")
        else: self.send("Not found",404,"text/plain; charset=utf-8")

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/import", "/api/config/weights", "/api/dgca/import"):
            self.send(json.dumps({"error":"Not found"}), 404); return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 2_000_000: raise ValueError("CSV is too large (limit 2 MB).")
            payload = self.rfile.read(length).decode("utf-8-sig")
            if path == "/api/config/weights":
                data = json.loads(payload)
                supplied = data.get("weights", {})
                expected = {r[0] for r in ROUTES}
                if set(supplied) != expected: raise ValueError("Provide a weight for every supported route.")
                weights = {key:float(value) for key,value in supplied.items()}
                if any(value < 0 or value > 100 for value in weights.values()): raise ValueError("Each route weight must be between 0 and 100.")
                if abs(sum(weights.values()) - 100) > 0.05: raise ValueError("Route weights must total 100%.")
                with connect() as db:
                    db.executemany("INSERT OR REPLACE INTO route_weights(route_id,weight) VALUES(?,?)", weights.items())
                self.send(json.dumps({"saved":True,"weights":weights})); return
            if path == "/api/dgca/import":
                reader = csv.DictReader(io.StringIO(payload))
                required = {"month","route_id","average_fare"}
                if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
                    raise ValueError("DGCA CSV needs month,route_id,average_fare columns.")
                parsed = []
                for line,row in enumerate(reader,2):
                    month = row["month"].strip()
                    if len(month)!=7 or month[4]!="-": raise ValueError(f"Row {line}: month must use YYYY-MM format.")
                    date.fromisoformat(month+"-01")
                    route_id = row["route_id"].strip().upper()
                    if route_id not in {r[0] for r in ROUTES}: raise ValueError(f"Row {line}: unsupported route_id {route_id}.")
                    fare = float(row["average_fare"])
                    if fare <= 0: raise ValueError(f"Row {line}: average_fare must be positive.")
                    parsed.append((month,route_id,fare))
                if not parsed: raise ValueError("DGCA CSV has no reference rows.")
                with connect() as db:
                    db.executemany("INSERT OR REPLACE INTO dgca_reference(month,route_id,average_fare) VALUES(?,?,?)",parsed)
                self.send(json.dumps({"imported":len(parsed)}),201); return
            reader = csv.DictReader(io.StringIO(payload))
            required = {"route_id", "source", "source_type", "travel_date", "observed_at", "total_fare", "base_fare", "taxes", "booking_window"}
            if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
                raise ValueError("CSV is missing required columns. Download the template for the exact format.")
            parsed_rows = []
            for line, row in enumerate(reader, 2):
                route_id = row["route_id"].strip().upper()
                if route_id not in {r[0] for r in ROUTES}: raise ValueError(f"Row {line}: unsupported route_id {route_id}.")
                source = row["source"].strip()
                source_type = row["source_type"].strip().lower()
                if not source or source_type not in ("airline", "ota"): raise ValueError(f"Row {line}: source is required and source_type must be airline or ota.")
                travel = date.fromisoformat(row["travel_date"].strip())
                observed = datetime.fromisoformat(row["observed_at"].strip())
                total, base, taxes = (float(row[k]) for k in ("total_fare", "base_fare", "taxes"))
                window = int(row["booking_window"])
                if total <= 0 or base < 0 or taxes < 0 or window < 0: raise ValueError(f"Row {line}: fares must be positive and booking_window non-negative.")
                parsed_rows.append((route_id, source, source_type, travel.isoformat(), observed.isoformat(timespec="seconds"), total, base, taxes, window))
            if not parsed_rows: raise ValueError("CSV contains no observation rows.")
            with connect() as db:
                db.executemany("INSERT INTO observations(route_id,source,source_type,travel_date,observed_at,total_fare,base_fare,taxes,booking_window) VALUES(?,?,?,?,?,?,?,?,?)", parsed_rows)
            self.send(json.dumps({"imported":len(parsed_rows)}), 201)
        except Exception as exc:
            self.send(json.dumps({"error":str(exc)}), 400)

    def log_message(self, fmt, *args): print(f"[{self.log_date_time_string()}] {fmt % args}")


if __name__ == "__main__":
    initialize()
    host, port = "127.0.0.1", 8765
    print(f"APIx running at http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
