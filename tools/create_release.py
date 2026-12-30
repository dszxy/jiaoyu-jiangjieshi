#!/usr/bin/env python3
"""Create/update the GitHub Release for the current package version and upload installer assets.

Usage:
    $env:GITHUB_TOKEN = "github_pat_..."   # never commit
    python tools/create_release.py

Reads version from package.json, builds nothing (run tools/build_installer.py first),
uploads dist/Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe and dist/SHA256SUMS.txt to
tag v<version>. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
OWNER = os.environ.get("GITHUB_OWNER", "dszxy")
REPO = os.environ.get("GITHUB_REPO_NAME", "jiaoyu-jiangjieshi")


def req(method: str, url: str, token: str, data: bytes | None = None, content_type: str | None = None) -> tuple[int, object]:
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Authorization", f"Bearer {token}")
    r.add_header("Accept", "application/vnd.github+json")
    r.add_header("X-GitHub-Api-Version", "2022-11-28")
    r.add_header("User-Agent", "jiaoyu-release-builder")
    if content_type:
        r.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw.decode("utf-8")) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw.decode("utf-8"))
        except Exception:
            return exc.code, raw[:300].decode("utf-8", "replace")


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not token:
        print("ERROR: GITHUB_TOKEN not set", file=sys.stderr)
        return 2
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    tag = f"v{version}"
    asset = ROOT / "dist" / f"Jiaoyu-Jiangjieshi-Setup-{version}-x64.exe"
    sums = ROOT / "dist" / "SHA256SUMS.txt"
    if not asset.exists():
        print(f"ERROR: missing {asset}; run tools/build_installer.py first", file=sys.stderr)
        return 2
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    sums.write_text(f"{digest}  {asset.name}\n", encoding="ascii")
    base = f"{API}/repos/{OWNER}/{REPO}"
    status, rel = req("GET", f"{base}/releases/tags/{tag}", token)
    if status == 404:
        body = json.dumps({
            "tag_name": tag,
            "name": f"教育讲解师 {tag}",
            "body": (
                f"## 教育讲解师 {tag}\n\n"
                "### 下载\n\n"
                f"- 下载 `{asset.name}` / `SHA256SUMS.txt`\n"
                "- 双击安装，按向导完成；详见 [使用手册](https://github.com/dszxy/jiaoyu-jiangjieshi/blob/main/docs/USAGE.md)。\n\n"
                "### 本版更新\n\n"
                "- 目标框实时跟随目标窗口：被遮挡/在后台/最小化/移出桌面时自动隐藏，恢复后自动显示，拖动/缩放时跟随；指针光圈同步。\n"
                "- README 重写为与 Days with Miku 相同的下载方式与配置说明风格；新增详细使用手册 `docs/USAGE.md`。\n"
                "- 新增 Windows x64 单文件安装器（解压插件、可选自动注册 DSH Desktop profile、可选创建 `.venv` 安装 Python 依赖）。\n"
                f"- SHA256 (`{asset.name}`): `{digest}`\n"
            ),
            "draft": False,
            "prerelease": False,
        }).encode("utf-8")
        status, rel = req("POST", f"{base}/releases", token, body, "application/json")
    if status not in (200, 201) or not isinstance(rel, dict):
        print(f"ERROR: create/get release failed HTTP {status}: {rel}", file=sys.stderr)
        return 1
    release_id = rel["id"]
    # Replace an existing asset with the same name if this is a re-run.
    status, assets = req("GET", f"{base}/releases/{release_id}/assets", token)
    if status == 200 and isinstance(assets, list):
        for existing in assets:
            if existing.get("name") in {asset.name, sums.name}:
                req("DELETE", f"{API}/repos/{OWNER}/{REPO}/releases/assets/{existing['id']}", token)
    for path, content_type in ((asset, "application/octet-stream"), (sums, "text/plain")):
        q = urllib.parse.urlencode({"name": path.name})
        status, uploaded = req("POST", f"{UPLOADS}/repos/{OWNER}/{REPO}/releases/{release_id}/assets?{q}", token, path.read_bytes(), content_type)
        if status != 201 or not isinstance(uploaded, dict):
            print(f"ERROR: upload {path.name} failed HTTP {status}: {uploaded}", file=sys.stderr)
            return 1
        print(f"UPLOADED {path.name} ({path.stat().st_size} bytes) -> {uploaded.get('browser_download_url')}")
    print("RELEASE", rel.get("html_url"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
