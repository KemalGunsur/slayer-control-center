# GameGaraj Slayer X7T-5070 — Donanım, ACPI ve `uniwill-laptop` Özellik Analizi

Bu rapor; sistem raporu (`ozet.txt`), ACPI tabloları (`dsdt.dat`, `ssdt*.dat`), `Wer-Wolf/uniwill-laptop` sürücü kaynak kodu (`uniwill-acpi.c`, `uniwill-wmi.c`, `uniwill-wmi.h`) ve Windows GameGaraj Kontrol Merkezi (`ControlCenterX 5.62.60.51`) referans alınarak hazırlanmıştır.

---

## 1. Doğrulanmış Sistem ve Donanım Kimliği

| Alan | Doğrulanmış Değer | Not |
|---|---|---|
| `sys_vendor` | `GAME GARAJ` | DMI eşleştirmesinde zorunlu |
| `product_name` | `SLAYER X7T-5070` | DMI eşleştirmesinde zorunlu |
| `product_sku` | `X7T V1` | DMI eşleştirmesinde zorunlu |
| `board_vendor` / `board_name` | `Standard` / `Standard` | **Eşleştirmede KULLANILMAMALI** (jenerik değer) |
| `bios_version` / `bios_date` | `N.1.21GAR01` / `09/02/2025` | — |
| OEM / Alt Sistem Kimliği | AIstone Global Limited (`604f`, `3036`, `7010`) | Uniwill/TongFang tabanlı platform |
| İşlemci | Intel Core i7-14650HX (`coretemp`) | 16 çekirdek, `energy_performance_preference` destekli |
| Ekran Kartı | NVIDIA GeForce RTX 5070 Laptop GPU (`GB206M`) | `nvidia-smi`: Default `50 W`, Max `115 W` |
| Hedef Çekirdek | CachyOS Linux `7.3.5+` (Clang 23.1.5 + LLD 23.1.5) | DKMS derlemelerinde `LLVM=1` uyumluluğu şart |

---

## 2. ACPI (DSDT / SSDT) ve Sürücü Altyapısı Bulguları

`dsdt.dat` ve `ssdt*.dat` ikili tablolarının incelenmesi sonucunda aşağıdaki yapılar doğrulandı:

1. **Uniwill ACPI Cihazı (`_SB_.INOU`, `_HID = "INOU0000"`):**
   - `dsdt.dat` içerisinde `ECRR` (EC Register Read) ve `ECRW` (EC Register Write) metodları tanımlıdır.
   - `uniwill-laptop` sürücüsü bu ACPI cihazına bağlanarak (`INOU0000:00`) EC iletişimini `regmap` üzerinden 6 ms gecikme korumasıyla güvenli biçimde yürütür.
2. **Uniwill WMI Olay Arayüzü (`AMW0`):**
   - `dsdt.dat` içerisinde `ABBC0F72-8EA1-11D1-00A0-C90629100000` (`UNIWILL_EVENT_GUID`) ve `ABBC0F6D`–`ABBC0F71` WMI GUID'leri mevcuttur.
   - Sürücü, `Uniwill WMI hotkeys` girdi cihazını başarıyla kaydeder; fiziksel mod tuşu (`0xB0` → `KEY_F14`), klavye parlaklık bildirimleri (`0x3B`–`0x3F`), pil uyarıları (`0xAE`) ve adaptör değişimi (`0xAB`) bu kanaldan işlenir.
3. **NVIDIA Configurable TGP / Dynamic Boost (`_SB_.NPCF`):**
   - `dsdt.dat` ve `ssdt13.dat` içinde `NPCF` (`CTGP`, `ACBT`, `DBAC`, `DBDC`, `ATPP`, `DTPP`) ve `INOU` altında `PWCT` / `PWDB` metodları yer alır.
4. **Platform Profile (`/sys/firmware/acpi/platform_profile`):**
   - Sistemde mevcut değildir (`ozet.txt` içinde boş). `uniwill-laptop.rst` belgesi de *"Support for changing the platform performance mode is currently not implemented."* diyerek bu durumu teyit eder.

---

## 3. Doğrulanmış ve Güvenli Sysfs Arayüzleri (`uniwill-laptop`)

Mevcut CachyOS 7.3+ çekirdeğinde `uniwill-laptop force=1` ile çalıştığı kesinleşmiş arayüzler:

