/* bolum-segment.mjs — 4. bölüm: segmentli güçlendiricinin saha eklemi (Shuttle SRB sınıfı). Tang üst segmentte, clevis alt segmentte (Rogers c.IV);
 * iki O-ring (yeniden tasarımda üç), ortalama aralık 0,004 in, ateşlemede ≈ 0,029 in açılma — kaynaklı. Blok, oluk, pim ve macun boyutları GÖSTERİM;
 * çizimde aralık okunsun diye ×10 abartıldı, panel gerçek değeri yazar. Tarihsel not kısa ve tarafsızdır. */
import { kurSahaEklemi, EKLEM } from '../roket_3b_ortak/parca/kati.mjs';
import { cerceve, isiklar, ondalik } from '../roket_parca_3b/ortak.mjs';
import { sigdirSerbest, kutuOrnek } from './serbest.mjs';

const SECENEK = ['Saha eklemi', 'O-ring oluğu (yakın)', 'Segment istifi'], TURLER = ['eklem', 'oring', 'istif'];
const SURE = 10;
const OZET = [
  'Segmentli güçlendiricide dört döküm segment sahada üst üste konur. Üst segmentin tang\'ı alt segmentin clevis yuvasına girer; çevresel pimler iki parçayı kenetler. Sıcak gazın eklemden kaçmasını O-ring\'ler önler; tane ile yalıtımın arasına çinko kromat macun konur.',
  'Yakın görünüm: clevis iç bacağındaki iki oluğa oturan O-ringler tang yüzeyine sıkışır. Basınç yükselince eklem dönüp aralığı açar; conta ancak o an aralığı kapatacak esneklikte kalırsa sızdırmaz. Aralık değerleri kaynaklıdır; çizim abartılıdır.',
  'Dört segmentli istif: üç saha eklemi, her biri yukarıdaki tang-clevis düzeni. Segment boyları gösterimdir; ölçek ve çevresel pin sırası temsilidir.',
];
const NOT = 'Tarihsel not: 28 Ocak 1986, STS-51L. Rogers Komisyonu nedeni, sağ katı motorun arka saha ekleminde basınç contasının yenilmesi olarak bildirdi; tasarım sıcaklığa, boyutlara, malzemeye, yeniden kullanıma, işlemeye ve dinamik yüke duyarlıydı. Yeniden tasarımda üçüncü bir O-ring eklendi (Wikipedia SRB).';

