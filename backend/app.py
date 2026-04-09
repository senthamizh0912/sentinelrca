"""
SentinelRCA — Backend API
=========================
This is the main server. It does:
  1. Stores registered apps in a JSON database
  2. Pings their health endpoints every 30 seconds
  3. Runs RCA to find root cause
  4. Serves results to the dashboard

Think of this as the "brain" of the product.
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
import json, os, time, threading, requests
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)  # Allow dashboard to call this API

# ── Simple file-based database ────────────────────────────────────────────────
# In production you'd use PostgreSQL. For now JSON files work perfectly.
DB_FILE    = "data/apps.json"
STATE_FILE = "data/rca_state.json"
os.makedirs("data", exist_ok=True)

def load_apps():
    if not os.path.exists(DB_FILE): return {}
    try:
        with open(DB_FILE) as f: return json.load(f)
    except: return {}

def save_apps(apps):
    with open(DB_FILE, "w") as f: json.dump(apps, f, indent=2)

def load_state():
    if not os.path.exists(STATE_FILE): return {}
    try:
        with open(STATE_FILE) as f: return json.load(f)
    except: return {}

def save_state(state):
    with open(STATE_FILE, "w") as f: json.dump(state, f, indent=2)

# ── RCA Algorithm ─────────────────────────────────────────────────────────────
def ping_service(url, timeout=8):
    """
    Ping a real URL and return health metrics.
    This is what makes it a REAL product — it calls actual internet URLs.
    """
    start = time.time()
    try:
        resp     = requests.get(url, timeout=timeout)
        duration = round(time.time() - start, 3)
        status   = resp.status_code
        is_error = status >= 400
        return {
            "reachable":  True,
            "status":     status,
            "duration":   duration,
            "is_error":   is_error,
            "error_msg":  None
        }
    except requests.exceptions.Timeout:
        duration = round(time.time() - start, 3)
        return {"reachable": False, "status": 504, "duration": duration,
                "is_error": True, "error_msg": "Timeout"}
    except requests.exceptions.ConnectionError:
        return {"reachable": False, "status": 503, "duration": 0,
                "is_error": True, "error_msg": "Connection refused"}
    except Exception as e:
        return {"reachable": False, "status": 500, "duration": 0,
                "is_error": True, "error_msg": str(e)[:100]}

def calc_health_score(error_rate, avg_duration):
    health = 100.0
    health -= error_rate * 60
    health -= min(avg_duration * 5, 40)
    return round(max(0.0, min(100.0, health)), 1)

def run_rca(app_id, app_data, ping_results):
    """
    Core RCA algorithm — same cascade-aware isolated error logic.
    Works on REAL ping results instead of simulated logs.
    """
    services = app_data["services"]
    deps     = app_data.get("dependencies", {})
    metrics  = {}

    for svc_name, svc_data in services.items():
        history = ping_results.get(svc_name, [])
        if not history:
            metrics[svc_name] = {
                "error_rate": 0, "avg_duration": 0.1,
                "health_score": 100, "request_count": 0,
                "last_status": 200, "last_checked": "Never"
            }
            continue

        recent  = history[-10:]  # Last 10 pings
        errors  = sum(1 for p in recent if p["is_error"])
        durs    = [p["duration"] for p in recent]
        er      = errors / len(recent)
        ad      = sum(durs) / len(durs) if durs else 0

        metrics[svc_name] = {
            "error_rate":    round(er, 3),
            "avg_duration":  round(ad, 3),
            "health_score":  calc_health_score(er, ad),
            "request_count": len(history),
            "last_status":   recent[-1]["status"],
            "last_checked":  datetime.now().strftime("%H:%M:%S"),
            "reachable":     recent[-1]["reachable"],
        }

    # Isolated error algorithm
    results = {}
    for svc in metrics:
        err      = metrics[svc]["error_rate"]
        dep_list = deps.get(svc, [])
        dep_errs = [metrics[d]["error_rate"] for d in dep_list if d in metrics]
        max_dep  = max(dep_errs) if dep_errs else 0.0
        isolated = max(0.0, err - max_dep * 0.6)
        results[svc] = {**metrics[svc], "isolated_err": round(isolated, 3)}

    # Find root cause
    candidates = sorted(results.items(), key=lambda x: x[1]["isolated_err"], reverse=True)
    max_err    = max(v["error_rate"] for v in results.values()) if results else 0

    if max_err < 0.20:
        return {
            "status": "healthy", "root_cause": None, "confidence": 0,
            "explanation": "All services operating normally",
            "services": results, "candidates": [],
            "timestamp": datetime.now().isoformat(),
            "app_name": app_data["name"]
        }

    rc        = candidates[0][0]
    raw       = candidates[0][1]["isolated_err"]
    tot       = sum(v["isolated_err"] for v in results.values()) + 1e-9
    conf      = round(min((raw / tot) * 100, 99.0), 1)
    affected  = [s for s in results if s != rc and results[s]["error_rate"] > 0.25]
    err_pct   = results[rc]["error_rate"] * 100
    dur       = results[rc]["avg_duration"]
    exp       = f"{rc.upper()} is the root cause ({err_pct:.0f}% errors, {dur:.2f}s avg response)"
    if affected:
        exp  += f". Cascade affecting: {', '.join(affected)}"

    return {
        "status":      "incident",
        "root_cause":  rc,
        "confidence":  conf,
        "explanation": exp,
        "services":    results,
        "candidates":  [(s, round(v["isolated_err"]*100, 1)) for s, v in candidates[:3]],
        "cascade":     affected,
        "timestamp":   datetime.now().isoformat(),
        "app_name":    app_data["name"]
    }

# ── Background Monitor ────────────────────────────────────────────────────────
# Stores ping history per app per service
ping_history = {}

def monitor_loop():
    """
    Runs forever in background.
    Every 30 seconds, pings all registered services.
    This is what makes it a real product — it polls real URLs continuously.
    """
    print("🤖 SentinelRCA Monitor started — pinging all registered apps...")
    while True:
        apps  = load_apps()
        state = {}

        for app_id, app_data in apps.items():
            if app_id not in ping_history:
                ping_history[app_id] = {}

            # Ping every service
            for svc_name, svc_data in app_data["services"].items():
                url    = svc_data.get("health_url", "")
                result = ping_service(url) if url else {
                    "reachable": True, "status": 200,
                    "duration": 0.1, "is_error": False, "error_msg": None
                }
                result["timestamp"] = datetime.now().isoformat()

                if svc_name not in ping_history[app_id]:
                    ping_history[app_id][svc_name] = []
                ping_history[app_id][svc_name].append(result)

                # Keep only last 50 pings (about 25 minutes of history)
                if len(ping_history[app_id][svc_name]) > 50:
                    ping_history[app_id][svc_name] = ping_history[app_id][svc_name][-50:]

            # Run RCA
            rca = run_rca(app_id, app_data, ping_history[app_id])
            state[app_id] = rca

            ts = datetime.now().strftime("%H:%M:%S")
            if rca["status"] == "incident":
                print(f"[{ts}] 🚨 {app_data['name']} → ROOT CAUSE: {rca['root_cause'].upper()} ({rca['confidence']}%)")
            else:
                hs = " | ".join(f"{s}:{rca['services'][s]['health_score']:.0f}" for s in app_data["services"])
                print(f"[{ts}] ✅ {app_data['name']} → {hs}")

        save_state({"apps": state, "timestamp": datetime.now().isoformat()})
        time.sleep(30)  # Ping every 30 seconds

# ── API Routes ────────────────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "product": "SentinelRCA",
        "version": "1.0.0",
        "tagline": "Monitor any microservice. Find failures in seconds.",
        "docs": "/api/docs"
    })

@app.route("/api/apps", methods=["GET"])
def list_apps():
    """List all registered apps"""
    apps = load_apps()
    return jsonify({
        "count": len(apps),
        "apps": [
            {"id": k, "name": v["name"], "services": len(v["services"]),
             "registered_at": v.get("registered_at", "unknown")}
            for k, v in apps.items()
        ]
    })

@app.route("/api/apps/register", methods=["POST"])
def register_app():
    """
    Register a new application for monitoring.
    This is the core feature — anyone can register their app here.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    required = ["name", "services"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"Missing field: {field}"}), 400

    if len(data["services"]) < 1:
        return jsonify({"error": "At least 1 service required"}), 400

    # Generate app ID
    app_id = data["name"].lower().replace(" ", "_").replace("-", "_")
    app_id = "".join(c for c in app_id if c.isalnum() or c == "_")

    apps = load_apps()
    apps[app_id] = {
        "name":          data["name"],
        "description":   data.get("description", ""),
        "color":         data.get("color", "#3498db"),
        "services":      data["services"],
        "dependencies":  data.get("dependencies", {}),
        "registered_at": datetime.now().isoformat(),
        "owner_email":   data.get("email", ""),
    }
    save_apps(apps)

    # Initialize ping history
    ping_history[app_id] = {}

    return jsonify({
        "success": True,
        "app_id":  app_id,
        "message": f"App '{data['name']}' registered! Monitoring starts in 30 seconds.",
        "dashboard_url": f"/dashboard/{app_id}"
    }), 201

