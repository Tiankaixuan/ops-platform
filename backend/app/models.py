from sqlalchemy import (
    Column, BigInteger, Integer, String, Boolean, Text, Float, DateTime, ForeignKey, JSON, func
)
from sqlalchemy.orm import relationship
from app.database import Base
from datetime import datetime


class AssetCache(Base):
    __tablename__ = "asset_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    netbox_id = Column(Integer, unique=True, nullable=True)
    device_name = Column(String(200), nullable=False)
    site = Column(String(100))
    rack = Column(String(100))
    device_role = Column(String(100))
    device_type = Column(String(100))
    primary_ip = Column(String(50))
    status = Column(String(50), default="active")
    service = Column(String(100))
    owner = Column(String(100))
    criticality = Column(String(20), default="P2")
    env = Column(String(50), default="lab")
    monitoring_enabled = Column(Boolean, default=True)
    custom_fields = Column(JSON, default={})
    last_synced_at = Column(DateTime, default=func.now())
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class TopologyEdge(Base):
    __tablename__ = "topology_edge"

    id = Column(Integer, primary_key=True, autoincrement=True)
    src_ci = Column(String(200))
    dst_ci = Column(String(200))
    edge_type = Column(String(50))
    metadata_ = Column("metadata", JSON, default={})
    created_at = Column(DateTime, default=func.now())


class RawAlert(Base):
    __tablename__ = "raw_alert"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), nullable=False)
    source_event_id = Column(String(200))
    payload_json = Column(JSON, nullable=False)
    received_at = Column(DateTime, default=func.now())

    events = relationship("NormalizedEvent", back_populates="raw_alert")


class NormalizedEvent(Base):
    __tablename__ = "normalized_event"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), nullable=False)
    event_name = Column(String(200), nullable=False)
    alert_class = Column(String(50))
    severity = Column(String(20), nullable=False)
    fingerprint = Column(String(64))
    device = Column(String(200))
    service = Column(String(100))
    status = Column(String(20), default="firing")
    summary = Column(Text)
    description = Column(Text)
    labels = Column(JSON, default={})
    first_seen = Column(DateTime, default=func.now())
    last_seen = Column(DateTime, default=func.now())
    raw_alert_id = Column(Integer, ForeignKey("raw_alert.id"))

    raw_alert = relationship("RawAlert", back_populates="events")


class Incident(Base):
    __tablename__ = "incident"

    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_no = Column(String(30), unique=True, nullable=False)
    title = Column(String(500))
    root_ci = Column(String(200))
    severity = Column(String(20), default="warning")
    status = Column(String(20), default="open")
    change_related = Column(Boolean, default=False)
    summary = Column(Text)
    first_seen = Column(DateTime, default=func.now())
    last_seen = Column(DateTime, default=func.now())
    resolved_at = Column(DateTime)
    acknowledged_by = Column(String(100))
    acknowledged_at = Column(DateTime)

    events = relationship("IncidentEventMap", back_populates="incident")
    executions = relationship("RunbookExecution", back_populates="incident")


class IncidentEventMap(Base):
    __tablename__ = "incident_event_map"

    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_id = Column(Integer, ForeignKey("incident.id", ondelete="CASCADE"))
    event_id = Column(Integer, ForeignKey("normalized_event.id", ondelete="CASCADE"))
    relation_type = Column(String(50), default="primary")
    created_at = Column(DateTime, default=func.now())

    incident = relationship("Incident", back_populates="events")
    event = relationship("NormalizedEvent")


class Runbook(Base):
    __tablename__ = "runbook"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    trigger_class = Column(String(100))
    script_path = Column(String(500))
    script_type = Column(String(20), default="shell")
    auto_enabled = Column(Boolean, default=False)
    approval_required = Column(Boolean, default=True)
    cooldown_sec = Column(Integer, default=300)
    max_retry = Column(Integer, default=1)
    timeout_sec = Column(Integer, default=120)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    executions = relationship("RunbookExecution", back_populates="runbook")


class RunbookExecution(Base):
    __tablename__ = "runbook_execution"

    id = Column(Integer, primary_key=True, autoincrement=True)
    runbook_id = Column(Integer, ForeignKey("runbook.id"))
    incident_id = Column(Integer, ForeignKey("incident.id"))
    triggered_by = Column(String(50))
    executor = Column(String(100), default="system")
    result = Column(String(20))
    exit_code = Column(Integer)
    stdout = Column(Text)
    stderr = Column(Text)
    duration_ms = Column(Integer)
    started_at = Column(DateTime, default=func.now())
    ended_at = Column(DateTime)

    runbook = relationship("Runbook", back_populates="executions")
    incident = relationship("Incident", back_populates="executions")


class ActionLog(Base):
    __tablename__ = "action_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_type = Column(String(50))
    source_id = Column(Integer)
    target_asset_id = Column(Integer)
    action = Column(String(200))
    execution_status = Column(String(20))
    output_detail = Column(Text)
    executed_at = Column(DateTime, default=func.now())
