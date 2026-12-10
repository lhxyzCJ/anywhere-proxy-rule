# Anywhere 分流规则

为 [Anywhere](https://github.com/NodePassProject/Anywhere) 自动构建的 `.arrs` 分流规则。默认国外走代理；国内及常用直连服务走 DIRECT；gfw / proxy / Telegram / Steam 商店社区走 PROXY；iCloud 私人中继走 REJECT。

## 订阅（3 个）

| 文件 | 动作 | 内容 |
| --- | --- | --- |
| [`All-Direct.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/All-Direct.arrs) | DIRECT | 国内域名/IP、Apple、微软中国区、Steam 中国区与下载、游戏下载、OneDrive 同步、自定义域名、局域网 |
| [`Proxy.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Proxy.arrs) | 手动选具体代理节点/链 | gfw、proxy、Telegram、Steam 商店/社区/登录/CM |
| [`Reject.arrs`](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Reject.arrs) | REJECT | iCloud 私人中继 |

> 这 3 个都是 **Routing** 里的 `.arrs` 规则订阅，不是 Modules 模块。Release 同时保留拆分规则文件，日常只添加上面 3 个。
>
> `All-Direct.arrs` 约 13.6 万条，需要 Anywhere 2.6 及以上（源码 `maxRuleCount = 200000`）。旧版见下方“旧版兼容”。

## 使用方法

1. 路由模式选 **Rule**，默认路由选你要用的代理节点/链，不要选 Direct 配置。
2. 在 **Routing** 添加 `All-Direct.arrs`，动作设为 **DIRECT**。
3. 在 **Routing** 添加 `Proxy.arrs`，动作设为**你的具体代理节点/链**。
4. 在 **Routing** 添加 `Reject.arrs`，动作设为 **REJECT**。
5. 内置服务保持 **Default**。

> **`PROXY` 不是固定代理，它表示“跟随默认路由”。** 如果默认路由是 Direct，或者默认配置是一个 Direct 配置，`Proxy.arrs` 选 `PROXY` 会让所有代理规则走直连，表现就是“代理不通”。只有确认默认路由就是目标代理时，选 `PROXY` 才等价。`Proxy.arrs` 的文件头只能是 Default，首次导入后请手动选一次；订阅刷新不会覆盖本地动作。
>
> `All-Direct.arrs` 和 `Reject.arrs` 会通过文件头分别自动设为 DIRECT / REJECT。

## 代理不通时先查这 3 处

1. **Routing 列表**：`All-Direct` 必须是 **DIRECT**；`Proxy` 必须指向**具体代理节点/链**（或确认默认路由就是该代理）；`Reject` 是 **REJECT**。如果 `Proxy` 显示 **Default**，它落在 Neutral 层，会被 User 层的 DIRECT 规则压住。
2. **路由模式**：必须是 **Rule**。**Direct** 模式不会加载规则；**Global** 模式全部走默认路由。
3. **请求日志**：访问 `www.google.com` 应显示你的代理节点；`www.baidu.com` 应显示 All-Direct/DIRECT；`mask.icloud.com` 应是 REJECT。若 `www.google.com` 显示 Direct，优先检查第 1、2 项。

> 如果 **Global 模式能用、Rule 模式不能用**，问题在规则/动作分配；如果 **Global 也不能用**，问题在代理配置、DNS 或网络，不在这些 `.arrs`。

## 旧版兼容（Anywhere ≤ 2.5 / 单集 10 万条）

Anywhere 2.3 的源码里 `maxRuleCount = 100000`，`All-Direct.arrs` 会被整包拒绝。此时改用下面两个文件替代 `All-Direct`：

- `All-Direct-1.arrs` → **DIRECT**
- `All-Direct-2.arrs` → **DIRECT**

连同 `Proxy.arrs`、`Reject.arrs` 共 **4 个订阅**。2.6 起源码上限是 20 万条，继续用 3 个即可。

> `All-Direct` 和 `Proxy` 的 JSON 体积分别约 4.6 MB、0.9 MB，超过 Anywhere 的 iCloud 单条 900 KB 同步上限，开启 iCloud 同步时可能只留在导入设备。多设备使用时，在每台设备单独添加一次订阅即可。

## 两个开关

- **国家分流 (Country Bypass)**：建议保留并选 **中国 (CN)**，作为国内流量的额外兜底。它在最底层，不会覆盖上面三个规则集；若希望完全由规则文件决定，也可以关闭。
- **阻止 DNS 泄漏 (Prevent DNS Leak)**：建议开启。未命中域名的连接不再先做本地 DNS 解析去匹配 IP 段，减少 DNS 泄漏；代价是未收录的国内长尾域名会走默认代理，需要时加入 `Custom-Direct`。

## 规则内容

- **DIRECT**：国内域名与 IP、Apple/iCloud、微软中国区、Steam 中国区与下载 CDN、国内游戏平台、游戏下载 CDN、OneDrive 同步、自定义域名、局域网。
- **PROXY**：gfw、proxy、Telegram、Steam 商店/社区/登录/CM。
- **REJECT**：`mask.icloud.com`、`mask-h2.icloud.com`。
