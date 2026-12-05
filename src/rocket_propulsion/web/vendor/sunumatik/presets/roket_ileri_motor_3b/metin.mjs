/* metin.mjs — bölüm başlıkları, panel açıklamaları ve "Kaynak ve model" metinleri (saf veri). Kaynaklar bu oturumda
 * okundu: model.mjs KAYNAK (erişim 04.12.2026). Sayılar kaynaklı değilse metinde `gösterim` / `varsayım` yazar. */
import { KAYNAK, ERISIM, XRS, RL10, RDE } from './model.mjs';

export const METIN = Object.freeze({
  halka: {
    kisa: 'Halka aerospike', ust: 'Dış genleşme · irtifa dengelemesi', baslik: 'Halka aerospike',
    alt: 'Çanın bir yanı tıkaç, öbür yanı dış hava: alçakta hava jeti tıkaca bastırır, yükseldikçe jet açılır.',
    ozet: 'Yirmi dört hücre akışı kesik bir tıkacın üstüne içe doğru püskürtür. Akışın iç sınırı katı yüzey, dış sınırı ortam basıncının biçimlediği serbest jet sınırıdır. Tasarım basıncından yüksek ortamda (alçakta) sınır içe döner ve akış yalnız ortam basıncına kadar genleşir; çan lülede görülen aşırı genleşme ve ayrılma olmaz. Yükseklerde sınır dışa açılır ve tıkaç sabit alan oranlı bir lüle gibi çalışır. Kesik tabana türbin egzozu üflenir (taban kanaması).',
  },
  dogrusal: {
    kisa: 'Doğrusal aerospike', ust: 'XRS-2200 / X-33 sınıfı', baslik: 'Doğrusal aerospike',
    alt: 'İki rampa, iki hücre sırası. Sıraları ayrı ayrı kısmak itkiyi gimbalsız yönlendirir.',
    ozet: 'Halka tıkacın düzleme açılmış biçimi: akış iki rampa boyunca genleşir, yan plakalar uçları sınırlar. Bir rampanın hücreleri daha az, öbürününkiler daha çok kısılınca toplam itki aynı kalır, rampalar arasında yunuslama momenti doğar (animasyon ±%12, gösterim). Oda basıncı ve alan oranı XRS-2200 kaynaklıdır; hücre sayısı, rampa genişliği ve kısma genliği gösterimdir.',
    grafikNot: 'Sabit çan: aynı ε = 58 ve pc = 5,8 MPa ile Rao %80 çanı (Summerfield ayrılmasıyla). İdeal zarf: her irtifada pe = pa.',
  },
  ciftcan: {
    kisa: 'Çift çan', ust: 'Denetimli ayrılma', baslik: 'Çift çan lüle',
    alt: 'Alçakta akış dönüm noktasında kopar, yükseldikçe ikinci çana tutunur: iki alan oranı, hareketli parça yok.',
    ozet: 'Taban çanın sonunda duvar açısı birden büyür (dönüm noktası). Alçakta tam çanın çıkış basıncı Summerfield sınırının (0,4·pa) altındadır; akış dönüm noktasında, simetrik ve sabit bir çizgide ayrılır ve lüle ε₁ = 15 gibi çalışır. Ortam basıncı düşünce ayrılma çizgisi çıkışa koşar ve akış uzantıya tutunur (ε = 45). Uzantı ancak tutunmuş akışla ısınır. Kip geçişi gerçekte milisaniyeler sürer ve histerezis gösterir; burada geçiş ±0,3 km bandına yayıldı.',
  },
  ed: {
    kisa: 'E-D lüle', ust: 'İçten dışa tıkaç', baslik: 'Genleşme–sapma (E-D) lülesi',
    alt: 'Merkezdeki tabla akışı dışa saptırır; serbest sınır bu kez içte, tablanın arkasındaki izdedir.',
    ozet: 'Akış oda ile tabla kenarı arasındaki halka boğazdan dışa çıkar, tabla kenarındaki genleşme yelpazesiyle eksene döner ve dış çana yaslanır. Alçakta tablanın arkasındaki iz ortama açıktır: hava girer, akış halkası daralır ve akış ortam basıncına kadar genleşir (irtifa dengelemesi). Yükseldikçe iz kapanır, içeride hapsolan sıcak gaz dolaşır ve lüle sabit alan oranlı çan gibi davranır.',
  },
  uzayan: {
    kisa: 'Uzayan lüle', ust: 'RL10B-2 sınıfı · üst kademe', baslik: 'Uzayan lüle',
    alt: 'Karbon–karbon etek vidalı millerle aşağı kayar; alan oranı 86’dan 280’e büyür.',
    ozet: 'Kısa bir sabit lüle kademe içinde az yer kaplar; ayrıldıktan sonra etek aşağı kayar ve lüle tam boyuna ulaşır. RL10B-2’nin çapı, kapalı ve açık boyu kaynaklıdır; sabit lülenin alan oranı (ε₁ ≈ 86) bu boylardan türetildi. Etek iki iç içe kesit olarak çizildi (gösterim). Karşılaştırma eğrisi eteğin hiç açılmadığı durumdur. Deniz seviyesinde sabit lüle de ayrılır: bu motor havada çalışmak için değildir.',
    grafikNot: 'Karşılaştırma: etek kapalı (ε₁ sabit Rao çanı). Açılma kararı CF(ε) > CF(ε₁) olduğu irtifada (en iyi açılma varsayımı); RL10B-2’de etek ateşlemeden önce açılır.',
  },
  rde: {
    kisa: 'RDE', ust: 'Basınç kazançlı yanma', baslik: 'Dönen patlama motoru',
    alt: 'Halka kanalda patlama cepheleri döner; her cephe önündeki taze karışımı yakar, ürünler eksenel çıkar.',
    ozet: 'Enjektör halkası kanala sürekli taze karışım verir. Patlama cephesi geçtikten sonra karışım tabakası yeniden büyür ve bir sonraki cephe onu yakar. Cephenin tepesinden ürünlerin içine eğik şok uzanır, eski ve yeni ürünleri kayma çizgisi ayırır. Cepheler kilohertz düzeyinde döner; görüntüde çok yavaşlatıldı. Kanal yapısı ve oranlar gösterimdir; CF eğrisi kısa tıkacın ideal dengelemesiyle hesaplandı (yanmanın basınç kazancı CF’ye girmez).',
    grafikNot: 'Sabit çan: aynı ε = 8 ile Rao %80 çanı. RDE’nin yararı yanmadadır (c* ve basınç kazancı); bu grafik yalnız lüle tarafını gösterir.',
  },
  karsilastirma: {
    kisa: 'Karşılaştırma', ust: 'Bütün mimariler · ölçeksiz', baslik: 'Karşılaştırma',
    alt: 'Altı motor aynı irtifada ve aynı kısmada. Panel bu irtifadaki itki katsayılarını sıralar.',
    ozet: 'Aynı ortak tasarım noktasında (γ = 1,2, pc = 7 MPa; doğrusal aerospike 5,8 MPa) itki katsayıları. Dengeleyen lüleler (aerospike, E-D) alçakta ideal zarfa yakın kalır; sabit alan oranlılar yüksekte öne geçer. Motorlar aynı yüksekliğe ölçeklendi: boyutlar karşılaştırılamaz.',
  },
});

