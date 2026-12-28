# 第三方声明 · v1.2.1

- 家宽筛选和 OpenVPN 配置参考 [byJoey/fanout](https://github.com/byJoey/fanout/tree/0384d720f818770aa4d125dfabed9f8600d46630) 的公开思路。上游许可为 MITNC-1.0，未纳入其源码或二进制文件。
- [Mihomo v1.19.36 对应源码](https://github.com/MetaCubeX/mihomo/tree/v1.19.36) · [下载源码](https://github.com/MetaCubeX/mihomo/archive/refs/tags/v1.19.36.zip) · [GPL-3.0](licenses/Mihomo-GPL-3)。随 Windows 包提供未经修改的独立可执行文件，下载地址与校验值见 mihomo-bundle.json 和运行包 bin/mihomo/version.json。
- VPN Gate 公开节点来自 https://www.vpngate.net/api/iphone/ 。IPQuality 和 RegionRestrictionCheck 用于调研，未分发其脚本。

# Runtime notices

The Windows preview uses unmodified dynamically linked Qt 6.8.3 libraries (Core, Gui, Widgets and Windows platform plugin), PySide6 Essentials and Shiboken 6.8.3 from their Windows x64 PyPI wheels, under LGPL v3. The libraries can be replaced. Reverse engineering for debugging changes to these libraries is permitted. The license texts are in licenses/GPL-3 and licenses/LGPL-3. Copyright The Qt Company Ltd and other contributors. The corresponding source archives are available from Qt at https://download.qt.io/archive/qt/6.8/6.8.3/submodules/ (qtbase) and https://download.qt.io/archive/qtforpython/pyside6/PySide6-6.8.3-src/ (pyside-setup). See build_preview.py for the wheel hashes and extracted modules. Python and Tcl/Tk notices are included in runtime. 

## Xray-core

The Windows preview bundles the unmodified Xray-core v26.11.9 `xray.exe` from https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-windows-64.zip (archive SHA-256 1262522266337b824f07beb8e1375786b437683b3890105469088f8e17e0a69d), under the Mozilla Public License 2.0. The license text is in licenses/Xray-MPL-2.0. Source code is available at https://github.com/XTLS/Xray-core. The core is launched locally as a child process and is also replaced by the in-app update flow after GitHub digest verification.

## Unlock detection references

unlock_checks.py adapts provider endpoint choices, probe interpretation and service-published country lists from yt1988/unlock-check at commit 4a68ad18966e17261a8b3c6de088880576f5155c (MIT). The MIT notice is in licenses/MIT-unlock-check; upstream: https://github.com/yt1988/unlock-check. The implementation is Python code integrated into CF Toolbox rather than a browser bundle or subprocess.

The broader unlock-status taxonomy was informed by oneclickvirt/UnlockTests at commit 34130f71192f8afe549ee1e1a9d07d29540c7fbb (Apache License 2.0), https://github.com/oneclickvirt/UnlockTests. No Go source or binary from that project is redistributed.

Version 1.1.1 adds no third-party dependencies. Release screenshots show CF Toolbox with simulated results.

Version 1.1.2 uses the existing Qt and Python dependencies for source import. No new dependencies are bundled.

Version 1.1.3 uses Python standard library threads and the existing Qt runtime. No new runtime dependencies are included.
