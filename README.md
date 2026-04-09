# 🔍 SentinelRCA — Monitor Any Microservice. Find Failures in Seconds.

**A real, deployed, open-source Root Cause Analysis platform.**

Anyone can register their microservice app and get instant root cause detection.

---

## What This Is

SentinelRCA is a **plug-and-play monitoring platform** where:
1. You register any app by providing service names + health endpoint URLs
2. SentinelRCA pings those URLs every 30 seconds
3. When something fails, our RCA engine finds the root cause in ~8 seconds
4. You see it on a live dashboard — service health, dependency graph, cascade victims

---

## Project Structure

```
sentinelrca/
├── backend/         ← Flask API + RCA engine (deploy on Render)
│   ├── app.py       ← Main API server
│   ├── seed.py      ← Pre-registers demo apps
│   └── requirements.txt
├── frontend/        ← Product landing page (deploy on Render)
│   ├── index.html   ← Complete frontend (single file)
│   ├── server.py    ← Serves HTML
│   └── requirements.txt
└── demo_app/        ← Real Amazon Clone (5 microservices)
    └── amazon_clone.py
```

---

## Deploy on Render.com (Step by Step)

### Step 1: Push to GitHub
```bash
git init
git add .
git commit -m "SentinelRCA v1.0"
git remote add origin https://github.com/YOUR_USERNAME/sentinelrca.git
git push -u origin main
```

### Step 2: Deploy Backend on Render
1. Go to render.com → New → Web Service
2. Connect your GitHub repo
3. Root directory: `backend`
4. Build command: `pip install -r requirements.txt`
5. Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
6. Click Deploy
7. Copy the URL: `https://sentinelrca-backend.onrender.com`

### Step 3: Deploy Frontend on Render
1. New → Web Service → same repo
2. Root directory: `frontend`
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn server:app --bind 0.0.0.0:$PORT`
5. Add environment variable: `API_URL = https://sentinelrca-backend.onrender.com`
6. Click Deploy
7. Update `const API = 'https://sentinelrca-backend.onrender.com'` in index.html

### Step 4: Run Amazon Clone Demo
```bash
pip install flask flask-cors
python demo_app/amazon_clone.py
```

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET  | /api/apps | List all registered apps |
| POST | /api/apps/register | Register new app |
| GET  | /api/state | Get RCA state for all apps |
| GET  | /api/state/<id> | Get RCA state for one app |
| POST | /api/ping/<id> | Manual ping trigger |
| DELETE | /api/apps/<id> | Remove app |

### Register Payload Example
```json
{
  "name": "My Startup",
  "description": "E-commerce backend",
  "color": "#3b82f6",
  "email": "dev@mystartup.com",
  "services": {
    "user-api": {"health_url": "https://myapp.com/user/health"},
    "payment":  {"health_url": "https://myapp.com/payment/health"},
    "orders":   {"health_url": "https://myapp.com/orders/health"}
  },
  "dependencies": {
    "orders": ["user-api", "payment"]
  }
}
```

---

## For Jury Demo

1. Show the live website URL (frontend on Render)
2. Amazon Clone is already registered and being monitored
3. Register a NEW app live during demo (takes 30 seconds)
4. Break the payment service: `curl -X POST http://localhost:5004/admin/break`
5. Watch dashboard detect root cause in ~8 seconds
6. Fix it: `curl -X POST http://localhost:5004/admin/fix`

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend API | Python + Flask |
| RCA Engine | Custom cascade-aware algorithm |
| Frontend | HTML + CSS + Vanilla JS |
| Deployment | Render.com (free) |
| Demo App | Flask microservices |
