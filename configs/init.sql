-- Ops Platform Init SQL

-- asset_cache: 缓存 NetBox 资产数据
CREATE TABLE IF NOT EXISTS asset_cache (
    id BIGSERIAL PRIMARY KEY,
    netbox_id INTEGER UNIQUE,
    device_name VARCHAR(200) NOT NULL,
    site VARCHAR(100),
    rack VARCHAR(100),
    device_role VARCHAR(100),
    device_type VARCHAR(100),
    primary_ip VARCHAR(50),
    status VARCHAR(50) DEFAULT 'active',
    service VARCHAR(100),
    owner VARCHAR(100),
    criticality VARCHAR(20) DEFAULT 'P2',
    env VARCHAR(50) DEFAULT 'lab',
    monitoring_enabled BOOLEAN DEFAULT TRUE,
    custom_fields JSONB DEFAULT '{}',
    last_synced_at TIMESTAMP DEFAULT NOW(),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_asset_cache_device ON asset_cache(device_name);
CREATE INDEX idx_asset_cache_site ON asset_cache(site);
CREATE INDEX idx_asset_cache_ip ON asset_cache(primary_ip);

-- topology_edge: 拓扑关系
CREATE TABLE IF NOT EXISTS topology_edge (
    id BIGSERIAL PRIMARY KEY,
    src_ci VARCHAR(200),
    dst_ci VARCHAR(200),
    edge_type VARCHAR(50),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW()
);

-- raw_alert: 原始告警载荷
CREATE TABLE IF NOT EXISTS raw_alert (
    id BIGSERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    source_event_id VARCHAR(200),
    payload_json JSONB NOT NULL,
    received_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_raw_alert_source ON raw_alert(source, received_at);

-- normalized_event: 统一事件模型
CREATE TABLE IF NOT EXISTS normalized_event (
    id BIGSERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    event_name VARCHAR(200) NOT NULL,
    alert_class VARCHAR(50),
    severity VARCHAR(20) NOT NULL,
    fingerprint VARCHAR(64),
    device VARCHAR(200),
    service VARCHAR(100),
    status VARCHAR(20) DEFAULT 'firing',
    summary TEXT,
    description TEXT,
    labels JSONB DEFAULT '{}',
    first_seen TIMESTAMP DEFAULT NOW(),
    last_seen TIMESTAMP DEFAULT NOW(),
    raw_alert_id BIGINT REFERENCES raw_alert(id)
);

CREATE INDEX idx_ne_fingerprint ON normalized_event(fingerprint);
CREATE INDEX idx_ne_device ON normalized_event(device, status);
CREATE INDEX idx_ne_severity ON normalized_event(severity, status);

-- incident: 故障实体
CREATE TABLE IF NOT EXISTS incident (
    id BIGSERIAL PRIMARY KEY,
    incident_no VARCHAR(30) UNIQUE NOT NULL,
    title VARCHAR(500),
    root_ci VARCHAR(200),
    severity VARCHAR(20) DEFAULT 'warning',
    status VARCHAR(20) DEFAULT 'open',
    change_related BOOLEAN DEFAULT FALSE,
    summary TEXT,
    first_seen TIMESTAMP DEFAULT NOW(),
    last_seen TIMESTAMP DEFAULT NOW(),
    resolved_at TIMESTAMP,
    acknowledged_by VARCHAR(100),
    acknowledged_at TIMESTAMP
);

CREATE INDEX idx_incident_status ON incident(status, severity);
CREATE INDEX idx_incident_ci ON incident(root_ci);

-- incident_event_map: Incident 与事件映射
CREATE TABLE IF NOT EXISTS incident_event_map (
    id BIGSERIAL PRIMARY KEY,
    incident_id BIGINT REFERENCES incident(id) ON DELETE CASCADE,
    event_id BIGINT REFERENCES normalized_event(id) ON DELETE CASCADE,
    relation_type VARCHAR(50) DEFAULT 'primary',
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(incident_id, event_id)
);

-- runbook: Runbook 元数据
CREATE TABLE IF NOT EXISTS runbook (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    trigger_class VARCHAR(100),
    script_path VARCHAR(500),
    script_type VARCHAR(20) DEFAULT 'shell',
    auto_enabled BOOLEAN DEFAULT FALSE,
    approval_required BOOLEAN DEFAULT TRUE,
    cooldown_sec INTEGER DEFAULT 300,
    max_retry INTEGER DEFAULT 1,
    timeout_sec INTEGER DEFAULT 120,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- runbook_execution: 执行历史
CREATE TABLE IF NOT EXISTS runbook_execution (
    id BIGSERIAL PRIMARY KEY,
    runbook_id BIGINT REFERENCES runbook(id),
    incident_id BIGINT REFERENCES incident(id),
    triggered_by VARCHAR(50),
    executor VARCHAR(100) DEFAULT 'system',
    result VARCHAR(20),
    exit_code INTEGER,
    stdout TEXT,
    stderr TEXT,
    duration_ms INTEGER,
    started_at TIMESTAMP DEFAULT NOW(),
    ended_at TIMESTAMP
);

CREATE INDEX idx_rbe_runbook ON runbook_execution(runbook_id, started_at);

-- action_logs: 操作审计日志
CREATE TABLE IF NOT EXISTS action_logs (
    id BIGSERIAL PRIMARY KEY,
    source_type VARCHAR(50),
    source_id BIGINT,
    target_asset_id BIGINT,
    action VARCHAR(200),
    execution_status VARCHAR(20),
    output_detail TEXT,
    executed_at TIMESTAMP DEFAULT NOW()
);

-- Insert default runbooks
INSERT INTO runbook (name, description, trigger_class, script_path, script_type, auto_enabled, approval_required, cooldown_sec) VALUES
('服务重启', '重启异常服务进程', 'service_down', '/scripts/restart_service.sh', 'shell', TRUE, FALSE, 120),
('诊断信息采集', '收集系统诊断信息', 'resource_alert', '/scripts/collect_diagnostics.sh', 'shell', TRUE, TRUE, 300),
('日志清理', '清理过期日志释放磁盘空间', 'disk_full', '/scripts/cleanup_logs.sh', 'shell', TRUE, FALSE, 600)
ON CONFLICT DO NOTHING;
