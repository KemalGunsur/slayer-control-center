#!/usr/bin/env bash
set -euo pipefail

# GameGaraj Slayer X7T-5070 — CachyOS / Arch Linux Güvenli Kurulum Betiği
# ÖNEMLİ: Kısmi güncelleme (pacman -Sy <paket>) ASLA yapılmaz; sistem Qt6'sı korunur.

if [[ "${EUID}" -ne 0 ]]; then
    echo "Lütfen bu betiği root olarak çalıştırın: sudo ./install.sh"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INSTALL_DIR="/opt/slayer-control-center"
VENV_DIR="${INSTALL_DIR}/.venv"
TARGET_USER="${SUDO_USER:-}"
PYTHON_BIN="/usr/bin/python3"
KVER="$(uname -r)"
DKMS_NAME="uniwill-laptop-slayer-x7t"
DKMS_VER="0.1.0"
DKMS_INSTALLED=0

is_live_usb() {
    [[ -d /run/archiso ]] || [[ "${TARGET_USER}" == "liveuser" ]] || grep -q "archisobasedir=" /proc/cmdline 2>/dev/null
}

setup_isolated_venv() {
    echo "    -> İzole Python sanal ortamı oluşturuluyor (${VENV_DIR})..."
    echo "       (Sistemdeki Qt6 / KDE Plasma kütüphanelerine HİÇ dokunulmaz.)"
    mkdir -p "${INSTALL_DIR}"
    rm -rf "${VENV_DIR}"
    python3 -m venv "${VENV_DIR}"
    "${VENV_DIR}/bin/pip" install --upgrade pip >/dev/null
    "${VENV_DIR}/bin/pip" install -r "${REPO_ROOT}/app/requirements.txt"
    PYTHON_BIN="${VENV_DIR}/bin/python3"
    echo "    -> İzole PySide6 kurulumu tamamlandı."
}

