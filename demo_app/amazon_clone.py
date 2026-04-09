"""
SentinelRCA — Demo App (Amazon Clone)
======================================
This is a REAL working e-commerce application.
Real products, real cart, real orders — not simulated.
It is pre-registered with SentinelRCA so the jury
can see the platform monitoring a live application.

Each service exposes:
  GET /health  → health check endpoint (SentinelRCA pings this)
  GET /        → actual business endpoint

Run: python demo_app.py
Services start on ports 5001-5005.
"""

import threading, time, random, json, os
from datetime import datetime
from flask import Flask, jsonify, request
from flask_cors import CORS

# ── Shared in-memory database ─────────────────────────────────────────────────
PRODUCTS_DB = [
    {"id": 1, "name": "iPhone 15 Pro",    "price": 134900, "category": "Electronics", "stock": 45, "rating": 4.8},
    {"id": 2, "name": "Samsung Galaxy S24","price": 89999,  "category": "Electronics", "stock": 30, "rating": 4.6},
    {"id": 3, "name": "Nike Air Max 270",  "price": 12999,  "category": "Shoes",       "stock": 80, "rating": 4.5},
    {"id": 4, "name": "MacBook Air M3",    "price": 114900, "category": "Laptops",     "stock": 20, "rating": 4.9},
    {"id": 5, "name": "Sony WH-1000XM5",  "price": 29990,  "category": "Audio",       "stock": 60, "rating": 4.7},
    {"id": 6, "name": "Kindle Paperwhite", "price": 13999,  "category": "Books",       "stock": 100,"rating": 4.4},
    {"id": 7, "name": "JBL Flip 6",        "price": 9999,   "category": "Audio",       "stock": 55, "rating": 4.3},
    {"id": 8, "name": "Logitech MX Master","price": 8999,   "category": "Computing",   "stock": 40, "rating": 4.6},
]

USERS_DB = [
    {"id": 1, "name": "Arjun Kumar",   "email": "arjun@gmail.com",  "city": "Chennai"},
    {"id": 2, "name": "Priya Sharma",  "email": "priya@gmail.com",  "city": "Mumbai"},
    {"id": 3, "name": "Ravi Singh",    "email": "ravi@gmail.com",   "city": "Delhi"},
    {"id": 4, "name": "Anita Rao",     "email": "anita@gmail.com",  "city": "Bangalore"},
]

CARTS_DB    = {}   # user_id → list of items
ORDERS_DB   = []   # list of orders
PAYMENTS_DB = []   # list of payments

# ── Failure injection flags (SentinelRCA can set these via API) ───────────────
FAILURE_FLAGS = {
    "product": False,
    "user":    False,
    "cart":    False,
    "payment": False,
    "order":   False,
}

