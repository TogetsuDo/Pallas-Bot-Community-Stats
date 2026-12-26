# HTTP API 约定

版本：**v1**（路径前缀 `/v1`）。Bot 客户端实现见 [client-integration.md](./client-integration.md)。

生产基址：**`https://stats.pallasbot.top`**（示例：`GET https://stats.pallasbot.top/v1/stats`）。服务可部署在任意 **`*.pallasbot.top`** 子域，中心配置 `CORPUS_PUBLIC_API_BASE` 与反代即可，Bot 以 enroll 返回的 `api_base` 为准。

## 术语

公开统计与徽章在同一进程内共用同一截止秒的部署计数，心跳写入后立即失效。

| 术语 | 含义 |
| --- | --- |
| **部署（deployment）** | 一户自托管 Pallas 安装，用 `deployment_id`（UUID v4）唯一标识 |
| **在线部署** | `last_seen` 在 `online_ttl_sec` 内的部署 |
| **在线牛总数** | 所有在线部署上报的 `online_bots` 之和（不是 QQ 去重数） |

## `GET /health`

存活探针，无需鉴权。

**200**

```json
{ "status": "ok" }
```

## `POST /v1/heartbeat`

上报或刷新一次部署心跳。同一 `deployment_id` 多次调用为更新，不增加 `deployments_total`。

### 鉴权

| 中心配置 | 行为 |
| --- | --- |
| `HEARTBEAT_TOKEN` **非空** | 须带 `Authorization: Bearer <token>` |
| `HEARTBEAT_TOKEN` **留空** | 不校验 Bearer，启用 **限流**（见下） |

公开自托管（如 `stats.pallasbot.top`）采用留空 + 限流；私有部署可自设 token 关闭公开写入。

**公开写入限流**（仅 token 留空时）：

- 单 IP：默认每分钟最多 `HEARTBEAT_RATE_PER_IP_PER_MIN` 次（默认 60）
- 单 `deployment_id`：默认最短间隔 `HEARTBEAT_MIN_INTERVAL_SEC` 秒（默认 30）

超限返回 **429**。

### 请求体（JSON）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `deployment_id` | string | 是 | UUID v4，小写存储 |
| `ts` | int | 否 | 客户端 Unix 秒；缺省用服务端时间。与服务器差超过 `MAX_CLOCK_SKEW_SEC` 则 400 |
| `version` | string | 否 | Bot 版本号，最长 64 字符 |
| `online_bots` | int | 否 | 当前在线 QQ 数，默认 0，上限 10000 |
| `catalog_bots` | int | 否 | 名册 QQ 数，默认 0 |
| `sharded` | bool | 否 | 是否分片部署 |
| `shard_workers` | int | 否 | worker 数量，0–256 |
| `roster_public` | bool | 否 | 是否公开本部署名册至社区气泡墙；默认 false |
| `roster_show_qq` | bool | 否 | 是否在公开 API 露出 QQ / 资料卡；默认 true（Bot 默认发 false） |
| `roster_show_profile` | bool | 否 | 是否在公开 API 露出头像与昵称；默认 true |
| `roster` | array | 否 | opt-in 名册，最多 256 条；见下表 |
| `corpus_hot_snapshot` | object | 否 | 可选本机热词快照（供 `GET /v1/corpus/hot?mode=fleet`） |

携带 `corpus_hot_snapshot` 时响应增加 `snapshot_accepted`。按部署只接受最近 24 小时、最多超前 300 秒的 `as_of`（Unix 秒，省略取服务端时间）。同秒重放返回 true 并保留首次内容；更旧、越界、语料关闭时返回 false，心跳仍独立生效。空 `items` 清空榜单并保留时间。

`roster` 元素：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `qq` | int | Bot QQ 号（中心用于生成头像 / 资料卡；公开 bubble 是否返回取决于 `roster_show_qq`） |
| `nickname` | string | 展示昵称，最长 64 字符 |
| `online` | bool | 是否在线 |
| `message_weight` | int | 活跃度权重（如近 7 天消息量），0–10_000_000 |
| `show_qq` | bool | 条目级是否允许公开 QQ；默认 true |

