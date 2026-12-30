#!/usr/bin/env python3
"""Build the Windows x64 installer EXE and its embedded plugin payload.

Usage: python tools/build_installer.py
Requires: Windows .NET Framework 4.x csc.exe (built into Windows 10/11),
Pillow (only to turn icon.png into an .ico). The output is
dist/Jiaoyu-Jiangjieshi-Setup-<version>-x64.exe plus build/payload.zip.
"""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from publish_github import collect_files  # noqa: E402

CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")


def main() -> int:
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    build = ROOT / "build"
    dist = ROOT / "dist"
    build.mkdir(exist_ok=True)
    dist.mkdir(exist_ok=True)
    payload = build / "payload.zip"
    files = collect_files()
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in files:
            if path.name == "payload.zip":
                continue
            z.write(path, arcname=path.relative_to(ROOT).as_posix())
    print(f"payload: {payload} ({payload.stat().st_size} bytes, {len(files)} files)")

    ico = build / "installer.ico"
    try:
        from PIL import Image
        img = Image.open(ROOT / "icon.png").convert("RGBA")
        sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        img.save(ico, format="ICO", sizes=sizes)
    except Exception as exc:
        print("WARN: icon conversion failed, building without icon:", exc)
        ico = None

    exe = dist / f"Jiaoyu-Jiangjieshi-Setup-{version}-x64.exe"
    args = [
        str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
        "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
        "/r:System.Web.Extensions.dll", "/r:System.IO.Compression.dll",
        "/r:System.IO.Compression.FileSystem.dll",
        f"/resource:{payload},payload.zip",
        f"/out:{exe}",
    ]
    if ico is not None:
        args.append(f"/win32icon:{ico}")
    args.append(str(ROOT / "installer" / "Installer.cs"))
    result = subprocess.run(args, cwd=ROOT, text=True, capture_output=True)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode != 0:
        return result.returncode
    print(f"built: {exe} ({exe.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
