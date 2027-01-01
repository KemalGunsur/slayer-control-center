"""Donanım (sysfs + nvidia-smi + powerprofilesctl + kscreen-doctor) ve --mock arka ucu.

Kesin Güvenlik Kuralları:
1. Hiçbir ham EC yazmacı erişimi YAPILMAZ; yalnızca doğrulanmış sysfs/OS arayüzleri kullanılır.
2. `charge_control_end_threshold` dosyasına ASLA dokunulmaz; yalnızca `charge_types`
   (`Standard`, `Long_Life`, `Trickle`) kullanılır.
"""

from __future__ import annotations

import logging
import math
import random
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("slayer.hw")

from .config import (
    FACTORY_PROFILES,
    GPU_BASE_TGP_W,
    MAX_CPU_PL1_W,
    MAX_CPU_PL2_W,
    MAX_CTGP_OFFSET,
    MIN_CPU_PL_W,
    MIN_CTGP_OFFSET,
    VALID_CHARGE_TYPES,
)

KBD_LED_PATH = Path("/sys/class/leds/uniwill:multicolor:kbd_backlight")
STATUS_LED_PATH = Path("/sys/class/leds/uniwill:multicolor:status")
BAT0_PATH = Path("/sys/class/power_supply/BAT0")
HWMON_BASE = Path("/sys/class/hwmon")
PLATFORM_PROFILE_PATH = Path("/sys/firmware/acpi/platform_profile")
PLATFORM_PROFILE_CHOICES_PATH = Path("/sys/firmware/acpi/platform_profile_choices")
CPU_EPP_PATH = Path("/sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference")
UNIWILL_PLATFORM_DEV = Path("/sys/bus/platform/devices/INOU0000:00")
INTEL_RAPL_PKG_PATH = Path("/sys/class/powercap/intel-rapl:0")
DRM_BASE = Path("/sys/class/drm")

KBD_MAX_INTENSITY = 50  # uniwill-laptop: kanal başına 0-50

SAFE_UNIWILL_SWITCHES = {
    "fn_lock",
    "super_key_enable",
    "touchpad_toggle_enable",
    "usb_powershare_high",
    "ac_auto_boot",
}

VALID_USB_C_PRIORITIES = ("charging", "performance")

VALID_POWER_PROFILES = ("power-saver", "balanced", "performance")


def rgb255_to_intensity(rgb: tuple[int, int, int], max_intensity: int = KBD_MAX_INTENSITY) -> tuple[int, int, int]:
    """0-255 RGB değerini donanım aralığına (ör. 0-50) ölçekler."""
    return tuple(max(0, min(max_intensity, round(int(c) * max_intensity / 255))) for c in rgb)  # type: ignore[return-value]


def intensity_to_rgb255(intensity: tuple[int, int, int], max_intensity: int = KBD_MAX_INTENSITY) -> tuple[int, int, int]:
    if max_intensity <= 0:
        return (0, 0, 0)
    return tuple(max(0, min(255, round(int(c) * 255 / max_intensity))) for c in intensity)  # type: ignore[return-value]


@dataclass
class TelemetrySnapshot:
    cpu_temp_c: float | None = None
    cpu_util_pct: int | None = None
    ram_used_gb: float | None = None
    ram_total_gb: float | None = None
    ram_util_pct: int | None = None
    ssd_temp_c: float | None = None
    gpu_temp_ec_c: float | None = None
    fan_main_rpm: int | None = None
    fan_secondary_rpm: int | None = None
    gpu_name: str = "NVIDIA GeForce RTX 5070 Laptop GPU"
    gpu_temp_nv_c: float | None = None
    gpu_power_draw_w: float | None = None
    gpu_power_limit_w: float | None = None
    gpu_power_max_w: float | None = None
    gpu_power_default_w: float | None = None
    gpu_util_pct: int | None = None
    gpu_clock_gr_mhz: int | None = None
    gpu_clock_mem_mhz: int | None = None
    gpu_mode_detected: str = "Bilinmiyor"  # "dGPU Only" / "Hybrid"
    battery_capacity_pct: int | None = None
    battery_status: str | None = None
    battery_current_ma: float | None = None
    cpu_epp: str | None = None
    platform_profile: str | None = None
    platform_profile_choices: list[str] | None = None
    os_power_profile: str | None = None  # powerprofilesctl: power-saver / balanced / performance
    cpu_pl1_w: int | None = None
    cpu_pl2_w: int | None = None
    ctgp_offset: int | None = None
    nvidia_powerd_active: bool | None = None
    panel_refresh_hz: int | None = None
    panel_refresh_choices: list[int] | None = None


@dataclass
class LedState:
    available: bool
    rgb255: tuple[int, int, int] = (0, 220, 255)
    brightness: int = 0
    max_brightness: int = 4


