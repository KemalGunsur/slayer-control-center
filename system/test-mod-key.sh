#!/usr/bin/env bash
# GameGaraj Slayer X7T-5070 — Fiziksel Mod Tuşu (F14 / WMI) ve RAPL/cTGP Tanı Betiği
# Kullanım: bash system/test-mod-key.sh

set -u

echo "============================================================"
echo "  1. Mevcut Sysfs İzinleri ve Değerleri (RAPL & cTGP)"
echo "============================================================"
ls -la /sys/bus/platform/devices/INOU0000:00/ctgp_offset 2>&1 || true
echo "  ctgp_offset = $(cat /sys/bus/platform/devices/INOU0000:00/ctgp_offset 2>/dev/null || echo OKUNAMADI)"

ls -la /sys/class/powercap/intel-rapl:0/constraint_0_power_limit_uw /sys/class/powercap/intel-rapl:0/constraint_1_power_limit_uw 2>&1 || true
echo "  PL1 (uW)    = $(cat /sys/class/powercap/intel-rapl:0/constraint_0_power_limit_uw 2>/dev/null || echo OKUNAMADI)"
echo "  PL2 (uW)    = $(cat /sys/class/powercap/intel-rapl:0/constraint_1_power_limit_uw 2>/dev/null || echo OKUNAMADI)"

echo ""
echo "============================================================"
echo "  2. Uniwill WMI Hotkeys Girdi Cihazı Kontrolü"
echo "============================================================"
grep -B1 -A4 -i "Uniwill WMI hotkeys" /proc/bus/input/devices || echo "  Uniwill WMI hotkeys cihazı bulunamadı!"

echo ""
echo "============================================================"
echo "  3. Fiziksel Mod Tuşu Olay Dinleyici (10 saniye)"
echo "     Şimdi fiziksel mod tuşuna 2-3 kez basın..."
echo "============================================================"
if command -v libinput >/dev/null 2>&1; then
    sudo timeout 10 libinput debug-events --show-keycodes 2>&1 | grep -E "KEYBOARD_KEY|F14|PROG" || true
else
    echo "  libinput bulunamadı; dmesg üzerinden WMI olaylarına bakılıyor..."
    dmesg | grep -iE "uniwill|wmi" | tail -n 15
fi

echo ""
echo "  Not: Eğer KEY_F14 (veya başka bir KEY_*) görünüyorsa KDE Sistem Ayarları ->"
echo "  Kısayollar -> Yeni Komut ile 'slayer-control-center --cycle-profile' atayabilirsiniz."
