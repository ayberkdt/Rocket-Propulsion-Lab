/* bolum-taneler.mjs — 1. bölüm: tane kesit geometrileri (BATES, yıldız, vagon tekerleği, finocyl, uç yanmalı), gerçek 3B ve çeyrek kesitli.
 * Beş tane yan yana durur ve AYNI yanma ilerlemesinde yanar (w / web değil, hepsi için web oranı f); seçilen tane ön plana alınır.
 * Eğri sınıfı (ilerleyici / nötr / gerileyici) model.mjs yanmaEgrisi'nden ölçülür, metin olarak yazılmaz. Sayılar Ro = 1 biriminde. */
import { kurKatiTane } from '../roket_3b_ortak/parca/kati.mjs';
import { TANE, TANE_SIRA, SINIF_AD, yanmaEgrisi, araDeger, duvarYaricapi } from './model.mjs';
import { cerceve, isiklar, ondalik } from '../roket_parca_3b/ortak.mjs';

const R = 0.5, ARALIK = 1.7;
const OZET = {
  bates: 'Silindirik delikli segment (BATES): delik yarıçapı yüzey normali boyunca büyür, serbest uç yüzler kısalır. İkisi birbirini dengeler: yanma alanı kabaca sabit kalır (nötr). Uçlar kaplanırsa yalnız delik yanar ve yanma alanı artar (ilerleyici).',
  yildiz: 'Yıldız kesitli delik: kollar büyük bir başlangıç çevresi verir. Ofsette kol uçları yarıçapı w olan yaylara yuvarlanır, vadiler keskin kalır; çevre önce artar, sonra kollar duvara yaklaşınca düşer. Biten duvardan kalan ince dilimler (sliver) en sonda yanar.',
  vagon: 'Vagon tekerleği: küçük merkez delik ve radyal yarıklar. Başlangıç çevresi çok büyüktür, yarıklar tane duvarına varınca yanma alanı hızla çöker (gerileyici). Yüksek ilk itki isteyen kısa yanmalı motorlarda kullanılır.',
  finocyl: 'Finocyl (fin-on-cylinder): silindirik delik ve uzunlamasına ince finler. Finler ek yüzey verir, merkez delik büyüdükçe çevre artar; bu parametrelerde yanma alanı önce artar (ilerleyici). Fin sayısı ve boyu eğriyi nötre ya da gerileyiciye çevirir.',
  uc: 'Uç yanmalı tane: yalnız bir uç yüzü yanar ve eksen boyunca geriler; yanma alanı πR² ile sabittir (nötr). Yanma süresi uzundur, itki düşüktür; gövde yalnız bitmiş kısımda ısınır.',
};
const AD = { bates: 'Silindirik delik (BATES)', yildiz: 'Yıldız', vagon: 'Vagon tekerleği', finocyl: 'Finocyl', uc: 'Uç yanmalı' };

