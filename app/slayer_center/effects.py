"""EC hız sınırlı (5-10 Hz / 100-200 ms), arka plan thread'li ve uyku korumalı RGB efekt motoru."""

from __future__ import annotations

import colorsys
import math
import threading
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .config import (
    DEFAULT_EFFECT_INTERVAL_MS,
    MAX_EFFECT_INTERVAL_MS,
    MIN_EFFECT_INTERVAL_MS,
)
from .hardware import HardwareBackend


class _LedWriteWorker(QThread):
    """EC LED yazımlarını GUI ana thread'ini bloklamadan yürüten tekil işçi thread.

    Coalescing (son-değer-kazanır) mantığı kullanır: fare sürüklenirken veya efekt
    çalışırken kuyruk birikmez; yalnızca en güncel (rgb, brightness) çifti EC'ye yazılır.
    """

    write_error = Signal(str)

    def __init__(self, backend: HardwareBackend, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._backend = backend
        self._cond = threading.Condition()
        self._pending: tuple[tuple[int, int, int], int] | None = None
        self._running = True

    def submit(self, rgb: tuple[int, int, int], brightness: int) -> None:
        with self._cond:
            self._pending = (rgb, brightness)
            self._cond.notify()

    def shutdown(self) -> None:
        with self._cond:
            self._running = False
            self._pending = None
            self._cond.notify()
        self.wait(1200)

    def run(self) -> None:
        while True:
            with self._cond:
                while self._running and self._pending is None:
                    self._cond.wait(timeout=0.5)
                if not self._running:
                    return
                item = self._pending
                self._pending = None

            if item is None:
                continue

            rgb, brightness = item
            try:
                ok, msg = self._backend.write_kbd_led(rgb, brightness)
                if not ok:
                    self.write_error.emit(msg)
            except Exception as exc:  # pragma: no cover - donanım güvenlik ağı
                self.write_error.emit(f"LED yazım hatası: {exc}")


class RgbEffectEngine(QObject):
    """uniwill-laptop 6 ms EC gecikmesini dikkate alan, UI bloklamayan efekt motoru."""

    color_updated = Signal(int, int, int, int)  # r, g, b, brightness
    status_message = Signal(str)

    def __init__(self, backend: HardwareBackend, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._backend = backend
        self._worker = _LedWriteWorker(backend, self)
        self._worker.write_error.connect(self.status_message.emit)
        self._worker.start()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_tick)

        self._effect: str = "static"
        self._base_rgb: tuple[int, int, int] = (0, 220, 255)
        self._brightness: int = 4
        self._interval_ms: int = DEFAULT_EFFECT_INTERVAL_MS
        self._speed: int = 5
        self._phase: float = 0.0
        self._last_tick_mono: float = time.monotonic()
        self._sleeping: bool = False

    def configure(
        self,
        *,
        effect: str,
        rgb: tuple[int, int, int],
        brightness: int,
        interval_ms: int,
        speed: int,
    ) -> None:
        self._effect = effect
        self._base_rgb = (
            max(0, min(255, int(rgb[0]))),
            max(0, min(255, int(rgb[1]))),
            max(0, min(255, int(rgb[2]))),
        )
        self._brightness = max(0, min(4, int(brightness)))
        # EC hız sınırı: kesinlikle 100-200 ms (5-10 Hz) aralığında kalır
        self._interval_ms = max(MIN_EFFECT_INTERVAL_MS, min(MAX_EFFECT_INTERVAL_MS, int(interval_ms)))
        self._speed = max(1, min(10, int(speed)))

        if self._effect == "static" or self._brightness == 0 or self._sleeping:
            self._timer.stop()
            if not self._sleeping:
                self._apply_async(self._base_rgb, self._brightness)
        else:
            self._timer.setInterval(self._interval_ms)
            if not self._timer.isActive():
                self._last_tick_mono = time.monotonic()
                self._timer.start()

    def update_base_color(self, rgb: tuple[int, int, int]) -> None:
        """Aktif efekti (nefes/dalga/gökkuşağı) durdurmadan veya bozmadan temel rengi günceller."""
        self._base_rgb = (
            max(0, min(255, int(rgb[0]))),
            max(0, min(255, int(rgb[1]))),
            max(0, min(255, int(rgb[2]))),
        )
        if self._sleeping:
            return
        if self._effect == "static" or self._brightness == 0:
            self._apply_async(self._base_rgb, self._brightness)
        elif not self._timer.isActive():
            self._last_tick_mono = time.monotonic()
            self._timer.setInterval(self._interval_ms)
            self._timer.start()

    def set_sleeping(self, sleeping: bool) -> None:
        """Sistem uykuya geçerken zamanlayıcıyı durdurur, uyanınca güvenli gecikmeyle başlatır."""
        self._sleeping = sleeping
        if sleeping:
            self._timer.stop()
            self.status_message.emit("Sistem uykuya geçiyor — RGB efekt zamanlayıcısı durduruldu.")
        else:
            QTimer.singleShot(1500, self._resume_after_sleep)

    def _resume_after_sleep(self) -> None:
        if self._sleeping:
            return
        self._last_tick_mono = time.monotonic()
        if self._effect == "static" or self._brightness == 0:
            self._apply_async(self._base_rgb, self._brightness)
        else:
            self._timer.setInterval(self._interval_ms)
            self._timer.start()
            self.status_message.emit("Sistem uyandı — RGB efekt motoru yeniden başlatıldı.")

    def stop(self) -> None:
        self._timer.stop()
        self._worker.shutdown()

    def _apply_async(self, rgb: tuple[int, int, int], brightness: int) -> None:
        self.color_updated.emit(rgb[0], rgb[1], rgb[2], brightness)
        self._worker.submit(rgb, brightness)

    def _on_tick(self) -> None:
        if self._sleeping or self._brightness == 0:
            self._timer.stop()
            return

        now = time.monotonic()
        dt = now - self._last_tick_mono
        self._last_tick_mono = now

        if dt > 2.0:
            dt = self._interval_ms / 1000.0

        rate = 0.25 + (self._speed * 0.14)
        self._phase = (self._phase + dt * rate) % (2.0 * math.pi)

        if self._effect == "breathing":
            factor = 0.18 + 0.82 * (0.5 - 0.5 * math.cos(self._phase))
            rgb = (
                max(5, int(self._base_rgb[0] * factor)),
                max(5, int(self._base_rgb[1] * factor)),
                max(5, int(self._base_rgb[2] * factor)),
            )
            self._apply_async(rgb, self._brightness)
        elif self._effect == "rainbow":
            hue = (self._phase / (2.0 * math.pi)) % 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
            self._apply_async((int(r * 255), int(g * 255), int(b * 255)), self._brightness)
        elif self._effect == "wave":
            r0, g0, b0 = (c / 255.0 for c in self._base_rgb)
            h0, s0, v0 = colorsys.rgb_to_hsv(r0, g0, b0)
            hue = (h0 + 0.125 * math.sin(self._phase)) % 1.0
            val = max(0.35, min(1.0, v0 * (0.72 + 0.28 * math.cos(self._phase * 1.5))))
            sat = max(0.6, s0)
            r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
            self._apply_async((int(r * 255), int(g * 255), int(b * 255)), self._brightness)
