/* bolum-ateslik.mjs — 5. bölüm: ateşleme ve basınçlanma geçişi. Ateşleyici jeti ön kubbeden tane deliğine girer; alev tane yüzeyine ön uçtan arkaya yayılır
 * (yayılma hızı VARSAYIM), oda dolar, lüle kapağı p ≥ 0,8 MPa'da atar, plüm oluşur ve basınç denge değerine yaklaşır (model.mjs atesleme: toplu parametreli).
 * Süre gösterimde ≈ 7,5× yavaşlatılmıştır (9 s ≈ 1,2 s gerçek zaman). Bütün ateşleyici ve yayılma sayıları varsayımdır. */
import { kurKatiMotor } from '../roket_3b_ortak/parca/kati.mjs';
import { cylGeoY } from '../roket_3b_ortak/parca/temel.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { atesleme, ATES, Q, duvarYaricapi } from './model.mjs';
import { cerceve, isiklar, ondalik } from '../roket_parca_3b/ortak.mjs';
import { grafikPaneli } from './grafik.mjs';
import { panelliCekim } from './serbest.mjs';

const SURE = 9, T_GER = 1.2, SECENEK = ['Pyrogen ateşleyici', 'Piroteknik ateşleyici'], AT = ['pyrogen', 'piroteknik'];

