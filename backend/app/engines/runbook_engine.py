"""Runbook 自动化执行引擎"""
import asyncio
import os
import time
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Runbook, RunbookExecution, ActionLog, Incident
from app.config import get_settings

settings = get_settings()

# Cooldown tracking (in-memory; production would use Redis)
_last_execution: dict[int, datetime] = {}


async def check_cooldown(runbook: Runbook) -> bool:
    """检查冷却时间"""
    last = _last_execution.get(runbook.id)
    if last:
        elapsed = (datetime.utcnow() - last).total_seconds()
        return elapsed >= runbook.cooldown_sec
    return True


async def execute_runbook(
    db: AsyncSession,
    runbook: Runbook,
    incident_id: int = None,
    executor: str = "system"
) -> RunbookExecution:
    """执行 Runbook 脚本"""
    # Check cooldown
    if not await check_cooldown(runbook):
        execution = RunbookExecution(
            runbook_id=runbook.id,
            incident_id=incident_id,
            triggered_by="auto" if executor == "system" else "manual",
            executor=executor,
            result="skipped",
            stdout="",
            stderr=f"Cooldown not expired (min {runbook.cooldown_sec}s)",
            duration_ms=0,
            started_at=datetime.utcnow(),
            ended_at=datetime.utcnow(),
        )
        db.add(execution)
        # Log skipped execution
        log = ActionLog(
            source_type="runbook",
            source_id=runbook.id,
            target_asset_id=None,
            action=f"Runbook: {runbook.name} (skipped: cooldown)",
            execution_status="skipped",
            output_detail=f"Cooldown not expired (min {runbook.cooldown_sec}s)",
        )
        db.add(log)
        await db.flush()
        return execution

    script_path = runbook.script_path
    timeout = runbook.timeout_sec

    execution = RunbookExecution(
        runbook_id=runbook.id,
        incident_id=incident_id,
        triggered_by="auto" if executor == "system" else "manual",
        executor=executor,
        started_at=datetime.utcnow(),
    )
    db.add(execution)
    await db.flush()

    # Check if script exists
    if not os.path.exists(script_path):
        execution.result = "failed"
        execution.exit_code = -1
        execution.stderr = f"Script not found: {script_path}"
        execution.ended_at = datetime.utcnow()
        execution.duration_ms = 0

        # Track cooldown even for failures (prevent retry storms)
        _last_execution[runbook.id] = datetime.utcnow()

        # Log to action_logs
        log = ActionLog(
            source_type="runbook",
            source_id=runbook.id,
            target_asset_id=None,
            action=f"Runbook: {runbook.name}",
            execution_status="failed",
            output_detail=f"Script not found: {script_path}",
        )
        db.add(log)
        await db.flush()
        return execution

    # Execute script
    start_time = time.monotonic()
    try:
        cmd = [script_path]
        if runbook.script_type == "python":
            cmd = ["python3", script_path]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            execution.result = "timeout"
            execution.exit_code = -1
            execution.stderr = f"Execution timed out after {timeout}s"
            execution.ended_at = datetime.utcnow()
            execution.duration_ms = int((time.monotonic() - start_time) * 1000)
            await db.flush()
            return execution

        duration_ms = int((time.monotonic() - start_time) * 1000)
        execution.exit_code = proc.returncode
        execution.stdout = stdout.decode("utf-8", errors="replace")[:10000]
        execution.stderr = stderr.decode("utf-8", errors="replace")[:10000]
        execution.duration_ms = duration_ms
        execution.result = "success" if proc.returncode == 0 else "failed"
        execution.ended_at = datetime.utcnow()

    except Exception as e:
        execution.result = "error"
        execution.exit_code = -1
        execution.stderr = str(e)
        execution.ended_at = datetime.utcnow()
        execution.duration_ms = int((time.monotonic() - start_time) * 1000)

    # Update cooldown
    _last_execution[runbook.id] = datetime.utcnow()

    # Log to action_logs
    log = ActionLog(
        source_type="runbook",
        source_id=runbook.id,
        target_asset_id=None,
        action=f"Runbook: {runbook.name}",
        execution_status=execution.result,
        output_detail=f"exit_code={execution.exit_code}\nstdout={execution.stdout[:500]}",
    )
    db.add(log)

    # If linked to incident, update incident summary
    if incident_id:
        result_inc = await db.execute(select(Incident).where(Incident.id == incident_id))
        inc = result_inc.scalar_one_or_none()
        if inc:
            note = f"\n[Runbook {runbook.name}] result={execution.result}, exit={execution.exit_code}"
            inc.summary = (inc.summary or "") + note

    await db.flush()
    return execution


async def auto_execute_for_incident(db: AsyncSession, incident: Incident):
    """根据 Incident 特征自动匹配并执行 Runbook"""
    if incident.status != "open":
        return

    # Find matching runbooks
    result = await db.execute(
        select(Runbook).where(
            Runbook.auto_enabled == True,
            Runbook.approval_required == False
        )
    )
    runbooks = result.scalars().all()

    for rb in runbooks:
        # Match by trigger_class
        if rb.trigger_class:
            # Match incident severity or event class
            if rb.trigger_class in ["service_down", "resource_alert", "disk_full"]:
                await execute_runbook(db, rb, incident.id, "system")
