# 统一监控与告警治理平台 — WSL 部署文档

> 适用环境：Windows 10/11 + WSL2 + Docker Desktop  
> 项目位置：`D:\ops-platform`（Windows 侧）→ `/mnt/d/ops-platform`（WSL 侧）

---

## 一、前置环境准备

### 1.1 启用 WSL2

以 **管理员身份** 打开 PowerShell，执行：

```powershell
wsl --install
```

如果已安装 WSL1，升级到 WSL2：

```powershell
wsl --set-default-version 2
```

安装完成后重启电脑。首次启动会要求设置 Linux 用户名和密码。

### 1.2 安装 Docker Desktop for Windows

1. 下载地址：https://www.docker.com/products/docker-desktop/
2. 安装时勾选 **"Use WSL 2 based engine"**
3. 安装完成后打开 Docker Desktop，进入 **Settings → General**，确认勾选：
   - ✅ Use the WSL 2 based engine
4. 进入 **Settings → Resources → WSL Integration**，开启你的发行版（如 Ubuntu）

### 1.3 验证环境

在 WSL 终端中执行：

```bash
# 检查 Docker
docker --version
# 预期输出: Docker version 24.x.x 或更高

# 检查 Docker Compose
docker compose version
# 预期输出: Docker Compose version v2.x.x 或更高

# 检查 WSL 版本
wsl.exe -l -v
# 预期: NAME  STATE  VERSION
#       Ubuntu  Running  2
```

### 1.4 配置 WSL 内存（推荐）

在 Windows 用户目录创建或编辑 `C:\Users\<你的用户名>\.wslconfig`：

```ini
[wsl2]
memory=4GB
processors=2
swap=2GB
```

保存后重启 WSL：

```powershell
wsl --shutdown
wsl
```

---

## 二、项目放置与文件准备

### 2.1 放置项目

将项目文件夹放到 D 盘根目录：

```
D:\ops-platform\
├── docker-compose.yml
├── README.md
├── backend\
├── frontend\
├── configs\
├── scripts\
└── grafana\
```

### 2.2 在 WSL 中访问项目

打开 WSL 终端，D 盘的路径是 `/mnt/d/`：

```bash
# 进入项目目录
cd /mnt/d/ops-platform

# 确认文件存在
ls -la
# 应看到 docker-compose.yml、backend/、frontend/ 等
```

### 2.3 修复脚本权限

Windows 文件系统在 WSL 中默认没有执行权限，需要手动设置：

```bash
chmod +x /mnt/d/ops-platform/scripts/*.sh
```

### 2.4 修复换行符（关键！）

Windows 编辑过的文件可能包含 `\r\n` 换行符，会导致脚本和配置文件出错：

```bash
# 安装 dos2unix
sudo apt update && sudo apt install -y dos2unix

# 转换所有脚本和配置文件
find /mnt/d/ops-platform -name "*.sh" -exec dos2unix {} \;
find /mnt/d/ops-platform -name "*.yml" -exec dos2unix {} \;
find /mnt/d/ops-platform -name "*.conf" -exec dos2unix {} \;
find /mnt/d/ops-platform -name "*.sql" -exec dos2unix {} \;
find /mnt/d/ops-platform -name "*.py" -exec dos2unix {} \;
```

> ⚠️ **这一步非常重要**，不处理会导致容器启动失败。

---

## 三、启动服务

### 3.1 拉取镜像并启动

```bash
cd /mnt/d/ops-platform

# 拉取所有镜像（首次较慢，约 1-2GB）
docker compose pull

# 后台启动所有服务
docker compose up -d
```

### 3.2 查看启动状态

```bash
docker compose ps
```

正常输出应类似：

```
NAME                    STATUS              PORTS
ops-platform-postgres-1     Up (healthy)    0.0.0.0:5432->5432/tcp
ops-platform-redis-1        Up (healthy)    0.0.0.0:6379->6379/tcp
ops-platform-prometheus-1   Up              0.0.0.0:9090->9090/tcp
ops-platform-alertmanager-1 Up              0.0.0.0:9093->9093/tcp
ops-platform-loki-1         Up              0.0.0.0:3100->3100/tcp
ops-platform-grafana-1      Up              0.0.0.0:3000->3000/tcp
ops-platform-backend-1      Up              0.0.0.0:8000->8000/tcp
ops-platform-frontend-1     Up              0.0.0.0:8080->8080/tcp
```

### 3.3 查看日志（排错用）

```bash
# 查看所有服务日志
docker compose logs

# 只看后端日志
docker compose logs backend -f

# 只看最近 50 行
docker compose logs --tail=50
```

---

## 四、访问各服务

所有服务从 **Windows 浏览器** 直接访问：

| 服务 | 地址 | 账号密码 | 说明 |
|------|------|----------|------|
| **运维平台前端** | http://localhost:8080 | — | 主操作界面 |
| **FastAPI 接口文档** | http://localhost:8000/docs | — | Swagger UI |
| **Grafana 看板** | http://localhost:3000 | admin / admin123 | 监控可视化 |
| **Prometheus** | http://localhost:9090 | — | 指标查询 |
| **Alertmanager** | http://localhost:9093 | — | 告警管理 |

> WSL2 的端口会自动映射到 Windows 的 localhost，无需额外配置。

---

