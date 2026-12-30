# 发布到 GitHub

本项目（教育讲解师 / `dsh-jiangjieshi`）可以直接通过 GitHub REST API 发布，无需在本机安装 git/gh。发布脚本：[tools/publish_github.py](../tools/publish_github.py)。

## 1. 先检查将上传哪些文件（不需要登录）

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\publish_github.py --dry-run
```

脚本自动排除：`.venv/`、`node_modules/`、`runtime/`、`.ruff_cache/`、`__pycache__/`、`dist/`、`*.pyc`、`*.log`、`*.zip`、`.DS_Store`、`Thumbs.db`；不会读取或上传任何凭据文件。

## 2. 准备 GitHub 凭据

任选一种方式，**只在当前 PowerShell 会话设置环境变量，不要把 token 写进仓库文件**：

- 经典个人令牌（PAT）：GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)，勾选 `repo` 权限（创建仓库需要 `repo`；公开仓库上传也可以用 fine-grained token，但需要 Contents Read/Write 以及创建仓库/Administration 权限，具体以 GitHub 当前权限模型为准）。
- 或用 GitHub CLI 正常登录后生成会话令牌（如已安装 gh）：

```powershell
gh auth login
$env:GITHUB_TOKEN = (gh auth token)
```

不要把 `.git-credentials` 当作 GitHub token 来源；本项目不会读取该文件。

## 3. 发布到 GitHub

```powershell
$env:GITHUB_TOKEN = "github_pat_..."           # 只放环境变量，勿写进文件或聊天记录
# 可选：上传到组织/其他所有者（默认是当前 token 登录的账号）
# $env:GITHUB_OWNER = "your-github-login"
# 可选：自定义仓库名（默认：教育讲解师）
# $env:GITHUB_REPO_NAME = "dsh-jiangjieshi-0.1"
.\.venv\Scripts\python.exe -X utf8 tools\publish_github.py
```

脚本会：

1. `GET /user` 验证 token 并取得登录名；
2. 不存在仓库时创建公开仓库，默认名为 **`教育讲解师`**（如 GitHub 拒绝非 ASCII 仓库名，会自动退回 `jiaoyu-jiangjieshi`；description 与 README 标题保留“教育讲解师”）；
3. 把当前仓库文件（排除上面列表）写成 Git blobs/tree/commit，创建或更新 `main` 分支一次提交；
4. 设置 topics：`dsh-plugin`、`deepseek-harness`、`computer-use`、`ai-teaching`、`windows`、`mitnc-1-1`；
5. 输出仓库 URL 与 commit SHA。

如果已有仓库且非空，脚本会把当前文件作为新提交放到已有 `main` 上（`base_tree` 保留未改动文件，更新/新增同名文件），不会自动删除远端已存在但本地没有的文件。

## 4. 构建并发布 Windows 安装包（Release）

README 的“快速开始”指向 `/releases/latest`，因此发布源码后还要创建 Release 并上传安装包：

```powershell
# 1) 构建 dist/Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe
.\.venv\Scripts\python.exe -X utf8 tools\build_installer.py
# 2) 发布源码（需要临时 GITHUB_TOKEN）
.\.venv\Scripts\python.exe -X utf8 tools\publish_github.py
# 3) 创建 tag v<version> 的 Release，上传 exe 与 SHA256SUMS.txt
.\.venv\Scripts\python.exe -X utf8 tools\create_release.py
```

`tools/create_release.py` 会读取 `package.json` 的版本号，自动生成 `SHA256SUMS.txt`，上传 `Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe` 与 `SHA256SUMS.txt`；重复运行会替换同名资产。安装包内嵌插件 payload，不包含 `.venv`、`node_modules`、`runtime/` 或任何个人配置。测试完记得在 GitHub 后台删除临时 token。

## 5. MITNC-1.1 许可证检查清单

上传前确认根目录存在：

- `LICENSE`：MITNC-1.1，版权人 `教育讲解师 contributors`
- `tdmrep.json`：`[{"location":"/","tdm-reservation":1}]`
- `docs/MITNC.md` 与 `docs/mitnc/`：来源、版本、上游原文
- `package.json` 的 `license` 为 `SEE LICENSE IN LICENSE`

GitHub 可能把许可证识别为 `Other`（上游 README 已说明），这是预期行为。
