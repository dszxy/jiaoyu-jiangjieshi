# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Read-only Windows environment probing for the instructor plugin.

No installs or registry writes happen here. The probe only answers: which of
the requested/applicable tools are actually present on this machine? Coding
lessons use VS Code by default; specialized toolchains are probed by name when
the caller supplies ``needs``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(text).lower())


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _app_version(exe: Path) -> str:
    try:
        data = json.loads((exe.parent / "resources" / "app" / "package.json").read_text(encoding="utf-8"))
        return str(data.get("version") or "")
    except Exception:
        return ""


def detect_vscode() -> str | None:
    """Return a display string if Visual Studio Code (stable) is installed."""
    candidates: list[Path] = []
    for name in ("code", "code.cmd"):
        which = shutil.which(name)
        if not which:
            continue
        cmd = Path(which)
        # Typical locations: ...\Microsoft VS Code\bin\code.cmd, or Code.exe on PATH.
        candidates.extend([cmd, cmd.parent / "Code.exe", cmd.parent.parent / "Code.exe", cmd.parent.parent.parent / "Code.exe"])
    for env_name, suffix in (
        ("LOCALAPPDATA", ("Programs", "Microsoft VS Code")),
        ("ProgramFiles", ("Microsoft VS Code",)),
        ("ProgramFiles(x86)", ("Microsoft VS Code",)),
    ):
        base = os.environ.get(env_name)
        if base:
            candidates.append(Path(base).joinpath(*suffix, "Code.exe"))
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            if not candidate.exists():
                continue
        except OSError:
            continue
        exe = candidate if candidate.suffix.lower() == ".exe" else candidate / "Code.exe"
        if not exe.exists():
            continue
        version = _app_version(exe)
        return f"VS Code {version}".strip()
    return None


def detect_python() -> str | None:
    """Return a display string for a working Python interpreter on this host."""
    for name in ("python", "python3", "py"):
        exe = shutil.which(name)
        if not exe:
            continue
        args = [exe, "-3", "--version"] if Path(exe).name.lower() == "py.exe" else [exe, "--version"]
        try:
            result = subprocess.run(
                args, capture_output=True, text=True, timeout=5, creationflags=_creation_flags(), check=False,
            )
        except Exception:
            continue
        output = f"{result.stdout or ''} {result.stderr or ''}"
        match = re.search(r"Python\s+([\d.]+)", output)
        if result.returncode == 0 and match:
            return f"Python {match.group(1)}"
    return None


def installed_programs() -> list[tuple[str, str]]:
    """Enumerate installed programs from the Windows uninstall registry keys."""
    try:
        import winreg
    except Exception:
        return []
    entries: dict[str, tuple[str, str]] = {}
    views = [winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY]
    subkeys = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    )
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in views:
            for subkey in subkeys:
                try:
                    root = winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view)
                except OSError:
                    continue
                try:
                    index = 0
                    while True:
                        try:
                            child_name = winreg.EnumKey(root, index)
                            index += 1
                        except OSError:
                            break
                        try:
                            child = winreg.OpenKey(root, child_name)
                            try:
                                name = str(winreg.QueryValueEx(child, "DisplayName")[0]).strip()
                                try:
                                    version = str(winreg.QueryValueEx(child, "DisplayVersion")[0]).strip()
                                except OSError:
                                    version = ""
                            finally:
                                child.Close()
                        except OSError:
                            continue
                        if name and name not in entries:
                            entries[name] = (name, version)
                finally:
                    root.Close()
    return list(entries.values())


def lookup_installed(requirement: str, programs: list[tuple[str, str]] | None = None) -> str | None:
    """Find one installed program matching a requirement name (e.g. Wireshark, Keil)."""
    req = _norm(requirement)
    if not req:
        return None
    programs = programs if programs is not None else installed_programs()
    for name, version in programs:
        n = _norm(name)
        if not n:
            continue
        if req in n or (len(n) >= 4 and n in req):
            return f"{name} {version}".strip()
    # Fall back to executable names in PATH (for CLI-first tools).
    for token in re.findall(r"[a-z][a-z0-9.+-]*", str(requirement).lower()):
        if len(token) < 3:
            continue
        exe = shutil.which(token) or shutil.which(token + ".exe")
        if exe:
            return requirement
    return None


def chinese_language_pack_installed() -> bool:
    """Return True when the official VS Code Simplified-Chinese pack is present."""
    roots: list[Path] = []
    home = Path.home()
    roots.extend([home / ".vscode" / "extensions", home / ".vscode-insiders" / "extensions"])
    extra = os.environ.get("VSCODE_EXTENSIONS")
    if extra:
        roots.append(Path(extra))
    for root in roots:
        try:
            if not root.is_dir():
                continue
            for child in root.iterdir():
                if child.name.lower().startswith("ms-ceintl.vscode-language-pack-zh-hans-"):
                    return True
        except OSError:
            continue
    return False


def detect_editor(editor_label: str) -> str | None:
    """Probe the configured default code editor (VS Code by default)."""
    if not editor_label:
        return None
    normalized = _norm(editor_label)
    if normalized in {"vscode", "vscodeexe", "visualstudiocode"}:
        return detect_vscode()
    programs = installed_programs()
    return lookup_installed(editor_label, programs)


def probe_environment(topic: str, needs: list[str], code_topic: bool, editor_label: str, editor_missing_label: str) -> dict:
    """Probe applicable requirements without trusting unverified caller claims.

    Returns ``{"installed": [...], "missing": [...]}``. Coding topics always
    include the default editor and Python when the topic/needs mention Python;
    specialized topics probe every entry supplied in ``needs``.
    """
    installed: list[str] = []
    missing: list[str] = []
    seen: set[str] = set()
    programs: list[tuple[str, str]] | None = None

    def add(bucket: list[str], value: str) -> None:
        key = _norm(value)
        if not key or key in seen:
            return
        seen.add(key)
        bucket.append(value)

    def locate(requirement: str) -> str | None:
        nonlocal programs
        if programs is None:
            programs = installed_programs()
        norm_req = _norm(requirement)
        if norm_req in {"vscode", "visualstudiocode"}:
            return detect_vscode()
        return lookup_installed(requirement, programs)

    combined = f"{topic} {' '.join(needs)}"
    if code_topic:
        if editor_label:
            editor = locate(editor_label)
            add(installed if editor else missing, editor or editor_missing_label)
        if re.search(r"python", combined, re.IGNORECASE) and not any(_norm(x).startswith("python") for x in installed + missing):
            py = detect_python()
            add(installed if py else missing, py or "Python 3.10+")
    for need in needs:
        if code_topic and (_norm(need) == _norm(editor_label or "VS Code") or _norm(need) in {"vscode", "visualstudiocode"}):
            continue
        if code_topic and _norm(need) == "python" and any(_norm(x).startswith("python") for x in installed + missing):
            continue
        if any(_norm(need) == _norm(x) for x in installed + missing):
            continue
        found = locate(need)
        add(installed if found else missing, found or need)
    return {"installed": installed, "missing": missing}
