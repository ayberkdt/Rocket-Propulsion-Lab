/* bolum-motor.mjs — 3. bölüm: tam katı motor kesiti. Kompozit (karbon / aramid sınıfı sarım) ya da çelik gövde, EPDM yalıtım, astar, yıldız tane,
 * ön kubbe + güvenli-ateşle cihazı (S&A) + pyrogen ya da piroteknik ateşleyici, arka kubbe, esnek yataklı (flex seal) gimbal'lı lüle
 * (karbon-karbon boğaz, karbon-fenolik ablatif çıkış konisi) ve iki hidrolik TVC eyleyicisi. Çap Castor 30 sınıfı (92 in, kaynaklı);
 * boy, katman kalınlıkları ve iç yapı GÖSTERİM. Çalışırken tane yüzeyi turuncu, lülede plüm (plum.mjs) görünür. */
import { kurKatiMotor } from '../roket_3b_ortak/parca/kati.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { itkiZaman, zamanda, Q } from './model.mjs';
import { cerceve, isiklar, ondalik } from '../roket_parca_3b/ortak.mjs';
import { sigdirSerbest } from './serbest.mjs';

const SECENEK = [
  { ad: 'Kompozit · pyrogen', govde: 'kompozit', atesleyici: 'pyrogen' }, { ad: 'Kompozit · piroteknik', govde: 'kompozit', atesleyici: 'piroteknik' },
  { ad: 'Çelik · pyrogen', govde: 'celik', atesleyici: 'pyrogen' }, { ad: 'Çelik · piroteknik', govde: 'celik', atesleyici: 'piroteknik' },
];
const SURE = 12, TVC_MAX = 5;
const OZET = {
  kompozit: 'Kompozit gövde: karbon elyaf helis ve çember sarımlı, epoksi emdirilmiş kabuk; çeliğe göre hafiftir. İçte EPDM kauçuk yalıtım gövdeyi sıcak gazdan korur, ince astar (liner) tane ile yalıtımı bağlar. Sargı deseni gövde yüzeyinde okunur.',
  celik: 'Çelik gövde: yüksek dayanımlı alaşım çelik kubbeler ve silindir çevresel kaynakla birleşir; ağırdır ama üretimi ve onarımı olgundur. İçte EPDM yalıtım ve astar aynıdır.',
};
const ATES = {
  pyrogen: 'Pyrogen ateşleyici: ön kubbeye cıvatalı, kendi küçük tanesi ve lüle plakası olan mini roket motorudur; jeti tane yüzeyine uzaktan ve güçlü verir.',
  piroteknik: 'Piroteknik ateşleyici: delikli sepet içinde bor-potasyum nitrat peletleri; sıcak kıvılcım ve parçacık bulutu verir, büyük taneler için pyrogen kadar menzilli değildir.',
};

