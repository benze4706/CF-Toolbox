# v1.1.0-alpha.1

desktop.py 负责 Qt 界面、后台线程消息及表格模型。workbench.py 按运行模式选择存储位置，以 SQLite 批次为索引并保留原始快照。复用 jobs、probe、downloads、node_engine。升级只信任目标仓库最新稳定版匹配名称的 HTTPS 资源，完整性校验不能替代代码签名。

# ARCHITECTURE

cf_check 管理 Tk 主窗口，jobs 与 probe 处理测速，downloads 负责下载，node_check 与 node_engine 负责节点交互与 Xray 通道。直连测速、下载代理、被测代理相互隔离。storage 写入 results 批次，resume 读取会话，history_view 展示历史。节点历史单独保存。

node_formats 将分享链接转成受限出站配置。Xray 配置经标准输入传入，Mihomo 使用隔离临时目录和单节点规则，不导入第三方完整配置。
