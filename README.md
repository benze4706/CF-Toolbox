# CF Toolbox v1.1.2

Windows x64 正式版，尚未数字签名。[下载正式版](https://github.com/benze4706/CF-Toolbox/releases/tag/v1.1.2) · [全部发行版](https://github.com/benze4706/CF-Toolbox/releases)

## 添加 URL 数据源

工作台的「前往优选测速」打开测速页。「仅拉取」和「一键优选」只在测速页提供。

1. 在「数据管理」的候选池或社区数据源中点「导入 URL 源…」。选择来源分组，粘贴公开 IP 列表地址或读取 UTF-8 TXT 文件（最多 2 MB）。每行一个 HTTP(S) URL，每次最多 2000 条，空行和以 # 开头的行会跳过。不要填写凭据、私密订阅、查询参数或片段。
2. 保存前会校验整批地址。新增来源默认启用，完全相同的地址保留原分组和启停状态。地址保存在本机 sources.json，保存不会发起下载。
3. 到「优选测速」选择与来源匹配的目标地区，点「仅拉取」更新候选池，再点「一键优选」。已有候选时直接优选会复用候选。全球匹配所有分组，亚洲匹配除美国外的分组，单一地区只匹配对应分组。
4. 可在社区数据源中批量启停来源，或移除自定义来源。已有候选和历史记录会保留。

## 运行与安装

1. 推荐使用 **Setup-x64.exe**。按向导选择安装路径、桌面与开始菜单快捷方式。仅安装给当前用户，设置和历史保存在 %LOCALAPPDATA%\CF-Toolbox。升级前退出程序并备份数据。正式版安装器会清理已知的旧预览版与 v1.0 桌面/开始菜单快捷方式，统一创建名为「CF Toolbox」的快捷方式；旧程序目录不会自动删除，可在确认新版本正常后从旧版卸载。
2. 在 Windows 设置 → 应用 → 已安装的应用中找到 **CF Toolbox**，或运行安装目录中的 uninstall\unins000.exe。默认保留历史和设置。明确选择清理才会删除已知的数据文件。静默卸载保留数据。
3. 便携版完整解压到可写目录后双击 **CF-Toolbox.exe**。数据保存在同目录 Data 文件夹。便携版无需注册或卸载，更新前请备份 Data。
4. 使用「历史记录 → 导入 v1.0」，选择旧程序目录或 results。只迁移候选与测速批次，保留原文件。未标注网络的批次归入“默认网络”。原有 v1.0 节点检测历史、模板、数据源配置和代理设置不会自动迁移。v1.1 新产生的节点检测结果会脱敏保存，可按批次重新查看；原始分享链接、模板和凭据不会进入 SQLite。历史列表可选择其他网络的批次后点「打开选中批次」。
5. 在「优选测速」填写自己的域名，右上角网络档案可手动输入并按回车切换。「官方抽样…」会打开确认框，可选择 IPv4 / IPv6、1–100000 个候选和端口；抽样只生成候选，不会自动测速。「测速设置…」可调单次超时（1–20 秒）和每入口尝试次数（1–5 次）。当前测法为对每个入口执行 HTTPS 握手并请求测试域名的 `/cdn-cgi/trace`，读取 `colo` 判定实测入口，多次 COLO 不一致记为失败，耗时取平均值并按目标地区过滤。该页只验证 Cloudflare 入口响应与耗时，不检测代理节点协议、出口 IP 或服务解锁。
6. 在结果中选中入口或筛选后点「带入节点检测」。粘贴一条模板，确认 IP、端口和入口后开始；独立节点模式支持批量链接、文件及 Base64 正文。检测范围默认为「全部服务」，覆盖出口查询、5 个 AI 平台（ChatGPT、Claude、Gemini、Copilot、Grok）和 5 个影音平台（Netflix、Disney+、YouTube、TikTok、Spotify）。综合、AI、影音最低分默认不限，设置后仅显示所有已设项均有评分且达到下限的节点。0 分仍需有评分。可叠加关键词和状态，点击「重置筛选」清空条件。切换检测模式、刷新入口、开始新检测或打开历史时会重置条件。结果表显示 0–100 分及等级，点击「状态」表头可按待检测、排队中、检测中、成功、失败、已停止或未完成筛选；双击行或点击「查看详情」可查看各平台分值、状态与判定依据。Windows 分发包已随包集成 Xray-core v26.11.9，也可在设置中选择自己信任的外部 Xray。复制成功节点前可点「命名规则…」选择预设或自定义模板，默认格式为 `原名-序号 · 入口COLO→出口地区 · 查询ms`，例如 `香港节点-01 · HKG→HK · 813ms`；修改名称不会改动协议、地址、端口、认证或传输参数，重名会自动追加序号。
7. 设置页可选择「稳定版」或「预览版」更新通道；正式构建默认跟随稳定通道。右上角「检查更新」使用下载代理读取 GitHub 发行信息，发现更高版本后由用户决定是否下载，核对同名文件的 GitHub SHA-256 后打开目录。设置页的「检查内核更新」会读取 Xray 官方最新稳定版并校验 GitHub 摘要，更新前保留上一版本，可通过「回滚内核」恢复。下载代理接受 `system`、`direct`、单个 HTTP/SOCKS5 地址，或两跳代理链（第一跳必须为 SOCKS5），例如 `socks5h://127.0.0.1:1081 -> http://127.0.0.1:7890`；代理链仅用于下载和内核更新。此阶段应用更新仍需手动安装或解压，安装器会尝试在失败时恢复被覆盖的文件，无法保障断电恢复或安装完成后降级。

**兼容入口**　start.bat 保留 v1.0 界面和原有工具，数据仍在其运行目录，和新界面不共用会话。新界面已加入统一矢量图标与快捷方式、评分制和详情弹窗、状态筛选、深色主题、节点检测历史、AI/影音解锁检测、随包 Xray 与在线更新/回滚、下载代理链、更新通道以及配置与历史数据库损坏隔离。尚未移植全部数据中心工具和多层筛选。请保管好包含 IP 或配置的文件，勿上传个人运行目录。

## 源码与验证

源码模式使用 Python 3.12（含 Tk），执行 python -m pip install -r requirements.txt 与 python desktop.py。Windows 下执行 python -m unittest -v test_desktop，当前 39 项覆盖评分、详情与状态筛选、界面交互、测速参数、抽样弹窗、节点命名、解锁检测、图标资源、Xray 更新、代理链、安装和恢复。Linux 无显示器时使用 Qt offscreen。旧版脚本需要 Tk 图形环境，regression.py 另需 cryptography。测试证据见 TEST_PLAN.md。

准备干净的 v1.0 Windows x64 runtime、PySide6-Essentials 6.8.3 与 shiboken6 6.8.3 的 win_amd64 轮子，以及经过 SHA-256 固定的 Xray-core v26.11.9 `Xray-windows-64.zip`，执行 `python build_preview.py runtime wheels xray.zip`。在 Windows 使用 Inno Setup 6 编译 preview.iss，编译之前请确保 dist/staging 为刚生成的原始目录。源码包含许可证说明及校验值，参见 THIRD_PARTY.md。旧版 build.py 仅用于 v1.0。

---

## 以下为 v1.0 兼容界面说明

# CF Toolbox v1.0

**在自己的网络上找到可用的 Cloudflare 入口，再用自己的节点验证整条线路。**

Windows x64 · 中文图形界面 · IPv4 / IPv6 · 多协议节点检测 · 本地历史记录

[下载发行包](https://github.com/benze4706/CF-Toolbox/releases) · [兼容性](#节点兼容性) · [更新记录](CHANGELOG.md) · [反馈问题](https://github.com/benze4706/CF-Toolbox/issues)

同一个入口，在不同城市、运营商和时段可能走不同的线路。CF Toolbox 把社区候选、直连测速和代理出口检测放在同一套流程里。你可以只拉取 IP，也可以直接检测已有的节点。

## 下载安装

| 文件 | 适合谁 | 用法 |
| --- | --- | --- |
| CF-Toolbox-v1.0-Windows-x64.zip | 想快速试用或保留多个版本 | 完整解压到可写目录，双击 CF-Toolbox.exe |
| CF-Toolbox-v1.0-Setup-x64.exe | 日常使用 | 安装到当前用户目录，建立桌面快捷方式 |
| CF-Toolbox-v1.0-Source.zip | 开发和调试 | Python 3.10+ 与 Tk，运行 start.bat |
| CF-Toolbox-v1.0-SHA256.txt | 核对下载是否完整 | 用 PowerShell 的 Get-FileHash 比对 SHA-256 |

两个 Windows 版本均自带 Python，未签名。启动器使用 .NET Framework 4.8。安装位置为 %LOCALAPPDATA%\Programs\CF-Toolbox-v1.0，已有同名目录时会停止安装。卸载前请备份历史，再移除程序目录和快捷方式。

## 第一次使用

### 1. 从候选 IP 到可用入口

1. 在优选测速页把默认的 www.cloudflare.com 改为自己的测试域名。优先选你实际使用的域名，测试结果会受域名、证书和服务配置影响。
2. 拉取社区列表，或从官方 IPv4 / IPv6 号段抽样。也可以导入自己的候选文件。相同 IP 的不同端口会分别保留。
3. 已经点过「仅拉取」，接着点「一键优选」就会复用候选池。需要新数据时再主动拉取。
4. 按实测入口筛选。例如先看新加坡，再比较香港、日本和韩国。记录里的 HTTPS 耗时反映本地到入口的表现。

### 2. 从入口到节点

在主表选中几条结果，打开「节点检测」。选择「主表选中入口」或「主表筛选后入口」，表格会先显示 IP、端口、入口地区、HTTPS 耗时和待检测状态。主表有变化时点「刷新入口」。

粘贴一条模板，先选「仅出口」检查线路，再对满意的节点复测 AI 或影音服务。停止后列表仍保留。移除本页条目不会删除主表 IP。

例如，入口显示 SIN、出口显示美国，说明本次测速观察到新加坡入口，出口查询服务看到美国 IP。可以分别筛选这两列。想保留新加坡入口时，请筛选「实测入口」。

### 3. 直接检测已有节点

选择「粘贴的节点」，每行一条分享链接。也可以用「导入文件」读取 UTF-8 文本或 Base64 编码的订阅正文。混合协议可以一起导入，格式错误会单独标记。请勿粘贴远程订阅网址或完整客户端配置。

勾选成功节点后点「复制到 v2rayN」，切换到 v2rayN 按 Ctrl+V。客户端是否接受具体协议取决于其版本。工具不会直接修改 v2rayN 数据库或系统代理。

## 节点兼容性

| 分享格式 | 检测内核 | 优选 IP 与端口替换 |
| --- | --- | --- |
| VLESS（vless://） | Xray | 支持 |
| VMess（vmess://，常用 Base64 JSON） | Xray | 支持 |
| Trojan（trojan://） | Xray | 支持 |
| Shadowsocks（ss://，SIP002 和旧版 Base64） | Xray | 按原地址检测 |
| SOCKS5（socks://、socks5://） | Xray | 按原地址检测 |
| HTTP、HTTPS 代理（请写明端口） | Xray | 按原地址检测 |
| Hysteria2（hy2://、hysteria2://） | 支持该协议的 Xray | 按原地址检测 |
| TUIC v5、AnyTLS、ShadowsocksR（ssr://） | 本机 Mihomo | 按原地址检测 |

模板支持常用 TCP、WebSocket、gRPC、HTTPUpgrade 和基础 XHTTP 参数。已覆盖 TLS 和 VLESS REALITY 样例。只有服务端确实能从目标入口访问时，替换才有意义。普通直连服务器、REALITY 线路不能仅靠改 IP 就接入 Cloudflare。

目前未覆盖全部协议变体、Clash YAML、完整 Xray / sing-box JSON、SS 插件、复杂 XHTTP 扩展、跳端口或自动更新订阅。需要跳过证书校验的链接会被拒绝。遇到特殊参数请先核对客户端原始配置。

## 内核与隐私

- 聚合、抽样和入口测速无需内核。两个发行包都不附带代理内核，启动时不会强制下载。
- 节点页可选本机 v2rayN 目录中的 bin/xray/xray.exe，或按需下载并校验 Xray。额外协议使用 bin/mihomo/mihomo.exe，可放在应用目录或与 xray 目录并列。只使用自己信任的内核。
- 下载走下载代理设置，入口测速直连，出口与服务请求经被测节点发出。出口查询会请求 ipinfo.io。只勾选需要检测的服务。
- Xray 配置从标准输入传递。Mihomo 使用独立临时配置，通道就绪后删除文件，异常断电可能有残留。模板含敏感信息，请勿分享截图，导入后及时清理剪贴板。
- 历史保存在程序目录。results 存放测速批次，session.json 记录会话，node-history 和 node-last.json 保存节点检测结果。迁移前备份旧目录，再导入旧版测速记录。跨目录升级可单独复制以上节点历史。历史含 IP 和网络信息，请勿上传运行目录。

## 怎样看结果

| 指标 | 含义 |
| --- | --- |
| 来源地区 / 地理提示 | 用于缩小候选范围，Anycast 实际入口仍需本地验证 |
| 实测 COLO | 这次直连请求观察到的 Cloudflare 接入点 |
| 出口地区与 ASN | 出口查询服务返回的地址归属信息 |
| 查询 ms | 通过代理请求出口信息的总耗时，不能直接当作 TCP 延迟 |
| 服务可达性 | HTTP 响应、跳转、认证或限制迹象，无法证明账号可登录或内容可播放 |

内置 303 条地点资料来自 [Cloudflare 状态组件](https://www.cloudflarestatus.com/api/v2/components.json)，号段快照来自 [IPv4](https://www.cloudflare.com/ips-v4) 和 [IPv6](https://www.cloudflare.com/ips-v6)。地点表可离线使用，完整 CIDR 地理预筛选还需要相应数据。社区来源包括 [BestCF](https://bestcf.pages.dev/)。请只在授权范围内使用。

## 排查与开发

- 节点列表为空时，检查来源、主表地区和「只看成功」，再点「刷新入口」。
- 启动异常时运行 start.bat 查看错误。反馈请附 Windows 版本、内核版本、协议、传输方式和脱敏后的报错，不要提交完整链接、订阅地址或历史文件。
- 测试命令为 python test_formats.py、python test_resume.py、python test_history.py、python test_center.py、python regression.py。回归测试另需 cryptography。给 test_formats.py 传入可信 Xray 路径可测试本地握手。
- Windows 构建需要 .NET Framework 编译器和干净的 runtime 目录，可从同版本便携包提取。运行 python build.py，产物在 dist。保留运行时附带的许可文件。

[架构](ARCHITECTURE.md) · [测试范围](TEST_PLAN.md) · [已知问题](BUGS.md) · [后续计划](ROADMAP.md)
