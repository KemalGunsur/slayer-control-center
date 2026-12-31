"""Sistem uyku / uyanma (suspend / resume) izleyici.

Linux'ta `systemd-logind` PrepareForSleep D-Bus sinyalini ek paket gerektirmeden
`dbus-monitor` alt süreci üzerinden dinler. Desteklenmeyen ortamlarda (ör. Windows --mock)
sessizce pasif kalır; ek olarak efekt motorundaki zaman sıçraması koruması her platformda çalışır.
"""

from __future__ import annotations

import shutil
import sys

from PySide6.QtCore import QObject, QProcess, Signal


class SleepMonitor(QObject):
    """Sistem uykuya geçerken True, uyanınca False sinyali yayar."""

    sleep_state_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._proc: QProcess | None = None

    def start(self) -> None:
        if sys.platform != "linux":
            return
        if shutil.which("dbus-monitor") is None:
            return
        if self._proc is not None:
            return

        self._proc = QProcess(self)
        self._proc.readyReadStandardOutput.connect(self._on_stdout)
        self._proc.start(
            "dbus-monitor",
            [
                "--system",
                "type='signal',interface='org.freedesktop.login1.Manager',member='PrepareForSleep'",
            ],
        )

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            if not self._proc.waitForFinished(500):
                self._proc.kill()
            self._proc = None

    def _on_stdout(self) -> None:
        if self._proc is None:
            return
        text = bytes(self._proc.readAllStandardOutput()).decode("utf-8", errors="ignore")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped == "boolean true":
                self.sleep_state_changed.emit(True)
            elif stripped == "boolean false":
                self.sleep_state_changed.emit(False)
