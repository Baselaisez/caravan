[English](README.md) · **Türkçe**

![Caravan, Claude için ihracat masası](docs/images/caravan-banner.svg)

[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-0E4744)](LICENSE)
[![Sürüm 0.1.0](https://img.shields.io/badge/s%C3%BCr%C3%BCm-0.1.0-0E4744)](CHANGELOG.md)

**Pazar araştırmasından proformaya, rakamları tutan bir ihracat masası.**

- KOBİ ihracatçıları ve ihracat masasını tek başına yürüten kişi için. Adı Caravan, Türkçesiyle *kervan*.
- Sizin bilgisayarınızda, Claude Cowork ya da Claude Code içinde çalışır. Caravan için hesap açmanız gerekmez,
  Caravan'ın bir sunucusu yoktur.
- Yasal faturayı kesmez, hukuki ya da vergisel görüş vermez, sizin adınıza hiçbir şey göndermez.

[![Caravan'ın kurmaca demo firması için hazırladığı örnek proforma](docs/images/sample-proforma.png)](docs/samples/)

*Motorun kurmaca demo firması için yazdığı taslak proforma, olduğu gibi. Proforma, ticari fatura, çeki listesi
ve teklif örnekleri [`docs/samples/`](docs/samples/) klasöründe (belgeler İngilizce).*

## Kimin için, nerede çalışır

Her ülkedeki ihracatçılar için: ihracat yapan tüccarlar ve dış ticaret uzmanları. Bugün elinize geçenler:

- **Her ihracatçı ve her ülke çifti için çalışır:**
  - UN Comtrade ve Dünya Bankası WITS verisiyle pazar taraması, ISO koduyla 193 BM üyesi devletin 192'sinin her biri (Monaco, Fransa içinde raporlanır: FR kullanın)
    için (diğer bölgeler Comtrade sayısal koduyla, yalnızca Comtrade'de);
  - alıcının BM, OFAC SDN, AB ve Birleşik Krallık yaptırım listelerinde kontrolü;
  - GTİP yardımı: gerekçeleriyle 6 haneli HS adayları, geçmiş sınıflandırmalarınız ve Ortak Yüksek Öncelik
    Listesi uyarısı (ulusal kod için ülke paketi gerekir);
  - ihracat belgeleri: proforma, ticari fatura, fatura bilgi formu, çeki listesi ve teklif; İngilizce, Türkçe ya
    da Rusça basılır; banka bilgileri IBAN ile, IBAN kullanılmayan ülkelerde ise hesap numarası, SWIFT/BIC ve
    ulusal banka kodu (ABA, IFSC, sort code gibi) ile yazılır;
  - kapıya kadar maliyet ve teklif; varış ülkesinin paketi yoksa genel modda (bu durumda fizibilite en fazla
    "şartlı" olur).
- **Bugün hazır olanlar:** Türkiye menşe paketi (`tr`), Özbekistan varış paketi (`uz`) ve Türkiye (TCMB) ile
  Özbekistan (CBU) merkez bankalarının ve Avrupa Merkez Bankası'nın (ECB) döviz kurları.
- **Kendi ülkenizi ekleyin:** ülke paketi, her satırında kaynak ve tarih olan veri dosyalarından oluşan bir
  klasördür; biçimi `plugins/caravan/packs/FORMAT.md` ve [CONTRIBUTING.md](CONTRIBUTING.md) dosyalarında
  (İngilizce). Paket katkılarına açığız.

Dil: kendi cümlelerinizle sorun; buradaki örnekler İngilizce ve Türkçe. Belgeler İngilizce, Türkçe ya da
Rusça, belge başına bir ya da iki dilde; pazar, alıcı ve fizibilite raporları İngilizce ya da Türkçe basılır.

## On altı beceri

Kendi cümlelerinizle sorun. Bütün hesapları ve belgeleri küçük bir Python motoru yapar;
toplamlar tahmin edilmez, hesaplanır. Motor her belgeyi size vermeden önce geri okuyup girdiyle karşılaştırır.

| Beceri | Nasıl istersiniz | Ne alırsınız | Bilgisayarınızdan ne çıkar |
|---|---|---|---|
| `setup` | "Caravan'ı kur", "ürün listemi yükle" | şirket profiliniz ve Excel ya da CSV dosyanızdan okunan ürün listeniz | hiçbir şey |
| `hs-code` | "GTİP bul" | gerekçeleriyle GTİP adayları, ulusal kod, geçmiş sınıflandırmalarınız ve Ortak Yüksek Öncelik Listesi uyarısı | hiçbir şey |
| `landed-cost` | "maliyet hesapla" | EXW'den alıcının kapısına maliyet: navlun, sigorta, gümrük vergisi, ÖTV, harçlar ve ithalat KDV'si, her biri kaynağı ve tarihiyle | döviz kurları (herkese açık bir dosyanın düz indirmesi); ülke paketi yoksa ve onay verirseniz WITS'e iki ülke kodu ile 6 haneli HS kodu |
| `quotation` | "teklif hazırla" | kapıya kadar maliyetten ve kâr marjınızdan, bir Incoterms 2020 kuralıyla fiyatlanmış teklif; HTML ve Excel olarak, iç hesaplar ayrı dosyada | hiçbir şey |
| `export-documents` | "proforma hazırla" | proforma, ticari fatura, fatura bilgi formu ve çeki listesi; baskıya hazır A4 HTML ve Excel | hiçbir şey |
| `market-research` | "pazar araştırması yap" | tek ürün için pazar taraması: ithalat hacmi, büyüme, tedarikçiler, yoğunlaşma ve her etkenin puanıyla bir skor | UN Comtrade'e ithalatçı ülke, HS kodu, yıllar ve menşe ülke; `tariff wits` ile WITS'e iki ülke kodu ile 6 haneli HS kodu |
| `buyer-check` | "alıcıyı kontrol et" | alıcının adı BM, OFAC SDN, AB ve Birleşik Krallık yaptırım listelerinde sizin bilgisayarınızda aranır; LEI sicili, kendi ulusal liste kontrolünüz (Türk satıcı için MASAK; diğer her satıcı için kendi kurallarının gerektirdiği ulusal liste) ve kademeli bir rapor | liste dosyaları bütün olarak indirilir, alıcının adı liste sahibine **asla** gönderilmez; onay verirseniz şirket adı ve ülkesi GLEIF'e ve Claude'un web aramasına gider |
| `feasibility` | "fizibilite yaz" | kapıya kadar maliyetin üç senaryosu, alıcının fiyatlarından geriye doğru hesaplanan fiyat, beş kapı ve deneme partisiyle "yap / şartlı / yapma" kararı (bir varış maliyeti uyarısı maliyetin eksik olabileceğini söylerken en fazla "şartlı") | hiçbir şey |
| `sourcing` | "fiyat iste", "tedarikçi teklifi karşılaştır" | tedarikçilerinize fiyat talebi (alıcının adı ve satış fiyatı asla yazılmaz), gelen cevapların kaydı ve kalem kalem tek zeminde karşılaştırılması (para birimi, KDV, nakliye, asgari sipariş, termin), bir öneri ve sizin seçiminizin maliyet girdisine yazılması | hiçbir şey |
| `logistics` | "navlun teklifi al", "nakliye karşılaştır", "rezervasyon bilgisi", "sevkiyat nerede", "CMR bilgisi", "konşimento bilgisi", "menşe şahadetnamesi başvurusu" | nakliyecilere navlun talebi (karayolu ve denizyolu), cevapların karşılaştırılması, seçiminizin maliyete yazılması, rezervasyon bilgisi, durum kaydı ve CMR, konşimento ile menşe şahadetnamesi başvurusu için bilgi sayfaları | hiçbir şey |
| `pack-builder` | "add a pack for Kenya", "yeni ülke paketi" | kendi ülkeniz için, sizinle konu konu kurulan bir ülke paketi; her olgunun kaynağı ve tarihi vardır, kaynağını veremediğiniz olgu `to_confirm` işaretli kalır | hiçbir şey |
| `correspondence` | "ödeme hatırlatması yaz", "write the payment reminder in Russian" | alıcıya, tedarikçiye ya da nakliyeciye istediğiniz dilde mektup taslağı; her rakam ve tarih motorun kurduğu bir bloktan gelir ve siz görmeden önce kontrol edilir; `DRAFT — NOT SENT` ile işaretlidir | hiçbir şey |
| `getting-paid` | "kim borçlu", "akreditif kontrol", "who owes me" | bir sevkiyatta kimin ne borçlu olduğu, gecikme, kur riski ve menşe paketinin kayda geçirdiği ihracat bedeli süresi; belgelerinizin akreditife karşı ön kontrolü | hiçbir şey |
| `deal-desk` | "show deal 7", "her şey nerede", "fiyat geçmişi" | bir sevkiyatın tüm durumu tek sayfada, işlerin sıradaki vade tarihine göre listesi ve fiyat ile marj geçmişiniz (yalnızca iç kullanım) | hiçbir şey |
| `rules-check` | "menşe kuralı", "ihracat kontrolü", "etikette ne yazmalı" | varış paketinin kayda geçirdiği menşe kuralına ve ürün gereklerine, ayrıca içe aktardığınız çift kullanımlı mal listesine karşı ilk tur kontrol; her biri kontrol etmediklerini de söyler | hiçbir şey |
| `state-refunds` | "KDV iadesi dosyası", "DİİB taahhüdü ne durumda" | KDV iadesi dosyası için veri ve ihracatınıza karşı teşvik ya da dahilde işleme taahhütlerinin takibi, kalan günlerle | hiçbir şey |

Her becerinin çalıştırdığı komutları, okuduğu ve yazdığı her dosyayı eklentinin kendi
[README'si](plugins/caravan/README.md) (İngilizce) listeler.

## Kurulum

**Claude Code** (tek adımlı kurulum için 2.1.275 ya da sonrası):

```
/plugin install caravan --marketplace Baselaisez/caravan
```

Önce pazar yerini eklemek isterseniz, aynısı iki adımda:

```
/plugin marketplace add Baselaisez/caravan
/plugin install caravan@caravan
```

**Claude Cowork**: Cowork'ün eklenti ayarlarından `Baselaisez/caravan` pazar yerini ekleyip oradan
`caravan`'ı kurun. Caravan Cowork'te henüz denenmedi (bkz. [Kalite](#kalite)).

Ardından "Caravan'ı kur" deyin. `setup` becerisi bilgisayarınızdaki Python'u bulur. Motor Python 3.9 ya da
sonrasını ister, yalnızca standart kütüphaneyi kullanır ve hiçbir şey kurmaz.

## Verileriniz bilgisayarınızda kalır

- Caravan'ın sakladığı her şey, kendi çalışma klasörünüzdeki `caravan-data/` klasöründedir: şirket profiliniz,
  ürün listeniz, belge sayaçları, belgeler ve indirilen dosyalar (tarihleriyle). Klasörü açabilir, yedekleyebilir
  ya da silebilirsiniz. Eklenti klasörüne hiçbir şey yazılmaz.
- Caravan, fiyatlarınızı, ürünlerinizi ve banka bilgilerinizi kendisi hiçbir yere göndermez; bunları yalnızca
  sizin istediğiniz belgelere yazar.
- Caravan, Claude'un içinde çalışır: sohbette Claude'la paylaştığınız her şey, fiyatlar da dahil, Claude
  planınızın koşullarına tabidir.
- Caravan'ın sunucusu yoktur, Caravan hesabı da yoktur. Caravan'ın yaptığı her sorgu, yalnızca siz istediğinizde,
  https üzerinden doğrudan bilgisayarınızdan herkese açık kaynağa gider; alıcı için web araması ise Claude'un
  kendi web aramasıyla yapılır. Aşağıdaki tablo her isteğin ne taşıdığını gösterir.
- Caravan sizin adınıza e-posta ya da mesaj göndermez, alıcıyla hiçbir zaman iletişime geçmez. Yazdığı her şeyi
  sizin dosyalarınıza yazar.

## Veri kaynakları

Dış bir kaynaktan alınan her rakam kaynağını ve okunduğu tarihi gösterir. Caravan anahtarsız çalışır; AB
listesi için size ait ücretsiz bir FSF anahtarı gerekir; UN Comtrade anahtarı isteğe bağlıdır.

| Kullanan | Kaynak | Anahtar | İstek ne taşır; koşullar ve atıf |
|---|---|---|---|
| landed-cost, hepsi | Türkiye Cumhuriyet Merkez Bankası (TCMB), Özbekistan Cumhuriyeti Merkez Bankası (CBU) ve Avrupa Merkez Bankası (ECB) döviz kurları | yok | yalnızca sabit bir istemci adı; her kurun tarihi ve kaynağı yazılır, ECB'ye atıf yapılır |
| market-research | UN Comtrade | yok; ücretsiz anahtar isteğe bağlı | ithalatçı ülke, menşe ülke, HS kodu ve yıl; anahtarsız çağrı başına 500 kayıt; anahtar yalnızca istek başlığında gider. Ham satırlar dağıtılmaz: Caravan'la hiçbiri gelmez, raporlar "UN Comtrade, retrieved &lt;tarih&gt;" diye atıf yapar |
| market-research, landed-cost | Dünya Bankası WITS gümrük tarifeleri | yok | iki ülke kodu ve 6 haneli HS kodu; oranlar ulusal satırların HS-6 ortalamasıdır |
| buyer-check | BM Güvenlik Konseyi Birleşik Listesi | yok | alıcıya dair hiçbir şey: dosyanın tamamı indirilir ve bilgisayarınızda aranır |
| buyer-check | ABD Hazinesi OFAC SDN listesi (yalnızca SDN listesi aranır) | yok | alıcıya dair hiçbir şey, yukarıdaki gibi |
| buyer-check | AB Birleşik Mali Yaptırımlar Listesi | size ait ücretsiz FSF anahtarı | alıcıya dair hiçbir şey; anahtar sizindir ve saklanmaz. Anahtar yoksa rapor "not checked: list not fetched (needs your own EU token)" der |
| buyer-check | FCDO Birleşik Krallık Yaptırımlar Listesi | yok | alıcıya dair hiçbir şey, yukarıdaki gibi; Open Government Licence v3.0 kapsamında, atıf yapılarak kullanılır |
| buyer-check | GLEIF LEI sicili | yok | yalnızca "evet" derseniz şirket adı ve ülkesi; GLEIF verisi CC0'dır |
| buyer-check | alıcının web sitesi ve sicil sayfaları, Claude'un kendi web aramasıyla | yok | yalnızca "evet" derseniz herkese açık ad ve ülke |
| buyer-check (Türkiye) | MASAK malvarlığı dondurma listeleri ve Resmî Gazete | yok | hiçbir şey: Caravan bunları okumaz; kontrolü siz yaparsınız, Caravan tarihini ve sonucunuzu kaydeder |
| hs-code, buyer-check, quotation, export-documents | AB Ortak Yüksek Öncelik Listesi (Common High Priority List) | yok | hiçbir şey: tarihli bir kod ve kademe listesi Caravan'la gelir, ürün tanımları olmadan |

Yaptırım listeleri 24 saat boyunca bir dizin olarak tutulur. Bir eşleşme her zaman yalnızca "olası eşleşme,
kontrol edin" anlamına gelir; eşleşme çıkmayan liste için "&lt;liste&gt; (&lt;tarih&gt;) içinde eşleşme
bulunamadı", okunamayan liste için "kontrol edilmedi" yazılır. Caravan bir alıcıya asla temiz, güvenli ya da
doğrulanmış demez.

## Ülke paketleri

Ulusal kurallar ülke paketlerinde durur: her satırında kaynak bağlantısı ve kontrol tarihi olan veri dosyaları.
Aşağıdaki iki paket, bir paketin neler içerdiğine örnektir; motorun kendisi ülkeden bağımsızdır ve `pack-builder`
becerisi kendi ülkeniz için paket kurar.

- `tr` (Türkiye, menşe): KDV istisnası ve e-fatura notları gibi ihracat metinleri. Ulusal GTİP listesi, resmî
  dosyanın sizdeki kopyasından sizin bilgisayarınızda oluşturulur; Caravan GTİP listesi dağıtmaz.
- `uz` (Özbekistan, varış): demo ürünleri (HS 6302) için gümrük vergisi, ÖTV, KDV ve gümrük harçları.

Varış ülkesinin paketi yoksa `landed-cost` ve `quotation` genel modda çalışmaya devam eder; onay verirseniz
gümrük vergisi WITS'ten alınabilir. Resmî bir metinden henüz doğrulanmamış yorumlar `[TO CONFIRM]` ile
işaretlidir. Paket eklemek ya da düzeltmek için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına bakın (İngilizce);
biçimin tamamı `plugins/caravan/packs/FORMAT.md` dosyasında.

## Henüz yapılmayanlar

Planlanıyor ama söz verilmiyor; tarih yok:

- yeni ülke paketleri.

## Caravan'ın yapmadıkları

- Yasal e-faturanın yerini tutmaz. Ticari fatura, yasal faturanın numarasını, tarihini ve toplamlarını alır ve
  onlarla karşılaştırılır; o zamana kadar elinizde yalnızca numarasız bir taslak olur.
- Hukuki ya da vergisel görüş vermez, bir alıcının güvenli olduğunu söylemez.
- Satışlarınızı tahmin etmez: pazar rakamları eğilim gösterir.
- Sizin adınıza bir şey göndermez, kimseyle iletişime geçmez.
- Taşıma rezervasyonu yapmaz; taşıma belgesi ya da şahadetname düzenlemez. Rezervasyon, CMR, konşimento ve menşe
  sayfaları nakliyeci, taşıyıcı ya da belgeyi düzenleyen kurum için hazırlanmış bilgilerdir.
- Sizin yerinize tedarikçi ya da nakliyeci seçmez. Öneri gösterir; seçimi siz yaparsınız.
- Muhasebe defterinizi içe aktarmaz (alımları ve ödemeleri siz girersiniz); belgeleri yalnızca İngilizce, Türkçe ve
  Rusça basar.
- Hiçbir şey ödemez, tahsil etmez, dosyalamaz: ne bir iade, ne bir taahhüt kapatma, ne bankaya belge sunumu. Bir
  akreditifin uygun olduğunu, malın menşeli ya da kontrole tabi olmadığını, bir sözleşmede hangi hukukun
  kullanılacağını söylemez.
- Beyan edilen değeri düşürmeye, vergiden kaçmak için sevkiyatı bölmeye ya da kodu vergisine göre seçmeye
  yardım etmez.

## Kalite

- Motor, paketler ve depo araçları için 1920 test; yalnızca standart kütüphane, internetsiz çalışır. Depo
  kökünden çalıştırmak için:
  `python -m unittest discover -s tests -t . -v`.
- Altın testler demo firmasının belgelerini, motor yazılmadan önce elle hesaplanmış toplamlara kuruşu kuruşuna
  bağlar: İngilizce, Türkçe ve Rusça. Motor her belgeyi teslim etmeden önce geri okur ve girdiyle karşılaştırır.
- `python tools/check_release.py`, kodun Python 3.9 olarak ayrıştığını, eklentide fazladan ikili dosya
  olmadığını ve bu README'lerin andığı her görselin var olduğunu kontrol eder.
- Windows 11 ve Python 3.13 üzerinde test edildi. Caravan Python 3.9 ve sonrası için yazıldı; ancak
  `.github/workflows/tests.yml` iş akışı herkese açık olarak çalışana kadar Linux, macOS ve Python 3.9 test
  edilmiş sayılmaz. Cowork'te test edilmedi.
- Yazarı dışında henüz hiçbir ihracatçı denemedi.

## Lisans

[MIT](LICENSE). Caravan bağımsız bir projedir; Anthropic ile bir bağlantısı yoktur (not affiliated with
Anthropic). Claude, Anthropic'in ürünüdür.

Değişiklikler: [CHANGELOG.md](CHANGELOG.md). Güvenlik sorunları: [SECURITY.md](SECURITY.md).

---

Yazar: Mehmet Beyazit Mete · GitHub: [Baselaisez](https://github.com/Baselaisez)