export default {
  id: 'taneler', ad: 'Taneler',
  ustYazi: 'Bölüm 1 · Tane geometrileri',
  baslik: 'Tane kesiti, itki eğrisini belirler',
  altBaslik: 'Beş tane aynı yanma ilerlemesinde: yanan yüzey turuncu, kesit çeyreği açık.',
  kur({ THREE, M, S }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 0.8, 0], r: 1.2, guc: 0.25 });
    const sira = new THREE.Group(); grup.add(sira);
    const taneler = TANE_SIRA.map((tur, i) => {
      const g = kurKatiTane(THREE, M, { tur, R, detay: 'orta' });
      sira.add(g); return g;
    });
    /* seçili tane öne ve büyük, ötekiler arkada sıra halinde ve sönük; adları DOM etiketi (çizgisiz) */
    const kap = S.renderer.domElement.parentElement, adEt = TANE_SIRA.map((t) => { const e = document.createElement('div'); e.textContent = AD[t]; e.className = 'k3-tane-ad'; kap.append(e); return e; });
    const yerlestir = (i) => {
      let k = 0;
      taneler.forEach((g, j) => {
        const on = j === i, mz = g.userData.parcalar.dugum.mz;
        g.position.set(on ? 0 : (k++ - 1.5) * 1.75, 0, on ? 0.9 : -2.1); g.scale.setScalar(on ? 1.3 : 0.9); g.updateMatrixWorld(true);
        mz.userData.u.uSonuk.value = on ? 1 : 0.38;
      });
    };
    const adKonum = new THREE.Vector3(), adGuncelle = (i) => {
      const W = kap.clientWidth, H = kap.clientHeight;
      taneler.forEach((g, j) => {
        const T = TANE[TANE_SIRA[j]], ust = j !== i, e = adEt[j];
        e.setAttribute('data-label', ''); e.setAttribute('data-label-priority', j === i ? '1' : '2');   // Labels control: the selected grain's name is key
        g.localToWorld(adKonum.set(0, ust ? T.L * R + 0.3 : -0.34, 0)); adKonum.project(S.kamera);
        const x = (adKonum.x * 0.5 + 0.5) * W, y = (-adKonum.y * 0.5 + 0.5) * H;
        e.style.cssText = `position:absolute;left:0;top:0;pointer-events:none;white-space:nowrap;font:${j === i ? 700 : 500} 12px "Space Grotesk Deck",system-ui,sans-serif;color:${j === i ? '#fff' : '#8b93a0'};text-shadow:0 0 4px #05070a,0 0 4px #05070a;transform:translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,${ust ? '-100%' : '40%'});${adKonum.z < 1 ? '' : ';visibility:hidden'}`;
      });
    };
    yerlestir(1);
    const izle = () => { for (const e of adEt) e.hidden = !grup.visible; requestAnimationFrame(izle); }; izle();
    const egriOn = new Map();
    const egriAl = (tur, uc, n) => {
      const a = `${tur}|${uc}|${n}`;
      if (!egriOn.has(a)) egriOn.set(a, yanmaEgrisi(tur, tur === 'yildiz' ? { n } : {}, { nokta: 32, N: 128, uc }));
      return egriOn.get(a);
    };
    let secim = 0, son = { f: 0, uc: 2, n: 5 }, ucVar = [null, null, null, null, null];
    const sure = 14;
    const wSecili = () => {
      const tur = TANE_SIRA[secim], uc = ucVar[secim] ?? TANE[tur].uc, e = egriAl(tur, uc, son.n);
      return { e, w: (uc >= 2 ? Math.min(e.web, TANE[tur].L / 2) : e.web) * 0.985 * Math.min(1, son.f) };
    };
    const nokta = (fn) => (v) => { fn(v); taneler[secim].localToWorld(v); return v; };
    const yOrta = () => { const T = TANE[TANE_SIRA[secim]]; return T.L * R * 0.55; };
    const B = {
      grup, secenekler: TANE_SIRA.map(t => AD[t]), secimAdi: 'Tane türü', varsayilan: 1, kesitVar: true, sure, donukT: 7,
      get k1() { return { ad: 'Yanma ilerlemesi', min: 0, max: 1, adim: 0.01, deger: 0, bicim: v => `${ondalik(v * 100, 0)}%`, duraklatir: true }; },
      get k2() { return secim === 1 ? { ad: 'Yıldız kol sayısı', min: 5, max: 8, adim: 1, deger: son.n, bicim: v => `${v} kol`, duraklatir: false } : null; },
      get patlatVar() { return secim === 0; }, patlatAd: 'Uç yüzeyleri kapla (inhibitör)', patlatVarsayilan: false,
      isik: { merkez: [0, 0.8, 0], r: 4.5 },
      kaynak: 'Tane kesiti: analitik işaretli uzaklık alanı; yüzey kendi normali boyunca eşit hızla geriler (Piobert yasası), kesit hücre başına çokgen kırpmayla kurulur (model.mjs, ızgara 128). Tane ölçüleri (kol sayısı, uç ve vadi yarıçapı, yarık genişliği, tane boyu) GÖSTERİMDİR. Eğri sınıfı ölçülür: Ab(0,5 web) / Ab(0) > 1,15 ilerleyici, < 0,85 gerileyici. Genel bilgi (Sutton & Biblarz, NASA SP-8076) bu oturumda birincil kaynaktan okunmadı. Erişim 2026-12-05.',
      secimDegisti(i) { secim = i; yerlestir(i); },
      kesitAyarla(b) { for (const t of taneler) t.userData.kesit(b); },
      cekim(i) { secim = i; yerlestir(i); const c = cerceve(THREE, sira, { yon: [0.3, 0.62, 1], pay: 0.68, sagPay: 0.1, kaydir: [0, 0.105, 0] }); c.kutu = new THREE.Box3().setFromObject(taneler[i]); return c; },
      etiketler(i) {
        secim = i;
        const T = TANE[TANE_SIRA[i]];
        const wDuvar = (v, a, y) => { const { e, w } = wSecili(); const F = e.F, r = duvarYaricapi(F, w, a) ?? 0.3; v.set(r * Math.cos(a) * R, y, r * Math.sin(a) * R); };
        const L = [
          { ad: T.ucYanma ? 'Yanan uç yüzü' : 'Yanan delik yüzeyi', alt: () => T.ucYanma ? 'eksen boyunca geriler' : 'normal doğrultusunda eşit hız', nokta: nokta((v) => { if (T.ucYanma) { const { w } = wSecili(); v.set(-0.35 * R, w * R, -0.35 * R); } else wDuvar(v, Math.PI * 1.25, yOrta()); }), taraf: 'sol' },
          { ad: 'Kesit yüzü', alt: () => 'çeyrek kalkık', nokta: nokta((v) => v.set(0.86 * R, yOrta() * 0.7, 0)), taraf: 'sag' },
          { ad: 'Bağlı dış yüzey', alt: () => 'yalıtıma yapışık, yanmaz', nokta: nokta((v) => v.set(-0.707 * R, yOrta() * 0.72, -0.707 * R)), taraf: 'sol' },
          { ad: 'EPDM yalıtım + gövde', alt: () => 'kompozit sarım', nokta: nokta((v) => v.set(-0.74 * R * 1.0, yOrta() * 0.4, -0.74 * R)), taraf: 'sol' },
        ];
        return L;
      },
      guncelle(t, ui) {
        if (ui.secim !== secim) { secim = ui.secim; yerlestir(secim); }
        adGuncelle(secim);
        const n = ui.k2 != null && secim === 1 ? Math.round(ui.k2) : son.n;
        const f = ui.k1Elle ? ui.k1 : ((t % sure) / sure) * 0.96;
        const uc0 = ui.patlat && secim === 0 ? 0 : null;
        if (uc0 !== ucVar[0]) { ucVar[0] = uc0; taneler[0].userData.parcalar.dugum.kur({ uc: uc0 ?? TANE.bates.uc }); }
        if (n !== son.n) { son.n = n; taneler[1].userData.parcalar.dugum.kur({ par: { n } }); }
        taneler.forEach((g, i) => {
          g.userData.ayarla({ f: Math.min(1, f), yanma: f > 0.004 ? 1 : 0, zaman: t });
        });
        son.f = f;
        const tur = TANE_SIRA[secim], uc = ucVar[secim] ?? TANE[tur].uc, e = egriAl(tur, uc, son.n);
        const wMax = (uc >= 2 ? Math.min(e.web, TANE[tur].L / 2) : e.web), w = wMax * 0.985 * Math.min(1, f);
        const Ab = araDeger(e, e.Ab, w), P = araDeger(e, e.P, w), A0 = e.Ab[0];
        return {
          k1: f, ad: AD[tur], ozet: OZET[tur],
          sayilar: [['Eğri sınıfı (ölçülen)', SINIF_AD[e.sinif]], ['Başlangıç Ab', `${ondalik(A0, 2)} Ro²`], ['Ab (0,5 web) / Ab (0)', ondalik(e.oran, 2)],
            ['Tane payı (web)', `${ondalik(e.web, 2)} Ro`], ['Yanan çevre P(w)', tur === 'uc' ? '—' : `${ondalik(P, 2)} Ro`], ['Anlık Ab', `${ondalik(Ab, 2)} Ro²`],
            ['Yanan uç yüzü sayısı', String(uc)], ['Ofset w', `${ondalik(w, 3)} Ro`]],
        };
      },
    };
    return B;
  },
};
