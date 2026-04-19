"""NetBox 资产同步模块"""
import httpx
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import AssetCache
from app.config import get_settings
import json
import os

settings = get_settings()

# Demo data for when NetBox is not available
DEMO_ASSETS = [
    {"netbox_id": 1, "device_name": "ops-core", "site": "lab-01", "rack": "R01",
     "device_role": "server", "device_type": "vm", "primary_ip": "10.0.0.1",
     "status": "active", "service": "platform-core", "owner": "ops-team",
     "criticality": "P1", "env": "lab", "monitoring_enabled": True},
    {"netbox_id": 2, "device_name": "node-1", "site": "lab-01", "rack": "R01",
     "device_role": "worker", "device_type": "server", "primary_ip": "10.0.0.2",
     "status": "active", "service": "app-service", "owner": "dev-team",
     "criticality": "P2", "env": "lab", "monitoring_enabled": True},
    {"netbox_id": 3, "device_name": "node-2", "site": "lab-01", "rack": "R01",
     "device_role": "worker", "device_type": "server", "primary_ip": "10.0.0.3",
     "status": "active", "service": "data-service", "owner": "data-team",
     "criticality": "P2", "env": "lab", "monitoring_enabled": True},
    {"netbox_id": 4, "device_name": "node-3", "site": "lab-01", "rack": "R02",
     "device_role": "test", "device_type": "server", "primary_ip": "10.0.0.4",
     "status": "active", "service": "test-service", "owner": "qa-team",
     "criticality": "P3", "env": "lab", "monitoring_enabled": True},
]


async def sync_from_netbox(db: AsyncSession) -> dict:
    """从 NetBox 同步资产数据"""
    synced = 0
    created = 0
    updated = 0
    deleted = 0

    netbox_url = settings.NETBOX_URL
    netbox_token = settings.NETBOX_TOKEN

    devices = []

    if netbox_token and netbox_url:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                headers = {"Authorization": f"Token {netbox_token}"}
                # Fetch devices
                resp = await client.get(
                    f"{netbox_url}/api/dcim/devices/",
                    headers=headers,
                    params={"limit": 500}
                )
                if resp.status_code == 200:
                    data = resp.json()
                    for dev in data.get("results", []):
                        ip_addr = ""
                        if dev.get("primary_ip"):
                            ip_addr = dev["primary_ip"].get("address", "").split("/")[0]

                        devices.append({
                            "netbox_id": dev["id"],
                            "device_name": dev.get("name", ""),
                            "site": dev.get("site", {}).get("name", "") if dev.get("site") else "",
                            "rack": dev.get("rack", {}).get("name", "") if dev.get("rack") else "",
                            "device_role": dev.get("device_role", {}).get("name", "") if dev.get("device_role") else "",
                            "device_type": dev.get("device_type", {}).get("model", "") if dev.get("device_type") else "",
                            "primary_ip": ip_addr,
                            "status": dev.get("status", {}).get("value", "active") if dev.get("status") else "active",
                            "custom_fields": dev.get("custom_fields", {}),
                        })
        except Exception as e:
            print(f"NetBox connection failed, using demo data: {e}")
            devices = DEMO_ASSETS
    else:
        # Use demo data
        devices = DEMO_ASSETS

    # Upsert devices
    for dev_data in devices:
        netbox_id = dev_data.get("netbox_id")
        result = await db.execute(
            select(AssetCache).where(AssetCache.netbox_id == netbox_id)
        )
        asset = result.scalar_one_or_none()

        if asset:
            for k, v in dev_data.items():
                if k != "netbox_id" and v is not None:
                    setattr(asset, k, v)
            asset.last_synced_at = datetime.utcnow()
            updated += 1
        else:
            new_asset = AssetCache(**dev_data, last_synced_at=datetime.utcnow())
            db.add(new_asset)
            created += 1
        synced += 1

    await db.flush()

    # Generate file_sd after sync
    await generate_file_sd(db)

    return {"synced": synced, "created": created, "updated": updated, "deleted": deleted}


async def generate_file_sd(db: AsyncSession) -> int:
    """根据资产缓存生成 Prometheus file_sd JSON 文件"""
    result = await db.execute(
        select(AssetCache).where(
            AssetCache.monitoring_enabled == True,
            AssetCache.status == "active"
        )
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
                    "env": a.env or "lab",
                }
            })

    # Write file_sd JSON
    sd_dir = "/app/configs/prometheus/file_sd"
    os.makedirs(sd_dir, exist_ok=True)
    sd_path = os.path.join(sd_dir, "targets.json")
    with open(sd_path, "w") as f:
        json.dump(targets, f, indent=2)

    return len(targets)
