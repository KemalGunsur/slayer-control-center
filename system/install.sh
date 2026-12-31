#!/usr/bin/env bash
set -euo pipefail

# GameGaraj Slayer X7T-5070 — CachyOS / Arch Linux Kurulum Betiği

if [[ "${EUID}" -ne 0 ]]; then
    echo "Lütfen bu betiği root olarak çalıştırın: sudo ./install.sh"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INSTALL_DIR="/opt/slayer-control-center"
TARGET_USER="${SUDO_USER:-}"

echo "==> [1/6] Bağımlılık kontrolü (python-pyside6)"
if ! python3 -c "import PySide6" 2>/dev/null; then
    echo "    PySide6 bulunamadı; pacman ile 'pyside6' kuruluyor..."
    pacman -Sy --needed --noconfirm pyside6
else
    echo "    PySide6 zaten kurulu."
fi

echo "==> [2/6] Çekirdek modülü yapılandırması (/etc/modules-load.d ve /etc/modprobe.d)"
install -Dm644 "${SCRIPT_DIR}/etc/modules-load.d/slayer-x7t.conf" /etc/modules-load.d/slayer-x7t.conf
install -Dm644 "${SCRIPT_DIR}/etc/modprobe.d/slayer-x7t.conf" /etc/modprobe.d/slayer-x7t.conf

echo "==> [3/6] Şifresiz çalışma için udev kuralları (/etc/udev/rules.d/99-slayer-x7t.rules)"
install -Dm644 "${SCRIPT_DIR}/etc/udev/rules.d/99-slayer-x7t.rules" /etc/udev/rules.d/99-slayer-x7t.rules

echo "==> [4/6] Slayer Control Center kurulumu (${INSTALL_DIR})"
rm -rf "${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}"
cp -r "${REPO_ROOT}/app" "${INSTALL_DIR}/app"
chmod +x "${INSTALL_DIR}/app/main.py"

cat <<'EOF' > /usr/local/bin/slayer-control-center
#!/usr/bin/env bash
exec /usr/bin/python3 /opt/slayer-control-center/app/main.py "$@"
EOF
chmod 755 /usr/local/bin/slayer-control-center

install -Dm644 "${REPO_ROOT}/app/systemd/slayer-center.desktop" /usr/share/applications/slayer-center.desktop

echo "==> [5/6] Modül yükleme ve udev kurallarını tetikleme"
if ! lsmod | grep -q '^uniwill_laptop'; then
    modprobe uniwill-laptop force=1 || echo "    Uyarı: modprobe başarısız oldu (yeniden başlatma gerekebilir)."
fi
udevadm control --reload-rules
udevadm trigger --subsystem-match=leds --subsystem-match=power_supply --subsystem-match=platform --subsystem-match=powercap

echo "==> [6/6] Oturum açılışında ayar geri yükleme servisi (systemd --user)"
if [[ -n "${TARGET_USER}" && "${TARGET_USER}" != "root" ]]; then
    TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
    USER_UNIT_DIR="${TARGET_HOME}/.config/systemd/user"
    mkdir -p "${USER_UNIT_DIR}"
    cp "${REPO_ROOT}/app/systemd/slayer-center-restore.service" "${USER_UNIT_DIR}/slayer-center-restore.service"
    chown -R "${TARGET_USER}:${TARGET_USER}" "${TARGET_HOME}/.config/systemd"

    if id -nG "${TARGET_USER}" | grep -qw wheel; then
        echo "    Kullanıcı (${TARGET_USER}) 'wheel' grubunda — şifresiz sysfs erişimi hazır."
    else
        echo "    Uyarı: ${TARGET_USER} 'wheel' grubunda değil! Eklemek için: sudo usermod -aG wheel ${TARGET_USER}"
    fi

    echo "    Servisi etkinleştirmek için oturumunuzda şu komutu çalıştırın:"
    echo "      systemctl --user daemon-reload && systemctl --user enable --now slayer-center-restore.service"
else
    echo "    SUDO_USER algılanamadı; kullanıcı servisini manuel kurun:"
    echo "      mkdir -p ~/.config/systemd/user"
    echo "      cp ${INSTALL_DIR}/app/systemd/slayer-center-restore.service ~/.config/systemd/user/"
    echo "      systemctl --user daemon-reload && systemctl --user enable --now slayer-center-restore.service"
fi

echo ""
echo "Kurulum tamamlandı! Başlatmak için: slayer-control-center"
echo "Fiziksel mod tuşu (F14) için KDE Sistem Ayarları -> Kısayollar -> Yeni Komut:"
echo "  Komut: slayer-control-center --cycle-profile   |   Kısayol: F14"
