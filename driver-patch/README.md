# `driver-patch/` — İsteğe Bağlı DKMS ve Upstream Yama Şablonu

Bu klasör, `Wer-Wolf/uniwill-laptop` sürücüsüne **GameGaraj Slayer X7T-5070** (`GAME GARAJ` / `SLAYER X7T-5070` / `X7T V1`) DMI kaydını ekleyerek `options uniwill-laptop force=1` ihtiyacını ortadan kaldıran yamayı ve **CachyOS (Clang/LLD, `LLVM=1`)** uyumlu DKMS şablonunu içerir.

> **Not:** Stok CachyOS çekirdeğinde `system/` klasöründeki `force=1` yapılandırması zaten sorunsuz çalışmaktadır. Bu DKMS paketi yalnızca `force=1` uyarısı olmadan yerel DMI tanıma veya upstream Linux çekirdeğine yama hazırlamak isteyenler için isteğe bağlıdır.

## 1. Yama Uygulama ve DKMS Kurulumu (CachyOS)

```bash
# 1. Çekirdek başlıkları ve Clang/LLD araçlarının kurulu olduğundan emin olun
sudo pacman -S --needed linux-cachyos-headers dkms clang lld llvm

# 2. Wer-Wolf/uniwill-laptop kaynağını alın ve yamaları uygulayın
git clone https://github.com/Wer-Wolf/uniwill-laptop.git /tmp/uniwill-src
cd /tmp/uniwill-src
patch -p1 < /path/to/slayer-control-center/driver-patch/0001-platform-x86-uniwill-Add-GameGaraj-Slayer-X7T-5070.patch
# İsteğe bağlı (Aşama 1): Fiziksel mod tuşunu otonom tutmak (manual_control=0) ve
# salt-okunur ec_mode_regs tanısı eklemek için ikinci yamayı da uygulayın:
patch -p1 < /path/to/slayer-control-center/driver-patch/0002-platform-x86-uniwill-Add-manual-control-param-and-ro-mode-regs.patch

# 3. Clang/LLD uyumlu Makefile ve dkms.conf dosyalarını kopyalayın
cp /path/to/slayer-control-center/driver-patch/Makefile .
cp /path/to/slayer-control-center/driver-patch/dkms.conf .

# 4. DKMS ile kurun
sudo mkdir -p /usr/src/uniwill-laptop-slayer-x7t-0.1.0
sudo cp -r uniwill-acpi.c uniwill-wmi.c uniwill-wmi.h Makefile dkms.conf /usr/src/uniwill-laptop-slayer-x7t-0.1.0/
sudo dkms add -m uniwill-laptop-slayer-x7t -v 0.1.0
sudo dkms build -m uniwill-laptop-slayer-x7t -v 0.1.0
sudo dkms install -m uniwill-laptop-slayer-x7t -v 0.1.0
```

## 2. Güvenlik ve Analiz
Ayrıntılı ACPI/DSDT, `uniwill-laptop` ve Windows Kontrol Merkezi özellik karşılaştırması için [ANALYSIS.md](ANALYSIS.md) dosyasına bakın.
