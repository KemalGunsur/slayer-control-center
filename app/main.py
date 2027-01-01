#!/usr/bin/env python3
"""Slayer Control Center giriş noktası.

Kullanım:
  python main.py                  # Gerçek Linux donanımı (sysfs + nvidia-smi)
  python main.py --mock           # Donanımsız simülasyon modu (Windows / VM testi)
  python main.py --restore        # GUI açmadan kayıtlı ayarları geri yükle (systemd servisi)
  python main.py --cycle-profile  # Fiziksel mod tuşu (F14): Ofis → Oyun → Extreme + OSD
  python main.py --minimized      # Sistem tepsisinde simge durumunda başlat
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

from slayer_center.config import FACTORY_PROFILES, GPU_BASE_TGP_W, AppConfig, load_config, save_config
from slayer_center.hardware import HardwareBackend, MockBackend, SysfsBackend

CYCLE_ORDER = ("office", "gaming", "extreme")


def _apply_config_perf(backend: HardwareBackend, cfg: AppConfig) -> tuple[bool, str]:
    mode = cfg.performance.mode
    if mode in FACTORY_PROFILES:
        prof = FACTORY_PROFILES[mode]
        return backend.apply_performance_profile(
            mode=mode,
            pl1_w=int(prof["pl1_w"]),
            pl2_w=int(prof["pl2_w"]),
            ctgp_offset=int(prof["ctgp_offset"]),
            os_profile=str(prof["os_profile"]),
            dynamic_boost=bool(prof.get("dynamic_boost", True)),
        )
    return backend.apply_performance_profile(
        mode="custom",
        pl1_w=cfg.performance.custom_pl1_w,
        pl2_w=cfg.performance.custom_pl2_w,
        ctgp_offset=cfg.performance.custom_ctgp_offset,
        os_profile="balanced",
        dynamic_boost=cfg.performance.custom_ctgp_offset > 0,
    )


def _send_osd_notification(title: str, body: str) -> None:
    if sys.platform == "linux" and shutil.which("notify-send"):
        try:
            subprocess.run(
                [
                    "notify-send",
                    "-a",
                    "Slayer Control Center",
                    "-u",
                    "low",
                    "-t",
                    "2200",
                    "-h",
                    "string:x-canonical-private-synchronous:slayer-power-mode",
                    title,
                    body,
                ],
                timeout=1.5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass


def _notify_running_gui(server_name: str, command: bytes) -> bool:
    try:
        from PySide6.QtNetwork import QLocalSocket
    except ImportError:
        return False
    sock = QLocalSocket()
    sock.connectToServer(server_name)
    if sock.waitForConnected(200):
        sock.write(command)
        sock.flush()
        sock.waitForBytesWritten(200)
        sock.disconnectFromServer()
        return True
    return False


def restore_only(backend: HardwareBackend) -> int:
    """~/.config/slayer-center/config.json ayarlarını GUI açmadan donanıma uygular."""
    cfg = load_config()
    r, g, b = cfg.keyboard.color
    ok_kbd, msg_kbd = backend.write_kbd_led((r, g, b), cfg.keyboard.brightness)
    print(f"[slayer-center] Klavye RGB: {msg_kbd}")

    if cfg.status_led.experimental_enabled:
        sr, sg, sb = cfg.status_led.color
        ok_st, msg_st = backend.write_status_led((sr, sg, sb), cfg.status_led.brightness)
        print(f"[slayer-center] Durum LED (Deneysel): {msg_st}")
    else:
        ok_st = True

    ok_bat, msg_bat = backend.write_charge_type(cfg.battery_charge_type)
    print(f"[slayer-center] Pil Koruma ({cfg.battery_charge_type}): {msg_bat}")

    _ok_perf, msg_perf = _apply_config_perf(backend, cfg)
    print(f"[slayer-center] Güç Profili: {msg_perf}")

    return 0 if (ok_kbd and ok_st and ok_bat) else 1


def cycle_profile(backend: HardwareBackend, is_mock: bool) -> int:
    """Fiziksel mod tuşu (F14): Ofis → Oyun → Extreme sırasıyla geçiş yapıp OSD gösterir."""
    cfg = load_config()
    cur = cfg.performance.mode
    if cur in CYCLE_ORDER:
        next_mode = CYCLE_ORDER[(CYCLE_ORDER.index(cur) + 1) % len(CYCLE_ORDER)]
    else:
        next_mode = CYCLE_ORDER[0]

    cfg.performance.mode = next_mode
    ok, msg = _apply_config_perf(backend, cfg)
    try:
        save_config(cfg)
    except OSError:
        pass

    prof = FACTORY_PROFILES[next_mode]
    db_on = bool(prof.get("dynamic_boost", True))
    gpu_txt = "GPU Dynamic Boost (~115 W)" if db_on else "GPU Sabit (~50 W)"
    osd_title = f"Slayer Mod: {prof['label']}"
    osd_body = f"CPU {prof['pl1_w']}/{prof['pl2_w']} W  •  {gpu_txt}"
    if not ok:
        osd_body += " (kısmi uyarı)"
    _send_osd_notification(osd_title, osd_body)

    server_name = "slayer-control-center-ipc-mock" if is_mock else "slayer-control-center-ipc"
    _notify_running_gui(server_name, b"SYNC")

    print(f"[slayer-center] {msg}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GameGaraj Slayer X7T-5070 Control Center")
    parser.add_argument("--mock", action="store_true", help="Donanım olmadan simülasyon modunda çalıştır")
    parser.add_argument("--restore", action="store_true", help="Kayıtlı tercihleri uygula ve çık (systemd servisi)")
    parser.add_argument(
        "--cycle-profile",
        action="store_true",
        help="Fiziksel mod tuşu (F14): Ofis → Oyun → Extreme geçişi yap ve OSD göster",
    )
    parser.add_argument("--minimized", action="store_true", help="Sistem tepsisinde gizli başlat")
    args = parser.parse_args(argv)

    backend: HardwareBackend = MockBackend() if args.mock else SysfsBackend()

    if args.restore:
        return restore_only(backend)

    if args.cycle_profile:
        return cycle_profile(backend, is_mock=args.mock)

    # PySide6 yalnızca GUI modunda içe aktarılır (--restore ve --cycle-profile hızlı çalışır)
    from PySide6.QtNetwork import QLocalServer
    from PySide6.QtWidgets import QApplication
    from slayer_center.theme import DARK_GLASS_QSS
    from slayer_center.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Slayer Control Center")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(DARK_GLASS_QSS)

    server_name = "slayer-control-center-ipc-mock" if args.mock else "slayer-control-center-ipc"
    if _notify_running_gui(server_name, b"SHOW"):
        return 0

    QLocalServer.removeServer(server_name)
    ipc_server = QLocalServer(app)
    ipc_server.listen(server_name)

    cfg = load_config()
    window = MainWindow(backend=backend, config=cfg)

    def _on_ipc_connection() -> None:
        conn = ipc_server.nextPendingConnection()
        cmd = b"SHOW"
        if conn is not None:
            if conn.waitForReadyRead(150):
                cmd = bytes(conn.readAll()).strip() or b"SHOW"
            conn.close()
            conn.deleteLater()
        if cmd == b"SYNC":
            window.reload_external_profile()
        else:
            window.showNormal()
            window.raise_()
            window.activateWindow()

    ipc_server.newConnection.connect(_on_ipc_connection)

    if not (args.minimized or cfg.start_minimized):
        window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