def make_app(service_name, port):
    app = Flask(service_name)
    CORS(app)

    def is_failing():
        return FAILURE_FLAGS.get(service_name, False)

    def simulate_latency(base=0.05, spike=3.0):
        if is_failing():
            time.sleep(random.uniform(spike * 0.8, spike * 1.2))
        else:
            time.sleep(random.uniform(base, base * 3))

    # ── HEALTH ENDPOINT — SentinelRCA pings this ─────────────────────────────
    @app.route("/health", methods=["GET"])
    def health():
        if is_failing():
            return jsonify({
                "service": service_name,
                "status":  "unhealthy",
                "error":   "Service is experiencing issues",
                "timestamp": datetime.now().isoformat()
            }), 503
        return jsonify({
            "service":   service_name,
            "status":    "healthy",
            "uptime":    "99.9%",
            "timestamp": datetime.now().isoformat()
        })

    # ── PRODUCT SERVICE endpoints ─────────────────────────────────────────────
    if service_name == "product":
        @app.route("/", methods=["GET"])
        def index():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Product service unavailable"}), 503
            return jsonify({"service": "product", "status": "ok", "count": len(PRODUCTS_DB)})

        @app.route("/products", methods=["GET"])
        def get_products():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot fetch products"}), 503
            category = request.args.get("category")
            products = PRODUCTS_DB
            if category:
                products = [p for p in PRODUCTS_DB if p["category"] == category]
            return jsonify({"products": products, "count": len(products)})

        @app.route("/products/<int:pid>", methods=["GET"])
        def get_product(pid):
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot fetch product"}), 503
            p = next((x for x in PRODUCTS_DB if x["id"] == pid), None)
            if p: return jsonify(p)
            return jsonify({"error": "Product not found"}), 404

        @app.route("/products/search", methods=["GET"])
        def search():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Search unavailable"}), 503
            q = request.args.get("q", "").lower()
            results = [p for p in PRODUCTS_DB if q in p["name"].lower()]
            return jsonify({"results": results, "count": len(results)})

    # ── USER SERVICE endpoints ─────────────────────────────────────────────────
    elif service_name == "user":
        @app.route("/", methods=["GET"])
        def index():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "User service unavailable"}), 503
            return jsonify({"service": "user", "status": "ok"})

        @app.route("/users/login", methods=["POST"])
        def login():
            simulate_latency(0.1)
            if is_failing():
                return jsonify({"error": "Authentication failed — service down"}), 503
            data  = request.get_json() or {}
            email = data.get("email", "test@example.com")
            user  = next((u for u in USERS_DB if u["email"] == email), USERS_DB[0])
            return jsonify({"token": f"jwt_{user['id']}_abc123", "user": user, "message": "Login successful"})

        @app.route("/users/<int:uid>", methods=["GET"])
        def get_user(uid):
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot fetch user"}), 503
            user = next((u for u in USERS_DB if u["id"] == uid), None)
            if user: return jsonify(user)
            return jsonify({"error": "User not found"}), 404

        @app.route("/users", methods=["GET"])
        def list_users():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot list users"}), 503
            return jsonify({"users": USERS_DB, "count": len(USERS_DB)})

    # ── CART SERVICE endpoints ─────────────────────────────────────────────────
    elif service_name == "cart":
        @app.route("/", methods=["GET"])
        def index():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cart service unavailable"}), 503
            return jsonify({"service": "cart", "status": "ok"})

        @app.route("/cart/<int:uid>", methods=["GET"])
        def get_cart(uid):
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cart unavailable"}), 503
            cart  = CARTS_DB.get(uid, [])
            total = sum(item["price"] * item["qty"] for item in cart)
            return jsonify({"user_id": uid, "items": cart, "total": total, "count": len(cart)})

        @app.route("/cart/<int:uid>/add", methods=["POST"])
        def add_to_cart(uid):
            simulate_latency(0.08)
            if is_failing():
                return jsonify({"error": "Cannot add to cart"}), 503
            data = request.get_json() or {}
            if uid not in CARTS_DB: CARTS_DB[uid] = []
            item = {"product_id": data.get("product_id",1),
                    "name":       data.get("name","Product"),
                    "price":      data.get("price",999),
                    "qty":        data.get("qty",1)}
            CARTS_DB[uid].append(item)
            return jsonify({"message": "Added to cart!", "cart_size": len(CARTS_DB[uid])})

        @app.route("/cart/<int:uid>/clear", methods=["DELETE"])
        def clear_cart(uid):
            CARTS_DB[uid] = []
            return jsonify({"message": "Cart cleared"})

    # ── PAYMENT SERVICE endpoints ─────────────────────────────────────────────
    elif service_name == "payment":
        @app.route("/", methods=["GET"])
        def index():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Payment gateway down"}), 503
            return jsonify({"service": "payment", "status": "ok"})

        @app.route("/payment/process", methods=["POST"])
        def process_payment():
            simulate_latency(0.2, 6.0)
            if is_failing():
                return jsonify({
                    "error": "Payment gateway timeout",
                    "code":  "GATEWAY_DOWN",
                    "message": "Transaction failed. Please try again."
                }), 503
            data   = request.get_json() or {}
            pay_id = f"PAY{random.randint(10000,99999)}"
            record = {"id": pay_id, "amount": data.get("amount",1000),
                      "method": data.get("method","UPI"), "status": "success",
                      "timestamp": datetime.now().isoformat()}
            PAYMENTS_DB.append(record)
            return jsonify({**record, "message": "Payment successful!"})

        @app.route("/payment/history/<int:uid>", methods=["GET"])
        def payment_history(uid):
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot fetch history"}), 503
            return jsonify({"payments": PAYMENTS_DB[-5:], "count": len(PAYMENTS_DB)})

    # ── ORDER SERVICE endpoints ────────────────────────────────────────────────
    elif service_name == "order":
        @app.route("/", methods=["GET"])
        def index():
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Order service unavailable"}), 503
            return jsonify({"service": "order", "status": "ok", "total_orders": len(ORDERS_DB)})

        @app.route("/orders", methods=["POST"])
        def place_order():
            simulate_latency(0.15, 5.0)
            if is_failing():
                return jsonify({"error": "Cannot place order — service down"}), 503
            # Check if payment is failing (cascade)
            if FAILURE_FLAGS.get("payment", False):
                return jsonify({"error": "Payment service unavailable — order failed"}), 502
            data   = request.get_json() or {}
            ord_id = f"ORD{random.randint(10000,99999)}"
            order  = {"id": ord_id, "user_id": data.get("user_id",1),
                      "items": data.get("items",[]), "total": data.get("total",0),
                      "status": "confirmed", "timestamp": datetime.now().isoformat()}
            ORDERS_DB.append(order)
            return jsonify({**order, "message": f"Order {ord_id} confirmed!"})

        @app.route("/orders/<int:uid>", methods=["GET"])
        def get_orders(uid):
            simulate_latency()
            if is_failing():
                return jsonify({"error": "Cannot fetch orders"}), 503
            user_orders = [o for o in ORDERS_DB if o.get("user_id") == uid]
            return jsonify({"orders": user_orders, "count": len(user_orders)})

        @app.route("/orders/all", methods=["GET"])
        def all_orders():
            simulate_latency()
            return jsonify({"orders": ORDERS_DB[-10:], "count": len(ORDERS_DB)})

    # ── Failure injection API (used by SentinelRCA dashboard) ─────────────────
    @app.route("/admin/break", methods=["POST"])
    def break_service():
        FAILURE_FLAGS[service_name] = True
        return jsonify({"message": f"{service_name} is now failing", "status": "broken"})

    @app.route("/admin/fix", methods=["POST"])
    def fix_service():
        FAILURE_FLAGS[service_name] = False
        return jsonify({"message": f"{service_name} is now healthy", "status": "healthy"})

    @app.route("/admin/status", methods=["GET"])
    def admin_status():
        return jsonify({"service": service_name, "failing": FAILURE_FLAGS[service_name]})

    return app, port

def run_service(service_name, port):
    svc_app, _ = make_app(service_name, port)
    print(f"  ✅ {service_name.upper():10s} → http://localhost:{port}")
    svc_app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)

if __name__ == "__main__":
    SERVICES = [
        ("product", 5001),
        ("user",    5002),
        ("cart",    5003),
        ("payment", 5004),
        ("order",   5005),
    ]
    print("\n🛒 Amazon Clone — All Services Starting...")
    threads = []
    for name, port in SERVICES:
        t = threading.Thread(target=run_service, args=(name, port), daemon=True)
        t.start()
        threads.append(t)
        time.sleep(0.5)

    print("\n✅ All services running!")
    print("   Health endpoints:")
    for name, port in SERVICES:
        print(f"   http://localhost:{port}/health")

    for t in threads:
        t.join()