`roster_public=false` 或未传 `roster` 时，清除该 deployment 已存名册。

示例：

```json
{
  "deployment_id": "550e8400-e29b-41d4-a716-446655440000",
  "ts": 1716300000,
  "version": "3.0.0",
  "online_bots": 2,
  "catalog_bots": 3,
  "sharded": true,
  "shard_workers": 2
}
```

### 响应

**200**

```json
{
  "ok": true,
  "server_ts": 1716300001
}
```

### 错误

| 状态码 | 说明 |
| --- | --- |
| 400 | 校验失败（如非法 UUID、`ts` 偏差过大） |
| 401 | 缺少或错误的 Bearer token |

## `GET /v1/bootstrap`

向 Bot 下发联邦池身份与**协调 Redis**（跨 deployment ingress 去重用）。Bot **直连 Redis**，不经本服务转发群消息。

### 启用

中心须配置 `BOOTSTRAP_ENABLED=true`、`INSTANCE_SECRET`（非空）、`FEDERATE_ID`；协调 Redis 填 `FEDERATE_COORD_REDIS_URL`（生产优先使用专用 Redis；不同 DB/前缀不等于权限隔离）。

### 鉴权

| 配置 | 行为 |
| --- | --- |
| `BOOTSTRAP_ENABLED=false` | **503** `bootstrap disabled` |
| `INSTANCE_SECRET` 非空 | 须 `Authorization: Bearer <secret>` |
| `INSTANCE_SECRET` 留空且已启用 bootstrap | **503**（须先配置密钥） |

### 请求头

| 头 | 必填 | 说明 |
| --- | --- | --- |
| `X-Deployment-Id` | 是 | UUID v4，与心跳 `deployment_id` 一致 |

### 响应 200

```json
{
  "schema_version": 1,
  "deployment_id": "550e8400-e29b-41d4-a716-446655440000",
  "tenant_id": null,
  "federate_id": "public-pool",
  "coord": {
    "redis_url": "redis://redis.example:6379/2",
    "redis_prefix": "pallas:fed:public-pool",
    "claim_ttl_sec": 86400
  },
  "expires_at": 1735689600
}
```

| 字段 | 说明 |
| --- | --- |
| `federate_id` | 联邦池 ID；同池 deployment 共享 ingress 去重 |
| `coord.redis_url` | Bot 协调 Redis 连接串（须各 deployment 可达） |
| `coord.redis_prefix` | Redis key 前缀，默认可由中心按 `federate_id` 生成 |
| `coord.claim_ttl_sec` | ingress claim TTL（秒） |
| `expires_at` | 建议在此时间前重新拉取 bootstrap |

未配置 `FEDERATE_COORD_REDIS_URL` 时 `coord` 可为 `null`（仅下发 `federate_id`）。bootstrap 和 onboarding 响应（包括错误）均带 `Cache-Control: no-store`，不得共享缓存。

### 错误

| 状态码 | 说明 |
| --- | --- |
| 400 | `X-Deployment-Id` 非法 |
| 401 | 缺少或错误的 Bearer |
| 503 | bootstrap 未启用或未配置密钥 |

## `GET /v1/federation/onboarding`

供 Bot 控制台「统计与语料」页展示的联邦入池说明（公开，无需鉴权）。HTTP 响应仍为 schema v1、phase 2；这与 Bot Redis 命令能力/ingress 协议 v2 不同，见 [联邦协议](federation.md)。

### 启用

默认在 `BOOTSTRAP_ENABLED=true` 且 `INSTANCE_SECRET` 非空时可用；可用 `FEDERATION_ONBOARDING_ENABLED=false` 关闭（**503**）。

| 环境变量 | 说明 |
| --- | --- |
| `FEDERATION_ONBOARDING_ENABLED` | 显式开/关；留空则随 bootstrap 配置推断 |
| `FEDERATION_ONBOARDING_PUBLISH_SECRET` | 当前默认 `true`（公开共享入池凭据）；私有池应显式设为 `false`，不返回凭据。公开池切换需要考虑旧端自动入池兼容。 |

### 响应 200

