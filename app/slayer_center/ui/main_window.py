"""Slayer Control Center ana penceresi (PySide6 / Qt6)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QStatusBar,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..config import (
    AppConfig,
    MAX_EFFECT_INTERVAL_MS,
    MIN_EFFECT_INTERVAL_MS,
    save_config,
)
from ..effects import RgbEffectEngine
from ..hardware import HardwareBackend, KBD_MAX_INTENSITY, TelemetrySnapshot, rgb255_to_intensity
from ..sleep_monitor import SleepMonitor
from .color_wheel import ColorWheel
from .tray import SlayerTrayIcon, build_slayer_icon

RGB_PRESETS: list[tuple[str, tuple[int, int, int]]] = [
    ("Slayer Camgöbeği", (0, 220, 255)),
    ("Plasma Mavisi", (56, 130, 246)),
    ("Kızıl Ateş", (255, 45, 45)),
    ("Zümrüt", (16, 230, 120)),
    ("Mor Neon", (168, 85, 247)),
    ("Sıcak Beyaz", (255, 235, 200)),
]

EFFECT_CHOICES: list[tuple[str, str]] = [
    ("Sabit Renk", "static"),
    ("Nefes Alma (Yazılımsal)", "breathing"),
    ("Gökkuşağı Döngüsü (Yazılımsal)", "rainbow"),
    ("Yumuşak Dalga (Yazılımsal)", "wave"),
]

AUTO_OFF_CHOICES: list[tuple[str, int]] = [
    ("Kapalı", 0),
    ("1 dakika", 1),
    ("5 dakika", 5),
    ("10 dakika", 10),
    ("30 dakika", 30),
]

BATTERY_MODES: list[tuple[str, str, str]] = [
    (
        "Yüksek Kapasite (Standard)",
        "Standard",
        "Tam kapasite şarj — sık pil kullanımı için en uzun çalışma süresi.",
    ),
    (
        "Dengeli (Long_Life)",
        "Long_Life",
        "Pil ömrünü uzatmak için dengeli şarj sınırı — günlük karma kullanım.",
    ),
    (
        "Sabit Mod (Trickle)",
        "Trickle",
        "Sürekli prize takılı kullanım için maksimum pil koruma profili.",
    ),
]

OS_POWER_PROFILES: list[tuple[str, str]] = [
    ("Ofis / Tasarruf (power-saver)", "power-saver"),
    ("Dengeli (balanced)", "balanced"),
    ("Performans (performance)", "performance"),
]


class MetricCard(QFrame):
    """Telemetri değeri gösteren karanlık cam kartı."""

    def __init__(self, title: str, unit: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MetricCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(3)

        self._title = QLabel(title)
        self._title.setObjectName("MetricLabel")
        self._value = QLabel("—")
        self._value.setObjectName("MetricValue")
        self._sub = QLabel(unit)
        self._sub.setObjectName("MetricSub")

        layout.addWidget(self._title)
        layout.addWidget(self._value)
        layout.addWidget(self._sub)

    def set_data(self, value: str, sub: str = "", color: str | None = None) -> None:
        self._value.setText(value)
        if sub:
            self._sub.setText(sub)
        if color:
            self._value.setStyleSheet(f"color: {color};")
        else:
            self._value.setStyleSheet("")


class MainWindow(QMainWindow):
    """GameGaraj Slayer X7T-5070 Kontrol Merkezi ana penceresi."""

    def __init__(self, backend: HardwareBackend, config: AppConfig) -> None:
        super().__init__()
        self._backend = backend
        self._config = config
        self._force_quit = False

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setWindowIcon(build_slayer_icon())
        self.resize(880, 585)
        self.setMinimumSize(780, 540)

        self._effect_engine = RgbEffectEngine(backend, self)
        self._effect_engine.color_updated.connect(self._on_effect_color_updated)
        self._effect_engine.status_message.connect(self._show_status)

        self._sleep_monitor = SleepMonitor(self)
        self._sleep_monitor.sleep_state_changed.connect(self._effect_engine.set_sleeping)
        self._sleep_monitor.start()

        self._auto_off_timer = QTimer(self)
        self._auto_off_timer.setSingleShot(True)
        self._auto_off_timer.timeout.connect(self._on_kbd_auto_off_triggered)

        self._status_bar = QStatusBar(self)
        self.setStatusBar(self._status_bar)

        self._build_ui()
        self._setup_tray()
        self._apply_initial_state()

        self._telemetry_timer = QTimer(self)
        self._telemetry_timer.setInterval(2000)
        self._telemetry_timer.timeout.connect(self._refresh_telemetry)
        self._telemetry_timer.start()
        self._refresh_telemetry()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("CentralRoot")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Üst Başlık Çubuğu
        header = QFrame()
        header.setObjectName("HeaderBar")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(20, 12, 20, 12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("Slayer Control Center")
        lbl_title.setObjectName("AppTitle")
        lbl_sub = QLabel("GameGaraj Slayer X7T-5070  •  i7-14650HX  •  RTX 5070 115W")
        lbl_sub.setObjectName("AppSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        h_lay.addLayout(title_col)
        h_lay.addStretch()

        badge = QLabel("MOCK / SİMÜLASYON" if self._backend.is_mock else "CANLI DONANIM")
        badge.setObjectName("ModeBadgeMock" if self._backend.is_mock else "ModeBadgeLive")
        h_lay.addWidget(badge)
        outer.addWidget(header)

        # Ana Sekmeler
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(16, 12, 16, 10)
        body_lay.setSpacing(10)

        tabs = QTabWidget()
        tabs.addTab(self._build_dashboard_tab(), "Gösterge Paneli")
        tabs.addTab(self._build_lighting_tab(), "Klavye RGB && LED")
        tabs.addTab(self._build_power_battery_tab(), "Pil && Güç Profili")
        body_lay.addWidget(tabs)
        outer.addWidget(body)

    # ── Sekme 1: Gösterge Paneli / Sistem İzleme ─────────────────────────────
    def _build_dashboard_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(4, 8, 4, 6)
        lay.setSpacing(12)

        grid = QGridLayout()
        grid.setSpacing(10)

        self._card_cpu = MetricCard("CPU (i7-14650HX)", "Sıcaklık • Kullanım")
        self._card_gpu = MetricCard("GPU (RTX 5070)", "Sıcaklık • Frekans")
        self._card_gpu_pwr = MetricCard("GPU Güç Tüketimi", "nvidia-smi")
        self._card_ram_ssd = MetricCard("RAM / NVMe SSD", "Bellek • SSD Sıcaklığı")
        self._card_fan1 = MetricCard("Ana Fan (Main)", "uniwill hwmon • fan1")
        self._card_fan2 = MetricCard("İkincil Fan (Secondary)", "uniwill hwmon • fan2")
        self._card_bat = MetricCard("Pil Durumu (BAT0)", "charge_types • akım")
        self._card_gpu_mode = MetricCard("GPU Modu / Panel", "DRM • Yenileme Hızı")

        grid.addWidget(self._card_cpu, 0, 0)
        grid.addWidget(self._card_gpu, 0, 1)
        grid.addWidget(self._card_gpu_pwr, 0, 2)
        grid.addWidget(self._card_ram_ssd, 0, 3)
        grid.addWidget(self._card_fan1, 1, 0)
        grid.addWidget(self._card_fan2, 1, 1)
        grid.addWidget(self._card_bat, 1, 2)
        grid.addWidget(self._card_gpu_mode, 1, 3)
        lay.addLayout(grid, 2)

        summary_card = QFrame()
        summary_card.setObjectName("GlassCard")
        s_lay = QVBoxLayout(summary_card)
        s_lay.setContentsMargins(16, 12, 16, 12)
        s_lay.setSpacing(5)

        s_title = QLabel("Canlı Performans & Güç Özeti")
        s_title.setObjectName("SectionTitle")
        self._lbl_dash_power_summary = QLabel("Veriler okunuyor...")
        self._lbl_dash_power_summary.setWordWrap(True)
        self._lbl_dash_power_summary.setObjectName("MetricSub")

        s_lay.addWidget(s_title)
        s_lay.addWidget(self._lbl_dash_power_summary)
        s_lay.addStretch()
        lay.addWidget(summary_card, 1)
        return page

    # ── Sekme 2: Klavye RGB & Durum LED'i (Deneysel) ─────────────────────────
    def _build_lighting_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(4, 8, 4, 6)
        lay.setSpacing(10)

        kbd_card = QFrame()
        kbd_card.setObjectName("GlassCard")
        kbd_lay = QHBoxLayout(kbd_card)
        kbd_lay.setContentsMargins(16, 14, 16, 14)
        kbd_lay.setSpacing(18)

        # Sol: Renk Çarkı + Önizleme
        left_col = QVBoxLayout()
        left_col.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        left_col.setSpacing(8)

        self._color_wheel = ColorWheel(diameter=175)
        self._color_wheel.color_changed.connect(self._on_wheel_changed)
        left_col.addWidget(self._color_wheel)

        self._lbl_color_preview = QLabel("#00DCFF  •  EC: 0 43 50")
        self._lbl_color_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_color_preview.setFixedHeight(26)
        self._lbl_color_preview.setStyleSheet(
            "border-radius: 8px; padding: 2px 8px; font-weight: 600; background: #00dcff; color: #0b0f17;"
        )
        left_col.addWidget(self._lbl_color_preview)
        kbd_lay.addLayout(left_col)

        # Sağ: Hazır Profiller, Parlaklık, Efekt ve Zamanlayıcı
        right_col = QVBoxLayout()
        right_col.setSpacing(8)

        lbl_kbd = QLabel("Klavye RGB Aydınlatması (uniwill:multicolor:kbd_backlight)")
        lbl_kbd.setObjectName("SectionTitle")
        right_col.addWidget(lbl_kbd)

        presets_grid = QGridLayout()
        presets_grid.setSpacing(6)
        for idx, (name, rgb) in enumerate(RGB_PRESETS):
            btn = QPushButton(name)
            btn.setObjectName("PresetChip")
            hex_c = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            btn.setStyleSheet(f"border-left: 5px solid {hex_c}; text-align: left; padding-left: 8px;")
            btn.clicked.connect(lambda _c=False, col=rgb: self._select_preset_color(col))
            presets_grid.addWidget(btn, idx // 3, idx % 3)
        right_col.addLayout(presets_grid)

        br_row = QHBoxLayout()
        self._lbl_brightness = QLabel("Parlaklık: 4 / 4")
        self._slider_brightness = QSlider(Qt.Orientation.Horizontal)
        self._slider_brightness.setRange(0, 4)
        self._slider_brightness.setTickInterval(1)
        self._slider_brightness.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._slider_brightness.valueChanged.connect(self._on_kbd_controls_changed)
        br_row.addWidget(self._lbl_brightness, 1)
        br_row.addWidget(self._slider_brightness, 2)
        right_col.addLayout(br_row)

        eff_row = QHBoxLayout()
        eff_row.addWidget(QLabel("Efekt / Zamanlayıcı:"), 1)
        self._combo_effect = QComboBox()
        for label, key in EFFECT_CHOICES:
            self._combo_effect.addItem(label, key)
        self._combo_effect.currentIndexChanged.connect(self._on_kbd_controls_changed)

        self._combo_auto_off = QComboBox()
        self._combo_auto_off.setToolTip("Belirlenen süre sonunda klavye ışığını otomatik kapat")
        for label, mins in AUTO_OFF_CHOICES:
            self._combo_auto_off.addItem(f"Kapanma: {label}", mins)
        self._combo_auto_off.currentIndexChanged.connect(self._on_kbd_controls_changed)

        eff_row.addWidget(self._combo_effect, 1)
        eff_row.addWidget(self._combo_auto_off, 1)
        right_col.addLayout(eff_row)

        spd_row = QHBoxLayout()
        self._lbl_speed = QLabel("Efekt Hızı: 5 / 10")
        self._slider_speed = QSlider(Qt.Orientation.Horizontal)
        self._slider_speed.setRange(1, 10)
        self._slider_speed.valueChanged.connect(self._on_kbd_controls_changed)
        spd_row.addWidget(self._lbl_speed, 1)
        spd_row.addWidget(self._slider_speed, 2)
        right_col.addLayout(spd_row)

        int_row = QHBoxLayout()
        self._lbl_interval = QLabel("EC Güncelleme Aralığı: 150 ms (~6.7 Hz)")
        self._slider_interval = QSlider(Qt.Orientation.Horizontal)
        self._slider_interval.setRange(MIN_EFFECT_INTERVAL_MS, MAX_EFFECT_INTERVAL_MS)
        self._slider_interval.setSingleStep(10)
        self._slider_interval.valueChanged.connect(self._on_kbd_controls_changed)
        int_row.addWidget(self._lbl_interval, 1)
        int_row.addWidget(self._slider_interval, 2)
        right_col.addLayout(int_row)

        ec_note = QLabel(
            "EC Koruma: Efektler 100–200 ms (5–10 Hz) ile sınırlıdır, uykuda otomatik durur "
            "ve önce multi_intensity sonra brightness sırasıyla yazılır."
        )
        ec_note.setObjectName("MutedNote")
        ec_note.setWordWrap(True)
        right_col.addWidget(ec_note)

        kbd_lay.addLayout(right_col, 1)
        lay.addWidget(kbd_card)

        # Durum LED'i (Deneysel)
        st_card = QFrame()
        st_card.setObjectName("GlassCard")
        st_lay = QVBoxLayout(st_card)
        st_lay.setContentsMargins(16, 10, 16, 12)
        st_lay.setSpacing(6)

        st_top = QHBoxLayout()
        st_title = QLabel("Durum LED'i — Deneysel (uniwill:multicolor:status)")
        st_title.setObjectName("SectionTitle")
        self._chk_status_exp = QCheckBox("Kontrolü Etkinleştir")
        self._chk_status_exp.toggled.connect(self._on_status_exp_toggled)
        st_top.addWidget(st_title)
        st_top.addStretch()
        st_top.addWidget(self._chk_status_exp)
        st_lay.addLayout(st_top)

        st_info = QLabel(
            "X7T-5070 kasasında harici ışık şeridi (lightbar) bulunmadığı için bu kanal varsayılan kapalıdır."
        )
        st_info.setObjectName("MutedNote")
        st_info.setWordWrap(True)
        st_lay.addWidget(st_info)

        self._status_controls_wrap = QWidget()
        sc_lay = QHBoxLayout(self._status_controls_wrap)
        sc_lay.setContentsMargins(0, 2, 0, 0)
        sc_lay.setSpacing(8)

        self._lbl_status_br = QLabel("Parlaklık: 0 / 200")
        self._slider_status_br = QSlider(Qt.Orientation.Horizontal)
        self._slider_status_br.setRange(0, 200)
        self._slider_status_br.valueChanged.connect(self._on_status_led_changed)

        btn_sync_kbd = QPushButton("Durum LED'ine Uygula")
        btn_sync_kbd.setToolTip("Aktif klavye RGB rengini Durum LED'ine (uniwill:multicolor:status) uygula")
        btn_sync_kbd.clicked.connect(self._sync_status_to_kbd_color)
        btn_off_status = QPushButton("Durum LED'ini Kapat")
        btn_off_status.setToolTip("Durum LED'i parlaklığını 0 yap")
        btn_off_status.clicked.connect(lambda: self._slider_status_br.setValue(0))

        sc_lay.addWidget(self._lbl_status_br)
        sc_lay.addWidget(self._slider_status_br, 1)
        sc_lay.addWidget(btn_sync_kbd)
        sc_lay.addWidget(btn_off_status)
        st_lay.addWidget(self._status_controls_wrap)

        lay.addWidget(st_card)
        lay.addStretch()
        return page

    # ── Sekme 3: Pil Koruması, Güç Profili, Panel & Donanım Anahtarları ──────
    def _build_power_battery_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(4, 8, 4, 6)
        lay.setSpacing(10)

        # 1. Pil Koruması Kartı
        bat_card = QFrame()
        bat_card.setObjectName("GlassCard")
        b_lay = QVBoxLayout(bat_card)
        b_lay.setContentsMargins(16, 12, 16, 12)
        b_lay.setSpacing(8)

        b_title = QLabel("Pil Koruma Modu (/sys/class/power_supply/BAT0/charge_types)")
        b_title.setObjectName("SectionTitle")
        b_lay.addWidget(b_title)

        self._bat_btn_group = QButtonGroup(self)
        self._bat_btn_group.setExclusive(True)
        self._bat_buttons: dict[str, QPushButton] = {}

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        for label, mode, tooltip in BATTERY_MODES:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setToolTip(tooltip)
            btn.setMinimumHeight(36)
            btn.clicked.connect(lambda _c=False, m=mode: self._set_charge_type(m))
            self._bat_btn_group.addButton(btn)
            self._bat_buttons[mode] = btn
            btn_row.addWidget(btn)
        b_lay.addLayout(btn_row)
        lay.addWidget(bat_card)

        # 2. Güç Profili & Panel Yenileme Hızı / GPU Modu Kartı
        pwr_card = QFrame()
        pwr_card.setObjectName("GlassCard")
        p_lay = QVBoxLayout(pwr_card)
        p_lay.setContentsMargins(16, 12, 16, 12)
        p_lay.setSpacing(8)

        p_title = QLabel("Güç Profili, Panel Yenileme Hızı & GPU Modu")
        p_title.setObjectName("SectionTitle")
        p_lay.addWidget(p_title)

        # Yazılımsal Linux Güç Profili (powerprofilesctl veya platform_profile)
        self._os_pwr_group = QButtonGroup(self)
        self._os_pwr_group.setExclusive(True)
        self._os_pwr_buttons: dict[str, QPushButton] = {}

        os_pwr_row = QHBoxLayout()
        os_pwr_row.setSpacing(8)
        for label, key in OS_POWER_PROFILES:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setMinimumHeight(34)
            btn.clicked.connect(lambda _c=False, p=key: self._set_os_power_profile(p))
            self._os_pwr_group.addButton(btn)
            self._os_pwr_buttons[key] = btn
            os_pwr_row.addWidget(btn)
        p_lay.addLayout(os_pwr_row)

        self._platform_profile_container = QHBoxLayout()
        p_lay.addLayout(self._platform_profile_container)

        # Panel Yenileme Hızı + GPU Modu + UEFI Kısayolu
        disp_row = QHBoxLayout()
        disp_row.setSpacing(8)
        self._lbl_epp_gpu_limit = QLabel("CPU EPP: —  |  GPU Tavan: —")
        self._lbl_epp_gpu_limit.setStyleSheet("font-weight: 600; color: #7dd3fc;")
        disp_row.addWidget(self._lbl_epp_gpu_limit, 1)

        self._btn_hz_60 = QPushButton("60 Hz")
        self._btn_hz_60.setCheckable(True)
        self._btn_hz_60.setToolTip("KDE Plasma 6 (kscreen-doctor) ile dahili paneli 60 Hz yap")
        self._btn_hz_60.clicked.connect(lambda: self._set_panel_hz(60))

        self._btn_hz_180 = QPushButton("180 Hz")
        self._btn_hz_180.setCheckable(True)
        self._btn_hz_180.setToolTip("KDE Plasma 6 (kscreen-doctor) ile dahili paneli 180 Hz yap")
        self._btn_hz_180.clicked.connect(lambda: self._set_panel_hz(180))

        self._btn_uefi_mux = QPushButton("MUX İçin UEFI'ye Başlat")
        self._btn_uefi_mux.setToolTip("dGPU Only / Hybrid değişimi için güvenli şekilde UEFI/BIOS kurulumuna yeniden başlat")
        self._btn_uefi_mux.clicked.connect(self._confirm_reboot_uefi)

        disp_row.addWidget(self._btn_hz_60)
        disp_row.addWidget(self._btn_hz_180)
        disp_row.addWidget(self._btn_uefi_mux)
        p_lay.addLayout(disp_row)

        self._lbl_power_info = QLabel("Güç profili durumu kontrol ediliyor...")
        self._lbl_power_info.setWordWrap(True)
        self._lbl_power_info.setObjectName("MutedNote")
        p_lay.addWidget(self._lbl_power_info)
        lay.addWidget(pwr_card)

        # 3. Güvenli Donanım Anahtarları (uniwill-laptop sysfs)
        self._opt_card = QFrame()
        self._opt_card.setObjectName("GlassCard")
        o_lay = QVBoxLayout(self._opt_card)
        o_lay.setContentsMargins(16, 12, 16, 12)
        o_lay.setSpacing(6)

        o_title = QLabel("Donanım Hızlı Anahtarları (uniwill-laptop sysfs)")
        o_title.setObjectName("SectionTitle")
        o_lay.addWidget(o_title)

        sw_grid = QGridLayout()
        sw_grid.setSpacing(8)
        self._chk_fn_lock = QCheckBox("Fn Tuş Kilidi (fn_lock)")
        self._chk_fn_lock.toggled.connect(lambda v: self._toggle_optional_switch("fn_lock", v))

        self._chk_super_key = QCheckBox("Windows / Super Tuşu Etkin (super_key_enable)")
        self._chk_super_key.toggled.connect(lambda v: self._toggle_optional_switch("super_key_enable", v))

        self._chk_usb_share = QCheckBox("USB Akıllı Şarj (usb_powershare_high)")
        self._chk_usb_share.setToolTip("Bilgisayar kapalıyken USB portlarına güç verir (AC Recover ile aynı anda açılmaz)")
        self._chk_usb_share.toggled.connect(lambda v: self._toggle_optional_switch("usb_powershare_high", v))

        self._chk_ac_boot = QCheckBox("AC ile Otomatik Açılış (ac_auto_boot)")
        self._chk_ac_boot.setToolTip("Şarj adaptörü takılınca otomatik açılır (USB Akıllı Şarj ile aynı anda açılmaz)")
        self._chk_ac_boot.toggled.connect(lambda v: self._toggle_optional_switch("ac_auto_boot", v))

        sw_grid.addWidget(self._chk_fn_lock, 0, 0)
        sw_grid.addWidget(self._chk_super_key, 0, 1)
        sw_grid.addWidget(self._chk_usb_share, 1, 0)
        sw_grid.addWidget(self._chk_ac_boot, 1, 1)
        o_lay.addLayout(sw_grid)
        lay.addWidget(self._opt_card)

        lay.addStretch()
        return page

    # ── Sistem Tepsisi ───────────────────────────────────────────────────────
    def _setup_tray(self) -> None:
        self._tray = SlayerTrayIcon(self)
        self._tray.toggle_window_requested.connect(self._toggle_visibility)
        self._tray.charge_mode_requested.connect(self._set_charge_type)
        self._tray.kbd_brightness_requested.connect(self._slider_brightness.setValue)
        self._tray.quit_requested.connect(self._quit_app)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()

    def _toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _quit_app(self) -> None:
        self._force_quit = True
        self._effect_engine.stop()
        self._sleep_monitor.stop()
        self._auto_off_timer.stop()
        self._tray.hide()
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._force_quit and self._config.minimize_to_tray and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            self._tray.showMessage(
                __app_name__,
                "Uygulama sistem tepsisinde çalışmaya devam ediyor.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
            return
        self._effect_engine.stop()
        self._sleep_monitor.stop()
        self._auto_off_timer.stop()
        super().closeEvent(event)

    # ── İlk Durum ve Etkileşimler ────────────────────────────────────────────
    def _apply_initial_state(self) -> None:
        r, g, b = self._config.keyboard.color
        self._color_wheel.set_rgb(r, g, b)

        self._slider_brightness.blockSignals(True)
        self._slider_brightness.setValue(self._config.keyboard.brightness)
        self._slider_brightness.blockSignals(False)

        eff_idx = max(0, self._combo_effect.findData(self._config.keyboard.effect))
        self._combo_effect.blockSignals(True)
        self._combo_effect.setCurrentIndex(eff_idx)
        self._combo_effect.blockSignals(False)

        ao_idx = max(0, self._combo_auto_off.findData(self._config.keyboard.auto_off_minutes))
        self._combo_auto_off.blockSignals(True)
        self._combo_auto_off.setCurrentIndex(ao_idx)
        self._combo_auto_off.blockSignals(False)

        self._slider_speed.blockSignals(True)
        self._slider_speed.setValue(self._config.keyboard.effect_speed)
        self._slider_speed.blockSignals(False)

        self._slider_interval.blockSignals(True)
        self._slider_interval.setValue(self._config.keyboard.effect_interval_ms)
        self._slider_interval.blockSignals(False)

        self._update_kbd_labels()
        self._apply_keyboard_engine()
        self._restart_auto_off_timer()

        # Durum LED'i (Deneysel)
        st_state = self._backend.read_status_led()
        self._slider_status_br.setRange(0, max(1, st_state.max_brightness))
        self._chk_status_exp.blockSignals(True)
        self._chk_status_exp.setChecked(self._config.status_led.experimental_enabled)
        self._chk_status_exp.blockSignals(False)
        self._slider_status_br.blockSignals(True)
        self._slider_status_br.setValue(min(self._config.status_led.brightness, max(1, st_state.max_brightness)))
        self._slider_status_br.blockSignals(False)
        self._status_controls_wrap.setEnabled(self._config.status_led.experimental_enabled)
        self._lbl_status_br.setText(f"Parlaklık: {self._slider_status_br.value()} / {self._slider_status_br.maximum()}")

        # Pil modu
        active_bat, _avail = self._backend.read_charge_type()
        target_bat = active_bat if active_bat in self._bat_buttons else self._config.battery_charge_type
        if target_bat in self._bat_buttons:
            self._bat_buttons[target_bat].setChecked(True)

        # Güvenli donanım anahtarları
        switches = [
            ("fn_lock", self._chk_fn_lock),
            ("super_key_enable", self._chk_super_key),
            ("usb_powershare_high", self._chk_usb_share),
            ("ac_auto_boot", self._chk_ac_boot),
        ]
        any_visible = False
        for attr_name, chk in switches:
            val = self._backend.read_optional_switch(attr_name)
            chk.setVisible(val is not None)
            if val is not None:
                any_visible = True
                chk.blockSignals(True)
                chk.setChecked(val)
                chk.blockSignals(False)
        self._opt_card.setVisible(any_visible)

    def _update_kbd_labels(self) -> None:
        br = self._slider_brightness.value()
        spd = self._slider_speed.value()
        iv = self._slider_interval.value()
        hz = 1000.0 / max(1, iv)
        self._lbl_brightness.setText(f"Parlaklık: {br} / 4" + (" (Kapalı)" if br == 0 else ""))
        self._lbl_speed.setText(f"Efekt Hızı: {spd} / 10")
        self._lbl_interval.setText(f"EC Güncelleme Aralığı: {iv} ms (~{hz:.1f} Hz)")

    def _restart_auto_off_timer(self) -> None:
        mins = self._config.keyboard.auto_off_minutes
        if mins > 0 and self._config.keyboard.brightness > 0:
            self._auto_off_timer.start(mins * 60 * 1000)
        else:
            self._auto_off_timer.stop()

    def _on_kbd_auto_off_triggered(self) -> None:
        if self._slider_brightness.value() > 0:
            self._slider_brightness.setValue(0)
            self._show_status("Zamanlayıcı süresi doldu — klavye aydınlatması kapatıldı.")

    def _on_wheel_changed(self, r: int, g: int, b: int) -> None:
        self._config.keyboard.color = [r, g, b]
        self._apply_keyboard_engine()
        self._restart_auto_off_timer()
        save_config(self._config)

    def _select_preset_color(self, rgb: tuple[int, int, int]) -> None:
        self._color_wheel.set_rgb(*rgb)
        self._config.keyboard.color = [rgb[0], rgb[1], rgb[2]]
        self._apply_keyboard_engine()
        self._restart_auto_off_timer()
        save_config(self._config)

    def _on_kbd_controls_changed(self) -> None:
        self._config.keyboard.brightness = self._slider_brightness.value()
        self._config.keyboard.effect = str(self._combo_effect.currentData() or "static")
        self._config.keyboard.auto_off_minutes = int(self._combo_auto_off.currentData() or 0)
        self._config.keyboard.effect_speed = self._slider_speed.value()
        self._config.keyboard.effect_interval_ms = self._slider_interval.value()
        self._update_kbd_labels()
        self._apply_keyboard_engine()
        self._restart_auto_off_timer()
        save_config(self._config)

    def _apply_keyboard_engine(self) -> None:
        r, g, b = self._config.keyboard.color
        self._effect_engine.configure(
            effect=self._config.keyboard.effect,
            rgb=(r, g, b),
            brightness=self._config.keyboard.brightness,
            interval_ms=self._config.keyboard.effect_interval_ms,
            speed=self._config.keyboard.effect_speed,
        )

    def _on_effect_color_updated(self, r: int, g: int, b: int, brightness: int) -> None:
        r50, g50, b50 = rgb255_to_intensity((r, g, b), KBD_MAX_INTENSITY)
        hex_c = f"#{r:02X}{g:02X}{b:02X}"
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        fg = "#0b0f17" if luma > 135 else "#f8fafc"
        self._lbl_color_preview.setText(f"{hex_c}  •  EC(0-50): {r50} {g50} {b50}  •  B:{brightness}")
        self._lbl_color_preview.setStyleSheet(
            f"border-radius: 8px; padding: 2px 8px; font-weight: 600; background: {hex_c}; color: {fg};"
        )

    def _on_status_exp_toggled(self, enabled: bool) -> None:
        self._config.status_led.experimental_enabled = enabled
        self._status_controls_wrap.setEnabled(enabled)
        save_config(self._config)
        if not enabled:
            self._show_status("Durum LED'i (Deneysel) kontrolü devre dışı bırakıldı.")
        else:
            self._on_status_led_changed()

    def _on_status_led_changed(self) -> None:
        br = self._slider_status_br.value()
        self._lbl_status_br.setText(f"Parlaklık: {br} / {self._slider_status_br.maximum()}")
        if not self._config.status_led.experimental_enabled:
            return
        self._config.status_led.brightness = br
        r, g, b = self._config.status_led.color
        ok, msg = self._backend.write_status_led((r, g, b), br)
        save_config(self._config)
        self._show_status(msg if ok else f"Durum LED hatası: {msg}")

    def _sync_status_to_kbd_color(self) -> None:
        self._config.status_led.color = list(self._config.keyboard.color)
        if self._slider_status_br.value() == 0:
            self._slider_status_br.setValue(self._slider_status_br.maximum())
        else:
            self._on_status_led_changed()

    def _set_charge_type(self, mode: str) -> None:
        ok, msg = self._backend.write_charge_type(mode)
        if ok:
            self._config.battery_charge_type = mode
            save_config(self._config)
            if mode in self._bat_buttons:
                self._bat_buttons[mode].setChecked(True)
            self._show_status(f"Pil koruma modu güncellendi: {mode}")
        else:
            self._show_status(f"Pil modu değiştirilemedi: {msg}")

    def _set_os_power_profile(self, profile: str) -> None:
        ok, msg = self._backend.write_os_power_profile(profile)
        self._show_status(msg)
        if ok:
            self._refresh_telemetry()

    def _set_panel_hz(self, hz: int) -> None:
        ok, msg = self._backend.write_panel_refresh_rate(hz)
        self._show_status(msg)
        if ok:
            self._refresh_telemetry()

    def _confirm_reboot_uefi(self) -> None:
        reply = QMessageBox.question(
            self,
            "UEFI / BIOS Kurulumuna Yeniden Başlat",
            "dGPU Only / Hybrid (MUX Switch) değişimi donanım güvenliği için UEFI/BIOS üzerinden "
            "yapılmalıdır.\n\nBilgisayarı doğrudan UEFI/BIOS kurulumuna yeniden başlatmak istiyor musunuz?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            _ok, msg = self._backend.reboot_to_uefi()
            self._show_status(msg)

    def _toggle_optional_switch(self, attr_name: str, enabled: bool) -> None:
        # uniwill-laptop kuralı: ac_auto_boot ve usb_powershare_high aynı anda etkinleştirilemez
        if enabled and attr_name == "usb_powershare_high" and self._chk_ac_boot.isChecked():
            self._backend.write_optional_switch("ac_auto_boot", False)
            self._chk_ac_boot.blockSignals(True)
            self._chk_ac_boot.setChecked(False)
            self._chk_ac_boot.blockSignals(False)
        elif enabled and attr_name == "ac_auto_boot" and self._chk_usb_share.isChecked():
            self._backend.write_optional_switch("usb_powershare_high", False)
            self._chk_usb_share.blockSignals(True)
            self._chk_usb_share.setChecked(False)
            self._chk_usb_share.blockSignals(False)

        ok, msg = self._backend.write_optional_switch(attr_name, enabled)
        self._show_status(f"{attr_name} = {int(enabled)}" if ok else msg)

    def _set_platform_profile(self, profile: str) -> None:
        ok, msg = self._backend.write_platform_profile(profile)
        self._show_status(f"Güç profili: {profile}" if ok else msg)
        self._refresh_telemetry()

    def _refresh_telemetry(self) -> None:
        snap: TelemetrySnapshot = self._backend.read_telemetry()

        # CPU
        if snap.cpu_temp_c is not None:
            col = "#f87171" if snap.cpu_temp_c >= 85 else ("#fbbf24" if snap.cpu_temp_c >= 72 else "#58d5ff")
            u_txt = f"Kullanım: %{snap.cpu_util_pct}" if snap.cpu_util_pct is not None else "uniwill hwmon"
            self._card_cpu.set_data(f"{snap.cpu_temp_c:.1f} °C", u_txt, col)
        else:
            self._card_cpu.set_data("—", "EC sensörü okunamadı")

        # GPU
        gpu_t = snap.gpu_temp_nv_c if snap.gpu_temp_nv_c is not None else snap.gpu_temp_ec_c
        if gpu_t is not None:
            col = "#f87171" if gpu_t >= 82 else ("#fbbf24" if gpu_t >= 70 else "#4ade80")
            clk = f"{snap.gpu_clock_gr_mhz} MHz" if snap.gpu_clock_gr_mhz else ""
            util = f"%{snap.gpu_util_pct}" if snap.gpu_util_pct is not None else ""
            sub = " • ".join(x for x in (util, clk) if x) or "RTX 5070"
            self._card_gpu.set_data(f"{gpu_t:.1f} °C", sub, col)
        else:
            self._card_gpu.set_data("—", "GPU uyuyor veya nvidia-smi yok")

        # GPU Güç
        if snap.gpu_power_draw_w is not None:
            lim = snap.gpu_power_limit_w or snap.gpu_power_max_w
            sub = f"Tavan: {lim:.0f} W (Max {snap.gpu_power_max_w:.0f} W)" if (lim and snap.gpu_power_max_w) else "nvidia-smi"
            self._card_gpu_pwr.set_data(f"{snap.gpu_power_draw_w:.1f} W", sub, "#c084fc")
        elif snap.gpu_power_max_w is not None:
            self._card_gpu_pwr.set_data(f"Max {snap.gpu_power_max_w:.0f} W", f"Varsayılan: {snap.gpu_power_default_w or 0:.0f} W", "#c084fc")
        else:
            self._card_gpu_pwr.set_data("—", "nvidia-smi yok")

        # RAM & NVMe SSD
        ram_txt = f"%{snap.ram_util_pct}" if snap.ram_util_pct is not None else "—"
        ssd_txt = f"SSD: {snap.ssd_temp_c:.0f}°C" if snap.ssd_temp_c is not None else "SSD: —"
        gb_txt = f"{snap.ram_used_gb:.1f}/{snap.ram_total_gb:.0f} GB" if (snap.ram_used_gb and snap.ram_total_gb) else ""
        self._card_ram_ssd.set_data(ram_txt, " • ".join(x for x in (gb_txt, ssd_txt) if x), "#38bdf8")

        # Fanlar
        self._card_fan1.set_data(
            f"{snap.fan_main_rpm} RPM" if snap.fan_main_rpm is not None else "—",
            "Main Fan (CPU)",
            "#38bdf8",
        )
        self._card_fan2.set_data(
            f"{snap.fan_secondary_rpm} RPM" if snap.fan_secondary_rpm is not None else "—",
            "Secondary Fan (GPU)",
            "#38bdf8",
        )

        # Pil
        active_mode, _ = self._backend.read_charge_type()
        bat_pct = f"%{snap.battery_capacity_pct}" if snap.battery_capacity_pct is not None else "—"
        cur_txt = f"{snap.battery_current_ma:.0f} mA" if snap.battery_current_ma is not None else ""
        bat_sub = " • ".join(x for x in (active_mode or "", cur_txt) if x)
        self._card_bat.set_data(bat_pct, bat_sub or "BAT0", "#4ade80")

        # GPU Modu & Panel
        hz_txt = f"{snap.panel_refresh_hz} Hz" if snap.panel_refresh_hz else "Panel: —"
        self._card_gpu_mode.set_data(hz_txt, snap.gpu_mode_detected, "#fbbf24")
        self._btn_hz_60.setChecked(snap.panel_refresh_hz == 60)
        self._btn_hz_180.setChecked(snap.panel_refresh_hz == 180)

        # Yazılımsal Güç Profili buton durumu
        if snap.os_power_profile in self._os_pwr_buttons:
            self._os_pwr_buttons[snap.os_power_profile].setChecked(True)

        epp = snap.cpu_epp or "bilinmiyor"
        gpu_lim_txt = (
            f"{snap.gpu_power_limit_w:.0f} W"
            if snap.gpu_power_limit_w is not None
            else (f"Max {snap.gpu_power_max_w:.0f} W" if snap.gpu_power_max_w is not None else "N/A")
        )
        self._lbl_epp_gpu_limit.setText(f"CPU EPP: {epp}  |  GPU Tavan: {gpu_lim_txt}  |  {snap.gpu_mode_detected}")

        if snap.platform_profile and snap.platform_profile_choices:
            self._lbl_power_info.setText(f"ACPI platform_profile aktif: {snap.platform_profile}")
            self._rebuild_platform_profile_buttons(snap.platform_profile, snap.platform_profile_choices)
        else:
            self._lbl_power_info.setText(
                "Yazılımsal mod geçişi KDE powerprofilesctl ile güvenli şekilde çalışır. "
                "Donanımsal EC watt/fan geçişi için klavyedeki fiziksel mod tuşunu kullanabilirsiniz."
            )

        self._lbl_dash_power_summary.setText(
            f"Sistem Profili: {snap.os_power_profile or '—'}   •   CPU EPP: {epp}   •   "
            f"GPU Tavan: {gpu_lim_txt}   •   Pil Profili: {active_mode or self._config.battery_charge_type}   •   "
            f"Klavye Efekt: {self._config.keyboard.effect} ({self._config.keyboard.effect_interval_ms} ms)"
        )

    def _rebuild_platform_profile_buttons(self, active: str, choices: list[str]) -> None:
        while self._platform_profile_container.count():
            item = self._platform_profile_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for ch in choices:
            btn = QPushButton(ch)
            btn.setCheckable(True)
            btn.setChecked(ch == active)
            btn.clicked.connect(lambda _c=False, p=ch: self._set_platform_profile(p))
            self._platform_profile_container.addWidget(btn)
        self._platform_profile_container.addStretch()

    def _show_status(self, message: str) -> None:
        self._status_bar.showMessage(message, 4500)
