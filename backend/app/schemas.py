from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import datetime


# --- Asset ---
class AssetBase(BaseModel):
    device_name: str
    site: Optional[str] = None
    rack: Optional[str] = None
    device_role: Optional[str] = None
    device_type: Optional[str] = None
    primary_ip: Optional[str] = None
    status: str = "active"
    service: Optional[str] = None
    owner: Optional[str] = None
    criticality: str = "P2"
    env: str = "lab"
    monitoring_enabled: bool = True


class AssetCreate(AssetBase):
    netbox_id: Optional[int] = None


class AssetResponse(AssetBase):
    id: int
    netbox_id: Optional[int]
    last_synced_at: Optional[datetime]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


# --- Incident ---
class IncidentResponse(BaseModel):
    id: int
    incident_no: str
    title: Optional[str]
    root_ci: Optional[str]
    severity: str
    status: str
    change_related: bool
    summary: Optional[str]
    first_seen: Optional[datetime]
    last_seen: Optional[datetime]
    resolved_at: Optional[datetime]
    acknowledged_by: Optional[str]
    acknowledged_at: Optional[datetime]
    event_count: int = 0

    class Config:
        from_attributes = True


class IncidentDetail(IncidentResponse):
    events: list[Any] = []
    executions: list[Any] = []


class IncidentAck(BaseModel):
    acknowledged_by: str = "operator"


class IncidentResolve(BaseModel):
    resolution_note: Optional[str] = None


# --- Normalized Event ---
class EventResponse(BaseModel):
    id: int
    source: str
    event_name: str
    alert_class: Optional[str]
    severity: str
    fingerprint: Optional[str]
    device: Optional[str]
    service: Optional[str]
    status: str
    summary: Optional[str]
    first_seen: Optional[datetime]
    last_seen: Optional[datetime]

    class Config:
        from_attributes = True


# --- Runbook ---
class RunbookResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    trigger_class: Optional[str]
    script_path: Optional[str]
    script_type: str
    auto_enabled: bool
    approval_required: bool
    cooldown_sec: int
    max_retry: int
    timeout_sec: int
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


class RunbookExecute(BaseModel):
    incident_id: Optional[int] = None
    executor: str = "operator"
    parameters: dict = {}


class RunbookExecutionResponse(BaseModel):
    id: int
    runbook_id: int
    incident_id: Optional[int]
    triggered_by: Optional[str]
    executor: str
    result: Optional[str]
    exit_code: Optional[int]
    stdout: Optional[str]
    stderr: Optional[str]
    duration_ms: Optional[int]
    started_at: Optional[datetime]
    ended_at: Optional[datetime]

    class Config:
        from_attributes = True


# --- Webhook ---
class AlertmanagerWebhook(BaseModel):
    receiver: str = ""
    status: str = "firing"
    alerts: list[dict] = []
    groupLabels: dict = {}
    commonLabels: dict = {}
    commonAnnotations: dict = {}
    externalURL: str = ""


class NetboxWebhook(BaseModel):
    event: str = ""
    model: str = ""
    data: dict = {}


# --- Dashboard ---
class DashboardStats(BaseModel):
    total_assets: int = 0
    active_assets: int = 0
    open_incidents: int = 0
    critical_incidents: int = 0
    today_alerts: int = 0
    unhandled_events: int = 0
    runbooks_executed_today: int = 0
    success_rate: float = 0.0


# --- Pagination ---
class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
    pages: int
