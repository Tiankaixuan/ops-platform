from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from app.database import get_db
from app.models import AssetCache, NormalizedEvent, Incident, RunbookExecution, ActionLog
from app.schemas import (
    AssetCreate, AssetResponse, IncidentResponse, EventResponse,
    RunbookResponse, RunbookExecute, RunbookExecutionResponse, DashboardStats
)
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)):
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    # Total assets
    total = (await db.execute(select(func.count(AssetCache.id)))).scalar() or 0
    active = (await db.execute(
        select(func.count(AssetCache.id)).where(AssetCache.status == "active")
    )).scalar() or 0

    # Open incidents
    open_inc = (await db.execute(
        select(func.count(Incident.id)).where(Incident.status == "open")
    )).scalar() or 0
    critical_inc = (await db.execute(
        select(func.count(Incident.id)).where(
            Incident.status == "open", Incident.severity == "critical"
        )
    )).scalar() or 0

    # Today alerts
    today_alerts = (await db.execute(
        select(func.count(NormalizedEvent.id)).where(NormalizedEvent.first_seen >= today)
    )).scalar() or 0

    # Unhandled events
    unhandled = (await db.execute(
        select(func.count(NormalizedEvent.id)).where(NormalizedEvent.status == "firing")
    )).scalar() or 0

    # Runbooks today
    rb_today = (await db.execute(
        select(func.count(RunbookExecution.id)).where(RunbookExecution.started_at >= today)
    )).scalar() or 0

    # Success rate
    total_exec = (await db.execute(select(func.count(RunbookExecution.id)))).scalar() or 0
    success_exec = (await db.execute(
        select(func.count(RunbookExecution.id)).where(RunbookExecution.result == "success")
    )).scalar() or 0
    success_rate = (success_exec / total_exec * 100) if total_exec > 0 else 0.0

    return DashboardStats(
        total_assets=total,
        active_assets=active,
        open_incidents=open_inc,
        critical_incidents=critical_inc,
        today_alerts=today_alerts,
        unhandled_events=unhandled,
        runbooks_executed_today=rb_today,
        success_rate=round(success_rate, 1)
    )


@router.get("/dashboard/incident-trend")
async def get_incident_trend(days: int = Query(7, ge=1, le=30), db: AsyncSession = Depends(get_db)):
    since = datetime.utcnow() - timedelta(days=days)
    result = await db.execute(
        select(
            func.date(Incident.first_seen).label("date"),
            func.count(Incident.id).label("count")
        ).where(
            Incident.first_seen >= since
        ).group_by(func.date(Incident.first_seen)).order_by(func.date(Incident.first_seen))
    )
    return [{"date": str(r.date), "count": r.count} for r in result]


@router.get("/dashboard/severity-distribution")
async def get_severity_distribution(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(
            NormalizedEvent.severity,
            func.count(NormalizedEvent.id).label("count")
        ).where(
            NormalizedEvent.status == "firing"
        ).group_by(NormalizedEvent.severity)
    )
    return [{"severity": r.severity, "count": r.count} for r in result]