export default {
  id: 'segment', ad: 'Segment',
  ustYazi: 'Bölüm 4 · Segmentli güçlendirici',
  baslik: 'Saha eklemi: tang, clevis ve O-ringler',
  altBaslik: 'Çeyrek kesit: ateşlemede eklem açılır, conta aralığı kapatmak zorundadır.',
  kur({ THREE, M }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [1.8, 0, 0], r: 0.35, guc: 0.4 });
    const onb = new Map(); let secim = 0, yeni = false, kesitD = true, son = { aralik: 0.1, acilma: 0 };
    const ek = (i, y) => {
      const a = `${i}|${y}`;
      if (!onb.has(a)) { const o = kurSahaEklemi(THREE, M, { tur: TURLER[i], yeniTasarim: y }); o.visible = false; grup.add(o); o.userData.kesit(kesitD); onb.set(a, o); }
      return onb.get(a);
    };
    const secili = () => ek(secim, yeni);
    const merkez = (i) => i === 2 ? [0, 0, 0] : [EKLEM.Rd.v - 0.06, i === 1 ? 0.05 : 0.07, 0];
    const B = {
      grup, secenekler: SECENEK, secimAdi: 'Görünüm', varsayilan: 0, kesitVar: true, sure: SURE, donukT: 4,
      k1: { ad: 'Oda basıncı (ateşleme)', min: 0, max: 1, adim: 0.01, deger: 0, bicim: v => `${ondalik(v * 100, 0)}%`, duraklatir: true },
      k2: null, patlatVar: true, patlatAd: 'Yeniden tasarım (3 O-ring)', patlatVarsayilan: false,
      isik: { merkez: [1.8, 0, 0], r: 1.2 },
      kaynak: 'Kaynaklı: SRB çapı 3,71 m, gövde zarı 0,5 in, O-ring çapı 0,280 in (+0,005 −0,003), ortalama aralık 0,004 in, ateşlemede aralık açılması ≈ 0,029 in (ana O-ring) ve 0,017 in (yedek) — Rogers Komisyonu c.IV; tang üst, clevis alt; NBR yalıtım ve çinko kromat macun; dört segment, üç saha eklemi; üçüncü O-ring: Wikipedia SRB. Erişim 2026-12-05. Çıkarım: O-ring olukları clevis iç bacağındadır (raporun "tang O-ring sealing surface" ifadesinden); birincil çizimden doğrulanmadı. GÖSTERİM: blok kalınlığı, oluk ölçüleri, pim sayısı ve boyu, macun kalınlığı, segment boyları, yeniden tasarımdaki üçüncü O-ring konumu. Çizim aralığı gerçek 0,10 mm\'nin ×10 abartısıdır.',
      secimDegisti(i) { secim = i; },
      kesitAyarla(b) { kesitD = b; for (const o of onb.values()) o.userData.kesit(b); },
      patlatAyarla(b) { yeni = b; },
      cekim(i) {
        for (const [a, o] of onb) o.visible = a === `${i}|${yeni}`; const o = ek(i, yeni); o.visible = true; o.updateWorldMatrix(true, true);
        const u = o.userData, yz = i === 2 ? [1, 0.22, 1] : [0.2, 0.1, 1];
        /* serbest dikdörtgene sığdırma (serbest.mjs): modelin örnekleri başlığın altında, etiket sütunu için sağda pay */
        const kutu = i === 2 ? [-EKLEM.Rd.v, EKLEM.Rd.v, -4.4, 4.4, -EKLEM.Rd.v, EKLEM.Rd.v] : i === 1 ? [u.rSi - 0.03, u.rO + 0.01, -0.14, 0.34, -0.05, 0.05] : [u.rI - 0.1, u.rO + 0.02, -0.34, 0.34, -0.6, 0.05];
        const P = kutuOrnek(THREE, o, kutu, i === 2 ? 2 : 3), m = o.localToWorld(new THREE.Vector3((kutu[0] + kutu[1]) / 2, (kutu[2] + kutu[3]) / 2, (kutu[4] + kutu[5]) / 2));
        const g = sigdirSerbest(THREE, { P, yon: yz, merkez: m, sol: 12, sag: 330 });
        return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), kutu: new THREE.Box3().setFromPoints(P) };
      },
      etiketler(i) {
        const o = ek(i, yeni), u = o.userData, nk = (x, y) => (v) => { v.set(x, y, 0); o.localToWorld(v); return v; };
        if (i === 2) return [
          { ad: 'Segment (D6AC çelik)', alt: () => 'beyaz kaplamalı', nokta: (v) => { v.set(-EKLEM.Rd.v * 0.2, 1.3, EKLEM.Rd.v * 0.98); o.localToWorld(v); return v; }, taraf: 'sag' },
          { ad: 'Saha eklemi', alt: () => 'tang üstte, clevis altta', nokta: nk(EKLEM.Rd.v, 0), taraf: 'sag' },
          { ad: 'Yakıt tanesi', nokta: nk(EKLEM.Rd.v - 0.35, 1.1), taraf: 'sag' },
        ];
        if (i === 1) return [
          { ad: 'Ana O-ring', alt: () => 'ilk sızdırmazlık', nokta: nk(u.rMerkez, u.yo[u.yo.length - 1]), taraf: 'sag' },
          { ad: 'Yedek O-ring', nokta: nk(u.rMerkez, u.yo[0]), taraf: 'sag' },
          { ad: 'Clevis iç bacağı', nokta: nk(u.rI + 0.008, 0.03), taraf: 'sag' },
          { ad: 'Tang', alt: () => `aralık ${ondalik(son.aralik, 2)} mm (gerçek)`, nokta: nk((u.rt0 + u.rt1) / 2, 0.04), taraf: 'sag' },
          { ad: 'Clevis dış bacağı', nokta: nk((u.rO + u.rt1) / 2 + 0.003, 0.03), taraf: 'sag' },
          { ad: 'Oluk', nokta: nk(u.rMerkez - 0.0036, u.yo[0] - 0.013), taraf: 'sag' },
        ];
        return [
          { ad: 'Tang (üst segment)', nokta: nk((u.rt0 + u.rt1) / 2, 0.075), taraf: 'sag' },
          { ad: 'Clevis (alt segment)', alt: () => 'dış ve iç bacak', nokta: nk((u.rO + u.rt1) / 2 + 0.002, 0.04), taraf: 'sag' },
          { ad: 'O-ringler', alt: () => yeni ? 'üç adet (yeni tasarım)' : 'iki adet', nokta: nk(u.rMerkez, (u.yo[0] + u.yo[1]) / 2), taraf: 'sag' },
          { ad: 'Çevresel pim + tutma bandı', nokta: nk(u.rO + 0.004, 0.056), taraf: 'sag' },
          { ad: 'NBR yalıtım', alt: () => 'iç yüzde', nokta: nk(u.rI - 0.02, -0.12), taraf: 'sag' },
          { ad: 'Çinko kromat macun', nokta: nk(u.rI - 0.02, u.yT), taraf: 'sag' },
        ];
      },
      guncelle(t, ui) {
        secim = ui.secim; const o = secili(); for (const [a, x] of onb) x.visible = a === `${secim}|${yeni}`;
        const ph = (t % SURE) / SURE, p = ui.k1Elle ? ui.k1 : ph < 0.1 ? 0 : ph < 0.4 ? ((ph - 0.1) / 0.3) ** 2 * (3 - 2 * (ph - 0.1) / 0.3) : ph < 0.8 ? 1 : 1 - (ph - 0.8) / 0.2;
        son = o.userData.ayarla({ p });
        return {
          k1: p, ad: SECENEK[secim], ozet: `${OZET[secim]} ${NOT}`,
          sayilar: [['Tang–clevis aralığı (gerçek)', `${ondalik(son.aralik, 2)} mm`], ['Ateşlemede açılma', `${ondalik(son.acilma, 2)} mm`], ['Açılma sınırı (ana O-ring)', `${ondalik(EKLEM.acilma.v * 1000, 2)} mm (0,029 in)`],
            ['O-ring kesit çapı', `${ondalik(EKLEM.oring.v * 1000, 2)} mm (0,280 in)`], ['Çap, gövde zarı', `${ondalik(2 * EKLEM.Rd.v, 2)} m · ${ondalik(EKLEM.t.v * 1000, 1)} mm`], ['O-ring sayısı', yeni ? '3 (yeni tasarım)' : '2 (STS-51L)']],
        };
      },
    };
    return B;
  },
};
