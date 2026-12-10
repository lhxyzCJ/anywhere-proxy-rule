# Anywhere 分流规则

为 [NodePassProject/Anywhere](https://github.com/NodePassProject/Anywhere)（iOS / iPadOS / macOS / tvOS）自动构建的多源 `.arrs` 分流规则。

核心策略参考一份 Stash 配置：

> **默认国外走代理；gfw / proxy / Telegram / Steam 商店社区登录走代理；国内、Apple、微软中国区、Steam 中国区与下载 CDN、国内游戏平台、游戏下载 CDN、OneDrive 同步、自定义直连域名和局域网走 DIRECT；iCloud 私人中继 REJECT。**

数据源包括 Loyalsoldier、blackmatrix7、Karing、MetaCubeX、XTLS Xray 官方 geo 数据和 ACL4SSR。GitHub Actions 每天北京时间 **03:00** 自动拉取、转换并发布新的 Release。

## 订阅地址

下面的地址始终指向最新 Release，每天自动更新：

| 规则集 | 条数 | 动作 | 用途 | 订阅 |
| --- | ---: | --- | --- | --- |
| `All-Direct.arrs` | 约 135,600 | DIRECT | **合并全部 DIRECT 规则（单地址）** | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/All-Direct.arrs) |
| `CN-Domains-1.arrs` | 约 57,400 | DIRECT | 国内域名直连（前半） | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/CN-Domains-1.arrs) |
| `CN-Domains-2.arrs` | 约 57,400 | DIRECT | 国内域名直连（后半） | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/CN-Domains-2.arrs) |
| `CN-IP.arrs` | 约 18,200 | DIRECT | 国内 IPv4 / IPv6 CIDR | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/CN-IP.arrs) |
| `Apple.arrs` | 约 1,840 | DIRECT | Apple / iCloud / App Store CDN + Apple IP 段 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Apple.arrs) |
| `Microsoft-CN.arrs` | 约 190 | DIRECT | 微软中国区 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Microsoft-CN.arrs) |
| `Steam-CN.arrs` | 约 17 | DIRECT | Steam 中国区平台 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Steam-CN.arrs) |
| `Steam-Direct.arrs` | 14 | DIRECT | Steam 游戏下载 CDN | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Steam-Direct.arrs) |
| `Games-CN.arrs` | 约 32 | DIRECT | 国内游戏平台（LOL 国服、任天堂中国、Xbox 中国等） | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Games-CN.arrs) |
| `Game-Downloads.arrs` | 约 480 | DIRECT | 各游戏平台下载 CDN | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Game-Downloads.arrs) |
| `OneDrive-Sync.arrs` | 3 | DIRECT | OneDrive 客户端同步 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/OneDrive-Sync.arrs) |
| `Custom-Direct.arrs` | 6 | DIRECT | 参考配置中的显式直连域名 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Custom-Direct.arrs) |
| `LAN.arrs` | 约 170 | DIRECT | 局域网 CIDR、路由器本地域名 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/LAN.arrs) |
| `GFW-Proxy.arrs` | 约 26,100 | **PROXY** | gfw / proxy / Telegram / Steam 商店社区登录等强制代理域名 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/GFW-Proxy.arrs) |
| `Telegram-IP.arrs` | 12 | **PROXY** | Telegram IP 段 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/Telegram-IP.arrs) |
| `iCloud-Relay-Reject.arrs` | 2 | **REJECT** | iCloud 私人中继 | [订阅](https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/iCloud-Relay-Reject.arrs) |

> **推荐组合：`All-Direct.arrs`（DIRECT）+ `GFW-Proxy.arrs`（PROXY）+ `Telegram-IP.arrs`（PROXY）+ `iCloud-Relay-Reject.arrs`（REJECT）。**
>
> 当前 Anywhere 代码允许每套 200,000 条规则；旧版本如果仍然限制 100,000 条，会拒绝 `All-Direct.arrs`，此时请更新 App，或改用拆分订阅。
>
> **拆分方案：`CN-Domains-1.arrs` 和 `CN-Domains-2.arrs` 必须同时添加**，其余 DIRECT 集合按需添加。
>
> `GFW-Proxy.arrs` / `Telegram-IP.arrs` 的文件头是 `routing = 0`（Default）。Anywhere 的 `.arrs` 头只支持 Default / DIRECT / REJECT，无法预置 PROXY；导入后请手动把这两个集合指派为 **PROXY**，并放在所有直连集合上方。
>
> `iCloud-Relay-Reject.arrs` 的文件头是 `routing = 2`，首次导入会自动设为 **REJECT**；建议放在最上方。
>
> `Steam-Direct.arrs` 只包含下载 CDN；`Steam-CN.arrs` 只包含 Steam 中国区平台。Steam 商店、社区、登录、聊天、CM 和 `steamserver.net` 仍走默认代理。

