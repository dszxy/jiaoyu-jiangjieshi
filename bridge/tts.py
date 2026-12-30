# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Optional offline narration via Windows SAPI (System.Speech).

PowerShell only receives a base64 ASCII payload over stdin, so learner-facing
text never enters a command line or script source.
"""
from __future__ import annotations

import base64
import subprocess
import threading
import time

PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Speech
} catch { exit 2 }
$raw = [Console]::In.ReadToEnd().Trim()
if (-not $raw) { exit 0 }
$parts = $raw -split '\|', 2
$culture = if ($parts.Length -ge 2) { $parts[0] } else { 'zh' }
$b = if ($parts.Length -ge 2) { $parts[1] } else { $parts[0] }
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b))
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = 2
$s.Volume = 100
try {
  $v = $null
  try {
    $v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like "$culture*" } | Select-Object -First 1
  } catch {}
  if (-not $v) {
    try { $v = $s.GetInstalledVoices() | Where-Object { $_.Enabled } | Select-Object -First 1 } catch {}
  }
  if ($v) { try { $s.SelectVoice($v.VoiceInfo.Name) } catch {} }
  $s.Speak($text)
} finally {
  $s.Dispose()
}
"""


class SpeechEngine:
    def __init__(self, enabled: bool = True):
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._started = 0.0

    def speak(self, text: str) -> tuple[bool, str | None]:
        text = (text or "").strip()
        if not text:
            return False, None
        if not self.enabled:
            return False, None
        self.stop()
        from . import i18n
        culture = i18n.get_language() or "zh"
        payload = culture + "|" + base64.b64encode(text.encode("utf-8")).decode("ascii")
        flags = 0
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            flags = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.Popen(
                ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PS_SCRIPT],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
            proc.stdin.write(payload.encode("ascii"))
            proc.stdin.close()
            with self._lock:
                self._proc = proc
                self._started = time.monotonic()
            return True, None
        except Exception as exc:
            return False, str(exc)

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.4)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def status(self) -> dict:
        with self._lock:
            proc = self._proc
            alive = bool(proc is not None and proc.poll() is None)
            return {"enabled": self.enabled, "speaking": alive, "startedAt": self._started}

    def cleanup(self) -> None:
        self.stop()
