"""Kullanıcı yapılandırma kalıcılığı (~/.config/slayer-center/config.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VALID_CHARGE_TYPES = ("Standard", "Long_Life", "Trickle")
VALID_EFFECTS = ("static", "breathing", "rainbow", "wave")
VALID_PERF_MODES = ("office", "gaming", "extreme", "custom")

MIN_EFFECT_INTERVAL_MS = 100
MAX_EFFECT_INTERVAL_MS = 200
DEFAULT_EFFECT_INTERVAL_MS = 150

# Kesin donanım güvenlik sınırları (X7T-5070 fabrika Extreme tavanı)
MIN_CPU_PL_W = 25
MAX_CPU_PL1_W = 130
MAX_CPU_PL2_W = 140
GPU_BASE_TGP_W = 50
MIN_CTGP_OFFSET = 0
MAX_CTGP_OFFSET = 65  # 50 W + 65 W = 115 W max TGP

# Windows fabrika JSON dosyaları + X7T-5070 doğrulanmış 0x0751 platform_profile eşleşmesi
PLATFORM_PROFILE_TO_MODE: dict[str, str] = {
    "low-power": "office",
    "balanced": "gaming",
    "performance": "extreme",
}

FACTORY_PROFILES: dict[str, dict[str, object]] = {
    "office": {
        "label": "Ofis Modu (Yeşil)",
        "platform_profile": "low-power",  # EC 0x0751 = 0xA0
        "os_profile": "power-saver",
        "pl1_w": 45,
        "pl2_w": 45,
        "ctgp_offset": 0,
        "dynamic_boost": False,  # nvidia-powerd durdurulur (~50 W sabit)
    },
    "gaming": {
        "label": "Oyun Modu (Mavi)",
        "platform_profile": "balanced",  # EC 0x0751 = 0x00
        "os_profile": "balanced",
        "pl1_w": 75,
        "pl2_w": 85,
        "ctgp_offset": 50,
        "dynamic_boost": True,  # nvidia-powerd başlatılır (Dynamic Boost aktif)
    },
    "extreme": {
        "label": "Extreme / Turbo (Mor)",
        "platform_profile": "performance",  # EC 0x0751 = 0x10
        "os_profile": "performance",
        "pl1_w": 130,
        "pl2_w": 140,
        "ctgp_offset": 65,
        "dynamic_boost": True,  # nvidia-powerd başlatılır (Dynamic Boost aktif)
    },
}


@dataclass
class KeyboardConfig:
    color: list[int] = field(default_factory=lambda: [0, 220, 255])  # 0-255 RGB
    brightness: int = 4  # 0-4
    effect: str = "static"  # static, breathing, rainbow, wave
    effect_interval_ms: int = DEFAULT_EFFECT_INTERVAL_MS  # EC koruması: 100-200 ms (5-10 Hz)
    effect_speed: int = 5  # 1-10 görsel faz hızı
    auto_off_minutes: int = 0  # 0 = kapalı, >0 = dakika sonra klavye ışığını otomatik kapat


@dataclass
class StatusLedConfig:
    experimental_enabled: bool = False  # Varsayılan kapalı (kesin lightbar varsayımı yok)
    color: list[int] = field(default_factory=lambda: [0, 220, 255])
    brightness: int = 0


@dataclass
class PerformanceConfig:
    mode: str = "gaming"  # office, gaming, extreme, custom
    custom_pl1_w: int = 75
    custom_pl2_w: int = 85
    custom_ctgp_offset: int = 50  # 0-65 (50-115 W)


@dataclass
class AppConfig:
    keyboard: KeyboardConfig = field(default_factory=KeyboardConfig)
    status_led: StatusLedConfig = field(default_factory=StatusLedConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    battery_charge_type: str = "Standard"
    start_minimized: bool = False
    minimize_to_tray: bool = True

    def sanitize(self) -> None:
        self.keyboard.color = [max(0, min(255, int(c))) for c in (self.keyboard.color[:3] + [0, 0, 0])[:3]]
        self.keyboard.brightness = max(0, min(4, int(self.keyboard.brightness)))
        if self.keyboard.effect not in VALID_EFFECTS:
            self.keyboard.effect = "static"
        self.keyboard.effect_interval_ms = max(
            MIN_EFFECT_INTERVAL_MS,
            min(MAX_EFFECT_INTERVAL_MS, int(self.keyboard.effect_interval_ms)),
        )
        self.keyboard.effect_speed = max(1, min(10, int(self.keyboard.effect_speed)))
        self.keyboard.auto_off_minutes = max(0, min(120, int(self.keyboard.auto_off_minutes)))

        self.status_led.color = [max(0, min(255, int(c))) for c in (self.status_led.color[:3] + [0, 0, 0])[:3]]
        self.status_led.brightness = max(0, min(200, int(self.status_led.brightness)))

        if self.performance.mode not in VALID_PERF_MODES:
            self.performance.mode = "gaming"
        self.performance.custom_pl1_w = max(MIN_CPU_PL_W, min(MAX_CPU_PL1_W, int(self.performance.custom_pl1_w)))
        self.performance.custom_pl2_w = max(
            self.performance.custom_pl1_w,
            min(MAX_CPU_PL2_W, int(self.performance.custom_pl2_w)),
        )
        self.performance.custom_ctgp_offset = max(
            MIN_CTGP_OFFSET,
            min(MAX_CTGP_OFFSET, int(self.performance.custom_ctgp_offset)),
        )

        if self.battery_charge_type not in VALID_CHARGE_TYPES:
            self.battery_charge_type = "Standard"


def get_config_path() -> Path:
    return Path.home() / ".config" / "slayer-center" / "config.json"


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or get_config_path()
    cfg = AppConfig()
    try:
        if not cfg_path.exists():
            return cfg
        raw: dict[str, Any] = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg

    kbd_raw = raw.get("keyboard", {})
    if isinstance(kbd_raw, dict):
        cfg.keyboard = KeyboardConfig(
            color=kbd_raw.get("color", cfg.keyboard.color),
            brightness=kbd_raw.get("brightness", cfg.keyboard.brightness),
            effect=kbd_raw.get("effect", cfg.keyboard.effect),
            effect_interval_ms=kbd_raw.get("effect_interval_ms", cfg.keyboard.effect_interval_ms),
            effect_speed=kbd_raw.get("effect_speed", cfg.keyboard.effect_speed),
            auto_off_minutes=kbd_raw.get("auto_off_minutes", cfg.keyboard.auto_off_minutes),
        )

    st_raw = raw.get("status_led", {})
    if isinstance(st_raw, dict):
        cfg.status_led = StatusLedConfig(
            experimental_enabled=bool(st_raw.get("experimental_enabled", False)),
            color=st_raw.get("color", cfg.status_led.color),
            brightness=st_raw.get("brightness", cfg.status_led.brightness),
        )

    perf_raw = raw.get("performance", {})
    if isinstance(perf_raw, dict):
        cfg.performance = PerformanceConfig(
            mode=str(perf_raw.get("mode", cfg.performance.mode)),
            custom_pl1_w=perf_raw.get("custom_pl1_w", cfg.performance.custom_pl1_w),
            custom_pl2_w=perf_raw.get("custom_pl2_w", cfg.performance.custom_pl2_w),
            custom_ctgp_offset=perf_raw.get("custom_ctgp_offset", cfg.performance.custom_ctgp_offset),
        )

    cfg.battery_charge_type = str(raw.get("battery_charge_type", cfg.battery_charge_type))
    cfg.start_minimized = bool(raw.get("start_minimized", cfg.start_minimized))
    cfg.minimize_to_tray = bool(raw.get("minimize_to_tray", cfg.minimize_to_tray))
    cfg.sanitize()
    return cfg


def save_config(cfg: AppConfig, path: Path | None = None) -> Path:
    cfg.sanitize()
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cfg_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(cfg_path)
    return cfg_path
