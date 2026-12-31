"""EC hız sınırlı (5-10 Hz / 100-200 ms) ve uyku korumalı yazılımsal RGB efekt motoru."""

from __future__ import annotations

import colorsys
import math
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .config import (
    DEFAULT_EFFECT_INTERVAL_MS,
    MAX_EFFECT_INTERVAL_MS,
    MIN_EFFECT_INTERVAL_MS,
)
from .hardware import HardwareBackend


class RgbEffectEngine(QObject):
    """uniwill-laptop 6 ms EC gecikmesini dikkate alan düşük frekanslı efekt motoru."""

    color_updated = Signal(int, int, int, int)  # r, g, b, brightness
    status_message = Signal(str)

    def __init__(self, backend: HardwareBackend, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._backend = backend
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
                self._apply_now(self._base_rgb, self._brightness)
        else:
            self._last_tick_mono = time.monotonic()
            self._timer.setInterval(self._interval_ms)
            if not self._timer.isActive():
                self._timer.start()

    def set_sleeping(self, sleeping: bool) -> None:
        """Sistem uykuya geçerken zamanlayıcıyı durdurur, uyanınca güvenli gecikmeyle başlatır."""
        self._sleeping = sleeping
        if sleeping:
            self._timer.stop()
            self.status_message.emit("Sistem uykuya geçiyor — RGB efekt zamanlayıcısı durduruldu.")
        else:
            # Uyanma sonrası EC'nin toparlanması için 1.5 sn bekle
            QTimer.singleShot(1500, self._resume_after_sleep)

    def _resume_after_sleep(self) -> None:
        if self._sleeping:
            return
        self._last_tick_mono = time.monotonic()
        if self._effect == "static" or self._brightness == 0:
            self._apply_now(self._base_rgb, self._brightness)
        else:
            self._timer.setInterval(self._interval_ms)
            self._timer.start()
            self.status_message.emit("Sistem uyandı — RGB efekt motoru yeniden başlatıldı.")

    def stop(self) -> None:
        self._timer.stop()

    def _apply_now(self, rgb: tuple[int, int, int], brightness: int) -> None:
        ok, msg = self._backend.write_kbd_led(rgb, brightness)
        self.color_updated.emit(rgb[0], rgb[1], rgb[2], brightness)
        if not ok:
            self.status_message.emit(msg)

    def _on_tick(self) -> None:
        if self._sleeping or self._brightness == 0:
            self._timer.stop()
            return

        now = time.monotonic()
        dt = now - self._last_tick_mono
        self._last_tick_mono = now

        # Uyku / askıya alma kaynaklı büyük zaman sıçramalarını yumuşat (EC patlamasını önle)
        if dt > 2.0:
            dt = self._interval_ms / 1000.0

        rate = 0.25 + (self._speed * 0.14)
        self._phase = (self._phase + dt * rate) % (2.0 * math.pi)

        if self._effect == "breathing":
            # 0.18 - 1.0 arası yumuşak nefes eğrisi (0x000000'a düşmez)
            factor = 0.18 + 0.82 * (0.5 - 0.5 * math.cos(self._phase))
            rgb = (
                max(5, int(self._base_rgb[0] * factor)),
                max(5, int(self._base_rgb[1] * factor)),
                max(5, int(self._base_rgb[2] * factor)),
            )
            self._apply_now(rgb, self._brightness)
        elif self._effect == "rainbow":
            hue = (self._phase / (2.0 * math.pi)) % 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
            self._apply_now((int(r * 255), int(g * 255), int(b * 255)), self._brightness)
        elif self._effect == "wave":
            # Seçili renk etrafında +/- 45° ton salınımı + hafif parlaklık dalgası
            r0, g0, b0 = (c / 255.0 for c in self._base_rgb)
            h0, s0, v0 = colorsys.rgb_to_hsv(r0, g0, b0)
            hue = (h0 + 0.125 * math.sin(self._phase)) % 1.0
            val = max(0.35, min(1.0, v0 * (0.72 + 0.28 * math.cos(self._phase * 1.5))))
            sat = max(0.6, s0)
            r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
            self._apply_now((int(r * 255), int(g * 255), int(b * 255)), self._brightness)
