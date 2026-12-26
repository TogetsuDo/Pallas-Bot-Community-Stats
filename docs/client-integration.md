# Bot 客户端集成约定

Pallas-Bot 实现：

- 插件壳：`packages/pb_stats/`
- 业务：`pallas/product/community_stats/`
- 用户说明：[docs/common/community_stats.md](https://github.com/PallasBot/Pallas-Bot/blob/main/docs/common/community_stats.md)

## 启用方式

`/v1/corpus/hot` 的 `pool`、`recent` 继续按响应中的 `as_of` 展示榜单。中心可用独立任务自动刷新；任务失败时仍返回最近一次有效榜单，缺失或损坏时遵守 `Retry-After`。客户端无需改变请求。

携带热词快照时，传实际采样秒数 `as_of`。网络失败可原样重试；HTTP 200 且 `snapshot_accepted=false` 时下轮重新采样。旧中心未返回该字段时兼容按心跳成功处理。

- Bot 当前配置键 `PALLAS_COMMUNITY_STATS_ENABLED` 默认开启；也可在 WebUI 在线统计插件页调整。
- WebUI：**插件 → 在线统计（pb_stats）**；数据汇总在 **数据 → 统计与语料**。
- `endpoint` 默认 `https://stats.pallasbot.top/v1/heartbeat`。
- **`token` 默认留空**；仅当中心配置了 `HEARTBEAT_TOKEN` 时才需填写。

## `deployment_id`

- 首次上报前生成 UUID v4，持久化到 `data/pallas_config/community_stats.json`。

## 上报时机

| 事件 | 行为 |
| --- | --- |
| 统一运行时启动 | 约 60s 后首包 + 周期任务（默认 300s） |
| 配置热重载 | 重启周期任务 |

## 名册字段（摘要）

| 字段 | 说明 |
| --- | --- |
| `roster_public` | 是否附带名册；关闭则中心清除该部署名册 |
| `roster_show_qq` | 是否在公开 bubble API 露出 QQ / 资料卡 |
| `roster_show_profile` | 是否露出头像与昵称 |
| `roster[]` | 名册条目（最多 256）；Bot 侧还可按实例开关排除单只牛 |

当前 Bot 默认公开昵称、头像，不公开 QQ 资料入口；名册携带 Bot QQ 用于中心去重，隐藏 QQ 是公开接口的展示设置。完整契约见 [API.md](./API.md)。

## 联邦控制面

控制面、在线统计和共享语料各自配置。使用官方公开池时，Bot 可从公开 onboarding 获取共享入池配置，再用 bootstrap 领取 Redis 连接；私有池关闭公开入池口令后须手工配置。群归属、名册、能力及 claim 均由 Bot 与协调 Redis 实现。详见 [联邦协议与运维](federation.md)。

## 社区投稿（已停用）

新版社区站与控制台不再提供投稿入口。中心默认 `GALLERY_ENABLED=false`，已停用时原有 `/v1/gallery/*` API 明确返回 503，不展示或删除历史数据。旧 Bot 控制台代理可能仍存在，升级控制台后不再展示入口。私有中心可显式启用旧接口进行归档管理，不恢复公开主站入口。

## 失败策略

- 网络 / 401 / 429 / 400：记 `warning`，不阻断 Bot。
