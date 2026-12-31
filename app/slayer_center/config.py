"""Kullanıcı yapılandırma kalıcılığı (~/.config/slayer-center/config.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VALID_CHARGE_TYPES = ("Standard", "Long_Life", "Trickle")
VALID_EFFECTS = ("static", "breathing", "rainbow", "wave")

MIN_EFFECT_INTERVAL_MS = 100
MAX_EFFECT_INTERVAL_MS = 200
DEFAULT_EFFECT_INTERVAL_MS = 150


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
class AppConfig:
    keyboard: KeyboardConfig = field(default_factory=KeyboardConfig)
    status_led: StatusLedConfig = field(default_factory=StatusLedConfig)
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
