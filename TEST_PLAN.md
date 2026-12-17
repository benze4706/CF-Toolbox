# TEST_PLAN

Windows x64，Python 3.12。在临时数据目录执行各脚本。test_resume.py 17 项覆盖入口预览、停止、复测、历史与凭据过滤。test_history.py 13 项覆盖复用和重启。regression.py 52 项包括本地 HTTPS 回环。test_center.py 32 项覆盖数据管理。节点及上游响应使用模拟。发布前还应实测真实线路、v2rayN 粘贴和桌面快捷方式。

test_resume.py 新增 2 项混合节点界面检查。test_formats.py 覆盖格式转换、回读和异常隔离，附加 Xray 路径后测试 15 组本地通道，要求相邻目录含 Mihomo。未连接真实代理服务器。
