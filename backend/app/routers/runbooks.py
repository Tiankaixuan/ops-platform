from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Runbook, RunbookExecution, ActionLog
from app.schemas import (
    RunbookResponse, RunbookExecute, RunbookExecutionResponse, PaginatedResponse
)
from app.engines.runbook_engine import execute_runbook

router = APIRouter(prefix="/api/v1", tags=["runbooks"])


@router.get("/runbooks", response_model=list[RunbookResponse])
async def list_runbooks(db: AsyncSession = Depends(get_db)):
    """获取已配置的 Runbook 列表"""
    result = await db.execute(select(Runbook).order_by(Runbook.id))
    return [RunbookResponse.model_validate(r) for r in result.scalars().all()]


@router.get("/runbooks/executions", response_model=PaginatedResponse)
async def list_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    runbook_id: int = None,
    result_filter: str = None,
    db: AsyncSession = Depends(get_db)
):
    """查询执行历史"""
    query = select(RunbookExecution)
    count_query = select(func.count(RunbookExecution.id))

    if runbook_id:
        query = query.where(RunbookExecution.runbook_id == runbook_id)
        count_query = count_query.where(RunbookExecution.runbook_id == runbook_id)
    if result_filter:
        query = query.where(RunbookExecution.result == result_filter)
        count_query = count_query.where(RunbookExecution.result == result_filter)

    total = (await db.execute(count_query)).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(RunbookExecution.started_at.desc()).offset(offset).limit(page_size)
    )
    executions = result.scalars().all()

    return PaginatedResponse(
        items=[RunbookExecutionResponse.model_validate(e) for e in executions],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )


@router.get("/runbooks/{runbook_id}", response_model=RunbookResponse)
async def get_runbook(runbook_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Runbook).where(Runbook.id == runbook_id))
    rb = result.scalar_one_or_none()
    if not rb:
        raise HTTPException(404, "Runbook not found")
    return rb


@router.post("/runbooks/{runbook_id}/execute", response_model=RunbookExecutionResponse)
async def execute_runbook_endpoint(
    runbook_id: int,
    data: RunbookExecute,
    db: AsyncSession = Depends(get_db)
):
    """手动执行 Runbook"""
    result = await db.execute(select(Runbook).where(Runbook.id == runbook_id))
    rb = result.scalar_one_or_none()
    if not rb:
        raise HTTPException(404, "Runbook not found")

    execution = await execute_runbook(db, rb, data.incident_id, data.executor)
    return execution


@router.get("/logs", response_model=PaginatedResponse)
async def list_action_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """查询操作审计日志"""
    total = (await db.execute(select(func.count(ActionLog.id)))).scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        select(ActionLog).order_by(ActionLog.executed_at.desc()).offset(offset).limit(page_size)
    )
    logs = result.scalars().all()

    return PaginatedResponse(
        items=[
            {
                "id": l.id,
                "source_type": l.source_type,
                "source_id": l.source_id,
                "target_asset_id": l.target_asset_id,
                "action": l.action,
                "execution_status": l.execution_status,
                "output_detail": l.output_detail,
                "executed_at": l.executed_at
            }
            for l in logs
        ],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0
    )