export default {
  id: 'ateslik', ad: 'Ateşleme',
  ustYazi: 'Bölüm 5 · Ateşleme ve basınçlanma',
  baslik: 'Alev yayılır, oda dolar, lüle açılır',
  altBaslik: 'Zaman ≈ 7,5× yavaş: ateşleyici jeti tane yüzeyini ön uçtan arkaya tutuşturur.',
  kur({ THREE, M, S }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 1.6, 0], r: 3, guc: 0.45 });
    const motorlar = new Map(), plumlar = new Map(), kapaklar = new Map(), kap = S.renderer.domElement.parentElement;
    const panel = grafikPaneli(THREE, S, kap); panel.mesh.visible = false;
    let secim = 0, kesit = true, model = null, anahtar = '', sonCiz = '', son = { t: 0, p: 0, s: 0 };
    const mAl = (i) => {
      if (!motorlar.has(i)) {
        const m = kurKatiMotor(THREE, M, { govde: 'kompozit', atesleyici: AT[i], tane: 'yildiz', detay: 'orta' });
        m.visible = false; grup.add(m); motorlar.set(i, m); m.userData.kesit(kesit);
        const u = m.userData, pl = plumKur(THREE, { re: u.re, uzunluk: u.re * 12, yakit: 'kati', parlak: 0.14, adim: 40 });
        pl.mesh.position.y = u.parcalar.cikisY; pl.mesh.visible = false; u.parcalar.lule.add(pl.mesh); plumlar.set(i, pl);
        const kapak = new THREE.Mesh(cylGeoY(u.re * 1.02, u.re * 1.02, 0.03, 48), new THREE.MeshStandardMaterial({ color: 0xcfcdc6, roughness: 0.7, metalness: 0.1 }));
        kapak.position.y = u.parcalar.cikisY + 0.015; kapak.name = 'lüle kapağı'; u.parcalar.lule.add(kapak); kapaklar.set(i, kapak);
      }
      return motorlar.get(i);
    };
    const hesap = (u, vYay, mAt) => {
      const a = `${secim}|${vYay}|${mAt}`; if (a === anahtar) return model;
      const portHacmi = (Math.PI - u.egri.A[0]) * u.Rg ** 2 * u.Lg, Vboş = portHacmi + 1.78 + 1.64;
      model = atesleme(u.egri, { R: u.Rg, At: u.At, Lg: u.Lg, Vboş, eps: u.eps, vYay, mAt, tSon: T_GER }); anahtar = a; return model;
    };
    const ornek = (mdl, t) => { const k = mdl.kay; let i = Math.min(k.length - 2, Math.max(0, Math.floor(t / (25 * 2e-4)))); const a = k[i], b = k[i + 1], f = Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))); return { t, p: a.p + (b.p - a.p) * f, s: a.s + (b.s - a.s) * f }; };
    const B = {
      grup, secenekler: SECENEK, secimAdi: 'Ateşleyici', varsayilan: 0, kesitVar: true, sure: SURE, donukT: 4.5,
      k1: { ad: 'Alev yayılma hızı', min: 20, max: 200, adim: 5, deger: ATES.vYay.v, bicim: v => `${ondalik(v, 0)} m/s`, duraklatir: false },
      k2: { ad: 'Ateşleyici debisi', min: 2, max: 14, adim: 0.5, deger: ATES.mAt.v, bicim: v => `${ondalik(v, 1)} kg/s`, duraklatir: false },
      patlatVar: false,
      isik: { merkez: [0, 1.6, 0], r: 6 },
      kaynak: 'Model: toplu parametreli oda dolumu dp/dt = (RT/V)(ṁ_ateşleyici + ṁ_yanma − ṁ_lüle) − (p/V)·dV/dt, ṁ_yanma = ρp·Ab·s·r(p), tutuşan oran s = vyayılma·t / L tane; RT = (c*·Γ)² (türetim). VARSAYIM: alev yayılma hızı 80 m/s, ateşleyici 6 kg/s ve 0,12 s, lüle kapağı açılma basıncı 0,8 MPa, ilk basınç 0,1 MPa, boş hacim = delik + iki kubbe. Gerçek ateşleme geçişi tane geometrisine, ateşleyici jetine ve erozif yanmaya bağlıdır; modelde yok. Zaman gösterimde ≈ 7,5× yavaştır. Plüm yalnız görüntü. Erişim 2026-12-05.',
      secimDegisti(i) { secim = i; },
      kesitAyarla(b) { kesit = b; for (const m of motorlar.values()) m.userData.kesit(b); },
      cekim() { const m = mAl(secim); for (const [i, o] of motorlar) o.visible = i === secim; return panelliCekim(THREE, cerceve(THREE, m, { yon: [1, 0.35, 1] }), { yon: [1, 0.35, 1] }); },   // model etiket sütunu ile grafik paneli arasında
      etiketler() {
        const m = mAl(secim), u = m.userData, nk = (fn) => (v) => { fn(v); m.localToWorld(v); return v; };
        return [
          { ad: 'Alev yayılma önü', alt: () => `tutuşan yüzey %${ondalik(son.s * 100, 0)}`, nokta: nk((v) => { const r = duvarYaricapi(u.egri.F, 0, Math.PI * 1.25) ?? 0.3, y = 0.05 + u.Rg * 3 * (1 - son.s); v.set(r * u.Rg * Math.cos(Math.PI * 1.25), y, r * u.Rg * Math.sin(Math.PI * 1.25)); }), taraf: 'sol' },
          { ad: 'Ateşleyici jeti', alt: () => 'ön kubbeden delik ekseni boyunca', nokta: nk((v) => v.set(0, u.yAt1 - 0.5, 0)), taraf: 'sol' },
          { ad: son.p > 0.8e6 ? 'Plüm' : 'Lüle kapağı', alt: () => `p = ${ondalik(son.p / 1e6, 2)} MPa`, nokta: nk((v) => v.set(0, u.yCik - 0.1, 0)), taraf: 'sol' },
          { ad: 'Boş hacim', alt: () => 'delik + kubbeler', nokta: nk((v) => v.set(0, u.yA + 0.3, 0)), taraf: 'sol' },
        ];
      },
      guncelle(t, ui) {
        panel.mesh.visible = true; secim = ui.secim;
        const m = mAl(secim), u = m.userData; for (const [i, o] of motorlar) o.visible = i === secim;
        const vY = ui.k1 ?? ATES.vYay.v, mA = ui.k2 ?? ATES.mAt.v, mdl = hesap(u, vY, mA);
        const tg = Math.min(T_GER, (t % SURE) / SURE * T_GER), o = ornek(mdl, tg), pD = mdl.pDenge;
        const acik = mdl.tAc != null && tg >= mdl.tAc, ig = tg < ATES.tAt.v ? 1 : Math.max(0, 1 - (tg - ATES.tAt.v) / 0.1);
        const L = 3;   // tane boyu, Ro biriminde (yıldız)
        const yan = Math.min(1, 0.45 + 0.55 * o.p / pD);
        m.userData.ayarla({ f: 0, yanma: o.s > 0.002 ? yan : 0, zaman: t, onY: o.s > 0.002 ? L * (1 - o.s) : null, ig, pitch: 0, yaw: 0 });
        kapaklar.get(secim).visible = !acik;
        const pl = plumlar.get(secim); pl.mesh.visible = acik;
        if (acik) pl.guncelle(plumDurumu({ g: Q.gama.v, eps: u.eps, pc: Math.max(o.p, 1e5), pa: Q.pa.v, re: u.re }), { zaman: t, gaz: Math.min(1, o.p / pD) });
        son = o;
        const kz = `${secim}|${vY}|${mA}|${Math.round(tg * 200)}`;
        if (kz !== sonCiz) {
          sonCiz = kz; const kt = mdl.kay.map(r => r.t);
          panel.ciz({ baslik: 'Ateşleme geçişi (gerçek zaman)', hGraf: 300, grafikler: [
            { ad: 'Oda basıncı p (MPa)', x: { ad: 't (s)', min: 0, max: T_GER }, y: { ad: '', min: 0, max: Math.ceil(pD / 1e6 * 1.2) }, seriler: [{ x: kt, y: mdl.kay.map(r => r.p / 1e6), renk: '#ff9a52' }],
              dikey: mdl.tAc != null ? { x: mdl.tAc } : null, isaret: { x: o.t, y: o.p / 1e6, etiket: `${ondalik(o.p / 1e6, 2)}`, renk: '#ff9a52' }, not: mdl.t90 != null ? `%90 denge: ${ondalik(mdl.t90, 2)} s` : 'denge yok' },
            { ad: 'Tutuşan yüzey oranı s', x: { ad: 't (s)', min: 0, max: T_GER }, y: { ad: '', min: 0, max: 1 }, seriler: [{ x: kt, y: mdl.kay.map(r => r.s), renk: '#5ebafc' }], isaret: { x: o.t, y: o.s, etiket: `${ondalik(o.s * 100, 0)}%`, renk: '#5ebafc' }, not: 'kesikli çizgi: lüle kapağı açılır' },
          ] });
        }
        return {
          k1: vY, k2: mA, ad: 'Ateşleme ve basınçlanma', faz: `t = <b>${ondalik(o.t * 1000, 0)} ms</b>  ·  ${acik ? 'LÜLE AÇIK' : 'LÜLE KAPALI'}`,
          ozet: `Ateşleyici jeti delikten tane yüzeyine püskürür; tutuşan yüzey büyüdükçe oda basıncı yükselir. Basınç lüle kapağını atınca debi boğazdan çıkar ve p denge değerine (${ondalik(pD / 1e6, 2)} MPa) yaklaşır. Alev yayılması yavaşsa basınç geç ve kademeli artar.`,
          sayilar: [['Zaman (gerçek)', `${ondalik(o.t * 1000, 0)} ms`], ['Oda basıncı p', `${ondalik(o.p / 1e6, 2)} MPa`], ['Denge basıncı (türetim)', `${ondalik(pD / 1e6, 2)} MPa`], ['Tutuşan yüzey', `${ondalik(o.s * 100, 0)}%`],
            ['Kapak açılma zamanı', mdl.tAc != null ? `${ondalik(mdl.tAc * 1000, 0)} ms` : '—'], ['%90 denge zamanı', mdl.t90 != null ? `${ondalik(mdl.t90 * 1000, 0)} ms` : '—'], ['Alev yayılma hızı (varsayım)', `${ondalik(vY, 0)} m/s`], ['Ateşleyici debisi (varsayım)', `${ondalik(mA, 1)} kg/s`]],
        };
      },
    };
    return B;
  },
};
