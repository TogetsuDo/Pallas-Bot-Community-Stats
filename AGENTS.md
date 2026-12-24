# AGENTS.md

## 项目

- **名称**：pallas-community-stats（中心服务，非 Bot 本体）
- **Python**：3.12+
- **依赖**：`uv`

## 运行配置

- **主配置**：`config/stats.toml`（示例见 [`config/stats.example.toml`](config/stats.example.toml)）
- **遗留**：根目录 `.env` 只读合并，**不要**再作为唯一配置源
- **实现**：`src/pallas_community_stats/repo_settings.py`

## 可选 Redis

多实例部署且 `heartbeat_token` 为空（公开写入）时，可在 `stats.toml` 的 `[env]` 设置 `REDIS_URL` 与 `STATS_REDIS_RATE_LIMIT_ENABLED=auto`，用于跨进程限流；不可达时回退进程内 `ratelimit.py`。

```bash
uv sync --extra redis
```

## 本地命令

```bash
uv sync --group dev
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest
uv run pallas-community-stats
```

## 约定

- API 变更须同步 `docs/API.md` 与 `docs/client-integration.md`；联邦契约变更还需同步 `docs/federation.md` 并验证 Bot 兼容。
- 统计心跳只存部署标识及聚合计数，不接收群号或群聊正文；可选名册会存储 Bot QQ 供去重，公开接口遵循展示开关。主动投稿可包含正文和图片。
- **语料 API**（`/v1/corpus/*`）仅存匿名 `keywords` 与短句回复，不含 QQ/群号；`group_id=0` 为社区全局语料。
- 默认不提交 `config/stats.toml`、`.env`、`data/`。

## Bot 侧

Pallas-Bot 仓库内的客户端实现另 PR；本仓库只维护中心服务与 HTTP 契约。
