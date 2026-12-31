# Slayer Control Center — GameGaraj Slayer X7T-5070 (Linux / CachyOS)

**GameGaraj Slayer X7T-5070** (`Intel i7-14650HX`, `NVIDIA GeForce RTX 5070 Laptop GPU 115W`) için CachyOS (KDE Plasma 6 Wayland, Clang/LLD Linux 7.3+) hedefli, açık kaynaklı kontrol merkezi ve temiz donanım kurulum paketi.

## Kesin Güvenlik Kuralları
1. Doğrulanmamış ham EC yazmaçlarına **ASLA** erişilmez veya yazılmaz; yalnızca ana çekirdekteki `uniwill-laptop` sysfs arayüzleri kullanılır.
2. `charge_control_end_threshold` (yüzdelik pil şarj sınırı) dosyasına **ASLA** dokunulmaz; yalnızca doğrulanan `BAT0/charge_types` (`Standard`, `Long_Life`, `Trickle`) profilleri kullanılır.
3. Yazılımsal RGB efektleri EC'nin 6 ms gecikme korumasını gözeterek **100–200 ms (5–10 Hz)** hız sınırında çalışır ve uyku modunda otomatik durur.

## Klasör Yapısı
- **`app/`** — PySide6 (Qt6) karanlık buzlu cam masaüstü uygulaması, sistem tepsisi ikonu, `--mock` simülasyon modu ve `systemd` oturum açılışı geri yükleme servisi.
- **`system/`** — Stok çekirdekler için `modules-load.d`, `modprobe.d` (`force=1`), şifresiz çalışma için `99-slayer-x7t.rules` (udev) ve CachyOS `install.sh` / `uninstall.sh` betikleri.
- **`driver-patch/`** — `GAME GARAJ` / `SLAYER X7T-5070` / `X7T V1` DMI kaydını ekleyen upstream uyumlu `.patch`, Clang/LLD (`LLVM=1`) DKMS şablonu ve [ANALYSIS.md](driver-patch/ANALYSIS.md) teknik raporu.

## Hızlı Başlangıç

### Windows veya Sanal Makinede Test (`--mock` modu)
```bash
cd app
pip install -r requirements.txt
python main.py --mock
```

### CachyOS / Arch Linux Kurulumu
```bash
cd system
sudo ./install.sh
```
Ardından kullanıcı oturumunda açılış geri yükleme servisini etkinleştirin:
```bash
systemctl --user daemon-reload
systemctl --user enable --now slayer-center-restore.service
```
