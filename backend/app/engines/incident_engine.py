"""事件标准化与 Incident 聚合引擎"""
import hashlib
import json
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.models import RawAlert, NormalizedEvent, Incident, IncidentEventMap
from app.schemas import AlertmanagerWebhook
from app.config import get_settings

settings = get_settings()


def generate_fingerprint(alert: dict) -> str:
    """生成告警指纹用于去重"""
    key_parts = [
        alert.get("labels", {}).get("alertname", ""),
        alert.get("labels", {}).get("device", alert.get("labels", {}).get("instance", "")),
        alert.get("labels", {}).get("alert_class", ""),
    ]
    return hashlib.md5("|".join(key_parts).encode()).hexdigest()


def classify_alert(alert: dict) -> str:
    """根据标签和告警名称分类"""
    alertname = alert.get("labels", {}).get("alertname", "").lower()
    labels = alert.get("labels", {})

    if labels.get("alert_class"):
        return labels["alert_class"]

    if "down" in alertname or "dead" in alertname:
        return "availability"
    if any(k in alertname for k in ["cpu", "memory", "disk", "load"]):
        return "resource"
    if any(k in alertname for k in ["latency", "error", "timeout"]):
        return "service"
    if "anomaly" in alertname:
        return "anomaly"

    return "general"


def normalize_alert(alert: dict, raw_alert_id: int) -> dict:
    """将 Alertmanager 告警标准化为统一事件模型"""
    labels = alert.get("labels", {})
    annotations = alert.get("annotations", {})

    severity = labels.get("severity", "warning")
    device = labels.get("device", labels.get("instance", "")).split(":")[0]
    service = labels.get("service", "")

    return {
        "source": "alertmanager",
        "event_name": labels.get("alertname", "unknown"),
        "alert_class": classify_alert(alert),
        "severity": severity,
        "fingerprint": generate_fingerprint(alert),
        "device": device,
        "service": service,
        "status": "resolved" if alert.get("status") == "resolved" else "firing",
        "summary": annotations.get("summary", ""),
        "description": annotations.get("description", ""),
        "labels": labels,
        "raw_alert_id": raw_alert_id,
    }


async def process_alertmanager_webhook(db: AsyncSession, payload: AlertmanagerWebhook) -> dict:
    """处理 Alertmanager Webhook 推送"""
    new_events = []

    for alert in payload.alerts:
        # 1. 写入 raw_alert
        raw = RawAlert(
            source="alertmanager",
            source_event_id=alert.get("fingerprint", ""),
            payload_json=alert,
        )
        db.add(raw)
        await db.flush()

        # 2. 标准化
        event_data = normalize_alert(alert, raw.id)

        # 3. 查重（基于 fingerprint）
        existing = await db.execute(
            select(NormalizedEvent).where(
                and_(
                    NormalizedEvent.fingerprint == event_data["fingerprint"],
                    NormalizedEvent.status == "firing"
                )
            )
        )
        existing_event = existing.scalar_one_or_none()

        if existing_event:
            # 更新已存在事件
            existing_event.last_seen = datetime.utcnow()
            if event_data["status"] == "resolved":
                existing_event.status = "resolved"
        else:
            # 创建新事件
            event = NormalizedEvent(**event_data)
            db.add(event)
            await db.flush()
            new_events.append(event)

    await db.flush()
    return {"new_events": new_events, "total_alerts": len(payload.alerts)}


async def aggregate_events_to_incident(db: AsyncSession, events: list[NormalizedEvent]):
    """
    Incident 聚合规则:
    1. 同设备 + 同告警类型 + 5分钟窗口内 → 合并
    2. InstanceDown 抑制同设备资源类症状
    3. 同机柜同服务多个 critical → 聚合为一个 Incident
    """
    window = timedelta(minutes=settings.INCIDENT_AGGREGATION_WINDOW_MIN)

    for event in events:
        if event.status != "firing":
            continue

        # 规则1: 查找同设备同类活跃 Incident
        now = datetime.utcnow()
        existing = await db.execute(
            select(Incident).where(
                and_(
                    Incident.root_ci == event.device,
                    Incident.status == "open",
                    Incident.last_seen >= now - window
                )
            ).order_by(Incident.first_seen.desc())
        )
        matched_incident = existing.scalars().first()

        # 规则2: InstanceDown 抑制资源类次生告警
        if event.alert_class == "resource" and event.device:
            down_event = await db.execute(
                select(NormalizedEvent).where(
                    and_(
                        NormalizedEvent.device == event.device,
                        NormalizedEvent.event_name.ilike("%Down%"),
                        NormalizedEvent.status == "firing"
                    )
                )
            )
            if down_event.scalar_one_or_none():
                # 设备已 Down，资源告警为次生，不单独创建 Incident
                continue

        if matched_incident:
            # 合并到已有 Incident
            map_entry = IncidentEventMap(
                incident_id=matched_incident.id,
                event_id=event.id,
                relation_type="related"
            )
            db.add(map_entry)
            matched_incident.last_seen = now
            if event.severity == "critical" and matched_incident.severity != "critical":
                matched_incident.severity = "critical"
            matched_incident.title = f"{matched_incident.title} (+{event.event_name})"
        else:
            # 创建新 Incident
            inc_no = f"INC-{now.strftime('%Y%m%d%H%M%S')}-{event.device[:6] if event.device else 'unk'}"
            incident = Incident(
                incident_no=inc_no,
                title=f"{event.event_name} on {event.device or 'unknown'}",
                root_ci=event.device,
                severity=event.severity,
                status="open",
                summary=event.summary or event.description,
                first_seen=now,
                last_seen=now,
            )
            db.add(incident)
            await db.flush()

            map_entry = IncidentEventMap(
                incident_id=incident.id,
                event_id=event.id,
                relation_type="primary"
            )
            db.add(map_entry)

    await db.flush()
