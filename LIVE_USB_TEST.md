# CachyOS Live USB — Donanım Doğrulama ve Canlı Test Rehberi

Live USB'yi açtıktan sonra bu komutları sırasıyla terminalde çalıştırıp oluşan çıktıyı paylaşabilirsiniz. Tüm doğrulama komutları **salt-okunur (sıfır riskli)** yapıdadır.

---

## 1. Sürücüyü Yükle ve Temel Doğrulama Çıktısını Al

Bu blok çıktıyı hem ekrana yazar hem de kolayca paylaşabilmeniz için `~/live_test_cikti.txt` dosyasına kaydeder:

```bash
sudo modprobe uniwill-laptop force=1

{
  echo "=== INOU0000:00 SYSFS ==="
  ls -la /sys/bus/platform/devices/INOU0000:00/

  echo "=== PLATFORM ANAHTAR DEGERLERI ==="
  for f in fn_lock super_key_enable touchpad_toggle_enable usb_powershare_high ac_auto_boot usb_c_power_priority ctgp_offset; do
    if [ -r "/sys/bus/platform/devices/INOU0000:00/$f" ]; then
      echo "$f: $(cat /sys/bus/platform/devices/INOU0000:00/$f)"
    fi
  done

  echo "=== POWER PROFILES ==="
  powerprofilesctl list 2>&1 || true

  echo "=== CPU EPP ==="
  cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference 2>&1 || true
  cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_available_preferences 2>&1 || true

  echo "=== PANEL (KSCREEN-DOCTOR) ==="
  kscreen-doctor -o 2>&1 || true

  echo "=== DRM / GPU MODU ==="
  for c in /sys/class/drm/card[0-9]/device/vendor; do
    [ -r "$c" ] && echo "$c: $(cat "$c")"
  done

  echo "=== NVIDIA-SMI (ILK DURUM) ==="
  nvidia-smi --query-gpu=name,power.draw,power.limit,power.max_limit,power.default_limit,temperature.gpu,clocks.gr,clocks.mem --format=csv 2>&1 || true

  echo "=== BAT0 CHARGE TYPES & CURRENT ==="
  cat /sys/class/power_supply/BAT0/charge_types 2>&1 || true
  cat /sys/class/power_supply/BAT0/capacity 2>&1 || true
  cat /sys/class/power_supply/BAT0/status 2>&1 || true
  cat /sys/class/power_supply/BAT0/current_now 2>&1 || true
} | tee ~/live_test_cikti.txt
```

---

## 2. Fiziksel Mod Tuşu Testi

Klavye üzerindeki **fiziksel mod tuşuna** her bastığınızda (Ofis / Oyun / Turbo geçişinde) şu komutu bir kez çalıştırın:

```bash
nvidia-smi --query-gpu=power.draw,power.limit,power.max_limit,power.default_limit --format=csv
cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference
```

---

## 3. Uygulamayı Live USB Üzerinde Canlı Test Etme (İsteğe Bağlı)

Live USB RAM üzerinde çalıştığı için diskinize kalıcı değişiklik yapmadan uygulamayı gerçek donanımda deneyebilirsiniz:

```bash
chmod +x system/install.sh system/uninstall.sh
cd system && sudo ./install.sh
slayer-control-center
```

> **Not:** `Long_Life` ve `Trickle` pil modlarını denerken şarjın hangi yüzde (`%`) civarında durduğunu not alırsanız arayüz açıklamalarına gerçek kesme yüzdelerini de ekleyebiliriz.
