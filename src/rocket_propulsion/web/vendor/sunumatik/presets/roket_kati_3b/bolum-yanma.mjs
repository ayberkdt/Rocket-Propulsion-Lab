/* bolum-yanma.mjs — 2. bölüm: yanma ilerlemesi (burnback), iç balistik ve canlı grafikler.
 * Piobert yasası: yüzey normal doğrultusunda eşit hızla geriler → kesit, başlangıç deliğinin w kadar ofsetidir (model.mjs). Yanan çevre P(w) →
 * Ab = P·L_eff (+ yanan uçlar). r = a·pⁿ; p = (ρp·a·c*·Ab/At)^(1/(1−n)); F = CF·p·At. Zaman t(w) = ∫dw / r.
 * Grafik paneli sahne içidir (grafik.mjs, kameraya bağlı tuval). Gerçek ölçek: dış yarıçap 1,1 m (Castor 30 sınıfı çapa yakın, GÖSTERİM). */
import { kurKatiTane, yanmaCizgileri } from '../roket_3b_ortak/parca/kati.mjs';
import { TANE, TANE_SIRA, SINIF_AD, yanmaEgrisi, bogazAlani, itkiZaman, zamanda, Q, aHesap, KnTasarim } from './model.mjs';
import { cerceve, isiklar, ondalik } from '../roket_parca_3b/ortak.mjs';
import { grafikPaneli } from './grafik.mjs';
import { panelliCekim } from './serbest.mjs';

const R = 0.7, RGER = 1.1, EPS = 12, AD = ['Silindirik delik (BATES)', 'Yıldız', 'Vagon tekerleği', 'Finocyl', 'Uç yanmalı'];
const SURE = 16;

