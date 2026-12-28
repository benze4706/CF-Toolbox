# v1.2.1

Linux Qt 6.8.3 离屏运行 test_desktop 和 test_gate121 共 62 项通过。覆盖入口来源、多地区名额、平台证据、备用核验、诊断脱敏和停止。Windows 安装、启动与卸载由发布工作流验证。未实测用户网络。

# v1.1.3

本机 Windows Qt 离屏测试 49 项通过，覆盖暂停续测、停止后保留已测结果、并发请求排空、节点批次之间暂停、过期排序丢弃和动态筛选。旧版离线回归分别通过 30、13、19、32、52 项。模拟 100000 条乱序记录按 HTTPS 耗时倒序，单次提交约 2.6 ms，含界面处理的总耗时约 162 ms。连续四次搜索后核对最终 10 条记录的内容和顺序。以上为本机模拟，未使用真实节点。

Windows 本地离屏桌面测试覆盖任务互斥、停止与再次运行、历史搜索不重读数据库、万行表格增量通知、排序与筛选后按节点保留选择。旧版离线回归分别通过 30、13、19、32、52 项。模拟 10000 行、交替更新首 10 行、预热后取 30 次中位数，手动列宽下全表刷新 13.2 ms、局部刷新 7.7 ms。结果仅反映本机 Qt 离屏模拟，不代表网络测速或其他机器的帧率。

# v1.1.2

Windows 本地打包运行库离屏测试 39 项通过，旧版 30、13、19、32、52 项通过。覆盖按钮唯一性、TXT 与粘贴导入、分组与去重、保存失败、模拟拉取与移除。模拟 10000 条测速事件（5000 成功、5000 失败），确认最终计数、候选和结果搜索，限制队列消息数量，验证不重新读取批次。该模拟不代表真实网络性能。

# v1.1.1

Windows 本地使用 Python 3.12 打包运行库和 Qt 离屏插件，35 项桌面测试通过。新增覆盖最低分边界、未评分、组合筛选和重置、历史记录与详情、评分及耗时排序、历史异常保留输入。旧版离线回归分别通过 30、13、19、32、52 项。以 Windows Qt 插件检查 125% 缩放下的节点页并使用示例数据截图。未验证真实节点、第三方服务或 v2rayN 导入。

# v1.1.0

Windows x64 使用打包运行库 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，31 项全部通过。新增覆盖：评分映射（可用 100、推断 80、仅原创 60、受限 0）、综合/AI/影音评分与等级、旧历史字段兼容、状态表头筛选菜单、按状态过滤、详情按钮启用状态、`NodeDetailDialog` 逐平台分值与判定依据、双击行打开详情，以及评分列在节点表中的显示。

旧版离线回归同步通过：`test_formats.py` 30 项、`test_history.py` 13 项、`test_resume.py` 19 项、`test_center.py` 32 项、`regression.py` 52 项。所有 AI/影音平台的自动化测试均使用模拟 HTTP 响应；正式版 Windows 工作流还验证静默安装、注册表版本、桌面/开始菜单快捷方式目标、旧快捷方式清理、随包 Xray 启动器自检、卸载和发布。

正式版包 `CF-Toolbox-v1.1.0-Windows-x64.zip` 已在本机用固定 runtime、Qt 轮子与 Xray 发行包构建成功（45,343,742 字节，SHA-256 `88bbc29e1dabf550b550e9343dd0c79509432137c1ce5ac40a79b14a77e2b274`）；打包运行库执行 31 项测试全部通过，`desktop.py --self-test` 退出码 0，启动器文件版本 1.1.0.0，内置内核识别为 v26.11.9。

# v1.1.0-alpha.7

Windows x64 使用打包运行库 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，30 项全部通过。新增覆盖：SVG/PNG/ICO 图标与窗口图标；ChatGPT/Claude/Gemini/Netflix/Disney+/YouTube 的模拟响应判断；分组解锁概况与详情；node_engine 通过模拟 browse 输出逐平台结果；Xray 更新检查与 UI 提示；代理链合法/非法格式和 curl preproxy/proxy 配置生成。

旧版离线回归同步通过：`test_formats.py` 30 项、`test_history.py` 13 项、`test_resume.py` 19 项、`test_center.py` 32 项、`regression.py` 52 项。`build_preview.py` 使用固定 hash 的 Xray 包成功构建 `CF-Toolbox-v1.1.0-alpha.7-Windows-x64.zip`（45,357,754 字节，SHA-256 `d048696ff2d79c38fbd5ba8c37dc946b32dc228a0f473421b8ff0a646edfee5e`），包内 `bin/xray/xray.exe` 执行 `version` 输出 Xray 26.11.9，打包代码可自动发现内核并识别为 `v26.11.9`；打包运行库执行 `desktop.py --self-test` 退出码 0。所有 AI/影音平台的自动化测试均使用模拟 HTTP 响应，没有在本轮自动访问真实平台；真实服务、真实代理节点、任务栏图标缓存和在线 Xray 更新仍需实机验收。

# v1.1.0-alpha.6

Windows x64 使用打包运行库 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，26 项全部通过。新增检查：测速设置默认值与保存、超时和每入口次数实际传入探测（2 个候选 × 3 次尝试）、单入口 3 次平均耗时、官方抽样弹窗数量/协议/端口回填并进入官方随机任务、VLESS/VMess 重命名保留出站配置、默认/自定义节点命名、重名自动追加序号和命名模板校验。