## 五、功能验证

### 5.1 检查前端页面

打开 http://localhost:8080，确认：

- [ ] 页面正常加载，左侧菜单可见
- [ ] Dashboard 总览页显示统计数据
- [ ] 资产管理页显示 4 台 Demo 设备（ops-core、node-1、node-2、node-3）
- [ ] 自动化策略页显示 3 个 Runbook（服务重启、诊断采集、日志清理）

### 5.2 测试告警 Webhook

在 WSL 终端中执行：

```bash
curl -X POST http://localhost:8000/api/v1/webhook/alerts \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: ops_platform_webhook_2026" \
  -d '{
    "receiver": "ops-platform",
    "status": "firing",
    "alerts": [{
      "status": "firing",
      "labels": {
        "alertname": "HighCPUUsage",
        "severity": "warning",
        "device": "node-1",
        "service": "app-service",
        "instance": "10.0.0.2:9100",
        "alert_class": "resource"
      },
      "annotations": {
        "summary": "High CPU usage on node-1"
      },
      "fingerprint": "test001"
    }],
    "groupLabels": {},
    "commonLabels": {},
    "commonAnnotations": {}
  }'
```

预期返回：`{"status":"ok","processed":{...}}`

然后在前端 **告警与事件中心** 页面，应能看到新生成的告警事件和 Incident。

### 5.3 测试 Runbook 执行

在前端 **自动化策略** 页面，点击"诊断信息采集"旁的 **执行** 按钮，应能看到执行结果（stdout/stderr）。

### 5.4 测试 API 文档

打开 http://localhost:8000/docs，可交互测试所有接口。

---

## 六、常见问题

### Q1: `docker compose up` 报端口占用

```
Error: Bind for 0.0.0.0:5432 failed: port is already allocated
```

**解决**：修改 `docker-compose.yml` 中的端口映射，例如将 `5432:5432` 改为 `5433:5432`。或者关闭占用该端口的程序：

```powershell
# Windows 中查看端口占用
netstat -ano | findstr :5432
```

### Q2: 容器反复重启，日志报 `connection refused`

**原因**：后端启动时数据库还没准备好。

**解决**：后端容器配置了 healthcheck 依赖，正常情况下会自动等待。如果仍出错：

```bash
# 重启后端
docker compose restart backend
```

### Q3: 前端页面空白或 API 请求失败

**原因**：可能是 nginx 反向代理配置问题。

**解决**：
```bash
# 检查后端是否正常
curl http://localhost:8000/health

# 检查前端 nginx 配置
docker compose exec frontend cat /etc/nginx/conf.d/default.conf
```

### Q4: 文件权限问题（`Permission denied`）

**原因**：WSL 访问 `/mnt/d/` 下的文件权限受限。

**解决**：
```bash
# 在 /etc/wsl.conf 中添加
sudo tee /etc/wsl.conf << 'EOF'
[automount]
enabled = true
options = "metadata,umask=22,fmask=11"
EOF

# 重启 WSL
wsl --shutdown
wsl
```

### Q5: 磁盘空间不足

```bash
# 清理 Docker 缓存
docker system prune -a --volumes

# 查看 WSL 磁盘占用
wsl --system -d Ubuntu df -h
```

### Q6: 修改了配置文件但不生效

```bash
# 重建并重启指定服务
docker compose up -d --build backend

# 或者全部重建
docker compose down
docker compose build
docker compose up -d
```

---

## 七、服务管理命令

```bash
# 停止所有服务
docker compose down

# 停止并删除数据卷（清空数据库）
docker compose down -v

# 重启单个服务
docker compose restart backend

# 查看资源占用
docker stats

# 进入后端容器调试
docker compose exec backend bash

# 查看数据库
docker compose exec postgres psql -U ops -d ops_platform -c "SELECT * FROM asset_cache;"
```

---

## 八、生产环境加固建议

> 以下为后续演进方向，原型阶段可暂不处理。

| 项目 | 建议 |
|------|------|
| 数据库密码 | 将 `docker-compose.yml` 中的密码改为环境变量引用 |
| Webhook 密钥 | 定期轮换 `WEBHOOK_SECRET` |
| Grafana 密码 | 首次登录后修改 admin 密码 |
| HTTPS | 使用 Nginx + Let's Encrypt 或 Caddy 反代 |
| 备份 | 定期备份 PostgreSQL 卷：`docker compose exec postgres pg_dump -U ops ops_platform > backup.sql` |
| 日志 | 配置 Docker 日志轮转，避免磁盘写满 |

---

## 九、架构总览

```
Windows 浏览器
    │
    ▼ (localhost)
┌─────────────────────────────── WSL2 ────────────────────────────────┐
│                                                                       │
│  ┌─:8080─→ frontend (Nginx) ──proxy──→ :8000 backend (FastAPI)      │
│  │                                          │                         │
│  │                            ┌─────────────┼─────────────┐          │
│  │                            ▼             ▼             ▼          │
│  │                      :5432 PostgreSQL  :6379 Redis   :9090 Prometheus│
│  │                                                      :9093 Alertmgr │
│  │                                                      :3100 Loki    │
│  │                                                      :3000 Grafana │
│  └──────────────────────────────────────────────────────────────────┘
```

---

*文档版本: v1.0 | 最后更新: 2026-04-19*