| Bileşen | Sysfs Yolu | Doğrulanmış Değerler / Notlar |
|---|---|---|
| **Klavye RGB** | `/sys/class/leds/uniwill:multicolor:kbd_backlight/` | `multi_index`: `red green blue`, `multi_intensity`: `0-50` (kanal başına), `brightness`: `0-4`, `max_brightness`: `4`. **Önemli:** Donanımın rengi anında uygulaması için önce `multi_intensity`, hemen ardından `brightness` yazılmalıdır. Sürücü `0 0 0` değerini EC sıfırlamasını önlemek için `1 1 1` olarak ele alır; ışığı kapatmak için `brightness=0` kullanılmalıdır. |
| **Durum LED'i** | `/sys/class/leds/uniwill:multicolor:status/` | `multi_index`: `red green blue`, `max_brightness`: `200` (not: sürücü sürümüne göre `1` veya `200` olabileceğinden uygulama `max_brightness` dosyasını dinamik okumalıdır). `ozet.txt` çıktısında bu LED kapalı (`0 0 0`, parlaklık `0`) geldiği için X7T-5070 kasasında harici bir ön ışık şeridi (lightbar) olduğu varsayılmayacak; arayüzde kapatılabilir **"Durum LED'i (Deneysel)"** bölümü olarak sunulacaktır. |
| **HWMON Sensörleri** | `/sys/class/hwmon/hwmonX/` (`name == "uniwill"`) | `fan1_input` (`Main`), `fan2_input` (`Secondary`), `temp1_input` (`CPU`, m°C), `temp2_input` (`GPU`, m°C). Salt okunurdur. |
| **Pil Koruması** | `/sys/class/power_supply/BAT0/charge_types` | `Trickle`, `Standard`, `Long_Life` (EC `0x07A6` üzerinden güvenli profil geçişi). Windows CC karşılıkları: `Standard` = Yüksek Kapasite, `Long_Life` = Dengeli, `Trickle` = Sabit Mod. |

---

## 4. Windows Control Center Özelliklerinin `uniwill-laptop` Eşleştirme Matrisi

Windows GameGaraj Kontrol Merkezi (`ControlCenterX 5.62.60.51`, `tr-tr.json`, `RGBKeyboard.reg`, `UserFanTables/`) özellikleri, **Kesin Güvenlik Kuralları** çerçevesinde 3 kategoriye ayrılmıştır:

### A. Doğrulanmış & Doğrudan Kullanılabilir Özellikler (Uygulama v1 Kapsamı)
- **Tek Bölge Klavye RGB & Parlaklık (`strKBLight`, `strkeyboardBrightness`):** `uniwill:multicolor:kbd_backlight` üzerinden tam kontrol. Windows'taki `RGBKeyboard.reg` şablonu çoklu/4 bölgeli genel Uniwill yapılandırması içerir; X7T-5070'te Linux tarafı tek bölge RGB sağladığı için nefes alma, renk döngüsü ve yumuşak geçiş efektleri yazılımsal zamanlayıcı (`QTimer`) ile uygulanacaktır. **EC Hız Sınırı Kuralı:** `uniwill-laptop` her EC yazımında 6 ms koruma gecikmesi uyguladığı için efekt güncelleme aralığı en fazla **100–200 ms (5–10 Hz)** ile sınırlandırılacak, gereksiz tekrar yazımlar atlanacak ve sistem uykuya geçerken (`systemd-logind` `PrepareForSleep` / uyku algılaması) zamanlayıcı otomatik durdurulacaktır.
- **Durum LED'i — Deneysel (`uniwill:multicolor:status`):** Kasada harici lightbar olup olmadığı kesinleşmediği için arayüzde varsayılan olarak kapalı ve bağımsız açılıp kapatılabilen **"Durum LED'i (Deneysel)"** bölümü olarak yer alacaktır.
- **Pil Koruma Modları (`strBatteryMode`):** Yalnızca `charge_types` (`Standard`, `Long_Life`, `Trickle`). Arayüz etiketleri ham sysfs adlarını da içerecektir: **Yüksek Kapasite (`Standard`)**, **Dengeli (`Long_Life`)**, **Sabit Mod (`Trickle`)**.
- **Canlı Telemetri (`strComputerMonitor`):** `uniwill` hwmon (CPU/GPU sıcaklık, Main/Secondary fan RPM) + `nvidia-smi` (RTX 5070 güç tüketimi, güç limiti, GPU sıcaklığı) + CPU EPP durumu.

### B. `uniwill-laptop` Sürücüsünde Hazır Olan, Ham EC Yazımı Gerektirmeyen Ekstra OEM Özellikleri
Bu özelliklerin tamamı `uniwill-acpi.c` içinde standart sysfs nitelikleri olarak kapsüllenmiştir ve `/sys/bus/platform/devices/INOU0000:00/` altında yer alır (hiçbir ham EC yazmacı tahmini yapılmaz):

