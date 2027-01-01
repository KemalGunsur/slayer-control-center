"""Slayer Control Center ana penceresi (PySide6 / Qt6)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, QTimer, Signal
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
    FACTORY_PROFILES,
    GPU_BASE_TGP_W,
    MAX_CPU_PL1_W,
    MAX_CPU_PL2_W,
    MAX_CTGP_OFFSET,
    MAX_EFFECT_INTERVAL_MS,
    MIN_CPU_PL_W,
    MIN_CTGP_OFFSET,
    MIN_EFFECT_INTERVAL_MS,
    PLATFORM_PROFILE_TO_MODE,
    save_config,
)
from ..effects import RgbEffectEngine
from ..hardware import HardwareBackend, KBD_MAX_INTENSITY, TelemetrySnapshot, rgb255_to_intensity
from ..idle_monitor import IdleLightController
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

PERF_MODE_BUTTONS: list[tuple[str, str, str]] = [
    ("Ofis / Yeşil", "office", "Donanım platform_profile=low-power (EC 0x0751=0xA0) • CPU 45/45 W • GPU ~50 W"),
    ("Oyun / Mavi", "gaming", "Donanım platform_profile=balanced (EC 0x0751=0x00) • CPU 75/85 W • Dynamic Boost"),
    ("Extreme / Mor", "extreme", "Donanım platform_profile=performance (EC 0x0751=0x10) • CPU 130/140 W • Dynamic Boost"),
    ("Özel Mod", "custom", "Fabrika Extreme tavanı içinde özel CPU PL1/PL2 ve cTGP ofseti"),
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


class TelemetryWorker(QThread):
    """Telemetri okumalarını (sysfs, nvidia-smi, powerprofilesctl) GUI thread'ini bloklamadan yapar."""

    snapshot_ready = Signal(object, object)  # TelemetrySnapshot, active_charge_type

    def __init__(self, backend: HardwareBackend, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backend = backend

    def run(self) -> None:
        snap = self._backend.read_telemetry()
        active_mode, _ = self._backend.read_charge_type()
        self.snapshot_ready.emit(snap, active_mode)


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

        self._brightness_before_idle: int | None = None
        self._idle_controller = IdleLightController(self)
        self._idle_controller.idle_timeout_reached.connect(self._on_kbd_idle_dim)
        self._idle_controller.activity_resumed.connect(self._on_kbd_idle_resume)

        # Renk çarkı sürüklenirken diske aşırı yazımı önlemek için debounced kayıt
        self._save_debounce_timer = QTimer(self)
        self._save_debounce_timer.setSingleShot(True)
        self._save_debounce_timer.setInterval(400)
        self._save_debounce_timer.timeout.connect(lambda: save_config(self._config))

        self._status_bar = QStatusBar(self)
        self.setStatusBar(self._status_bar)

        self._build_ui()
        self._setup_tray()
        self._apply_initial_state()

        self._panel_refresh_hz: int | None = None
        self._telemetry_worker: TelemetryWorker | None = None
        self._refresh_panel_refresh_once()

        self._telemetry_timer = QTimer(self)
        self._telemetry_timer.setInterval(2500)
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

        # 2. Fabrika Güç Profilleri, Özel Mod & Panel Yenileme Hızı Kartı
        pwr_card = QFrame()
        pwr_card.setObjectName("GlassCard")
        p_lay = QVBoxLayout(pwr_card)
        p_lay.setContentsMargins(16, 12, 16, 12)
        p_lay.setSpacing(8)

        p_title = QLabel("Donanım Performans Modu (EC 0x0751), Panel & GPU Modu")
        p_title.setObjectName("SectionTitle")
        p_lay.addWidget(p_title)

        self._perf_btn_group = QButtonGroup(self)
        self._perf_btn_group.setExclusive(True)
        self._perf_buttons: dict[str, QPushButton] = {}

        perf_row = QHBoxLayout()
        perf_row.setSpacing(8)
        for label, key, tip in PERF_MODE_BUTTONS:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setToolTip(tip)
            btn.setMinimumHeight(34)
            btn.clicked.connect(lambda _c=False, m=key: self._select_perf_mode(m))
            self._perf_btn_group.addButton(btn)
            self._perf_buttons[key] = btn
            perf_row.addWidget(btn)
        p_lay.addLayout(perf_row)

        # Özel Mod (Kilitli Güvenlik Sınırları: PL1 <= 130W, PL2 <= 140W, GPU 50-115W)
        self._custom_perf_wrap = QWidget()
        cp_lay = QGridLayout(self._custom_perf_wrap)
        cp_lay.setContentsMargins(0, 4, 0, 2)
        cp_lay.setSpacing(6)

        self._lbl_pl1 = QLabel("CPU PL1: 75 W")
        self._slider_pl1 = QSlider(Qt.Orientation.Horizontal)
        self._slider_pl1.setRange(MIN_CPU_PL_W, MAX_CPU_PL1_W)
        self._slider_pl1.valueChanged.connect(self._on_custom_sliders_changed)

        self._lbl_pl2 = QLabel("CPU PL2: 85 W")
        self._slider_pl2 = QSlider(Qt.Orientation.Horizontal)
        self._slider_pl2.setRange(MIN_CPU_PL_W, MAX_CPU_PL2_W)
        self._slider_pl2.valueChanged.connect(self._on_custom_sliders_changed)

        self._lbl_ctgp = QLabel("GPU TGP: 100 W (+50)")
        self._slider_ctgp = QSlider(Qt.Orientation.Horizontal)
        self._slider_ctgp.setRange(MIN_CTGP_OFFSET, MAX_CTGP_OFFSET)
        self._slider_ctgp.valueChanged.connect(self._on_custom_sliders_changed)

        btn_apply_custom = QPushButton("Özel Ayarları Uygula")
        btn_apply_custom.clicked.connect(self._apply_custom_perf)

        cp_lay.addWidget(self._lbl_pl1, 0, 0)
        cp_lay.addWidget(self._slider_pl1, 0, 1)
        cp_lay.addWidget(self._lbl_pl2, 0, 2)
        cp_lay.addWidget(self._slider_pl2, 0, 3)
        cp_lay.addWidget(self._lbl_ctgp, 1, 0)
        cp_lay.addWidget(self._slider_ctgp, 1, 1, 1, 2)
        cp_lay.addWidget(btn_apply_custom, 1, 3)
        p_lay.addWidget(self._custom_perf_wrap)

        # Canlı RAPL / GPU Tavan / GPU Modu bilgisi (ayrı satır, wordWrap açık — çakışma yok)
        self._lbl_epp_gpu_limit = QLabel("CPU PL1/PL2: —  |  GPU Tavan: —")
        self._lbl_epp_gpu_limit.setWordWrap(True)
        self._lbl_epp_gpu_limit.setStyleSheet("font-weight: 600; color: #7dd3fc;")
        p_lay.addWidget(self._lbl_epp_gpu_limit)

        # Panel Yenileme Hızı + UEFI MUX Kısayolu (kendi satırında ferah düzen)
        disp_row = QHBoxLayout()
        disp_row.setSpacing(8)
        disp_row.addWidget(QLabel("Panel Hızı:"))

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
        disp_row.addStretch()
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

        self._chk_touchpad_toggle = QCheckBox("Dokunmatik Yüzey Kısayolu (touchpad_toggle_enable)")
        self._chk_touchpad_toggle.setToolTip("Klavyeden dokunmatik yüzeyi açma/kapatma kısayolunu etkinleştir")
        self._chk_touchpad_toggle.toggled.connect(lambda v: self._toggle_optional_switch("touchpad_toggle_enable", v))

        self._usb_c_row_wrap = QWidget()
        usbc_lay = QHBoxLayout(self._usb_c_row_wrap)
        usbc_lay.setContentsMargins(0, 0, 0, 0)
        usbc_lay.setSpacing(6)
        usbc_lay.addWidget(QLabel("Type-C Güç Önceliği:"))
        self._combo_usb_c = QComboBox()
        self._combo_usb_c.addItem("Şarj Önceliği (charging)", "charging")
        self._combo_usb_c.addItem("Performans Önceliği (performance)", "performance")
        self._combo_usb_c.currentIndexChanged.connect(self._on_usb_c_priority_changed)
        usbc_lay.addWidget(self._combo_usb_c, 1)

        sw_grid.addWidget(self._chk_fn_lock, 0, 0)
        sw_grid.addWidget(self._chk_super_key, 0, 1)
        sw_grid.addWidget(self._chk_usb_share, 1, 0)
        sw_grid.addWidget(self._chk_ac_boot, 1, 1)
        sw_grid.addWidget(self._chk_touchpad_toggle, 2, 0)
        sw_grid.addWidget(self._usb_c_row_wrap, 2, 1)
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
        if self._save_debounce_timer.isActive():
            self._save_debounce_timer.stop()
            save_config(self._config)
        self._effect_engine.stop()
        self._sleep_monitor.stop()
        self._idle_controller.stop()
        self._tray.hide()
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._save_debounce_timer.isActive():
            self._save_debounce_timer.stop()
            save_config(self._config)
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
        self._idle_controller.stop()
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

        # Fabrika / Özel Performans Modu
        self._sync_perf_ui_from_config()

        # Güvenli donanım anahtarları
        switches = [
            ("fn_lock", self._chk_fn_lock),
            ("super_key_enable", self._chk_super_key),
            ("touchpad_toggle_enable", self._chk_touchpad_toggle),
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

        usbc_val = self._backend.read_usb_c_power_priority()
        self._usb_c_row_wrap.setVisible(usbc_val is not None)
        if usbc_val is not None:
            any_visible = True
            idx = max(0, self._combo_usb_c.findData(usbc_val))
            self._combo_usb_c.blockSignals(True)
            self._combo_usb_c.setCurrentIndex(idx)
            self._combo_usb_c.blockSignals(False)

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
        self._brightness_before_idle = None
        self._idle_controller.reset_dimmed()
        mins = self._config.keyboard.auto_off_minutes
        self._idle_controller.set_timeout_minutes(mins if self._config.keyboard.brightness > 0 else 0)

    def _on_kbd_idle_dim(self) -> None:
        if self._config.keyboard.brightness <= 0:
            return
        self._brightness_before_idle = self._config.keyboard.brightness
        r, g, b = self._config.keyboard.color
        self._effect_engine.configure(
            effect=self._config.keyboard.effect,
            rgb=(r, g, b),
            brightness=0,
            interval_ms=self._config.keyboard.effect_interval_ms,
            speed=self._config.keyboard.effect_speed,
        )
        self._show_status("Boşta kalma süresi doldu — klavye ışığı geçici olarak kapatıldı.")

    def _on_kbd_idle_resume(self) -> None:
        if self._brightness_before_idle is None:
            return
        restore_b = self._brightness_before_idle
        self._brightness_before_idle = None
        r, g, b = self._config.keyboard.color
        self._effect_engine.configure(
            effect=self._config.keyboard.effect,
            rgb=(r, g, b),
            brightness=restore_b,
            interval_ms=self._config.keyboard.effect_interval_ms,
            speed=self._config.keyboard.effect_speed,
        )
        self._show_status("Etkinlik algılandı — klavye aydınlatması geri açıldı.")

    def _switch_to_static_if_rainbow(self) -> bool:
        """Gökkuşağı modundayken tek renk seçilirse otomatik Sabit Renk moduna geçer."""
        if self._config.keyboard.effect != "rainbow":
            return False
        self._config.keyboard.effect = "static"
        static_idx = max(0, self._combo_effect.findData("static"))
        self._combo_effect.blockSignals(True)
        self._combo_effect.setCurrentIndex(static_idx)
        self._combo_effect.blockSignals(False)
        return True

    def _on_wheel_changed(self, r: int, g: int, b: int) -> None:
        self._config.keyboard.color = [r, g, b]
        if self._switch_to_static_if_rainbow():
            self._apply_keyboard_engine()
        else:
            # Nefes Alma / Dalga modlarında efekti bozmadan temel rengi güncelle
            self._effect_engine.update_base_color((r, g, b))
        self._restart_auto_off_timer()
        self._save_debounce_timer.start()

    def _select_preset_color(self, rgb: tuple[int, int, int]) -> None:
        self._color_wheel.set_rgb(*rgb)
        self._config.keyboard.color = [rgb[0], rgb[1], rgb[2]]
        if self._switch_to_static_if_rainbow():
            self._apply_keyboard_engine()
        else:
            self._effect_engine.update_base_color(rgb)
        self._restart_auto_off_timer()
        self._save_debounce_timer.start()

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

    def _sync_perf_ui_from_config(self) -> None:
        mode = self._config.performance.mode
        if mode in self._perf_buttons:
            self._perf_buttons[mode].setChecked(True)
        self._slider_pl1.blockSignals(True)
        self._slider_pl2.blockSignals(True)
        self._slider_ctgp.blockSignals(True)
        self._slider_pl1.setValue(self._config.performance.custom_pl1_w)
        self._slider_pl2.setValue(self._config.performance.custom_pl2_w)
        self._slider_ctgp.setValue(self._config.performance.custom_ctgp_offset)
        self._slider_pl1.blockSignals(False)
        self._slider_pl2.blockSignals(False)
        self._slider_ctgp.blockSignals(False)
        self._update_custom_perf_labels()
        self._custom_perf_wrap.setVisible(mode == "custom")

    def reload_external_profile(self) -> None:
        """--cycle-profile (F14) dışarıdan modu değiştirdiğinde arayüzü günceller."""
        fresh = load_config()
        self._config.performance = fresh.performance
        self._sync_perf_ui_from_config()
        self._refresh_telemetry()
        lbl = str(FACTORY_PROFILES.get(self._config.performance.mode, {}).get("label", "Özel Mod"))
        self._show_status(f"Fiziksel mod tuşu (F14): {lbl}")

    def _update_custom_perf_labels(self) -> None:
        pl1 = self._slider_pl1.value()
        pl2 = self._slider_pl2.value()
        off = self._slider_ctgp.value()
        self._lbl_pl1.setText(f"CPU PL1: {pl1} W")
        self._lbl_pl2.setText(f"CPU PL2: {pl2} W")
        self._lbl_ctgp.setText(f"GPU TGP: {GPU_BASE_TGP_W + off} W (+{off})")

    def _on_custom_sliders_changed(self) -> None:
        # PL2 her zaman PL1'den büyük veya eşit olmalı
        if self._slider_pl2.value() < self._slider_pl1.value():
            self._slider_pl2.blockSignals(True)
            self._slider_pl2.setValue(self._slider_pl1.value())
            self._slider_pl2.blockSignals(False)
        self._update_custom_perf_labels()

    def _select_perf_mode(self, mode: str) -> None:
        self._config.performance.mode = mode
        self._custom_perf_wrap.setVisible(mode == "custom")
        if mode in FACTORY_PROFILES:
            prof = FACTORY_PROFILES[mode]
            _ok, msg = self._backend.apply_performance_profile(
                mode=mode,
                pl1_w=int(prof["pl1_w"]),
                pl2_w=int(prof["pl2_w"]),
                ctgp_offset=int(prof["ctgp_offset"]),
                os_profile=str(prof["os_profile"]),
                dynamic_boost=bool(prof.get("dynamic_boost", True)),
                platform_profile=str(prof.get("platform_profile", "")),
            )
            save_config(self._config)
            self._show_status(msg)
            self._refresh_telemetry()
        else:
            save_config(self._config)
            self._show_status("Özel Mod seçildi — değerleri ayarlayıp 'Özel Ayarları Uygula'ya basın.")

    def _apply_custom_perf(self) -> None:
        pl1 = max(MIN_CPU_PL_W, min(MAX_CPU_PL1_W, self._slider_pl1.value()))
        pl2 = max(pl1, min(MAX_CPU_PL2_W, self._slider_pl2.value()))
        off = max(MIN_CTGP_OFFSET, min(MAX_CTGP_OFFSET, self._slider_ctgp.value()))
        self._config.performance.mode = "custom"
        self._config.performance.custom_pl1_w = pl1
        self._config.performance.custom_pl2_w = pl2
        self._config.performance.custom_ctgp_offset = off
        _ok, msg = self._backend.apply_performance_profile(
            mode="custom",
            pl1_w=pl1,
            pl2_w=pl2,
            ctgp_offset=off,
            os_profile="balanced",
            dynamic_boost=off > 0,
        )
        save_config(self._config)
        self._show_status(msg)
        self._refresh_telemetry()

    def _set_panel_hz(self, hz: int) -> None:
        ok, msg = self._backend.write_panel_refresh_rate(hz)
        self._show_status(msg)
        if ok:
            self._refresh_panel_refresh_once()

    def _refresh_panel_refresh_once(self) -> None:
        hz, _choices = self._backend.read_panel_refresh()
        self._panel_refresh_hz = hz
        self._btn_hz_60.setChecked(hz == 60)
        self._btn_hz_180.setChecked(hz == 180)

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

    def _on_usb_c_priority_changed(self) -> None:
        mode = str(self._combo_usb_c.currentData() or "charging")
        ok, msg = self._backend.write_usb_c_power_priority(mode)
        self._show_status(f"Type-C güç önceliği: {mode}" if ok else msg)

    def _set_platform_profile(self, profile: str) -> None:
        ok, msg = self._backend.write_platform_profile(profile)
        self._show_status(f"Güç profili: {profile}" if ok else msg)
        self._refresh_telemetry()

    def _refresh_telemetry(self) -> None:
        if self._telemetry_worker is not None and self._telemetry_worker.isRunning():
            return
        self._telemetry_worker = TelemetryWorker(self._backend, self)
        self._telemetry_worker.snapshot_ready.connect(self._on_telemetry_ready)
        self._telemetry_worker.start()

    def _on_telemetry_ready(self, snap: TelemetrySnapshot, active_mode: str | None) -> None:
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

        # GPU Güç (dürüst gösterim: nvidia-smi gerçek limiti + nvidia-powerd Dynamic Boost durumu + cTGP ofseti)
        if snap.nvidia_powerd_active is True:
            db_state = "DB Açık (~115 W)"
        elif snap.nvidia_powerd_active is False:
            db_state = "DB Kapalı (~50 W)"
        else:
            db_state = "powerd: —"

        ctgp_note = f"cTGP +{snap.ctgp_offset}" if snap.ctgp_offset is not None else ""
        if snap.gpu_power_draw_w is not None:
            if snap.gpu_power_limit_w is not None:
                lim_part = f"Limit: {snap.gpu_power_limit_w:.0f} W"
            else:
                lim_part = db_state
            sub = " • ".join(x for x in (lim_part, ctgp_note) if x)
            self._card_gpu_pwr.set_data(f"{snap.gpu_power_draw_w:.1f} W", sub, "#c084fc")
        else:
            self._card_gpu_pwr.set_data("—", db_state, "#c084fc")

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
        bat_pct = f"%{snap.battery_capacity_pct}" if snap.battery_capacity_pct is not None else "—"
        cur_txt = f"{snap.battery_current_ma:.0f} mA" if snap.battery_current_ma is not None else ""
        bat_sub = " • ".join(x for x in (active_mode or "", cur_txt) if x)
        self._card_bat.set_data(bat_pct, bat_sub or "BAT0", "#4ade80")

        # GPU Modu & Panel
        hz = self._panel_refresh_hz or snap.panel_refresh_hz
        hz_txt = f"{hz} Hz" if hz else "Panel: —"
        self._card_gpu_mode.set_data(hz_txt, snap.gpu_mode_detected, "#fbbf24")
        self._btn_hz_60.setChecked(hz == 60)
        self._btn_hz_180.setChecked(hz == 180)

        epp = snap.cpu_epp or "bilinmiyor"
        if snap.gpu_power_limit_w is not None:
            gpu_lim_txt = f"{snap.gpu_power_limit_w:.0f} W ({db_state})"
        else:
            gpu_lim_txt = f"{db_state}" + (f" • {ctgp_note}" if ctgp_note else "")
        rapl_txt = f"PL1/PL2: {snap.cpu_pl1_w}/{snap.cpu_pl2_w} W" if (snap.cpu_pl1_w and snap.cpu_pl2_w) else f"EPP: {epp}"
        self._lbl_epp_gpu_limit.setText(f"{rapl_txt}  |  GPU: {gpu_lim_txt}  |  {snap.gpu_mode_detected}")

        # Fiziksel mod tuşuyla (EC 0x0751) değişen platform_profile'ı arayüzle canlı senkronize et
        if snap.platform_profile in PLATFORM_PROFILE_TO_MODE and self._config.performance.mode != "custom":
            hw_mode = PLATFORM_PROFILE_TO_MODE[snap.platform_profile]
            if hw_mode != self._config.performance.mode:
                self._config.performance.mode = hw_mode
                if hw_mode in self._perf_buttons:
                    self._perf_buttons[hw_mode].setChecked(True)

        if snap.platform_profile:
            self._lbl_power_info.setText(
                f"Donanım platform_profile aktif ({snap.platform_profile}) — "
                "fiziksel mod tuşu ve arayüz butonları EC 0x0751 üzerinden canlı senkronizedir."
            )
        else:
            self._lbl_power_info.setText(
                "platform_profile bu çekirdekte yok (stok sürücü). "
                "Yedek mod olarak Intel RAPL + nvidia-powerd + powerprofilesctl kullanılıyor."
            )

        cur_mode_lbl = str(FACTORY_PROFILES.get(self._config.performance.mode, {}).get("label", "Özel Mod"))
        self._lbl_dash_power_summary.setText(
            f"Aktif Mod: {cur_mode_lbl} ({rapl_txt})   •   GPU Tavan: {gpu_lim_txt}   •   "
            f"Pil Profili: {active_mode or self._config.battery_charge_type}   •   "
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
