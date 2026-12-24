# 联邦协调 Redis 部署

Bot 跨部署协同使用 Redis 数据面，与社区中心 HTTPS 接口分开。优先采用专用 Redis 和可信私网/VPN；不能使用私网时，应部署 TLS、限制网络访问，并使用范围受控的凭据。完整协议和验收步骤见 [联邦协议与运维](../docs/federation.md)。

## 现有 coord 子域部署

下面说明兼容已有公网 TCP 入口的部署结构，不代表推荐对所有互联网访问者开放普通 Redis。

| 项目 | 示例 |
| --- | --- |
| DNS | `coord.pallasbot.top` → 协调服务地址 |
| 私网/可信入口 | 由维护者配置；现有 TCP 入口端口为 `6380` |
| 容器端口 | `6379` |
| 本机维护 | 可单独绑定 `127.0.0.1:6382` |

DNS、网络策略和联邦 bootstrap 返回的 URL 应一致。获取 DNS 可使用 `dig +short coord.pallasbot.top A`。

当前仓库的 [Compose 示例](docker-compose.coord-redis.example.yml) 是旧的密码认证明文 TCP 模式，部署前必须替换凭据并自行配置可信网络限制；不能直接把该文件当成 TLS/多租户安全方案。生产建议采用专用实例，勿与其他业务数据库共用高权限 Redis 凭据。

## 中心配置

在 `config/stats.toml` 的 `[env]` 中填写真实可达的连接方式：

```toml
FEDERATE_COORD_REDIS_URL = "rediss://<username>:<url-encoded-password>@coord.example.com:6380/0"
```

这里假设服务端已经配置 TLS 和对应账号；已有非 TLS 私网部署可使用实际的 `redis://` 地址。密码和完整 URL 不进入 Git 或共享日志。

`GET /v1/bootstrap` 在鉴权通过后向 Bot 下发连接串。更换池、地址、凭据或 key 前缀时，安排所有成员重新拉取并验证，不要求现有连接自动轮换。私有池应关闭公开入池凭据并单独分发。

## 与其他 Redis 的关系

- Bot 本地 Redis（业务、缓存或 AI 任务）与联邦协调 Redis 是不同职责，不再存在旧版分片运行模式。
- 中心限流 Redis 只供中心 HTTP 限流；协调 Redis 供跨部署名册与 claim 使用。
- 不同 Redis DB 编号以及 `pallas:fed:<pool>` 前缀仅是命名空间，不是安全隔离。
- 中心通过聚合监控读取现存 ingress claim；HTTP 健康检查并不能证明各部署协调连接正常。

正式升级前按 [联邦验收清单](../docs/federation.md#6-升级验收) 在隔离测试池验证，确认权限、去重和故障恢复，再变更生产环境。
