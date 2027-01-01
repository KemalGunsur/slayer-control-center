#!/usr/bin/env bash
set -euo pipefail

# GameGaraj Slayer X7T-5070 — Kaldırma Betiği

if [[ "${EUID}" -ne 0 ]]; then
    echo "Lütfen bu betiği root olarak çalıştırın: sudo ./uninstall.sh"
    exit 1
fi

TARGET_USER="${SUDO_USER:-}"

echo "==> Sistem yapılandırma dosyaları kaldırılıyor..."
rm -f /etc/modules-load.d/slayer-x7t.conf
rm -f /etc/modprobe.d/slayer-x7t.conf
rm -f /etc/udev/rules.d/99-slayer-x7t.rules
rm -f /etc/polkit-1/rules.d/50-slayer-nvidia-powerd.rules
rm -f /usr/local/bin/slayer-control-center
rm -f /usr/share/applications/slayer-center.desktop
rm -rf /opt/slayer-control-center

if [[ -n "${TARGET_USER}" && "${TARGET_USER}" != "root" ]]; then
    TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
    rm -f "${TARGET_HOME}/.config/systemd/user/slayer-center-restore.service"
    echo "    Kullanıcı servisi kaldırıldı (~/.config/systemd/user/slayer-center-restore.service)."
    echo "    Not: Kullanıcı tercihleriniz (~/.config/slayer-center/config.json) korundu."
fi

udevadm control --reload-rules
echo "Kaldırma işlemi tamamlandı."