@app.route("/api/apps/<app_id>", methods=["GET"])
def get_app(app_id):
    """Get details of one app"""
    apps = load_apps()
    if app_id not in apps:
        return jsonify({"error": "App not found"}), 404
    return jsonify(apps[app_id])

@app.route("/api/apps/<app_id>", methods=["DELETE"])
def delete_app(app_id):
    """Remove an app from monitoring"""
    apps = load_apps()
    if app_id not in apps:
        return jsonify({"error": "App not found"}), 404
    name = apps[app_id]["name"]
    del apps[app_id]
    save_apps(apps)
    if app_id in ping_history:
        del ping_history[app_id]
    return jsonify({"success": True, "message": f"App '{name}' removed from monitoring"})

@app.route("/api/state", methods=["GET"])
def get_full_state():
    """Get current RCA state for all apps"""
    return jsonify(load_state())

@app.route("/api/state/<app_id>", methods=["GET"])
def get_app_state(app_id):
    """Get RCA state for one specific app"""
    state = load_state()
    apps  = state.get("apps", {})
    if app_id not in apps:
        return jsonify({"status": "unknown", "message": "App not yet monitored or not registered"})
    return jsonify(apps[app_id])

@app.route("/api/ping/<app_id>", methods=["POST"])
def manual_ping(app_id):
    """Manually trigger a ping cycle for one app (useful for testing)"""
    apps = load_apps()
    if app_id not in apps:
        return jsonify({"error": "App not found"}), 404

    app_data = apps[app_id]
    if app_id not in ping_history:
        ping_history[app_id] = {}

    results = {}
    for svc_name, svc_data in app_data["services"].items():
        url    = svc_data.get("health_url", "")
        result = ping_service(url) if url else {"reachable":True,"status":200,"duration":0.1,"is_error":False,"error_msg":None}
        result["timestamp"] = datetime.now().isoformat()
        if svc_name not in ping_history[app_id]:
            ping_history[app_id][svc_name] = []
        ping_history[app_id][svc_name].append(result)
        results[svc_name] = result

    rca   = run_rca(app_id, app_data, ping_history[app_id])
    state = load_state()
    if "apps" not in state:
        state["apps"] = {}
    state["apps"][app_id]  = rca
    state["timestamp"]     = datetime.now().isoformat()
    save_state(state)

    return jsonify({"ping_results": results, "rca": rca})