| Windows CC Özelliği | `uniwill-laptop` Sysfs Niteliği | Sürücü Bayrağı | Durum ve Güvenlik Notu |
|---|---|---|---|
| **Fn Kilidi** (`strFnKey`) | `fn_lock` (`0`/`1`) | `UNIWILL_FEATURE_FN_LOCK` | Güvenli (`0x074E` BIT 4). Askıya alma/uyanma senkronizasyonu sürücüde hazır. Donanımda test edilip DMI kaydına eklenebilir. |
| **Windows / Super Tuşu Kilidi** (`strWinKey`) | `super_key_enable` (`0`/`1`) | `UNIWILL_FEATURE_SUPER_KEY` | Güvenli (`0x0768` okuma + `0x0767` toggle). Oyun modu için doğrudan kullanılabilir. |
| **Touchpad Kısayol Kilidi** (`strTouchpadToggle`) | `touchpad_toggle_enable` (`0`/`1`) | `UNIWILL_FEATURE_TOUCHPAD_TOGGLE` | `0x07A6` BIT 6. Bazı yeni Uniwill kasalarda donanım tepki vermeyebilir; DMI kaydına eklemeden önce X7T'de test edilmelidir. |
| **Uykuda Nefes Alan Işık Şeridi** (`strBreathingLightEffect`) | `breathing_in_suspend` (`0`/`1`) | `UNIWILL_FEATURE_LIGHTBAR` | Güvenli; lightbar ile birlikte gelir. |
| **AC ile Otomatik Açılış** (`strAcRecovery`) | `ac_auto_boot` (`0`/`1`) | `UNIWILL_FEATURE_AC_AUTO_BOOT` | Güvenli (`0x0726` BIT 3). **Kısıt:** `usb_powershare_high` ile aynı anda açılmamalıdır. |
| **USB Akıllı Şarj** (`strUSBCharge`) | `usb_powershare_high` (`0`/`1`) | `UNIWILL_FEATURE_USB_POWERSHARE` | Güvenli (`0x0767` BIT 4). **Kısıt:** `ac_auto_boot` ile aynı anda açılmamalıdır. |
| **Type-C Güç Önceliği** (`strTypeCMode`) | `usb_c_power_priority` (`charging`/`performance`) | `UNIWILL_FEATURE_USB_C_POWER_PRIORITY` | Güvenli (`0x07CC` BIT 7). Adaptör değişiminde sürücü otomatik geri yükler. |
| **NVIDIA cTGP Ofseti** (`strOcGpuConfigurableTgpTarget`) | `ctgp_offset` (`0-255`) | `UNIWILL_FEATURE_NVIDIA_CTGP_CONTROL` | DSDT/SSDT13'te `NPCF`/`CTGP` mevcut. Ancak sürücü prob sırasında `0x0743`–`0x0746` yazar; X7T-5070'te (RTX 5070 115W) gerçek davranış doğrulanana kadar uygulama arayüzünden yazılmamalı, yalnızca opsiyonel/ileri test sonrası etkinleştirilmelidir. |

> **Öneri:** `driver-patch/` içindeki upstream/DKMS DMI kaydı ilk etapta kesin doğrulanmış çekirdek özelliklerle (`CPU_TEMP`, `GPU_TEMP`, `PRIMARY_FAN`, `SECONDARY_FAN`, `KEYBOARD_BACKLIGHT`, `LIGHTBAR`, `BATTERY_CHARGE_MODES`) ve standart güvenli klavye nitelikleriyle (`FN_LOCK`, `SUPER_KEY`) tanımlanmalı; `TOUCHPAD_TOGGLE`, `AC_AUTO_BOOT`, `USB_POWERSHARE`, `USB_C_POWER_PRIORITY` ve `NVIDIA_CTGP_CONTROL` ise donanımda tek tek doğrulandıktan sonra upstream yamasına eklenmek üzere açıkça not edilmelidir.

### C. Güvensiz EC Müdahalesi Gerektiren veya Kapsam Dışı Özellikler (YAPILMAYACAK)
1. **Yüzdelik Pil Şarj Sınırı (`charge_control_end_threshold` / EC `0x07B9`):**
   - **KESİN YASAK (Güvenlik Kuralı 2).** Sürücü dokümantasyonu (`uniwill-laptop.rst`), bu arayüzü düzgün uygulamayan cihazlarda pil hasarı riski bulunduğunu açıkça belirtir. Yalnızca `charge_types` kullanılacaktır.