export default {
  id: 'motor', ad: 'Motor',
  ustYazi: 'Bölüm 3 · Tam motor kesiti',
  baslik: 'Gövde, yalıtım, tane, ateşleyici ve gimbal lüle',
  altBaslik: 'Çeyrek kesit: her katman kendi rengiyle; lüle esnek yatakta iki eksende döner.',
  kur({ THREE, M }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 1.6, 0], r: 3, guc: 0.45 });
    const motorlar = new Map(); let secim = 0, kesit = true, yenidenKes = true, son = { p: 0, F: 0, f: 0, pitch: 0, yaw: 0, ux: 0, uz: 0 };
    const plumlar = new Map();
    const mAl = (i) => {
      if (!motorlar.has(i)) {
        const m = kurKatiMotor(THREE, M, { ...SECENEK[i], tane: 'yildiz', detay: 'orta' });
        m.visible = false; grup.add(m); motorlar.set(i, m);
        const u = m.userData, pl = plumKur(THREE, { re: u.re, uzunluk: u.re * 12, yakit: 'kati', parlak: 0.14, adim: 40 });
        pl.mesh.position.y = u.parcalar.cikisY; pl.mesh.visible = false; u.parcalar.lule.add(pl.mesh); plumlar.set(i, pl);
        const it = itkiZaman(u.egri, { R: u.Rg, At: u.At, eps: u.eps }); u.it = it;
        m.userData.kesit(kesit);
      }
      return motorlar.get(i);
    };
    const secili = () => motorlar.get(secim) ?? mAl(secim);
    const B = {
      grup, secenekler: SECENEK.map(s => s.ad), secimAdi: 'Gövde · ateşleyici', varsayilan: 0, kesitVar: true, sure: SURE, donukT: 3,
      k1: { ad: 'TVC genliği', min: 0, max: TVC_MAX, adim: 0.5, deger: 4, bicim: v => `±${ondalik(v, 1)}°`, duraklatir: false },
      k2: { ad: 'Yanma ilerlemesi', min: 0, max: 0.9, adim: 0.01, deger: 0.3, bicim: v => `${ondalik(v * 100, 0)}%`, duraklatir: false },
      patlatVar: true, patlatAd: 'Motoru çalıştır', patlatVarsayilan: false,
      isik: { merkez: [0, 1.6, 0], r: 6 },
      kaynak: 'Çap: Castor 30 sınıfı, 92 in = 2,34 m (Wikipedia Castor, erişim 2026-12-05); boy, gövde kalınlığı (kompozit 26 mm / çelik 16 mm), yalıtım 30 mm, astar (okunur olsun diye 8 mm, gerçek birkaç mm), kubbe oranları, ateşleyici, S&A, esnek yatak katmanı sayısı ve boyutları ile TVC yerleşimi GÖSTERİMDİR. Lüle konturu: Rao yaklaşık eniyileme çanı (fizik.mjs, ε = 12 varsayım), yakınsak kısım 30° koni. Boğaz alanı model.mjs iç balistiğinden (p₀ = 6 MPa varsayım). Esnek yatak: yP merkezli küresel katmanlar, dönme yatak merkezinde. Plüm yalnız görüntüdür (plum.mjs). TVC açı sınırı ±5° VARSAYIMDIR.',
      secimDegisti(i) { secim = i; yenidenKes = true; },
      kesitAyarla(b) { kesit = b; for (const m of motorlar.values()) m.userData.kesit(b); },
      cekim() { const m = secili(); for (const [i, o] of motorlar) o.visible = i === secim; const c = cerceve(THREE, m, { yon: [1, 0.35, 1], pay: 1.28, sagPay: 0.12, fov: 32 }), k = c.kutu, P = [];
        for (const x of [k.min.x, k.max.x]) for (const y of [k.min.y, k.max.y]) for (const z of [k.min.z, k.max.z]) P.push(new THREE.Vector3(x, y, z));
        const g = sigdirSerbest(THREE, { P, yon: [1, 0.35, 1], merkez: c.merkez, sol: 250, sag: 250 });
        return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), kutu: c.kutu }; },
      etiketler() {
        const m = secili(), u = m.userData, e = u, nk = (fn) => (v) => { fn(v); m.localToWorld(v); return v; };
        const Lc = e.Lg + 0.1, rc = e.Rc, tC = e.tc, tI = e.tI;
        return [
          { ad: SECENEK[secim].govde === 'celik' ? 'Çelik gövde' : 'Kompozit gövde', alt: () => 'karbon / epoksi sarım', nokta: nk((v) => v.set(rc - tC / 2, Lc * 0.62, 0)), taraf: 'sag' },
          { ad: 'EPDM yalıtım + astar', nokta: nk((v) => v.set(rc - tC - tI * 0.6, Lc * 0.52, 0)), taraf: 'sag' },
          { ad: 'Yıldız tane', alt: () => `%${ondalik(son.f * 100, 0)} yanmış`, nokta: nk((v) => v.set(e.Rg * 0.9, Lc * 0.38, 0)), taraf: 'sag' },
          { ad: 'S&A + ateşleyici', alt: () => SECENEK[secim].atesleyici === 'piroteknik' ? 'BKNO3 sepeti' : 'pyrogen motor', nokta: nk((v) => v.set(0, e.yF - 0.2, 0)), taraf: 'sol' },
          { ad: 'Esnek yatak', alt: () => 'elastomer + çelik katmanlar', nokta: nk((v) => v.set(0.34, e.yA + 0.22, 0)), taraf: 'sag' },
          { ad: 'Boğaz: karbon-karbon', alt: () => `ε = ${e.eps}`, nokta: nk((v) => { const l = u.parcalar.lule; v.set(e.rt + 0.04, e.yT - e.yP, 0); l.localToWorld(v); m.worldToLocal(v); }), taraf: 'sag' },
          { ad: 'TVC eyleyicisi', alt: () => `uzama ${ondalik(son.ux * 1000, 0)} mm`, nokta: (v) => { u.parcalar.eyl[1].localToWorld(v.set(0, 0.55, 0)); return v; }, taraf: 'sol' },
        ];
      },
      guncelle(t, ui) {
        const i = ui.secim; if (i !== secim) secim = i;
        const m = secili(), u = m.userData;
        for (const [j, o] of motorlar) o.visible = j === i;
        const A = (ui.k1 ?? 4) * Math.PI / 180, ph = (t / SURE) * Math.PI * 2;
        const calis = !!ui.patlat, f = ui.k2 ?? 0.3;   // yanma ilerlemesi sürgüsü motor dururken de tane geometrisini gösterir (eskiden 0: sürgü %30, etiket "%0 yandı")
        const wmax = u.egri.web * 0.985, it = u.it, wn = f * wmax;
        let tt = 0; { const S1 = it.sat; let lo = 0, hi = S1.length - 1; const w0 = Math.min(S1.at(-1).wn, wn); while (hi - lo > 1) { const mm = (lo + hi) >> 1; if (S1[mm].wn <= w0) lo = mm; else hi = mm; } tt = S1[lo].t + (S1[hi].t - S1[lo].t) * ((w0 - S1[lo].wn) / ((S1[hi].wn - S1[lo].wn) || 1)); }
        const s = calis ? zamanda(it, tt) : { p: 0, F: 0 };
        const r = m.userData.ayarla({ f, yanma: calis ? 1 : 0, zaman: t, pitch: A * Math.sin(ph), yaw: 0.6 * A * Math.sin(2 * ph + 0.8), ig: 0 });
        son = { ...r, p: s.p, F: s.F, f };
        const pl = plumlar.get(i);
        pl.mesh.visible = calis && s.p > 1e6;
        if (pl.mesh.visible) pl.guncelle(plumDurumu({ g: Q.gama.v, eps: u.eps, pc: s.p, pa: Q.pa.v, re: u.re }), { zaman: t, gaz: Math.min(1, s.p / Q.p0.v) });
        return {
          ad: `${SECENEK[i].ad.replace(' · ', ' gövde, ')} ateşleyici`, ozet: `${OZET[SECENEK[i].govde]} ${ATES[SECENEK[i].atesleyici]}`,
          sayilar: [['Gövde dış çapı', `${ondalik(2 * u.Rc, 2)} m`], ['Tane dış çapı', `${ondalik(2 * u.Rg, 2)} m`], ['Boğaz çapı (türetim)', `${ondalik(2 * u.rt, 3)} m`], ['Çıkış çapı (ε = 12)', `${ondalik(2 * u.re, 2)} m`],
            ['Oda basıncı p', calis ? `${ondalik(s.p / 1e6, 2)} MPa` : '— (çalışmıyor)'], ['İtki F', calis ? `${ondalik(s.F / 1e3, 0)} kN` : '—'],
            ['Lüle yunuslama', `${ondalik(r.pitch * 180 / Math.PI, 2)}°`], ['Lüle sapma', `${ondalik(r.yaw * 180 / Math.PI, 2)}°`], ['TVC uzamaları', `${ondalik(r.ux * 1000, 0)} · ${ondalik(r.uz * 1000, 0)} mm`]],
        };
      },
    };
    return B;
  },
};