install_dkms_driver() {
    echo "==> [2/7] DKMS sürücü yaması kontrolü (0x0751 platform_profile + manual_control=0)"
    local missing_tools=()
    for cmd in git patch make dkms clang lld llvm-ar; do
        if ! command -v "${cmd}" >/dev/null 2>&1; then
            missing_tools+=("${cmd}")
        fi
    done

    if [[ ! -d "/lib/modules/${KVER}/build" ]]; then
        echo "    [UYARI] Çalışan çekirdek (${KVER}) için /lib/modules/${KVER}/build bulunamadı!"
        echo "            Yüklü linux-cachyos-headers sürümü çalışan çekirdekten farklı veya eksik olabilir."
        echo "            (Çözüm: 'sudo pacman -Syu && sudo pacman -S --needed linux-cachyos-headers dkms patch make clang lld llvm' sonrası yeniden başlatın.)"
        echo "            DKMS kurulumu atlanıyor; stok çekirdek 'force=1' yedek modunda devam edilecek."
        return 0
    fi

    if [[ ${#missing_tools[@]} -gt 0 ]]; then
        echo "    [UYARI] DKMS derlemesi için eksik araçlar: ${missing_tools[*]}"
        echo "            Kurmak için: sudo pacman -S --needed git patch make dkms clang lld llvm"
        echo "            DKMS kurulumu atlanıyor; stok çekirdek 'force=1' yedek modunda devam edilecek."
        return 0
    fi

    local src_dir="/usr/src/${DKMS_NAME}-${DKMS_VER}"
    local tmp_clone="/tmp/uniwill-dkms-src"
    rm -rf "${tmp_clone}"
    if ! git clone --depth 1 https://github.com/Wer-Wolf/uniwill-laptop.git "${tmp_clone}"; then
        echo "    [UYARI] Wer-Wolf/uniwill-laptop indirilemedi; DKMS atlanıyor."
        return 0
    fi

    pushd "${tmp_clone}" >/dev/null
    patch -p1 < "${REPO_ROOT}/driver-patch/0001-platform-x86-uniwill-Add-GameGaraj-Slayer-X7T-5070.patch"
    patch -p1 < "${REPO_ROOT}/driver-patch/0002-platform-x86-uniwill-Add-manual-control-param-and-ro-mode-regs.patch"
    popd >/dev/null

    dkms remove -m "${DKMS_NAME}" -v "${DKMS_VER}" --all >/dev/null 2>&1 || true
    rm -rf "${src_dir}"
    mkdir -p "${src_dir}"
    cp "${tmp_clone}/uniwill-acpi.c" "${tmp_clone}/uniwill-wmi.c" "${tmp_clone}/uniwill-wmi.h" "${src_dir}/"
    cp "${REPO_ROOT}/driver-patch/Makefile" "${REPO_ROOT}/driver-patch/dkms.conf" "${src_dir}/"
    rm -rf "${tmp_clone}"

    if dkms add -m "${DKMS_NAME}" -v "${DKMS_VER}" && \
       dkms build -m "${DKMS_NAME}" -v "${DKMS_VER}" -k "${KVER}" && \
       dkms install -m "${DKMS_NAME}" -v "${DKMS_VER}" -k "${KVER}"; then
        DKMS_INSTALLED=1
        depmod -a "${KVER}"
        echo "    [OK] DKMS sürücüsü (${KVER}) başarıyla kuruldu."
    else
        echo "    [UYARI] DKMS derlemesi başarısız oldu; stok çekirdek 'force=1' yedek modunda devam edilecek."
    fi
}

echo "==> [1/7] PySide6 / Qt6 uyumluluk kontrolü"
if python3 -c "import PySide6.QtWidgets, PySide6.QtNetwork" 2>/dev/null; then
    echo "    Sistem PySide6 zaten kurulu ve sağlıklı çalışıyor."
    PYTHON_BIN="/usr/bin/python3"
else
    INSTALLED_QT6="$(pacman -Q qt6-base 2>/dev/null | awk '{print $2}' | cut -d. -f1-2 || true)"
    REPO_PYSIDE="$(pacman -Si pyside6 2>/dev/null | awk '/^Version/{print $3; exit}' | cut -d. -f1-2 || true)"

    if is_live_usb; then
        echo "    [UYARI] Live USB ortamı algılandı — sistem Qt6'sını korumak için izole venv kuruluyor."
        setup_isolated_venv
    elif [[ -n "${INSTALLED_QT6}" && -n "${REPO_PYSIDE}" && "${INSTALLED_QT6}" != "${REPO_PYSIDE}" ]]; then
        echo "    [UYARI] Qt6 sürüm uyumsuzluğu (qt6-base=${INSTALLED_QT6} vs pyside6=${REPO_PYSIDE}) — izole venv kuruluyor."
        setup_isolated_venv
    elif [[ -z "${REPO_PYSIDE}" ]]; then
        echo "    [UYARI] Yerel pacman veritabanında pyside6 sürümü okunamadı — izole venv kuruluyor."
        setup_isolated_venv
    else
        echo "    qt6-base (${INSTALLED_QT6}) ile pyside6 (${REPO_PYSIDE}) uyumlu görünüyor."
        echo "    [1] Sistem paketi kur (pacman -S --needed pyside6)"
        echo "    [2] İzole Python venv kur (Önerilen — sistem Qt6'sına dokunmaz)"
        read -r -p "    Seçiminiz [2]: " choice || choice="2"
        if [[ "${choice:-2}" == "1" ]]; then
            pacman -S --needed --noconfirm pyside6
            if python3 -c "import PySide6.QtWidgets, PySide6.QtNetwork" 2>/dev/null; then
                PYTHON_BIN="/usr/bin/python3"
            else
                setup_isolated_venv
            fi
        else
            setup_isolated_venv
        fi
    fi
fi

install_dkms_driver

echo "==> [3/7] Çekirdek modülü yapılandırması (/etc/modules-load.d ve /etc/modprobe.d)"
install -Dm644 "${SCRIPT_DIR}/etc/modules-load.d/slayer-x7t.conf" /etc/modules-load.d/slayer-x7t.conf
if [[ "${DKMS_INSTALLED}" -eq 1 ]]; then
    install -Dm644 "${SCRIPT_DIR}/etc/modprobe.d/slayer-x7t.conf" /etc/modprobe.d/slayer-x7t.conf
else
    # Stok çekirdek yedek yapılandırması
    printf "# Stok çekirdek yedek ayarı (DKMS kurulmadığı için force=1)\noptions uniwill-laptop force=1\n" \
        > /etc/modprobe.d/slayer-x7t.conf
    chmod 644 /etc/modprobe.d/slayer-x7t.conf
fi

echo "==> [4/7] Şifresiz çalışma için udev ve Polkit kuralları"
install -Dm644 "${SCRIPT_DIR}/etc/udev/rules.d/99-slayer-x7t.rules" /etc/udev/rules.d/99-slayer-x7t.rules
install -Dm644 "${SCRIPT_DIR}/etc/polkit-1/rules.d/50-slayer-nvidia-powerd.rules" /etc/polkit-1/rules.d/50-slayer-nvidia-powerd.rules

echo "==> [5/7] Slayer Control Center kurulumu (${INSTALL_DIR})"
mkdir -p "${INSTALL_DIR}"
rm -rf "${INSTALL_DIR}/app"
cp -r "${REPO_ROOT}/app" "${INSTALL_DIR}/app"
chmod +x "${INSTALL_DIR}/app/main.py"

cat <<EOF > /usr/local/bin/slayer-control-center
#!/usr/bin/env bash
exec "${PYTHON_BIN}" /opt/slayer-control-center/app/main.py "\$@"
EOF
chmod 755 /usr/local/bin/slayer-control-center

sed "s|^Exec=.*|Exec=/usr/local/bin/slayer-control-center|" \
    "${REPO_ROOT}/app/systemd/slayer-center.desktop" > /usr/share/applications/slayer-center.desktop
chmod 644 /usr/share/applications/slayer-center.desktop

echo "==> [6/7] Modülü modprobe ile yükleme ve udev kurallarını tetikleme"
modprobe -r uniwill-laptop 2>/dev/null || true
if ! modprobe uniwill-laptop; then
    echo "    Uyarı: modprobe uniwill-laptop başarısız oldu (yeniden başlatma gerekebilir)."
fi
udevadm control --reload-rules
udevadm trigger --subsystem-match=leds --subsystem-match=power_supply --subsystem-match=platform --subsystem-match=powercap --subsystem-match=platform-profile
if [[ -e /sys/firmware/acpi/platform_profile ]]; then
    chgrp wheel /sys/firmware/acpi/platform_profile || true
    chmod 0664 /sys/firmware/acpi/platform_profile || true
fi

echo "==> [7/7] Oturum açılışında ayar geri yükleme servisi (systemd --user)"
if [[ -n "${TARGET_USER}" && "${TARGET_USER}" != "root" ]]; then
    TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
    USER_UNIT_DIR="${TARGET_HOME}/.config/systemd/user"
    mkdir -p "${USER_UNIT_DIR}"
    sed "s|^ExecStart=.*|ExecStart=/usr/local/bin/slayer-control-center --restore|" \
        "${REPO_ROOT}/app/systemd/slayer-center-restore.service" > "${USER_UNIT_DIR}/slayer-center-restore.service"
    chown -R "${TARGET_USER}:${TARGET_USER}" "${TARGET_HOME}/.config/systemd"

    if id -nG "${TARGET_USER}" | grep -qw wheel; then
        echo "    Kullanıcı (${TARGET_USER}) 'wheel' grubunda — şifresiz sysfs erişimi hazır."
    else
        echo "    Uyarı: ${TARGET_USER} 'wheel' grubunda değil! Eklemek için: sudo usermod -aG wheel ${TARGET_USER}"
    fi
else
    echo "    SUDO_USER algılanamadı; kullanıcı servisini manuel kurun."
fi

# NVIDIA Dynamic Boost (nvidia-powerd.service) kontrolü — hata verse bile kurulumu durdurmaz
if ! is_live_usb && command -v systemctl >/dev/null 2>&1; then
    if systemctl list-unit-files nvidia-powerd.service 2>/dev/null | grep -q "nvidia-powerd.service"; then
        if systemctl is-active --quiet nvidia-powerd.service 2>/dev/null; then
            echo "    [OK] nvidia-powerd.service aktif (NVIDIA Dynamic Boost etkin)."
        else
            echo "    [BİLGİ] nvidia-powerd.service sistemde mevcut ancak kapalı (Dynamic Boost için önerilir):"
            echo "            sudo systemctl enable --now nvidia-powerd.service"
        fi
    fi
fi

echo ""
echo "Kurulum tamamlandı! (Python: ${PYTHON_BIN} | DKMS: ${DKMS_INSTALLED})"
echo "Başlatmak için: slayer-control-center"
