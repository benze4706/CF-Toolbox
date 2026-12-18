# v1.1.0-alpha.2

Windows x64 下 test_desktop 11 项通过，regression、test_history、test_resume、test_center、test_formats 均通过。Inno Setup 6.7.4 测试构建在当前环境写 HKCU 时返回错误 5，未验收系统卸载列表。使用 /DTestBuild /DNoRegistryTest 在中文含空格目录静默安装，运行启动器 --self-test。升级末段通过 /INJECT=1 注入缺失文件，核对原 desktop.py 字节。再覆盖升级并静默卸载，检查历史库与无关文件保留。发布构建启用注册表且不含故障注入。

# v1.1.0-alpha.1

Linux Python 3.12 + Qt 6.8.3 offscreen，11 组 unittest 通过，涵盖六页渲染、仅拉取复用、节点预览、混合异常隔离、历史迁移去重、重启、档案切换、复测、取消、版本比较、摘要异常、安装向导和文件部署。Linux Python 3.13 + Xorg，旧版 regression 52、test_history 13、test_center 32、test_resume 19、test_formats 30 项通过。模拟数据和本地回环不代表真实代理或 Windows 测试。

# TEST_PLAN

Windows x64，Python 3.12。在临时数据目录执行各脚本。test_resume.py 17 项覆盖入口预览、停止、复测、历史与凭据过滤。test_history.py 13 项覆盖复用和重启。regression.py 52 项包括本地 HTTPS 回环。test_center.py 32 项覆盖数据管理。节点及上游响应使用模拟。发布前还应实测真实线路、v2rayN 粘贴和桌面快捷方式。

test_resume.py 新增 2 项混合节点界面检查。test_formats.py 覆盖格式转换、回读和异常隔离，附加 Xray 路径后测试 15 组本地通道，要求相邻目录含 Mihomo。未连接真实代理服务器。
