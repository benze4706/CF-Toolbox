# CF Toolbox 迭代交接

**继续迭代关键词：`CF-TOOLBOX-HANDOFF-v1.1.3`**

最后更新：2026-12-18

## v1.1.3 正式版

主分支 main，正式版标签 v1.1.3。TaskStop 控制当前会话内暂停，节点检测在内核批次之间暂停。Data 使用两个后台线程整理大表。桌面测试 49 项，旧版离线回归 146 项。截图位于 docs/v1.1.3。发布状态以 GitHub Actions 和最新 release 为准。

## v1.1.2 迭代

用户确认合并开发分支，以 main 为主分支并从 main 发布 v1.1.2。工作台去重，数据管理增加 URL 源导入与移除，测速进度合并刷新，后台准备表格并缓存。桌面测试 39 项，旧版 146 项。截图位于 docs/v1.1.2。请检查 GitHub 最新 release 和工作流确认发布状态。

## v1.1.1 迭代（CF-TOOLBOX-HANDOFF-v1.1.1）

已确认范围为综合、AI、影音最低分组合筛选、项目检查修复及正式发布页配图。筛选条件仅在当前视图生效，不写入数据库。数值排序、历史详情和异常处理已修复。桌面测试增至 35 项，旧版回归 146 项。截图位于 docs/v1.1.1，使用模拟数据。发布状态请检查 GitHub 最新 release 和工作流。

## v1.1.0 历史基线

- 正式版：`v1.1.0`，GitHub 最新稳定发行版：https://github.com/benze4706/CF-Toolbox/releases/tag/v1.1.0
- 仓库：https://github.com/benze4706/CF-Toolbox
- 分支：`development/v1.1`
- 本轮功能基线提交：`95639fb`（后续可能新增文档提交）
- 本地开发副本：`C:\Users\Administrator\Documents\Codex\2026-12-18\new-chat-3\work\CF-Toolbox-v1.1`
- 发行资产：`Setup-x64.exe`、`Windows-x64.zip`、`Source.zip`、`SHA256.txt`；安装版与便携版均内置 Xray-core v26.11.9。

## 已完成的关键能力

- Qt 桌面端：工作台、优选测速、节点检测、历史记录、数据管理、设置；浅色/深色主题。
- 优选测速：官方抽样确认框（IPv4/IPv6、1–100000 个、端口）、单次超时和每入口尝试次数可配、测法边界说明。
- 节点检测：默认检测出口 + 5 个 AI 平台（ChatGPT、Claude、Gemini、Copilot、Grok）+ 5 个影音平台（Netflix、Disney+、YouTube、TikTok、Spotify），另含 Google。
- 评分与详情：0–100 分综合/AI/影音评分，状态列筛选，双击或「查看详情」打开逐平台状态、分值和判定依据。
- v2rayN 复制：预设/自定义命名模板，默认 `原名-序号 · 入口COLO→出口地区 · 查询ms`；只改显示名，保留协议和参数。
- Xray：随包集成 v26.11.9；设置页显示版本、检查更新、SHA-256 校验、备份旧内核和回滚。
- 下载代理：`system`、`direct`、单代理或两跳 `socks5h://前置 -> http://或socks5://第二跳`；代理链仅用于下载和内核更新。
- 稳定性：脱敏节点历史和测速历史、配置/历史库损坏隔离、旧快捷方式清理、统一矢量图标。

## 验收基线

- `python -m unittest -v test_desktop`：31 项通过。
- 旧版离线回归：`test_formats.py` 30、`test_history.py` 13、`test_resume.py` 19、`test_center.py` 32、`regression.py` 52 项通过。
- `build_preview.py runtime wheels xray.zip`：成功构建 `CF-Toolbox-v1.1.0-Windows-x64.zip`。
- 安装包、桌面/开始菜单快捷方式目标、旧快捷方式清理、卸载、启动器 `--self-test`：GitHub Actions 通过。
- 发布工作流：`50315244791`，成功发布稳定版 v1.1.0。

## PowerShell 恢复开发

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-12-18\new-chat-3\work\CF-Toolbox-v1.1"
git status
git switch main
git pull --ff-only origin main
```

运行桌面测试（本机测试依赖缓存在 `work\pydeps`）：

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'C:\Users\Administrator\Documents\Codex\2026-12-18\new-chat-3\work\pydeps'
$env:QT_QPA_PLATFORM_PLUGIN_PATH = "$env:PYTHONPATH\PySide6\plugins\platforms"
python -m unittest -v test_desktop
```

完整构建（三份输入都在当前 `work` 缓存里，正式发布时由工作流重新下载并核对固定哈希）：

```powershell
$work = 'C:\Users\Administrator\Documents\Codex\2026-12-18\new-chat-3\work'
$runtime = 'C:\Users\Administrator\Documents\Codex\2026-12-17\cf-toolbox-1-cf-toolbox-v5-2\work\setup11\project\dist\staging\runtime'
python build_preview.py $runtime "$work\wheels" "$work\Xray-windows-64-v26.11.9.zip"
```

## 关键约束

- 不要将节点链接、模板、API Key 或代理凭据写入源码、日志、测试或 SQLite。
- 保持测速直连、下载代理、被测节点三条网络路径隔离，不修改系统代理。
- AI/影音检测依赖第三方公开接口和地区规则；状态必须区分服务确认、地区推断、仅部分和失败，禁止把推断写成实际解锁保证。
- 所有云平台检查测试使用模拟响应；真实节点、真实平台和 v2rayN 导入需人工复核。
- 保留旧配置和 v1.0 兼容；新增能力需同步更新 BUGS、TODO、CHANGELOG、TEST_PLAN、THIRD_PARTY。

## 下一轮优先事项

1. 在真实节点上复核各 AI/影音平台判定和误报率，按平台接口变化更新检测逻辑和地区列表。
2. 收集评分分布，校准权重与等级阈值；可评估自定义权重、仅显示高分节点和历史评分趋势。
3. 评估展示最小/最大/平均耗时、抖动、吞吐量和失败分类。
4. 继续 Windows 高 DPI、最小窗口、键盘焦点、任务栏固定图标缓存和旧预览版目录清理体验。
5. 后续移植更多数据中心工具和多层筛选；如有代码签名条件可评估正式签名。

## 上游参考和许可

- `yt1988/unlock-check`（MIT，commit `4a68ad18966e17261a8b3c6de088880576f5155c`）：`unlock_checks.py` 的检测策略、接口和国家/地区列表参考；许可在 `licenses/MIT-unlock-check`。
- `oneclickvirt/UnlockTests`（Apache-2.0，commit `34130f71192f8afe549ee1e1a9d07d29540c7fbb`）：状态分类参考，未复制其 Go 代码或二进制。
- Xray-core v26.11.9（MPL-2.0）：`licenses/Xray-MPL-2.0`，随发行包提供未修改 `bin/xray/xray.exe`。

## 新会话提示词

```text
先阅读仓库里的 HANDOFF.md（关键词 CF-TOOLBOX-HANDOFF-v1.1.3），检查 git status 和最新 release，然后继续完善 CF Toolbox。先不要改模型，沿用当前 ChatGPT/OpenAI 配置。
```