条数会随上游变化，以每次 Release 的 `manifest.json` 为准。

## 分流结构

| 集合 | 内容 |
| --- | --- |
| `CN-Domains` | Loyalsoldier `direct`、Karing geosite `cn`、blackmatrix7 `ChinaMax_Domain`、Xray geosite `CN`/`GEOLOCATION-CN`/`TLD-CN`、ACL4SSR `ChinaDomain` 的并集；已剔除 gfw / Telegram / proxy 域名（显式直连例外保留） |
| `CN-IP` | Loyalsoldier `cncidr`、Karing geoip `cn`、blackmatrix7 `ChinaMax_IP`、Xray geoip `CN`、ACL4SSR `ChinaIp` 的并集；已剔除包含在 Telegram IP 段内的 CIDR |
| `Apple` | Loyalsoldier `apple` + `icloud`、blackmatrix7 `Apple_Domain` + `Apple`、Karing geosite `apple`、Xray geosite `APPLE`、ACL4SSR `Apple`，以及 Apple 自有 IP 段；`appsto.re`、`crashlytics.com` 等 gfw 重叠域名按 gfw 优先走代理 |
| `Microsoft-CN` | Karing / MetaCubeX / Xray 的 `microsoft@cn`；不含微软全球账号与 OneDrive 网页端 |
| `Steam-CN` | Karing / MetaCubeX 的 `steam@cn`；`steamserver.net`、`steamusercontent.com` 等商店 / 社区 / CM 域已被排除 |
| `Steam-Direct` | `steamcontent.com`、`cm.steampowered.com`、`steampipe.akamaized.net` 等下载 CDN；`steamserver.net`、`steamcdn-a.akamaihd.net` 不在其中 |
| `Games-CN` | MetaCubeX `category-games@cn`、Karing `category-games@cn` / `nintendo@cn`、Xray `NINTENDO`/`STEAM`/`EPICGAMES` 的 `@cn` 条目 |
| `Game-Downloads` | MetaCubeX / Karing `category-game-platforms-download` |
| `OneDrive-Sync` | `storage.live.com`、`files.1drv.com`、`1drv.ms`；`onedrive.live.com` 与 `api.onedrive.com` 由 gfw 列表走代理 |
| `Custom-Direct` | `tingyun.com`、`aliapp.org`、`hentre.top`、`hentre.com`、`cmpjjj.com`、`ntp.org.cn` |
| `LAN` | Loyalsoldier `lancidr` + `private`、Karing geoip `private`、Xray geoip `PRIVATE` |
| `GFW-Proxy` | Loyalsoldier `gfw` + `proxy`、MetaCubeX `telegram`、Steam 商店 / 社区 / 登录域名；显式直连类别（Apple、微软、Steam 直连、游戏、OneDrive、自定义、LAN）和中继拦截域已排除 |
| `Telegram-IP` | Loyalsoldier `telegramcidr` |
| `iCloud-Relay-Reject` | 仅 `mask.icloud.com`、`mask-h2.icloud.com`；`mask-api.icloud.com` 仍用于 Apple Intelligence，不拦截 |

### gfw / proxy 优先级怎么实现

Anywhere 在同一个 **User** 层内按“更具体的后缀优先”匹配；相同后缀时，Routing 列表里位置更高的规则集获胜。因此，“gfw / proxy 优先”不能只靠把 PROXY 集合放在上面，必须把 gfw / Telegram 域名从直连集合里剔除，并让 PROXY 集合避开显式直连类别。

参考配置的顺序是：

