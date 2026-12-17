# ARCHITECTURE

cf_check 管理 Tk 主窗口，jobs 与 probe 处理测速，downloads 负责下载，node_check 与 node_engine 负责节点交互与 Xray 通道。直连测速、下载代理、被测代理相互隔离。storage 写入 results 批次，resume 读取会话，history_view 展示历史。节点历史单独保存。

node_formats 将分享链接转成受限出站配置。Xray 配置经标准输入传入，Mihomo 使用隔离临时目录和单节点规则，不导入第三方完整配置。
