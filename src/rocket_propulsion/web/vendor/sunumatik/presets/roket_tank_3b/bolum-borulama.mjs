/* bolum-borulama.mjs — 3. bölüm: LOX besleme hattı (tank çıkışından motor girişine). Yapı GÖSTERİMDİR (genel kriyojenik hat mimarisi).
 * Animasyon: chilldown (soğutma hattı açılır, ıslanma önü tanktan motora ilerler, hat donar ve büzülür), ana akış, gimbal hareketi.
 * Sayılar model.mjs (HAT): süreklilik, Darcy-Weisbach, ısıl büzülme, chilldown zaman sabiti. Kaynak etiketleri orada. */
import { kurBeslemeHatti } from '../roket_3b_ortak/parca/borulama.mjs';
import { HAT, hatSayilari, isilBuzulme, chillTau, chillSicaklik, evre, yumusak } from './model.mjs';
import { cerceve, isiklar, ondalik, zemineOtur } from './ortak.mjs';

const SURE = 20, ADLAR = ['Bütün hat', 'Prevalf', 'Körük ve eklem', 'Chilldown'];
const OZET = [
  'Tank dibinden motor girişine uzanan LOX hattı: kaynaklı tank dibi ve anti-vorteks levhaları, flanşlı prevalf, vakum ceketli boru, ısıl büzülmeyi karşılayan kayan eklem, motorun gimbal hareketini taşıyan körük, köpükle yalıtılmış boru, türbinli debimetre ve motor girişi. Yan hat (25 mm) hattı ateşlemeden önce soğutur: LOX tanktan yavaşça süzülür, sıcak boruyu kaynatıp soğutur. Animasyonda ıslanma önü tanktan motora ilerler, boru donar ve kısalır.',
  'Prevalf: küresel, pnömatik eyleyicili, tam geçişli vana, iki yanda flanş ve conta halkaları (12 cıvata). Tank ile hat arasındaki vana ateşleme öncesi kapalı tutar. Açıkken delik hat çapında olduğundan basınç kaybı küçüktür. Flanş cıvata adımı 2π·r_b/n ile kontrol edilir.',
  'Kayan eklem 90 K\'e soğuyan çelik hattın büzülmesini (ΔL = α·L·ΔT) karşılar; körük motor gimbal açısını hattı bükmeden taşır. Körüğün katlı yapısı iç basınçta uzamaya karşı çevresel bantla tutulur. Yalıtımsız parçalar chilldown\'da don tutar; köpük ve vakum ceketi içeriği dış sıcaklıktan ayırır.',
  'Chilldown hattı: boru çapı ana hattın sekizde biridir. Teden çıkan hat solenoid vanadan, AN B-somunlu rakordan (-16: 1 inç ≈ 25 mm tüp) ve çek valften geçip tank dibine ulaşır. Çek valf hat basınç altında kalmışken ters akışı keser. Sıcak boru sıvıyı kaynatır (film kaynaması), duvar sıcaklığı T(t) = T_sat + (T₀ − T_sat)·e^(−t/τ) ile iner.',
];

