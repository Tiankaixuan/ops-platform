# 统一监控与告警治理平台 (Ops Platform)

> 基于 NetBox + Prometheus + Alertmanager + Grafana + Alloy + Loki + FastAPI 的机房智能运维原型系统

## 架构概览

```
┌──────────────────────────────────────────────────────────┐
│                    前端展示层 (Vue 3)                       │
│         Dashboard / 资产管理 / 告警中心 / Runbook           │
└──────────────────────┬───────────────────────────────────┘
                       │ REST API
┌──────────────────────▼───────────────────────────────────┐
│               业务事件层 (FastAPI)                         │
│  资产同步 │ 事件标准化 │ Incident聚合 │ Runbook执行引擎     │
│  Webhook接收 │ file_sd生成 │ 定时异常检测 │ 操作审计日志     │
└──┬──────────┬──────────┬──────────┬──────────────────────┘
   │          │          │          │
┌──▼───┐ ┌───▼────┐ ┌───▼────┐ ┌───▼─────┐
│NetBox│ │Prometh-│ │Alert-  │ │Loki     │
│资产  │ │eus     │ │manager │ │日志     │
│权威源│ │指标采集│ │告警治理│ │存储查询 │
└──────┘ └────────┘ └────────┘ └─────────┘
   ▲                                ▲
   │                                │
┌──┴──────────────────────────┐  ┌──┴──────┐
│ node_exporter + Alloy       │  │ Grafana │
│ (被监控节点)                 │  │ 可视化  │
└─────────────────────────────┘  └─────────┘
```

## 快速部署

### 前置条件

- Docker & Docker Compose
- 至少 4GB 可用内存

### 一键启动

```bash
cd ops-platform
docker compose up -d
```

### 访问服务

| 服务 | 地址 | 账号密码 |
|------|------|----------|
| **运维平台前端** | http://localhost:8080 | - |
| **FastAPI 文档** | http://localhost:8000/docs | - |
| **Grafana** | http://localhost:3000 | admin / admin123 |
| **Prometheus** | http://localhost:9090 | - |
| **Alertmanager** | http://localhost:9093 | - |

## 核心功能

### 1. 资产管理 (M1 + M2)
- 从 NetBox 自动同步资产数据（NetBox 不可用时使用内置 Demo 数据）
- 支持手动 CRUD 管理资产
- 自动生成 Prometheus file_sd 目标发现文件
- HTTP SD endpoint 预留（第二期）

### 2. 监控与告警 (M3 + M4)
- Prometheus 采集 node_exporter 指标
- 预配置 5 类告警规则：InstanceDown、HighCPU、HighMemory、DiskLow、HighLoad
- Alertmanager 分组、抑制、静默治理
- Webhook 接收告警并标准化为统一事件模型

### 3. Incident 引擎 (M6)
- 自动聚合规则：
  - 同设备 + 同告警类型 + 5分钟窗口内合并
  - InstanceDown 抑制同设备资源类次生告警
- 支持确认（ack）和关闭（resolve）操作
- 事件关联与生命周期管理

### 4. Runbook 自动化 (M7)
- 内置 3 个 Runbook：服务重启、诊断采集、日志清理
- 支持审批开关、冷却时间、超时控制、重试
- 执行结果 stdout/stderr 完整记录
- 低风险 Runbook 自动执行

### 5. 可视化 (Grafana)
- 预配置 Prometheus + Loki 数据源
- 统一看板展示

## API 接口清单

| 方法 | 接口 | 说明 |
|------|------|------|
| GET | /api/v1/dashboard/stats | 总览统计数据 |
| GET | /api/v1/dashboard/incident-trend | 告警趋势 |
| GET | /api/v1/dashboard/severity-distribution | 严重程度分布 |
| GET | /api/v1/assets | 资产列表（分页） |
| POST | /api/v1/assets | 新增资产 |
| GET | /api/v1/assets/{id} | 资产详情 |
| PUT | /api/v1/assets/{id} | 更新资产 |
| DELETE | /api/v1/assets/{id} | 删除资产 |
| POST | /api/v1/webhook/alerts | Alertmanager Webhook 接收 |
| GET | /api/v1/alerts | 告警事件列表（分页/过滤） |
| GET | /api/v1/anomalies | 异常事件列表 |
| GET | /api/v1/incidents | Incident 列表 |
| GET | /api/v1/incidents/{id} | Incident 详情 |
| POST | /api/v1/incidents/{id}/ack | 确认 Incident |
| POST | /api/v1/incidents/{id}/resolve | 关闭 Incident |
| GET | /api/v1/runbooks | Runbook 列表 |
| POST | /api/v1/runbooks/{id}/execute | 手动执行 Runbook |
| GET | /api/v1/runbooks/executions | 执行历史 |
| GET | /api/v1/logs | 操作审计日志 |
| POST | /api/v1/sync/netbox | 手动触发 NetBox 同步 |
| POST | /api/v1/sync/generate-sd | 生成 file_sd |
| POST | /api/v1/hooks/netbox/event | NetBox Event Rules 回调 |
| GET | /api/v1/discovery/prometheus/targets | HTTP SD (预留) |

