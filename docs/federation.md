# 联邦协议与运维

本页以当前中心 HTTP API 和 Pallas-Bot 的统一运行时为准，区分**HTTP 控制面**与**Redis 协同协议**。这两个协议不是同一个版本号。

## 1. 组件职责

| 组件 | 职责 | 不负责 |
| --- | --- | --- |
| 社区中心 | 心跳、入池配置、公开聚合监控 | 群消息转发、决定每条命令的归属、执行唱歌/绘图 |
| 协调 Redis | TTL 名册、在场群、原子 claim、审计计数 | 执行业务任务 |
| 各 Bot 部署 | 自己的账号、权限与能力，基于协同信息选择归属、去重、执行 | 把聊天内容送到社区中心 |
| AI Runtime / 媒体网关 | 本地或远端具体服务 | 联邦池身份与抢占 |

用户侧见 [多机协同](https://pallasbot.github.io/Pallas-Bot-Docs/common/community_stats)，开发者侧见 [Bot 联邦架构](https://github.com/PallasBot/Pallas-Bot/blob/dev/docs/developer/architecture/multi-bot-collaboration.md)。

## 2. HTTP 控制面

| 接口 | 当前契约 |
| --- | --- |
| `GET /v1/federation/onboarding` | `schema_version=1`, `phase=2`；公开入池说明。允许按配置公开共享入池凭据。 |
| `GET /v1/bootstrap` | `schema_version=1`；Bearer 和 `X-Deployment-Id`，返回池 ID、协调 Redis 连接、前缀、claim TTL 和到期时间。 |
| `POST /v1/heartbeat` | 社区统计心跳；并非 Redis 名册的实时心跳。 |
| `GET /v1/monitor/overview` | 展示当前池的历史入池、社区心跳在线、仍有 claim 的部署估计和当前 TTL peer 名册数。 |

HTTP 响应和错误码见 [API.md](API.md)。自动入池依赖 Bot 配置和服务端公开凭据策略；不应将公开入池口令描述为只允许可信成员访问。私有实例关闭公开口令后，需要手工配置入池密钥。

中心的主备 HTTP 地址不代表协调 Redis 具有主备。Bot 使用 bootstrap 返回的专用地址直接连接；地址或前缀变更应协调池中各部署重新领取配置。旧版 Bot 主要在启动或控制面配置触发时刷新 bootstrap；新版增加安全的同路由后台续期，但不会自动更换池、Redis 地址、前缀或共享密钥。

## 3. 协调 Redis

当前 Bot 以 `pallas:fed:<pool>` 为默认命名空间，也可以用 bootstrap 下发自定义前缀。

| 数据 | 由谁写入 | 用途 |
| --- | --- | --- |
| `<prefix>:peer_bots:<deployment_id>` | Bot 心跳 | 协同部署、在线账号、能力/权限、在场信息 |
| `<prefix>:present_groups:<deployment_id>` | Bot 入站 | 近期群在场 |
| `<prefix>:ingress:…` | Bot 原子抢占 | 同一条消息只由一个部署处理（允许诊断等明确例外） |

协调 Redis 名册和键可能含 Bot QQ、在场群 ID、部署身份及去重摘要，须视作协作数据而非匿名公开统计。当前 Bot 的命令能力协议与 ingress 协议各自为 v2，和中心 HTTP v1 无关。名册通过可选字段扩展，新版 Bot 可以在心跳中附带媒体命令网关健康状态。中心只读取监控所需的聚合信息，不解释每个业务能力，也不直接分配命令。混合新旧 Bot 时不可假定所有端都理解新增字段；更新后应共同验证互认、归属和去重。

## 4. 监控指标释义

- `members_total`：领取过 bootstrap 的部署数，历史累计，并非当前池内在线人数。
- `members_online`：历史入池且最近有社区统计心跳的部署数，不是协调 Redis 连通性证明。
- `members_recent_24h`：近 24 小时领取过 bootstrap 的部署数。
- `coord_active_deployments`：按现存 ingress claim 所有者计数的近似指标，受 claim TTL 和 60 秒缓存影响。不是实时成员名册；扫描失败、超限或不完整时返回空值。
- `coord_roster_deployments`：当前 Redis TTL peer 名册中仍有效的部署数，区分于社区心跳在线。无法确认时返回空值；并发请求复用缓存，不重复扫描。

因此“统计在线”“Redis 在线”和“实际能处理某个命令”是不同概念。不要用一个在线数字推断所有媒体服务可用。

## 5. 自建池与安全边界

中心 `config/stats.toml`：

```toml
[env]
BOOTSTRAP_ENABLED = "true"
INSTANCE_SECRET = "<自行生成的独立入池凭据>"
FEDERATE_ID = "my-private-pool"
FEDERATE_COORD_REDIS_URL = "rediss://<username>:<password>@redis.example.com:6380/0"
FEDERATION_ONBOARDING_PUBLISH_SECRET = "false"
```

- 优先用独立 Redis 实例，通过私网/VPN 或 TLS 暴露给经过授权的部署。连接配置必须与 Redis 实际认证/TLS 设置匹配，示例不等于已启用 TLS。
- Redis DB 编号和 key 前缀是命名隔离，不是权限隔离；持有共用 Redis 密码的成员仍有较广泛的数据面权限。不要共用包含业务数据库或语料缓存的高权限账号。
- 限制调度 Redis 的网络访问及 ACL 权限；检查 Bot 当前所需 Redis 命令集合后再收紧，避免误伤正常抢占。不要在日志、浏览器缓存、命令行历史或仓库中保存连接凭据。
- 对已有公共池，先评估旧成员自动入池，制定迁移与撤销方案，再更换共享密码、关闭公开口令或收紧 ACL。
- 在可信反代边缘覆盖客户端转发头，限制公开入口速率；bootstrap 和 onboarding 响应已设置 no-store，反代仍不得覆盖缓存规则。
- 健康检查使用中心 `/health` 和部署自身的 `#pallas` / 牛牛连通；Redis 连通性由各 Bot 独立确认。中心 HTTP 可达不代表消息协同可用。

现有 TCP 子域部署说明见 [coord Redis](../deploy/coord-redis.pallas.top.md)。默认配置示例兼容已有公开池，仅适合受信环境；并非多租户安全方案。

## 6. 升级验收

1. 备份中心数据、配置与协调 Redis 的现有策略；确认旧版本兼容。
2. 独立验证 HTTP 健康、bootstrap 鉴权、入池说明、监控响应。
3. 在隔离测试池启动两套部署，确认名册和权限一致、同群普通命令只处理一次、诊断命令分别响应。
4. 验证媒体服务离线和恢复时的归属；未确认提交状态的任务不可盲目重试。
5. 验证 Redis 不可达、中心 HTTP 不可达、凭据变化和新旧版本混合的行为。
6. 确认后再升级生产；保留旧镜像版本和可恢复配置，避免同时更换协议和凭据。
