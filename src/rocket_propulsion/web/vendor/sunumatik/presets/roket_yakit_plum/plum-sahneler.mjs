/* plum-sahneler.mjs — Egzoz plümü sayfasının sahneleri: üçü hacimsel WebGL2 (plum-gl.mjs) + 2B kaplama, biri 2B şema.
   Fizik: plum-model.mjs (saf; scripts/validate-roket-yakit.mjs sınar). Renk: plum-renk.mjs (core/light-math).
   Yakıt termokimyası (Tc, γ_s, M, oda ürünleri): ../roket_yakit_atlas/veri/yakit-verisi.json (Rocket Propulsion Lab). */

import { plumDurumu, cizimParam, sinirYaricap, crist, lewisCarlson, machAlan, profilKur } from './plum-model.mjs';
import { PlumGL, izdusum } from './plum-gl.mjs';
import { PLUM_YAKIT, lutKur, kappa, parcacik, spektrum, gorunenRenk } from './plum-renk.mjs';
import { IKILI, araDeger } from '../roket_yakit_atlas/atlas-veri.mjs';
import { R, clamp, lerp, smooth, sayi, binlik, link, tuval, alan, faz, yaz, kutu, grafik, egri, nokta, imlec, cubuk, dugmeGrubu, secimKutusu, rgb, etiketleriDiz, darMi, sahneBoy, ikiBlok, etiket, guzelTikler } from '../roket_yakit_atlas/ry-cizim.mjs';

const PC = 6.894757e6;
let VERI = null, GL = null, YAKIT = null;
async function hazirla(B) {
  if (!VERI) {
    const r = await fetch(new URL('../roket_yakit_atlas/veri/yakit-verisi.json', import.meta.url));
    if (!r.ok) throw new Error(`yakit-verisi.json okunamadı (${r.status})`);
    VERI = await r.json();
    YAKIT = {};
    for (const y of PLUM_YAKIT) {
      if (y.id === 'APCP') { YAKIT[y.id] = { ...y, Tc: 3000, g: 1.2, M: 29, zengin: 0.3, phi: 0.34, kaynak: 'varsayım' }; continue; }
      const s = IKILI.find((k) => k.id === y.id), n = VERI.taramalar[y.id].noktalar;
      let j = 0; n.forEach((p, i) => { if (Math.abs(p.OF - s.refOF) < Math.abs(n[j].OF - s.refOF)) j = i; });
      const ur = Object.fromEntries(n[j].oda_urunleri);
      YAKIT[y.id] = { ...y, Tc: araDeger(n, s.refOF, 'Tc_K'), g: araDeger(n, s.refOF, 'gamma_s'), M: araDeger(n, s.refOF, 'M_g_mol'), zengin: (ur.H2 ?? 0) + (ur.CO ?? 0), urunler: n[j].oda_urunleri, refOF: s.refOF, phi: 0, kaynak: 'RPL' };
    }
  }
  if (!GL) { GL = new PlumGL(B.el.gl); GL.lut(lutKur()); document.documentElement.dataset.plumDerlemeMs = Math.round(GL.derlemeMs); }
}
const RHO0 = 1.225;
const KAYNAK = `Crist, Sherman & Glass 1966 ve Lewis & Carlson 1964 bağıntıları, arXiv:2404.07329'un (parçacıklı az genişlemiş jetler) Denk. 5.2 ve girişinden okundu (${link('https://arxiv.org/abs/2404.07329', 'arXiv:2404.07329')}); Prandtl–Pack hücre uzunluğu doğrusal girdap tabakası kuramından (π/j₀₁ = 1,3064, türetildi); US76 atmosferi core/astro-atmosphere.mjs; renk core/light-math.mjs (Planck + CIE 1931); oda termokimyası Rocket Propulsion Lab (CEA ile kapılı); lüle bağıntıları Sutton & Biblarz, Rocket Propulsion Elements, 3. bölüm.`;

function glParam(y, d, { eps, ab = 1, zaman = 0, poz = 0.02, adim = 96, kam, hedef, fov = 0.72, up = [0, 1, 0] }) {
  const cp = cizimParam(d);
  const Tel = d.oran < 1 && d.sok ? d.Te * d.sok.T ** 2 : d.Te + 0.5 * (d.Tdisk - d.Te);   // aşırı genişleme: gelen + yansıyan eğik şok (iki şok art arda)
  return {
    kam, hedef, up, uFov: fov, profil: profilKur(cp, 46), uRj: cp.Rj, uLs: cp.Ls, uLd: 3.2 * cp.Ls, uXmd: cp.xmd, uRmd: cp.rmd, uDelta0: clamp(cp.delta0, -0.35, 1.25),
    uLen: 46, uTe: d.Te, uTdisk: d.Tdisk, uTel: Tel, uAb: ab * y.zengin * 2.2 * Math.sqrt(d.rho / RHO0), uKappa: kappa(y.lm) * 0.5, uParc: parcacik(y.lm),
    uZaman: zaman, uPoz: poz, uGok: Math.sqrt(d.rho / RHO0), uLut: y.satir, uEps: eps, uAdim: adim, uIsik: 1,
  };
}
const REJIM = { ayrilma: 'akış ayrılması riski (pe/pa < 0,4)', asiri: 'aşırı genişlemiş (pe < pa)', ideal: 'ideale yakın (pe ≈ pa)', az: 'az genişlemiş (pe > pa)' };

export async function sahneYap(id, B) {
  await hazirla(B);
  const s = SAHNELER[id](B);
  s.boyut ??= () => sahneBoy(B, s.darBoy ?? 780);      // telefon: bloklar alt alta, sahne satırı sabit yükseklik
  return s;
}

