#!/usr/bin/env python3
"""Slayer Control Center giriş noktası.

Kullanım:
  python main.py              # Gerçek Linux donanımı (sysfs + nvidia-smi)
  python main.py --mock       # Donanımsız simülasyon modu (Windows / VM testi)
  python main.py --restore    # GUI açmadan kayıtlı ayarları geri yükle (systemd servisi)
  python main.py --minimized  # Sistem tepsisinde simge durumunda başlat
"""

from __future__ import annotations

import argparse
import sys

from slayer_center.config import FACTORY_PROFILES, AppConfig, load_config
from slayer_center.hardware import HardwareBackend, MockBackend, SysfsBackend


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
            platform_profile=str(prof.get("platform_profile", "")),
        )
    return backend.apply_performance_profile(
        mode="custom",
        pl1_w=cfg.performance.custom_pl1_w,
        pl2_w=cfg.performance.custom_pl2_w,
        ctgp_offset=cfg.performance.custom_ctgp_offset,
        os_profile="balanced",
        dynamic_boost=cfg.performance.custom_ctgp_offset > 0,
    )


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GameGaraj Slayer X7T-5070 Control Center")
    parser.add_argument("--mock", action="store_true", help="Donanım olmadan simülasyon modunda çalıştır")
    parser.add_argument("--restore", action="store_true", help="Kayıtlı tercihleri uygula ve çık (systemd servisi)")
    parser.add_argument("--minimized", action="store_true", help="Sistem tepsisinde gizli başlat")
    args = parser.parse_args(argv)

    backend: HardwareBackend = MockBackend() if args.mock else SysfsBackend()

    if args.restore:
        return restore_only(backend)

    # PySide6 yalnızca GUI modunda içe aktarılır (--restore saf Python ile hızlı çalışır)
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication
    from slayer_center.theme import DARK_GLASS_QSS
    from slayer_center.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Slayer Control Center")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(DARK_GLASS_QSS)

    server_name = "slayer-control-center-ipc-mock" if args.mock else "slayer-control-center-ipc"
    probe = QLocalSocket()
    probe.connectToServer(server_name)
    if probe.waitForConnected(200):
        probe.write(b"SHOW")
        probe.flush()
        probe.waitForBytesWritten(200)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(server_name)
    ipc_server = QLocalServer(app)
    ipc_server.listen(server_name)

    cfg = load_config()
    window = MainWindow(backend=backend, config=cfg)

    def _on_ipc_connection() -> None:
        conn = ipc_server.nextPendingConnection()
        if conn is not None:
            conn.close()
            conn.deleteLater()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    ipc_server.newConnection.connect(_on_ipc_connection)

    if not (args.minimized or cfg.start_minimized):
        window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
