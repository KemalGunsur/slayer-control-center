"""Özel HSV tam renk çarkı (ColorWheel) PySide6 widget'ı."""

from __future__ import annotations

import colorsys
import math

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget


class ColorWheel(QWidget):
    """Dairesel HSV renk çarkı — fare tıklama ve sürükleme ile anlık renk seçimi."""

    color_changed = Signal(int, int, int)  # r, g, b (0-255)

    def __init__(self, diameter: int = 190, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._diameter = diameter
        self.setFixedSize(diameter, diameter)
        self._hue: float = 0.52
        self._sat: float = 1.0
        self._wheel_pixmap: QPixmap = self._build_wheel_pixmap(diameter)

    @staticmethod
    def _build_wheel_pixmap(diameter: int) -> QPixmap:
        img = QImage(diameter, diameter, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        cx = diameter / 2.0
        cy = diameter / 2.0
        radius = (diameter / 2.0) - 4.0

        for y in range(diameter):
            dy = y - cy
            for x in range(diameter):
                dx = x - cx
                dist = math.hypot(dx, dy)
                if dist <= radius:
                    hue = (math.degrees(math.atan2(dy, dx)) % 360.0) / 360.0
                    sat = min(1.0, dist / radius)
                    r, g, b = colorsys.hsv_to_rgb(hue, sat, 1.0)
                    # Kenarda yumuşak anti-aliasing
                    alpha = 255 if dist <= radius - 1.2 else int(max(0.0, (radius - dist) / 1.2) * 255)
                    img.setPixelColor(x, y, QColor(int(r * 255), int(g * 255), int(b * 255), alpha))

        return QPixmap.fromImage(img)

    def set_rgb(self, r: int, g: int, b: int) -> None:
        h, s, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        self._hue = h
        self._sat = s
        self.update()

    def current_rgb(self) -> tuple[int, int, int]:
        r, g, b = colorsys.hsv_to_rgb(self._hue, self._sat, 1.0)
        return int(r * 255), int(g * 255), int(b * 255)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(0, 0, self._wheel_pixmap)

        cx = self._diameter / 2.0
        cy = self._diameter / 2.0
        radius = (self._diameter / 2.0) - 4.0
        angle = self._hue * 2.0 * math.pi
        px = cx + math.cos(angle) * self._sat * radius
        py = cy + math.sin(angle) * self._sat * radius

        painter.setPen(QPen(QColor("#0e1117"), 3.0))
        painter.drawEllipse(QPointF(px, py), 7.5, 7.5)
        painter.setPen(QPen(QColor("#ffffff"), 2.0))
        painter.drawEllipse(QPointF(px, py), 6.5, 6.5)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pick_at(event.position())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick_at(event.position())

    def _pick_at(self, pos: QPointF) -> None:
        cx = self._diameter / 2.0
        cy = self._diameter / 2.0
        radius = (self._diameter / 2.0) - 4.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        self._hue = (math.degrees(math.atan2(dy, dx)) % 360.0) / 360.0
        self._sat = min(1.0, dist / radius)
        self.update()
        r, g, b = self.current_rgb()
        self.color_changed.emit(r, g, b)
