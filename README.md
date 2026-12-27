# DigiRad

Bilgisayarının duyduğu WiFi ve Bluetooth yayınlarını, kendi ağ bağlantılarını ve (alıcı takılınca) radyo, uçak ve uydu sinyallerini tarayıcıda gösteren yerel farkındalık haritası.

**Geliştirici:** Fırat AKTÜRK

![DigiRad Çevre ekranı, uydurma demo verisiyle](docs/cevre.jpg)

*Ekran görüntüsündeki cihazlar uydurmadır (demo kipi).*

> **In English:** DigiRad is a local Windows app that shows nearby WiFi and Bluetooth broadcasts, this PC's own network connections and, with an RTL-SDR receiver, radio signals. The interface is in Turkish only. Radio features have not been tested with a real receiver yet.

## İndir ve çalıştır
1. [Son sürümden](https://github.com/frtaktrk/DigiRad/releases/latest) **`DigiRad.exe`** dosyasını indir. Windows 10/11 (64 bit) gerekir; Python gerekmez.
2. Dosyayı kendi klasörüne koyup çalıştır ve lisans anlaşmasını onayla.
3. Tarayıcıda `http://127.0.0.1:8770` açılır. Küçük DigiRad penceresini kapatınca dinleme durur.

- Exe dijital olarak imzalı değildir; Windows "bilinmeyen yayımcı" uyarısı gösterebilir. İndirdiğin dosyayı sürüm sayfasındaki SHA-256 değeriyle karşılaştırabilirsin.
- `veri` ve `araclar` klasörleri exe'nin yanında oluşur. Orası yazılamıyorsa `%LOCALAPPDATA%\DigiRad` kullanılır.
- RTL-SDR sürücüsü ve rtl_433 pakette yoktur; gerekiyorsa ayrıca indirilir.

## Eksikler ve denenmeyenler
Sürüm 1.0'da bilinen eksikler:

- **Radyo gerçek alıcıyla denenmedi.** RTL-SDR ile tarama, uçak, FM, 433 MHz, telefon bantları ve **Kaynağı bul** yalnızca yapay sinyalle sınandı. Kazanç ve uyarı eşikleri gerçek sinyalle ayarlanmadı.
- **24 saatlik kesintisiz nöbet denenmedi.** Yalnızca kısa süreli koşular yapıldı.
- **Tam izlemede site adları eksik kalabilir.** Denemelerde Chrome'un bağlandığı adreslerin çoğunda site adı bulunamadı; şirket ve IP yine görünür.
- **Evdeki öbür cihazların internet trafiği görünmez.** Yalnızca DigiRad'ın çalıştığı bilgisayar izlenir.
- **Telefonlar sayılamaz, GSM konuşma ve mesajları çözülmez.** Baz istasyonu kimliği de okunmaz.
- **1766 MHz üstündeki telefon bantları** (2100, 2600, 3500 MHz) RTL-SDR'nin dışındadır.
- **Yalnızca Windows ve Türkçe** desteklenir; exe imzasızdır.

## Ekranlar
| Ekran | Ne gösterir |
|---|---|
| **Çevre** | Her cihaz bir tepedir. **Yükseklik** ölçülen sinyal gücüdür, her eğri 10 dB. **Merkeze uzaklık** tahminîdir. Bir cihazı seçince bulunabileceği uzaklık aralığı taralı halka olarak çizilir. |
| **Nöbet** | 24 saat süren günlük: hangi yayın ne zaman, ne güçte duyuldu; ilk kez duyulan, kaybolan ve güçlenenler; dinlenmeyen süreler. |
| **Kanallar** | WiFi ağlarının 2,4 / 5 / 6 GHz'de kapladığı yer ve daha sakin kanal önerisi. |
| **Radyo** | RTL-SDR ile bant tarama, spektrum, uçaklar, FM radyo ve 433 MHz sensörler. |
| **Bağlantılar** | Hangi programının nereye bağlı olduğu, karşı tarafın ağı ve ülkesi, programın imzası, tam izleme, yerel ağdaki komşular ve dışarıdan bağlantı bekleyen programlar. |
| **Kayıtlar** | **Kaydet** ile alınan kayıtlar: her cihazın zaman içindeki sinyal şeridi, tıklayınca ayrıntılı grafiği, Excel'e aktarma ve silme. |

Sağdaki **Farkındalık** bölümü önemli bulguları yazar: şifresiz ağ, olası takip etiketi, ilk kez duyulan ağ, kalabalık kanal. **Sesle bul** seçili cihaza yaklaştıkça incelen bir ses çalar.

## Nöbet
**Nöbet** ekranında **Nöbeti başlat**'a bas. WiFi, Bluetooth ve yerel ağ hemen, radyo ise RTL-SDR takılınca kendiliğinden günlüğe eklenir. Program kapanıp açılsa da nöbet sen bitirene kadar sürer.

- **İnternet bağlantıları** da yazılır: hangi program, hangi şirkete veya IP'ye, ne zaman bağlandı. Tam izleme kapalıyken bir iki saniyeden kısa bağlantılar ve UDP (örneğin QUIC) kaçar. İçerik ve evdeki öbür cihazlar hiçbir zaman görünmez. İlk kez internete bağlanan program olay olarak yazılır.
- **Hiçbir yayın kendiliğinden güvenli sayılmaz.** İlk 24 saat duyulanlar olay yazılmaz ama "İncelenmemiş" listesinde durur. Evdeki cihazları tek tek kapatıp satırı kesilenleri **Tanıyorum** diye işaretle.
- **Radyo** 24–1766 MHz'i dolaşır; bir tur yaklaşık 75 saniye sürer (yapay sinyalle ölçüldü). 433, 868 ve telefon bantları tur başına ek olarak dört kez dinlenir. Bir turda her frekans yalnızca 32 ms dinlendiği için kısa ve seyrek yayınlar kaçabilir.
- **Kaynağı bul** seçilen frekansın gücünü büyük yazıyla ve sesle gösterir; dizüstüyle gezerek yaklaşırsın. Bu sırada nöbet taraması durur, **Nöbete dön** ile sürer.
- **Telefon bantları** yakında yayın yapan telefon olduğunu gösterir, sayısını göstermez. 2100 MHz ve üstü alıcının dışındadır.
- Nöbet sürerken Windows kendiliğinden uyumaz. Kapağı kapatmak, pilin bitmesi ve Windows'un yeniden başlaması dinlemeyi keser; bu süreler ekranda taralı görünür.
- Dakikalık günlük 90 gün saklanır, daha eskisi silinir. Olaylar sen silene kadar durur.
- Temiz bir liste, dinlenmediğini kanıtlamaz: yayın yapmayan veya kablolu cihazlar görünmez.

## Sınırlar
- **Yön bilinmez.** Tek alıcı WiFi ve Bluetooth cihazlarının yönünü ölçemez; haritadaki açıları temsilîdir. Yalnızca uydu ve uçakların yönü gerçektir.
- **Uzaklık kabadır.** Duvarlar ve cihazın verici gücü sonucu birkaç kat değiştirebilir.
- **WiFi'ye bağlı telefonlar ayrı ayrı görünmez.** Modem bildiriyorsa bağlı cihaz sayısı ayrıntılarda yazar.
- **"Olası takip etiketi" kesin değildir.** Yayın biçimine göre tahmindir.
- Yalnızca herkese açık yayın bilgileri okunur; şifreli içerik çözülmez, hiçbir cihaza bağlanılmaz.
- **Tam izleme yönetici izni ister.** Bağlantılar ekranındaki düğmeyle açılır. Yetkiyi yalnızca küçük bir yardımcı süreç alır, DigiRad'ın kendisi yetkisiz kalır. TCP ve UDP bağlantılarını, bayt sayılarını ve programların sorduğu site adlarını Windows'un olaylarından okur; içeriği görmez. Kendi DNS'ini kullanan tarayıcılarda site adı eksik kalabilir. Açık bırakırsan DigiRad her açılışta izni yeniden ister.
- **Şirket ve ülke** adresi internete duyuran ağa aittir (iptoasn.com listesi, programın içinde). Sunucunun yeri veya sitenin sahibi başka olabilir.

## RTL-SDR takınca
1. Alıcıyı antenine, sonra USB'ye tak.
2. [Zadig](https://zadig.akeo.ie/) ile `Bulk-In, Interface 0` için WinUSB sürücüsünü kur.
3. RTL-SDR sürücü paketinin 64 bit (x64) klasöründeki **bütün `.dll` dosyalarını** `araclar` klasörüne kopyala (`rtlsdr.dll`, `libusb-1.0.dll` ve varsa ötekiler). Sensörler için `rtl_433.exe` ekle.
4. DigiRad'da **Radyo** ekranını aç, bir kip seç, **Başlat**'a bas.

Alıcı aynı anda tek iş yapar; uçak dinlerken FM çalamaz. Alıcı gelene kadar **Benzetimle dene** kutusuyla bütün kipler görülebilir.

Alıcı başka bir bilgisayardaysa orada `rtl_tcp` çalıştırıp `DigiRad.exe --rtl-tcp ADRES:1234` ile bağlan.

**Basit anten:** alıcının anten girişine bağlı çeyrek dalga tel. Uzunluk (cm) = 7500 / MHz. 433 MHz için 17,3 cm, uçaklar (1090 MHz) için 6,9 cm, FM (98 MHz) için 76,5 cm.

## Uydular
u-blox tabanlı USB GNSS alıcısı kendiliğinden bulunur. Başka model için: `DigiRad.exe --gnss COM7`.

## Verilerin
Her şey bu bilgisayarda kalır. Sunucu yalnızca `127.0.0.1` adresinde dinler ve çalışırken internete istek göndermez. `veri` klasöründe şunlar durur, istediğini silebilirsin:

| Dosya | İçerik |
|---|---|
| `kayit-*.sqlite` | Yalnızca **Kaydet**'e basınca oluşan sinyal kayıtları; **Kayıtlar** ekranında açılır |
| `nobet.sqlite` | Nöbet günlüğü (bağlandığın adresler dahil, bu yüzden paylaşırken dikkat et); **Nöbet** ekranında açılır, Excel'e aktarılır ve silinir |
| `taninan_aglar.json` | Daha önce duyulan WiFi yayınlarının adresleri; "ilk kez duyuldu" bulgusu için |
| `ayarlar.json` | Elle girdiğin konum |
| `digirad.log` | Hata günlüğü |

## Seçenekler
`--demo`, `--aralik SN` (WiFi tarama aralığı, 5–60), `--gnss PORT`, `--rtl-tcp ADRES[:PORT]`, `--ppm N`, `--port N`, `--tarayici-acma`

## Kaynak koddan çalıştırma
[uv](https://docs.astral.sh/uv/) kurulu olmalı. **`DigiRad.bat`** programı, **`DigiRad Demo.bat`** uydurma cihazlarla demoyu açar; gereken paketler ilk açılışta kurulur.

```
uv run pytest
node --test "testler/*.test.mjs"
uv run --group derleme python derleme/derle.py   # dist/DigiRad.exe üretir
uv run python -m duman.isletmeci_guncelle        # şirket IP aralıklarını yeniler, internet kullanır
uv run python -m duman.ipsahibi_guncelle         # IP ağ ve ülke listesini yeniler, internet kullanır
```

## Lisans
© 2026 Fırat AKTÜRK. Tüm hakları saklıdır. Program ücretsiz kullanılabilir; satılamaz ve değiştirilmiş olarak dağıtılamaz. Koşullar [LISANS.txt](LISANS.txt) dosyasındadır. Kaynak kodun görünür olması açık kaynak lisansı verildiği anlamına gelmez. Üçüncü taraf bileşenler kendi lisanslarına tabidir.
Thanks Claude:)