```text
自定义直连 → iCloud 中继 REJECT → gfw / Telegram → Apple → 微软中国区
→ Steam → 国内游戏 → 游戏下载 → OneDrive 同步 → direct → proxy
→ telegramcidr → cncidr / geosite:cn / GEOIP:CN → 默认代理
```

所以构建时做了三件事：

1. **gfw / Telegram** 从所有 DIRECT 集合剔除。
2. **proxy 列表** 额外从国内域名 / IP 集合剔除，因为它在参考配置里位于 `cncidr` / `geosite:cn` 之前。
3. `Custom-Direct`、`cm.steampowered.com`、`steamcontent.com`、OneDrive 同步域名作为显式直连例外保留；Apple / 微软 / Steam / 游戏 / OneDrive 不受 proxy 列表影响，因为它们在参考配置里排在 `proxy` 之前。

`GFW-Proxy` 同时充当显式代理集合：它包含 gfw / proxy / Telegram 列表，但会剔除所有显式直连类别已经覆盖的域名，避免 Apple、Steam 下载、OneDrive 同步等被误代理。这样即使开启 Country Bypass，proxy 列表中的国内域名也不会被“国家直连”重新拉回 DIRECT。默认路由仍然是代理，未列入任何集合的国外流量天然走代理；`GFW-Proxy` 只负责需要压过 Country Bypass 和内置规则的部分。

## 在 Anywhere 中配置

1. 打开 **Routing**，路由模式选择 **Rule**。
2. 默认路由选择你的代理节点、代理组或代理链。
3. 二选一：
   - **单地址**：添加 `All-Direct.arrs`，动作设为 **DIRECT**。
   - **拆分**：添加 `CN-Domains-1/2`、`CN-IP`、`Apple`、`Microsoft-CN`、`Steam-CN`、`Steam-Direct`、`Games-CN`、`Game-Downloads`、`OneDrive-Sync`、`Custom-Direct`、`LAN`，全部设为 **DIRECT**。
4. 添加 `GFW-Proxy.arrs`、`Telegram-IP.arrs`，动作设为 **PROXY**，放在直连集合上方。
5. 添加 `iCloud-Relay-Reject.arrs`，动作设为 **REJECT**，放在最上方。
6. **Country Bypass** 可选择 **中国 (CN)**。即使开启，`GFW-Proxy` / `Telegram-IP` 也在 User 层压过 Country Bypass。
7. 内置服务规则保持 **Default**，不要批量指派 **PROXY**。
8. 可选：把 **ADBlock** 设为 **REJECT**。

添加订阅的入口：

```text
Routing → 右上角 + → Subscribe Rule Set → 粘贴 .arrs 的 URL
```

也可以下载 `.arrs` 后用 `Import Rule Set` 导入。

### Steam 与 gfw 的冲突怎么处理

参考配置里 Steam 的规则分三层：

- `cm.steampowered.com`、`steamcontent.com` 等下载域直连；
- `steamserver.net`、`steamusercontent.com`、`steampowered.com`、`steamcommunity.com`、`steamstatic.com`、`steam-chat.com`、`steam.tv`、`steam-api.com` 走代理；
- `steam@cn` 里的中国区平台（`steamchina.com`、`csgo.com.cn` 等）直连。

`Steam-Direct.arrs` 和 `Steam-CN.arrs` 按这个划分生成。`steamcontent.com` 虽然出现在 Loyalsoldier `proxy` 列表中，但参考配置在 proxy 之前显式把它设为 DIRECT，所以构建时作为例外保留。

### 为什么内置服务要留在 Default

Anywhere 的匹配优先级是：

```text
ADBlock > Built-in > User > Neutral > Country Bypass
```

内置服务一旦被指派 **PROXY**，就会进入 Built-in 层，压过你在 User 层设置的国内直连规则。留在 **Default** 后，它们会落到 Neutral 层：没有自定义规则匹配时仍然走默认代理，不会破坏国内直连。

### Prevent DNS Leak

如果开启了 **Prevent DNS Leak**，没有域名规则命中的国内域名不会再按“解析后的 IP”回退到 Country Bypass。此时 `CN-Domains-1/2` 的覆盖范围就很重要；`CN-IP` 也可以让字面 IP 连接继续命中直连。

如果关闭 Prevent DNS Leak，Country Bypass 可以作为国内域名的 IP 兜底，但代价是 DNS 可能泄漏。