export default {
  id: 'borulama', ad: 'Borulama',
  ustYazi: 'Bölüm 3 · Kriyojenik besleme hattı',
  baslik: 'LOX hattı: ıslanma önü ilerler, boru donar ve kısalır',
  altBaslik: 'Chilldown, ana akış, gimbal hareketi: her parça kendi görevini yapar.',
  kur({ THREE, M }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [2, 0, 0], r: 2.2, guc: 0.25 });
    const hat = kurBeslemeHatti(THREE, M, { cap: 0.2 }); grup.add(hat); zemineOtur(THREE, hat, 0.3); grup.updateMatrixWorld(true);
    const h = hat.userData.hat, P = hat.userData.parcalar, D = h.D, r = h.r;
    let secim = 0, son = null;
    const nok = (x, y, z = 0) => (v) => { v.set(x, y, z); hat.localToWorld(v); return v; };
    const sab = (ad, x, y, alt = null, ek = {}) => ({ ad, alt, ...ek, nokta: nok(x, y) });
    const yakin = (x, y, mesafe, yon = [0.3, 0.38, 1], yari = 0.6) => {
      const v = new THREE.Vector3(...yon).normalize(), c = hat.localToWorld(new THREE.Vector3(x, y, 0)).addScaledVector(new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), v).normalize(), 0.0 * mesafe);
      return { hedef: c.toArray(), konum: c.clone().addScaledVector(v, mesafe).toArray(), kutu: new THREE.Box3(new THREE.Vector3(c.x - yari, c.y - yari * 0.55, c.z - yari), new THREE.Vector3(c.x + yari, c.y + yari * 0.55, c.z + yari)) };
    };
    const hatBoyu = h.motorFlansX;   // tank flanşından motor girişi flanşına, ölçekli hat (m)
    const dizi = (t) => {
      const u = ((t % SURE) + SURE) % SURE;
      const chill = yumusak(0.3, 1.2, u) * (1 - yumusak(9, 10.2, u));
      const dolu = yumusak(1.5, 9, u), soguk = yumusak(2.2, 10.5, u), akis = yumusak(10, 11.2, u);
      const aci = yumusak(12, 13, u) * 0.1 * Math.sin((u - 12) / 3.2 * 2 * Math.PI);
      return { u, chill, dolu, soguk, akis, aci };
    };
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Görünüm', varsayilan: 0, kesitVar: true, patlatVar: false, sure: SURE, donukT: 13.8,
      k1: { ad: 'Gimbal açısı', min: -0.12, max: 0.12, adim: 0.005, deger: 0.06, bicim: (v) => `${ondalik(v * 180 / Math.PI, 1)}°`, duraklatir: true }, k2: null,
      isik: { merkez: [2, 0, 0], r: 3 },
      kaynak: `Yapı GÖSTERİMDİR (genel kriyojenik besleme hattı: kaynaklı tank dibi, flanşlar, prevalf, vakum ceketli ve köpük yalıtımlı boru, kayan eklem, gimbal körüğü, debimetre, chilldown hattı); belirli bir roketin çizimi değil. Çaplar VARSAYIM: ana hat ${ondalik(HAT.D.v * 1000, 0)} mm, chilldown hattı ${ondalik(HAT.Dchill.v * 1000, 0)} mm; hat boyu modelin ölçeğinden: ${ondalik(hatBoyu, 2)} m. Debi ${ondalik(HAT.mDot.v, 0)} kg/s VARSAYIM (≈ 981 kN, Isp 348 s, O/F 2,36: genel bilgi, doğrulanmadı). Türetim: süreklilik v = ṁ/(ρA); Darcy-Weisbach Δp = f·(L/D)·ρv²/2 ile Swamee-Jain f (Colebrook ile denetimde karşılaştırılır); ısıl büzülme ΔL = α·L·ΔT (304 paslanmaz α = 16·10⁻⁶ 1/K genel bilgi); chilldown toplu kütle τ = ρ·c·t/h (h = 150 W/m²K varsayım). LOX yoğunluğu 1190,6 kg/m³ (roket_motor_ortak/cevrim.mjs), viskozite 190 µPa·s ve kaynama 90 K genel bilgi, doğrulanmadı. AN (37° alev) bağlantı ve "dash sayısı = dış çap / 1/16 inç" kuralı genel bilgidir (Wikipedia "Flare fitting", erişim 2026-12-05, yalnız bağlantı türü). Animasyon zamanı gerçek chilldown süresinden ${ondalik(HAT.zamanOlcek.v, 0)} kat hızlıdır (gösterim).`,
      secimDegisti(i) { secim = i; },
      kesitAyarla(b) { hat.userData.kesit(b); },
      cekim(i) {
        if (i === 0) return cerceve(THREE, hat, { yon: [0.62, 0.3, 1], pay: 0.9, sagPay: 0.06, kaydir: [0, 0.05, 0] });
        if (i === 1) return yakin(h.preX0 + 0.35 * D, 0, 3.9, [0.35, 0.3, 1], 0.8);
        /* a long pipe cannot be close-up AND stay clear of the label columns: the whole line is framed (the columns stand outside its box), from a more side-on angle so the bellows and joint read */
        if (i === 2) return cerceve(THREE, hat, { yon: [0.42, 0.3, 1], pay: 1.0, sagPay: 0.06, kaydir: [0, 0.05, 0] });
        return yakin(h.teX - 0.9 * D, h.yChill * 0.5, 4.6, [0.2, 0.5, 1], 1.15);
      },
      etiketler(i) {
        const so = P.solenoid.position, ce = P.cekValf.position;
        if (i === 0) return [
          sab('Tank dibi ve anti-vorteks', h.xTankApeks - 0.1, 0.0), sab('Prevalf (küresel vana)', h.preX0 + 0.35 * D, 0),
          sab('Vakum ceketli boru', h.vkX + 1.5 * D, 1.9 * r), sab('Kayan eklem', h.keX + 1.6 * D, 1.3 * r),
          { ...sab('Gimbal körüğü', h.korX, 1.5 * r, () => son ? `${ondalik(son.aciDer, 1)}°` : ''), taraf: 'sag' }, { ...sab('Köpük yalıtımlı boru', h.kpX + 0.8 * D, 1.4 * r), taraf: 'sag' },
          { ...sab('Türbinli debimetre', h.dmX, 1.2 * r, () => son ? `${ondalik(son.mDot, 0)} kg/s` : ''), taraf: 'sag' },
        ];
        if (i === 1) return [
          sab('Küresel vana gövdesi', h.preX0 + 0.35 * D, 0.7 * r), sab('Pnömatik eyleyici', h.preX0 + 0.35 * D, 3.2 * r), sab('Flanş cıvata halkası', h.preX0 - 0.3 * D, 1.5 * r),
          sab('Conta halkası', h.preX0 + 0.8 * D + 0.1, 1.0 * r), sab('Tank dibi kaynağı', h.xTankApeks - 0.05, 1.3 * r), sab('LOX akışı', h.preX0 + 0.35 * D, 0, () => son ? `${ondalik(son.v, 1)} m/s` : ''),
        ];
        if (i === 2) return [
          sab('Kayan eklem (boru içinde boru)', h.keX + 1.5 * D, 1.2 * r, () => son ? `strok ${ondalik(son.strokMm, 1)} mm` : ''), sab('Vakum ceketli boru', h.vkX + 2 * D, 1.9 * r),
          sab('Gimbal körüğü', h.korX, 1.6 * r, () => son ? `${ondalik(son.aciDer, 1)}°` : ''), sab('Emniyet teli ve bant', h.keX + 0.5 * D, 1.15 * r),
          sab('Köpük yalıtımlı boru', h.kpX + 0.8 * D, 1.4 * r), sab('Hat desteği', h.vkX + 1.5 * D, -2.2 * r),
        ];
        return [
          sab('Chilldown solenoid vanası', so.x, h.yChill + 0.02), sab('AN B-somunlu rakor (-16)', so.x - 0.55 * D, h.yChill + 0.01, null, { taraf: 'sag' }), sab('Çek valf', ce.x, h.yChill + 0.02, null, { taraf: 'sag' }),   /* sol sütunda yazıları boru hattının üstüne biniyordu */
          sab('Chilldown hattı (25 mm)', h.teX - 0.1, h.yChill), sab('Te (çıkış makarası)', h.teX, r * 1.0), sab('Ana LOX hattı', h.teX - 1.4 * D, 0, () => son ? `T ${ondalik(son.T, 0)} K` : ''),
        ];
      },
      guncelle(t, ui) {
        const d = dizi(t), aci = ui.k1Elle ? ui.k1 : d.aci;
        const dolu = ui.k1Elle ? 1 : d.dolu, akis = ui.k1Elle ? 1 : d.akis;
        hat.userData.ayarla({ t, akis, dolu, soguk: d.soguk, strok: d.soguk, aci, chill: d.chill });
        const treal = Math.max(0, d.u - 1.5) * HAT.zamanOlcek.v, T = chillSicaklik(treal), hs = hatSayilari({ L: hatBoyu });
        const mDot = HAT.mDot.v * akis, vv = hs.v * akis;
        son = { aciDer: aci * 180 / Math.PI, mDot, v: vv, T, strokMm: d.soguk * 1000 * h.strok };
        const dL = isilBuzulme(hatBoyu, HAT.T0.v, T);
        return {
          ad: `LOX besleme hattı: ${ADLAR[secim].toLowerCase()}`, ozet: OZET[secim], k1: aci,
          sayilar: [
            ['Debi (anlık)', `${ondalik(mDot, 0)} kg/s`], ['LOX hızı v = ṁ/(ρA)', `${ondalik(vv, 1)} m/s (sınır ${ondalik(HAT.vSinir.v, 0)})`],
            ['Reynolds · sürtünme f', akis > 0.01 ? `${ondalik(hs.Re / 1e6, 2)}·10⁶ · ${ondalik(hs.f, 4)}` : '—'], ['Basınç kaybı Δp (türetim)', `${ondalik(hs.dp * akis * akis / 1e3, 1)} kPa`],
            ['Duvar sıcaklığı', `${ondalik(T, 0)} K`], ['Isıl büzülme ΔL (azami / eklem stroku)', `${ondalik(dL * 1000, 1)} mm (${ondalik(isilBuzulme(hatBoyu) * 1000, 1)} / ${ondalik(h.strok * 1000, 0)})`],
            ['Chilldown τ (gerçek zaman)', `${ondalik(chillTau(), 0)} s`],
          ],
        };
      },
    };
    return B;
  },
};
