# Anywhere 分流规则

为 [Anywhere](https://github.com/NodePassProject/Anywhere) 自动构建的分流规则。默认国外走代理；国内及常用直连服务走 DIRECT；gfw / proxy / Telegram / Steam 商店社区走 PROXY；iCloud 私人中继走 REJECT。

## 订阅（2 个）

| 文件 | 动作 | 内容 |
| --- | --- | --- |
| [`All-Direct.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/All-Direct.arrs) | DIRECT | 国内域名/IP、Apple、微软中国区、Steam 中国区与下载、游戏下载、OneDrive 同步、自定义域名、局域网 |
| [`Policy.amod`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Policy.amod) | 模块 | `Proxy` 设为 PROXY；`Reject` 设为 REJECT |

## 使用方法

1. 路由模式选 **Rule**，默认路由选代理。
2. 添加 `All-Direct.arrs`，动作设为 **DIRECT**。
3. 添加 `Policy.amod`，把模块内的 `Proxy` 设为 **PROXY**，`Reject` 保持 **REJECT**；将模块放在 `All-Direct` 上方。
4. Country Bypass 可选 **中国 (CN)**；`Proxy` 在 User 层，会压过它。
5. 内置服务保持 **Default**。

> `Proxy` 的 PROXY 动作首次导入时手动选一次，订阅刷新不会覆盖。

## 规则内容

- **DIRECT**：国内域名与 IP、Apple/iCloud、微软中国区、Steam 中国区与下载 CDN、国内游戏平台、游戏下载 CDN、OneDrive 同步、自定义域名、局域网。
- **PROXY**：gfw、proxy、Telegram、Steam 商店/社区/登录/CM。
- **REJECT**：`mask.icloud.com`、`mask-h2.icloud.com`。