@app.route("/api/history/<app_id>/<service_name>", methods=["GET"])
def get_history(app_id, service_name):
    """Get ping history for a specific service"""
    if app_id not in ping_history:
        return jsonify({"history": []})
    history = ping_history.get(app_id, {}).get(service_name, [])
    return jsonify({"history": history[-20:]})  # Last 20 pings

@app.route("/api/docs", methods=["GET"])
def api_docs():
    return jsonify({
        "SentinelRCA API": {
            "GET  /api/apps":                   "List all registered apps",
            "POST /api/apps/register":          "Register new app for monitoring",
            "GET  /api/apps/<id>":              "Get app details",
            "DELETE /api/apps/<id>":            "Remove app from monitoring",
            "GET  /api/state":                  "Get RCA state for all apps",
            "GET  /api/state/<id>":             "Get RCA state for one app",
            "POST /api/ping/<id>":              "Manually trigger ping + RCA",
            "GET  /api/history/<id>/<service>": "Get ping history for a service",
        },
        "register_payload_example": {
            "name":        "My Startup API",
            "description": "E-commerce platform",
            "color":       "#3498db",
            "email":       "dev@mystartup.com",
            "services": {
                "user-api":  {"health_url": "https://myapp.com/user/health",   "description": "User service"},
                "payment":   {"health_url": "https://myapp.com/payment/health","description": "Payment service"},
                "orders":    {"health_url": "https://myapp.com/orders/health", "description": "Order service"},
            },
            "dependencies": {
                "orders": ["user-api", "payment"]
            }
        }
    })

# ── Start ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Start background monitor in a thread
    t = threading.Thread(target=monitor_loop, daemon=True)
    t.start()

    port = int(os.environ.get("PORT", 8000))
    print(f"🚀 SentinelRCA Backend running on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