## 数据库设计

核心表结构（详见 `configs/init.sql`）：

- `asset_cache` — 资产缓存（同步自 NetBox）
- `topology_edge` — 拓扑关系
- `raw_alert` — 原始告警载荷
- `normalized_event` — 统一事件模型
- `incident` — 故障实体
- `incident_event_map` — 事件-故障映射
- `runbook` — Runbook 元数据
- `runbook_execution` — 执行历史
- `action_logs` — 操作审计日志

## 目录结构

```
ops-platform/
├── docker-compose.yml          # 编排配置
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/                # 数据库迁移
│   └── app/
│       ├── main.py             # FastAPI 入口 + 定时任务
│       ├── config.py           # 配置管理
│       ├── database.py         # 数据库连接
│       ├── models.py           # SQLAlchemy 模型
│       ├── schemas.py          # Pydantic 数据模型
│       ├── routers/
│       │   ├── dashboard.py    # 仪表盘接口
│       │   ├── assets.py       # 资产管理接口
│       │   ├── alerts.py       # 告警与 Incident 接口
│       │   ├── runbooks.py     # Runbook 接口
│       │   └── sync.py         # 同步与发现接口
│       └── engines/
│           ├── incident_engine.py  # 事件标准化 + Incident 聚合
│           ├── runbook_engine.py   # Runbook 执行引擎
│           └── netbox_sync.py      # NetBox 资产同步
├── frontend/
│   ├── Dockerfile
│   ├── default.conf            # Nginx 配置
│   └── index.html              # Vue 3 SPA
├── configs/
│   ├── init.sql                # 数据库初始化
│   ├── prometheus/
│   │   ├── prometheus.yml      # Prometheus 配置
│   │   ├── alert.rules.yml     # 告警规则
│   │   └── file_sd/            # 服务发现文件
│   ├── alertmanager/
│   │   └── alertmanager.yml    # Alertmanager 路由与抑制
│   ├── loki/
│   │   └── loki-config.yml     # Loki 配置
│   └── grafana/
│       └── provisioning/       # Grafana 数据源与看板配置
├── scripts/
│   ├── restart_service.sh      # 服务重启 Runbook
│   ├── collect_diagnostics.sh  # 诊断信息采集 Runbook
│   └── cleanup_logs.sh         # 日志清理 Runbook
└── grafana/
    └── dashboards/             # Grafana 看板 JSON
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DATABASE_URL` | `postgresql+asyncpg://ops:ops_secret_2026@postgres:5432/ops_platform` | 数据库连接 |
| `REDIS_URL` | `redis://redis:6379/0` | Redis 连接 |
| `PROMETHEUS_URL` | `http://prometheus:9090` | Prometheus 地址 |
| `ALERTMANAGER_URL` | `http://alertmanager:9093` | Alertmanager 地址 |
| `NETBOX_URL` | `http://netbox:8080` | NetBox 地址 |
| `NETBOX_TOKEN` | _(空)_ | NetBox API Token |
| `WEBHOOK_SECRET` | `ops_platform_webhook_2026` | Webhook 签名密钥 |
| `NETBOX_SYNC_INTERVAL_SEC` | `300` | NetBox 同步间隔 |
| `INCIDENT_AGGREGATION_WINDOW_MIN` | `5` | Incident 聚合窗口（分钟） |

## 开发模式

### 仅启动后端（本地开发）

```bash
cd backend
pip install -r requirements.txt
export DATABASE_URL="postgresql+asyncpg://ops:ops_secret_2026@localhost:5432/ops_platform"
uvicorn app.main:app --reload --port 8000
```

### 仅启动数据库

```bash
docker compose up -d postgres redis
```

## 技术栈

| 层 | 组件 | 版本 |
|----|------|------|
| 前端 | Vue 3 + Element Plus + ECharts | CDN |
| 后端 | FastAPI + SQLAlchemy 2.0 + APScheduler | Python 3.11 |
| 数据库 | PostgreSQL | 15 |
| 缓存 | Redis | 7 |
| 指标 | Prometheus | 2.51 |
| 告警 | Alertmanager | 0.27 |
| 日志 | Loki | 2.9 |
| 可视化 | Grafana | 10.4 |
