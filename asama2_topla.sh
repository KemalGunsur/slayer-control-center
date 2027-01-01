#!/usr/bin/env bash
# GameGaraj Slayer X7T-5070 — Tek Komutla Aşama 1/2 Salt-Okunur EC Veri Toplama Betiği
# Kullanım: bash asama2_topla.sh

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="/tmp/uniwill-test"
OUT="$HOME/asama2_ec_rapor.txt"
KVER="$(uname -r)"

echo "============================================================"
echo "  Slayer X7T-5070 — Aşama 1/2 EC Veri Toplama (Salt-Okunur)"
echo "============================================================"

# 1. Çekirdek build dizini ve derleyici kontrolü
if [[ ! -d "/lib/modules/${KVER}/build" ]]; then
    echo "[*] Çekirdek başlıkları kuruluyor (linux-cachyos-headers clang lld llvm)..."
    sudo pacman -S --needed --noconfirm linux-cachyos-headers clang lld llvm || true
fi

if [[ ! -d "/lib/modules/${KVER}/build" ]]; then
    echo ""
    echo "[HATA] /lib/modules/${KVER}/build bulunamadı!"
    echo "       Live ISO çekirdeği (${KVER}) ile depo headers sürümü farklı olabilir."
    echo "       Mevcut build dizinleri:"
    ls -la /lib/modules/
    exit 1
fi

# 2. Wer-Wolf/uniwill-laptop indir, 0001 + 0002 yamalarını uygula ve LLVM=1 ile derle
echo "[*] Sürücü kaynağı hazırlanıyor ve yamalanıyor..."
rm -rf "${WORK_DIR}"
git clone --depth 1 https://github.com/Wer-Wolf/uniwill-laptop.git "${WORK_DIR}"
cd "${WORK_DIR}"
patch -p1 < "${REPO_DIR}/driver-patch/0001-platform-x86-uniwill-Add-GameGaraj-Slayer-X7T-5070.patch"
patch -p1 < "${REPO_DIR}/driver-patch/0002-platform-x86-uniwill-Add-manual-control-param-and-ro-mode-regs.patch"
cp "${REPO_DIR}/driver-patch/Makefile" .

echo "[*] Modül Clang/LLD (LLVM=1) ile derleniyor..."
make KVER="${KVER}" LLVM=1

# 3. Eski modülü kaldır ve manual_control=0 ile yükle
echo "[*] Yamalı modül manual_control=0 ile yükleniyor..."
sudo modprobe -r uniwill-laptop 2>/dev/null || true
sudo insmod ./uniwill-laptop.ko manual_control=0
sleep 1

# 4. RGB / Pil / HWMON doğrulaması
{
    echo "=== SLAYER X7T-5070 ASAMA 1/2 SALT-OKUNUR EC RAPORU ==="
    echo "Kernel       : ${KVER}"
    echo "dmesg        :"
    dmesg | grep -i uniwill | tail -n 5 | sed 's/^/  /'
    echo "0 50 50" | sudo tee /sys/class/leds/uniwill:multicolor:kbd_backlight/multi_intensity >/dev/null
    echo "4" | sudo tee /sys/class/leds/uniwill:multicolor:kbd_backlight/brightness >/dev/null
    echo "RGB test     : intensity=$(cat /sys/class/leds/uniwill:multicolor:kbd_backlight/multi_intensity) | brightness=$(cat /sys/class/leds/uniwill:multicolor:kbd_backlight/brightness)"
    echo "charge_types : $(cat /sys/class/power_supply/BAT0/charge_types 2>/dev/null || echo YOK)"
    echo "hwmon        : $(grep -l '^uniwill$' /sys/class/hwmon/hwmon*/name 2>/dev/null || echo YOK)"
} | tee "${OUT}"

# 5. Fiziksel mod tuşuyla 3 modun EC yazmaçlarını salt-okunur oku
echo ""
for MODE_NAME in "YESIL (Ofis)" "MAVI (Oyun)" "MOR (Extreme)"; do
    read -r -p ">>> Fiziksel mod tuşuna basıp [${MODE_NAME}] moduna al, sonra [Enter]'a bas: "
    sleep 1
    {
        echo ""
        echo "--- MOD: ${MODE_NAME} ---"
        echo "  ec_mode_regs : $(cat /sys/bus/platform/devices/INOU0000:00/ec_mode_regs)"
        echo "  ctgp_offset  : $(cat /sys/bus/platform/devices/INOU0000:00/ctgp_offset 2>/dev/null || echo YOK)"
        echo "  nvidia-smi   : $(nvidia-smi --query-gpu=power.draw,power.limit,power.max_limit,power.default_limit --format=csv,noheader 2>&1 || true)"
    } | tee -a "${OUT}"
done

echo ""
echo "============================================================"
echo "  TAMAMLANDI! Rapor kaydedildi: ${OUT}"
echo "  Aşağıdaki özetin fotoğrafını çekip paylaşabilirsin:"
echo "============================================================"
cat "${OUT}"
