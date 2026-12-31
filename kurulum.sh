#!/usr/bin/env bash
# GameGaraj Slayer X7T-5070 — Tek Komutla CachyOS / Arch Kurulum Betiği
# Kullanım: bash kurulum.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "============================================================"
echo "  Slayer Control Center — Tek Adımda CachyOS Kurulumu"
echo "============================================================"

# 1. Çalıştırma izinlerini ayarla
chmod +x "${SCRIPT_DIR}/system/install.sh" "${SCRIPT_DIR}/system/uninstall.sh"

# 2. Sistem bileşenlerini kur (sudo ister)
echo ""
echo "==> Sistem kurulumu başlatılıyor (sudo şifresi istenebilir)..."
sudo "${SCRIPT_DIR}/system/install.sh"

# 3. Oturum açılışı geri yükleme servisini kullanıcı oturumunda otomatik etkinleştir
echo ""
echo "==> Oturum açılışı geri yükleme servisi etkinleştiriliyor..."
if systemctl --user daemon-reload 2>/dev/null; then
    systemctl --user enable --now slayer-center-restore.service || true
    echo "    slayer-center-restore.service etkinleştirildi."
else
    echo "    Uyarı: systemd kullanıcı oturumu bulunamadı (canlı/chroot ortam olabilir)."
fi

echo ""
echo "============================================================"
echo "  KURULUM TAMAMLANDI!"
echo "  - Uygulamayı açmak için : slayer-control-center"
echo "  - Fiziksel mod tuşu (F14) için KDE Sistem Ayarları ->"
echo "    Kısayollar -> Yeni Komut:"
echo "      Komut   : slayer-control-center --cycle-profile"
echo "      Kısayol : F14"
echo "============================================================"

read -r -p "Slayer Control Center şimdi başlatılsın mı? [E/h]: " ans
if [[ "${ans:-E}" =~ ^[EeYy]$ ]]; then
    nohup slayer-control-center >/dev/null 2>&1 &
    echo "Uygulama arka planda başlatıldı."
fi
