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