const ort = `Model: tek boyutlu izantropik akış, γ = 1,2, pc = 7 MPa (roket_motor_ortak/lule.mjs TASARIM: Rocket Propulsion Lab <code>nozzle.py</code> örnek durumu, gösterim); ortam basıncı ABD Standart Atmosferi 1976. Ayrılma Summerfield pw ≤ 0,4·pa (NASA SP-8120 s. 17; Wikipedia “Rocket engine nozzle” %30–45 aralığı verir, erişim ${ERISIM}). İdeal zarf: her irtifada uyumlu genleşme (ε ≤ 400). Sabit çan: Rao %80, ıraksama katsayısı λ dahil. Plüm ve akış renkleri fotoğraf gözlemine dayalı gösterimdir; ışıma yoğunluğu süreklilikten (A0/A) ölçeklenir. Kısma oda basıncını orantılı düşürür (pc = k·pc0).`;
export const MODEL_METNI = ort;

/* Kaynak metnindeki her ${…} değeri kendi <span>ına girer: ekranda metin düğümleri çıkarıcının parçalarıyla
   (ceviri-cikar şablonu ${…} yerinden böler) bire bir örtüşür, core/dil.js her parçayı ayrı çevirir. */
const ayri = (parca, ...deger) => parca.reduce((a, p, i) => a + p + (i < deger.length ? `<span>${deger[i]}</span>` : ""), "");

