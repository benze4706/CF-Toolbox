# v1.1.0

unlock_checks 新增评分层：按平台状态映射固定分值并计算综合、AI、影音平均分和等级；桌面节点表显示评分并保存结构化状态快照。FilterHeader 拦截状态列点击并弹出筛选菜单，不影响其他列表头排序；NodeDetailDialog 展示逐平台状态、分值与依据。正式版 Inno 安装器使用独立 `CF-Toolbox` AppId，统一「CF Toolbox」快捷方式和新版图标，并清理已知旧预览版/v1.0 快捷方式。

# v1.1.0-alpha.7

unlock_checks.py 通过 node_engine.browse/follow 的 SOCKS 通道访问服务接口，按平台执行 API、边缘 trace、重定向或地区列表判断；node_engine.SERVICES 保持原有顺序以兼容 v1.0 节点界面。desktop 默认检测全部 5 个 AI 与 5 个影音平台并显示概况/详情。build_preview.py 接受经 SHA-256 固定的 Xray Windows 发布包并布置到 `bin/xray/`；core_setup 负责版本查询、最新发行检查、哈希校验、更新与元数据回滚。downloads.proxy_config 用 curl preproxy + proxy 串联两跳下载代理。

# v1.1.0-alpha.6

probe.measure 接收 timeout 与 attempts 参数，jobs.run 将设置传入探测并保存到批次元数据；多次尝试要求 COLO 一致后输出平均耗时。官方抽样、测速设置和节点命名使用独立 QDialog，结果回写设置与主界面。node_formats.rename 只替换分享链接显示名，不修改出站协议字段。

# v1.1.0-alpha.5

控件样式由 QSS 与 `assets/` 下的浅色/深色箭头图标共同提供；`style(dark)` 按当前主题选择图标，`build_preview.py` 将资源目录打包进便携版和安装版。优选测速页使用固定宽度的居中数字框，并明确标注协议、抽样数量、端口和并发含义。

# v1.1.0-alpha.4

界面层使用统一的按钮状态、左对齐表格和自绘空状态；任务运行时才显示进度条与停止按钮。历史主操作随选择状态启用，自动保存不覆盖状态栏；主题切换同步更新表格空状态配色。

# v1.1.0-alpha.3

desktop.py 负责 Qt 界面、后台线程消息及表格模型。workbench.py 的 SQLite 数据库版本为 2：`batches` 保存测速快照，`node_runs` 保存脱敏节点检测结果，均不写入原始分享链接或模板。配置加载先校验类型并隔离损坏文件，主题、网络档案和稳定/预览更新通道保存在本机设置中。

历史页统一列出测速批次与节点检测，测速批次读取移到后台线程，节点历史只恢复显示结果。设置页可通过 GitHub 发行摘要校验下载 Xray，并回滚到已验证的 `xray.previous.exe`。Windows 安装器在复制前验证清单路径、摘要与可用空间，失败时恢复被覆盖文件。

# v1.1.0-alpha.1

desktop.py 负责 Qt 界面、后台线程消息及表格模型。workbench.py 按运行模式选择存储位置，以 SQLite 批次为索引并保留原始快照。复用 jobs、probe、downloads、node_engine。升级只信任目标仓库最新稳定版匹配名称的 HTTPS 资源，完整性校验不能替代代码签名。

# ARCHITECTURE

cf_check 管理 Tk 主窗口，jobs 与 probe 处理测速，downloads 负责下载，node_check 与 node_engine 负责节点交互与 Xray 通道。直连测速、下载代理、被测代理相互隔离。storage 写入 results 批次，resume 读取会话，history_view 展示历史。节点历史单独保存。

node_formats 将分享链接转成受限出站配置。Xray 配置经标准输入传入，Mihomo 使用隔离临时目录和单节点规则，不导入第三方完整配置。