const SAHNELER = {
  /* ═════════════ 1 · İrtifayla plüm ═════════════ */
  irtifa(B) {
    let yid = 'LOX_RP1', eps = 16;
    const y0 = () => YAKIT[yid];
    const m = () => ({ pc: PC, eps, g: y0().g, Tc: y0().Tc, M: y0().M, phi: y0().phi });
    const d0 = plumDurumu(m(), 0), hIdeal = (() => { let lo = 0, hi = 60000; for (let i = 0; i < 60; i++) { const h = (lo + hi) / 2; if (plumDurumu(m(), h).oran < 1) lo = h; else hi = h; } return (lo + hi) / 2; })();
    return {
      gl: true,
      anaFikir: `Aynı lüle (ε = ${eps}) deniz seviyesinde aşırı genişlemiş (pe/pa = ${sayi(d0.oran, 2)}) ve büzülür; ${sayi(hIdeal / 1000, 1)} km'de pe = pa, yukarıda az genişlemiş plüm şişer ve Mach diski açılır.`,
      ozet: 'LOX/RP-1 motoru (pc = 6,89 MPa) 0 → 70 km tırmanır. Hacimsel plüm: sınır yarıçapı, şok hücreleri ve Mach diski plum-model.mjs\'in hesapladığı sayılarla çizilir; gök rengi ortam yoğunluğuyla kararır.',
      buyukAd: 'Çıkış / ortam basıncı pe/pa',
      olculer: [['h', 'İrtifa', true], ['rejim', 'Rejim'], ['md', 'Mach diski x_MD / De'], ['ls', 'Şok hücresi Ls / De'], ['pa', 'Ortam basıncı pa'], ['mj', 'Tam genişlemiş Mach Mj · Me'], ['tdisk', 'Mach diski arkası T']],
      isaretler: [
        { no: 1, baslik: 'Şok elmasları', metin: 'Basınç uyumsuzluğu dudakta bir şok (pe < pa) ya da genişleme yelpazesi (pe > pa) doğurur; dalga eksenden ve sınırdan yansıyarak hücreler kurar. Hücre boyu Ls = 1,306·Dj·√(Mj² − 1).' },
        { no: 2, baslik: 'Mach diski', metin: 'Yansıma düzenli olamazsa eksende normal şok (Mach diski) oluşur; arkasındaki gaz neredeyse oda sıcaklığına ısınır ve parlar. Az genişlemiş jette yeri x_MD = D*·√(p₀/(2,4·pa)) (Crist ve ark. 1966).' },
        { no: 3, baslik: 'Plüm sınırı', metin: 'pa düştükçe tam genişlemiş çap Dj büyür: vakumda plüm yanlara ν(∞) − ν(Me) kadar açılır. Deniz seviyesinde aşırı genişlemiş plüm önce içe büzülür.' },
      ],
      yontem: 'Her karede: US76 pa(h) → pe/pa; Me = M(ε) (izantropik, donmuş γ_s RPL\'den), Mj = M(p₀/pa); Dj = De·√(A(Mj)/A(Me)); Ls Prandtl–Pack; aşırı genişlemede dudak eğik şoku pa/pe oranından (θ–β–M), Mach diski θ > θmax(M₂) ise; az genişlemede Crist bağıntısı (pe/pa ≥ 2 eşiği sunum seçimi). Hacimsel görüntü: emisyon–soğurma ışın yürütme, j = ρ·LUT(T), sınırda fbm çalkantısı (görsel). Sıcaklık alanı çizim içindir: elmaslarda T_el, disk arkasında normal şok sıcaklığı.',
      kaynak: KAYNAK,
      denetim(kap) {
        secimKutusu(kap, 'Yakıt', PLUM_YAKIT.map((y) => [y.id, y.kisa]), yid, (v) => { yid = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Alan oranı ε', [[10, 'ε = 10'], [16, 'ε = 16 (deniz seviyesi motoru)'], [40, 'ε = 40 (aşırı genişleme)']], eps, (v) => { eps = Number(v); B.yenidenCiz(); });
      },
      darBoy: 680,
      ciz(t) {
        const dar = darMi(B);
        const { c, w, h } = tuval(B), { dpr } = B.boyutlar;
        const olc = B.disa ? 1 : 0.78;                       // 0,6 idi: büyütülünce plüm bulanık ve kaba görünüyordu
        GL.boyutla(Math.round(w * dpr * olc), Math.round(h * dpr * olc)); GL.temizle();
        const u = faz(B, t, 22, 0.62), hh = 70000 * (0.5 - 0.5 * Math.cos(2 * Math.PI * u)) ** 1.6;
        const d = plumDurumu(m(), hh), y = y0();
        const az = (B.azalt || B.disa) && !B.q.has('t') ? 0.35 : 0.35 + 0.25 * Math.sin(t * 0.25);
        /* kamera yakın (uzaklık 42 → 30): motor gövdesi ekranda ≈ 2 kat büyük. Telefonda plüm ekranda aşağı akar (up = −x). */
        const up = dar ? [-1, 0, 0] : [0, 1, 0];
        const hedef = dar ? [15, 0, 0] : [14, 0, 0], kam = dar ? [15, 9 * Math.sin(az), 40] : [14 + 34 * Math.sin(az), 6.5, 34 * Math.cos(az)];
        const fov = dar ? 0.95 : 0.72;
        GL.ciz([0, 0, GL.canvas.width, GL.canvas.height], glParam(y, d, { eps, zaman: B.disa ? 0 : t, poz: 0.05, adim: B.disa ? 170 : 112, kam, hedef, up, fov }));
        /* kaplama: irtifa göstergesi + HUD */
        const gx = dar ? 26 : 34, gy = dar ? 150 : 60, gh = h - (dar ? 230 : 150);
        c.fillStyle = 'rgba(10,12,15,.6)'; c.fillRect(gx - 8, gy - 8, 16, gh + 16);
        for (const km of [0, 10, 20, 30, 40, 50, 60, 70]) { const yy = gy + gh * (1 - km / 70); c.fillStyle = R.silik; c.fillRect(gx + 10, yy, 6, 1); yaz(c, `${km}`, gx + 20, yy + 4, { boy: 12, mono: true, renk: R.soluk }); }
        const yh = gy + gh * (1 - hh / 70000); nokta(c, gx, yh, 6, R.vurgu);
        const yi = gy + gh * (1 - hIdeal / 70000); c.save(); c.setLineDash([3, 3]); c.strokeStyle = R.murekkep; c.globalAlpha = 0.6; c.beginPath(); c.moveTo(gx - 10, yi); c.lineTo(gx + 60, yi); c.stroke(); c.restore();
        yaz(c, 'pe = pa', gx + 44, yi - 6, { boy: 12, mono: true });
        yaz(c, 'irtifa (km)', gx - 8, gy - 16, { boy: 12, mono: true, renk: R.soluk });
        kutu(c, [['h', `${sayi(hh / 1000, 1)} km`], ['pa', `${sayi(d.pa / 1000, d.pa < 1000 ? 3 : 1)} kPa`], ['pe/pa', sayi(d.oran, d.oran > 100 ? 0 : 2)], ['rejim', REJIM[d.rejim].split(' (')[0]], ['Mach diski', d.macDisk?.var ? `x = ${sayi(d.macDisk.x / 2, 1)} De${cizimParam(d).xmd < d.macDisk.x - 1e-6 ? ' (çizim dışı)' : ''}` : 'yok']], w - 24, 20, { sag: true, baslik: `${y.kisa} · ε = ${eps}` });
        const P = (x, r = 0) => izdusum([x, r, 0], kam, hedef, fov, w, h, up);
        const cp = cizimParam(d);
        /* motor adları: gövde artık okunacak kadar büyük (yalnız geniş ekranda; telefonda paneldeki açıklama yeter) */
        if (!dar) {
          /* biri üstte biri altta: iki etiketin kılavuz çizgileri birbirinin kutusundan geçmez */
          const a1 = P(-0.85, -0.74), a2 = P(-2.4, 0.62);
          if (Number.isFinite(a1[0]) && Number.isFinite(a2[0])) {
            c.save(); c.strokeStyle = 'rgba(236,231,220,.7)'; c.lineWidth = 1; c.beginPath(); c.moveTo(a1[0], a1[1] + 30); c.lineTo(a1[0], a1[1] + 2); c.moveTo(a2[0], a2[1] - 30); c.lineTo(a2[0], a2[1] - 2); c.stroke(); c.restore();
            etiket(c, `lüle eteği · ε = ${eps}`, a1[0], a1[1] + 40, { mono: true, renk: R.murekkep, hiza: 'center' });
            etiket(c, 'yanma odası', a2[0], a2[1] - 40, { mono: true, renk: R.murekkep, hiza: 'center' });
          }
        }
        B.buyuk(sayi(d.oran, d.oran > 100 ? 0 : 2));
        B.olc('h', `${sayi(hh / 1000, 1)} km`); B.olc('rejim', REJIM[d.rejim]); B.olc('md', d.macDisk?.var ? sayi(d.macDisk.x / 2, 2) : '— (düzenli yansıma)');
        B.olc('ls', sayi(d.Ls / 2, 2)); B.olc('pa', `${binlik(d.pa)} Pa`); B.olc('mj', `${sayi(d.Mj, 2)} · ${sayi(d.Me, 2)}`); B.olc('tdisk', `${binlik(d.Tdisk)} K`);
        const xel = cp.xmd > 0 ? cp.xmd : 0.5 * cp.Ls;
        const xs = Math.min(40, 1.4 * cp.Ls);
        B.isaret([
          { no: cp.xmd > 0 ? 2 : 1, metin: cp.xmd > 0 ? 'Mach diski' : 'ilk şok elması', capa: P(xel, 0), yer: dar ? [90, 10] : [-40, 120] },
          { no: 3, metin: 'plüm sınırı', capa: P(xs, sinirYaricap(xs, { ...cp })), yer: dar ? [80, 30] : [60, -70] },
        ]);
      },
    };
  },

  /* ═════════════ 2 · Şok yapısı (2B şema) ═════════════ */
  sok(B) {
    let parc = 'gaz';
    const y = YAKIT.LOX_RP1, eps = 16;
    const m = () => ({ pc: PC, eps, g: y.g, Tc: y.Tc, M: y.M, phi: parc === 'gaz' ? 0 : 0.34 });
    const Me = machAlan(eps, y.g);
    return {
      anaFikir: `Az genişlemiş jette Mach diski basınç oranının karekökü kadar uzaklaşır, x_MD = D*·√(p₀/(2,4·pa)); %34 Al₂O₃ parçacık yükü diski %${sayi((1 - lewisCarlson(Me, 0.34)) * 100, 0)} öne çeker.`,
      ozet: 'Üstte meridyen kesit (eksen altta, ayna simetrisi): dudak dalgası, plüm sınırı, Mach diski ve şok hücreleri hesaplanan yerlerinde. Altta x_MD/D* ile p₀/pa: Crist bağıntısı (gaz) ve Lewis–Carlson düzeltmesi (parçacıklı).',
      buyukAd: 'p₀ / pa',
      olculer: [['md', 'x_MD / D*', true], ['ls', 'Ls / De'], ['dj', 'Dj / De'], ['delta', 'Dudak açısı δ₀'], ['lc', 'Parçacık katsayısı L^p/L']],
      isaretler: [
        { no: 1, baslik: 'Dudak dalgası', metin: 'pe > pa: Prandtl–Meyer genişleme yelpazesi akışı δ₀ = ν(Mj) − ν(Me) kadar dışa çevirir. pe < pa: dudakta eğik şok akışı içe çevirir.' },
        { no: 2, baslik: 'Mach diski ve fıçı şoku', metin: 'Genişleyen akış fıçı (kesişen) şokla geri döner; eksende düzenli yansıma imkânsızlaşınca normal şok — Mach diski — oluşur.' },
        { no: 3, baslik: 'Parçacık yükü', metin: 'Al₂O₃ parçacıkları gazla momentum alışverişi yapar ve diski lüleye yaklaştırır: L^p/L = (1 + 0,197·Me^1,45·Φm^0,65)^−1 (Lewis & Carlson 1964). %18 Al → Φm ≈ 0,34.' },
      ],
      yontem: 'Kesit ölçeği çıkış yarıçapı Re. Sınır plum-model.mjs sinirYaricap (kabuk gösterimi); yelpaze ışınları Mach açıları μ = asin(1/M) arasında; fıçı şoku dudaktan disk kenarına ikinci dereceden eğri (şematik); disk yeri ve hücre boyu hesaptan. Φm: %18 Al tam yanınca Al₂O₃ kütlesi 0,18 × 101,96/53,96 = 0,34 (APCP\'de egzoz kütlesine oranı).',
      kaynak: KAYNAK,
      denetim(kap) { dugmeGrubu(kap, 'Egzoz', [['gaz', 'Gaz (sıvı yakıt)'], ['parc', 'Al₂O₃ yüklü']], parc, (v) => { parc = v; B.yenidenCiz(); }); },
      darBoy: 1020,
      ciz(t) {
        const dar = darMi(B);
        const { c, w, h } = tuval(B), K = alan(B, dar ? { alt: 40, sol: 16, sag: 16 } : { alt: 40, sol: 70, sag: 40 });
        const ustH = K.h * (dar ? 0.4 : 0.5);
        const u = faz(B, t, 14, 0.55), lo = Math.log(2.2), hi = Math.log(60);
        const oranE = Math.exp(lo + (hi - lo) * (0.5 - 0.5 * Math.cos(2 * Math.PI * u)));   // pe/pa
        const mm = m(), pe = mm.pc * (1 + 0.5 * (mm.g - 1) * Me * Me) ** (-mm.g / (mm.g - 1));
        const d = plumDurumu(mm, 0, { pa: pe / oranE }), cp = cizimParam(d);
        /* ölçek: sınırın GERÇEK en büyük yarıçapından (salınım 2Rj − 1'e, karışım büyümesi +0,05x'e çıkar; eskiden
           Rj + 1,5 varsayılıyor, şema sahnenin üstünden taşıyordu) + altta boyut çizgisi için 46 px */
        const sin = []; for (let x = 0; x <= 28; x += 0.1) sin.push([x, sinirYaricap(x, cp)]);
        const rEnB = Math.max(3, ...sin.map((q) => q[1]));
        const sx = Math.min((K.w - 40) / 30, (ustH - 66) / 2 / (rEnB + 0.2));
        const X = (x) => K.x + 40 + x * sx, Ya = K.y + (ustH - 46) / 2 + 6, Y = (r) => Ya - r * sx, Yd = (r) => Ya + r * sx;
        const xD = clamp((K.w - 60) / sx, 28, 60);                    // çizilen eksenel uzunluk (Re): genişlik elverdikçe
        for (let x = 28.1; x <= xD; x += 0.1) sin.push([x, sinirYaricap(x, cp)]);
        c.save(); c.beginPath(); c.rect(K.x, K.y - 24, K.w, ustH + 20); c.clip();
        const engel = [];                                             // şema içi etiket kutuları: ①②③ bunlardan kaçınır
        let kirpildi = true;
        /* eksen */
        c.save(); c.setLineDash([6, 6]); c.strokeStyle = R.silik; c.beginPath(); c.moveTo(K.x, Ya); c.lineTo(K.x + K.w, Ya); c.stroke(); c.restore();
        /* lüle */
        c.fillStyle = '#2a2f38'; for (const s of [1, -1]) { c.beginPath(); c.moveTo(X(-1.6), Ya - s * (1 / Math.sqrt(eps)) * sx); c.lineTo(X(0), Ya - s * sx); c.lineTo(X(0), Ya - s * (sx + 6)); c.lineTo(X(-1.6), Ya - s * ((1 / Math.sqrt(eps)) * sx + 6)); c.closePath(); c.fill(); }
        /* sınır (dolu, soluk) */
        c.fillStyle = 'rgba(253,158,111,.10)'; c.beginPath(); c.moveTo(X(0), Y(1)); for (const [x, r] of sin) c.lineTo(X(x), Y(r)); for (const [x, r] of [...sin].reverse()) c.lineTo(X(x), Yd(r)); c.closePath(); c.fill();
        egri(c, sin.map(([x, r]) => [X(x), Y(r)]), { renk: R.k2, kalin: 2 }); egri(c, sin.map(([x, r]) => [X(x), Yd(r)]), { renk: R.k2, kalin: 2 });
        /* yelpaze */
        const muE = Math.asin(1 / Me), muJ = Math.asin(1 / Math.min(d.Mj, 30));
        for (let i = 0; i <= 4; i++) { const a = lerp(muE, muJ + cp.delta0, i / 4); const L = 3.2; for (const s of [1, -1]) egri(c, [[X(0), Ya - s * sx], [X(L * Math.cos(a)), Ya - s * (sx - L * Math.sin(a) * sx * 0.9)]], { renk: R.k1, kalin: 1, alfa: 0.7 }); }
        /* fıçı şoku + Mach diski + yansıyan şok */
        if (cp.xmd > 0) {
          const xm = cp.xmd, rm = Math.max(0.3, cp.rmd);
          for (const s of [1, -1]) {
            c.save(); c.strokeStyle = R.murekkep; c.lineWidth = 2; c.beginPath(); c.moveTo(X(0.2), Ya - s * sx * 1.02);
            c.quadraticCurveTo(X(xm * 0.55), Ya - s * sx * (cp.Rj * 0.9 + 0.1), X(xm), Ya - s * rm * sx); c.stroke();
            c.beginPath(); c.moveTo(X(xm), Ya - s * rm * sx); c.lineTo(X(xm + 0.6 * (sinirYaricap(xm, cp) - rm)), Ya - s * sinirYaricap(xm + 0.6, cp) * sx * 0.98); c.stroke(); c.restore();
          }
          /* disk arkası sesaltı çekirdek (şematik: kayma çizgileri arasında daralan sıcak bölge) */
          c.save(); c.fillStyle = 'rgba(216,179,106,.16)'; c.beginPath(); c.moveTo(X(xm), Y(rm)); c.lineTo(X(Math.min(28, xm + 0.9 * cp.Ls)), Ya); c.lineTo(X(xm), Yd(rm)); c.closePath(); c.fill(); c.restore();
          c.save(); c.strokeStyle = R.vurgu; c.lineWidth = 4; c.beginPath(); c.moveTo(X(xm), Y(rm)); c.lineTo(X(xm), Yd(rm)); c.stroke(); c.restore();
          c.restore();                                                 // şema kırpması biter (etiketler kırpılmaz)
          kirpildi = false;
          /* boyut: x_MD — şemanın altında, sınırın en geniş yerinin dışında; uçlarında tik */
          const yb = Yd(rEnB) + 14;
          c.strokeStyle = R.soluk; c.lineWidth = 1; c.beginPath(); c.moveTo(X(0), yb); c.lineTo(X(xm), yb); c.moveTo(X(0), yb - 5); c.lineTo(X(0), yb + 5); c.moveTo(X(xm), yb - 5); c.lineTo(X(xm), yb + 5); c.stroke();
          etiket(c, `x_MD = ${sayi(d.macDisk.x / (2 * d.Rt), 2)} D*`, X(xm / 2), yb + 16, { mono: true, hiza: 'center' });
          /* şok adları (zeminli: çizgi yazıyı kesmez) */
          if (!dar) {
            const q = 0.5, bx = (1 - q) ** 2 * 0.2 + 2 * q * (1 - q) * xm * 0.55 + q * q * xm, br = (1 - q) ** 2 * 1.02 + 2 * q * (1 - q) * (cp.Rj * 0.9 + 0.1) + q * q * rm;
            engel.push(etiket(c, 'fıçı şoku', X(bx), Yd(br) + 14, { mono: true, hiza: 'center' }));
            if (xm + 0.9 * cp.Ls < xD - 6) engel.push(etiket(c, 'sesaltı çekirdek', X(xm) + 10, Ya + 16, { mono: true, renk: R.vurgu }));
          }
        }
        const xEt = Math.min(xD - 9, Math.max(0, cp.xmd) + Math.max(4, 0.35 * cp.Ls));      // Mach diskinin sağında: ② okunun yolunda değil
        if (!dar) engel.push(etiket(c, 'plüm sınırı (kayma tabakası)', X(xEt), Y(sinirYaricap(xEt, cp)) - 14, { mono: true, renk: R.k2, hiza: 'center' }));
        /* hücreler */
        if (kirpildi) c.restore();
        for (let n = 1; n < 6; n++) { const xn = (cp.xmd > 0 ? cp.xmd : 0) + n * cp.Ls; if (xn > xD) break; c.fillStyle = 'rgba(216,179,106,.5)'; c.beginPath(); c.moveTo(X(xn), Ya - 6); c.lineTo(X(xn) + 5, Ya); c.lineTo(X(xn), Ya + 6); c.lineTo(X(xn) - 5, Ya); c.fill(); }
        /* hücre boyu etiketi yalnız ilk hücre çizim alanındaysa (değilse sayı sağdaki kutuda) */
        { const xl = (cp.xmd > 0 ? cp.xmd : 0) + cp.Ls / 2; if (xl < xD - 5 && !dar) engel.push(etiket(c, `hücre boyu Ls = ${sayi(d.Ls / 2, 2)} De`, X(xl), Ya - 18, { mono: true, hiza: 'center' })); }
        if (!dar) etiket(c, 'eksen', K.x + K.w - 2, Ya + 14, { mono: true, renk: R.soluk, hiza: 'right' });
        /* alt grafik: x_MD/D* – η₀ */
        const G0b = dar ? { x: K.x + 34, y: K.y + ustH + 44, w: K.w - 40, h: K.h - ustH - 220 } : { x: K.x, y: K.y + ustH + 44, w: K.w - 250, h: K.h - ustH - 74 };
        const G = grafik(c, G0b, { x0: 10, x1: 2000, y0: 1, y1: 40, logX: true, logY: true, xTik: [[10, '10'], [30, '30'], [100, '100'], [300, '300'], [1000, '1 000']], yTik: [[1, '1'], [3, '3'], [10, '10'], [30, '30']], xAd: 'η₀ = p₀ / pa', yAd: 'x_MD / D*' });
        const gaz = [], pr = []; for (let e = 10; e <= 2000; e *= 1.05) { gaz.push([G.X(e), G.Y(crist(e))]); pr.push([G.X(e), G.Y(crist(e) * lewisCarlson(Me, 0.34))]); }
        egri(c, gaz, { renk: R.k2, kalin: 2.4 }); egri(c, pr, { renk: R.k6, kalin: 2.4, kesik: [6, 4] });
        const eta = d.eta0, xd = d.macDisk.x / (2 * d.Rt);
        if (eta >= 10 && eta <= 2000) { imlec(c, G.X(eta), G0b.y, G0b.y + G0b.h); nokta(c, G.X(eta), G.Y(xd), 6, R.vurgu); }
        /* doğrudan etiketler: üst eğrinin üstünde (sola yaslı, eğri sağa yükselir → yazıdan uzaklaşır… bu yüzden sol uca yakın),
           alt eğrinin altında (sağ uçta sağa yaslı: eğri sola doğru alçalır, yazıya girmez → yazı eğrinin altında kalır) */
        const ia = Math.floor(gaz.length * 0.62);
        etiket(c, dar ? 'gaz (Crist)' : 'gaz: x_MD/D* = √(η₀/2,4) (Crist)', gaz[ia][0], gaz[ia][1] - 22, { boy: 13, renk: R.k2, hiza: 'right' });
        const ib = Math.floor(pr.length * 0.5);
        etiket(c, dar ? 'Al₂O₃ Φm 0,34' : 'Al₂O₃ yüklü, Φm = 0,34 (Lewis–Carlson)', pr[ib][0] + 8, pr[ib][1] + 30, { boy: 13, renk: R.k6 });
        /* yan kutu */
        kutu(c, [['pe/pa', sayi(oranE, 1)], ['p₀/pa', binlik(eta)], ['Me · Mj', `${sayi(Me, 2)} · ${sayi(d.Mj, 2)}`], ['Dj/De', sayi(d.Rj, 2)], ['dudak açısı δ₀', `${sayi(cp.delta0 * 180 / Math.PI, 1)}°`], ['Ls/De', sayi(d.Ls / 2, 2)], ['x_MD/D*', sayi(xd, 2)], ['disk arkası T', `${binlik(d.Tdisk)} K`]], K.x + K.w, dar ? G0b.y + G0b.h + 50 : G0b.y - 4, { sag: true, gen: dar ? K.w : 226, baslik: parc === 'gaz' ? 'LOX/RP-1 · ε 16' : 'aynı lüle · Al₂O₃ yüklü' });
        B.buyuk(binlik(eta));
        B.olc('md', sayi(xd, 2)); B.olc('ls', sayi(d.Ls / 2, 2)); B.olc('dj', sayi(d.Rj, 2)); B.olc('delta', `${sayi(cp.delta0 * 180 / Math.PI, 1)}°`); B.olc('lc', sayi(parc === 'gaz' ? 1 : lewisCarlson(Me, 0.34), 3));
        B.isaret([
          { no: 1, metin: dar ? '' : 'genişleme yelpazesi', capa: [X(1.6), Ya - sx * 1.25], yer: dar ? [0, -30] : [30, -(sx * (rEnB - 1.25) + 30)] },
          ...(cp.xmd > 0 ? [{ no: 2, metin: 'Mach diski', capa: [X(cp.xmd), Ya - Math.max(0.3, cp.rmd) * sx * 0.5], yer: dar ? [-60, -(sx * rEnB + 10)] : [-40, -(sx * rEnB * 0.8 + 30)] }] : []),
          { no: 3, metin: dar ? '' : (parc === 'gaz' ? 'parçacıklı: disk öne kayar' : 'parçacıklı eğri'), capa: pr[Math.floor(pr.length * 0.8)], yer: dar ? [10, 30] : [40, 46] },
        ], engel);
        void w; void h;
      },
    };
  },

  /* ═════════════ 3 · Renkler ═════════════ */
  renkler(B) {
    let mod = 'gercek';
    const hh = 8000;
    return {
      gl: true,
      anaFikir: 'Plümün rengi kimyadan gelir: kerosen isi kara cisim gibi turuncu parlar, hidrojen plümü neredeyse görünmez, metan CH* ve C₂ Swan bantlarıyla mavi, katı yakıttaki Al₂O₃ parçacıkları beyaz.',
      ozet: 'Beş yakıt aynı lüle ve irtifada (8 km) yan yana; her plümün altında 380–780 nm göreli spektrumu ve bu spektrumun CIE 1931 ile hesaplanmış rengi. "Gerçek oran" kipinde pozlama ortak: parlaklık farkı da veridir.',
      buyukAd: 'Pozlama',
      olculer: [['isli', 'En parlak', true], ['soluk', 'En soluk'], ['oran', 'Parlaklık oranı']],
      isaretler: [
        { no: 1, baslik: 'İs = kara cisim', metin: 'RP-1 ürünlerindeki is parçacıkları sürekli (Planck) ışır; 2 000–2 500 K turuncu-sarıdır.' },
        { no: 2, baslik: 'Görünmez hidrojen', metin: 'H₂O ve OH ışımasının çoğu kızılötesi ve morötesidedir (OH A–X ≈ 306–310 nm); görünür bölgede çok zayıf.' },
        { no: 3, baslik: 'Metan mavisi', metin: 'CH* (≈ 431 nm) ve C₂ Swan (≈ 516 nm) bantları; is az olduğu için mavi-yeşil baskın. Hat yerleri core/light-math PROPELLANTS kaydından.' },
      ],
      yontem: 'LUT: her yakıt için j(T) = görünürlük·[is·B(λ,T) + (1 − is)·Σ hatlar·g(T)] → CIE 1931 ile doğrusal sRGB (plum-renk.mjs). Is oranı, görünürlük ve hat dalga boyları core/light-math PROPELLANTS kaydının değerleridir (kerolox is 0,85; hydrolox 0,02; methalox 0,18; hypergolic 0,08; solid 0,6) — bu çalışmada bağımsız kaynaktan doğrulanmadı. Spektrum şeridi T = 2 500 K. APCP için Tc = 3 000 K ve γ = 1,2 light-math/sunum varsayımıdır (RPL\'de Al türleri yok).',
      kaynak: `${KAYNAK} OH A–X bandı ve CH*/C₂ Swan bant yerleri: genel spektroskopi bilgisi (Pearse & Gaydon, The Identification of Molecular Spectra) — kaynak okunmadı.`,
      denetim(kap) { dugmeGrubu(kap, 'Pozlama', [['gercek', 'Gerçek oran'], ['esit', 'Eşit parlaklık']], mod, (v) => { mod = v; B.yenidenCiz(); }); },
      darBoy: 640,
      ciz(t) {
        const dar = darMi(B);
        const { c, w, h } = tuval(B), { dpr } = B.boyutlar;
        const olc = B.disa ? 1 : 0.78, W = Math.round(w * dpr * olc), H = Math.round(h * dpr * olc);
        GL.boyutla(W, H); GL.temizle();
        const n = PLUM_YAKIT.length, sw = W / n, ustH = Math.round(H * 0.66);
        const parlak = {};
        PLUM_YAKIT.forEach((y0, i) => {
          const y = YAKIT[y0.id], d = plumDurumu({ pc: PC, eps: 16, g: y.g, Tc: y.Tc, M: y.M, phi: y.phi }, hh);
          const ref = mod === 'esit' ? { kerolox: 0.012, hydrolox: 1.2, methalox: 0.06, hypergolic: 0.25, solid: 0.012 }[y.lm] : 0.03;
          const kam = [15, 3, 30], hedef = [15, 0, 0];                // plüm ekranda aşağı akar (up = −x)
          GL.ciz([Math.round(i * sw), H - ustH, Math.round(sw) - 2, ustH], { ...glParam(y, d, { eps: 16, zaman: B.disa ? 0 : t, poz: ref, adim: B.disa ? 150 : 80, kam, hedef, fov: 0.95, up: [-1, 0, 0] }), uGok: 0.05, uTon: mod === 'esit' ? 0.6 : 0.85 });
          parlak[y.id] = spektrum(y.lm, 2500, 580) + spektrum(y.lm, 2500, 520);
        });
        /* kaplama: adlar, spektrum şeritleri, örnek renk */
        const cw = w / n, ust = h * 0.66;
        PLUM_YAKIT.forEach((y, i) => {
          const x0 = i * cw;
          yaz(c, y.kisa, x0 + (dar ? 4 : 14), 26, dar ? { boy: 12, kalin: 600, mono: true } : { boy: 15, kalin: 600 });
          const sy = ust + 20, sh = 54, sxw = cw - (dar ? 10 : 28), sx0 = x0 + (dar ? 5 : 14);
          let mx = 0; const S = []; for (let nm = 380; nm <= 780; nm += 4) { const v = spektrum(y.lm, 2500, nm); S.push([nm, v]); mx = Math.max(mx, v); }
          c.fillStyle = 'rgba(255,255,255,.04)'; c.fillRect(sx0, sy, sxw, sh);
          egri(c, S.map(([nm, v]) => [sx0 + (nm - 380) / 400 * sxw, sy + sh - v / mx * (sh - 4)]), { renk: y.renk, kalin: 1.8 });
          for (const nm of dar ? [450, 650] : [400, 500, 600, 700]) yaz(c, String(nm), sx0 + (nm - 380) / 400 * sxw, sy + sh + 14, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false });
          const g = gorunenRenk(y.lm, 2500).map((v) => 255 * Math.min(1, v) ** (1 / 2.2));
          c.fillStyle = rgb(g); c.beginPath(); c.roundRect(sx0, sy + sh + 26, dar ? sxw : 34, 22, 4); c.fill();
          if (!dar) yaz(c, 'görünen renk (2 500 K)', x0 + 56, sy + sh + 42, { boy: 12, mono: true, renk: R.soluk, hale: false });
        });
        yaz(c, dar ? 'spektrum 380–780 nm · altında görünen renk, 2 500 K' : 'göreli spektrum 380–780 nm', dar ? 5 : 14, ust + 12, { boy: dar ? 12 : 12, mono: true, renk: R.soluk, hale: false });
        const sirali = Object.entries(parlak).sort((a, b) => b[1] - a[1]);
        B.buyuk(mod === 'gercek' ? 'ortak' : 'yakıt başına');
        B.olc('isli', YAKIT[sirali[0][0]].kisa); B.olc('soluk', YAKIT[sirali[sirali.length - 1][0]].kisa); B.olc('oran', `${binlik(sirali[0][1] / Math.max(1e-9, sirali[sirali.length - 1][1]))} kat (580+520 nm)`);
        B.isaret([
          { no: 1, metin: dar ? '' : 'is: kara cisim', capa: [cw * 0.5, ust * 0.55], yer: [0, 70] },
          { no: 2, metin: dar ? '' : 'neredeyse görünmez', capa: [cw * 1.5, ust * 0.55], yer: [0, 100] },
          { no: 3, metin: dar ? '' : 'CH* · C₂ Swan', capa: [cw * 2.5, ust * 0.55], yer: [0, 130] },
        ]);
      },
    };
  },

  /* ═════════════ 4 · Art yanma ═════════════ */
  'art-yanma'(B) {
    let ab = 1, yid = 'LOX_RP1';
    const liste = PLUM_YAKIT.filter((y) => y.id !== 'APCP').map((y) => YAKIT[y.id]);
    const enZengin = [...liste].sort((a, b) => b.zengin - a.zengin)[0];
    return {
      gl: true,
      anaFikir: `Yakıtça zengin egzozdaki H₂ ve CO havayla karışınca plümün dış katmanında yeniden yanar: odada ${enZengin.kisa} ürünlerinin %${sayi(enZengin.zengin * 100, 0)}'i yanabilir gazdır; hava inceldikçe art yanma söner.`,
      ozet: 'Solda plüm 0 → 30 km arasında gidip gelir; art yanma şiddeti oda ürünlerindeki H₂ + CO mol kesri × √(ρ/ρ₀) ile ölçeklenir. Sağda her yakıtın referans O/F\'teki oda ürünleri.',
      buyukAd: 'Art yanma şiddeti (göreli)',
      olculer: [['h', 'İrtifa', true], ['z', 'H₂ + CO (oda, mol)'], ['rho', 'ρ/ρ₀']],
      isaretler: [
        { no: 1, baslik: 'Karışım tabakası', metin: 'Jet ile hava arasındaki kayma tabakasında çalkantılı karışım olur; oksijen bulan yakıtça zengin gaz burada yanar.' },
        { no: 2, baslik: 'Yanabilir ürünler', metin: 'Motorlar yakıtça zengin çalışır (Isp tepesi, 2a). Fazla yakıt odada H₂ ve CO olarak kalır — oda ürün çubuklarında görünür.' },
        { no: 3, baslik: 'İrtifa', metin: 'Ortam yoğunluğu düşünce karışım tabakası oksijensiz kalır; yüksek irtifada art yanma görülmez.' },
      ],
      yontem: 'uAb = 2,2·(x_H₂ + x_CO)·√(ρ/ρ₀) (sunum ölçeklemesi; kimyasal kinetik çözülmez). Oda ürünleri RPL kayan denge oda istasyonu (yakit-verisi.json oda_urunleri), referans O/F\'e en yakın tablo noktası.',
      kaynak: KAYNAK,
      denetim(kap) {
        dugmeGrubu(kap, 'Art yanma', [[1, 'Açık'], [0, 'Kapalı']], ab, (v) => { ab = Number(v); B.yenidenCiz(); });
        secimKutusu(kap, 'Yakıt', liste.map((y) => [y.id, y.kisa]), yid, (v) => { yid = v; B.yenidenCiz(); });
      },
      darBoy: 1080,
      ciz(t) {
        const dar = darMi(B);
        const { c, w, h } = tuval(B), { dpr } = B.boyutlar;
        const olc = B.disa ? 1 : 0.78, W = Math.round(w * dpr * olc), H = Math.round(h * dpr * olc);
        GL.boyutla(W, H); GL.temizle();
        /* geniş: plüm solda (%60), ürünler sağda; telefon: plüm üstte (%34), ürünler ve grafik altta */
        const pw = dar ? w : w * 0.6, ph = dar ? Math.round(h * 0.34) : h;
        const u = faz(B, t, 16, 0.08), hh = 30000 * (0.5 - 0.5 * Math.cos(2 * Math.PI * u));
        const y = YAKIT[yid], d = plumDurumu({ pc: PC, eps: 16, g: y.g, Tc: y.Tc, M: y.M, phi: 0 }, hh);
        const kam = [18, 7, 46], hedef = [18, 0, 0];
        GL.ciz([0, H - Math.round(ph / h * H), Math.round(pw / w * W), Math.round(ph / h * H)], glParam(y, d, { eps: 16, ab, zaman: B.disa ? 0 : t, poz: 0.03, adim: B.disa ? 160 : 104, kam, hedef }));
        /* oda ürünleri */
        const x0 = dar ? 16 : pw + 30, bw = w - x0 - (dar ? 16 : 30), bh = dar ? 22 : 26, yU = dar ? ph + 14 : 26, ad = dar ? 40 : 46;
        yaz(c, 'Oda ürünleri (mol kesri) · referans O/F', x0, yU + 14, { boy: 12, mono: true, renk: R.soluk, hale: false });
        const RENK = { H2O: '#48a7fe', CO2: '#e371b5', CO: '#fd9e6f', H2: '#40dbaa', OH: '#fec829', N2: '#8c919b', O2: '#55dcfe', H: '#c8ffe8', O: '#9bd3ff', NO: '#ffd2a6' };
        liste.forEach((k, i) => {
          const yy = yU + 38 + i * (bh + ad);
          yaz(c, `${k.kisa} · O/F ${sayi(k.refOF, 2)} · yanabilir %${sayi(k.zengin * 100, 0)}`, x0, yy, { boy: 13, kalin: k.id === yid ? 700 : 500, renk: k.id === yid ? R.vurgu : R.murekkep });
          let x = x0; const top = k.urunler.reduce((s, [, v]) => s + v, 0);
          for (const [ad, v] of k.urunler) { const ww = bw * v / top; const yan = ad === 'H2' || ad === 'CO'; c.fillStyle = rgb([...hexToArr(RENK[ad] ?? '#8c919b')], yan ? 0.95 : 0.35); c.fillRect(x, yy + 8, Math.max(0, ww - 2), bh); if (ww > 44) yaz(c, `${ad}`, x + 4, yy + 8 + bh / 2 + 4, { boy: 12, mono: true, renk: '#0B0D11', hale: false, kalin: 600 }); x += ww; }
        });
        const yAlt = yU + 38 + liste.length * (bh + ad) - 12;
        yaz(c, 'parlak dolgu: H₂ ve CO (havayla yanabilir)', x0, yAlt, { boy: 12, mono: true, renk: R.soluk, hale: false });
        kutu(c, [['h', `${sayi(hh / 1000, 1)} km`], ['ρ/ρ₀', sayi(d.rho / RHO0, 3)], ['art yanma', ab ? 'açık' : 'kapalı']], dar ? 16 : 24, dar ? 12 : 20, { baslik: y.kisa });
        const P = (x, r) => izdusum([x, r, 0], kam, hedef, 0.72, pw, ph);
        const siddet = ab * y.zengin * 2.2 * Math.sqrt(d.rho / RHO0);
        /* art yanma şiddeti – irtifa: sahnenin kullandığı AYNI ölçekleme (2,2·(x_H₂ + x_CO)·√(ρ/ρ₀), US76) — sunum ölçeği */
        const Pg = { x: x0 + 34, y: yAlt + 52, w: bw - 40 - 78, h: h - (yAlt + 52) - 62 };      // sağda 78 px: eğri adları
        if (Pg.h > 70) {
          const sMax = Math.max(...liste.map((k) => k.zengin)) * 2.2, gt = guzelTikler(0, sMax, 3);
          const Gs = grafik(c, Pg, { x0: 0, x1: 30, y0: 0, y1: gt.hi, xTik: [[0, '0'], [10, '10'], [20, '20'], [30, '30']], yTik: gt.tik, xAd: 'irtifa (km)', yAd: 'art yanma şiddeti (göreli · sunum ölçeği)' });
          const uclar = [];
          for (const k of liste) {
            const pts = []; for (let km = 0; km <= 30; km += 1) { const dd = plumDurumu({ pc: PC, eps: 16, g: k.g, Tc: k.Tc, M: k.M, phi: 0 }, km * 1000); pts.push([Gs.X(km), Gs.Y(k.zengin * 2.2 * Math.sqrt(dd.rho / RHO0))]); }
            egri(c, pts, { renk: k.id === yid ? R.vurgu : R.silik, kalin: k.id === yid ? 2.6 : 1.4 });
            uclar.push({ x: Pg.x + Pg.w + 8, y: pts[pts.length - 1][1], metin: k.kisa, renk: k.id === yid ? R.vurgu : R.soluk });
          }
          etiketleriDiz(c, uclar, { boy: 12, aralik: 15, ymin: Pg.y + 8, ymax: Pg.y + Pg.h - 8 });
          if (ab) { imlec(c, Gs.X(hh / 1000), Gs.Y(siddet), Pg.y + Pg.h); nokta(c, Gs.X(hh / 1000), Gs.Y(siddet), 6, R.vurgu); }
        }
        B.buyuk(sayi(siddet, 2)); B.olc('h', `${sayi(hh / 1000, 1)} km`); B.olc('z', sayi(y.zengin, 3)); B.olc('rho', sayi(d.rho / RHO0, 3));
        const cp = cizimParam(d);
        B.isaret([
          { no: 1, metin: 'karışım tabakası', capa: P(16, sinirYaricap(16, cp)), yer: [40, dar ? -40 : -60] },
          /* ② ilk çubuğun başlık satırının sağ ucunda (eskiden ikinci çubuğun başlığını örtüyordu) */
          { no: 2, metin: 'H₂ + CO', capa: [x0 + bw - 56, yU + 38 + 8], yer: [0, -16] },
        ]);
      },
    };
  },
};
function hexToArr(h) { const s = h.replace('#', ''); return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)]; }