class HardwareBackend:
    """Gerçek Linux sysfs + nvidia-smi ve MockBackend için ortak taban."""

    is_mock: bool = False

    def read_telemetry(self) -> TelemetrySnapshot:
        raise NotImplementedError

    def read_kbd_led(self) -> LedState:
        raise NotImplementedError

    def write_kbd_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        raise NotImplementedError

    def read_status_led(self) -> LedState:
        raise NotImplementedError

    def write_status_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        raise NotImplementedError

    def read_charge_type(self) -> tuple[str | None, list[str]]:
        raise NotImplementedError

    def write_charge_type(self, mode: str) -> tuple[bool, str]:
        raise NotImplementedError

    def write_platform_profile(self, profile: str) -> tuple[bool, str]:
        raise NotImplementedError

    def write_os_power_profile(self, profile: str) -> tuple[bool, str]:
        raise NotImplementedError

    def write_cpu_power_limits(self, pl1_w: int, pl2_w: int) -> tuple[bool, str]:
        raise NotImplementedError

    def write_ctgp_offset(self, offset_w: int) -> tuple[bool, str]:
        raise NotImplementedError

    def read_nvidia_powerd_active(self) -> bool | None:
        raise NotImplementedError

    def set_nvidia_powerd(self, enabled: bool) -> tuple[bool, str]:
        raise NotImplementedError

    def apply_performance_profile(
        self,
        *,
        mode: str,
        pl1_w: int,
        pl2_w: int,
        ctgp_offset: int,
        os_profile: str | None = None,
        dynamic_boost: bool | None = None,
        platform_profile: str | None = None,
    ) -> tuple[bool, str]:
        """Donanım platform_profile (0x0751) + güvenli sınırlar içinde RAPL/cTGP/powerd uygular.

        Herhangi bir sysfs dosyası veya servis eksik/izinsizse çökmeden uyarı döndürür.
        """
        clamped_pl1 = max(MIN_CPU_PL_W, min(MAX_CPU_PL1_W, int(pl1_w)))
        clamped_pl2 = max(clamped_pl1, min(MAX_CPU_PL2_W, int(pl2_w)))
        clamped_ctgp = max(MIN_CTGP_OFFSET, min(MAX_CTGP_OFFSET, int(ctgp_offset)))

        warnings: list[str] = []

        # 1) Birincil donanım yolu: /sys/firmware/acpi/platform_profile (EC 0x0751)
        msg_pp = "mevcut değil"
        if platform_profile:
            ok_pp, msg_pp = self.write_platform_profile(platform_profile)
            if ok_pp:
                # Donanım modu (LED + fan + güç) doğrudan EC tarafından uygulandı
                if os_profile:
                    self.write_os_power_profile(os_profile)
                if dynamic_boost is not None:
                    self.set_nvidia_powerd(dynamic_boost)
                label = str(FACTORY_PROFILES.get(mode, {}).get("label", "Özel Mod"))
                summary = f"{label} uygulandı (platform_profile={platform_profile})"
                print(f"[slayer-hw] {summary} | {msg_pp}", flush=True)
                return True, summary
            elif "mevcut değil" not in msg_pp:
                warnings.append(f"platform_profile: {msg_pp}")

        # 2) Yedek / Özel Mod yolu: OS profili + Intel RAPL + cTGP + nvidia-powerd
        if os_profile:
            ok_os, msg_os = self.write_os_power_profile(os_profile)
            if not ok_os:
                warnings.append(f"OS profili: {msg_os}")

        ok_rapl, msg_rapl = self.write_cpu_power_limits(clamped_pl1, clamped_pl2)
        if not ok_rapl:
            warnings.append(f"CPU RAPL: {msg_rapl}")

        ok_ctgp, msg_ctgp = self.write_ctgp_offset(clamped_ctgp)
        if not ok_ctgp:
            warnings.append(f"GPU cTGP: {msg_ctgp}")

        msg_powerd = "değiştirilmedi"
        if dynamic_boost is not None:
            ok_pd, msg_powerd = self.set_nvidia_powerd(dynamic_boost)
            if not ok_pd:
                warnings.append(f"nvidia-powerd: {msg_powerd}")

        db_txt = "Dynamic Boost Açık (~115 W)" if dynamic_boost else ("Dynamic Boost Kapalı (~50 W)" if dynamic_boost is False else f"cTGP +{clamped_ctgp}")
        label = str(FACTORY_PROFILES.get(mode, {}).get("label", "Özel Mod"))
        summary = f"{label}: CPU {clamped_pl1}/{clamped_pl2} W, {db_txt}"
        print(f"[slayer-hw] {summary} | PP={msg_pp} | RAPL={msg_rapl} | cTGP={msg_ctgp} | powerd={msg_powerd}", flush=True)
        if warnings:
            print(f"[slayer-hw] UYARI: {'; '.join(warnings)}", flush=True)
            return False, f"{summary} | Uyarı: {'; '.join(warnings)}"
        return True, summary

    def write_panel_refresh_rate(self, hz: int) -> tuple[bool, str]:
        raise NotImplementedError

    def read_panel_refresh(self) -> tuple[int | None, list[int] | None]:
        raise NotImplementedError

    def reboot_to_uefi(self) -> tuple[bool, str]:
        raise NotImplementedError

    def read_optional_switch(self, attr_name: str) -> bool | None:
        raise NotImplementedError

    def write_optional_switch(self, attr_name: str, enabled: bool) -> tuple[bool, str]:
        raise NotImplementedError

    def read_usb_c_power_priority(self) -> str | None:
        raise NotImplementedError

    def write_usb_c_power_priority(self, mode: str) -> tuple[bool, str]:
        raise NotImplementedError


ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _write_text(path: Path, value: str) -> tuple[bool, str]:
    try:
        path.write_text(value, encoding="utf-8")
        return True, "OK"
    except PermissionError:
        return False, f"Yazma izni yok: {path} (udev kuralını kontrol edin)"
    except OSError as exc:
        return False, f"Yazma hatası ({path}): {exc}"


