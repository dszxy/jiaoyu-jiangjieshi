#!/usr/bin/env python3
"""Publish the 教育讲解师 repository snapshot to GitHub using the REST API.

Only Python's standard library is required. Credentials are read from the
GITHUB_TOKEN (or GH_TOKEN) environment variable and are never written to disk or
printed. Typical usage:

    $env:GITHUB_TOKEN = "github_pat_..."   # never commit this value
    python tools/publish_github.py

Environment overrides:
  GITHUB_OWNER     optional user/org; default = authenticated user
  GITHUB_REPO_NAME optional repository name; default = 教育讲解师
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "教育讲解师"
ASCII_FALLBACK = "jiaoyu-jiangjieshi"
DESCRIPTION = "DSH教育插件 · 教育讲解师（讲解师 / Live instructor）：让 DSH 像老师一样边操作电脑边讲解的 DeepSeek Harness 插件，采用 MITNC-1.1 许可证。"
EXCLUDE_DIRS = {".git", ".venv", "node_modules", "runtime", ".ruff_cache", "__pycache__", "dist", "build"}
EXCLUDE_SUFFIXES = {".pyc", ".log", ".zip"}
EXCLUDE_NAMES = {".DS_Store", "Thumbs.db"}


def collect_files() -> list[Path]:
    files: list[Path] = []
    for current, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
        for name in sorted(names):
            if name in EXCLUDE_NAMES or Path(name).suffix.lower() in EXCLUDE_SUFFIXES:
                continue
            path = Path(current) / name
            if path.is_symlink() or not path.is_file():
                continue
            files.append(path)
    return files


def request(method: str, url: str, token: str, payload: dict | None = None, *, accept: str = "application/vnd.github+json") -> tuple[int, dict | list | None]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", accept)
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "jiangjieshi-publisher")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            raw = response.read()
            return response.status, (json.loads(raw.decode("utf-8")) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            body = {"message": raw[:300].decode("utf-8", "replace")}
        return exc.code, body
    except Exception as exc:
        return 0, {"message": f"network error: {exc}"}


def api_error(action: str, status: int, body: object) -> RuntimeError:
    message = ""
    if isinstance(body, dict):
        message = str(body.get("message") or "")
        errors = body.get("errors")
        if errors:
            message += f" errors={json.dumps(errors, ensure_ascii=False)[:500]}"
    return RuntimeError(f"{action} failed (HTTP {status}): {message}")


def ensure_repo(token: str, owner: str, login: str, desired_name: str) -> dict:
    names = [desired_name]
    if desired_name == DEFAULT_REPO:
        names.append(ASCII_FALLBACK)
    # Check both the requested name and our safe fallback before creating, so
    # rerunning after a partial failure is idempotent.
    for name in names:
        encoded = urllib.parse.quote(owner, safe="") + "/" + urllib.parse.quote(name, safe="")
        status, info = request("GET", f"{API}/repos/{encoded}", token)
        if status == 200 and isinstance(info, dict):
            return info
        if status not in (404,):
            raise api_error("GET repository", status, info)

    # New repository. Try the requested Unicode name first; GitHub may reject
    # non-ASCII names in some API paths, in which case use a safe ASCII slug.
    last_error = None
    for name in names:
        payload = {
            "name": name,
            "description": DESCRIPTION,
            "private": False,
            "has_issues": True,
            "has_wiki": False,
            "auto_init": False,
        }
        if owner.lower() == login.lower():
            status, created = request("POST", f"{API}/user/repos", token, payload)
        else:
            status, created = request("POST", f"{API}/orgs/{urllib.parse.quote(owner, safe='')}/repos", token, payload)
        if status == 201 and isinstance(created, dict):
            return created
        last_error = api_error(f"create repository {name!r}", status, created)
        # 422 usually means the name is taken or not allowed. Only fall back
        # from the Unicode default to the ASCII slug; never silently rename an
        # explicitly chosen custom repository.
        if status != 422 or name != names[0] or len(names) == 1:
            raise last_error
    raise last_error or RuntimeError("repository creation failed")


def publish(token: str, owner: str | None, repo_name: str) -> dict:
    status, user = request("GET", f"{API}/user", token)
    if status != 200 or not isinstance(user, dict):
        raise api_error("authenticate (GET /user)", status, user)
    login = str(user.get("login") or "")
    if not login:
        raise RuntimeError("authenticated GitHub user has no login")
    owner = owner or login
    repo = ensure_repo(token, owner, login, repo_name)
    owner = str(repo.get("owner", {}).get("login") or owner)
    repo_name = str(repo.get("name") or repo_name)
    encoded = urllib.parse.quote(owner, safe="") + "/" + urllib.parse.quote(repo_name, safe="")
    branch = str(repo.get("default_branch") or "main")

    status, ref = request("GET", f"{API}/repos/{encoded}/git/ref/heads/{urllib.parse.quote(branch, safe='')}", token)
    if status in (404, 409):
        # GitHub's Git Data API refuses blob creation while the repository has
        # zero commits ("Git Repository is empty"). Create one tiny initial
        # commit through the Contents API first, then upload the full tree on
        # top of it. README.md gets overwritten by the real project README.
        seed = base64.b64encode(b"# Initializing repository\n").decode("ascii")
        status, seeded = request("PUT", f"{API}/repos/{encoded}/contents/README.md", token, {
            "message": "Initial commit",
            "content": seed,
            "branch": branch,
        })
        if status not in (200, 201):
            raise api_error("initialize empty repository", status, seeded)
        status, ref = request("GET", f"{API}/repos/{encoded}/git/ref/heads/{urllib.parse.quote(branch, safe='')}", token)
    parent_sha = None
    base_tree = None
    if status == 200 and isinstance(ref, dict):
        parent_sha = str(ref["object"]["sha"])
        status, parent = request("GET", f"{API}/repos/{encoded}/git/commits/{parent_sha}", token)
        if status != 200 or not isinstance(parent, dict):
            raise api_error("read parent commit", status, parent)
        base_tree = str(parent["tree"]["sha"])
    elif status not in (404, 409):
        raise api_error("read branch ref", status, ref)

    files = collect_files()
    if len(files) > 900:
        raise RuntimeError(f"too many files ({len(files)}); GitHub trees API allows fewer entries per request")
    entries = []
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        content = base64.b64encode(path.read_bytes()).decode("ascii")
        status, blob = request("POST", f"{API}/repos/{encoded}/git/blobs", token, {"content": content, "encoding": "base64"})
        if status != 201 or not isinstance(blob, dict):
            raise api_error(f"create blob {rel}", status, blob)
        entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": str(blob["sha"])})
        print(f"  blob {rel}")

    tree_payload: dict = {"tree": entries}
    if base_tree:
        tree_payload["base_tree"] = base_tree
    status, tree = request("POST", f"{API}/repos/{encoded}/git/trees", token, tree_payload)
    if status != 201 or not isinstance(tree, dict):
        raise api_error("create tree", status, tree)
    message = "Release: 教育讲解师 (v0.2.6) with MITNC-1.1 license"
    commit_payload = {"message": message, "tree": str(tree["sha"]), "parents": [parent_sha] if parent_sha else []}
    status, commit = request("POST", f"{API}/repos/{encoded}/git/commits", token, commit_payload)
    if status != 201 or not isinstance(commit, dict):
        raise api_error("create commit", status, commit)
    commit_sha = str(commit["sha"])
    if parent_sha:
        status, updated = request("PATCH", f"{API}/repos/{encoded}/git/refs/heads/{urllib.parse.quote(branch, safe='')}", token, {"sha": commit_sha, "force": True})
    else:
        status, updated = request("POST", f"{API}/repos/{encoded}/git/refs", token, {"ref": f"refs/heads/{branch}", "sha": commit_sha})
    if status not in (200, 201):
        raise api_error("update branch ref", status, updated)
    status, _topics = request("PUT", f"{API}/repos/{encoded}/topics", token, {"names": ["dsh-plugin", "deepseek-harness", "computer-use", "ai-teaching", "windows", "mitnc-1-1"]}, accept="application/vnd.github.mercy-preview+json")
    if status not in (200, 204):
        print(f"WARN: setting topics failed (HTTP {status})", file=sys.stderr)
    return {"owner": owner, "repo": repo_name, "url": f"https://github.com/{owner}/{repo_name}", "branch": branch, "commit": commit_sha, "files": len(files)}


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    args = sys.argv[1:]
    dry = "--dry-run" in args
    if not token:
        if dry:
            files = collect_files()
            print(f"DRY RUN: {len(files)} files would be published to GitHub")
            for path in files:
                print(path.relative_to(ROOT).as_posix())
            return 0
        print("ERROR: GITHUB_TOKEN (or GH_TOKEN) is not set. Create a GitHub token with 'repo' scope (classic) or Contents read/write + permission to create the repository (fine-grained), then set it in the environment and rerun. Never paste a token into a committed file.", file=sys.stderr)
        return 2
    owner = os.environ.get("GITHUB_OWNER") or None
    repo_name = os.environ.get("GITHUB_REPO_NAME") or DEFAULT_REPO
    result = publish(token, owner, repo_name)
    print("PUBLISHED", json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
