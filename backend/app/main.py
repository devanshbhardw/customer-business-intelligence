"""FastAPI backend for the Customer & Business Intelligence platform.

    uvicorn backend.app.main:app --reload --port 8000      (run from the project root)

Data access is read-only (cbi_readonly); only the auth tables in schema `app` are written (cbi_app).
Every endpoint except /api/health, /api/auth/login and invitation acceptance requires a logged-in user
(see backend/app/auth.py for roles and permissions). Interactive API docs: http://localhost:8000/docs

First admin:  python -m backend.app.create_admin
"""
from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.db import one
from backend.app.auth import require
from backend.app.routers import ask, auth, customers, data, insights, recommendations, sales

app = FastAPI(title="Customer & Business Intelligence API", version="1.0",
              description="Read-only API over the cbi PostgreSQL database (analytics + ML outputs).")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"], allow_credentials=True)

app.include_router(auth.router, prefix="/api")                     # login, invitations, team (own checks)
app.include_router(ask.router, prefix="/api")                      # requires use_ask_ai
for r in (sales.router, customers.router, insights.router, recommendations.router, data.router):
    app.include_router(r, prefix="/api", dependencies=[Depends(require("view_dashboards"))])


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok", "database": one("select current_user as user, now() as time")}
