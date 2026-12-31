#!/usr/bin/env bash
# GameGaraj Slayer X7T-5070 — CachyOS Live USB Tek Tıkla Doğrulama Betiği
# Kullanım: bash live_usb_test.sh

set -u

OUT="$HOME/live_test_cikti.txt"

echo "============================================================"
echo "  Slayer X7T-5070 Live USB Donanım Doğrulama (Salt-Okunur)"
echo "============================================================"
echo "[*] uniwill-laptop (force=1) yükleniyor..."
sudo modprobe uniwill-laptop force=1 || echo "[!] modprobe uyarısı (zaten yüklü olabilir)"

{
  echo "=== 1. INOU0000:00 PLATFORM ANAHTARLARI ==="
  for f in fn_lock super_key_enable touchpad_toggle_enable usb_powershare_high ac_auto_boot usb_c_power_priority ctgp_offset breathing_in_suspend; do
    p="/sys/bus/platform/devices/INOU0000:00/$f"
    if [ -r "$p" ]; then
      echo "  $f = $(cat "$p" 2>/dev/null)"
    fi
  done

  echo ""
  echo "=== 2. POWER PROFILES & CPU EPP ==="
  powerprofilesctl list 2>&1 | sed 's/^/  /' || true
  echo "  EPP aktif: $(cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference 2>/dev/null || echo YOK)"

  echo ""
  echo "=== 3. PANEL (KSCREEN-DOCTOR) ==="
  kscreen-doctor -o 2>&1 | grep -E "Output:|Modes:|@" | head -n 6 | sed 's/^/  /' || true

  echo ""
  echo "=== 4. GPU MODU (DRM) & NVIDIA-SMI ==="
  for c in /sys/class/drm/card[0-9]/device/vendor; do
    [ -r "$c" ] && echo "  $c = $(cat "$c")"
  done
  nvidia-smi --query-gpu=name,power.draw,power.limit,power.max_limit,power.default_limit,temperature.gpu,clocks.gr,clocks.mem --format=csv 2>&1 | sed 's/^/  /' || true

  echo ""
  echo "=== 5. PIL (BAT0) ==="
  echo "  charge_types : $(cat /sys/class/power_supply/BAT0/charge_types 2>/dev/null || echo YOK)"
  echo "  capacity     : $(cat /sys/class/power_supply/BAT0/capacity 2>/dev/null || echo YOK)%"
  echo "  status       : $(cat /sys/class/power_supply/BAT0/status 2>/dev/null || echo YOK)"
  echo "  current_now  : $(cat /sys/class/power_supply/BAT0/current_now 2>/dev/null || echo YOK)"
} | tee "$OUT"

echo ""
echo "============================================================"
echo "  Çıktı kaydedildi: $OUT"
echo "  Fiziksel mod tuşuna basıp Enter'a basarak GPU/EPP test et"
echo "  (Çıkmak için Ctrl+C)"
echo "============================================================"

i=1
while read -r -p "Mod tuşuna basıp [Enter]'a bas (#$i): "; do
  {
    echo "--- MOD TUSU DENEME #$i ---"
    nvidia-smi --query-gpu=power.draw,power.limit,power.max_limit,power.default_limit --format=csv,noheader 2>&1 || true
    echo "EPP: $(cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference 2>/dev/null || echo YOK)"
  } | tee -a "$OUT"
  i=$((i + 1))
done
