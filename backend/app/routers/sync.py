from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.engines.netbox_sync import sync_from_netbox, generate_file_sd
from app.config import get_settings

router = APIRouter(prefix="/api/v1", tags=["sync"])
settings = get_settings()


@router.post("/sync/netbox")
async def trigger_netbox_sync(db: AsyncSession = Depends(get_db)):
    """手动触发 NetBox 资产同步"""
    result = await sync_from_netbox(db)
    return {"status": "ok", "synced": result}


@router.post("/sync/generate-sd")
async def trigger_sd_generation(db: AsyncSession = Depends(get_db)):
    """手动触发 Prometheus file_sd 文件生成"""
    count = await generate_file_sd(db)
    return {"status": "ok", "targets_generated": count}


@router.post("/hooks/netbox/event")
async def receive_netbox_event(payload: dict, db: AsyncSession = Depends(get_db)):
    """接收 NetBox Event Rules 触发的资产变更事件"""
    # Process Netbox webhook event
    event_type = payload.get("event", "")
    model = payload.get("model", "")
    data = payload.get("data", {})

    if model == "device" and data:
        from app.models import AssetCache
        from sqlalchemy import select
        device_name = data.get("name", "")
        netbox_id = data.get("id")

        result = await db.execute(
            select(AssetCache).where(AssetCache.netbox_id == netbox_id)
        )
        asset = result.scalar_one_or_none()

        if event_type == "deleted" and asset:
            await db.delete(asset)
        elif asset:
            asset.device_name = device_name
            asset.site = data.get("site", {}).get("name", "") if isinstance(data.get("site"), dict) else ""
            asset.primary_ip = data.get("primary_ip", {}).get("address", "").split("/")[0] if data.get("primary_ip") else ""
            asset.status = data.get("status", "active")
        elif event_type == "created":
            from app.models import AssetCache as AC
            new_asset = AC(
                netbox_id=netbox_id,
                device_name=device_name,
                site=data.get("site", {}).get("name", "") if isinstance(data.get("site"), dict) else "",
                primary_ip=data.get("primary_ip", {}).get("address", "").split("/")[0] if data.get("primary_ip") else "",
                status=data.get("status", "active")
            )
            db.add(new_asset)

        await db.flush()

    return {"status": "ok", "event": event_type, "model": model}


@router.get("/discovery/prometheus/targets")
async def get_prometheus_targets(db: AsyncSession = Depends(get_db)):
    """HTTP SD endpoint (第二期预留)"""
    from app.models import AssetCache
    from sqlalchemy import select

    result = await db.execute(
        select(AssetCache).where(AssetCache.monitoring_enabled == True, AssetCache.status == "active")
    )
    assets = result.scalars().all()

    targets = []
    for a in assets:
        if a.primary_ip:
            targets.append({
                "targets": [f"{a.primary_ip}:9100"],
                "labels": {
                    "device": a.device_name,
                    "site": a.site or "",
                    "rack": a.rack or "",
                    "service": a.service or "",
                    "owner": a.owner or "",
                    "criticality": a.criticality or "P2",
                    "env": a.env or "lab"
                }
            })

    return targets