这个开关**不是**“所有 DNS 都走代理”的开关。它只关闭“用解析后的 IP 再匹配一次 CIDR”的回退逻辑；被规则判定为 **DIRECT** 的域名仍然使用 **Local Requests** 解析器，默认就是系统 / 运营商 DNS。

### QUIC 与 DNS 设置

参考 Stash 配置里的这些内容无法写进 `.arrs`：

- `SCRIPT,quic,REJECT` 拦截应用 QUIC；
- DoH3 / DoH、`follow-rule`、`proxy-server-nameserver`、`fake-ip-filter` 等 DNS 设置。

需要时在 Anywhere 里单独配置：

- **Purify**：开启 QUIC 快速失败，让应用回退 TCP；
- **DNS → Local Requests**：国内直连使用系统 / 运营商 DNS；
- **DNS → Proxies → Resolver**：国外域名使用国外 DoH（例如 `https://cloudflare-dns.com/dns-query`）。

不要把 **Local Requests** 改成国外 DoH，否则国内直连站点可能解析到海外 CDN，速度和就近调度都会变差。

## 为什么 DNS 泄漏测试会显示中国 IP

DNS 泄漏测试网站显示的是**解析器出口 IP**，不是你的代理节点出口 IP。

典型链路：

1. 测试域名（例如 `browserleaks.com`）被 `CN-Domains` 判为 **DIRECT**；
2. 页面和它的随机子域名都走直连；
3. 直连解析使用 **Local Requests**（默认系统 DNS，通常是运营商 DNS）；
4. 权威 DNS 记录到中国 DNS 解析器 IP，测试页面就显示中国 IP。

上游 `blackmatrix7/ChinaMax_Domain` 里确实包含 `browserleaks.com`，旧版 `All-Direct.arrs` 会把它当国内域名直连。构建脚本现在通过 `NEVER_DIRECT_DOMAINS` 排除以下测试站点，让它们回落到默认代理：

```text
browserleaks.com / .io / .net / .org
dnsleaktest.com
ipleak.net
whoer.net
dnscheck.tools
dnschecker.org
whatleaks.com
test-ipv6.com
ipv6-test.com
whatismyipaddress.com
```

如果你的订阅还是旧版，先更新订阅；或者在 Anywhere 里新建一个 **PROXY** 规则集，把上面这些域名放进去并排在 `All-Direct` 上面。同层内相同后缀按规则集顺序，后插入的规则集优先。

如果换成不在列表里的测试站仍然显示中国 IP，通常不是规则问题，而是：

- 代理服务端自己使用中国 DNS 解析；
- 代理链的上一跳/落地节点在中国；
- 你用的协议或配置要求本地解析目标域名。

可以看 Anywhere 的请求日志确认该域名是 `DIRECT` 还是走代理；如果确认走代理，就在 **DNS → Proxies → Resolver** 里改成国外 DoH（例如 `https://cloudflare-dns.com/dns-query`），或换一个 DNS 配置正常的节点。

## 上游规则