export default {
  id: 'yanma', ad: 'Yanma',
  ustYazi: 'Bölüm 2 · Yanma ilerlemesi ve iç balistik',
  baslik: 'Yüzey geriler, çevre değişir, basınç dengelenir',
  altBaslik: 'Piobert ofseti: her kontur bir önceki yüzeyden w kadar içeride. Grafikler canlı.',
  kur({ THREE, M, S }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 1, 0], r: 1.0, guc: 0.25 });
    const g = kurKatiTane(THREE, M, { tur: 'yildiz', R, detay: 'orta' }); grup.add(g);
    const kap = S.renderer.domElement.parentElement, panel = grafikPaneli(THREE, S, kap);
    panel.mesh.visible = false;
    let secim = 1, n = Q.n.v, uc = null, sonCiz = '', onbellek = new Map(), cizgiler = [], cizgiAnahtar = '', sonF = 0, bilgi = null;
    const dugum = () => g.userData.parcalar.dugum;
    const hesap = () => {
      const tur = TANE_SIRA[secim], ucN = uc ?? TANE[tur].uc, a = `${tur}|${ucN}|${dugum().F.par.n ?? 0}|${n}`;
      if (!onbellek.has(a)) {
        const egri = yanmaEgrisi(tur, dugum().F.par, { nokta: 32, N: 128, uc: ucN }), At = bogazAlani(egri, RGER), it = itkiZaman(egri, { R: RGER, At, eps: EPS, n });
        onbellek.set(a, { egri, At, it, tur, ucN });
        if (onbellek.size > 12) onbellek.delete(onbellek.keys().next().value);
      }
      return onbellek.get(a);
    };
    const wMaxN = (h) => (h.ucN >= 2 ? Math.min(h.egri.web, TANE[h.tur].L / 2) : h.egri.web) * 0.985;   // taneDugumu ile aynı normalizasyon
    const cizgiKur = (h) => {
      const an = `${h.tur}|${h.ucN}|${dugum().F.par.n ?? 0}`; if (an === cizgiAnahtar) return;
      for (const c of cizgiler) { c.parent?.remove(c); c.geometry.dispose(); }
      cizgiler = []; cizgiAnahtar = an;
      const wm = wMaxN(h);
      for (let k = 0; k <= 8; k++) {
        const ln = yanmaCizgileri(THREE, h.egri.F, [wm * k / 8 * 0.985], { kesit: true });
        ln.userData.w = wm * k / 8 * 0.985; ln.renderOrder = 3; dugum().grup.add(ln); cizgiler.push(ln);
      }
    };
    const B = {
      grup, secenekler: AD, secimAdi: 'Tane türü', varsayilan: 1, kesitVar: true, sure: SURE, donukT: 8,
      get k1() { return { ad: 'Yanma ilerlemesi', min: 0, max: 1, adim: 0.01, deger: 0, bicim: v => `${ondalik(v * 100, 0)}%`, duraklatir: true }; },
      k2: { ad: 'Yanma hızı üssü n', min: 0.25, max: 0.55, adim: 0.05, deger: Q.n.v, bicim: v => ondalik(v, 2), duraklatir: false },
      get patlatVar() { return secim === 0; }, patlatAd: 'Uç yüzeyleri kapla (inhibitör)', patlatVarsayilan: false,
      isik: { merkez: [0, 1, 0], r: 3 },
      kaynak: 'Ofset: Piobert yasası (yüzey normali boyunca eşit hız), uzaklık alanı + hücre çokgen kırpması; P(w) ve A(w) aynı çokgenlerden (model.mjs). Yanma hızı r = a·pⁿ (Saint-Robert); a, r(6,9 MPa) = 10 mm/s olacak şekilde bağlanır: ρp = 1750 kg/m³, n = 0,35, c* = 1500 m/s, γ = 1,2, tasarım p₀ = 6 MPa, ε = 12 hepsi VARSAYIMDIR (tipik APCP aralıkları; SRB nominal oda basıncı 6,252 MPa kaynaklıdır, Wikipedia SRB). CF izantropik (türetim). Boğaz alanı başlangıç Ab\'sinden p₀ verecek şekilde boyutlanır. Kuyruk (p < 0,5 MPa) kesilir. Dış yarıçap 1,1 m gösterimdir. Erişim 2026-12-05.',
      secimDegisti(i) { secim = i; },
      kesitAyarla(b) { g.userData.kesit(b); cizgiAnahtar = ''; },
      cekim() { return panelliCekim(THREE, cerceve(THREE, g, { yon: [0.6, 1.0, 0.8] }), { yon: [0.6, 1.0, 0.8] }); },   // model etiket sütunu ile grafik paneli arasında
      etiketler() {
        const nk = (fn) => (v) => { fn(v); g.localToWorld(v); return v; };
        const T = () => TANE[TANE_SIRA[secim]], yO = () => T().L * R * 0.5;
        return [
          { ad: 'Yanan yüzey', alt: () => 'normal doğrultusunda eşit hız', nokta: nk((v) => { const h = hesap(), w = (bilgi?.w ?? 0); const F = h.egri.F; let r = 0.3; for (let k = 1; k <= 200; k++) { const rr = k / 200; const x = -rr * 0.7071, z = -rr * 0.7071; const d = (F.d[Math.round((z + 1) / 2 * F.N) * (F.N + 1) + Math.round((x + 1) / 2 * F.N)]); if (d >= w) { r = rr; break; } } v.set(-r * 0.7071 * R, yO(), -r * 0.7071 * R); }), taraf: 'sol' },
          { ad: 'Önceki konturlar', alt: () => 'sekiz eşit ofset adımı', nokta: nk((v) => v.set(-0.15 * R, T().L * R * (bilgi?.yUst ?? 1), -0.15 * R)), taraf: 'sol' },
          { ad: 'Kesit yüzü', nokta: nk((v) => v.set(0.88 * R, yO() * 0.55, 0)), taraf: 'sol' },
          { ad: 'Bağlı dış yüzey', alt: () => 'yanmaz', nokta: nk((v) => v.set(-0.7071 * R, yO() * 1.3, -0.7071 * R)), taraf: 'sol' },
        ];
      },
      guncelle(t, ui) {
        secim = ui.secim; panel.mesh.visible = true;
        const uc2 = ui.patlat && secim === 0 ? 0 : null;
        const nn = ui.k2 != null ? Math.round(ui.k2 * 100) / 100 : n;
        if (uc2 !== uc) { uc = uc2; dugum().kur({ uc: uc2 ?? TANE.bates.uc }); }
        n = nn;
        if (g.userData.tur !== TANE_SIRA[secim]) { g.userData.tur = TANE_SIRA[secim]; dugum().kur({ tur: TANE_SIRA[secim], par: {} }); dugum().kur({ uc: uc ?? TANE[TANE_SIRA[secim]].uc }); }
        const h = hesap(), it = h.it, wm = wMaxN(h), S1 = it.sat, wSon = S1.at(-1).wn;
        /* zaman → web oranı: gerçek yanma süresi tb 'SURE' saniyeye ölçeklenir (iç balistik hızı korunur) */
        let f, tGer;
        if (ui.k1Elle) { f = ui.k1; tGer = tOfW(S1, Math.min(wSon, f * wm)); }
        else { tGer = ((t % SURE) / SURE) * it.tYanma; f = zamanda(it, tGer).wn / wm; }
        const s = zamanda(it, tGer), w = f * wm;
        const e = h.egri, Abn = interp(e, e.Ab, Math.min(w, e.web * 0.9999));
        dugum().ayarla({ f: Math.min(1, f), yanma: f > 0.004 ? 1 : 0, zaman: t });
        if (f !== sonF || cizgiAnahtar === '') { cizgiKur(h); }
        const yUst = h.ucN >= 2 ? (TANE[h.tur].L - w) : TANE[h.tur].L; const yUstN = yUst / TANE[h.tur].L;
        for (const c of cizgiler) { c.visible = c.userData.w <= w + 1e-6 && !dugum().F.ucYanma; c.position.y = yUst + 0.004; }
        sonF = f; bilgi = { w, yUst: yUstN };
        const k = `${h.tur}|${h.ucN}|${n}|${Math.round(f * 250)}`;
        if (k !== sonCiz) {
          sonCiz = k;
          panel.ciz({ baslik: 'Canlı iç balistik', hGraf: 300, grafikler: [
            { ad: 'Yanma alanı / boğaz alanı, Ab/At', x: { ad: 'w, ofset (m)', min: 0, max: Math.max(...S1.map(r => r.w)) }, y: { ad: '', min: 0, max: Math.ceil(Math.max(...S1.map(r => r.Kn)) * 1.12 / 50) * 50 },
              seriler: [{ x: S1.map(r => r.w), y: S1.map(r => r.Kn), renk: '#ff9a52' }], isaret: { x: s.w, y: s.Kn, etiket: `${ondalik(s.Kn, 0)}`, renk: '#ff9a52' }, not: SINIF_AD[h.egri.sinif] },
            { ad: 'İtki F (kN)', x: { ad: 't (s)', min: 0, max: it.tYanma }, y: { ad: '', min: 0, max: Math.ceil(it.FMax * 1.15 / 1e5) * 100 },
              seriler: [{ x: S1.map(r => r.t), y: S1.map(r => r.F / 1e3), renk: '#5ebafc' }], isaret: { x: s.t, y: s.F / 1e3, etiket: `${ondalik(s.F / 1e3, 0)} kN`, renk: '#5ebafc' }, not: `p = ${ondalik(s.p / 1e6, 2)} MPa` },
          ] });
        }
        const fz = `r = a·pⁿ  ·  p = (ρp·a·c*·Ab/At)<sup>1/(1−n)</sup>  ·  p = <b>${ondalik(s.p / 1e6, 2)} MPa</b>`;
        return {
          k1: Math.min(1, f), ad: `Yanma ilerlemesi: ${AD[secim]}`, faz: ui.oynuyor || true ? fz : '',
          ozet: 'Her adımda tane yeniden kurulur: yüzey normali boyunca eşit hızla geriyen poligon (burnback). Yanan çevre P(w) çarpı boy yanma alanını verir; yanma alanı büyükse oda basıncı yükselir, basınç yanma hızını yükseltir, boğazdan çıkan debi dengeyi kurar.',
          sayilar: [['Oda basıncı p', `${ondalik(s.p / 1e6, 2)} MPa`], ['Yanma hızı r', `${ondalik(s.r * 1000, 1)} mm/s`], ['Ab / At (Kn)', ondalik(s.Kn, 0)], ['İtki F', `${ondalik(s.F / 1e3, 0)} kN`],
            ['Anlık Ab (normalize)', `${ondalik(Abn, 2)} Ro²`], ['Ofset w', `${ondalik(w * RGER, 3)} m`], ['Yanma süresi (kesikli)', `${ondalik(it.tYanma, 1)} s`], ['Toplam itki impulsu', `${ondalik(it.itkiImpuls / 1e6, 1)} MN·s`],
            ['a (r = a·pⁿ)', `${(aHesap(n)).toExponential(2).replace('.', ',')} SI`], ['Tasarım Kn (varsayım)', ondalik(KnTasarim(), 0)]],
        };
      },
    };
    const tOfW = (S1, wn) => { let lo = 0, hi = S1.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (S1[m].wn <= wn) lo = m; else hi = m; } const a = S1[lo], b = S1[hi], f = (wn - a.wn) / ((b.wn - a.wn) || 1); return a.t + (b.t - a.t) * Math.min(1, Math.max(0, f)); };
    const interp = (e, dz, w) => { const W = e.w, nn = W.length - 1, ff = w / W[nn] * nn, i = Math.min(nn - 1, Math.floor(ff)); return dz[i] + (dz[i + 1] - dz[i]) * (ff - i); };
    return B;
  },
};
