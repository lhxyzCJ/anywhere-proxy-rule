# Anywhere 分流规则

为 [Anywhere](https://github.com/NodePassProject/Anywhere) 自动构建的 `.arrs` 分流规则。默认国外走代理；国内及常用直连服务走 DIRECT；gfw / proxy / Telegram / Steam 商店社区走 PROXY；iCloud 私人中继走 REJECT。

## 订阅（3 个）

| 文件 | 动作 | 内容 |
| --- | --- | --- |
| [`All-Direct.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/All-Direct.arrs) | DIRECT | 国内域名/IP、Apple、微软中国区、Steam 中国区与下载、游戏下载、OneDrive 同步、自定义域名、局域网 |
| [`Proxy.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Proxy.arrs) | 手动设 PROXY | gfw、proxy、Telegram、Steam 商店/社区/登录/CM |
| [`Reject.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Reject.arrs) | REJECT | iCloud 私人中继 |

> 这 3 个都是 **Routing** 里的 `.arrs` 规则订阅，不是 Modules 模块。Release 同时保留拆分规则文件，日常只添加上面 3 个。
>
> `All-Direct.arrs` 约 13.6 万条，需要较新的 Anywhere（单集上限 20 万条）。

## 使用方法

1. 路由模式选 **Rule**，默认路由选代理。
2. 在 **Routing** 添加 `All-Direct.arrs`，动作设为 **DIRECT**。
3. 在 **Routing** 添加 `Proxy.arrs`，动作设为 **PROXY**。
4. 在 **Routing** 添加 `Reject.arrs`，动作设为 **REJECT**。
5. 内置服务保持 **Default**。

> `Proxy.arrs` 的文件头只能是 Default；首次导入后把它的动作手动选为 **PROXY**，订阅刷新不会覆盖本地动作。`All-Direct.arrs` 和 `Reject.arrs` 会分别自动设为 DIRECT / REJECT。

## 两个开关

- **国家分流 (Country Bypass)**：建议保留并选 **中国 (CN)**，作为国内流量的额外兜底。它在最底层，不会覆盖上面三个规则集；若希望完全由规则文件决定，也可以关闭。
- **阻止 DNS 泄漏 (Prevent DNS Leak)**：建议开启。未命中域名的连接不再先做本地 DNS 解析去匹配 IP 段，减少 DNS 泄漏；代价是未收录的国内长尾域名会走默认代理，需要时加入 `Custom-Direct`。

## 规则内容

- **DIRECT**：国内域名与 IP、Apple/iCloud、微软中国区、Steam 中国区与下载 CDN、国内游戏平台、游戏下载 CDN、OneDrive 同步、自定义域名、局域网。
- **PROXY**：gfw、proxy、Telegram、Steam 商店/社区/登录/CM。
- **REJECT**：`mask.icloud.com`、`mask-h2.icloud.com`。
