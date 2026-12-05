/* bolum-sivi-tank.mjs — 2. bölüm: ortak perdeli sıvı-sıvı roket tankı (Falcon 9 ikinci kademe sınıfı yerleşim; yapı GÖSTERİMDİR).
 * Üç görünüm: bütün tank, ortak perde, üst (LOX) bölme / RP-1 dibi. Boşalma animasyonu: iki sıvı oranlı iner, ullage büyür, helyum tüketilir.
 * Sayılar model.mjs (SIVI: çap, kütleler Wikipedia "Falcon 9 Block 5", erişim 2026-12-05; boylar türetilir). */
import { kurSiviTank } from '../roket_3b_ortak/parca/tank.mjs';
import { SIVI, siviTankOlcu, siviSayilari, govdeCidari, evre, yumusak } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, yuzde, zemineOtur } from './ortak.mjs';

const SURE = 16, ADLAR = ['Bütün tank', 'Ortak perde', 'LOX bölmesi', 'RP-1 dibi'];
const OZET = [
  'Dikey ortak perdeli iki tank: üstte LOX, altta RP-1. Çanak biçimli ortak perde iki alüminyum deri ve aralarındaki petek çekirdekten oluşur; RP-1 yüzü köpükle yalıtılır, çünkü LOX 90 K civarındadır. LOX, RP-1 tankından yalıtımlı bir downcomer ile geçerek motora iner. Gövde Al-Li alaşımlı, içeride LOX bölmesinde ortogrid, RP-1 bölmesinde izogrid kaburga ağı vardır; halka baffle\'lar sıvının sıçramasını söndürür. Sıvı seviyeleri yan sondalarla ölçülür, ullage ısıtılmış helyumla basınçlandırılır.',
  'Ortak perde, iki farklı sıcaklıktaki sıvıyı tek yapıyla ayırır: üst deri LOX tarafında, alt deri RP-1 tarafındadır; aralarındaki petek çekirdek hem rijitlik verir hem ısı geçişini yavaşlatır. RP-1 yüzündeki köpük, kerosenin LOX\'a değen yüzeyde donmasını önler. Çanak kenarda gövde ile kaynaklanır; merkezdeki yaka downcomer\'in geçtiği deliği kapatır.',
  'LOX bölmesi: tepede basınçlandırma difüzörü gelen ısıtılmış helyumu yönlendirir ve sıvı yüzeyine doğrudan çarpmasını önler; yan sonda sıvı seviyesini kapasitif olarak okur. İç yüzde ortogrid kaburgalar ve iki halka baffle bulunur. Kubbe dışta köpükle kaplıdır; gövde parçaları sürtünme karıştırma kaynağı (FSW) dikişleriyle birleşir ve iki yanda kızaklar dizilir.',
  'RP-1 dibi: LOX downcomer\'in anti-vorteks huni ve levhaları sıvı çıkarken girdap oluşmasını önler; boru yalıtımla sarılır ve alt kubbeden flanşla çıkar. İzogrid kaburga ağı dik geometrisiyle kabuğu hafif tutar. RP-1 çıkışı alt kubbede merkezin dışındadır.',
];

