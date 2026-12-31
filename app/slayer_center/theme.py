"""KDE Plasma 6 karanlık buzlu cam (Dark Glassmorphism) QSS teması."""

DARK_GLASS_QSS = """
QMainWindow, QWidget#CentralRoot {
    background-color: #0e1117;
    color: #e6edf3;
    font-family: "Noto Sans", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#GlassCard {
    background-color: rgba(24, 30, 42, 215);
    border: 1px solid rgba(130, 170, 255, 42);
    border-radius: 14px;
}

QFrame#MetricCard {
    background-color: rgba(28, 35, 49, 225);
    border: 1px solid rgba(120, 165, 255, 36);
    border-radius: 12px;
}

QFrame#HeaderBar {
    background-color: rgba(18, 23, 33, 235);
    border-bottom: 1px solid rgba(130, 170, 255, 35);
}

QLabel#AppTitle {
    font-size: 18px;
    font-weight: 700;
    color: #f0f6fc;
    letter-spacing: 0.4px;
}

QLabel#AppSubtitle {
    font-size: 12px;
    color: #8b9bb4;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #dce8ff;
}

QLabel#MetricLabel {
    font-size: 11px;
    color: #8b9bb4;
    font-weight: 500;
}

QLabel#MetricValue {
    font-size: 22px;
    font-weight: 700;
    color: #58d5ff;
}

QLabel#MetricSub {
    font-size: 11px;
    color: #9fb1cc;
}

QLabel#ModeBadgeMock {
    background-color: rgba(245, 158, 11, 45);
    color: #fbbf24;
    border: 1px solid rgba(251, 191, 36, 120);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#ModeBadgeLive {
    background-color: rgba(34, 197, 94, 40);
    color: #4ade80;
    border: 1px solid rgba(74, 222, 128, 110);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#MutedNote {
    font-size: 11px;
    color: #7d8da6;
}

QTabWidget::pane {
    border: none;
    background: transparent;
}

QTabBar::tab {
    background-color: rgba(24, 30, 42, 170);
    color: #9fb1cc;
    border: 1px solid rgba(130, 170, 255, 28);
    border-radius: 10px;
    padding: 8px 18px;
    margin-right: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: rgba(56, 189, 248, 45);
    color: #e6f7ff;
    border: 1px solid rgba(56, 189, 248, 165);
}

QTabBar::tab:hover:!selected {
    background-color: rgba(40, 50, 68, 200);
    color: #dce8ff;
}

QPushButton {
    background-color: rgba(35, 44, 62, 220);
    color: #e6edf3;
    border: 1px solid rgba(130, 170, 255, 45);
    border-radius: 9px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: rgba(48, 61, 86, 235);
    border-color: rgba(88, 213, 255, 140);
}

QPushButton:pressed {
    background-color: rgba(28, 36, 50, 245);
}

QPushButton:checked {
    background-color: rgba(56, 189, 248, 55);
    border: 1px solid #38bdf8;
    color: #ffffff;
}

QPushButton#PresetChip {
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
}

QComboBox {
    background-color: rgba(28, 35, 49, 230);
    color: #e6edf3;
    border: 1px solid rgba(130, 170, 255, 45);
    border-radius: 8px;
    padding: 5px 10px;
    min-height: 22px;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #161c28;
    color: #e6edf3;
    selection-background-color: rgba(56, 189, 248, 70);
    border: 1px solid rgba(130, 170, 255, 60);
}

QSlider::groove:horizontal {
    height: 6px;
    border-radius: 3px;
    background: rgba(130, 170, 255, 38);
}

QSlider::sub-page:horizontal {
    height: 6px;
    border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #38bdf8);
}

QSlider::handle:horizontal {
    background: #e6f7ff;
    border: 2px solid #38bdf8;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}

QCheckBox {
    spacing: 8px;
    color: #dce8ff;
    font-weight: 500;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid rgba(130, 170, 255, 80);
    background: rgba(20, 26, 37, 220);
}

QCheckBox::indicator:checked {
    background: #38bdf8;
    border-color: #7dd3fc;
}

QStatusBar {
    background-color: rgba(14, 18, 26, 240);
    color: #8b9bb4;
    border-top: 1px solid rgba(130, 170, 255, 25);
    font-size: 11px;
}
"""
