from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from typing import Optional

from .config import API_DESCRIPTION, API_TITLE, API_VERSION
from .models import (
    AnalyticsSummary,
    ConsumptionResponse,
    HierarchyResponse,
    MeterDetail,
    MeterListResponse,
    TransformerListResponse,
)
from . import services

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=API_TITLE,
    version=API_VERSION,
    description=API_DESCRIPTION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


@app.on_event("startup")
async def startup_event() -> None:
    logger.info("Starting up — pre-warming cache...")
    try:
        services._sync_meters()
        services._sync_dts()
        logger.info("Cache ready.")
    except Exception as exc:
        logger.error("Cache warm-up failed, will retry on first request: %s", exc)


@app.on_event("shutdown")
async def shutdown_event() -> None:
    services.close_client()


STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")

if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def dashboard():
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get(
    "/api/v1/meters",
    response_model=MeterListResponse,
    summary="List / search meters",
    tags=["Meters"],
)
def list_meters(
    q: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    phase: Optional[str] = Query(default=None),
    dt_code: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return services.list_meters(
        q=q or "",
        page=page,
        page_size=page_size,
        status=status,
        phase=phase,
        dt_code=dt_code,
    )


@app.get(
    "/api/v1/meters/{meter_id}",
    response_model=MeterDetail,
    summary="Get meter detail",
    tags=["Meters"],
)
def get_meter(meter_id: str):
    meter = services.get_meter(meter_id)
    if meter is None:
        raise HTTPException(status_code=404, detail=f"Meter '{meter_id}' not found.")
    return meter


@app.get(
    "/api/v1/meters/{meter_id}/consumption",
    response_model=ConsumptionResponse,
    summary="Get meter consumption history",
    tags=["Meters"],
)
def get_consumption(meter_id: str):
    meter = services.get_meter(meter_id)
    if meter is None:
        raise HTTPException(status_code=404, detail=f"Meter '{meter_id}' not found.")
    try:
        readings = services.get_meter_consumption(meter_id)
    except Exception as exc:
        logger.error("Error fetching consumption for %s: %s", meter_id, exc)
        raise HTTPException(status_code=502, detail="Couldn't retrieve consumption data from portal.")
    return ConsumptionResponse(meter_id=meter_id, readings=readings, count=len(readings))


@app.get(
    "/api/v1/transformers",
    response_model=TransformerListResponse,
    summary="List Distribution Transformers",
    tags=["Transformers"],
)
def list_transformers(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return services.list_transformers(page=page, page_size=page_size)


@app.get(
    "/api/v1/hierarchy",
    response_model=HierarchyResponse,
    summary="Get full network hierarchy tree",
    tags=["Hierarchy"],
)
def get_hierarchy():
    try:
        return services.get_hierarchy()
    except Exception as exc:
        logger.error("Error building hierarchy: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to build hierarchy tree.")


@app.get(
    "/api/v1/analytics/summary",
    response_model=AnalyticsSummary,
    summary="Get summary statistics",
    tags=["Analytics"],
)
def get_analytics():
    try:
        return services.get_analytics()
    except Exception as exc:
        logger.error("Error computing analytics: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to compute analytics.")


@app.get(
    "/api/v1/export/bulk",
    summary="Bulk export all meters",
    tags=["Export"],
)
def bulk_export():
    try:
        data = services.get_bulk_export()
        return JSONResponse(content={"total": len(data), "data": data})
    except Exception as exc:
        logger.error("Error fetching bulk export: %s", exc)
        raise HTTPException(status_code=502, detail="Couldn't fetch export from portal.")


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}
