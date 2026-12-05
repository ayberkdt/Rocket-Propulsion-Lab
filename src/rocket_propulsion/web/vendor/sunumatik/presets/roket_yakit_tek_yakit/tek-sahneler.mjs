/* tek-sahneler.mjs — Tek yakıtlı itici sayfasının 2B tuval sahneleri. Hesap tek-model.mjs (saf; denetim.mjs sınar).
   Kabuk: ../roket_yakit_atlas/ry-sayfa.mjs (salt okunur). Atlas tablosu (yakit-verisi.json) kapı noktası olarak çizilir. */

import { hidrazin, peroksit, hidrazinUrun, molKesri, tepeX, yatakProfili, boyut, yatak, blowdown, beslemeK, odaTau, darbeItki, darbeBiti, darbeMerkez, idealLule, G0 } from './tek-model.mjs';
import { urlSayi, urlSecim, urlYaz, kaydirici, etiketSirasi, taraliDolgu, dikdortgen, cokgen, renkCubugu } from './ek-cizim.mjs';
import { YAYIN, SIVI } from '../roket_yakit_atlas/atlas-veri.mjs';
import { sicaklikRengi } from '../roket_motor_ortak/renk.mjs';
import { mulberry32 } from '../core/lab-three.mjs';
import { R, clamp, sayi, binlik, link, tuval, alan, faz, yaz, kutu, grafik, egri, bant, nokta, imlec, secimKutusu, etiketleriDiz, guzelTikler, rgb, hexRgb, olc } from '../roket_yakit_atlas/ry-cizim.mjs';

let VERI = null;
async function veri() {
  if (VERI) return VERI;
  const r = await fetch(new URL('../roket_yakit_atlas/veri/yakit-verisi.json', import.meta.url));
  if (!r.ok) throw new Error(`yakit-verisi.json okunamadı (${r.status})`);
  return (VERI = await r.json());
}
const rnd = mulberry32(11);
const PARC = Array.from({ length: 260 }, () => [rnd(), rnd(), rnd()]);
const durgun = (B) => (B.azalt || B.disa) && !B.q.has('t');
const WIKI_MONO = link('https://en.wikipedia.org/wiki/Monopropellant_rocket', 'Wikipedia "Monopropellant rocket"');
const WIKI_HZ = link('https://en.wikipedia.org/wiki/Hydrazine', 'Wikipedia "Hydrazine"');
const KAYNAK_T = `Termokimya: 3 N₂H₄ → 4(1−x) NH₃ + (1+2x) N₂ + 6x H₂ (Sutton & Biblarz, Rocket Propulsion Elements — bağıntı standart, kitap bu çalışmada açılmadı); ΔHf N₂H₄(s) = +50,63 kJ/mol ve NASA Glenn polinomları roket_yakit_atlas/veri/uret_yakit_verisi.py ile aynı (polinomlar D:\\Rocket Propulsion Lab verisinden kopyalandı, NASA/TP-2002-211556). Katalizör: "granular alumina … coated with iridium", Aerojet S-405 temasla ayrıştırır — ${WIKI_MONO} (14.11.2026'da okundu). ${WIKI_HZ}: yatak "800 °C … in a matter of milliseconds", vakum Isp ≈ 220 s.`;
const RENK_U = { NH3: R.k2, N2: R.baglam, H2: R.k3, H2O: R.k1, O2: R.k5 };
const AD_U = { NH3: 'NH₃', N2: 'N₂', H2: 'H₂', H2O: 'H₂O', O2: 'O₂' };
const YATAK = Object.freeze({ D: 0.020, L: 0.025, phi: 0.35 });      // temsilî yatak: 20 mm çap, 25 mm boy, boşluk oranı 0,35

export async function sahneYap(id, B) { await veri(); return SAHNELER[id](B); }