export default {
  id: 'sivi-tank', ad: 'Ortak perde',
  ustYazi: 'Bölüm 2 · Sıvı-sıvı tank',
  baslik: 'Ortak perdeli tank: sıvı iner, ullage büyür',
  altBaslik: 'LOX ve RP-1 aynı oranda boşalır; iki ullage helyumla basınçlı tutulur.',
  kur({ THREE, M }) {
    const o = siviTankOlcu(), grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 0, 0], r: 3.2, guc: 0.4 });
    const tank = kurSiviTank(THREE, M, { olcu: { R: o.R, hd: o.hd, db: o.db, gp: o.gp, LL: o.LL, LF: o.LF, rdD: o.rdD } });
    grup.add(tank); zemineOtur(THREE, tank, 0.02); grup.updateMatrixWorld(true);
    const e = tank.userData, R = o.R;
    let secim = 0, son = null, say = null;
    const nok = (x, y, z = 0) => (v) => { v.set(x, typeof y === 'function' ? y() : y, z); tank.localToWorld(v); return v; };
    const sab = (ad, x, y, alt = null, ek = {}) => ({ ad, alt, ...ek, nokta: nok(x, y) });
    const topY = (r) => o.LL + o.hd * Math.sqrt(1 - (r / R) ** 2), botY = (r) => -o.LF - o.hd * Math.sqrt(1 - (r / R) ** 2);
    const yakin = (yLok, mesafe, yon = [0.55, 0.16, 1], yari = 2.6) => {
      const v = new THREE.Vector3(...yon).normalize(), h = tank.localToWorld(new THREE.Vector3(0.3, yLok, 0)).addScaledVector(new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), v).normalize(), -1.9);   // nesne başlık bloğunun sağında dursun
      const kutu = new THREE.Box3(new THREE.Vector3(h.x - yari, h.y - yari * 0.7, h.z - yari), new THREE.Vector3(h.x + yari, h.y + yari * 0.7, h.z + yari));
      return { hedef: h.toArray(), konum: h.clone().addScaledVector(v, mesafe).toArray(), kutu };
    };
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Görünüm', varsayilan: 0, kesitVar: true, patlatVar: false, sure: SURE, donukT: 6,
      k1: { ad: 'Dolu oran', min: 0.1, max: 1, adim: 0.01, deger: 0.6, bicim: (v) => yuzde(v) }, k2: null,
      isik: { merkez: [0, 0, 0], r: 6 },
      kaynak: `Yapı GÖSTERİMDİR (Falcon 9 ikinci kademe sınıfı yerleşim: LOX üstte, RP-1 altta; ortak perdenin ve iç kaburga ağının ölçüleri yayımlanmış çizimden alınmadı). Kaynaklı: çap 3,7 m, LOX 75 200 kg, RP-1 32 300 kg, boş kütle 4 000 kg, alüminyum-lityum gövde, ısıtılmış helyum ve COPV ile basınçlandırma (Wikipedia, "Falcon 9 Block 5", erişim 2026-12-05); LOX 1190,6 ve RP-1 810 kg/m³ (roket_motor_ortak/cevrim.mjs). Türetilmiş: tank boyları (LOX bölmesi ${ondalik(o.LL, 2)} m, RP-1 bölmesi ${ondalik(o.LF, 2)} m) propellant hacimlerinden ve kubbe geometrisinden (RP-1 hacmi kabuk integrali, Simpson); seviye ikiye bölmeyle. Gösterim: kubbe derinliği 0,6·R, perde çanağı 0,5·R, perde kalınlığı 0,18 m, cidar 30 mm (gerçek ≈ mm), izogrid ve petek ölçüleri. Varsayım: ullage 0,30 ve 0,34 MPa, 150 K. Al-Li 2195 σ = 500 MPa ve 2 700 kg/m³ genel bilgidir, doğrulanmadı.`,
      secimDegisti(i) { secim = i; },
      kesitAyarla(b) { tank.userData.kesit(b); },
      cekim(i) {
        if (i === 0) return cerceve(THREE, tank, { yon: [0.5, 0.14, 1], pay: 1.02, sagPay: 0.42 });
        if (i === 1) return yakin(-0.6, 14);
        if (i === 2) return yakin(3.9, 14.5);
        return yakin(-4.0, 14.5, undefined, 3.0);   // yari 3.0: sağ etiket sütunu tank duvarından ~20 px açılsın
      },
      etiketler(i) {
        const yL = () => son?.yL ?? o.LL + o.hd, yF = () => son?.yF ?? 0;
        if (i === 0) return [
          sab('LOX ullage (ısıtılmış He)', 0.7, () => Math.min(topY(0.7) - 0.1, (yL() + topY(0.7)) / 2 + 0.05), () => say ? `${ondalik(say.ullajL, 1)} m³` : ''),
          sab('LOX', -1.1, () => Math.max(-0.4, (yL() - 0.8) / 2), () => say ? `${ondalik(say.mLox / 1000, 1)} t` : ''),
          sab('Ortak perde (petek çekirdek)', -1.35, -0.74),
          sab('RP-1', -1.1, () => (yF() + botY(1.1)) / 2, () => say ? `${ondalik(say.mRp1 / 1000, 1)} t` : ''),
          sab('LOX downcomer (yalıtımlı)', 0, -2.3),
          sab('İzogrid kaburga ağı', -1.8, -3.0),
          sab('Basınçlandırma girişi', 0.5, topY(0.16) + 1.05),
        ];
        if (i === 1) return [
          sab('Üst deri (LOX yüzü)', -1.2, -0.62), sab('Petek çekirdek', -1.3, -0.72), sab('RP-1 yüzü köpük yalıtımı', -1.4, -0.84),
          sab('Perde yakası ve cıvata halkası', -0.32, -0.9), sab('Perde kenar kaynağı', -R, 0),
          sab('Anti-vorteks huni', -0.12, -0.6), sab('Ortogrid kaburga (LOX)', -1.82, 1.4),
        ];
        if (i === 2) return [
          sab('Basınçlandırma difüzörü', 0, topY(0.16) - 0.28), sab('Kapasitif seviye sondası', 0.78, 3.4), sab('Halka baffle', -1.7, 3.05),
          sab('Ortogrid kaburga', -1.82, 2.2), sab('FSW dikişi', -(R + 0.03), 3.15), sab('LOX ullage', -0.9, () => Math.min(topY(0.9) - 0.2, (yL() + topY(0.9)) / 2), () => say ? `${ondalik(say.ullajL, 1)} m³` : ''),
          sab('Üst kubbe köpüğü', -1.5, topY(1.5) + 0.05),
        ];
        return [
          sab('Anti-vorteks huni ve levha', -0.1, -0.5), sab('Downcomer flanşı', 0, -5.2), sab('Alt kubbe', -1.3, botY(1.3)),
          sab('İzogrid kaburga', -1.82, -2.2), sab('RP-1 seviye sondası', -0.8, -3.4),   // halka baffle yalnız tur 0'da: etiket üst sınırı 7, RP-1 çıkışına yer
          /* tank.mjs rp1Cikis (r0 0,95 m, +X, kesit düzleminde): çapa flanşta, yerel −Y dış normal */
          ...(tank.userData.parcalar?.rp1Cikis ? [{ ad: 'RP-1 çıkışı (eksen dışı)', alt: null, nokta: (v) => tank.userData.parcalar.rp1Cikis.localToWorld(v.set(0, -0.27, 0)) }] : []),
          sab('RP-1', -1.1, () => (yF() + botY(1.1)) / 2, () => say ? `${ondalik(say.mRp1 / 1000, 1)} t` : ''),
        ];
      },
      guncelle(t, ui) {
        const q = ui.k1Elle ? ui.k1 : 1 - 0.88 * yumusak(0.05, 0.95, evre(t, SURE));
        son = tank.userData.ayarla({ q }); say = siviSayilari(o, q);
        const S = say, tCid = govdeCidari(SIVI.pLox.v, R);
        return {
          ad: ADLAR[secim] === 'Bütün tank' ? 'Ortak perdeli sıvı-sıvı tank' : `Ortak perdeli tank: ${ADLAR[secim].toLowerCase().replace('lox', 'LOX').replace('rp-1', 'RP-1')}`, ozet: OZET[secim], k1: q,
          sayilar: [
            ['LOX kütlesi', `${ondalik(S.mLox, 0)} kg (tam: ${ondalik(SIVI.mLox.v, 0)})`], ['RP-1 kütlesi', `${ondalik(S.mRp1, 0)} kg (tam: ${ondalik(SIVI.mRp1.v, 0)})`],
            ['Ullage hacmi (LOX + RP-1)', `${ondalik(S.Vullaj, 1)} m³`], ['Ullage helyum kütlesi (türetim)', `${ondalik(S.mHe, 2)} kg`],
            ['LOX / RP-1 seviyesi (perde kenarı = 0)', `${ondalik(S.yL, 2)} / ${ondalik(S.yF, 2)} m`], ['Çap · toplam boy', `${ondalik(2 * R, 1)} m · ${ondalik(o.Ltop, 1)} m`],
            ['Gövde cidarı (türetim, SF 1,4)', `${ondalik(tCid * 1000, 2)} mm`],
          ],
        };
      },
    };
    void e;
    return B;
  },
};
