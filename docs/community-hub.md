# 社区中心主站

公网入口：[stats.pallasbot.top](https://stats.pallasbot.top/)（社区站与 `/v1/*` API 同域）。

社区主站定位为 Pallas 公开生态状态中心，沿用控制台的品牌头像、中性表面、清晰图标、统一圆角和间距。它不是控制台本身，不要求登录，也不展示未授权的 Bot 私有数据。

## 内容

- **全网概览**：在线部署、在线牛牛、版本分布、共享语料规模和联邦状态。
- **牛牛名册**：公开的牛牛头像、昵称及在线状态，可选公开 QQ 资料入口。
- **共享语料**：公开聚合指标与热词，只显示社区语料接口提供的匿名内容。
- **生态导航**：连接官方文档、项目和安装入口。
- **历史投稿**：金句入口已移除，旧页面跳回首页，API 默认关闭；保留历史数据和媒体文件。

## 前端开发

Vite / React 前端位于 `web/`，构建产物为 `web/dist/`。运行 `./scripts/build_hub.sh` 可复制静态资源至 Python 服务的 `hub_static/`。生产 Dockerfile 已包含前端构建。

```bash
cd web
npm ci
npm run build
```

## 数据契约

| 接口 | 用途 |
| --- | --- |
| `GET /v1/monitor/overview` | 全网概览、联邦和语料统计 |
| `GET /v1/roster/bubble` | 当前有效的公开名册 |
| `GET /v1/corpus/hot` | 公开语料热词 |

联邦历史入池数、社区统计心跳在线数、Redis TTL 名册数含义不同；新旧版本字段不齐或读取失败应展示未确认，不等同于数字零。完整响应见 [API](API.md)，联邦指标含义见 [联邦协议](federation.md)。

## 名册及隐私

Bot 的心跳可以选择附带名册，包含 Bot QQ、昵称、在线状态及消息权重。中心以 QQ 派生的 `bot_key` 跨部署合并同一账号；展示时按部署/账号公开设置处理昵称、头像与 QQ 资料入口。名册关闭时移除该部署的名册数据。

公开气泡仅展示近期有社区统计心跳的部署名册。D3 负责布局，权重用于调整视觉尺寸，在线状态与 QQ 资料入口按实际返回字段展示。不会将群号或用户聊天正文作为名册字段发送。

## 运维

- 独立域名 HTTPS 反代到中心服务本地端口，`location /` 覆盖页面和 API。
- 旧 `/submit`、`/gallery` 和 `/admin` 页面跳回首页；默认所有旧投稿 API 返回 503。
- 定期备份整个数据目录，保护名册数据和历史投稿文件。隐藏 QQ 展示不等于中心从未收到该号码。
- 对旧版 Docker Compose 或显式启用投稿的配置，应检查已设置 `GALLERY_ENABLED=false`，再重建容器；不能仅凭前端入口消失判断后台 API 已关闭。

相关：[Bot 集成](client-integration.md) · [在线统计用户文档](https://pallasbot.github.io/Pallas-Bot-Docs/common/community_stats)
