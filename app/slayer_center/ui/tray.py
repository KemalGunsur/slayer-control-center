"""Sistem tepsisi (System Tray) ikonu ve hızlı menü."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget


def build_slayer_icon(accent: str = "#38bdf8") -> QIcon:
    """Harici görsel dosyasına bağımlı olmadan net bir vektör tepsi/pencere ikonu çizer."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setBrush(QColor("#111827"))
    p.setPen(QPen(QColor(accent), 4))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)

    p.setPen(QColor(accent))
    font = QFont("Sans", 28, QFont.Weight.Bold)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "X7")
    p.end()
    return QIcon(pix)


class SlayerTrayIcon(QSystemTrayIcon):
    """KDE Plasma 6 sistem tepsisi entegrasyonu."""

    toggle_window_requested = Signal()
    charge_mode_requested = Signal(str)
    kbd_brightness_requested = Signal(int)
    quit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(build_slayer_icon(), parent)
        self.setToolTip("Slayer Control Center — X7T-5070")

        menu = QMenu(parent)

        act_show = QAction("Pencereyi Aç / Gizle", menu)
        act_show.triggered.connect(self.toggle_window_requested.emit)
        menu.addAction(act_show)
        menu.addSeparator()

        bat_menu = menu.addMenu("Pil Koruma Modu")
        for label, mode in [
            ("Yüksek Kapasite (Standard)", "Standard"),
            ("Dengeli (Long_Life)", "Long_Life"),
            ("Sabit Mod (Trickle)", "Trickle"),
        ]:
            act = QAction(label, bat_menu)
            act.triggered.connect(lambda _checked=False, m=mode: self.charge_mode_requested.emit(m))
            bat_menu.addAction(act)

        kbd_menu = menu.addMenu("Klavye Parlaklığı")
        for level in range(5):
            lbl = "Kapalı (0)" if level == 0 else f"Seviye {level} / 4"
            act = QAction(lbl, kbd_menu)
            act.triggered.connect(lambda _checked=False, lv=level: self.kbd_brightness_requested.emit(lv))
            kbd_menu.addAction(act)

        menu.addSeparator()
        act_quit = QAction("Çıkış", menu)
        act_quit.triggered.connect(self.quit_requested.emit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_window_requested.emit()