旧版离线回归同步通过：`test_formats.py` 30 项、`test_history.py` 13 项、`test_resume.py` 19 项、`test_center.py` 32 项、`regression.py` 52 项。`build_preview.py` 成功生成 `CF-Toolbox-v1.1.0-alpha.6-Windows-x64.zip`，打包运行库执行 `desktop.py --self-test` 退出码 0。以上探测均使用模拟或本地回环；真实 Cloudflare 网络、代理节点、v2rayN 导入和 Windows 模态弹窗体验仍需实机复核。

# v1.1.0-alpha.5

Windows x64 使用打包运行库 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，22 项全部通过。新增检查：四套浅色/深色上下/下拉箭头资源存在，样式表按主题引用正确图标和数字框上下箭头规则；优选测速页包含「协议」「抽样数量」「端口」「并发」标签，IPv4、500、443、50 默认值和控件宽度正确。

离屏截图复核优选测速页：协议与抽样数量标签清晰排列，数字框右侧显示自绘上下箭头，下拉框显示配套箭头，控件宽度和间距一致。`build_preview.py` 成功生成 `CF-Toolbox-v1.1.0-alpha.5-Windows-x64.zip`，清单包含四套主题箭头资源；打包运行库执行 `desktop.py --self-test` 退出码 0。中文实际字形、DPI 缩放、点击热区和高对比度主题仍需 Windows 实机复核；其余模拟与旧版测试证据沿用 alpha.4。

# v1.1.0-alpha.4

Windows x64 使用打包运行库 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，21 项全部通过。新增检查：设置导航与主导航连续排列、空闲时停止按钮和进度条隐藏、未选择历史时主按钮禁用、选择后启用、筛选无结果空状态、任务运行时控制按钮出现并在结束后隐藏、自动保存静默和显式保存提示。

离屏截图复核浅色/深色历史页，空表格显示居中图标、标题与引导文字；按钮、表头、搜索框和底部区域对齐正常。离屏截图环境中文字形显示为方框，无法据此检查字体效果，真实 Windows 字体渲染需在实机复核。`build_preview.py` 成功生成 `CF-Toolbox-v1.1.0-alpha.4-Windows-x64.zip`，打包运行库执行 `desktop.py --self-test` 退出码 0；其余模拟、回环和旧版测试证据沿用 alpha.3。

# v1.1.0-alpha.3

Windows x64 源码与打包环境使用 Python 3.12.14、PySide6-Essentials 6.8.3 和离线 `qoffscreen.dll` 执行 `python -m unittest -v test_desktop`，17 项全部通过。覆盖：测速复用与重启、异步历史恢复、节点检测脱敏历史及筛选、主题与更新通道持久化、损坏配置与历史数据库隔离、稳定/预览更新及 SHA-256、Xray 下载入口与回滚、Windows 安装清单路径与摘要校验、清理预览更新文件、六页渲染和任务取消。

用固定 runtime 与校验过的 PySide6/shiboken6 轮子执行 `build_preview.py` 成功生成 `CF-Toolbox-v1.1.0-alpha.3-Windows-x64.zip`；打包后的 Python 3.12 运行库执行 `desktop.py --self-test` 退出码 0。旧版离线测试同步通过：`test_formats.py` 格式转换与异常隔离、`test_history.py` 13 项、`test_resume.py` 19 项、`test_center.py` 32 项、`regression.py` 52 项。以上均为静查、模拟、本地回环或离屏界面验证，不代表真实代理线路或 Windows 普通账户实机验收。

当前开发机未安装 Inno Setup 6，安装器由 `.github/workflows/preview.yml` 在 Windows runner 上编译并执行静默安装、注册表版本检查、启动器 `--self-test` 和卸载验证；发布前仍需确认真实 GitHub Actions 结果及签名、清理选择和高 DPI 行为。

# v1.1.0-alpha.2

Windows x64 下 test_desktop 11 项通过，regression、test_history、test_resume、test_center、test_formats 均通过。Inno Setup 6.7.4 测试构建在当前环境写 HKCU 时返回错误 5，未验收系统卸载列表。使用 /DTestBuild /DNoRegistryTest 在中文含空格目录静默安装，运行启动器 --self-test。升级末段通过 /INJECT=1 注入缺失文件，核对原 desktop.py 字节。再覆盖升级并静默卸载，检查历史库与无关文件保留。发布构建启用注册表且不含故障注入。

# v1.1.0-alpha.1

Linux Python 3.12 + Qt 6.8.3 offscreen，11 组 unittest 通过，涵盖六页渲染、仅拉取复用、节点预览、混合异常隔离、历史迁移去重、重启、档案切换、复测、取消、版本比较、摘要异常、安装向导和文件部署。Linux Python 3.13 + Xorg，旧版 regression 52、test_history 13、test_center 32、test_resume 19、test_formats 30 项通过。模拟数据和本地回环不代表真实代理或 Windows 测试。

# TEST_PLAN

Windows x64，Python 3.12。在临时数据目录执行各脚本。test_resume.py 17 项覆盖入口预览、停止、复测、历史与凭据过滤。test_history.py 13 项覆盖复用和重启。regression.py 52 项包括本地 HTTPS 回环。test_center.py 32 项覆盖数据管理。节点及上游响应使用模拟。发布前还应实测真实线路、v2rayN 粘贴和桌面快捷方式。

test_resume.py 新增 2 项混合节点界面检查。test_formats.py 覆盖格式转换、回读和异常隔离，附加 Xray 路径后测试 15 组本地通道，要求相邻目录含 Mihomo。未连接真实代理服务器。
