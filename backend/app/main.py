from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.config import get_settings
from app.database import engine, Base, async_session
from app.routers import dashboard, assets, alerts, runbooks, sync
from app.engines.netbox_sync import sync_from_netbox, generate_file_sd
from app.engines.runbook_engine import auto_execute_for_incident
from app.models import Incident
from sqlalchemy import select

settings = get_settings()
scheduler = AsyncIOScheduler()


async def scheduled_netbox_sync():
    """定时 NetBox 同步"""
    try:
        async with async_session() as db:
            await sync_from_netbox(db)
            await db.commit()
            print("[scheduler] NetBox sync completed")
    except Exception as e:
        print(f"[scheduler] NetBox sync error: {e}")


async def scheduled_anomaly_check():
    """定时异常检测（简化版 - 基于阈值）"""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=10) as client:
            # Query Prometheus for high-resource instances
            queries = {
                "cpu_high": '100 - (avg by (instance, device) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100) > 85',
                "memory_high": '(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100 > 90',
                "disk_high": '(1 - node_filesystem_avail_bytes{fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes) * 100 > 85',
            }
            prom_url = settings.PROMETHEUS_URL
            for name, query in queries.items():
                try:
                    resp = await client.get(f"{prom_url}/api/v1/query", params={"query": query})
                    if resp.status_code == 200:
                        data = resp.json()
                        results = data.get("data", {}).get("result", [])
                        if results:
                            print(f"[anomaly] {name}: {len(results)} instances flagged")
                except Exception:
                    pass
    except Exception as e:
        print(f"[scheduler] Anomaly check error: {e}")


async def scheduled_auto_runbook():
    """定时检查并执行自动 Runbook"""
    try:
        async with async_session() as db:
            result = await db.execute(
                select(Incident).where(Incident.status == "open")
            )
            incidents = result.scalars().all()
            for inc in incidents:
                await auto_execute_for_incident(db, inc)
            await db.commit()
    except Exception as e:
        print(f"[scheduler] Auto runbook error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    async with engine.begin() as conn:
        # Create tables if not exist (fallback for when init.sql hasn't run)
        await conn.run_sync(Base.metadata.create_all)

    # Start scheduler
    scheduler.add_job(scheduled_netbox_sync, "interval", seconds=settings.NETBOX_SYNC_INTERVAL_SEC, id="netbox_sync")
    scheduler.add_job(scheduled_anomaly_check, "interval", seconds=settings.ANOMALY_CHECK_INTERVAL_SEC, id="anomaly_check")
    scheduler.add_job(scheduled_auto_runbook, "interval", seconds=120, id="auto_runbook")
    scheduler.start()

    # Initial sync
    try:
        async with async_session() as db:
            await sync_from_netbox(db)
            await db.commit()
    except Exception as e:
        print(f"[startup] Initial sync failed: {e}")

    yield

    # Shutdown
    scheduler.shutdown()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="统一监控与告警治理平台 - 基于 NetBox + Prometheus + Alertmanager + Grafana + Loki + FastAPI",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(dashboard.router)
app.include_router(assets.router)
app.include_router(alerts.router)
app.include_router(runbooks.router)
app.include_router(sync.router)


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {"status": "ok"}
