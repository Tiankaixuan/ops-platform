from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, update
from datetime import datetime, timedelta
from app.database import get_db
from app.models import RawAlert, NormalizedEvent, Incident, IncidentEventMap
from app.schemas import (
    AlertmanagerWebhook, EventResponse, IncidentResponse, IncidentDetail,
    IncidentAck, IncidentResolve, PaginatedResponse, RunbookExecutionResponse
)
from app.engines.incident_engine import process_alertmanager_webhook, aggregate_events_to_incident
from app.config import get_settings
import hashlib
import json

router = APIRouter(prefix="/api/v1", tags=["alerts"])
settings = get_settings()


@router.post("/webhook/alerts")
async def receive_alertmanager_webhook(
    payload: AlertmanagerWebhook,
    x_webhook_secret: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """接收 Alertmanager 推送的告警事件"""
    # Verify webhook secret
    if settings.WEBHOOK_SECRET and x_webhook_secret != settings.WEBHOOK_SECRET:
        raise HTTPException(403, "Invalid webhook secret")

    result = await process_alertmanager_webhook(db, payload)

    # Trigger incident aggregation for new events
    if result.get("new_events"):
        await aggregate_events_to_incident(db, result["new_events"])

    return {"status": "ok", "processed": result}


@router.get("/alerts", response_model=PaginatedResponse)
async def list_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    severity: str = None,
    status: str = None,
    device: str = None,
    alert_class: str = None,
    db: AsyncSession = Depends(get_db)
):
    """查询告警事件列表"""
    query = select(NormalizedEvent)
    count_query = select(func.count(NormalizedEvent.id))

    if severity:
        query = query.where(NormalizedEvent.severity == severity)
        count_query = count_query.where(NormalizedEvent.severity == severity)
    if status:
        query = query.where(NormalizedEvent.status == status)
        count_query = count_query.where(NormalizedEvent.status == status)
    if device:
        query = query.where(NormalizedEvent.device == device)
        count_query = count_query.where(NormalizedEvent.device == device)
    if alert_class:
        query = query.where(NormalizedEvent.alert_class == alert_class)
        count_query = count_query.where(NormalizedEvent.alert_class == alert_class)

    total = (await db.execute(count_query)).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(NormalizedEvent.first_seen.desc()).offset(offset).limit(page_size)
    )
    events = result.scalars().all()

    return PaginatedResponse(
        items=[EventResponse.model_validate(e) for e in events],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )


@router.get("/anomalies", response_model=PaginatedResponse)
async def list_anomalies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """查询异常检测事件"""
    query = select(NormalizedEvent).where(NormalizedEvent.alert_class == "anomaly")
    count_query = select(func.count(NormalizedEvent.id)).where(NormalizedEvent.alert_class == "anomaly")

    total = (await db.execute(count_query)).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(NormalizedEvent.first_seen.desc()).offset(offset).limit(page_size)
    )
    events = result.scalars().all()

    return PaginatedResponse(
        items=[EventResponse.model_validate(e) for e in events],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )


# --- Incident Management ---

@router.get("/incidents", response_model=PaginatedResponse)
async def list_incidents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = None,
    severity: str = None,
    root_ci: str = None,
    db: AsyncSession = Depends(get_db)
):
    """查询 Incident 列表"""
    query = select(Incident)
    count_query = select(func.count(Incident.id))

    if status:
        query = query.where(Incident.status == status)
        count_query = count_query.where(Incident.status == status)
    if severity:
        query = query.where(Incident.severity == severity)
        count_query = count_query.where(Incident.severity == severity)
    if root_ci:
        query = query.where(Incident.root_ci == root_ci)
        count_query = count_query.where(Incident.root_ci == root_ci)

    total = (await db.execute(count_query)).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(Incident.first_seen.desc()).offset(offset).limit(page_size)
    )
    incidents = result.scalars().all()

    items = []
    for inc in incidents:
        ev_count = (await db.execute(
            select(func.count(IncidentEventMap.id)).where(IncidentEventMap.incident_id == inc.id)
        )).scalar() or 0
        item = IncidentResponse.model_validate(inc)
        item.event_count = ev_count
        items.append(item)

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )


@router.get("/incidents/{incident_id}")
async def get_incident(incident_id: int, db: AsyncSession = Depends(get_db)):
    """查询 Incident 详情及关联事件"""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    inc = result.scalar_one_or_none()
    if not inc:
        raise HTTPException(404, "Incident not found")

    # Get associated events
    maps = await db.execute(
        select(IncidentEventMap).where(IncidentEventMap.incident_id == incident_id)
    )
    event_maps = maps.scalars().all()
    events = []
    for em in event_maps:
        ev = await db.execute(select(NormalizedEvent).where(NormalizedEvent.id == em.event_id))
        e = ev.scalar_one_or_none()
        if e:
            events.append(EventResponse.model_validate(e))

    # Get executions
    from app.models import RunbookExecution
    execs = await db.execute(
        select(RunbookExecution).where(RunbookExecution.incident_id == incident_id)
        .order_by(RunbookExecution.started_at.desc())
    )
    executions = execs.scalars().all()

    return {
        **IncidentResponse.model_validate(inc).model_dump(),
        "event_count": len(events),
        "events": events,
        "executions": [RunbookExecutionResponse.model_validate(e) for e in executions]
    }


@router.post("/incidents/{incident_id}/ack")
async def acknowledge_incident(
    incident_id: int,
    data: IncidentAck,
    db: AsyncSession = Depends(get_db)
):
    """确认 Incident"""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    inc = result.scalar_one_or_none()
    if not inc:
        raise HTTPException(404, "Incident not found")

    inc.status = "acknowledged"
    inc.acknowledged_by = data.acknowledged_by
    inc.acknowledged_at = datetime.utcnow()
    await db.flush()

    return {"message": "Incident acknowledged", "incident_id": incident_id}


@router.post("/incidents/{incident_id}/resolve")
async def resolve_incident(
    incident_id: int,
    data: IncidentResolve = None,
    db: AsyncSession = Depends(get_db)
):
    """关闭 Incident"""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    inc = result.scalar_one_or_none()
    if not inc:
        raise HTTPException(404, "Incident not found")

    inc.status = "resolved"
    inc.resolved_at = datetime.utcnow()
    if data and data.resolution_note:
        inc.summary = (inc.summary or "") + f"\n[Resolved] {data.resolution_note}"

    # Resolve associated events
    maps = await db.execute(
        select(IncidentEventMap).where(IncidentEventMap.incident_id == incident_id)
    )
    for em in maps.scalars().all():
        await db.execute(
            update(NormalizedEvent).where(NormalizedEvent.id == em.event_id)
            .values(status="resolved")
        )

    await db.flush()
    return {"message": "Incident resolved", "incident_id": incident_id}