const SAHNELER = {
  /* ═════════════ 1 · Kesit ve yatak profili ═════════════ */
  kesit(B) {
    let x = urlSayi(B, 'x', 0.5, 0, 1), F = urlSayi(B, 'F', 22, 1, 100), pc = urlSayi(B, 'pc', 1.0, 0.5, 2.5), eps = urlSayi(B, 'eps', 50, 20, 100);
    let yat = urlSecim(B, 'yatak', 'sicak', ['sicak', 'soguk']);
    const r0 = hidrazin(0), r5 = hidrazin(0.5);
    let onb = null;
    const hesap = () => {
      const k = `${x}|${F}|${pc}|${eps}|${yat}`; if (onb?.k === k) return onb;
      const r = hidrazin(x, eps), b = boyut(F, pc * 1e6, r), y = yatak(b.mdot, YATAK.D, YATAK.L, pc * 1e6, r, YATAK.phi);
      const zb = yat === 'soguk' ? 0.42 : 0.22, prof = [];
      for (let i = 0; i <= 60; i++) { const z = i / 60, p = yatakProfili(z, x, { zb }); prof.push({ z, ...p, kes: p.bolge === 2 ? molKesri(hidrazinUrun(p.x)) : null }); }
      /* lüle boyunca sıcaklık: alan oranından Mach (donmuş, ideal) */
      const lule = []; for (let i = 0; i <= 24; i++) { const u = i / 24, ar = 1 + (eps - 1) * u * u; const M = idealLule(r.Tc, r.M, r.gamma, Math.max(1.0001, ar)).Me; lule.push({ u, ar, T: r.Tc / (1 + 0.5 * (r.gamma - 1) * M * M) }); }
      return (onb = { k, r, b, y, zb, prof, lule });
    };
    return {
      anaFikir: `Hidrazin iridyum kaplı alümina yatağında önce ısı vererek NH₃ ve N₂'ye ayrışır (${binlik(r0.Tc)} K), sonra amonyağın x kadarı ısı soğurarak N₂ ve H₂'ye bölünür: x = 0,5'te gaz ${binlik(r5.Tc)} K, vakum Isp ${sayi(r5.isp, 0)} s.`,
      ozet: 'Üstte iticinin boyuna kesiti: solenoid vana, ısıl ayırıcı içindeki besleme borusu, kapiler enjektör, iki tutucu elek arasında katalizör yatağı, ayrışma odası ve lüle (alan oranı gerçek, boylar şematik). Yatak ve lüledeki renk gaz sıcaklığıdır. Altta aynı yatak boyunca sıcaklık ve ürün mol kesirleri.',
      buyukAd: 'Vakum Isp (ideal, donmuş)',
      olculer: [['tc', 'Oda sıcaklığı Tc', true], ['m', 'Ortalama mol kütlesi M'], ['mdot', 'Debi ṁ'], ['g', 'γ (oda)'], ['cs', 'c*'], ['G', 'Yatak yüklemesi G = ṁ/A'], ['kalis', 'Yatakta gaz kalış süresi'], ['dt', 'Boğaz / çıkış çapı']],
      isaretler: [
        { no: 1, baslik: 'Birinci adım ekzotermik', metin: `3 N₂H₄ → 4 NH₃ + N₂ ısı verir; yatağın giriş bölümünde sıvı ısınır, buharlaşır ve ayrışır. x = 0 için enerji dengesi ${binlik(r0.Tc)} K verir. Bu bölümdeki yükselişin biçimi temsilîdir (kinetik çözülmez).` },
        { no: 2, baslik: 'Amonyak ayrışması endotermik', metin: '4 NH₃ → 2 N₂ + 6 H₂ ısı soğurur: yatağın geri kalanında x büyüdükçe sıcaklık düşer, ortalama mol kütlesi de düşer. Her istasyondaki sıcaklık o istasyonun x değeri için enerji dengesinden hesaplanır; x(z) eğrisinin hızı temsilîdir.' },
        { no: 3, baslik: 'Yatak yüklemesi ve soğuk başlatma', metin: 'G = ṁ/A_yatak büyüdükçe gazın yatakta kalış süresi kısalır (x küçülme eğilimindedir). Soğuk yatakta tepkime bölgesi aşağı akışa kayar; bu yüzden iticiler ateşlemeden önce yatağı ısıtır. Seçenek tepkime bölgesinin yerini temsilî olarak kaydırır (ders kitabı bilgisi; bu çalışmada kaynaktan okunmadı).' },
      ],
      yontem: `Enerji dengesi Σ nᵢ·hᵢ(Tc) = 3·ΔHf N₂H₄(s); γ = cp/(cp − R); c* = √(γRTc)/(γ·√((2/(γ+1))^((γ+1)/(γ−1)))); vakum Isp = C_F·c*/g₀ (donmuş, ideal lüle). Boyutlar: A_t = F/(C_F·pc), ṁ = pc·A_t/c*. Yatak ${YATAK.D * 1000} mm çap × ${YATAK.L * 1000} mm boy, boşluk oranı ${sayi(YATAK.phi, 2)} (temsilî); kalış süresi t = φ·L·ρ_gaz/G. Yatak içi profil: giriş bölümü biçimi ve x(z) hızı temsilî, uç sıcaklıklar enerji dengesi.`,
      kaynak: KAYNAK_T,
      denetim(kap) {
        kaydirici(kap, 'Amonyak ayrışma kesri x', { anahtar: 'x', min: 0, max: 1, adim: 0.01, deger: x, bicim: (v) => sayi(v, 2) }, (v) => { x = v; B.yenidenCiz(); });
        kaydirici(kap, 'İtki F', { anahtar: 'F', min: 1, max: 100, adim: 1, deger: F, bicim: (v) => `${sayi(v, 0)} N` }, (v) => { F = v; B.yenidenCiz(); });
        kaydirici(kap, 'Oda basıncı pc', { anahtar: 'pc', min: 0.5, max: 2.5, adim: 0.05, deger: pc, bicim: (v) => `${sayi(v, 2)} MPa` }, (v) => { pc = v; B.yenidenCiz(); });
        kaydirici(kap, 'Lüle genişleme oranı ε', { anahtar: 'eps', min: 20, max: 100, adim: 5, deger: eps, bicim: (v) => sayi(v, 0), katla: true }, (v) => { eps = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Yatak durumu', [['sicak', 'ön ısıtılmış yatak'], ['soguk', 'soğuk başlatma (temsilî)']], yat, (v) => { yat = v; urlYaz('yatak', v); B.yenidenCiz(); }).parentElement.dataset.katla = '1';
      },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 20, sag: 20 });
        const dar = K.w < 620, { r, b, y, zb, prof, lule } = hesap();
        const tt = durgun(B) ? 0.4 : t;
        const X = (f) => K.x + f * K.w;
        const Hc = dar ? 30 : clamp(K.h * 0.105, 38, 60), ustBant = dar ? 108 : 68, cy = K.y + ustBant + Hc + 6;
        const re = Hc, rt = re / Math.sqrt(eps);
        const xV0 = X(0.02), xV1 = X(0.11), xInj0 = X(0.27), xInj1 = X(0.305), xB0 = X(0.312), xB1 = X(0.598), xP1 = X(0.68), xT = X(0.74), xE = X(0.93);
        /* ── gaz: yatakta sıcaklık şeritleri ── */
        for (let i = 0; i < 60; i++) { const p = prof[i]; c.fillStyle = sicaklikRengi(p.T); c.globalAlpha = 0.5; c.fillRect(xB0 + (xB1 - xB0) * i / 60, cy - Hc, (xB1 - xB0) / 60 + 0.6, 2 * Hc); }
        c.fillStyle = sicaklikRengi(r.Tc); c.fillRect(xB1, cy - Hc, xP1 - xB1 + 0.5, 2 * Hc);
        const rYak = (u) => Hc + (rt - Hc) * (u * u * (3 - 2 * u)), rIr = (u) => rt + (re - rt) * u;
        for (let i = 0; i < 20; i++) { const u = i / 20, xx = xP1 + (xT - xP1) * u; c.fillRect(xx, cy - rYak(u), (xT - xP1) / 20 + 0.6, 2 * rYak(u)); }
        for (let i = 0; i < 24; i++) { const u = i / 24, xx = xT + (xE - xT) * u; c.fillStyle = sicaklikRengi(lule[i].T); c.fillRect(xx, cy - rIr(u), (xE - xT) / 24 + 0.6, 2 * rIr(u)); }
        c.globalAlpha = 1;
        /* ── katalizör taneleri ── */
        const tane = dar ? 2.6 : 4.2;
        for (let i = 0; i < 150; i++) { const [a, bb] = PARC[i]; const px = xB0 + tane + a * (xB1 - xB0 - 2 * tane), py = cy - Hc + tane + bb * (2 * Hc - 2 * tane); c.fillStyle = 'rgba(20,22,27,.78)'; c.beginPath(); c.arc(px, py, tane, 0, 2 * Math.PI); c.fill(); c.strokeStyle = 'rgba(236,231,220,.35)'; c.lineWidth = 0.8; c.stroke(); }
        /* ── gövde: vana, boru, ısıl ayırıcı, enjektör, oda kabuğu, lüle ── */
        const vh = Hc * 0.78;
        taraliDolgu(c, dikdortgen(xV0, cy - vh, xV1 - xV0, 2 * vh));
        c.fillStyle = rgb(hexRgb('#c98ac6'), 0.55); c.fillRect(xV0 + 5, cy - vh + 4, xV1 - xV0 - 10, vh * 0.42); c.fillRect(xV0 + 5, cy + vh - 4 - vh * 0.42, xV1 - xV0 - 10, vh * 0.42);      // bobin
        c.fillStyle = '#0B0D11'; c.fillRect(xV0, cy - 3, xV1 - xV0, 6);
        const acik = durgun(B) ? 1 : 0.5 + 0.5 * Math.sign(Math.sin(tt * 1.3) + 0.92);          // vana çoğunlukla açık, kısa kapanışlar
        c.fillStyle = '#8c919b'; c.fillRect(xV0 + (xV1 - xV0) * 0.42, cy - 3 - (acik ? 7 : 0), (xV1 - xV0) * 0.16, 7);                 // popet
        c.fillStyle = '#5d6472'; c.fillRect(xV1, cy - 4.5, xInj0 - xV1, 1.6); c.fillRect(xV1, cy + 2.9, xInj0 - xV1, 1.6);             // besleme borusu
        c.strokeStyle = '#5d6472'; c.lineWidth = 2; c.setLineDash([7, 5]);
        c.beginPath(); c.moveTo(xV1, cy - Hc * 0.55); c.lineTo(xInj0, cy - Hc * 0.55); c.moveTo(xV1, cy + Hc * 0.55); c.lineTo(xInj0, cy + Hc * 0.55); c.stroke(); c.setLineDash([]);   // delikli ısıl ayırıcı
        taraliDolgu(c, dikdortgen(xInj0, cy - Hc - 5, xInj1 - xInj0, 2 * Hc + 10));
        c.strokeStyle = '#0B0D11'; c.lineWidth = 1.6;
        for (let k = -2; k <= 2; k++) { c.beginPath(); c.moveTo(xInj0, cy); c.lineTo(xInj0 + (xInj1 - xInj0) * 0.4, cy + k * Hc * 0.36); c.lineTo(xInj1, cy + k * Hc * 0.36); c.stroke(); }
        taraliDolgu(c, dikdortgen(xInj1, cy - Hc - 5, xP1 - xInj1, 5)); taraliDolgu(c, dikdortgen(xInj1, cy + Hc, xP1 - xInj1, 5));
        const duvar = (s) => { const pts = []; for (let i = 0; i <= 12; i++) { const u = i / 12; pts.push([xP1 + (xT - xP1) * u, cy + s * rYak(u)]); } pts.push([xE, cy + s * re]); pts.push([xE, cy + s * (re + 5)]); pts.push([xT, cy + s * (rt + 6)]); pts.push([xP1, cy + s * (Hc + 5)]); return pts; };
        taraliDolgu(c, cokgen(duvar(-1))); taraliDolgu(c, cokgen(duvar(1)));
        c.strokeStyle = '#ECE7DC'; c.lineWidth = 1.6; c.setLineDash([2, 3]);
        for (const xx of [xB0 - 1, xB1 + 1]) { c.beginPath(); c.moveTo(xx, cy - Hc); c.lineTo(xx, cy + Hc); c.stroke(); } c.setLineDash([]);          // tutucu elekler
        /* ── akış parçacıkları ── */
        for (let i = 0; i < 26; i++) { const [a] = PARC[i]; const ph = (tt * 0.25 + a) % 1; c.fillStyle = rgb(hexRgb('#edca68'), 0.9); c.beginPath(); c.arc(xV0 + (xInj1 - xV0) * ph, cy, 1.8, 0, 2 * Math.PI); c.fill(); }
        for (let i = 0; i < 110; i++) {
          const [a, bb, cc] = PARC[100 + i]; const ph = (tt * (0.16 + 0.1 * cc) + a) % 1, u = ph ** 0.62;      // aşağı akışta hızlanır
          const xx = xB0 + (xE + 40 - xB0) * u; let rr = Hc;
          if (xx > xP1 && xx <= xT) rr = rYak((xx - xP1) / (xT - xP1)); else if (xx > xT) rr = rIr(Math.min(1.25, (xx - xT) / (xE - xT)));
          c.fillStyle = `rgba(255,255,255,${xx > xE ? 0.35 * (1 - (xx - xE) / 40) : 0.6})`; c.beginPath(); c.arc(xx, cy + (bb * 2 - 1) * rr * 0.86, 1.3, 0, 2 * Math.PI); c.fill();
        }
        /* ── parça etiketleri ── */
        const ust = etiketSirasi(c, [
          { metin: dar ? 'vana' : 'solenoid vana', capa: [(xV0 + xV1) / 2, cy - vh + 2] },
          { metin: dar ? 'ayırıcı' : 'ısıl ayırıcı', capa: [X(0.19), cy - Hc * 0.55] },
          { metin: dar ? 'enjektör' : 'enjektör (kapiler)', capa: [(xInj0 + xInj1) / 2, cy - Hc - 4] },
          { metin: dar ? 'yatak Ir/Al₂O₃' : 'katalizör yatağı · Ir/Al₂O₃', capa: [X(0.46), cy - Hc * 0.45] },
          { metin: dar ? 'oda' : 'ayrışma odası', capa: [(xB1 + xP1) / 2, cy - Hc * 0.3] },
          { metin: 'boğaz', capa: [xT, cy - rt - 4] },
          { metin: dar ? 'lüle' : `lüle ε = ${sayi(eps, 0)}`, capa: [X(0.86), cy - rIr(0.63) - 3] },
        ], { y: cy - Hc - 14, yon: -1, x0: K.x, x1: K.x + K.w, maxSatir: dar ? 5 : 3 });
        const altE = etiketSirasi(c, [
          { metin: dar ? 'boru' : 'besleme borusu', capa: [X(0.16), cy + 4] },
          { metin: dar ? 'elekler' : 'tutucu elekler', capa: [xB1 + 1, cy + Hc - 3] },
        ], { y: cy + Hc + 14, yon: 1, x0: K.x, x1: K.x + K.w, maxSatir: 2 });
        /* ── profil panelleri ── */
        const yP = cy + Hc + (dar ? 60 : 64), kalan = K.y + K.h - yP, ph = Math.max(40, (kalan - (dar ? 78 : 84)) / 2);
        const px0 = dar ? K.x + 44 : xB0, pw = dar ? K.w - 44 - 52 : xB1 - xB0;
        const P1 = { x: px0, y: yP, w: pw, h: ph }, P2 = { x: px0, y: yP + ph + (dar ? 48 : 54), w: pw, h: ph };
        const G1 = grafik(c, P1, { x0: 0, x1: 1, y0: 0, y1: 1800, xTik: [], yTik: [[0, '0'], [900, '900'], [1800, binlik(1800)]], yAd: 'gaz sıcaklığı (K)' });
        c.fillStyle = 'rgba(255,255,255,.05)'; c.fillRect(G1.X(0), P1.y, G1.X(zb) - G1.X(0), P1.h);
        egri(c, prof.map((p) => [G1.X(p.z), G1.Y(p.T)]), { renk: R.vurgu, kalin: 2.4 });
        nokta(c, G1.X(1), G1.Y(r.Tc), 4.5, R.vurgu); yaz(c, `${binlik(r.Tc)} K`, G1.X(1) + 8, G1.Y(r.Tc) + 4, { boy: 12, mono: true, renk: R.vurgu });
        const G2 = grafik(c, P2, { x0: 0, x1: 1, y0: 0, y1: 0.8, xTik: [[0, '0'], [0.5, '0,5'], [1, '1']], yTik: [[0, '0'], [0.4, '0,4'], [0.8, '0,8']], xAd: 'yatak boyunca konum z/L', yAd: 'ürün mol kesri' });
        c.fillStyle = 'rgba(255,255,255,.05)'; c.fillRect(G2.X(0), P2.y, G2.X(zb) - G2.X(0), P2.h);
        const iki = prof.filter((p) => p.kes), son = iki[iki.length - 1].kes;
        for (const k of ['NH3', 'N2', 'H2']) egri(c, iki.map((p) => [G2.X(p.z), G2.Y(p.kes[k] ?? 0)]), { renk: RENK_U[k], kalin: 2 });
        etiketleriDiz(c, ['NH3', 'N2', 'H2'].map((k) => ({ x: G2.X(1) + 8, y: G2.Y(son[k] ?? 0), metin: AD_U[k], renk: RENK_U[k] })), { boy: 12, aralik: 14, ymin: P2.y + 4, ymax: P2.y + P2.h });
        const ek = [...ust, ...altE];
        if (!dar) {
          const m = r.mol;
          ek.push(kutu(c, [['NH₃', sayi(m.NH3 ?? 0, 2), RENK_U.NH3], ['N₂', sayi(m.N2 ?? 0, 2), RENK_U.N2], ['H₂', sayi(m.H2 ?? 0, 2), RENK_U.H2], ['M', `${sayi(r.M, 2)} g/mol`], ['γ', sayi(r.gamma, 3)]], K.x, P1.y - 4, { baslik: '3 N₂H₄ → ürün (mol)', gen: Math.min(210, xB0 - K.x - 58) }));
          ek.push(kutu(c, [['F', `${sayi(F, 0)} N`], ['ṁ', `${sayi(b.mdot * 1000, 2)} g/s`], ['G', `${sayi(y.G, 1)} kg/m²s`], ['kalış', `${sayi(y.kalis * 1000, 2)} ms`], ['d_boğaz', `${sayi(b.dt * 1000, 2)} mm`], ['d_çıkış', `${sayi(b.de * 1000, 1)} mm`]], K.x + K.w, P1.y - 4, { sag: true, baslik: `pc ${sayi(pc, 2)} MPa · ε ${sayi(eps, 0)}`, gen: Math.min(230, K.x + K.w - xB1 - 60) }));
          renkCubugu(c, K.x + K.w - 200, P2.y + P2.h - 6, 190, 300, 1800, (T) => sicaklikRengi(T));
        }
        B.buyuk(`${sayi(r.isp, 1)} s`);
        B.olc('tc', `${binlik(r.Tc)} K`); B.olc('m', `${sayi(r.M, 2)} g/mol`); B.olc('mdot', `${sayi(b.mdot * 1000, 2)} g/s`); B.olc('g', sayi(r.gamma, 3)); B.olc('cs', `${binlik(r.cstar)} m/s`);
        B.olc('G', `${sayi(y.G, 1)} kg/m²s`); B.olc('kalis', `${sayi(y.kalis * 1000, 2)} ms`); B.olc('dt', `${sayi(b.dt * 1000, 2)} / ${sayi(b.de * 1000, 1)} mm`);
        const p1 = prof[Math.round(zb * 60 * 0.75)], p2 = prof[Math.round((zb + (1 - zb) * 0.55) * 60)];
        B.isaret([
          dar ? { no: 1, metin: '', capa: [xB0 + (xB1 - xB0) * zb * 0.5, cy], yer: [0, 0] } : { no: 1, metin: 'ekzotermik', capa: [G1.X(p1.z), G1.Y(p1.T)], yer: [40, P1.h * 0.52] },
          dar ? { no: 2, metin: '', capa: [xB0 + (xB1 - xB0) * 0.72, cy], yer: [0, 0] } : { no: 2, metin: 'endotermik', capa: [G1.X(p2.z), G1.Y(p2.T)], yer: [50, P1.h * 0.3] },
          ...(dar ? [] : [{ no: 3, metin: `yükleme G = ${sayi(y.G, 0)} kg/m²s`, capa: [X(0.43), cy + Hc * 0.6], yer: [0, Hc * 0.4 + 26] }]),
        ], ek);
      },
    };
  },

  /* ═════════════ 2 · Ayrışma kesri x ═════════════ */
  ayrisma(B) {
    let xs = urlSayi(B, 'x', 0.5, 0, 1), eps = urlSayi(B, 'eps', 50, 10, 100), elle = B.q.has('x'), sur = null;
    const H = VERI.tek_yakit.N2H4_amonyak_ayrisma;
    let onb = null;
    const egriler = () => { if (onb?.eps === eps) return onb; const p = []; for (let i = 0; i <= 50; i++) p.push(hidrazin(i / 50, eps)); return (onb = { eps, p, tc: tepeX('cstar', eps), ti: tepeX('isp', eps) }); };
    const e0 = egriler(), a0 = e0.p[0], a1 = e0.p[20], tc0 = e0.tc;
    return {
      anaFikir: `Amonyak ayrıştıkça gaz soğur ama hafifler: x 0'dan 0,4'e çıkınca Tc ${binlik(a0.Tc)} K'den ${binlik(a1.Tc)} K'ye düşerken vakum Isp yalnız ${sayi(a0.isp, 0)} s'den ${sayi(a1.isp, 0)} s'ye iner; c* x ≈ ${sayi(tc0.x, 2)}'de tepe yapar.`,
      ozet: 'Dört küçük panel aynı x eksenini paylaşır: oda sıcaklığı, ortalama mol kütlesi, c* ve vakum Isp. Dolu eğri bu sayfanın hesabı; içi boş noktalar atlasın yakit-verisi.json tablosu (ε = 50). Solda imleçteki x için ürün mol kesirleri.',
      buyukAd: 'İmleçte vakum Isp',
      olculer: [['x', 'Ayrışma kesri x', true], ['tc', 'Tc'], ['m', 'M'], ['cs', 'c*'], ['g', 'γ'], ['cf', 'C_F (vakum)'], ['kes', 'Mol kesri NH₃ · N₂ · H₂']],
      isaretler: [
        { no: 1, baslik: 'Sıcaklık düşer', metin: 'Amonyak ayrışması endotermiktir; x büyüdükçe adyabatik sıcaklık neredeyse doğrusal düşer.' },
        { no: 2, baslik: 'Mol kütlesi de düşer', metin: 'Her ayrışan NH₃ molekülü iki hafif moleküle (½ N₂ + 1½ H₂) dönüşür: M 19,2 g/mol\'den 10,7 g/mol\'e iner. c* ∝ √(Tc/M) olduğundan iki etki birbirini büyük ölçüde götürür.' },
        { no: 3, baslik: 'Tepe ve zayıf bağlılık', metin: `c* tepesi x ≈ ${sayi(tc0.x, 2)}'dedir; γ da x ile büyüdüğü için C_F azalır ve vakum Isp tepesi x ≈ ${sayi(e0.ti.x, 2)}'ye kayar. Tasarım aralığı x ≈ 0,3–0,6 (Sutton & Biblarz'dan aktarılan aralık; bu çalışmada açılıp doğrulanmadı).` },
      ],
      yontem: 'Her x için ürün molleri stokiyometriden, Tc enerji dengesinden (ikiye bölme), γ = cp/(cp − R), c* ve C_F ideal donmuş lüleden. pc sonucu etkilemez (ideal gaz, donmuş bileşim). İçi boş noktalar roket_yakit_atlas/veri/yakit-verisi.json → tek_yakit.N2H4_amonyak_ayrisma (aynı varsayımlar; denetim.mjs bağıl farkı sınar).',
      kaynak: KAYNAK_T,
      denetim(kap) {
        sur = kaydirici(kap, 'Ayrışma kesri x (kaydırınca tarama durur)', { anahtar: 'x', min: 0, max: 1, adim: 0.01, deger: xs, bicim: (v) => sayi(v, 2) }, (v) => { xs = v; elle = true; B.yenidenCiz(); });
        kaydirici(kap, 'Lüle genişleme oranı ε', { anahtar: 'eps', min: 10, max: 100, adim: 5, deger: eps, bicim: (v) => sayi(v, 0) }, (v) => { eps = v; B.yenidenCiz(); });
      },
      sifirla() { elle = false; },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 20, sag: 20 }), dar = K.w < 620;
        const E = egriler(), u = faz(B, t, 12, 0.25), x = elle ? xs : 0.5 - 0.5 * Math.cos(2 * Math.PI * u);
        if (!elle && sur) sur.yaz(Math.round(x * 100) / 100);
        const r = hidrazin(x, eps), kes = r.kesir;
        /* sol: ürün çubukları (sıfırdan) */
        const sw = dar ? K.w : K.w * 0.3, sy = K.y + 14;
        yaz(c, `ürün mol kesri · x = ${sayi(x, 2)}`, K.x, sy, { boy: 12, mono: true, renk: R.soluk, hale: false });
        ['NH3', 'N2', 'H2'].forEach((k, i) => {
          const yy = sy + 12 + i * (dar ? 20 : 30), bw = sw - 118, v = kes[k] ?? 0;
          yaz(c, AD_U[k], K.x, yy + 12, { boy: 13, kalin: 500, renk: RENK_U[k], hale: false });
          c.fillStyle = 'rgba(255,255,255,.06)'; c.fillRect(K.x + 40, yy, bw, dar ? 14 : 18);
          c.fillStyle = rgb(hexRgb(RENK_U[k]), 0.85); c.fillRect(K.x + 40, yy, bw * v, dar ? 14 : 18);
          yaz(c, sayi(v, 3), K.x + 46 + bw, yy + 12, { boy: 12, mono: true, hale: false });
        });
        let kut = null;
        if (!dar) kut = kutu(c, [['Tc', `${binlik(r.Tc)} K`], ['M', `${sayi(r.M, 2)} g/mol`], ['γ', sayi(r.gamma, 3)], ['c*', `${binlik(r.cstar)} m/s`], ['C_F', sayi(r.cf, 3)], ['Isp vak', `${sayi(r.isp, 1)} s`]], K.x, sy + 130, { baslik: `x = ${sayi(x, 2)} · ε = ${sayi(eps, 0)}`, gen: Math.min(220, sw - 10) });
        /* sağ: 2 × 2 küçük çoklu */
        const gx0 = dar ? K.x + 46 : K.x + sw + 70, gy0 = dar ? sy + 100 : K.y + 26, ara = dar ? 62 : 86, dik = dar ? 58 : 74;
        const pw = (K.x + K.w - gx0 - ara - (dar ? 4 : 30)) / 2, ph = (K.y + K.h - gy0 - dik - 34) / 2;
        const PAN = [
          { al: 'Tc', ad: 'Tc (K)', y0: 600, y1: 1800, tik: [[600, '600'], [1200, binlik(1200)], [1800, binlik(1800)]], at: 'Tc_K', b: (v) => `${binlik(v)} K` },
          { al: 'M', ad: 'M (g/mol)', y0: 8, y1: 20, tik: [[8, '8'], [14, '14'], [20, '20']], at: 'M_g_mol', b: (v) => sayi(v, 2) },
          { al: 'cstar', ad: 'c* (m/s)', y0: 1150, y1: 1350, tik: [[1150, binlik(1150)], [1250, binlik(1250)], [1350, binlik(1350)]], at: 'cstar_m_s', b: (v) => binlik(v) },
          { al: 'isp', ad: dar ? 'Isp (s)' : 'vakum Isp (s)', y0: 200, y1: 280, tik: [[200, '200'], [240, '240'], [280, '280']], at: 'Isp_vak_s', b: (v) => `${sayi(v, 1)} s` },
        ];
        const isr = [];
        PAN.forEach((p, i) => {
          const P = { x: gx0 + (i % 2) * (pw + ara), y: gy0 + Math.floor(i / 2) * (ph + dik), w: pw, h: ph };
          const G = grafik(c, P, { x0: 0, x1: 1, y0: p.y0, y1: p.y1, xTik: [[0, '0'], [0.5, '0,5'], [1, '1']], yTik: p.tik, yAd: p.ad, xAd: i >= 2 ? 'ayrışma kesri x' : null });
          egri(c, E.p.map((q) => [G.X(q.x), G.Y(clamp(q[p.al], p.y0, p.y1))]), { renk: R.k6, kalin: 2.2 });
          if (eps === 50) for (const q of H) nokta(c, G.X(q.x), G.Y(q[p.at]), 3.2, R.zemin, { kontur: R.murekkep, kenar: 1.2 });
          imlec(c, G.X(x), P.y, P.y + P.h); nokta(c, G.X(x), G.Y(clamp(r[p.al], p.y0, p.y1)), 4.5, R.vurgu);
          yaz(c, p.b(r[p.al]), P.x + P.w, P.y - 10, { boy: 12, mono: true, renk: R.vurgu, hiza: 'right', hale: false });
          if (i === 0) isr.push(dar ? { no: 1, metin: '', capa: [G.X(0.3), G.Y(E.p[15].Tc)], yer: [-8, 34] } : { no: 1, metin: 'Tc düşer', capa: [G.X(0.75), G.Y(E.p[38].Tc)], yer: [10, -34] });
          if (i === 1) isr.push(dar ? { no: 2, metin: '', capa: [G.X(0.3), G.Y(E.p[15].M)], yer: [-8, 34] } : { no: 2, metin: 'M de düşer', capa: [G.X(0.3), G.Y(E.p[15].M)], yer: [50, -30] });
          if (i === 2) { nokta(c, G.X(E.tc.x), G.Y(E.tc.deger), 4, R.k6); isr.push(dar ? { no: 3, metin: '', capa: [G.X(E.tc.x), G.Y(E.tc.deger)], yer: [0, 40] } : { no: 3, metin: `c* tepe x = ${sayi(E.tc.x, 2)}`, capa: [G.X(E.tc.x), G.Y(E.tc.deger)], yer: [80, 84] }); }
        });
        B.buyuk(`${sayi(r.isp, 1)} s`);
        B.olc('x', sayi(x, 2)); B.olc('tc', `${binlik(r.Tc)} K`); B.olc('m', `${sayi(r.M, 2)} g/mol`); B.olc('cs', `${binlik(r.cstar)} m/s`); B.olc('g', sayi(r.gamma, 3)); B.olc('cf', sayi(r.cf, 3));
        B.olc('kes', `${sayi(kes.NH3 ?? 0, 2)} · ${sayi(kes.N2 ?? 0, 2)} · ${sayi(kes.H2 ?? 0, 2)}`);
        B.isaret(isr, kut ? [kut] : []);
      },
    };
  },

  /* ═════════════ 3 · Peroksit ve yeşil tek yakıtlılar ═════════════ */
  peroksit(B) {
    let w = urlSayi(B, 'w', 90, 85, 98);
    const T = VERI.tek_yakit.H2O2, p90 = peroksit(0.9), p98 = peroksit(0.98), hz = hidrazin(0.5);
    const yay = Object.fromEntries(YAYIN.map((y) => [y.id, y]));
    return {
      anaFikir: `Hidrojen peroksit katalizörde buhar ve oksijene ayrışır: %90'da ${binlik(p90.Tc)} K ve ${sayi(p90.isp, 0)} s, %98'de ${binlik(p98.Tc)} K ve ${sayi(p98.isp, 0)} s (ideal, ε 50) — hidrazinin altında; yeşil tek yakıtlılar AF-M315E ve LMP-103S ise ${yay.AFM315E.IspVak} ve ${yay.LMP103S.IspVak} s yayımlar.`,
      ozet: 'Solda peroksit iticisinin kesiti: üst üste dizili katalizör elekleri (gümüş elek paketi), ürün gazı buhar + oksijen. Sağ üstte adyabatik sıcaklığın derişime bağlılığı; sağ altta vakum Isp karşılaştırması — dolu çubuk bu sayfanın ideal hesabı, içi boş çubuk yayımlanmış değer.',
      buyukAd: 'Ayrışma sıcaklığı',
      olculer: [['w', 'Derişim (kütlece)', true], ['isp', 'Vakum Isp (ideal, ε 50)'], ['m', 'M'], ['g', 'γ'], ['cs', 'c*'], ['kes', 'Mol kesri H₂O · O₂'], ['rho', 'ρ·Isp (N₂H₄ = 1)']],
      isaretler: [
        { no: 1, baslik: 'Elek paketi', metin: 'Peroksit, ince tel eleklerden oluşan katalizör paketinden geçerken H₂O₂ → H₂O + ½ O₂ ile ayrışır. Gümüş (ya da gümüş kaplı) elek kullanımı ders kitabı bilgisidir; bu çalışmada kaynaktan okunmadı.' },
        { no: 2, baslik: 'Su seyreltir', metin: 'Karışımdaki su ayrışmaz, yalnız buharlaşır ve ısınır: derişim düştükçe sıcaklık hızla düşer. Tam ayrışma ve donmuş genleşme varsayılır.' },
        { no: 3, baslik: 'Dolu ve içi boş çubuk', metin: `Dolu çubuklar ideal lüle hesabıdır (kayıpsız, ε 50); içi boş çubuklar görev analizlerinde kullanılan yayımlanmış değerlerdir (hidrazin sistemi ${yay.N2H4.IspVak} s, AF-M315E ${yay.AFM315E.IspVak} s, LMP-103S ${yay.LMP103S.IspVak} s — Cardiff, Mulkey & Bacha 2014; atlas kaydı). İkisi aynı temelde değildir.` },
      ],
      yontem: 'w H₂O₂(s) + (1−w) H₂O(s) → H₂O(g) + ½ O₂; ΔHf H₂O₂(s) = −187,78 kJ/mol, H₂O(s) = −285,83 kJ/mol (atlasın uret_yakit_verisi.py değerleri); enerji dengesi NASA Glenn polinomlarıyla, donmuş ideal lüle ε 50. Yeşil tek yakıtlıların termokimyası bu sayfada çözülmez: yalnız atlastaki yayın değerleri (Isp ve hidrazine göre yoğunluk oranı) gösterilir.',
      kaynak: `Peroksit: ${link('https://en.wikipedia.org/wiki/High-test_peroxide', 'Wikipedia "High-test peroxide"')} — "decomposes into a high-temperature mixture of steam and oxygen", sınıflar %85–87, %89,5–91, %98–99 (14.11.2026'da okundu). Yeşil tek yakıtlılar: ${link('https://ntrs.nasa.gov/citations/20140008870', 'Cardiff, Mulkey & Bacha 2014 (NTRS 20140008870)')} — roket_yakit_atlas/atlas-veri.mjs YAYIN kaydı. LMP-103S: "6% higher specific impulse and 30% higher impulse density than hydrazine" — ${WIKI_MONO}.`,
      denetim(kap) { kaydirici(kap, 'H₂O₂ derişimi (kütlece)', { anahtar: 'w', min: 85, max: 98, adim: 1, deger: w, bicim: (v) => `% ${sayi(v, 0)}` }, (v) => { w = v; B.yenidenCiz(); }); },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 20, sag: 20 }), dar = K.w < 620;
        const r = peroksit(w / 100), tt = durgun(B) ? 0.4 : t;
        /* sol: kesit */
        const sw = dar ? K.w : K.w * 0.4, Hc = dar ? 26 : 56, cy = K.y + (dar ? 62 : 96) + Hc, X = (f) => K.x + f * sw;
        const xa = X(0.06), xi = X(0.2), xb0 = X(0.23), xb1 = X(0.6), xp = X(0.68), xt = X(0.78), xe = X(0.97), rt = Hc / Math.sqrt(50);
        c.globalAlpha = 0.5;
        for (let i = 0; i < 40; i++) { const u = i / 40; c.fillStyle = sicaklikRengi(298 + (r.Tc - 298) * Math.min(1, u / 0.45)); c.fillRect(xb0 + (xb1 - xb0) * u, cy - Hc, (xb1 - xb0) / 40 + 0.6, 2 * Hc); }
        c.fillStyle = sicaklikRengi(r.Tc); c.fillRect(xb1, cy - Hc, xp - xb1, 2 * Hc);
        for (let i = 0; i < 12; i++) { const u = i / 12, rr = Hc + (rt - Hc) * u; c.fillRect(xp + (xt - xp) * u, cy - rr, (xt - xp) / 12 + 0.6, 2 * rr); }
        for (let i = 0; i < 16; i++) { const u = i / 16, rr = rt + (Hc - rt) * u, M = idealLule(r.Tc, r.M, r.gamma, 1.0001 + 49 * u * u).Me; c.fillStyle = sicaklikRengi(r.Tc / (1 + 0.5 * (r.gamma - 1) * M * M)); c.fillRect(xt + (xe - xt) * u, cy - rr, (xe - xt) / 16 + 0.6, 2 * rr); }
        c.globalAlpha = 1;
        c.strokeStyle = 'rgba(236,231,220,.6)'; c.lineWidth = 1.2; c.setLineDash([2, 2.5]);
        for (let i = 0; i <= 14; i++) { const xx = xb0 + (xb1 - xb0) * i / 14; c.beginPath(); c.moveTo(xx, cy - Hc); c.lineTo(xx, cy + Hc); c.stroke(); } c.setLineDash([]);
        taraliDolgu(c, dikdortgen(xi, cy - Hc - 5, xb0 - xi, 2 * Hc + 10));
        taraliDolgu(c, dikdortgen(xb0, cy - Hc - 5, xp - xb0, 5)); taraliDolgu(c, dikdortgen(xb0, cy + Hc, xp - xb0, 5));
        for (const s of [-1, 1]) taraliDolgu(c, cokgen([[xp, cy + s * Hc], [xt, cy + s * rt], [xe, cy + s * Hc], [xe, cy + s * (Hc + 5)], [xt, cy + s * (rt + 6)], [xp, cy + s * (Hc + 5)]]));
        c.fillStyle = '#5d6472'; c.fillRect(xa, cy - 4.5, xi - xa, 1.6); c.fillRect(xa, cy + 2.9, xi - xa, 1.6);
        for (let i = 0; i < 12; i++) { const ph = (tt * 0.3 + PARC[i][0]) % 1; c.fillStyle = rgb(hexRgb(R.k1), 0.9); c.beginPath(); c.arc(xa + (xb0 - xa) * ph, cy, 1.8, 0, 2 * Math.PI); c.fill(); }
        for (let i = 0; i < 70; i++) { const [a, bb, cc] = PARC[60 + i]; const u = ((tt * (0.18 + 0.1 * cc) + a) % 1) ** 0.65, xx = xb0 + (xe + 30 - xb0) * u; let rr = Hc; if (xx > xp && xx <= xt) rr = Hc + (rt - Hc) * (xx - xp) / (xt - xp); else if (xx > xt) rr = rt + (Hc - rt) * Math.min(1.2, (xx - xt) / (xe - xt)); c.fillStyle = 'rgba(255,255,255,.6)'; c.beginPath(); c.arc(xx, cy + (bb * 2 - 1) * rr * 0.85, 1.3, 0, 2 * Math.PI); c.fill(); }
        const eU = etiketSirasi(c, [
          { metin: dar ? 'H₂O₂' : 'H₂O₂ (sıvı)', capa: [(xa + xi) / 2, cy - 4] },
          { metin: 'enjektör', capa: [(xi + xb0) / 2, cy - Hc - 4] },
          { metin: dar ? 'elek paketi' : 'katalizör elek paketi', capa: [(xb0 + xb1) / 2, cy - Hc * 0.5] },
          { metin: 'buhar + O₂', capa: [(xb1 + xp) / 2, cy - Hc * 0.2] },
          { metin: dar ? 'lüle' : 'lüle ε = 50', capa: [(xt + xe) / 2, cy - Hc * 0.62] },
        ], { y: cy - Hc - 14, yon: -1, x0: K.x, x1: K.x + sw, maxSatir: 3 });
        const kt = dar ? { x: K.x, y: cy + Hc, w: 1, h: 16 } : kutu(c, [['H₂O', sayi(r.kesir.H2O, 3), RENK_U.H2O], ['O₂', sayi(r.kesir.O2, 3), RENK_U.O2], ['M', `${sayi(r.M, 2)} g/mol`], ['γ', sayi(r.gamma, 3)]], K.x, cy + Hc + 22, { baslik: `% ${sayi(w, 0)} · ürün mol kesri`, gen: dar ? 170 : 210 });
        /* sağ üst: Tc(w) */
        const gx = dar ? K.x + 46 : K.x + sw + 76, gw = K.x + K.w - gx - (dar ? 10 : 30);
        const y1 = dar ? kt.y + kt.h + 34 : K.y + 26, hTop = dar ? 70 : K.h * 0.34;
        const P1 = { x: gx, y: y1, w: gw, h: hTop };
        const G1 = grafik(c, P1, { x0: 80, x1: 100, y0: 600, y1: 1400, xTik: [[80, '80'], [85, '85'], [90, '90'], [95, '95'], [100, '100']], yTik: [[600, '600'], [1000, binlik(1000)], [1400, binlik(1400)]], xAd: 'H₂O₂ derişimi (kütlece %)', yAd: 'ayrışma sıcaklığı (K)' });
        const pts = []; for (let v = 80; v <= 100.001; v += 0.5) pts.push([G1.X(v), G1.Y(peroksit(v / 100).Tc)]);
        egri(c, pts, { renk: R.k6, kalin: 2.2 });
        for (const q of Object.values(T)) nokta(c, G1.X(q.kutle_kesri * 100), G1.Y(q.Tc_K), 3.4, R.zemin, { kontur: R.murekkep, kenar: 1.2 });
        imlec(c, G1.X(w), P1.y, P1.y + P1.h); nokta(c, G1.X(w), G1.Y(r.Tc), 4.5, R.vurgu);
        yaz(c, `${binlik(r.Tc)} K`, P1.x + P1.w, P1.y - 10, { boy: 12, mono: true, renk: R.vurgu, hiza: 'right', hale: false });
        /* sağ alt: Isp çubukları (sıfırdan) */
        const satir = [
          ['N₂H₄ · x = 0,5', hz.isp, true], ['N₂H₄ · sistem', yay.N2H4.IspVak, false], [`H₂O₂ % ${sayi(w, 0)}`, r.isp, true, true],
          ['AF-M315E', yay.AFM315E.IspVak, false], ['LMP-103S', yay.LMP103S.IspVak, false],
        ];
        const by = P1.y + P1.h + (dar ? 62 : 84), bh = Math.max(17, Math.min(26, (K.y + K.h - by - 6) / satir.length)), ad = dar ? 104 : 128, bw = gw - ad + 46 - 62;
        const bx = gx - 46 + ad;
        yaz(c, 'vakum Isp (s) · dolu: ideal hesap, içi boş: yayın', gx - 46, by - 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        satir.forEach(([ad2, v, hesapMi, vurgu], i) => {
          const yy = by + i * bh, ww = bw * v / 300, hh = Math.max(8, bh - 8);
          yaz(c, ad2, gx - 46, yy + hh / 2 + 4, { boy: 12, mono: true, renk: vurgu ? R.vurgu : R.murekkep, hale: false });
          if (hesapMi) { c.fillStyle = rgb(hexRgb(vurgu ? R.vurgu : R.k6), 0.85); c.fillRect(bx, yy, ww, hh); } else { c.strokeStyle = R.k6; c.lineWidth = 1.5; c.strokeRect(bx + 0.75, yy + 0.75, ww - 1.5, hh - 1.5); }
          yaz(c, sayi(v, 0), bx + ww + 6, yy + hh / 2 + 4, { boy: 12, mono: true, hale: false });
        });
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(bx - 0.5, by - 4); c.lineTo(bx - 0.5, by + satir.length * bh); c.stroke();
        const rhoIsp = (SIVI.H2O2.rho * r.isp) / (SIVI.N2H4.rho * hz.isp);
        B.buyuk(`${binlik(r.Tc)} K`);
        B.olc('w', `% ${sayi(w, 0)}`); B.olc('isp', `${sayi(r.isp, 1)} s`); B.olc('m', `${sayi(r.M, 2)} g/mol`); B.olc('g', sayi(r.gamma, 3)); B.olc('cs', `${binlik(r.cstar)} m/s`);
        B.olc('kes', `${sayi(r.kesir.H2O, 3)} · ${sayi(r.kesir.O2, 3)}`); B.olc('rho', sayi(rhoIsp, 2));
        B.isaret([
          dar ? { no: 1, metin: '', capa: [xb0 + (xb1 - xb0) * 0.3, cy], yer: [0, 0] } : { no: 1, metin: 'elek paketi', capa: [xb0 + (xb1 - xb0) * 0.3, cy + Hc * 0.6], yer: [60, Hc + 46] },
          dar ? { no: 2, metin: '', capa: [G1.X(86), G1.Y(peroksit(0.86).Tc)], yer: [-4, -24] } : { no: 2, metin: 'su seyreltir: Tc düşer', capa: [G1.X(86), G1.Y(peroksit(0.86).Tc)], yer: [-30, -40] },
          dar ? { no: 3, metin: '', capa: [bx + bw * 0.4, by + 3 * bh + 5], yer: [0, 0] } : { no: 3, metin: 'yayın değeri', capa: [bx + bw * yay.LMP103S.IspVak / 300 * 0.6, by + 4 * bh + Math.max(8, bh - 8)], yer: [0, 36] },
        ], [...eU, kt]);
        void olc; void bant;
      },
    };
  },

  /* ═════════════ 4 · Blowdown ═════════════ */
  blowdown(B) {
    let dolum = urlSayi(B, 'dolum', 75, 50, 85), p0 = urlSayi(B, 'p0', 2.2, 1.5, 3.0), n = Number(urlSecim(B, 'n', '1', ['1', '1.2', '1.4', '1.67']));
    const Vt = 0.05, rho = SIVI.N2H4.rho, r = hidrazin(0.5, 50), F0 = 22, ORAN = 0.68;       // 50 L tank, tasarım: pc₀ = 0,68·p₀ (besleme kaybı payı temsilî)
    let onb = null;
    const hesap = () => {
      const k = `${dolum}|${p0}|${n}`; if (onb?.k === k) return onb;
      const pc0 = ORAN * p0 * 1e6, b = boyut(F0, pc0, r), Kb = beslemeK(p0 * 1e6, pc0, rho, b.At, r.cstar);
      return (onb = { k, b, ...blowdown({ Vt, dolum: dolum / 100, p0: p0 * 1e6, n, rho, K: Kb, At: b.At, cstar: r.cstar, cf: r.cf }) });
    };
    const h0 = hesap(), s0 = h0.iz[h0.iz.length - 1];
    return {
      anaFikir: `Blowdown sistemde tank basıncı boşaldıkça düşer: %${sayi(dolum, 0)} dolu tankta ${sayi(p0, 1)} MPa'dan ${sayi(s0.pt / 1e6, 2)} MPa'ya iner, itki ${sayi(h0.iz[0].F, 0)} N'dan ${sayi(s0.F, 1)} N'a düşer — ideal vakum Isp ise oda basıncından bağımsız kalır.`,
      ozet: 'Solda tank: basınçlandırıcı gaz (üstte) genleşerek hidrazini diyaframın altından iticiye iter; regülatör yoktur. Sağda zamana karşı tank ve oda basıncı ile itki. İmleç boşalmayı tarar.',
      buyukAd: 'İmleçte itki',
      olculer: [['pt', 'Tank / oda basıncı', true], ['or', 'Blowdown oranı p₀/p_son'], ['I', 'Toplam itki (impuls)'], ['mp', 'Hidrazin kütlesi'], ['sure', 'Toplam yanma süresi'], ['mdot', 'Debi (imleçte)'], ['isp', 'Vakum Isp (ideal, sabit)']],
      isaretler: [
        { no: 1, baslik: 'Gaz politropik genleşir', metin: 'Sabit kütleli basınçlandırıcı gaz p·Vⁿ = sabit izler: yavaş boşalmada duvarla ısı alışverişi sürdüğü için n ≈ 1 (izotermal), hızlı boşalmada n → γ (adyabatik; He 1,67, N₂ 1,4). Son basınç p₀·(1 − dolum)ⁿ.' },
        { no: 2, baslik: 'İtki basıncı izler', metin: 'Besleme kaybı ṁ = K·√(ρ·(p_tank − pc)) ile lüle debisi ṁ = pc·A_t/c* dengelenir; itki F = C_F·pc·A_t oda basıncıyla orantılı düşer. Yörünge manevraları bu yüzden ömür sonunda uzar.' },
        { no: 3, baslik: 'Isp neden sabit görünüyor', metin: 'İdeal donmuş modelde c* ve vakum C_F oda basıncına bağlı değildir. Gerçek iticide düşük basınç ve debide ısı kaybı payı ve ayrışma kesri değişir, Isp bir miktar düşer — bu sayfada modellenmedi.' },
      ],
      yontem: `Tank ${Vt * 1000} L (temsilî), hidrazin ρ = ${binlik(rho)} kg/m³ (atlas SIVI kaydı; el kitabı değeri). İtici x = 0,5, ε = 50; tasarım noktası: başlangıçta ${F0} N ve pc₀ = ${sayi(ORAN, 2)}·p₀ (besleme kaybı payı temsilî). Zaman tümlevi RK4 (itici kütlesi durum değişkeni); politropik kapalı biçim p = p₀·(V_g0/V_g)ⁿ denetim.mjs'te sayısal tümlevle karşılaştırılır.`,
      kaynak: `Blowdown ve politropik gaz genleşmesi standart bağıntılardır (Sutton & Biblarz, besleme sistemleri bölümü; bu çalışmada açılmadı). Termokimya ve lüle: bu sayfanın modeli (tek-model.mjs). Tank hacmi, besleme kaybı payı ve tasarım itkisi temsilî değerlerdir.`,
      denetim(kap) {
        kaydirici(kap, 'Başlangıç dolum oranı', { anahtar: 'dolum', min: 50, max: 85, adim: 1, deger: dolum, bicim: (v) => `% ${sayi(v, 0)}` }, (v) => { dolum = v; B.yenidenCiz(); });
        kaydirici(kap, 'Başlangıç tank basıncı p₀', { anahtar: 'p0', min: 1.5, max: 3.0, adim: 0.1, deger: p0, bicim: (v) => `${sayi(v, 1)} MPa` }, (v) => { p0 = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Gaz genleşmesi (p·Vⁿ)', [['1', 'n = 1,00 izotermal'], ['1.2', 'n = 1,20 ara'], ['1.4', 'n = 1,40 adyabatik N₂'], ['1.67', 'n = 1,67 adyabatik He']], String(n), (v) => { n = Number(v); urlYaz('n', v); B.yenidenCiz(); });
      },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 20, sag: 20 }), dar = K.w < 620;
        const H = hesap(), iz = H.iz, u = faz(B, t, 14, 0.45), tS = u * H.sure;
        let i = 0; while (i < iz.length - 2 && iz[i + 1].t < tS) i++;
        const a = iz[i], bb = iz[i + 1], f = clamp((tS - a.t) / Math.max(1e-9, bb.t - a.t), 0, 1), L = (k) => a[k] + (bb[k] - a[k]) * f;
        const cur = { pt: L('pt'), pc: L('pc'), F: L('F'), mdot: L('mdot'), mp: L('mp') };
        /* sol: tank */
        const sw = dar ? K.w * 0.3 : K.w * 0.26, tw = Math.min(sw * 0.62, dar ? 62 : 130), thh = dar ? Math.min(K.h * 0.5, 170) : Math.min(K.h * 0.66, 360);
        const tx = K.x + (dar ? 6 : 30), ty = K.y + (dar ? 40 : 50), rr = tw / 2, doluluk = cur.mp / (rho * Vt), sy = ty + thh * (1 - doluluk);
        c.save(); c.beginPath(); c.roundRect(tx, ty, tw, thh, rr); c.clip();
        c.fillStyle = 'rgba(181,229,199,.22)'; c.fillRect(tx, ty, tw, thh);
        c.fillStyle = rgb(hexRgb('#edca68'), 0.55); c.fillRect(tx, sy, tw, ty + thh - sy);
        c.restore();
        c.strokeStyle = '#8c919b'; c.lineWidth = 2; c.beginPath(); c.roundRect(tx, ty, tw, thh, rr); c.stroke();
        c.strokeStyle = '#ECE7DC'; c.lineWidth = 2; c.beginPath(); c.moveTo(tx + 2, sy); c.quadraticCurveTo(tx + tw / 2, sy + 10, tx + tw - 2, sy); c.stroke();      // diyafram
        const tt = durgun(B) ? 0.3 : t;
        for (let k = 0; k < 28; k++) { const [q1, q2] = PARC[k]; const gy = ty + 6 + q2 * Math.max(4, sy - ty - 12), gx2 = tx + 6 + q1 * (tw - 12) + 3 * Math.sin(tt * 2 + k); if (gy < sy - 3) { c.fillStyle = 'rgba(181,229,199,.8)'; c.fillRect(gx2, gy, 2, 2); } }
        const bxm = tx + tw / 2, by0 = ty + thh, by1 = by0 + (dar ? 26 : 40);
        c.strokeStyle = '#5d6472'; c.lineWidth = 3; c.beginPath(); c.moveTo(bxm, by0); c.lineTo(bxm, by1); c.stroke();
        taraliDolgu(c, cokgen([[bxm - 9, by1], [bxm + 9, by1], [bxm + 9, by1 + 14], [bxm + 3, by1 + 20], [bxm + 13, by1 + 38], [bxm - 13, by1 + 38], [bxm - 3, by1 + 20], [bxm - 9, by1 + 14]]));
        for (let k = 0; k < 10; k++) { const ph = (tt * 0.9 + k / 10) % 1; c.fillStyle = `rgba(255,255,255,${0.6 * (1 - ph) * clamp(cur.F / H.iz[0].F, 0.2, 1)})`; c.beginPath(); c.arc(bxm + (PARC[k][0] - 0.5) * 22 * ph, by1 + 40 + ph * 26, 1.6, 0, 2 * Math.PI); c.fill(); }
        const ex = tx + tw + 10;
        yaz(c, 'gaz', ex, ty + 18, { boy: 13, kalin: 500, renk: '#b5e5c7' }); yaz(c, `${sayi(cur.pt / 1e6, 2)} MPa`, ex, ty + 36, { boy: 12, mono: true, renk: R.soluk });
        if (!dar) { yaz(c, 'diyafram', ex, sy + 4, { boy: 12, mono: true, renk: R.soluk }); }
        yaz(c, 'N₂H₄', ex, Math.min(by0 - 26, Math.max(sy + 26, ty + 62)), { boy: 13, kalin: 500, renk: '#edca68' }); yaz(c, `${sayi(cur.mp, 1)} kg`, ex, Math.min(by0 - 8, Math.max(sy + 44, ty + 80)), { boy: 12, mono: true, renk: R.soluk });
        yaz(c, 'itici', bxm + 20, by1 + 30, { boy: 12, mono: true, renk: R.soluk });
        /* sağ: iki panel */
        const gx = K.x + (dar ? sw + 62 : sw + 110), gw = K.x + K.w - gx - (dar ? 44 : 110), ph2 = (K.h - 26 - 62 - 40) / 2;
        const dk = H.sure / 60, P1 = { x: gx, y: K.y + 26, w: gw, h: ph2 }, P2 = { x: gx, y: K.y + 26 + ph2 + 62, w: gw, h: ph2 };
        const xt = guzelTikler(0, dk, 4).tik.filter(([v]) => v <= dk);
        const pm = Math.ceil(p0), G1 = grafik(c, P1, { x0: 0, x1: dk, y0: 0, y1: pm, xTik: dar ? xt.filter((_, q) => q % 2 === 0) : xt, yTik: Array.from({ length: pm + 1 }, (_, q) => [q, String(q)]), yAd: 'basınç (MPa)' });
        egri(c, iz.map((q) => [G1.X(q.t / 60), G1.Y(q.pt / 1e6)]), { renk: '#b5e5c7', kalin: 2.2 });
        egri(c, iz.map((q) => [G1.X(q.t / 60), G1.Y(q.pc / 1e6)]), { renk: R.k2, kalin: 2.2 });
        const sn = iz[iz.length - 1];
        etiketleriDiz(c, [{ x: G1.X(dk) + 6, y: G1.Y(sn.pt / 1e6), metin: dar ? 'tank' : 'tank p', renk: '#b5e5c7' }, { x: G1.X(dk) + 6, y: G1.Y(sn.pc / 1e6), metin: dar ? 'oda' : 'oda pc', renk: R.k2 }], { boy: 12, aralik: 15 });
        const fm = Math.ceil(iz[0].F / 5) * 5, G2 = grafik(c, P2, { x0: 0, x1: dk, y0: 0, y1: fm, xTik: dar ? xt.filter((_, q) => q % 2 === 0) : xt, yTik: [[0, '0'], [fm / 2, sayi(fm / 2, fm % 2 ? 1 : 0)], [fm, String(fm)]], xAd: 'zaman (dk)', yAd: 'itki (N)' });
        egri(c, iz.map((q) => [G2.X(q.t / 60), G2.Y(q.F)]), { renk: R.k6, kalin: 2.4 });
        imlec(c, G1.X(tS / 60), P1.y, P1.y + P1.h); imlec(c, G2.X(tS / 60), P2.y, P2.y + P2.h);
        nokta(c, G1.X(tS / 60), G1.Y(cur.pt / 1e6), 4, '#b5e5c7'); nokta(c, G1.X(tS / 60), G1.Y(cur.pc / 1e6), 4, R.k2); nokta(c, G2.X(tS / 60), G2.Y(cur.F), 4.5, R.vurgu);
        yaz(c, `${sayi(cur.F, 1)} N`, P2.x + P2.w, P2.y - 10, { boy: 12, mono: true, renk: R.vurgu, hiza: 'right', hale: false });
        B.buyuk(`${sayi(cur.F, 1)} N`);
        B.olc('pt', `${sayi(cur.pt / 1e6, 2)} / ${sayi(cur.pc / 1e6, 2)} MPa`); B.olc('or', `${sayi(p0 * 1e6 / sn.pt, 2)} : 1`); B.olc('I', `${sayi(H.I / 1000, 1)} kN·s`); B.olc('mp', `${sayi(H.mp0, 1)} kg`);
        B.olc('sure', `${sayi(dk, 0)} dk`); B.olc('mdot', `${sayi(cur.mdot * 1000, 2)} g/s`); B.olc('isp', `${sayi(r.isp, 1)} s`);
        B.isaret([
          { no: 1, metin: dar ? 'p·Vⁿ' : `p·Vⁿ = sabit, n = ${sayi(n, 2)}`, capa: [G1.X(dk * 0.3), G1.Y(iz[Math.round(iz.length * 0.3)].pt / 1e6)], yer: [60, -30] },
          { no: 2, metin: dar ? 'itki düşer' : 'itki basınçla düşer', capa: [G2.X(dk * 0.6), G2.Y(iz[Math.round(iz.length * 0.6)].F)], yer: [40, -34] },
        ]);
      },
    };
  },

  /* ═════════════ 5 · Darbe modu ve itki biti ═════════════ */
  darbe(B) {
    let tA = urlSayi(B, 'ton', 20, 5, 200), Ls = urlSayi(B, 'Ls', 0.5, 0.2, 2), F = urlSayi(B, 'F', 22, 1, 100);
    const r = hidrazin(0.5, 50), TMIN = 10;          // en kısa vana darbesi 10 ms: temsilî
    const tau0 = odaTau(0.5, r);
    return {
      anaFikir: `Darbe modunda itki, oda dolup boşaldıkça üstel yükselir ve söner: L* = 0,5 m için zaman sabiti ${sayi(tau0 * 1000, 2)} ms. Birinci derece modelde itki biti yalnız F·t_açık'tır — ${F} N ve 20 ms vana darbesi ${sayi(darbeBiti(0.02, F) * 1000, 0)} mN·s verir.`,
      ozet: 'Üstte vana komutu (açık/kapalı), altta itki izi. Kesik dikdörtgen ideal darbe F·t_açık; dolu alan gerçek iz. Yükselişte eksik kalan alan, vana kapandıktan sonraki kuyrukla aynıdır. İmleç darbeyi tarar.',
      buyukAd: 'İtki biti I = F·t_açık',
      olculer: [['tau', 'Oda zaman sabiti τ', true], ['tepe', 'Ulaşılan tepe itki'], ['mer', 'Darbe ağırlık merkezi'], ['imin', `En küçük itki biti (${TMIN} ms)`], ['mp', 'Darbe başına itici'], ['ls', 'L* (oda hacmi / boğaz alanı)']],
      isaretler: [
        { no: 1, baslik: 'Yükseliş', metin: 'Vana açılınca oda basıncı pc(t) = pc·(1 − e^(−t/τ)) ile dolar; τ = L*·c*/(R·Tc). Küçük oda (küçük L*) hızlı yanıt demektir, ama ayrışma için kalış süresi de kısalır.' },
        { no: 2, baslik: 'Kuyruk', metin: 'Vana kapanınca odadaki gaz e^(−t/τ) ile boşalır. Kuyruğun alanı yükselişte eksik kalan alana eşittir; bu yüzden toplam itki biti F·t_açık olur (denetim.mjs sayısal tümlevle karşılaştırır).' },
        { no: 3, baslik: 'En küçük itki biti', metin: `Yönelim denetiminin inceliğini vananın açabildiği en kısa darbe belirler: I_min = F·t_min. Buradaki ${TMIN} ms temsilî bir vana süresidir; vana ile enjektör arasındaki sıvı hacmi (damlama hacmi), soğuk yatak ve ısıl geçişler gerçek biti büyütür — modellenmedi.` },
      ],
      yontem: 'Oda kütle dengesi V/(R·Tc)·dpc/dt = ṁ_giriş − pc·A_t/c* → birinci derece, τ = V·c*/(R·Tc·A_t) = L*·c*/(R·Tc). Vana anında açılıp kapanır, ṁ_giriş basamaktır, gaz sıcaklığı sabittir (x = 0,5, ε = 50). İtki F(t) = C_F·pc(t)·A_t.',
      kaynak: 'Oda dolum zaman sabiti standart toplu parametre modelidir (Sutton & Biblarz; bu çalışmada açılmadı). L*, vana süresi ve itki temsilî değerlerdir; termokimya bu sayfanın modeli.',
      denetim(kap) {
        kaydirici(kap, 'Vana açık süresi', { anahtar: 'ton', min: 5, max: 200, adim: 5, deger: tA, bicim: (v) => `${sayi(v, 0)} ms` }, (v) => { tA = v; B.yenidenCiz(); });
        kaydirici(kap, 'Karakteristik oda boyu L*', { anahtar: 'Ls', min: 0.2, max: 2, adim: 0.1, deger: Ls, bicim: (v) => `${sayi(v, 1)} m` }, (v) => { Ls = v; B.yenidenCiz(); });
        kaydirici(kap, 'Kararlı itki F', { anahtar: 'F', min: 1, max: 100, adim: 1, deger: F, bicim: (v) => `${sayi(v, 0)} N` }, (v) => { F = v; B.yenidenCiz(); });
      },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 20, sag: 20 }), dar = K.w < 620;
        const tau = odaTau(Ls, r), ta = tA / 1000, T = ta + Math.max(8 * tau, ta * 0.5), u = faz(B, t, 10, 0.62), ts = u * T;
        const gx = K.x + 52, gw = K.w - 52 - (dar ? 8 : 250), vy = K.y + 30, vh = 34;
        const X = (s) => gx + gw * s / T;
        /* vana komutu */
        yaz(c, 'vana komutu', gx, vy - 10, { boy: 12, mono: true, renk: R.soluk, hale: false });
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(gx, vy + vh + 0.5); c.lineTo(gx + gw, vy + vh + 0.5); c.stroke();
        c.fillStyle = rgb(hexRgb('#c98ac6'), 0.35); c.fillRect(X(0), vy, X(ta) - X(0), vh);
        egri(c, [[X(0), vy + vh], [X(0), vy], [X(ta), vy], [X(ta), vy + vh], [X(T), vy + vh]], { renk: '#c98ac6', kalin: 2 });
        yaz(c, 'açık', X(0) + 6, vy + 22, { boy: 12, mono: true, renk: '#ECE7DC', hale: false }); if (X(T) - X(ta) > 60) yaz(c, 'kapalı', X(ta) + 8, vy + 22, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* itki izi */
        const P = { x: gx, y: vy + vh + 54, w: gw, h: K.y + K.h - (vy + vh + 54) - 40 };
        const fm = F * 1.15, tms = T * 1000;
        const adim = tms > 400 ? 100 : tms > 160 ? 50 : tms > 80 ? 20 : tms > 40 ? 10 : 5, xt = []; for (let v = 0; v <= tms + 1e-9; v += adim) xt.push([v / 1000, String(v)]);
        const G = grafik(c, P, { x0: 0, x1: T, y0: 0, y1: fm, xTik: dar ? xt.filter((_, q) => q % 2 === 0) : xt, yTik: [[0, '0'], [F / 2, sayi(F / 2, F % 2 ? 1 : 0)], [F, sayi(F, 0)]], xAd: 'zaman (ms)', yAd: 'itki (N)' });
        const pts = []; for (let q = 0; q <= 240; q++) { const s = T * q / 240; pts.push([G.X(s), G.Y(darbeItki(s, ta, tau, F))]); }
        bant(c, pts, pts.map(([xx]) => [xx, G.Y(0)]), R.k6, 0.22);
        egri(c, [[G.X(0), G.Y(0)], [G.X(0), G.Y(F)], [G.X(ta), G.Y(F)], [G.X(ta), G.Y(0)]], { renk: R.soluk, kalin: 1.2, kesik: [5, 4] });
        egri(c, pts, { renk: R.k6, kalin: 2.4 });
        const Fs = darbeItki(ts, ta, tau, F);
        imlec(c, G.X(ts), vy, P.y + P.h); nokta(c, G.X(ts), G.Y(Fs), 4.5, R.vurgu);
        const tepe = F * (1 - Math.exp(-ta / tau)), I = darbeBiti(ta, F), mp = I / (G0 * r.isp);
        let kt = null;
        if (!dar) kt = kutu(c, [['τ', `${sayi(tau * 1000, 2)} ms`], ['tepe', `${sayi(tepe, 1)} N`], ['I = F·t', `${sayi(I * 1000, 0)} mN·s`], ['I_min', `${sayi(darbeBiti(TMIN / 1000, F) * 1000, 0)} mN·s`], ['itici', `${sayi(mp * 1e6, 1)} mg`]], K.x + K.w, P.y, { sag: true, baslik: `t_açık ${sayi(tA, 0)} ms · L* ${sayi(Ls, 1)} m`, gen: 220 });
        B.buyuk(`${sayi(I * 1000, 0)} mN·s`);
        B.olc('tau', `${sayi(tau * 1000, 2)} ms`); B.olc('tepe', `${sayi(tepe, 1)} N (% ${sayi(100 * tepe / F, 0)})`); B.olc('mer', `${sayi(darbeMerkez(ta, tau) * 1000, 1)} ms`);
        B.olc('imin', `${sayi(darbeBiti(TMIN / 1000, F) * 1000, 0)} mN·s`); B.olc('mp', `${sayi(mp * 1e6, 1)} mg`); B.olc('ls', `${sayi(Ls, 1)} m`);
        const tk = ta + tau;
        B.isaret([
          { no: 1, metin: dar ? 'yükseliş' : 'yükseliş: 1 − e^(−t/τ)', capa: [G.X(Math.min(tau, ta * 0.5)), G.Y(darbeItki(Math.min(tau, ta * 0.5), ta, tau, F))], yer: [dar ? 60 : 110, 30] },
          { no: 2, metin: dar ? 'kuyruk' : 'kuyruk = yükseliş açığı', capa: [G.X(tk), G.Y(darbeItki(tk, ta, tau, F))], yer: [dar ? 40 : 110, -34] },
          ...(dar ? [] : [{ no: 3, metin: 'ideal darbe F·t_açık', capa: [G.X(ta * 0.7), G.Y(F)], yer: [20, -30] }]),
        ], kt ? [kt] : []);
      },
    };
  },
};
