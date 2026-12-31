"""Gerçek sistem boşta kalma (idle) ve etkileşim (interrupt) izleyici.

- Linux (KDE Plasma 6 Wayland/X11): org.freedesktop.ScreenSaver.GetSessionIdleTime (D-Bus)
- Windows (--mock testi): user32.GetLastInputInfo
"""

from __future__ import annotations

import ctypes
import re
import shutil
import subprocess
import sys

from PySide6.QtCore import QObject, QTimer, Signal


def get_system_idle_ms() -> int | None:
    """Klavye/fare son etkileşiminden bu yana geçen süreyi milisaniye cinsinden döndürür."""
    if sys.platform == "win32":
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            return int((tick - lii.dwTime) & 0xFFFFFFFF)
        return None

    if sys.platform == "linux":
        # 1) KDE Plasma 6 yerleşik qdbus6 / qdbus
        for tool in ("qdbus6", "qdbus"):
            if shutil.which(tool):
                try:
                    proc = subprocess.run(
                        [tool, "org.freedesktop.ScreenSaver", "/ScreenSaver", "GetSessionIdleTime"],
                        capture_output=True,
                        text=True,
                        timeout=0.8,
                        check=False,
                    )
                    if proc.returncode == 0:
                        val = proc.stdout.strip()
                        if val.isdigit():
                            return int(val)
                except (OSError, subprocess.SubprocessError):
                    pass
                break

        # 2) Yedek: gdbus
        if shutil.which("gdbus"):
            try:
                proc = subprocess.run(
                    [
                        "gdbus",
                        "call",
                        "--session",
                        "--dest",
                        "org.freedesktop.ScreenSaver",
                        "--object-path",
                        "/ScreenSaver",
                        "--method",
                        "org.freedesktop.ScreenSaver.GetSessionIdleTime",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=0.8,
                    check=False,
                )
                if proc.returncode == 0:
                    m = re.search(r"(\d+)", proc.stdout)
                    if m:
                        return int(m.group(1))
            except (OSError, subprocess.SubprocessError):
                pass

    return None


class IdleLightController(QObject):
    """Belirli süre işlem yapılmazsa ışığı kapatır, ilk klavye/fare hareketinde geri açar."""

    idle_timeout_reached = Signal()
    activity_resumed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timeout_ms: int = 0
        self._dimmed: bool = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._poll)

    def set_timeout_minutes(self, minutes: int) -> None:
        self._timeout_ms = max(0, int(minutes)) * 60 * 1000
        if self._timeout_ms > 0:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            if self._dimmed:
                self._dimmed = False
                self.activity_resumed.emit()

    def reset_dimmed(self) -> None:
        """Kullanıcı parlaklığı elle değiştirdiğinde idle durumunu sıfırlar."""
        self._dimmed = False

    def stop(self) -> None:
        self._timer.stop()

    def _poll(self) -> None:
        if self._timeout_ms <= 0:
            return
        idle_ms = get_system_idle_ms()
        if idle_ms is None:
            return

        if not self._dimmed and idle_ms >= self._timeout_ms:
            self._dimmed = True
            self.idle_timeout_reached.emit()
        elif self._dimmed and idle_ms < 2500:
            self._dimmed = False
            self.activity_resumed.emit()