2. **Yazılımsal Güç Profili Değiştirme (Ofis / Oyun / Turbo) & CPU PL1/PL2/PL4 Yazımı:**
   - `dsdt.dat` incelemesinde `_SB_.INOU` içinde `CSTM` / `GATM` metodları ve `EC0_.PMSF` (Power Mode Status Flag) alanı tespit edilmiştir; ancak `uniwill-laptop` sürücüsü henüz `platform_profile` desteği sunmaz ve EC `0x0751`, `0x07A5`, `0x0783`–`0x0785` yazmaçlarını yazılabilir yapmamıştır.
   - Güvenlik Kuralı 1 gereği doğrulanmamış ham EC/ACPI metodlarına yazılmamaktadır. Bunun yerine uygulama Linux tarafında güvenli `powerprofilesctl` (`power-saver` / `balanced` / `performance`) ile CPU EPP yönetir; donanımsal watt/fan geçişi fiziksel mod tuşunda kalır. *(İleride CachyOS üzerinde salt-okunur `GATM` / `EC0_.PMSF` gözlemi yapılarak upstream `platform_profile` desteği eklenebilir.)*
3. **dGPU Only / Hybrid (MUX Switch):**
   - `dsdt.dat` incelemesinde `HGMD` ve `AMW0.WMBB`/`WMBC` metodları görülmüştür; ancak doğrulanmamış WMI/CMOS yazımı siyah ekran riski taşır. Uygulama bunun yerine `/sys/class/drm` üzerinden aktif GPU modunu (`dGPU Only` / `Hybrid`) otomatik algılar ve güvenli değişim için onaylı `systemctl reboot --firmware-setup` (UEFI/BIOS) kısayolu sunar.
3. **Fan Boost (%100 Fan) ve Manuel Fan Eğrileri (`UserFanTables/`):**
   - `uniwill-acpi.c` içindeki `0x1804` / `0x1809` yazmaçları sürücü yazarı tarafından *"bazı modellerde kararsız"* olarak işaretlenmiştir; `TRIGGER_FAN_BOOST` (`0x0767` BIT 2) ve `0x0751` sysfs'e açılmamıştır. `UserFanTables` klasöründeki JSON dosyaları eski `PH4`/`PH6` şasi ailelerine aittir. Fan kontrolü ham EC yazımı olmadan mümkün değildir; fanlar yalnızca `hwmon` üzerinden okunacaktır.
4. **Windows'a veya BIOS/Harici Donanıma Özgü Özellikler:**
   - MUX Switch (`strDGpuDirectConnection`), ekran renk kalibrasyonu, BluetoothLE harici sıvı soğutma (`CoolingSystem LCT21001`) ve CPU/GPU voltaj/frekans hız aşırtma (`strOCSettings`) `uniwill-laptop` kapsamı dışındadır.

---

## 5. Planlanan Proje Mimarisi (Onay Sonrası)

1. **`app/` (Slayer Control Center — İlk Geliştirme Aşaması, `--mock` destekli):**
   - Python + PySide6 (Qt6), KDE Plasma 6 karanlık buzlu cam estetiği ve sistem tepsisi (System Tray) ikonu.
   - Klavye RGB kontrolü (`multi_intensity` → `brightness` sıralı yazım, renk çarkı, hazır profiller, **100–200 ms EC hız sınırlı** ve uykuda otomatik duran yazılımsal nefes/dalga/gökkuşağı efektleri, parlaklık sürgüsü) + kapatılabilir **Durum LED'i (Deneysel)** bölümü.
   - Canlı telemetri kartları (`uniwill` hwmon + `nvidia-smi` RTX 5070 watt/limit/sıcaklık).
   - Tek tıkla Pil Koruması: **Yüksek Kapasite (`Standard`)**, **Dengeli (`Long_Life`)**, **Sabit Mod (`Trickle`)** ve dinamik Güç Profili / CPU EPP + GPU watt tavanı göstergesi.
   - Opsiyonel Hızlı Anahtarlar (sysfs'te mevcutsa dinamik algılanan `fn_lock` ve `super_key_enable`).
   - `~/.config/slayer-center/config.json` kalıcılığı ve `systemd --user` açılış geri yükleme servisi.
   - Tam `--mock` simülasyon modu (Windows veya VM'de donanımsız test için).
2. **`system/`:**
   - `/etc/modules-load.d/slayer-x7t.conf`, `/etc/modprobe.d/slayer-x7t.conf` (`options uniwill-laptop force=1`), şifresiz yazma izni veren `99-slayer-x7t.rules` (udev) ve CachyOS/Arch `install.sh` / `uninstall.sh`.
3. **`driver-patch/`:**
   - `GAME GARAJ` + `SLAYER X7T-5070` + `X7T V1` üçlüsüyle DMI eşleştirmesi ekleyen upstream uyumlu `.patch` dosyası ve Clang/LLD (`LLVM=1`) destekli DKMS şablonu.