| 上游 | 许可 | 本仓库使用的内容 |
| --- | --- | --- |
| [Loyalsoldier/clash-rules](https://github.com/Loyalsoldier/clash-rules) | GPL-3.0 | `direct`、`cncidr`、`apple`、`icloud`、`lancidr`、`private`、`gfw`、`proxy`、`telegramcidr` |
| [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script) | GPL-2.0 | `ChinaMax_Domain`、`ChinaMax_IP`、`Apple_Domain`、`Apple` |
| [KaringX/karing-ruleset](https://github.com/KaringX/karing-ruleset) | 见上游 | `geo/geosite/*`、`geo/geoip/*`、`ACL4SSR/ChinaDomain`、`ChinaIp`、`Apple` |
| [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) | GPL-3.0 | `microsoft@cn`、`steam@cn`、`category-games@cn`、`category-game-platforms-download`、`telegram` |
| [XTLS/Xray-rules-dat](https://github.com/XTLS/Xray-rules-dat) | GPL-3.0 | 官方 `geosite.dat`、`geoip-lite.dat` |
| [ACL4SSR/ACL4SSR](https://github.com/ACL4SSR/ACL4SSR) | CC-BY-SA-4.0 | 通过 Karing 仓库引入 `ChinaDomain`、`ChinaIp`、`Apple` |

转换规则：

```text
+.example.com       -> 2, example.com      # 域名后缀
example.com        -> 2, example.com      # Anywhere 没有 exact-domain，按后缀近似
1.2.3.0/24         -> 0, 1.2.3.0/24       # IPv4 CIDR
2001:db8::/32      -> 1, 2001:db8::/32    # IPv6 CIDR
DOMAIN-KEYWORD,x   -> 3, x                # 域名关键字
```

### Xray GeoSite 的处理

`geosite.dat` 使用 protobuf 存储，构建脚本直接解析，不依赖第三方库：

- `Plain` / `Domain` / `Full` 映射为 Anywhere 的域名后缀规则；`Regex` 跳过。
- `CN`、`GEOLOCATION-CN`、`TLD-CN` 并入国内域名。
- `APPLE` 并入 Apple 直连。
- `MICROSOFT`、`NINTENDO`、`STEAM`、`EPICGAMES` 只取带 `@cn` 属性的条目。
- `geoip-lite.dat` 的 `CN` 转成 IPv4 / IPv6 CIDR，`PRIVATE` 并入 LAN。
- IPv4-mapped IPv6（`::ffff:a.b.c.d`）会折回 IPv4，避免规则永远匹配不到 IPv4 流量。

`PROCESS-NAME`、`IP-ASN`、`GEOIP`、`RULE-SET` 等 Anywhere 不支持的规则会被跳过。`akadns.net`、`akamaized.net`、`cloudfront.net` 这类过宽的 CDN 后缀不会进入 DIRECT 集合，避免把大量国外流量误判为直连。

## 更新机制

- **定时**：每天 `19:00 UTC`，即北京时间 `03:00`。
- **手动**：GitHub 仓库 → **Actions** → **Update rule sets** → **Run workflow**。
- **Release**：标签格式 `rules-YYYY.MM.DD`。同一天重复运行会替换当天的 Release。
- **保留策略**：只保留最近 **3 天**的 Release，更早的 Release 和标签会自动清理；`latest` 订阅链接不受影响。
- **产物**：16 个 `.arrs` 文件（含合并直连集、代理集和中继拦截集）、`manifest.json`、`SHA256SUMS`。
- **状态**：仓库根目录的 `status.json` 每天更新一次，记录生成时间和各文件条数。
- **固定链接**：`https://github.com/lhxyzCJ/anywhere-proxy-rule/releases/latest/download/<文件名>`。

订阅链接使用 GitHub Release 资源。如果所在网络访问 GitHub 不稳定，可以在其他网络下载 `.arrs` 后通过 `Import Rule Set` 导入，或把 `dist/` 目录镜像到你自己的静态托管。

## 本地构建

只需要 Python 3.10+，不依赖第三方库：

```bash
python3 scripts/build.py --out dist
```

启用下载缓存，重复构建时不必重新下载：

```bash
python3 scripts/build.py --out dist --cache-dir .cache
python3 scripts/build.py --out dist --cache-dir .cache --refresh
```

运行测试：

```bash
python3 -m unittest discover -s tests -v
```

脚本会检查每个来源的最小字节数和最小条数；下载不完整、解析异常或上游列表突然缩水时直接失败，不会发布被截断的规则集。

## 目录结构

```text
.
├── .github/workflows/update.yml   # 每日构建、发布、保留 3 天 Release
├── scripts/build.py               # 多源下载、Clash/Karing/MetaCubeX/Xray 解析、拆分、校验
├── tests/test_build.py            # 解析与转换单元测试
├── status.json                    # 最近一次构建状态（每日更新）
├── LICENSE
├── NOTICE
└── README.md
```

`dist/` 是构建产物，不提交到仓库；规则文件只随 Release 发布，避免仓库历史每天膨胀。

## 数据源与许可

- 规则数据来自上表列出的上游项目，具体来源和许可见 [NOTICE](NOTICE)。
- 本仓库的转换脚本和生成的规则集按 **GPL-3.0** 发布，详见 [LICENSE](LICENSE)。
- 本项目与 NodePassProject 及各规则上游均无隶属关系。
