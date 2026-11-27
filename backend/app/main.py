import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.agents import router as agents_router
from app.api.auth import router as auth_router
from app.api.intelligence import router as intelligence_router
from app.api.operations import router as operations_router
from app.api.predictive import router as predictive_router
from app.api.procurement_events import router as procurement_events_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, ensure_schema_columns
from app.core.logging import logger
from app.seed import ensure_v2_seed_data, seed_database
from app.services.decision_agent_service import run_decision_agent_cycle

settings = get_settings()


async def _background_decision_agent_loop():
    while True:
        await asyncio.sleep(300)
        db = SessionLocal()
        try:
            run_decision_agent_cycle(db, trigger_event_id="scheduled-cycle", run_forecasting=True, commit=True)
        except Exception as exc:
            logger.warning(f"Background decision agent cycle error: {exc}")
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing ClarityStock AI database schema...")
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns()
    db = SessionLocal()
    try:
        seed_database(db)
        ensure_v2_seed_data(db)
        run_decision_agent_cycle(db, trigger_event_id="startup-cycle", run_forecasting=True, commit=True)
        logger.info("ClarityStock AI 2.0 database and predictive intelligence ready.")
    finally:
        db.close()
    agent_task = asyncio.create_task(_background_decision_agent_loop())
    try:
        yield
    finally:
        agent_task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Ambiguity-Aware Agentic Inventory Intelligence & Supply Chain Risk Management Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list if "*" not in settings.cors_origin_list else ["*"],
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(operations_router)
app.include_router(intelligence_router)
app.include_router(procurement_events_router)
app.include_router(predictive_router)
app.include_router(agents_router)


@app.get("/health")
def health_check():
    return {"status": "healthy", "app": settings.APP_NAME, "version": settings.APP_VERSION}
