# Slayer Control Center — GameGaraj Slayer X7T-5070 (Linux / CachyOS)

**GameGaraj Slayer X7T-5070** (`Intel i7-14650HX`, `NVIDIA GeForce RTX 5070 Laptop GPU 115W`) için CachyOS (KDE Plasma 6 Wayland, Clang/LLD Linux 7.3+) hedefli, açık kaynaklı kontrol merkezi ve temiz donanım kurulum paketi.

## Kesin Güvenlik Kuralları
1. Doğrulanmamış ham EC yazmaçlarına **ASLA** erişilmez veya yazılmaz; yalnızca ana çekirdekteki `uniwill-laptop` ve standart Linux (`intel-rapl`, `power_supply`, `hwmon`, `powerprofilesctl`, `kscreen-doctor`) arayüzleri kullanılır.
2. `charge_control_end_threshold` (yüzdelik pil şarj sınırı) dosyasına **ASLA** dokunulmaz; yalnızca doğrulanan `BAT0/charge_types` (`Standard`, `Long_Life`, `Trickle`) profilleri kullanılır.
3. Yazılımsal RGB efektleri EC'nin 6 ms gecikme korumasını gözeterek **100–200 ms (5–10 Hz)** hız sınırında çalışır ve uyku modunda otomatik durur.

## Özellikler
- **Gösterge Paneli:** Canlı CPU/GPU sıcaklık & kullanım %, RTX 5070 güç (W/tavan) & MHz, RAM %, NVMe SSD sıcaklığı, Main/Secondary fan RPM, pil durumu ve GPU modu / panel Hz.
- **Klavye RGB & Durum LED'i:** Tam renk çarkı, hazır profiller, 100–200 ms EC hız sınırlı efektler, etkileşimle (interrupt) geri açılan otomatik kapanma zamanlayıcısı ve varsayılan kapalı *Durum LED'i (Deneysel)*.
- **Donanım Güç Profilleri (`platform_profile` / EC `0x0751`) & Özel Mod:** DKMS yamalı `uniwill-laptop` (`manual_control=0`) ile fiziksel mod tuşu otonom (Yeşil / Mavi / Mor) çalışmaya devam eder; uygulama `/sys/firmware/acpi/platform_profile` (`low-power` / `balanced` / `performance`) üzerinden aktif modu canlı okur ve doğrudan değiştirir. Stok çekirdeklerde `Intel RAPL` + `nvidia-powerd` + `powerprofilesctl` yedek yolu çalışır.
- **Pil, Panel & Donanım Anahtarları:** `Standard` / `Long_Life` / `Trickle` pil koruması, `60/180 Hz` panel geçişi, onaylı UEFI/MUX kısayolu, `fn_lock`, `super_key_enable`, `touchpad_toggle_enable`, `usb_powershare_high`, `ac_auto_boot` ve `usb_c_power_priority`.

## Klasör Yapısı
- **`kurulum.sh`** — CachyOS / Arch için tek komutluk tam kurulum betiği.
- **`app/`** — PySide6 (Qt6) masaüstü uygulaması, sistem tepsisi, `--mock` / `--restore` / `--cycle-profile` modları ve `systemd --user` servisi.
- **`system/`** — `modules-load.d`, `modprobe.d` (`force=1`), şifresiz çalışma için `99-slayer-x7t.rules` (udev), `install.sh` ve `uninstall.sh`.
- **`driver-patch/`** — `GAME GARAJ` / `SLAYER X7T-5070` / `X7T V1` DMI yaması, Clang/LLD (`LLVM=1`) DKMS şablonu ve [ANALYSIS.md](driver-patch/ANALYSIS.md).

## Hızlı Başlangıç

### CachyOS / Arch Linux (Tek Komut)
```bash
git clone <repo-url>
cd slayer-control-center
bash kurulum.sh
```

### Windows veya Sanal Makinede Test (`--mock` modu)
```bash
cd app
pip install -r requirements.txt
python main.py --mock
```
