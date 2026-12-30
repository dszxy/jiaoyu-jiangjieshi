# 开发与构建指南

## 环境

- Windows 10/11 x64
- DeepSeek Harness Desktop `^0.3.0-rc.4`
- Python 3.10+（本机开发使用 3.12）
- Node.js 24+（仅语法检查/构建工具链需要；DSH 自带运行时）

```powershell
cd dsh-jiangjieshi
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

## 本地检查

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s bridge/tests -p "test_*.py"
.\.venv\Scripts\python.exe -X utf8 -m ruff check --select F,E9 bridge tools
$env:ELECTRON_RUN_AS_NODE='1'
& $env:DSH_NODE_EXECUTABLE --check index.js
& $env:DSH_NODE_EXECUTABLE --check client.js
```

当前单测 **46/46 通过**，包含目标框几何跟随、遮挡守卫、环境门禁、语言、填空校验、课堂结束流程等。

## 安装器构建

安装器是单文件 Windows x64 `.exe`（C# WinForms，.NET Framework 4.x，系统自带 `csc.exe` 编译，无需安装 Visual Studio）。它内嵌 `payload.zip`（插件源码与文档），可选注册 DSH Desktop profile、创建 `.venv` 并安装 Python 依赖。

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\build_installer.py
```

产物：

- `dist\Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe`
- `build\payload.zip`（构建中间产物，不提交）

安装器源码：`installer\Installer.cs`。静默模式用于自动化测试：

```powershell
& .\dist\Jiaoyu-Jiangjieshi-Setup-0.2.10-x64.exe --silent `
  --install-dir "$env:TEMP\jj-test\installed" `
  --profile-dir "$env:TEMP\jj-test\profile" `
  --skip-venv
```

- `--skip-venv`：跳过创建 `.venv` / pip 安装（测试用）
- `--no-register`：不修改 profile
- 会先备份 `package.json` / `cordis.patch.yml` 为 `.bak-时间戳`
- 重复运行不会重复追加 `cordis.patch.yml` 配置块

## 发布

1. 更新 `package.json` 版本、`CHANGELOG.md`、README / docs；
2. 跑上面的测试与语法检查；
3. 重新构建安装器；
4. 运行 `tools\publish_github.py` 上传源码到 GitHub（`GITHUB_TOKEN` 只放环境变量，不要写进文件）；
5. 在 GitHub 创建 release（tag 如 `v0.2.10`），上传 `dist\Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe` 与 `SHA256SUMS.txt`；
6. README 的“最新发行页”链接会指向 `/releases/latest`。

## 目录速览

- `index.js`：DSH Host 插件、工具 schema、配置、Python 桥接 JSON-RPC
- `client.js`：插件详情页语言下拉
- `bridge/`：Qt 悬浮层、教学状态机、UIA/Win32 目标定位、语音、环境探测、测试
- `installer/Installer.cs`：Windows 安装器
- `tools/`：图标、安装器构建、GitHub 发布脚本
- `docs/USAGE.md`：用户安装、模型、插件配置手册
- `docs/REFERENCE.md`：完整设计、工具参数与历史真机验收记录