export const KAYNAK_METNI = Object.freeze({
  halka: ayri`Tıkaç konturu: dudaktan Mach çizgileri boyunca süreklilik (lule.mjs aerospikeKontur, Angelino 1964 biçimi). Hücreler akışı içe 35° yönde Mc’ye kadar kendi içinde genleştirir (iç–dış genleşmeli tıkaç; açı varsayım), kontur M = Mc noktasından başlar. Dış serbest sınırın ilk açısı θ0 = ν(Ma) − ν(Me) (Ma: ortam basıncındaki Mach); tam boy ucundaki sınır yarıçapı süreklilikten r² = re²·ε_a/ε; aradaki eğri ikinci derece Bézier (gösterim). Kesik tıkaç: tam boyun %25’i, %1,5 momentum kaybı payı (varsayım; lule.mjs). Taban kanaması ilkesi: ${KAYNAK.aerospike.ad} (kesik tıkaçta tabana az miktarda gaz üflemenin benzer etki verdiği belirtilir; erişim ${ERISIM}); türbin egzozunun tabana verilmesi gösterimdir. Hücre sayısı 24 ve bütün boyutlar gösterimdir (re = 0,5 m).`,
  dogrusal: ayri`${KAYNAK.xrs.ad} (erişim ${ERISIM}): ${KAYNAK.xrs.deger}. ${KAYNAK.aerospike.ad} (erişim ${ERISIM}): deniz seviyesi 909,3 kN / 339 s, vakum 1184,3 kN / 436,5 s; doğrusal dizilimde tek tek motor kısmasıyla yönlendirme. Bu sayfada pc = ${XRS.pc / 1e6} MPa ve ε = ${XRS.eps} kaynaktan; hücreler içe 30° (varsayım), 2 × 10 hücre, rampa genişliği 1,3 m ve kısma genliği ±%12 gösterimdir. Yunuslama momenti M = (F_sağ − F_sol)·d, F = 909 kN (deniz seviyesi kaynaklı itki), d rampa itki merkezinin eksenden uzaklığı (geometriden, gösterim).`,
  ciftcan: ayri`Çift çan geometrisi lule.mjs bicimGeometrisi('ciftcan'): ε₁ = 15 Rao taban çanı, dönüm noktasında +10° duvar açısı sıçraması, ε = 45 uzantı, çıkışta 6° (gösterim). Kip: tam çanın pe’si Summerfield sınırının üstündeyse yüksek kip; altındaysa ayrılma dönüm noktasında (lule.mjs bicimCF). Denetimli ayrılma sınıfı: ${KAYNAK.lule.ad} (“çift çan / basamaklı lüle”, erişim ${ERISIM}). Uzantının radyatif soğutulduğu ve sıcaklıkları (950–1450 K) gösterimdir.`,
  ed: ayri`E-D konturu lule.mjs edKontur: tabla kenarındaki merkezli Prandtl–Meyer yelpazesinin Mach çizgileri boyunca süreklilik, ri = 1,8·rt (varsayım). İz sınırı lule.mjs edIcSinir: açık izde ilk açı ν(Me) − ν(Ma) ve çıkış yarıçapı süreklilikten; kapalı izde ilk açıdan doğrusal kapanma. İdeal dengeleme (iz basıncı = pa) alt sınırsız kabul edildi; emme kaybı sıfır (tabanOran = 1, varsayım). E-D tanımı: ${KAYNAK.lule.ad} (“merkez gövdeyle saptırılan radyal dış akış”, erişim ${ERISIM}). Bu oturumda E-D için kaynaklı motor verisi okunmadı; boyutlar gösterimdir. Tabla kenarının akkor sıcaklığı gösterimdir.`,
  uzayan: ayri`${KAYNAK.rl10.ad} (erişim ${ERISIM}): ${KAYNAK.rl10.deger}. Burada re = ${RL10.cap / 2} m ve ε = ${RL10.eps} → rt; Rao %80 konturunda etek boyu ${RL10.boyAcik} − ${RL10.boyKapali} = 1,95 m’den sabit lüle sonu ve ε₁ türetildi. İki iç içe kesit, üç bilyalı vida mili ve elektrik motorları gösterimdir (kaynak düzenek ayrıntısı vermiyor). Etek sıcaklıkları (1050–1650 K) gösterimdir. pc = 7 MPa ortak tasarım noktası (RL10 oda basıncı kaynakta yok).`,
  rde: ayri`${KAYNAK.rde.ad} (erişim ${ERISIM}): ${KAYNAK.rde.deger}. Kanal boyutları (Ro = ${RDE.Ro * 100} cm, Ri = ${RDE.Ri * 100} cm, boy ${RDE.Lc * 100} cm) lule.mjs 'rde' gösterimi; dalga hızı D = ${RDE.D} m/s varsayım (kaynak sayı vermiyor). Frekans f = n·D/(2π·r_ort). Akış yapısı (taze karışım tabakası, cephe, eğik şok, kayma çizgisi) bilinen açılmış kanal resminin gösterimidir; sayısal benzetim değildir. Gaz rengi CH₄/O₂ (JAXA uçuşunun yakıtı) gösterimi.`,
  karsilastirma: ayri`Her motorun kaynakları kendi bölümünde. Değerler model.mjs cfOzet ile aynı irtifada hesaplandı; doğrusal aerospike XRS-2200 basıncıyla (5,8 MPa), ötekiler 7 MPa ile çalışır (aynı kısma oranı). Uzayan lüle RL10B-2 sınıfı ε = 280’dir; yüksek irtifadaki üstünlüğü büyük alan oranındandır.`,
});
