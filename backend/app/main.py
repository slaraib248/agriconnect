"""FastAPI application entrypoint for AgriConnect AI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.base import Base
from app.db.seed import seed_demo_users
from app.db.session import SessionLocal, engine
import app.models  # noqa: F401
from app.routers import (
    admin,
    ai_agent,
    auth,
    bids,
    crops,
    datasets,
    documents,
    drones,
    early_orders,
    intelligence,
    logistics,
    notifications,
    reports,
    reviews,
    rewards,
    store,
    trading_centre,
    voice,
    wallets,
    ws,
)
from app.services.scheduler_service import start_report_scheduler, stop_report_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if settings.AUTO_SEED_DEMO:
        db = SessionLocal()
        try:
            seed_demo_users(db)
        finally:
            db.close()
    start_report_scheduler()
    yield
    stop_report_scheduler()


app = FastAPI(
    title="AgriConnect AI API",
    description=(
        "Intelligent Farmer-to-Market Direct Trading and Bidding Platform "
        "(JNNCE, Shivamogga). Demo OTP, sandbox payments, simulated GPS, "
        "seeded market benchmarks, and prototype drone modules are explicitly flagged."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in [
    auth.router,
    crops.router,
    bids.router,
    early_orders.router,
    wallets.router,
    logistics.router,
    drones.router,
    trading_centre.router,
    intelligence.router,
    ai_agent.router,
    store.router,
    rewards.router,
    reviews.router,
    notifications.router,
    admin.router,
    documents.router,
    documents.compat_router,
    reports.router,
    reports.compat_router,
    datasets.router,
    datasets.compat_router,
    voice.router,
    voice.compat_router,
    ws.router,
]:
    app.include_router(router)


@app.get("/api/v1/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "env": settings.APP_ENV,
        "farmer_tier": "always_free",
    }
