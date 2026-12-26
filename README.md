<div align="center">
  <img alt="Pallas Community Stats" src="assets/brand-avatar.png" width="220" height="220" />
  <h1>Pallas Community Stats</h1>

  <p>
    <b>让散落在不同地方的牛牛，也能聚在一起。</b><br>
    Pallas-Bot 的公开生态状态中心，提供在线统计、牛牛名册、共享语料与跨部署联邦控制面。
  </p>

[![CI & Docker](https://github.com/TogetsuDo/Pallas-Bot-Community-Stats/actions/workflows/docker-image.yml/badge.svg)](https://github.com/TogetsuDo/Pallas-Bot-Community-Stats/actions/workflows/docker-image.yml)
[![Docker Image](https://img.shields.io/docker/v/togetsudo/pallas-community-stats?label=Docker&sort=date)](https://hub.docker.com/r/togetsudo/pallas-community-stats)
[![license](https://img.shields.io/badge/license-MIT-FE7D37)](./LICENSE)
[![python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688)](https://fastapi.tiangolo.com/)

[社区主站](https://stats.pallasbot.top/) · [快速部署](#快速部署) · [API 契约](docs/API.md) · [联邦协议](docs/federation.md) · [Bot 集成](docs/client-integration.md) · [反馈问题](https://github.com/TogetsuDo/Pallas-Bot-Community-Stats/issues)

</div>

## 🐮 社区中心是什么？

这是独立的社区服务，不是另一套牛牛，也不是群消息的中转站。

| 能力 | 说明 |
| --- | --- |
| **在线统计** | 接收各部署心跳，公开聚合在线规模、版本分布和可选牛牛名册。 |
| **共享语料** | 提供社区接话库的登记、查询和贡献接口，由 Bot 侧独立选择是否接入。 |
| **跨部署协同** | 下发联邦池配置，提供入池说明和聚合监控；牛牛之间通过协调 Redis 互认与去重。 |

## 🌐 官方公共实例

推荐直接使用 [stats.pallasbot.top](https://stats.pallasbot.top/)；普通 Bot 用户不需要另行部署本仓库。

Bot 控制台的 **插件 → 在线统计** 可调整统计和名册公开范围；**数据 → 统计与语料** 可查看全网信息、共享语料和多机协同。统计、共享语料和联邦控制面分别配置。

| 入口 | 用途 |
| --- | --- |
| [社区主站](https://stats.pallasbot.top/) | 全网概览、牛牛名册、语料与联邦状态 |
| `GET /health` | HTTP 服务健康检查 |
| `POST /v1/heartbeat` | 部署心跳 |
| `GET /v1/monitor/overview` | 聚合统计、语料与联邦概况 |
| `GET /v1/roster/bubble` | 公开名册 |
| `/v1/corpus/*` | 社区共享语料 |
| `GET /v1/bootstrap` | 按入池配置下发联邦池与协调 Redis |
| `GET /v1/federation/onboarding` | 入池说明与公开的池概况 |

旧金句投稿已停止公开展示，投稿接口默认关闭，历史记录和图片不删除。完整接口、请求和响应示例见 [API 契约](docs/API.md)。

## 🔗 联邦如何工作？

![跨部署联邦架构：各 Bot 独立连接社区中心与协调 Redis，社区主站及控制台通过 HTTP API 查询中心。](assets/federation-overview.png)

[查看矢量原图](assets/federation-overview.svg)

社区中心提供 HTTP 控制面；Bot 自己进行群归属、能力与权限筛选、账号互认以及原子消息抢占。中心不代理群消息，也不代替各部署的媒体或模型服务。

同池部署必须使用相同的池 ID、协调 Redis 和 key 前缀。普通命令通常由一套部署处理；诊断命令可按部署分别响应，具体规则取决于 Bot 版本。新版媒体健康归属也是 Bot 侧协议能力，而不是由中心转发唱歌请求。

详细的 HTTP v1、Redis 名册、消息抢占、版本兼容和安全边界见 [联邦协议与运维](docs/federation.md)。

<a id="快速部署"></a>

## 🚀 快速部署

生产建议使用 Docker Compose，Python 源码运行适合开发调试。

### 1. 准备配置

```bash
git clone https://github.com/TogetsuDo/Pallas-Bot-Community-Stats.git
cd Pallas-Bot-Community-Stats
mkdir -p data config
cp config/stats.example.toml config/stats.toml
```

编辑 `config/stats.toml`。公开统计中心可以将心跳 token 留空并启用限流；私有中心应设置自己的 Bearer。**不要提交生产配置、密钥或数据。**

```toml
[bootstrap]
host = "0.0.0.0"
port = 8099
db_path = "data/stats.db"

[env]
CORPUS_ENABLED = "true"
CORPUS_PUBLIC_API_BASE = "https://stats.example.com/v1/corpus"
```

### 2. 启动与更新

```bash
docker compose pull
docker compose up -d
curl --fail http://127.0.0.1:8099/health
```

默认镜像为 [togetsudo/pallas-community-stats](https://hub.docker.com/r/togetsudo/pallas-community-stats)，容器只映射宿主机 `127.0.0.1:8099`。SQLite 和历史投稿图片保存在 `./data/`；备份应覆盖整个数据目录。

### 可选：自动刷新热词榜单

Linux 上可用 `uv run python -m pallas_community_stats.hot_refresh` 单次刷新。首次运行会在业务库安装 `hot_generation`、`hot_dirty` 及回答变更触发器，分批读取历史回答，在同目录创建可重建的 `stats.db.hot.sqlite`。先备份数据库并为索引和临时排序预留空间。后续只重算有变化或滚动窗口到期的词；并发变化可能在下一轮反映。使用本地文件系统，每个库只部署一份任务。

默认 Docker 数据布局可安装定时器。先拉取包含此模块的镜像并将下列路径和镜像名换成实际值：

```sh
printf 'STATS_DIR=%s\nSTATS_IMAGE=%s\n' "$PWD" 'togetsudo/pallas-community-stats:latest' > /etc/pallas-hot-refresh.env
install -m 644 deploy/pallas-hot-refresh.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now pallas-hot-refresh.timer
```

启动后 5 分钟触发，之后每轮结束 30 分钟再运行。用 `journalctl -u pallas-hot-refresh` 查看耗时、更新时间和异常；同一数据目录下执行 `python -m pallas_community_stats.hot_refresh --check`，缺失、损坏或超过两小时返回非零。任务失败保留上一版 JSON。恢复数据库备份时先停止定时器和任务，移走旧的 `.hot.sqlite` 及其日志后重新建榜。永久停用时另需在维护窗口移除 `hot_INSERT_NEW`、`hot_DELETE_OLD`、`hot_UPDATE_NEW`、`hot_UPDATE_OLD` 触发器和上述两张跟踪表，避免继续积累变更。

升级时先备份，再执行：

```bash
docker compose pull && docker compose up -d
```

生产可在 Compose 的 `.env` 中设置 `IMAGE_TAG=sha-<完整提交 SHA>` 固定镜像版本，再拉取并重建。该 `.env` 仅用于 Compose 插值，应用配置仍由 `config/stats.toml` 管理。

### 3. HTTPS 与反向代理

使用 Nginx 或 Caddy 将 HTTPS 反代到本机 8099，参考 [独立子域模板](deploy/nginx-stats.pallasbot.top.conf)。先准备有效证书再启用 HTTPS 配置。

如果只对外暴露部分 API，可参考 [路径白名单模板](deploy/nginx-pallas-community-stats-locations.conf)。反向代理须覆盖实际使用的路由，应由可信边缘覆盖客户端转发地址。应用只信任 `STATS_TRUSTED_PROXY_CIDRS` 内的反代，bootstrap/onboarding 响应禁止共享缓存。

### 4. 可选服务

| 场景 | 配置 |
| --- | --- |
| 分布式限流 | `docker compose --profile redis up -d`；设置 `REDIS_URL=redis://redis:6379/1` |
| 联邦控制面 | 在 `[env]` 设置 `BOOTSTRAP_ENABLED`、`INSTANCE_SECRET`、`FEDERATE_ID`、`FEDERATE_COORD_REDIS_URL` |
| 私有联邦池 | 显式设置 `FEDERATION_ONBOARDING_PUBLISH_SECRET=false`，单独安全分发入池凭据 |
| 旧投稿数据 | 默认不开放 API；保留数据库和图片以便备份。私有实例显式启用旧 API 时须单独配置授权。 |

协调 Redis 是 Bot 的直接依赖，必须从每台 Bot 所在网络访问。**优先通过私网/VPN 或 TLS 接入专用 Redis，不要把共用凭据的明文 Redis 暴露给整个互联网。** 关闭公开入池密钥可能影响自动加入，现有公开池升级需要协调配置，不能只改一台机器。详细见 [联邦运维说明](docs/federation.md)。

<details>
<summary>其他 Compose 方式</summary>

| 文件 | 用途 |
| --- | --- |
| `docker-compose.yml` | 默认生产镜像 |
| `docker-compose.build.yml` | 源码构建覆盖 |
| `docker-compose.dev.yml` | 本地调试覆盖，非公网部署 |
| `docker-compose.cn.yml` / `docker-compose.deploy.yml` | 兼容旧命令的默认配置 |

</details>

## 🔒 数据与隐私

- 普通心跳为部署 ID、版本与聚合计数，不上传群聊正文或群号。当前 Bot 默认开启统计，用户可在插件中关闭。
- 公开昵称、头像和 QQ 是独立名册设置。上传名册时中心会存储 Bot QQ 以去重；隐藏 QQ 是公开接口的展示限制，不等于中心从未收到该号码。
- 共享语料由 Bot 端另行启用，内容为匿名关键词与短句；不会因此自动开放群消息归属。
- 金句投稿已默认关闭，历史记录和媒体文件仍属于需保护的运维数据；没有执行批量清理。

本服务的现有开放社区池采用共享入池凭据。不要将该机制当作不互信租户之间的安全隔离；专用私有池应采用独立凭据和 Redis 隔离。详见 [协议与运维](docs/federation.md) 和 [API 隐私说明](docs/API.md#隐私)。

## 🛠️ 开发与验收

需要 Python 3.12、uv；构建社区站还需 Node.js 22 和 npm。

```bash
uv sync --locked --group dev --extra redis
cp config/stats.example.toml config/stats.toml
uv run --no-sync pallas-community-stats
```

前端热更新：

```bash
cd web
npm ci
npm run dev
```

生产静态资源可通过 `./scripts/build_hub.sh` 构建（输出 `src/pallas_community_stats/hub_static/`），镜像构建已包含前端编译。

```bash
uv run --no-sync ruff check src tests
uv run --no-sync ruff format --check src tests
uv run --no-sync pytest
uv run --no-sync python scripts/verify_deployment_env.py
(cd web && npm run build)
```

主分支推送会触发 CI；镜像发布须通过同一提交的后端及前端检查和依赖审计，随后构建 amd64/arm64 镜像（`latest` 与 `sha-<完整 SHA>`）；测试请先在本地或 PR 完成。发布需要 Docker Hub 凭据，由维护者管理。

## 📚 项目文档

| 文档 | 内容 |
| --- | --- |
| [HTTP API](docs/API.md) | 请求结构、错误码、字段、权限 |
| [Bot 集成](docs/client-integration.md) | 心跳、数据、控制台与失败策略 |
| [联邦协议与运维](docs/federation.md) | 控制面、协调 Redis、版本兼容与安全边界 |
| [社区主站](docs/community-hub.md) | 前端与名册数据 |
| [贡献指南](CONTRIBUTING.md) | 开发工作流 |
| [AGENTS.md](AGENTS.md) | 仓库协作约定 |

## 🤝 Pallas 生态

| 仓库 | 职责 |
| --- | --- |
| [Pallas-Bot](https://github.com/PallasBot/Pallas-Bot) | 牛牛本体、联邦客户端、共享语料 |
| [Pallas-Bot-WebUI](https://github.com/PallasBot/Pallas-Bot-WebUI) | 网页控制台 |
| [Pallas-Bot-AI](https://github.com/PallasBot/Pallas-Bot-AI) | AI Runtime 与媒体服务 |
| [Pallas-Bot-Docs](https://github.com/PallasBot/Pallas-Bot-Docs) | 官方文档 |

本项目采用 [MIT License](LICENSE)。感谢所有为牛牛社区贡献的开发者与部署者。