含 `title`、`summary`、`federate_id`、`coord`（协调 Redis **不含密码** 的展示 URL）、`pool_stats`（入池与 Redis 活跃部署计数，同 monitor `federation`）、`steps`（操作步骤）、`instance_secret`（入池密钥，与 bootstrap Bearer 相同）、`ingress_note` 等。

### 错误

| 状态码 | 说明 |
| --- | --- |
| 503 | 入池说明未启用 |

## `GET /v1/stats`

公开只读聚合指标，无需鉴权。

**200**

```json
{
  "deployments_total": 128,
  "deployments_online": 47,
  "bots_online_sum": 93,
  "deployments_online_sharded": 12,
  "shard_workers_online_sum": 84,
  "online_ttl_sec": 900,
  "as_of": "2026-05-22T12:00:00Z",
  "corpus": {
    "contexts_total": 120,
    "answers_total": 5400,
    "enrollments_total": 38,
    "contribute_enabled_total": 35
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `deployments_total` | 历史上报过的 `deployment_id` 去重数 |
| `deployments_online` | 在 TTL 内有心跳的部署数 |
| `bots_online_sum` | 上述在线部署的 `online_bots` 之和 |
| `deployments_online_sharded` | 在线部署中 `sharded=true` 的数量 |
| `shard_workers_online_sum` | 上述分片部署的 `shard_workers` 之和 |
| `online_ttl_sec` | 服务端当前在线判定窗口（秒） |
| `as_of` | 统计快照 UTC 时间（ISO-8601，`Z` 结尾） |
| `corpus` | 语料池公开计数（`CORPUS_ENABLED=false` 时为 `null`） |
| `federation` | 联邦入池计数（`BOOTSTRAP_ENABLED=false` 且无池配置时为 `null`） |
| `corpus.contexts_total` | 社区池 context 数 |
| `corpus.answers_total` | 社区池 answer 数 |
| `corpus.enrollments_total` | 已 enroll 的 deployment 数 |
| `corpus.contribute_enabled_total` | 允许 contribute 的 token 数 |

## `GET /v1/stats/corpus`

语料池专用监控指标（比 `/v1/stats` 的 `corpus` 嵌套字段更完整）。无需鉴权；`CORPUS_ENABLED=false` 时 **503**。

**200**

```json
{
  "online_ttl_sec": 900,
  "as_of": "2026-05-25T12:00:00Z",
  "corpus": {
    "contexts_total": 120,
    "answers_total": 5400,
    "answer_hits_sum": 12800,
    "enrollments_total": 38,
    "enrollments_online": 22,
    "enrollments_recent_24h": 3,
    "read_enabled_total": 38,
    "contribute_enabled_total": 35
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `enrollments_total` | 历史上 enroll 过的 deployment 数（与 token 表行数一致） |
| `enrollments_online` | 在 `online_ttl_sec` 内心跳的 deployment 中，已 enroll 的数量 |
| `enrollments_recent_24h` | 近 24 小时新 enroll 数 |
| `read_enabled_total` | 允许 read 的 token 数 |
| `answer_hits_sum` | 社区池 answer 行 `count` 字段合计（触发权重累计） |

## `GET /v1/monitor/overview`

控制台/WebUI 用的一页式监控快照：部署心跳 + 语料池 + 服务开关。无需鉴权。

**200**

```json
{
  "online_ttl_sec": 900,
  "as_of": "2026-05-25T12:00:00Z",
  "corpus_enabled": true,
  "deployments": {
    "deployments_total": 128,
    "deployments_online": 47,
    "bots_online_sum": 93,
    "catalog_bots_online_sum": 110,
    "deployments_online_sharded": 12,
    "shard_workers_online_sum": 84,
    "active_recent_24h": 52,
    "online_versions": [
      { "version": "3.1.0", "count": 18 },
      { "version": "3.0.2", "count": 9 }
    ]
  },
  "corpus": { "...": "同 /v1/stats/corpus 的 corpus 对象；corpus 关闭时为 null" },
  "federation": {
    "bootstrap_enabled": true,
    "federate_id": "pallas-public",
    "coord_redis_configured": true,
    "members_total": 12,
    "members_online": 5,
    "members_recent_24h": 2,
    "coord_active_deployments": 3,
    "coord_roster_deployments": 2
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `federation.members_total` | 累计入池：曾向中心 **成功领取** 联邦配置（`GET /v1/bootstrap`）的自托管套数 |
| `federation.members_online` | 在线入池：已入池且在 `online_ttl_sec` 内向中心 **上报过心跳**；与 Redis claim 无直接关系 |
| `federation.members_recent_24h` | 近 24 小时领取过 bootstrap 的 deployment 数 |
| `federation.coord_roster_deployments` | 当前协调 Redis TTL peer 名册中的部署数（不同于统计心跳在线）；扫描失败、超限或未配置时为 `null`。 |
| `federation.coord_active_deployments` | 去重活跃：协调 Redis 上仍有 ingress **claim** 的 deployment 数（须实际处理群消息）；中心未配 Redis 或扫描失败时为 `null`；受扫描上限与超时影响，为近似值而非实时在线部署数；中心侧按 Redis URL + 前缀 **缓存 60 秒** |
| `deployments.catalog_bots_online_sum` | 在线部署上报的 `catalog_bots` 之和 |
| `deployments.active_recent_24h` | 近 24 小时有心跳的 deployment 数 |
| `deployments.online_versions` | 在线部署版本 Top 5（不含 deployment_id）；展示为主版本号（`major.minor.patch`，不含 dirty / git 后缀）；先按在线套数降序，套数相同时较新版本优先 |

## `GET /v1/badges/deployments-online`、`GET /v1/badges/bots-online`

供 [shields.io Endpoint Badge](https://shields.io/badges/endpoint-badge) 拉取（比 `dynamic/json` 更稳定）。无需鉴权；`Cache-Control: public, max-age=300`。

**200**（示例：`deployments-online`）

```json
{
  "schemaVersion": 1,
  "label": "社区部署",
  "message": "47 套在线",
  "color": "fe7d37"
}
```

`bots-online` 的 `message` 为在线牛总和的十进制字符串。

## `GET /v1/roster/bubble`

社区主站气泡墙只读数据。无需鉴权；`Cache-Control: public, max-age=60`。

仅包含 **opt-in**（`roster_public=true`）且所属 deployment 在 `online_ttl_sec` 内心跳的牛。同一 QQ 跨部署合并：`online` 取或，`message_weight` 取最大；`deployment_ids` 保留该牛出现的全部部署 UUID（小写）。

公开字段受部署级 `roster_show_qq` / `roster_show_profile` 控制：关闭 QQ 时 `qq` 为 `null`、`profile_url` 为空；关闭头像昵称时用占位昵称且 `avatar_url` 为空。

**200**

```json
{
  "online_ttl_sec": 900,
  "as_of": "2026-06-14T12:00:00Z",
  "bots_total": 2,
  "bots_online": 1,
  "bots": [
    {
      "bot_key": "a1b2…",
      "qq": null,
      "nickname": "福牛一号",
      "avatar_url": "https://q1.qlogo.cn/g?b=qq&nk=123456789&s=160",
      "profile_url": "",
      "online": true,
      "message_weight": 1280,
      "deployment_ids": ["550e8400-e29b-41d4-a716-446655440000"]
    }
  ]
}
```

页面入口：`GET /`（社区主站 SPA）。详见 [community-hub.md](./community-hub.md)。

## 语料 API（`/v1/corpus`）

与 Pallas-Bot `RemoteCorpusRepository` 对接。

| 用途 | 方法 / 路径 |
| --- | --- |
| 领取 token | `POST /v1/corpus/enroll` |
| 本部署用量 | `GET /v1/corpus/usage` |
| 读取语料 | `GET /v1/corpus/context?keywords=...` |
| 贡献语料 | `POST /v1/corpus/contribute` |

### `POST /v1/corpus/enroll`

公开实例默认无需 Bearer；`CORPUS_ENROLL_REQUIRES_HEARTBEAT_TOKEN=true` 时须心跳 token。

**请求：** `{ "deployment_id": "<uuid-v4>" }`

**200：** `corpus_token`（`pc_` 前缀）、`api_base`、`policy`、`expires_at`。同一 deployment 再次 enroll 会轮换 token。

### `GET /v1/corpus/usage`

**Headers：** `Authorization: Bearer pc_...`  
**200：** 按 `deployment_id` 累计（enroll 轮换 token 不重置计数）

| 字段 | 说明 |
| --- | --- |
| `read_lookups` | 向共享池发起的读取次数（含未命中 404） |
| `read_hits` | 共享池返回语料的次数（HTTP 200） |
| `contribute_ok` | 成功写入共享池的次数 |
| `updated_at` | 最近一次计数变更的 Unix 秒 |

### `GET /v1/corpus/hot`

公开只读：聚合共享池最热触发词及代表回复。无需鉴权；`CORPUS_ENABLED=false` 时路由不可用。

> `mode=pool` / `mode=recent` 从离线快照读取，不查询线上语料库。可按 [定时任务说明](../README.md#可选自动刷新热词榜单) 启用独立增量刷新，`as_of` 表示本轮窗口的计算基准，并发写入可能到下一轮显示。未启用时可手工生成：仅在所有可能写入数据库的服务、任务和脚本都已停止后，对原 SQLite 文件运行 `uv run python scripts/build_corpus_hot_snapshot.py --db /offline/stats.db --as-of-unix <数据库状态对应的真实Unix时间> --output /deploy/data/corpus_hot_rankings.json`。输入以 SQLite `mode=ro` 直接读取，不自动创建数据库副本，也不修改数据库；输出 JSON 原子替换。`--as-of-unix` 必须对应数据库内容的实际时间（建议记录所有写进程停止且最后一次写入完成后的 Unix 秒），不是生成命令的运行时间，不要估算。并发写入时无法保证该时间与读取内容相符，且读取可能失败；若数据库处于 WAL 模式，保留并确保原位置的 `-wal` / `-shm` 等关联文件可读，不要单独移动或删除。将产物放到服务 `DB_PATH` 同目录，文件名固定为 `corpus_hot_rankings.json`。未配置任务时结果不会自动刷新或过期。文件缺失或校验失败时相关模式返回 `503`（`Retry-After: 300`、`Cache-Control: no-store`），`mode=fleet` 不受影响。手工全量刷新需在再次停止所有写进程后重新生成；生成失败不会覆盖现有文件。

**Query：**

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `mode` | `fleet` | `fleet`：近 24h 各站上报叠加（无代表回复）；`pool`：group 0 全量当前计数；`recent`：时间窗口内当前计数 |
| `period` | `day` | `mode=recent` 时生效：`day` / `week` / `month` |
| `limit` | `40` | 5–80 |

**200**

```json
{
  "mode": "pool",
  "period": "day",
  "window_sec": 0,
  "as_of": "2026-06-14T00:00:00Z",
  "items": [
    {
      "keywords": "你好",
      "score": 12,
      "answers": [
        { "answer_keywords": "早啊", "message": "早啊", "count": 8 }
      ]
    }
  ]
}
```

| 字段 | 说明 |
| --- | --- |
| `mode` | `pool` 或 `recent` |
| `window_sec` | `pool` 时为 `0`；`recent` 时为对应窗口秒数 |
| `score` | 统计范围内该触发词关联回复的 `count` 合计 |
| `answers` | 热度最高的若干代表回复（默认最多 3 条） |

`pool` 的 `score` 是每个触发词 group 0 回复 `count` 之和；`recent` 仅纳入 `answer.time >= as_of - period` 的回复记录。离线查询保留原有 SQL 排名和代表回复选择规则；每种排名最多保存 320 个候选、每个候选最多 3 条代表回复，快照上限为 4 MiB。API 响应的 `as_of` 对应操作员提供的数据库状态时间，而非请求时刻。

`mode=fleet` 时 `answers` 为空数组，仅展示各部署近 24h 上报的热词叠加分；代表回复请结合 `mode=pool` 查看。

### 心跳热词快照（可选）

`POST /v1/heartbeat` body 可附带：

```json
{
  "corpus_hot_snapshot": {
    "as_of": 1700000000,
    "items": [{ "keywords": "你好", "score": 12 }]
  }
}
```

仅存触发词与计数，不含 QQ、群号与消息正文。用于 `mode=fleet` 机群叠加榜。

### `GET /v1/corpus/context`

**Headers：** `Authorization: Bearer pc_...`  
**Query：** `keywords`（必填）  
**200 / 404**（每次请求会计入 `read_lookups`；200 时另计 `read_hits`）

### `POST /v1/corpus/contribute`

须 token 且 `contribute` 权限（默认 enroll 为 `true`，可关）。

`op=upsert_answer`：`keywords`、`answer_keywords`、`message`、`group_id`（社区语料用 `0`）等。  
`op=insert`：完整 `context` 对象。

## 社区投稿（`/v1/gallery`）

旧投稿功能已默认关闭，社区主站和控制台不再提供投稿入口。所有 `/v1/gallery/*` 读写及后台管理在关闭时返回 **503**；数据库与历史图片保留。下面仅为显式启用旧 API 的私有维护场景保留兼容文档。

### 鉴权（写操作）

| 中心配置 | 行为 |
| --- | --- |
| `HEARTBEAT_TOKEN` **留空** | `multipart` / Query 带 `deployment_id` 即可写 |
| `HEARTBEAT_TOKEN` **非空** | 须 `Authorization: Bearer`（心跳 token，且带 `deployment_id`）；或有效语料 Bearer（deployment 由 token 解析） |

列表公开只读，无需鉴权。可选 `deployment_id` 仅返回该部署投稿（控制台「我的」）。

### `GET /v1/gallery/posts`

| Query | 说明 |
| --- | --- |
| `limit` | 1–100，默认 48 |
| `cursor` | 上一页最后一条的 `created_unix`（字符串） |
| `deployment_id` | 可选，按部署筛选 |

**200** 含 `as_of`、`posts[]`、`next_cursor`。投稿字段：`id`、`text`、`source`（`manual` / `local_corpus`）、`keywords`、`nickname`、`avatar_url`、`qq`、`image_url`、`created_at`、`created_unix`。

### `GET /v1/gallery/images/{post_id}`

返回已发布投稿的图片文件；无图或不存在则 **404**。

### `POST /v1/gallery/posts`

`multipart/form-data`：

| 字段 | 说明 |
| --- | --- |
| `text` | 正文，最长 500 字符 |
| `nickname` | 展示昵称；空则默认「牛牛」 |
| `avatar_url` / `bot_qq` | 可选；有 `bot_qq` 且无头像时中心可填 QQ 头像 URL |
| `source` / `keywords` | 可选元数据 |
| `deployment_id` | 公开写入时必填（见鉴权） |
| `image` | 可选；`image/jpeg` / `png` / `webp` / `gif`，约 ≤3MB |

正文与图片至少其一。按部署限流：默认每小时 `GALLERY_PER_HOUR`（30）、每日 `GALLERY_PER_DAY`（10）；超限 **429**。

配置了 `BAIDU_CENSOR_API_KEY` + `BAIDU_CENSOR_SECRET_KEY` 时创建前走百度内容审核：

| 机审结果 | 行为 |
| --- | --- |
| 合规 | `status=published`，公开墙可见 |
| 不合规 | **422**，不入库 |
| 疑似 | `status=pending`，公开墙不可见，进 `/admin` 待审 |
| 调用失败 | 默认 `pending`（`GALLERY_CENSOR_ON_ERROR=reject` 则 422） |

成功响应含 `id`、`created_at`、`status`（`published` / `pending`）。图片审核可由 `GALLERY_CENSOR_IMAGE=false` 关闭。

### `DELETE /v1/gallery/posts/{post_id}`

软删除（`status=hidden`），仅本 `deployment_id` 可撤下。鉴权同创建。

### 中心运维管理（`/v1/gallery/admin`）

社区主站隐藏入口 `/admin` 使用。须配置非空 `GALLERY_ADMIN_SECRET`；未配置时 `GET /status` 返回 `enabled=false`，写接口 **503**。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/v1/gallery/admin/status` | `{ enabled, authenticated }`，无需登录 |
| `POST` | `/v1/gallery/admin/login` | JSON `{ "secret" }`；成功后设 HttpOnly Cookie（约 12h） |
| `POST` | `/v1/gallery/admin/logout` | 清除 Cookie |
| `GET` | `/v1/gallery/admin/posts` | 需会话；Query `status=published\|pending\|all`（默认 published）；另含 `deployment_id`、`has_image`、`status` |
| `GET` | `/v1/gallery/admin/images/{post_id}` | 需会话；查看已发布/待审图片 |
| `POST` | `/v1/gallery/admin/posts/{post_id}/approve` | 需会话；`pending` → `published` |
| `POST` | `/v1/gallery/admin/posts/{post_id}/reject` | 需会话；软隐藏 pending/published |
| `DELETE` | `/v1/gallery/admin/posts/{post_id}` | 需会话；软隐藏 pending/published |

## 环境变量

公开写入限流使用可信反代链解析客户端地址。 `STATS_TRUSTED_PROXY_CIDRS` 默认允许 loopback 与常规 Docker bridge；应按实际反代地址缩小范围，边缘代理应覆盖而非信任客户端提交的转发头。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | 监听地址 |
| `PORT` | `8099` | 监听端口 |
| `DB_PATH` | `data/stats.db` | SQLite 文件路径 |
| `HEARTBEAT_TOKEN` | 空 | 非空则强制 Bearer；留空为公开写入 + 限流 |
| `HEARTBEAT_RATE_PER_IP_PER_MIN` | `60` | 公开写入：单 IP 每分钟上限 |
| `HEARTBEAT_MIN_INTERVAL_SEC` | `30` | 公开写入：同一 deployment 最短间隔（秒） |
| `ONLINE_TTL_SEC` | `900` | 在线判定窗口（60–86400） |
| `MAX_CLOCK_SKEW_SEC` | `300` | 客户端 `ts` 允许偏差 |
| `CORPUS_ENABLED` | `true` | 是否挂载 `/v1/corpus/*` |
| `CORPUS_PUBLIC_API_BASE` | 空 | enroll 返回的 `api_base`；空则从请求推导 |
| `CORPUS_DEFAULT_CONTRIBUTE` | `true` | 新 enroll 默认是否允许 contribute |
| `CORPUS_ENROLL_REQUIRES_HEARTBEAT_TOKEN` | `false` | enroll 是否要求心跳 Bearer |
| `CORPUS_TOKEN_TTL_SEC` | `0` | token 有效期；0 表示不过期 |
| `GALLERY_ENABLED` | `false` | 旧投稿 API 总开关（含读写与后台管理）；默认停用，不删除历史数据 |
| `GALLERY_MEDIA_DIR` | `data/gallery` | 投稿图片目录 |
| `GALLERY_PER_HOUR` | `30` | 单部署每小时投稿上限 |
| `GALLERY_PER_DAY` | `10` | 单部署每日投稿上限 |
| `GALLERY_ADMIN_SECRET` | 空 | 且旧投稿 API 显式启用时，允许通过管理 API 操作；勿提交到仓库 |
| `BAIDU_CENSOR_API_KEY` | 空 | 百度内容审核 API Key；与 Secret 同时非空时启用机审 |
| `BAIDU_CENSOR_SECRET_KEY` | 空 | 百度内容审核 Secret Key |
| `GALLERY_CENSOR_IMAGE` | `true` | 是否对投稿图片调用图片审核 |
| `GALLERY_CENSOR_ON_ERROR` | `pending` | 机审调用失败：`pending` 进待审，`reject` 拒绝 |

## 隐私

普通统计心跳不附带群号或消息正文。当部署提交 `roster_public=true` 时，可附带名册（`roster`）供气泡墙展示。当前 Bot 默认公开昵称/头像，不公开 QQ 资料入口；中心为去重持久化上传的名册 QQ，展示开关不等于没有采集。公开 API 按 `roster_show_qq` / `roster_show_profile` 返回昵称、头像、可选 QQ 与 `profile_url`，不含群号与消息正文。语料 API 仅存匿名 `keywords` 与短句（`group_id=0`），不含 QQ/群号。旧投稿数据为曾主动提交的内容（正文与图片），目前默认关闭公开访问并保留历史数据，与心跳名册无关。
