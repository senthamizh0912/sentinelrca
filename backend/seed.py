"""
seed.py
=======
Pre-registers the Amazon Clone demo app with SentinelRCA.
Run this once after backend starts.
Or it's called automatically by startup.sh.
"""

import requests, json, time, sys

BACKEND = "http://localhost:8000"

DEMO_APPS = [
    {
        "name":        "Amazon Clone (Demo)",
        "description": "Real e-commerce microservices — pre-registered demo",
        "color":       "#FF9900",
        "email":       "demo@sentinelrca.com",
        "services": {
            "product": {"health_url": "http://localhost:5001/health", "description": "Product catalog service"},
            "user":    {"health_url": "http://localhost:5002/health", "description": "User authentication service"},
            "cart":    {"health_url": "http://localhost:5003/health", "description": "Shopping cart service"},
            "payment": {"health_url": "http://localhost:5004/health", "description": "Payment gateway service"},
            "order":   {"health_url": "http://localhost:5005/health", "description": "Order management service"},
        },
        "dependencies": {
            "cart":  ["product", "user"],
            "order": ["cart", "payment", "user"],
        }
    },
    {
        "name":        "Public API Monitor (Demo)",
        "description": "Monitoring real public APIs to show cross-domain capability",
        "color":       "#10b981",
        "email":       "demo@sentinelrca.com",
        "services": {
            "httpbin":    {"health_url": "https://httpbin.org/status/200",       "description": "HTTP testing service"},
            "jsonplaceholder": {"health_url": "https://jsonplaceholder.typicode.com/posts/1", "description": "REST API mock"},
            "github-api": {"health_url": "https://api.github.com",              "description": "GitHub public API"},
        },
        "dependencies": {}
    }
]

def seed():
    print("🌱 Seeding demo apps into SentinelRCA...")
    time.sleep(3)  # Wait for backend to start

    for app in DEMO_APPS:
        try:
            res = requests.post(
                f"{BACKEND}/api/apps/register",
                json=app,
                timeout=10
            )
            if res.status_code == 201:
                data = res.json()
                print(f"  ✅ Registered: {app['name']} (id: {data['app_id']})")
            else:
                print(f"  ⚠️  Already exists or error: {app['name']}")
        except Exception as e:
            print(f"  ❌ Failed to register {app['name']}: {e}")

    print("\n✅ Seeding complete! Demo apps are now being monitored.")

if __name__ == "__main__":
    seed()