def _parse_float(raw: str | None) -> float | None:
    if not raw:
        return None
    cleaned = raw.strip().replace(" W", "").replace("W", "").replace(" MHz", "")
    if cleaned.startswith("[") or cleaned.upper() in {"N/A", "NOT SUPPORTED"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


class SysfsBackend(HardwareBackend):
    """Gerçek Linux sysfs + nvidia-smi + powerprofilesctl + kscreen-doctor arka ucu."""

    is_mock = False

    def __init__(self) -> None:
        self._hwmon_uniwill: Path | None = self._find_hwmon_by_name("uniwill")
        self._hwmon_nvme: Path | None = self._find_hwmon_by_name("nvme")
        self._last_kbd_written: tuple[int, int, int, int] | None = None
        self._prev_cpu_times: tuple[int, int] | None = None

    @staticmethod
    def _find_hwmon_by_name(target: str) -> Path | None:
        if not HWMON_BASE.exists():
            return None
        for entry in sorted(HWMON_BASE.glob("hwmon*")):
            if _read_text(entry / "name") == target:
                return entry
        return None

    def _read_cpu_util(self) -> int | None:
        raw = _read_text(Path("/proc/stat"))
        if not raw:
            return None
        first = raw.splitlines()[0].split()
        if len(first) < 5 or first[0] != "cpu":
            return None
        vals = [int(v) for v in first[1:8]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        if self._prev_cpu_times is None:
            self._prev_cpu_times = (idle, total)
            return None
        prev_idle, prev_total = self._prev_cpu_times
        self._prev_cpu_times = (idle, total)
        d_total = total - prev_total
        d_idle = idle - prev_idle
        if d_total <= 0:
            return None
        return max(0, min(100, round(100.0 * (d_total - d_idle) / d_total)))

    @staticmethod
    def _read_ram_usage() -> tuple[float | None, float | None, int | None]:
        raw = _read_text(Path("/proc/meminfo"))
        if not raw:
            return None, None, None
        info: dict[str, int] = {}
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1])
        total_kb = info.get("MemTotal")
        avail_kb = info.get("MemAvailable")
        if not total_kb or avail_kb is None:
            return None, None, None
        used_kb = max(0, total_kb - avail_kb)
        total_gb = round(total_kb / (1024 * 1024), 1)
        used_gb = round(used_kb / (1024 * 1024), 1)
        pct = max(0, min(100, round(100.0 * used_kb / total_kb)))
        return used_gb, total_gb, pct

    @staticmethod
    def _detect_gpu_mode() -> str:
        """DRM cihazlarından Intel iGPU + NVIDIA dGPU durumunu salt okunur algılar."""
        if not DRM_BASE.exists():
            return "Bilinmiyor"
        vendors: set[str] = set()
        for card in DRM_BASE.glob("card[0-9]"):
            v = _read_text(card / "device" / "vendor")
            if v:
                vendors.add(v.lower())
        has_nvidia = "0x10de" in vendors
        has_intel = "0x8086" in vendors
        if has_nvidia and has_intel:
            return "Hybrid (iGPU + dGPU)"
        if has_nvidia:
            return "dGPU Only (NVIDIA)"
        if has_intel:
            return "iGPU Only (Intel)"
        return "Bilinmiyor"

    def _query_nvidia_smi(self) -> dict[str, object]:
        result: dict[str, object] = {}
        try:
            proc = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,power.draw,power.limit,power.max_limit,power.default_limit,"
                    "temperature.gpu,utilization.gpu,clocks.gr,clocks.mem",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return result

        if proc.returncode != 0 or not proc.stdout.strip():
            return result

        line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 9:
            result["name"] = parts[0]
            result["power_draw"] = _parse_float(parts[1])
            result["power_limit"] = _parse_float(parts[2])
            result["power_max"] = _parse_float(parts[3])
            result["power_default"] = _parse_float(parts[4])
            result["temp"] = _parse_float(parts[5])
            util = _parse_float(parts[6])
            result["util"] = int(util) if util is not None else None
            gr = _parse_float(parts[7])
            mem = _parse_float(parts[8])
            result["clock_gr"] = int(gr) if gr is not None else None
            result["clock_mem"] = int(mem) if mem is not None else None
        return result

    @staticmethod
    def _read_os_power_profile() -> str | None:
        if shutil.which("powerprofilesctl") is None:
            return None
        try:
            proc = subprocess.run(
                ["powerprofilesctl", "get"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0:
                val = proc.stdout.strip()
                if val in VALID_POWER_PROFILES:
                    return val
        except (OSError, subprocess.SubprocessError):
            pass
        return None

    @staticmethod
    def _parse_kscreen_modes(stdout: str) -> tuple[str | None, int | None, dict[int, str]]:
        """kscreen-doctor -o çıktısından (edp_name, active_hz, {hz: mode_id}) döndürür."""
        clean = _strip_ansi(stdout)
        edp_name: str | None = None
        active_hz: int | None = None
        hz_to_mode_id: dict[int, str] = {}

        in_edp = False
        for line in clean.splitlines():
            out_m = re.search(r"Output:\s+\d+\s+(\S+)", line)
            if out_m:
                name = out_m.group(1)
                in_edp = name.lower().startswith("edp")
                if in_edp:
                    edp_name = name
                continue

            if not in_edp:
                continue

            if "Modes:" in line:
                # Örnek: 1:2560x1600@60.00!  2:2560x1600@180.00*  3:640x480@59.94
                best_area: dict[int, int] = {}
                for m in re.finditer(r"(\d+):(\d+)x(\d+)@(\d+(?:\.\d+)?)([*!]*)", line):
                    mode_id = m.group(1)
                    area = int(m.group(2)) * int(m.group(3))
                    hz = round(float(m.group(4)))
                    flags = m.group(5)
                    if 40 <= hz <= 360:
                        if hz not in best_area or area >= best_area[hz]:
                            best_area[hz] = area
                            hz_to_mode_id[hz] = mode_id
                        if "*" in flags:
                            active_hz = hz
        return edp_name, active_hz, hz_to_mode_id

    def read_panel_refresh(self) -> tuple[int | None, list[int] | None]:
        if shutil.which("kscreen-doctor") is None:
            return None, None
        try:
            proc = subprocess.run(
                ["kscreen-doctor", "-o"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode != 0:
                return None, None
            _edp, active_hz, hz_map = self._parse_kscreen_modes(proc.stdout)
            return active_hz, sorted(hz_map.keys()) if hz_map else None
        except (OSError, subprocess.SubprocessError):
            return None, None

    def read_telemetry(self) -> TelemetrySnapshot:
        snap = TelemetrySnapshot()
        snap.cpu_util_pct = self._read_cpu_util()
        snap.ram_used_gb, snap.ram_total_gb, snap.ram_util_pct = self._read_ram_usage()
        snap.gpu_mode_detected = self._detect_gpu_mode()

        if self._hwmon_uniwill is None or not self._hwmon_uniwill.exists():
            self._hwmon_uniwill = self._find_hwmon_by_name("uniwill")
        if self._hwmon_nvme is None or not self._hwmon_nvme.exists():
            self._hwmon_nvme = self._find_hwmon_by_name("nvme")

        if self._hwmon_uniwill is not None:
            t1 = _read_text(self._hwmon_uniwill / "temp1_input")
            t2 = _read_text(self._hwmon_uniwill / "temp2_input")
            f1 = _read_text(self._hwmon_uniwill / "fan1_input")
            f2 = _read_text(self._hwmon_uniwill / "fan2_input")
            if t1 and t1.isdigit():
                snap.cpu_temp_c = int(t1) / 1000.0
            if t2 and t2.isdigit():
                snap.gpu_temp_ec_c = int(t2) / 1000.0
            if f1 and f1.isdigit():
                snap.fan_main_rpm = int(f1)
            if f2 and f2.isdigit():
                snap.fan_secondary_rpm = int(f2)

        if self._hwmon_nvme is not None:
            ssd_t = _read_text(self._hwmon_nvme / "temp1_input")
            if ssd_t and ssd_t.isdigit():
                snap.ssd_temp_c = round(int(ssd_t) / 1000.0, 1)

        nv = self._query_nvidia_smi()
        if nv:
            snap.gpu_name = str(nv.get("name") or snap.gpu_name)
            snap.gpu_power_draw_w = nv.get("power_draw")  # type: ignore[assignment]
            snap.gpu_power_limit_w = nv.get("power_limit")  # type: ignore[assignment]
            snap.gpu_power_max_w = nv.get("power_max")  # type: ignore[assignment]
            snap.gpu_power_default_w = nv.get("power_default")  # type: ignore[assignment]
            snap.gpu_temp_nv_c = nv.get("temp")  # type: ignore[assignment]
            snap.gpu_util_pct = nv.get("util")  # type: ignore[assignment]
            snap.gpu_clock_gr_mhz = nv.get("clock_gr")  # type: ignore[assignment]
            snap.gpu_clock_mem_mhz = nv.get("clock_mem")  # type: ignore[assignment]

        cap = _read_text(BAT0_PATH / "capacity")
        if cap and cap.isdigit():
            snap.battery_capacity_pct = int(cap)
        snap.battery_status = _read_text(BAT0_PATH / "status")
        cur = _read_text(BAT0_PATH / "current_now")
        if cur:
            try:
                snap.battery_current_ma = int(cur) / 1000.0
            except ValueError:
                pass

        snap.cpu_epp = _read_text(CPU_EPP_PATH)
        snap.os_power_profile = self._read_os_power_profile()

        pl1_raw = _read_text(INTEL_RAPL_PKG_PATH / "constraint_0_power_limit_uw")
        pl2_raw = _read_text(INTEL_RAPL_PKG_PATH / "constraint_1_power_limit_uw")
        if pl1_raw and pl1_raw.isdigit():
            snap.cpu_pl1_w = round(int(pl1_raw) / 1_000_000)
        if pl2_raw and pl2_raw.isdigit():
            snap.cpu_pl2_w = round(int(pl2_raw) / 1_000_000)

        ctgp_raw = _read_text(UNIWILL_PLATFORM_DEV / "ctgp_offset")
        if ctgp_raw and ctgp_raw.isdigit():
            snap.ctgp_offset = int(ctgp_raw)

        snap.nvidia_powerd_active = self.read_nvidia_powerd_active()

        if PLATFORM_PROFILE_PATH.exists():
            snap.platform_profile = _read_text(PLATFORM_PROFILE_PATH)
            choices = _read_text(PLATFORM_PROFILE_CHOICES_PATH)
            snap.platform_profile_choices = choices.split() if choices else []

        return snap

    def read_kbd_led(self) -> LedState:
        if not KBD_LED_PATH.exists():
            return LedState(available=False)
        max_b = int(_read_text(KBD_LED_PATH / "max_brightness") or "4")
        cur_b = int(_read_text(KBD_LED_PATH / "brightness") or "0")
        raw_int = _read_text(KBD_LED_PATH / "multi_intensity") or "0 50 50"
        parts = [int(x) for x in raw_int.split()[:3] if x.isdigit()]
        if len(parts) != 3:
            parts = [0, 50, 50]
        return LedState(
            available=True,
            rgb255=intensity_to_rgb255((parts[0], parts[1], parts[2]), KBD_MAX_INTENSITY),
            brightness=cur_b,
            max_brightness=max_b,
        )

    def write_kbd_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        if not KBD_LED_PATH.exists():
            return False, "Klavye RGB sysfs yolu bulunamadı"
        max_b = int(_read_text(KBD_LED_PATH / "max_brightness") or "4")
        b = max(0, min(max_b, int(brightness)))
        r50, g50, b50 = rgb255_to_intensity(rgb255, KBD_MAX_INTENSITY)

        signature = (r50, g50, b50, b)
        if self._last_kbd_written == signature:
            return True, "Değişiklik yok"

        ok, msg = _write_text(KBD_LED_PATH / "multi_intensity", f"{r50} {g50} {b50}\n")
        if not ok:
            return False, msg
        ok, msg = _write_text(KBD_LED_PATH / "brightness", f"{b}\n")
        if not ok:
            return False, msg

        self._last_kbd_written = signature
        return True, "OK"

    def read_status_led(self) -> LedState:
        if not STATUS_LED_PATH.exists():
            return LedState(available=False)
        max_b = int(_read_text(STATUS_LED_PATH / "max_brightness") or "200")
        cur_b = int(_read_text(STATUS_LED_PATH / "brightness") or "0")
        raw_int = _read_text(STATUS_LED_PATH / "multi_intensity") or "0 0 0"
        parts = [int(x) for x in raw_int.split()[:3] if x.isdigit()]
        if len(parts) != 3:
            parts = [0, 0, 0]
        scale = max_b if max_b > 1 else 200
        return LedState(
            available=True,
            rgb255=intensity_to_rgb255((parts[0], parts[1], parts[2]), scale),
            brightness=cur_b,
            max_brightness=max_b,
        )

    def write_status_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        if not STATUS_LED_PATH.exists():
            return False, "Durum LED sysfs yolu bulunamadı"
        max_b = int(_read_text(STATUS_LED_PATH / "max_brightness") or "200")
        b = max(0, min(max_b, int(brightness)))
        scale = max_b if max_b > 1 else 200
        r_s, g_s, b_s = rgb255_to_intensity(rgb255, scale)

        ok, msg = _write_text(STATUS_LED_PATH / "multi_intensity", f"{r_s} {g_s} {b_s}\n")
        if not ok:
            return False, msg
        return _write_text(STATUS_LED_PATH / "brightness", f"{b}\n")

    def read_charge_type(self) -> tuple[str | None, list[str]]:
        raw = _read_text(BAT0_PATH / "charge_types")
        if not raw:
            return None, []
        active: str | None = None
        available: list[str] = []
        for token in raw.split():
            if token.startswith("[") and token.endswith("]"):
                name = token[1:-1]
                active = name
                available.append(name)
            else:
                available.append(token)
        return active, available

    def write_charge_type(self, mode: str) -> tuple[bool, str]:
        if mode not in VALID_CHARGE_TYPES:
            return False, f"Geçersiz pil modu: {mode}"
        target = BAT0_PATH / "charge_types"
        if not target.exists():
            return False, f"Pil arayüzü bulunamadı: {target}"
        return _write_text(target, f"{mode}\n")

    def write_platform_profile(self, profile: str) -> tuple[bool, str]:
        if not PLATFORM_PROFILE_PATH.exists():
            return False, "platform_profile arayüzü bu sistemde mevcut değil"
        ok, msg = _write_text(PLATFORM_PROFILE_PATH, f"{profile}\n")
        if not ok:
            return False, msg
        rb = _read_text(PLATFORM_PROFILE_PATH)
        if rb != profile:
            return False, f"Yazılan '{profile}' ama geri okunan '{rb}'"
        return True, f"Doğrulandı: {rb}"

    def write_os_power_profile(self, profile: str) -> tuple[bool, str]:
        if profile not in VALID_POWER_PROFILES:
            return False, f"Geçersiz güç profili: {profile}"
        if shutil.which("powerprofilesctl") is None:
            return False, "powerprofilesctl bulunamadı (power-profiles-daemon kurulu olmalı)"
        try:
            proc = subprocess.run(
                ["powerprofilesctl", "set", profile],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode == 0:
                return True, f"Sistem güç profili güncellendi: {profile}"
            return False, proc.stderr.strip() or "powerprofilesctl hatası"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    def write_cpu_power_limits(self, pl1_w: int, pl2_w: int) -> tuple[bool, str]:
        c_pl1 = max(MIN_CPU_PL_W, min(MAX_CPU_PL1_W, int(pl1_w)))
        c_pl2 = max(c_pl1, min(MAX_CPU_PL2_W, int(pl2_w)))
        p0 = INTEL_RAPL_PKG_PATH / "constraint_0_power_limit_uw"
        p1 = INTEL_RAPL_PKG_PATH / "constraint_1_power_limit_uw"
        if not p0.exists() or not p1.exists():
            return False, "intel-rapl:0 güç limiti dosyaları bu sistemde bulunamadı"
        ok0, msg0 = _write_text(p0, f"{c_pl1 * 1_000_000}\n")
        if not ok0:
            return False, msg0
        ok1, msg1 = _write_text(p1, f"{c_pl2 * 1_000_000}\n")
        if not ok1:
            return False, msg1

        # Geri okuma (read-back) doğrulaması
        rb0 = _read_text(p0)
        rb1 = _read_text(p1)
        rb_pl1 = round(int(rb0) / 1_000_000) if (rb0 and rb0.isdigit()) else None
        rb_pl2 = round(int(rb1) / 1_000_000) if (rb1 and rb1.isdigit()) else None
        if rb_pl1 != c_pl1 or rb_pl2 != c_pl2:
            return False, f"Yazılan {c_pl1}/{c_pl2} W ama geri okunan {rb_pl1}/{rb_pl2} W (firmware/powerd sınırlıyor olabilir)"
        return True, f"Doğrulandı {rb_pl1}/{rb_pl2} W"

    def write_ctgp_offset(self, offset_w: int) -> tuple[bool, str]:
        clamped = max(MIN_CTGP_OFFSET, min(MAX_CTGP_OFFSET, int(offset_w)))
        target = UNIWILL_PLATFORM_DEV / "ctgp_offset"
        if not target.exists():
            return False, f"ctgp_offset bulunamadı: {target}"
        ok, msg = _write_text(target, f"{clamped}\n")
        if not ok:
            return False, msg

        # Geri okuma (read-back) doğrulaması
        rb = _read_text(target)
        rb_val = int(rb) if (rb and rb.isdigit()) else None
        if rb_val != clamped:
            return False, f"Yazılan +{clamped} W ama geri okunan +{rb_val} W (EC/nvidia-powerd geri çevirmiş olabilir)"
        return True, f"Doğrulandı +{rb_val} W ({GPU_BASE_TGP_W + rb_val} W)"

    def read_nvidia_powerd_active(self) -> bool | None:
        if shutil.which("systemctl") is None:
            return None
        try:
            proc = subprocess.run(
                ["systemctl", "is-active", "nvidia-powerd.service"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            state = proc.stdout.strip()
            if state == "active":
                return True
            if state in {"inactive", "deactivating", "failed"}:
                return False
            return None
        except (OSError, subprocess.SubprocessError):
            return None

    def set_nvidia_powerd(self, enabled: bool) -> tuple[bool, str]:
        if shutil.which("systemctl") is None:
            return False, "systemctl bulunamadı"
        action = "start" if enabled else "stop"
        try:
            proc = subprocess.run(
                ["systemctl", "--no-ask-password", action, "nvidia-powerd.service"],
                capture_output=True,
                text=True,
                timeout=4.0,
                check=False,
            )
            if proc.returncode == 0:
                return True, "aktif (~115 W Dynamic Boost)" if enabled else "durduruldu (~50 W sabit)"
            err = proc.stderr.strip() or f"systemctl {action} başarısız (Polkit kuralını kontrol edin)"
            return False, err
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    def write_panel_refresh_rate(self, hz: int) -> tuple[bool, str]:
        if shutil.which("kscreen-doctor") is None:
            return False, "kscreen-doctor bulunamadı (KDE Plasma 6 gerektirir)"
        try:
            out = subprocess.run(["kscreen-doctor", "-o"], capture_output=True, text=True, timeout=2.0, check=False)
            if out.returncode != 0:
                return False, "Ekran bilgisi okunamadı"
            edp_name, _active, hz_map = self._parse_kscreen_modes(out.stdout)
            mode_id = hz_map.get(hz)
            if not edp_name or not mode_id:
                return False, f"{hz} Hz modu dahili panelde (eDP) bulunamadı"
            cmd = ["kscreen-doctor", f"output.{edp_name}.mode.{mode_id}"]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0, check=False)
            if res.returncode == 0:
                return True, f"Panel yenileme hızı {hz} Hz olarak ayarlandı"
            return False, res.stderr.strip() or "kscreen-doctor hatası"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    def reboot_to_uefi(self) -> tuple[bool, str]:
        if shutil.which("systemctl") is None:
            return False, "systemctl bulunamadı"
        try:
            proc = subprocess.run(
                ["systemctl", "reboot", "--firmware-setup"],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0:
                return True, "UEFI/BIOS kurulumuna yeniden başlatılıyor..."
            return False, proc.stderr.strip() or "Yetki/systemctl hatası"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    def read_optional_switch(self, attr_name: str) -> bool | None:
        if attr_name not in SAFE_UNIWILL_SWITCHES:
            return None
        val = _read_text(UNIWILL_PLATFORM_DEV / attr_name)
        if val in {"0", "1"}:
            return val == "1"
        return None

    def write_optional_switch(self, attr_name: str, enabled: bool) -> tuple[bool, str]:
        if attr_name not in SAFE_UNIWILL_SWITCHES:
            return False, "Desteklenmeyen nitelik"
        target = UNIWILL_PLATFORM_DEV / attr_name
        if not target.exists():
            return False, f"Nitelik bulunamadı: {target}"
        return _write_text(target, "1\n" if enabled else "0\n")

    def read_usb_c_power_priority(self) -> str | None:
        val = _read_text(UNIWILL_PLATFORM_DEV / "usb_c_power_priority")
        if not val:
            return None
        for token in val.split():
            cleaned = token.strip("[]")
            if token.startswith("[") and cleaned in VALID_USB_C_PRIORITIES:
                return cleaned
        return val if val in VALID_USB_C_PRIORITIES else None

    def write_usb_c_power_priority(self, mode: str) -> tuple[bool, str]:
        if mode not in VALID_USB_C_PRIORITIES:
            return False, f"Geçersiz Type-C güç önceliği: {mode}"
        target = UNIWILL_PLATFORM_DEV / "usb_c_power_priority"
        if not target.exists():
            return False, f"Nitelik bulunamadı: {target}"
        return _write_text(target, f"{mode}\n")


class MockBackend(HardwareBackend):
    """Windows veya VM'de donanımsız test için tam simülasyon arka ucu (--mock)."""

    is_mock = True

    def __init__(self) -> None:
        self._start = time.monotonic()
        self._kbd_rgb: tuple[int, int, int] = (0, 220, 255)
        self._kbd_brightness: int = 4
        self._kbd_last_sig: tuple[int, int, int, int] | None = None
        self._status_rgb: tuple[int, int, int] = (0, 0, 0)
        self._status_brightness: int = 0
        self._charge_type: str = "Standard"
        self._os_power_profile: str = "balanced"
        self._platform_profile: str = "balanced"
        self._cpu_pl1_w: int = 75
        self._cpu_pl2_w: int = 85
        self._ctgp_offset: int = 50
        self._nvidia_powerd_active: bool = True
        self._panel_hz: int = 180
        self._switches: dict[str, bool] = {
            "fn_lock": False,
            "super_key_enable": True,
            "touchpad_toggle_enable": True,
            "usb_powershare_high": False,
            "ac_auto_boot": False,
        }
        self._usb_c_priority: str = "charging"
        self.ec_write_count: int = 0

    def read_telemetry(self) -> TelemetrySnapshot:
        t = time.monotonic() - self._start
        wave = math.sin(t * 0.45)
        profile_boost = {"power-saver": -5.0, "balanced": 0.0, "performance": 6.0}.get(self._os_power_profile, 0.0)
        cpu_temp = 58.0 + profile_boost + 6.0 * wave + random.uniform(-0.8, 0.8)
        cpu_util = int(max(4, min(98, 22 + profile_boost * 2 + 18 * (0.5 + 0.5 * wave))))
        gpu_temp = 49.0 + 4.5 * math.cos(t * 0.35) + random.uniform(-0.6, 0.6)
        fan1 = int(2250 + max(0.0, profile_boost * 80) + 500 * max(0.0, wave) + random.randint(-40, 40))
        fan2 = int(2290 + max(0.0, profile_boost * 80) + 480 * max(0.0, wave) + random.randint(-40, 40))
        gpu_draw = round(28.0 + 42.0 * (0.5 + 0.5 * math.sin(t * 0.3)) + random.uniform(-1.5, 1.5), 1)
        gpu_util = int(max(3, min(99, 18 + 55 * (0.5 + 0.5 * math.sin(t * 0.3)))))
        epp_map = {"power-saver": "power", "balanced": "balance_performance", "performance": "performance"}

        return TelemetrySnapshot(
            cpu_temp_c=round(cpu_temp, 1),
            cpu_util_pct=cpu_util,
            ram_used_gb=11.8,
            ram_total_gb=32.0,
            ram_util_pct=37,
            ssd_temp_c=round(34.5 + 1.2 * math.sin(t * 0.1), 1),
            gpu_temp_ec_c=round(gpu_temp, 1),
            fan_main_rpm=fan1,
            fan_secondary_rpm=fan2,
            gpu_name="NVIDIA GeForce RTX 5070 Laptop GPU (Mock)",
            gpu_temp_nv_c=round(gpu_temp + 1.0, 1),
            gpu_power_draw_w=gpu_draw,
            gpu_power_limit_w=115.0 if self._nvidia_powerd_active else 50.0,
            gpu_power_max_w=115.0,
            gpu_power_default_w=50.0,
            gpu_util_pct=gpu_util,
            gpu_clock_gr_mhz=int(640 + gpu_util * 16),
            gpu_clock_mem_mhz=7001 if gpu_util > 25 else 810,
            gpu_mode_detected="dGPU Only (NVIDIA)",
            battery_capacity_pct=84 if self._charge_type != "Standard" else 100,
            battery_status="Not charging" if self._charge_type == "Trickle" else "Charging",
            battery_current_ma=0.0 if self._charge_type == "Trickle" else 1420.0,
            cpu_epp=epp_map.get(self._os_power_profile, "performance"),
            platform_profile=self._platform_profile,
            platform_profile_choices=["low-power", "balanced", "performance"],
            os_power_profile=self._os_power_profile,
            cpu_pl1_w=self._cpu_pl1_w,
            cpu_pl2_w=self._cpu_pl2_w,
            ctgp_offset=self._ctgp_offset,
            nvidia_powerd_active=self._nvidia_powerd_active,
            panel_refresh_hz=self._panel_hz,
            panel_refresh_choices=[60, 180],
        )

    def read_kbd_led(self) -> LedState:
        return LedState(
            available=True,
            rgb255=self._kbd_rgb,
            brightness=self._kbd_brightness,
            max_brightness=4,
        )

    def write_kbd_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        b = max(0, min(4, int(brightness)))
        r50, g50, b50 = rgb255_to_intensity(rgb255, KBD_MAX_INTENSITY)
        sig = (r50, g50, b50, b)
        if self._kbd_last_sig == sig:
            return True, "Değişiklik yok"
        self._kbd_last_sig = sig
        self._kbd_rgb = rgb255
        self._kbd_brightness = b
        self.ec_write_count += 1
        return True, f"Mock sysfs yazıldı: multi_intensity='{r50} {g50} {b50}', brightness={b}"

    def read_status_led(self) -> LedState:
        return LedState(
            available=True,
            rgb255=self._status_rgb,
            brightness=self._status_brightness,
            max_brightness=200,
        )

    def write_status_led(self, rgb255: tuple[int, int, int], brightness: int) -> tuple[bool, str]:
        self._status_rgb = rgb255
        self._status_brightness = max(0, min(200, int(brightness)))
        self.ec_write_count += 1
        return True, f"Mock status LED yazıldı: brightness={self._status_brightness}"

    def read_charge_type(self) -> tuple[str | None, list[str]]:
        return self._charge_type, list(VALID_CHARGE_TYPES)

    def write_charge_type(self, mode: str) -> tuple[bool, str]:
        if mode not in VALID_CHARGE_TYPES:
            return False, f"Geçersiz pil modu: {mode}"
        self._charge_type = mode
        return True, f"Mock BAT0/charge_types = {mode}"

    def write_platform_profile(self, profile: str) -> tuple[bool, str]:
        if profile not in ("low-power", "balanced", "performance"):
            return False, f"Geçersiz platform_profile: {profile}"
        self._platform_profile = profile
        if profile == "low-power":
            self._cpu_pl1_w, self._cpu_pl2_w, self._ctgp_offset, self._nvidia_powerd_active = 45, 45, 0, False
        elif profile == "balanced":
            self._cpu_pl1_w, self._cpu_pl2_w, self._ctgp_offset, self._nvidia_powerd_active = 75, 85, 50, True
        elif profile == "performance":
            self._cpu_pl1_w, self._cpu_pl2_w, self._ctgp_offset, self._nvidia_powerd_active = 130, 140, 65, True
        return True, f"Mock platform_profile = {profile}"

    def write_os_power_profile(self, profile: str) -> tuple[bool, str]:
        if profile not in VALID_POWER_PROFILES:
            return False, f"Geçersiz güç profili: {profile}"
        self._os_power_profile = profile
        return True, f"Mock sistem güç profili = {profile}"

    def write_cpu_power_limits(self, pl1_w: int, pl2_w: int) -> tuple[bool, str]:
        self._cpu_pl1_w = max(MIN_CPU_PL_W, min(MAX_CPU_PL1_W, int(pl1_w)))
        self._cpu_pl2_w = max(self._cpu_pl1_w, min(MAX_CPU_PL2_W, int(pl2_w)))
        return True, f"Mock CPU PL1/PL2 = {self._cpu_pl1_w}/{self._cpu_pl2_w} W"

    def write_ctgp_offset(self, offset_w: int) -> tuple[bool, str]:
        self._ctgp_offset = max(MIN_CTGP_OFFSET, min(MAX_CTGP_OFFSET, int(offset_w)))
        return True, f"Mock ctgp_offset = {self._ctgp_offset} ({GPU_BASE_TGP_W + self._ctgp_offset} W)"

    def read_nvidia_powerd_active(self) -> bool | None:
        return self._nvidia_powerd_active

    def set_nvidia_powerd(self, enabled: bool) -> tuple[bool, str]:
        self._nvidia_powerd_active = bool(enabled)
        return True, "Mock aktif (~115 W Dynamic Boost)" if enabled else "Mock durduruldu (~50 W sabit)"

    def read_panel_refresh(self) -> tuple[int | None, list[int] | None]:
        return self._panel_hz, [60, 180]

    def write_panel_refresh_rate(self, hz: int) -> tuple[bool, str]:
        if hz not in (60, 180):
            return False, f"Desteklenmeyen yenileme hızı: {hz} Hz"
        self._panel_hz = hz
        return True, f"Mock panel yenileme hızı = {hz} Hz"

    def reboot_to_uefi(self) -> tuple[bool, str]:
        return True, "Mock: UEFI/BIOS yeniden başlatma komutu simüle edildi (systemctl reboot --firmware-setup)"

    def read_optional_switch(self, attr_name: str) -> bool | None:
        return self._switches.get(attr_name)

    def write_optional_switch(self, attr_name: str, enabled: bool) -> tuple[bool, str]:
        if attr_name not in self._switches:
            return False, "Desteklenmeyen nitelik"
        self._switches[attr_name] = bool(enabled)
        return True, f"Mock {attr_name} = {int(enabled)}"

    def read_usb_c_power_priority(self) -> str | None:
        return self._usb_c_priority

    def write_usb_c_power_priority(self, mode: str) -> tuple[bool, str]:
        if mode not in VALID_USB_C_PRIORITIES:
            return False, f"Geçersiz Type-C güç önceliği: {mode}"
        self._usb_c_priority = mode
        return True, f"Mock usb_c_power_priority = {mode}"
