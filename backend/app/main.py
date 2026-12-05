import logging
import time
import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.core.config import settings
from app.core.database import get_db, engine, Base
import app.models  # ensure models registered
from app.api.router import api_router
from app.services.billing_service import accrue_active_stays

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("anvaya.api")


async def scheduled_accrual():
    while True:
        try:
            await asyncio.to_thread(accrue_active_stays)
        except Exception:
            logger.exception("Scheduled inpatient billing pass failed")
        await asyncio.sleep(max(60, settings.BILLING_ACCRUAL_INTERVAL_SECONDS))


@asynccontextmanager
async def lifespan(app: FastAPI):
    interval = settings.BILLING_ACCRUAL_INTERVAL_SECONDS
    task = None if interval <= 0 or (engine.url.database or "").endswith("_test") else asyncio.create_task(scheduled_accrual())
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

app = FastAPI(
    title="ANVAYA SAṂHATI",
    description="Intelligent Multimodal AI-Powered Hospital Operating System",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info("%s %s -> %s (%.2f ms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error during %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs."},
    )


# Include master API router
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/api/health", tags=["System"])
def api_health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_status = "healthy (PostgreSQL)"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    return {
        "status": "online",
        "system": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database": db_status
    }

@app.get("/", tags=["System"])
def root():
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "tagline": "Connecting every part of a hospital into one intelligent system.",
        "documentation": "/docs"
    }
