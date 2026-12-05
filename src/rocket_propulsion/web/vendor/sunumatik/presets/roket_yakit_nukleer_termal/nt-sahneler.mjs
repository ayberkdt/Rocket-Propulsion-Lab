/* nt-sahneler.mjs — Nükleer termal roket sayfasının 2B tuval sahneleri. Hesap nt-model.mjs (saf; denetim.mjs sınar).
   Kabuk: ../roket_yakit_atlas/ry-sayfa.mjs (salt okunur). Kimyasal karşılaştırma atlasın yakit-verisi.json tablosundan. */

import { GAZLAR, motor, ispHesap, cikisM, eksenelProfil, gucSekli, tepeYeriKapali, ortTepe, tamburPayi, tsiolkovsky, kutleOrani, iticiKesri, PROGRAM, ITKI_AGIRLIK, G0 } from './nt-model.mjs';
import { urlSayi, urlSecim, urlYaz, kaydirici, etiketSirasi, taraliDolgu, dikdortgen, cokgen, renkCubugu } from '../roket_yakit_tek_yakit/ek-cizim.mjs';
import { IKILI, araDeger } from '../roket_yakit_atlas/atlas-veri.mjs';
import { sicaklikRengi } from '../roket_motor_ortak/renk.mjs';
import { mulberry32 } from '../core/lab-three.mjs';
import { R, clamp, sayi, binlik, link, tuval, alan, faz, yaz, kutu, grafik, egri, bant, nokta, imlec, secimKutusu, etiketleriDiz, guzelTikler, rgb, hexRgb } from '../roket_yakit_atlas/ry-cizim.mjs';

let KIM = null;      // kimyasal LOX/LH₂ karşılaştırma noktası (atlas tablosu, referans O/F)
async function veri() {
  if (KIM) return KIM;
  const r = await fetch(new URL('../roket_yakit_atlas/veri/yakit-verisi.json', import.meta.url));
  if (!r.ok) throw new Error(`yakit-verisi.json okunamadı (${r.status})`);
  const v = await r.json(), s = IKILI.find((x) => x.id === 'LOX_LH2'), n = v.taramalar.LOX_LH2.noktalar;
  return (KIM = { of: s.refOF, isp: araDeger(n, s.refOF, 'Isp_vak_s'), Tc: araDeger(n, s.refOF, 'Tc_K'), M: araDeger(n, s.refOF, 'M_g_mol'), eps: v.kosul.eps_vak });
}
const rnd = mulberry32(23);
const PARC = Array.from({ length: 260 }, () => [rnd(), rnd(), rnd()]);
const durgun = (B) => (B.azalt || B.disa) && !B.q.has('t');
const WIKI_N = link('https://en.wikipedia.org/wiki/NERVA', 'Wikipedia "NERVA"'), WIKI_R = link('https://en.wikipedia.org/wiki/Project_Rover', 'Wikipedia "Project Rover"'), WIKI_T = link('https://en.wikipedia.org/wiki/Nuclear_thermal_rocket', 'Wikipedia "Nuclear thermal rocket"');
const KAYNAK = `Program sayıları: ${WIKI_N} (XE Prime: 1 137 MW, 2 272 K, 3 861 kPa, 246 663 N, vakum Isp 841 s, 18 144 kg) ve ${WIKI_R} (Phoebus 2A 4 082 MW, 2 256 K, 118,8 kg/s; Pewee 503 MW, oda 2 750 K, 901 s, 402 yakıt + 132 destek elemanı, 9 kontrol tamburu, 20 cm berilyum reflektör, NbC/ZrC kaplama; Kiwi B'de eleman başına 7 kanal) — 14.11.2026'da okundu. Hidrojen entalpisi: NASA Glenn polinomları ve CEA sıvı hidrojen reaktan kaydı (D:\\Rocket Propulsion Lab verisinden kopyalandı). Lüle bağıntıları roket_motor_ortak/fizik.mjs.`;
const DURUST = 'Bu sayfa nötronik çözmez: kritiklik, tambur reaktivite değeri, radyasyon alanı ve kalkanlama hesaplanmaz; tambur–reaktivite ilişkisi nitelikseldir.';

/* sayfa durumu: sahneler arasında ortak (URL ile eşlenir) */
let D = null;
function durum(B) {
  if (D) return D;
  return (D = { P: urlSayi(B, 'P', 1137, 100, 5000), Tc: urlSayi(B, 'Tc', 2272, 1500, 3200), pc: urlSayi(B, 'pc', 3.86, 1, 7), eps: urlSayi(B, 'eps', 100, 20, 300), gaz: urlSecim(B, 'gaz', 'H2', Object.keys(GAZLAR)),
    aci: urlSayi(B, 'aci', 90, 0, 180), kanal: urlSecim(B, 'kanal', '19', ['7', '19']), LeL: urlSayi(B, 'LeL', 1.15, 1, 1.6), film: urlSayi(B, 'film', 300, 100, 800), oran: urlSayi(B, 'oran', 3, 1.5, 8) });
}
const hesap = () => motor({ P: D.P * 1e6, Tc: D.Tc, pc: D.pc * 1e6, eps: D.eps, gaz: D.gaz });
const TGIR = 300;      // çekirdek giriş sıcaklığı: varsayım (lüle ve reflektör soğutmasından sonra)

/* ortak kaydırıcılar */
const kayP = (kap, B, o = {}) => kaydirici(kap, 'Reaktör ısıl gücü', { anahtar: 'P', min: 100, max: 5000, adim: 1, deger: D.P, bicim: (v) => `${binlik(v)} MW`, ...o }, (v) => { D.P = v; B.yenidenCiz(); });
const kayTc = (kap, B, o = {}) => kaydirici(kap, 'Çıkış gaz sıcaklığı Tc', { anahtar: 'Tc', min: 1500, max: 3200, adim: 1, deger: D.Tc, bicim: (v) => `${binlik(v)} K`, ...o }, (v) => { D.Tc = v; B.yenidenCiz(); });
const kayPc = (kap, B, o = {}) => kaydirici(kap, 'Oda basıncı', { anahtar: 'pc', min: 1, max: 7, adim: 0.01, deger: D.pc, bicim: (v) => `${sayi(v, 2)} MPa`, ...o }, (v) => { D.pc = v; B.yenidenCiz(); });
const kayEps = (kap, B, o = {}) => kaydirici(kap, 'Lüle genişleme oranı ε', { anahtar: 'eps', min: 20, max: 300, adim: 5, deger: D.eps, bicim: (v) => sayi(v, 0), ...o }, (v) => { D.eps = v; B.yenidenCiz(); });
function secGaz(kap, B, katla = false) {
  const s = secimKutusu(kap, 'İtici gaz', Object.entries(GAZLAR).map(([k, g]) => [k, `${g.ad} · M ${sayi(cikisM(g), 1)} g/mol`]), D.gaz, (v) => { D.gaz = v; urlYaz('gaz', v); B.yenidenCiz(); });
  if (katla) s.parentElement.dataset.katla = '1'; return s;
}

export async function sahneYap(id, B) { await veri(); durum(B); return SAHNELER[id](B); }

/** Altıgen yol (düz tepe: köşeler sağda/solda). */
function altigen(c, x, y, a, don = 0) { c.beginPath(); for (let k = 0; k < 6; k++) { const th = don + k * Math.PI / 3; c[k ? 'lineTo' : 'moveTo'](x + a * Math.cos(th), y + a * Math.sin(th)); } c.closePath(); }
let KAFES = null;
function kafes() {       // birim çekirdek yarıçapında altıgen kafes: ≈ 534 hücre (Pewee: 402 yakıt + 132 destek elemanı)
  if (KAFES) return KAFES;
  const a = Math.sqrt(Math.PI / (534 * 1.5 * Math.sqrt(3))), out = [];
  for (let q = -40; q <= 40; q++) for (let r = -40; r <= 40; r++) { const x = a * 1.5 * q, y = a * Math.sqrt(3) * (r + q / 2); if (Math.hypot(x, y) < 1 - a * 0.6) out.push({ x, y, destek: (((q - r) % 4) + 4) % 4 === 0 && ((q + 40) % 2 === 0) }); }
  return (KAFES = { a, h: out });
}

const SAHNELER = {
  /* ═════════════ 1 · Boyuna kesit ve akış ═════════════ */
  kesit(B) {
    const m0 = hesap();
    let sl = {};
    return {
      anaFikir: `Nükleer termal rokette yanma yoktur: reaktör hidrojeni ${binlik(D.Tc)} K'e ısıtır ve hafif gaz (M = 2) lüleden atılır — ${binlik(D.P)} MW ile ${sayi(m0.mdot, 1)} kg/s hidrojen, ideal vakum Isp ${sayi(m0.isp, 0)} s ve ${sayi(m0.F / 1000, 0)} kN itki.`,
      ozet: 'Boyuna kesit: sıvı hidrojen pompadan çıkar, lüle duvarını ve berilyum reflektörü soğutarak ısınır, türbini çevirir ve çekirdeğe girer; yakıt elemanlarının kanallarında çıkış sıcaklığına ulaşır. Renk gaz sıcaklığıdır (logaritmik ölçek). Çekirdek içi sıcaklık kosinüs güç dağılımından hesaplanır; soğutma devresindeki ara sıcaklıklar temsilîdir.',
      buyukAd: 'Vakum Isp (ideal)',
      olculer: [['mdot', 'Hidrojen debisi ṁ = P/Δh', true], ['F', 'İtki F = ṁ·g₀·Isp'], ['dh', 'Entalpi artışı Δh'], ['cs', 'c*'], ['cf', 'C_F (vakum)'], ['g', 'γ (çıkış gazı)'], ['dt', 'Boğaz / çıkış çapı'], ['jet', 'Jet gücü / reaktör gücü']],
      isaretler: [
        { no: 1, baslik: 'Genleştirici çevrim', metin: 'Pompadan çıkan soğuk hidrojen önce lüle duvarını ve reflektörü soğutur; aldığı ısıyla türbini çevirir, sonra çekirdeğe girer. Ayrı bir gaz üreteci yoktur. (NERVA XE sıcak gaz sızdırmalı çevrim kullanmıştır; burada gösterilen genleştirici düzen sonraki tasarımların ilkesidir — ders kitabı bilgisi, bu çalışmada kaynaktan okunmadı.)' },
        { no: 2, baslik: 'Çekirdek: ısı değiştirici', metin: `Fisyon ısısı yakıt elemanlarından kanallardaki hidrojene geçer: P = ṁ·(h(Tc) − h_giriş). Hidrojenin entalpisi NASA polinomlarıyla (sıcaklığa bağlı cp) hesaplanır; giriş durumu 20 K sıvı hidrojendir. H₂ → 2H ayrışması ihmal edilir.` },
        { no: 3, baslik: 'Reflektör ve tamburlar', metin: `Berilyum reflektör kaçan nötronları çekirdeğe geri saçar; içindeki dönen tamburların bir yüzü nötron soğurucudur (bor). ${DURUST}` },
      ],
      yontem: `ṁ = P/Δh, Δh = [h_H₂(Tc) − h_LH₂]/M; γ = cp/(cp − R) Tc'de; c* = √(γRTc)/(γ·√((2/(γ+1))^((γ+1)/(γ−1)))); C_F ideal, vakum, ε = lüle alan oranı; Isp = C_F·c*/g₀. Varsayılan değerler NERVA XE Prime (güç, oda sıcaklığı, oda basıncı kaynaklı; ε = 100 varsayım — kaynakta okunmadı). Çizim şematiktir: boylar ölçekli değil, lüle çıkış/boğaz yarıçap oranı √ε ile çizilir.`,
      kaynak: KAYNAK,
      denetim(kap) { sl = { P: kayP(kap, B), Tc: kayTc(kap, B), pc: kayPc(kap, B), eps: kayEps(kap, B, { katla: true }) }; },
      sec() { sl.P?.yaz(D.P); sl.Tc?.yaz(D.Tc); sl.pc?.yaz(D.pc); sl.eps?.yaz(D.eps); },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const m = hesap(), tt = durgun(B) ? 0.35 : t, X = (f) => K.x + f * K.w;
        const prof = eksenelProfil({ Tgir: TGIR, Tc: D.Tc, LeL: D.LeL, dTfilm: D.film, gaz: 'H2', n: 40 });
        const Rv = dar ? 46 : clamp(K.h * 0.17, 70, 104), ustBant = dar ? 108 : 68, boru = dar ? 26 : 40;
        const yBoru = K.y + ustBant + 8, cy = yBoru + boru + Rv + (dar ? 22 : 30), Rc = Rv * 0.6, re = Rv * 1.12, rt = Math.max(3, re / Math.sqrt(D.eps));
        const xD = X(0.25), xV0 = X(0.31), xS1 = X(0.345), xC0 = X(0.36), xC1 = X(0.63), xV1 = X(0.66), xT = X(0.725), xE = X(0.93);
        const xPmp = X(0.10), xTrb = X(0.19), yP = yBoru + boru * 0.5 + 6;
        const rYak = (u) => Rc + (rt - Rc) * (u * u * (3 - 2 * u)), rIr = (u) => rt + (re - rt) * Math.sqrt(u) * (0.55 + 0.45 * u);
        /* ── gaz dolguları ── */
        c.globalAlpha = 0.62;
        c.fillStyle = sicaklikRengi(TGIR); c.beginPath(); c.ellipse(xV0, cy, xV0 - xD, Rv - 6, 0, Math.PI / 2, 1.5 * Math.PI); c.fill(); c.fillRect(xV0 - 0.5, cy - Rv + 6, xC0 - xV0 + 1, 2 * Rv - 12);
        for (let i = 0; i < 40; i++) { c.fillStyle = sicaklikRengi(prof[i].Tg); c.fillRect(xC0 + (xC1 - xC0) * i / 40, cy - Rc, (xC1 - xC0) / 40 + 0.6, 2 * Rc); }
        c.fillStyle = sicaklikRengi(D.Tc); c.fillRect(xC1, cy - Rc, xV1 - xC1 + 0.5, 2 * Rc);
        for (let i = 0; i < 16; i++) { const u = i / 16; c.fillRect(xV1 + (xT - xV1) * u, cy - rYak(u), (xT - xV1) / 16 + 0.6, 2 * rYak(u)); }
        for (let i = 0; i < 30; i++) { const u = i / 30, ar = Math.max(1.0001, (rIr(u) / rt) ** 2), Tl = D.Tc / (1 + 0.5 * (m.gamma - 1) * machYaklasik(ar, m.gamma) ** 2); c.fillStyle = sicaklikRengi(Tl); c.fillRect(xT + (xE - xT) * u, cy - rIr(u), (xE - xT) / 30 + 0.6, 2 * rIr(u)); }
        c.globalAlpha = 1;
        /* ── yakıt elemanları (kanallar arası katı) ── */
        const nE = dar ? 5 : 9; c.fillStyle = 'rgba(20,22,27,.72)';
        for (let k = 0; k < nE; k++) { const yy = cy - Rc + (2 * Rc) * (k + 0.5) / nE; c.fillRect(xC0, yy - Rc / nE * 0.55, xC1 - xC0, Rc / nE * 1.1 * 0.62); }
        /* ── reflektör, tamburlar, kalkan, kabuk ── */
        for (const s of [-1, 1]) {
          const y0 = s < 0 ? cy - Rv + 6 : cy + Rc + 3, hh = Rv - 6 - Rc - 3;
          c.fillStyle = rgb(hexRgb('#b5e5c7'), 0.30); c.fillRect(xC0, y0, xC1 - xC0, hh);
          c.strokeStyle = rgb(hexRgb('#b5e5c7'), 0.8); c.lineWidth = 1; c.strokeRect(xC0 + 0.5, y0 + 0.5, xC1 - xC0 - 1, hh - 1);
          c.fillStyle = '#2a2f38'; c.fillRect(xC0 + 14, y0 + hh * 0.22, xC1 - xC0 - 28, hh * 0.56);                                  // tambur gövdesi (yandan)
          c.fillStyle = rgb(hexRgb('#c98ac6'), 0.85); c.fillRect(xC0 + 14, s < 0 ? y0 + hh * 0.22 + hh * 0.56 * (1 - tamburPayi(D.aci)) * 0.72 : y0 + hh * 0.22 + hh * 0.56 * tamburPayi(D.aci) * 0.72, xC1 - xC0 - 28, hh * 0.56 * 0.28);   // bor yüzü
        }
        taraliDolgu(c, dikdortgen(xV0 + 4, cy - Rv + 8, xS1 - xV0 - 4, 2 * Rv - 16), { zemin: '#3a3f48' });
        c.strokeStyle = '#8c919b'; c.lineWidth = 3;
        c.beginPath(); c.ellipse(xV0, cy, xV0 - xD, Rv, 0, Math.PI / 2, 1.5 * Math.PI); c.moveTo(xV0, cy - Rv); c.lineTo(xV1, cy - Rv); c.lineTo(xV1, cy - Rc); c.moveTo(xV0, cy + Rv); c.lineTo(xV1, cy + Rv); c.lineTo(xV1, cy + Rc); c.stroke();
        const duvar = (s) => { const p = []; for (let i = 0; i <= 12; i++) { const u = i / 12; p.push([xV1 + (xT - xV1) * u, cy + s * rYak(u)]); } for (let i = 1; i <= 16; i++) { const u = i / 16; p.push([xT + (xE - xT) * u, cy + s * rIr(u)]); } for (let i = 16; i >= 0; i--) { const u = i / 16; p.push([xT + (xE - xT) * u, cy + s * (rIr(u) + 6)]); } for (let i = 12; i >= 0; i--) { const u = i / 12; p.push([xV1 + (xT - xV1) * u, cy + s * (rYak(u) + 6)]); } return p; };
        taraliDolgu(c, cokgen(duvar(-1)), { zemin: '#22303e', cizgi: 'rgba(94,186,252,.35)', kenar: '#5ebafc' }); taraliDolgu(c, cokgen(duvar(1)), { zemin: '#22303e', cizgi: 'rgba(94,186,252,.35)', kenar: '#5ebafc' });
        /* ── turbopompa ve borular ── */
        taraliDolgu(c, cokgen([[xPmp - 16, yP - 14], [xPmp + 14, yP - 9], [xPmp + 14, yP + 9], [xPmp - 16, yP + 14]]));
        taraliDolgu(c, cokgen([[xTrb - 12, yP - 8], [xTrb + 14, yP - 14], [xTrb + 14, yP + 14], [xTrb - 12, yP + 8]]));
        c.strokeStyle = '#8c919b'; c.lineWidth = 3; c.beginPath(); c.moveTo(xPmp + 14, yP); c.lineTo(xTrb - 12, yP); c.stroke();
        const yol = [
          [K.x, yP + 20, 20, 0], [xPmp - 16, yP + 20, 20, 0], [xPmp, yP, 22, 0], [xPmp, yBoru, 24, 0], [xE - 6, yBoru, 24, 0], [xE - 6, cy - re - 3, 30, 0],
          [xT, cy - rt - 3, 90, 0], [xV1, cy - Rc - 3, 110, 0], [xV1 - 6, cy - (Rc + Rv) / 2, 115, 0], [xC0 + 4, cy - (Rc + Rv) / 2, 150, 0], [xV0 - 4, cy - (Rc + Rv) / 2, 155, 0],
          [xTrb + 26, cy - Rv * 0.5, 155, 0], [xTrb + 26, yP, 155, 0], [xTrb, yP, 140, 0], [xTrb, cy, 125, 0], [xV0 - 6, cy, 125, Rv * 0.5], [xS1, cy, TGIR, Rc * 0.8],
          ...prof.filter((_, i) => i % 4 === 0).map((p) => [xC0 + (xC1 - xC0) * p.u, cy, p.Tg, Rc * 0.9]), [xV1, cy, D.Tc, Rc * 0.85], [xT, cy, D.Tc * 0.87, rt * 0.7], [xE, cy, D.Tc * 0.25, re * 0.85], [xE + (dar ? 16 : 50), cy, D.Tc * 0.2, re],
        ];
        c.lineWidth = 2.2; c.lineJoin = 'round';
        for (let i = 0; i < 15; i++) { c.strokeStyle = sicaklikRengi((yol[i][2] + yol[i + 1][2]) / 2); c.globalAlpha = 0.9; c.beginPath(); c.moveTo(yol[i][0], yol[i][1]); c.lineTo(yol[i + 1][0], yol[i + 1][1]); c.stroke(); }
        c.globalAlpha = 1;
        const uz = [0]; for (let i = 1; i < yol.length; i++) uz.push(uz[i - 1] + Math.hypot(yol[i][0] - yol[i - 1][0], yol[i][1] - yol[i - 1][1]));
        for (let i = 0; i < (dar ? 90 : 170); i++) {
          const [a, b2, cc] = PARC[i]; const s = ((tt * (0.035 + 0.012 * cc) + a) % 1) * uz[uz.length - 1];
          let k = 1; while (k < uz.length - 1 && uz[k] < s) k++;
          const f = (s - uz[k - 1]) / Math.max(1e-6, uz[k] - uz[k - 1]), p0 = yol[k - 1], p1 = yol[k];
          const px = p0[0] + (p1[0] - p0[0]) * f, sp = p0[3] + (p1[3] - p0[3]) * f, py = p0[1] + (p1[1] - p0[1]) * f + (b2 * 2 - 1) * sp, T = p0[2] + (p1[2] - p0[2]) * f;
          c.fillStyle = sp > 0 ? 'rgba(255,255,255,.66)' : sicaklikRengi(T); c.beginPath(); c.arc(px, py, sp > 0 ? 1.3 : 2, 0, 2 * Math.PI); c.fill();
        }
        /* ── etiketler ── */
        const ust = etiketSirasi(c, [
          { metin: dar ? 'pompa' : 'LH₂ pompası', capa: [xPmp, yP - 12] },
          { metin: 'türbin', capa: [xTrb + 4, yP - 13] },
          { metin: dar ? 'kalkan' : 'iç gölge kalkanı', capa: [(xV0 + xS1) / 2 + 2, cy - Rv + 12] },
          { metin: dar ? 'Be reflektör' : 'berilyum reflektör', capa: [X(0.43), cy - Rv + 9] },
          { metin: dar ? 'tambur' : 'kontrol tamburu', capa: [X(0.56), cy - (Rc + Rv) / 2 - 1] },
          { metin: dar ? 'lüle' : 'rejeneratif soğutmalı lüle', capa: [X(0.84), cy - rIr(0.58) - 5] },
        ], { y: K.y + ustBant - 6, yon: -1, x0: K.x, x1: K.x + K.w, maxSatir: dar ? 5 : 3 });
        const alt = etiketSirasi(c, [
          { metin: dar ? 'LH₂' : 'LH₂ tankından', capa: [K.x + 14, yP + 20] },
          { metin: 'basınç kabı', capa: [X(0.30), cy + Rv * 0.92] },
          { metin: dar ? 'çekirdek' : 'çekirdek: yakıt elemanları ve kanallar', capa: [X(0.5), cy + Rc * 0.55] },
          { metin: 'boğaz', capa: [xT, cy + rt + 5] },
        ], { y: cy + Math.max(Rv, re) + 16, yon: 1, x0: K.x, x1: K.x + K.w, maxSatir: 3 });
        const ek = [...ust, ...alt];
        if (!dar) {
          const yK = cy + re + 62;
          ek.push(kutu(c, [['P', `${binlik(D.P)} MW`], ['Δh', `${sayi(m.dh / 1e6, 1)} MJ/kg`], ['ṁ = P/Δh', `${sayi(m.mdot, 1)} kg/s`], ['Isp', `${sayi(m.isp, 0)} s`], ['F', `${sayi(m.F / 1000, 0)} kN`]], K.x + 8, yK, { baslik: 'enerji dengesi', gen: 230 }));
          ek.push(kutu(c, [['Tc', `${binlik(D.Tc)} K`], ['pc', `${sayi(D.pc, 2)} MPa`], ['γ', sayi(m.gamma, 3)], ['c*', `${binlik(m.cstar)} m/s`], ['C_F', sayi(m.CF, 3)]], K.x + 262, yK, { baslik: `lüle · ε ${sayi(D.eps, 0)}`, gen: 210 }));
          renkCubugu(c, K.x + K.w - 250, yK + 30, 236, 20, 3600, (T) => sicaklikRengi(T), 'gaz sıcaklığı (K, log ölçek)', { log: true });
        }
        B.buyuk(`${sayi(m.isp, 0)} s`);
        B.olc('mdot', `${sayi(m.mdot, 1)} kg/s`); B.olc('F', `${sayi(m.F / 1000, 1)} kN`); B.olc('dh', `${sayi(m.dh / 1e6, 2)} MJ/kg`); B.olc('cs', `${binlik(m.cstar)} m/s`); B.olc('cf', sayi(m.CF, 3)); B.olc('g', sayi(m.gamma, 3));
        B.olc('dt', `${sayi(m.dt * 100, 1)} cm / ${sayi(m.de, 2)} m`); B.olc('jet', `% ${sayi(100 * m.jet / (D.P * 1e6), 0)}`);
        B.isaret(dar ? [
          { no: 1, metin: '', capa: [X(0.6), yBoru], yer: [0, 0] }, { no: 2, metin: '', capa: [X(0.5), cy], yer: [0, 0] }, { no: 3, metin: '', capa: [X(0.43), cy + (Rc + Rv) / 2], yer: [0, 0] },
        ] : [
          { no: 1, metin: 'soğutma devresi → türbin', capa: [X(0.70), yBoru], yer: [0, 24] },
          { no: 2, metin: `çekirdek: ${binlik(TGIR)} → ${binlik(D.Tc)} K`, capa: [X(0.47), cy - Rc * 0.2], yer: [0, 0] },
          { no: 3, metin: 'reflektör + tambur', capa: [X(0.42), cy + (Rc + Rv) / 2 + 2], yer: [0, 0] },
        ], ek);
      },
    };
  },

  /* ═════════════ 2 · Çekirdek ve tamburlar (enine kesit) ═════════════ */
  cekirdek(B) {
    let sl = {};
    return {
      anaFikir: 'Çekirdek, içlerinden hidrojen geçen altıgen yakıt elemanlarından örülüdür; çevresindeki berilyum reflektörde dönen tamburların bor yüzü çekirdeğe döndükçe daha çok nötron soğurulur, dışa döndükçe reflektör daha çok nötronu geri saçar.',
      ozet: 'Solda enine kesit (çekirdek 53 cm, reflektör 20 cm — Pewee ölçüleri; 9 tambur). Açık renk hücreler yakıt elemanı, koyu hücreler destek elemanıdır (sayılar Pewee: 402 + 132; dizilim temsilî). Sağda tek bir yakıt elemanı: soğutma kanallarının rengi, çekirdek boyunca ilerleyen kesitteki gaz sıcaklığıdır.',
      buyukAd: 'Tambur açısı',
      olculer: [['pay', 'Reflektöre dönük pay (niteliksel)', true], ['z', 'Gösterilen kesit z/L'], ['tg', 'O kesitte gaz sıcaklığı'], ['ty', 'O kesitte yakıt yüzeyi (ΔT_film temsilî)'], ['n', 'Eleman sayısı (Pewee, kaynaklı)'], ['kan', 'Eleman başına kanal']],
      isaretler: [
        { no: 1, baslik: 'Yakıt elemanı', metin: 'Grafit gövdeli altıgen çubuk; içinde eksen boyunca soğutma kanalları. Kanal ve dış yüzeyler hidrojenin grafiti aşındırmasına karşı karbür kaplıdır (Pewee\'de çoğu NbC, bir kısmı ZrC — kaynaklı). Kiwi B\'de eleman başına 7 kanal vardı (kaynaklı); NERVA tipi 19 kanal ders kitabı bilgisidir, bu çalışmada kaynaktan okunmadı. Eleman boyutu verilmez.' },
        { no: 2, baslik: 'Kontrol tamburu', metin: `Reflektörün içinde kendi ekseninde dönen silindir: bir yanı reflektör malzemesi, öbür yanı bor içeren soğurucu ("graphite or beryllium on one side and boron" — kaynaklı). Kaydırıcı dokuz tamburu birlikte döndürür. ${DURUST}` },
        { no: 3, baslik: 'Destek elemanları', metin: 'Yakıt elemanlarını taşıyan, ayrı soğutulan yapısal elemanlar (bağ çubukları) çekirdeğe dağılmıştır. Pewee\'de 402 yakıt elemanına karşılık 132 destek elemanı vardı (kaynaklı); buradaki yerleşim deseni temsilîdir.' },
      ],
      yontem: 'Enine kesitte çekirdek ve reflektör yarıçapları Pewee ölçülerinin oranıyla çizilir (53 cm çekirdek, 20 cm reflektör). Tambur açısı θ için gösterilen "reflektöre dönük pay" ½(1 − cos θ) yalnız yönü ve tekdüzeliği anlatan niteliksel bir göstergedir; reaktivite değeri değildir. Kanal renkleri eksenel sahnedeki modelden (kosinüs güç dağılımı → T(z)).',
      kaynak: KAYNAK,
      denetim(kap) {
        sl.aci = kaydirici(kap, 'Tambur açısı θ (0°: bor çekirdeğe dönük)', { anahtar: 'aci', min: 0, max: 180, adim: 1, deger: D.aci, bicim: (v) => `${sayi(v, 0)}°` }, (v) => { D.aci = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Eleman başına soğutma kanalı', [['19', '19 kanal (NERVA tipi)'], ['7', '7 kanal (Kiwi B, kaynaklı)']], D.kanal, (v) => { D.kanal = v; urlYaz('kanal', v); B.yenidenCiz(); });
        sl.Tc = kayTc(kap, B);
      },
      sec() { sl.aci?.yaz(D.aci); sl.Tc?.yaz(D.Tc); },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const u = faz(B, t, 12, 0.55), prof = eksenelProfil({ Tgir: TGIR, Tc: D.Tc, LeL: D.LeL, dTfilm: D.film, gaz: 'H2', n: 60 }), pz = prof[Math.round(u * 60)];
        /* sol: enine kesit */
        const Rdis = dar ? Math.min(K.w * 0.42, K.h * 0.3) : Math.min(K.h * 0.43, K.w * 0.24), Rc = Rdis / 1.82, Rr = Rc * (1 + 20 / 26.5);
        const cx = dar ? K.x + K.w / 2 : K.x + Rdis + 40, cy = dar ? K.y + Rdis + 30 : K.y + K.h * 0.5;
        c.fillStyle = rgb(hexRgb('#b5e5c7'), 0.26); c.beginPath(); c.arc(cx, cy, Rr, 0, 2 * Math.PI); c.fill();
        c.strokeStyle = '#8c919b'; c.lineWidth = 4; c.beginPath(); c.arc(cx, cy, Rr + 4, 0, 2 * Math.PI); c.stroke();
        c.fillStyle = '#14161b'; c.beginPath(); c.arc(cx, cy, Rc + 2, 0, 2 * Math.PI); c.fill();
        const Kf = kafes(), a = Kf.a * Rc;
        for (const h of Kf.h) { altigen(c, cx + h.x * Rc, cy + h.y * Rc, a * 0.9); c.fillStyle = h.destek ? '#3a3f48' : sicaklikRengi(pz.Ty); c.globalAlpha = h.destek ? 1 : 0.85; c.fill(); }
        c.globalAlpha = 1;
        const rd = (Rr - Rc) * 0.40, rm = (Rr + Rc) / 2, th = D.aci * Math.PI / 180;
        for (let k = 0; k < 9; k++) {
          const ph = -Math.PI / 2 + k * 2 * Math.PI / 9, dx = cx + rm * Math.cos(ph), dy = cy + rm * Math.sin(ph);
          c.fillStyle = '#2a2f38'; c.beginPath(); c.arc(dx, dy, rd, 0, 2 * Math.PI); c.fill(); c.strokeStyle = '#8c919b'; c.lineWidth = 1; c.stroke();
          const ic = ph + Math.PI + th;        // bor yüzünün baktığı yön: θ = 0 → çekirdeğe (içe)
          c.strokeStyle = '#c98ac6'; c.lineWidth = Math.max(3, rd * 0.3); c.beginPath(); c.arc(dx, dy, rd * 0.82, ic - Math.PI / 3, ic + Math.PI / 3); c.stroke();
        }
        const pay = tamburPayi(D.aci);
        /* sağ: tek eleman */
        const ex = dar ? K.x + K.w * 0.27 : K.x + K.w * 0.68, ey = dar ? cy + Rdis + 20 + Math.min(70, (K.y + K.h - cy - Rdis - 30) / 2) : K.y + K.h * 0.42, ea = dar ? Math.min(62, (K.y + K.h - cy - Rdis - 40) / 2) : Math.min(K.h * 0.3, K.w * 0.16);
        altigen(c, ex, ey, ea); c.fillStyle = sicaklikRengi(pz.Ty); c.globalAlpha = 0.5; c.fill(); c.globalAlpha = 1; c.strokeStyle = '#c98ac6'; c.lineWidth = 2; c.stroke();
        const nK = Number(D.kanal), dd = ea * (nK === 19 ? 0.36 : 0.52), rk = dd * (nK === 19 ? 0.30 : 0.33), mer = [[0, 0]];
        for (let k = 0; k < 6; k++) { const an = k * Math.PI / 3 + Math.PI / 6; mer.push([dd * Math.cos(an), dd * Math.sin(an)]); }
        if (nK === 19) for (let k = 0; k < 6; k++) { const a1 = k * Math.PI / 3 + Math.PI / 6, a2 = a1 + Math.PI / 3; mer.push([2 * dd * Math.cos(a1), 2 * dd * Math.sin(a1)]); mer.push([dd * (Math.cos(a1) + Math.cos(a2)), dd * (Math.sin(a1) + Math.sin(a2))]); }
        const tt = durgun(B) ? 0.3 : t;
        mer.forEach(([mx, my], i) => {
          c.fillStyle = sicaklikRengi(pz.Tg); c.beginPath(); c.arc(ex + mx, ey + my, rk, 0, 2 * Math.PI); c.fill(); c.strokeStyle = '#c98ac6'; c.lineWidth = 1.2; c.stroke();
          const nb = 0.35 + 0.3 * Math.sin(tt * 5 + i * 1.7); c.fillStyle = `rgba(255,255,255,${nb})`; c.beginPath(); c.arc(ex + mx, ey + my, rk * 0.28, 0, 2 * Math.PI); c.fill();      // akış: sayfaya doğru
        });
        /* eksenel konum şeridi */
        const sx = dar ? K.x + K.w * 0.56 : ex - ea, sw = dar ? K.w * 0.4 : 2 * ea, sy = dar ? ey - 6 : ey + ea + 54;
        for (let i = 0; i < 60; i++) { c.fillStyle = sicaklikRengi(prof[i].Tg); c.fillRect(sx + sw * i / 60, sy, sw / 60 + 0.6, 10); }
        c.fillStyle = R.vurgu; c.fillRect(sx + sw * u - 1, sy - 5, 2, 20);
        yaz(c, dar ? 'kesit konumu' : 'çekirdek boyunca gösterilen kesit', sx, sy - 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        yaz(c, 'giriş', sx, sy + 28, { boy: 12, mono: true, renk: R.soluk, hale: false }); yaz(c, 'çıkış', sx + sw, sy + 28, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
        /* etiketler */
        const ek = [];
        if (!dar) {
          ek.push(...etiketSirasi(c, [{ metin: 'basınç kabı', capa: [cx - (Rr + 4) * 0.6, cy - (Rr + 4) * 0.8] }, { metin: 'çekirdek', capa: [cx - Rc * 0.3, cy - Rc * 0.8] }, { metin: 'berilyum reflektör', capa: [cx + Rr * 0.38, cy - Rr * 0.83] }], { y: cy - Rr - 16, yon: -1, x0: K.x, x1: cx + Rr + 80, maxSatir: 2 }));
          ek.push(...etiketSirasi(c, [{ metin: 'bor yüzü (soğurucu)', capa: [cx + rm * Math.cos(-Math.PI / 2 + 4 * 2 * Math.PI / 9) , cy + rm * Math.sin(-Math.PI / 2 + 4 * 2 * Math.PI / 9) + rd * 0.6] }], { y: cy + Rr + 16, yon: 1, x0: K.x, x1: cx + Rr + 120, maxSatir: 2 }));
          ek.push(...etiketSirasi(c, [{ metin: 'grafit gövde', capa: [ex - ea * 0.3, ey - ea * 0.72] }, { metin: `${nK} soğutma kanalı (H₂)`, capa: [ex + mer[1][0], ey + mer[1][1] - rk] }, { metin: 'karbür kaplama', capa: [ex + ea * 0.75, ey - ea * 0.43] }], { y: ey - ea - 16, yon: -1, x0: ex - ea - 110, x1: K.x + K.w, maxSatir: 3 }));
          ek.push(kutu(c, [['θ', `${sayi(D.aci, 0)}°`], ['reflektöre dönük pay', sayi(pay, 2)], ['reaktivite yönü', D.aci < 60 ? 'düşük (soğurucu içte)' : D.aci > 120 ? 'yüksek (soğurucu dışta)' : 'ara']], ex - ea - 30, sy + 46, { baslik: 'tambur (niteliksel)', gen: 2 * ea + 60 }));
        }
        B.buyuk(`${sayi(D.aci, 0)}°`);
        B.olc('pay', sayi(pay, 2)); B.olc('z', sayi(u, 2)); B.olc('tg', `${binlik(pz.Tg)} K`); B.olc('ty', `${binlik(pz.Ty)} K`); B.olc('n', '402 yakıt + 132 destek'); B.olc('kan', String(nK));
        B.isaret(dar ? [
          { no: 1, metin: '', capa: [ex + ea * 0.9, ey + ea * 0.55], yer: [0, 0] }, { no: 2, metin: '', capa: [cx, cy - rm], yer: [0, 0] }, { no: 3, metin: '', capa: [cx, cy], yer: [0, 0] },
        ] : [
          { no: 1, metin: 'yakıt elemanı', capa: [ex + ea * 0.5, ey + ea * 0.87], yer: [120, 24] },
          { no: 2, metin: 'kontrol tamburu', capa: [cx + rm * Math.cos(-Math.PI / 2 + 2 * Math.PI / 9) + rd * 0.7, cy + rm * Math.sin(-Math.PI / 2 + 2 * Math.PI / 9)], yer: [130, -10] },
          { no: 3, metin: 'destek elemanı (koyu)', capa: [cx - Rc * 0.3, cy], yer: [-Rr * 0.75, Rr + 34] },
        ], ek);
      },
    };
  },

  /* ═════════════ 3 · Eksenel güç ve sıcaklık ═════════════ */
  eksenel(B) {
    let sl = {};
    const pr0 = eksenelProfil({ Tgir: TGIR, Tc: D.Tc, LeL: D.LeL, dTfilm: D.film, gaz: 'H2', n: 100 }), um0 = pr0.reduce((a, p) => (p.Ty > a.Ty ? p : a)).u;
    return {
      anaFikir: `Güç yoğunluğu çekirdek boyunca kosinüs biçimindedir: gaz en hızlı ortada ısınır, yakıt yüzeyi ise çıkıştan önce — z/L ≈ ${sayi(um0, 2)}'de — en sıcak noktasına ulaşır; tasarımı sınırlayan çıkış gazı değil bu tepe sıcaklığıdır.`,
      ozet: 'Üstte tek bir soğutma kanalı: gaz soldan girer, renk gaz sıcaklığı; kanal duvarının rengi yakıt yüzeyi sıcaklığı. Ortada birim boy başına güç (kosinüs). Altta gaz ve yakıt yüzeyi sıcaklıkları; kesik çizgi sabit cp yaklaşımı.',
      buyukAd: 'Yakıt yüzeyi tepe sıcaklığı',
      olculer: [['um', 'Tepe yeri z/L (sayısal)', true], ['umk', 'Tepe yeri (sabit cp, kapalı biçim)'], ['ot', 'Ortalama / tepe güç'], ['tc', 'Çıkış gaz sıcaklığı'], ['fark', 'Tepe − çıkış gazı'], ['cpf', 'Sabit cp yaklaşımının en büyük hatası']],
      isaretler: [
        { no: 1, baslik: 'Kosinüs güç dağılımı', metin: 'Çıplak silindirik çekirdekte nötron akısı eksen boyunca cos(πz/Le) biçimindedir; reflektör uçlardaki düşüşü yumuşatır — bu etki uzatılmış boy Le > L ile temsil edilir. Gerçek dağılım nötronik hesabı ister.' },
        { no: 2, baslik: 'Gaz: gücün tümlevi', metin: 'Gaz entalpisi girişten itibaren verilen gücün tümleviyle artar: f(z) = [sin(πz/Le) + s₀]/(2s₀). Sıcaklık, hidrojenin sıcaklığa bağlı cp\'siyle entalpiden geri çözülür; cp sıcaklıkla arttığı için eğri sabit cp doğrusunun üstünde kalır.' },
        { no: 3, baslik: 'Yakıt: gaz + film farkı', metin: 'Yakıt yüzeyi gazdan, yerel ısı akısıyla orantılı bir film farkı kadar sıcaktır: T_y = T_gaz + ΔT_film·cos(πz/Le). Tepe, artan gaz sıcaklığı ile azalan ısı akısının dengelendiği yerdedir. ΔT_film temsilîdir (ısı geçiş katsayısı çözülmez); yakıt malzemesi sınır sıcaklıkları bu çalışmada kaynaktan okunmadığı için çizilmedi.' },
      ],
      yontem: `Çekirdek girişi ${TGIR} K (varsayım: lüle ve reflektör soğutmasından sonra). T_gaz(z): h(T_gaz) = h(T_giriş) + f(z)·[h(Tc) − h(T_giriş)]. Sabit cp sınırında tepe yeri kapalı biçimdir: tan(π·z_m/Le) = (Tc − T_giriş)/(2·s₀·ΔT_film); denetim.mjs bunu sayısal taramayla karşılaştırır.`,
      kaynak: KAYNAK,
      denetim(kap) {
        sl.Tc = kayTc(kap, B);
        sl.LeL = kaydirici(kap, 'Uzatılmış boy oranı Le/L', { anahtar: 'LeL', min: 1, max: 1.6, adim: 0.01, deger: D.LeL, bicim: (v) => sayi(v, 2) }, (v) => { D.LeL = v; B.yenidenCiz(); });
        sl.film = kaydirici(kap, 'Tepe film farkı ΔT_film (temsilî)', { anahtar: 'film', min: 100, max: 800, adim: 10, deger: D.film, bicim: (v) => `${sayi(v, 0)} K` }, (v) => { D.film = v; B.yenidenCiz(); });
      },
      sec() { sl.Tc?.yaz(D.Tc); sl.LeL?.yaz(D.LeL); sl.film?.yaz(D.film); },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const o = { Tgir: TGIR, Tc: D.Tc, LeL: D.LeL, dTfilm: D.film }, prof = eksenelProfil({ ...o, gaz: 'H2', n: 80 });
        let im = 0; prof.forEach((p, i) => { if (p.Ty > prof[im].Ty) im = i; });
        const tepe = prof[im], umk = tepeYeriKapali(o), tt = durgun(B) ? 0.3 : t;
        const gx = K.x + 58, gw = K.w - 58 - (dar ? 78 : 170), X = (uu) => gx + gw * uu;
        /* kanal */
        const ky = K.y + (dar ? 18 : 30), kh = dar ? 26 : 40, dv = dar ? 8 : 12;
        for (let i = 0; i < 80; i++) { c.fillStyle = sicaklikRengi(prof[i].Ty); c.fillRect(X(i / 80), ky, gw / 80 + 0.6, dv); c.fillRect(X(i / 80), ky + dv + kh, gw / 80 + 0.6, dv); c.fillStyle = sicaklikRengi(prof[i].Tg); c.fillRect(X(i / 80), ky + dv, gw / 80 + 0.6, kh); }
        for (let i = 0; i < 60; i++) { const [a, b2, cc] = PARC[i]; const ph = (tt * (0.12 + 0.08 * cc) + a) % 1, uu = ph ** 0.7; c.fillStyle = 'rgba(11,13,17,.55)'; c.beginPath(); c.arc(X(uu), ky + dv + 3 + b2 * (kh - 6), 1.5, 0, 2 * Math.PI); c.fill(); }
        yaz(c, 'yakıt', X(1) + 8, ky + dv - 1, { boy: 12, mono: true, renk: R.soluk }); yaz(c, 'H₂', X(1) + 8, ky + dv + kh / 2 + 4, { boy: 12, mono: true, renk: R.soluk }); yaz(c, 'giriş', gx - 8, ky + dv + kh / 2 + 4, { boy: 12, mono: true, renk: R.soluk, hiza: 'right' });
        /* güç paneli ve sıcaklık paneli */
        const y1 = ky + 2 * dv + kh + 44, kal = K.y + K.h - y1 - 40, h1 = kal * 0.26, P1 = { x: gx, y: y1, w: gw, h: h1 }, P2 = { x: gx, y: y1 + h1 + 50, w: gw, h: kal - h1 - 50 };
        const G1 = grafik(c, P1, { x0: 0, x1: 1, y0: 0, y1: 1, xTik: [], yTik: [[0, '0'], [1, '1']], yAd: 'birim boy başına güç (tepe = 1)' });
        const gp = prof.map((p) => [G1.X(p.u), G1.Y(p.q)]);
        bant(c, gp, gp.map(([xx]) => [xx, G1.Y(0)]), R.k5, 0.2); egri(c, gp, { renk: R.k5, kalin: 2.2 });
        const gtT = guzelTikler(0, tepe.Ty + 150, 4), tmax = gtT.hi;
        const G2 = grafik(c, P2, { x0: 0, x1: 1, y0: 0, y1: tmax, xTik: [[0, '0'], [0.25, '0,25'], [0.5, '0,5'], [0.75, '0,75'], [1, '1']], yTik: gtT.tik, xAd: 'çekirdek boyunca konum z/L', yAd: 'sıcaklık (K)' });
        egri(c, prof.map((p) => [G2.X(p.u), G2.Y(p.TgSabit)]), { renk: R.silik, kalin: 1.4, kesik: [5, 4] });
        egri(c, prof.map((p) => [G2.X(p.u), G2.Y(p.Tg)]), { renk: R.k1, kalin: 2.4 });
        egri(c, prof.map((p) => [G2.X(p.u), G2.Y(p.Ty)]), { renk: R.k2, kalin: 2.4 });
        nokta(c, G2.X(tepe.u), G2.Y(tepe.Ty), 5, R.vurgu); imlec(c, G2.X(tepe.u), P1.y, P2.y + P2.h);
        const son = prof[80];
        etiketleriDiz(c, [{ x: G2.X(1) + 8, y: G2.Y(son.Ty), metin: dar ? 'yakıt' : 'yakıt yüzeyi', renk: R.k2 }, { x: G2.X(1) + 8, y: G2.Y(son.Tg), metin: dar ? 'gaz' : 'gaz (cp(T))', renk: R.k1 }, ...(dar ? [] : [{ x: G2.X(1) + 8, y: G2.Y(son.TgSabit) + 18, metin: 'gaz (sabit cp)', renk: R.soluk }])], { boy: 12, aralik: 16, ymin: P2.y + 6, ymax: P2.y + P2.h });
        let hata = 0; for (const p of prof) hata = Math.max(hata, Math.abs(p.Tg - p.TgSabit));
        B.buyuk(`${binlik(tepe.Ty)} K`);
        B.olc('um', sayi(tepe.u, 2)); B.olc('umk', sayi(umk, 2)); B.olc('ot', sayi(ortTepe(D.LeL), 3)); B.olc('tc', `${binlik(D.Tc)} K`); B.olc('fark', `${binlik(tepe.Ty - D.Tc)} K`); B.olc('cpf', `${binlik(hata)} K`);
        B.isaret(dar ? [
          { no: 1, metin: '', capa: [G1.X(0.5), G1.Y(0.5)], yer: [0, 0] }, { no: 2, metin: '', capa: [G2.X(0.3), G2.Y(prof[24].Tg)], yer: [26, 22] }, { no: 3, metin: '', capa: [G2.X(tepe.u), G2.Y(tepe.Ty)], yer: [-30, 26] },
        ] : [
          { no: 1, metin: 'cos(πz/Le)', capa: [G1.X(0.5), G1.Y(0.55)], yer: [0, 0] },
          { no: 2, metin: 'gaz: gücün tümlevi', capa: [G2.X(0.4), G2.Y(prof[32].Tg)], yer: [120, 50] },
          { no: 3, metin: `yakıt tepe: z/L = ${sayi(tepe.u, 2)}`, capa: [G2.X(tepe.u), G2.Y(tepe.Ty)], yer: [-170, -6] },
        ]);
        void gucSekli;
      },
    };
  },

  /* ═════════════ 4 · Isp ve itici gaz ═════════════ */
  isp(B) {
    let sl = {};
    const i0 = ispHesap(D.Tc, D.eps, 'H2');
    return {
      anaFikir: `Isp ∝ √(Tc/M): nükleer termal roket kimyasal motordan daha soğuktur (${binlik(D.Tc)} K ↔ ${binlik(KIM.Tc)} K) ama egzozu çok daha hafiftir (M 2,0 ↔ ${sayi(KIM.M, 1)} g/mol) — ideal vakum Isp ${sayi(i0, 0)} s, LOX/LH₂'nin ${sayi(KIM.isp, 0)} s'sinin ${sayi(i0 / KIM.isp, 1)} katı.`,
      ozet: 'Eğriler dört itici gaz için ideal vakum Isp\'nin çıkış sıcaklığına bağlılığı (seçili ε). Kesik yatay çizgi atlasın LOX/LH₂ hesabı (denge, ε 40). İçi boş noktalar kaynaklı program değerleri. Altta egzoz mol kütleleri (sıfırdan çubuk).',
      buyukAd: 'Vakum Isp (seçili gaz)',
      olculer: [['oran', 'LOX/LH₂\'ye oran', true], ['kok', '√(Tc/M) oranı'], ['m', 'Egzoz mol kütlesi'], ['mdot', 'Debi (seçili güçte)'], ['F', 'İtki'], ['gir', 'Giriş durumu'], ['not', 'Varsayım']],
      isaretler: [
        { no: 1, baslik: 'Hafif egzoz', metin: 'Aynı sıcaklıkta gaz moleküllerinin ortalama hızı √(1/M) ile büyür. Kimyasal motor egzozunu seçemez (yanma ürünü su buharı); nükleer termal roket yalnız hidrojen ısıtır.' },
        { no: 2, baslik: 'Sıcaklık yakıtla sınırlı', metin: 'Kimyasal alev duvardan uzakta yanar ve duvar soğutulur; burada ise ısı kaynağı katı yakıtın kendisidir, gaz ondan daha sıcak olamaz. Çıkış sıcaklığı yakıt malzemesinin dayanımıyla sınırlanır.' },
        { no: 3, baslik: 'Başka itici gazlar', metin: 'Amonyak, metan ve su daha yoğun ve depolanması kolaydır ama egzozları ağırdır: Isp kimyasal düzeye iner ("reduced exhaust velocity and performance" — kaynaklı). Buradaki hesap amonyağı tam ayrışmış, metan ve suyu moleküler ve donmuş varsayar; gerçekte kısmi ayrışma ve metanda karbon birikimi olur.' },
      ],
      yontem: 'Her gaz için γ = cp/(cp − R) (NASA polinomu, Tc\'de), c* ve vakum C_F ideal donmuş lüleden. √(Tc/M) ölçeklemesi sabit γ\'da tamdır; cp sıcaklıkla değiştiği için hesaplanan oran bundan biraz sapar (denetim.mjs sabit γ sınırını sınar). Program noktaları ölçülen/yayımlanan değerlerdir: kayıplar, ayrışma ve gerçek alan oranı içerir.',
      kaynak: `${KAYNAK} Alternatif itici gazlar: ${WIKI_T} (14.11.2026'da okundu). LOX/LH₂: roket_yakit_atlas/veri/yakit-verisi.json (Rocket Propulsion Lab denge çözücüsü, referans O/F ${sayi(KIM.of, 2)}).`,
      denetim(kap) { sl.Tc = kayTc(kap, B); sl.eps = kayEps(kap, B); sl.gaz = secGaz(kap, B); sl.P = kayP(kap, B, { katla: true }); },
      sec() { sl.Tc?.yaz(D.Tc); sl.eps?.yaz(D.eps); sl.P?.yaz(D.P); if (sl.gaz) sl.gaz.value = D.gaz; },
      ciz() {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const m = hesap(), gx = K.x + 58, gw = K.w - 58 - (dar ? 62 : 150);
        const hB = dar ? 104 : 132, P = { x: gx, y: K.y + 26, w: gw, h: K.h - 26 - 40 - hB - 40 };
        const G = grafik(c, P, { x0: 1500, x1: 3200, y0: 0, y1: 1200, xTik: (dar ? [1500, 2000, 2500, 3000] : [1500, 2000, 2500, 3000]).map((v) => [v, binlik(v)]), yTik: [[0, '0'], [300, '300'], [600, '600'], [900, '900'], [1200, binlik(1200)]], xAd: 'çıkış gaz sıcaklığı Tc (K)', yAd: 'ideal vakum Isp (s)' });
        const RK = { H2: R.k1, NH3: R.k2, CH4: R.k3, H2O: R.k4 }, uc = [];
        for (const g of Object.keys(GAZLAR)) {
          const pts = []; for (let T = 1500; T <= 3200; T += 50) pts.push([G.X(T), G.Y(ispHesap(T, D.eps, g))]);
          egri(c, pts, { renk: RK[g], kalin: g === D.gaz ? 3 : 1.8, alfa: g === D.gaz ? 1 : 0.8 });
          uc.push({ x: G.X(3200) + 8, y: pts[pts.length - 1][1], metin: GAZLAR[g].ad, renk: RK[g] });
        }
        egri(c, [[G.X(1500), G.Y(KIM.isp)], [G.X(3200), G.Y(KIM.isp)]], { renk: R.murekkep, kalin: 1.4, kesik: [6, 4] });
        yaz(c, dar ? `LOX/LH₂ ${sayi(KIM.isp, 0)} s` : `LOX/LH₂ kimyasal · ${sayi(KIM.isp, 0)} s (atlas)`, G.X(1500) + 8, G.Y(KIM.isp) - 7, { boy: 12, mono: true });
        etiketleriDiz(c, uc, { boy: 13, aralik: 16, ymin: P.y + 6, ymax: P.y + P.h });
        for (const p of PROGRAM) if (p.Tc && p.isp) { nokta(c, G.X(p.Tc), G.Y(p.isp), 4.5, R.zemin, { kontur: R.murekkep, kenar: 1.6 }); yaz(c, dar ? p.ad.split(' ').pop() : `${p.ad} · ${p.isp} s`, G.X(p.Tc) + 8, G.Y(p.isp) + 20, { boy: 12, mono: true }); }
        imlec(c, G.X(D.Tc), P.y, P.y + P.h); nokta(c, G.X(D.Tc), G.Y(m.isp), 5, R.vurgu);
        /* mol kütlesi çubukları */
        const by = P.y + P.h + 40 + 34, satir = [...Object.entries(GAZLAR).map(([k, g]) => [g.ad + (k === 'NH3' ? ' (ayrışmış)' : ''), cikisM(g), RK[k], k === D.gaz]), ['LOX/LH₂ ürünleri', KIM.M, R.baglam, false]];
        const bh = (K.y + K.h - by) / satir.length, ad = dar ? 112 : 150, bx = K.x + ad, bw = K.w - ad - 70;
        yaz(c, 'egzoz ortalama mol kütlesi M (g/mol)', K.x, by - 10, { boy: 12, mono: true, renk: R.soluk, hale: false });
        satir.forEach(([ad2, v, renk, sec2], i) => { const yy = by + i * bh, hh = Math.max(8, bh - 7); yaz(c, ad2, K.x, yy + hh / 2 + 4, { boy: 12, mono: true, renk: sec2 ? R.vurgu : R.murekkep, hale: false }); c.fillStyle = rgb(hexRgb(renk), 0.85); c.fillRect(bx, yy, bw * v / 20, hh); yaz(c, sayi(v, 1), bx + bw * v / 20 + 6, yy + hh / 2 + 4, { boy: 12, mono: true, hale: false }); });
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(bx - 0.5, by - 3); c.lineTo(bx - 0.5, by + satir.length * bh - 4); c.stroke();
        const g = GAZLAR[D.gaz];
        B.buyuk(`${sayi(m.isp, 0)} s`);
        B.olc('oran', `${sayi(m.isp / KIM.isp, 2)} ×`); B.olc('kok', `${sayi(Math.sqrt((D.Tc / m.M) / (KIM.Tc / KIM.M)), 2)} ×`); B.olc('m', `${sayi(m.M, 2)} g/mol`); B.olc('mdot', `${sayi(m.mdot, 1)} kg/s`); B.olc('F', `${sayi(m.F / 1000, 0)} kN`); B.olc('gir', g.giris); B.olc('not', g.not);
        B.isaret(dar ? [{ no: 1, metin: '', capa: [G.X(2900), G.Y(ispHesap(2900, D.eps, 'H2'))], yer: [-10, -24] }, { no: 3, metin: '', capa: [G.X(2900), G.Y(ispHesap(2900, D.eps, 'NH3'))], yer: [0, 26] }] : [
          { no: 1, metin: 'hafif egzoz: M = 2', capa: [G.X(2900), G.Y(ispHesap(2900, D.eps, 'H2'))], yer: [-90, -34] },
          { no: 2, metin: 'sıcaklık yakıtla sınırlı', capa: [G.X(D.Tc), P.y + P.h * 0.1], yer: [-120, 0] },
          { no: 3, metin: 'ağır egzoz: kimyasal düzey', capa: [G.X(2300), G.Y(ispHesap(2300, D.eps, 'NH3'))], yer: [40, 50] },
        ]);
      },
    };
  },

  /* ═════════════ 5 · Program ve görev ═════════════ */
  gorev(B) {
    let sl = {};
    const xe = PROGRAM[0], mx = motor({ P: xe.P, Tc: xe.Tc, pc: xe.pc, eps: 100, gaz: 'H2' });
    return {
      anaFikir: `Model, NERVA XE Prime'ın kaynaklı gücü ve oda sıcaklığından ${sayi(mx.mdot, 1)} kg/s hidrojen ve ${sayi(mx.isp, 0)} s bulur (yayımlanan ${String(xe.mdot).replace('.', ',')} kg/s ve ${xe.isp} s); iki kat Isp, aynı kütle oranında iki kat Δv demektir — bedeli ağır reaktördür.`,
      ozet: 'Solda kaynaklı program noktaları ile bu sayfanın modeli yan yana (model: aynı güç ve oda sıcaklığı, ε 100 varsayımı; fark yüzdesi beyanlıdır). Sağda Tsiolkovsky: aynı kütle oranında nükleer termal ve LOX/LH₂ kademesinin Δv\'si.',
      buyukAd: 'Δv (nükleer termal, seçili kütle oranı)',
      olculer: [['dvk', 'Δv (LOX/LH₂, aynı kütle oranı)', true], ['kes', 'İtici kütle kesri (ikisi de)'], ['r2', 'Aynı Δv için LOX/LH₂ kütle oranı'], ['tw', 'XE Prime itki/ağırlık (kaynaklı sayılardan)'], ['twk', 'Tipik itki/ağırlık: NTR / kimyasal (kaynaklı)']],
      isaretler: [
        { no: 1, baslik: 'Kaynak ↔ model', metin: 'Model debiyi enerji dengesinden, Isp\'yi ideal lüleden verir. XE Prime ve Phoebus 2A debileri %5 içinde tutar. Pewee\'de model debisi kaynak tablosundakinden çok düşüktür (tablo değeri hangi akışları kapsıyor belirtilmemiş) ve Isp %5 kadar yüksektir; bu nokta kapı dışında bırakılmış, farkı olduğu gibi gösterilmiştir. NERVA sayfasında XE Prime debisi metinde 35,8, tabloda 32,8 kg/s\'dir.' },
        { no: 2, baslik: 'Tsiolkovsky', metin: 'Δv = g₀·Isp·ln(m₀/m_son). Isp iki katına çıkınca aynı tanklarla Δv iki katına çıkar; ya da aynı Δv için gereken itici kesri belirgin biçimde düşer.' },
        { no: 3, baslik: 'Bedel: kütle ve hacim', metin: `Reaktör ağırdır: XE Prime ${binlik(xe.kutle)} kg kuru kütleyle ${sayi(xe.F / 1000, 0)} kN verir. Nükleer termal motorların itki/ağırlık oranı ≈ ${ITKI_AGIRLIK.ntr}:1, kimyasallarınki ≈ ${ITKI_AGIRLIK.kimyasal}:1 düzeyindedir (kaynaklı). Ayrıca yalnız hidrojen taşındığı için tanklar çok hacimlidir. Karşılaştırma aynı kütle oranını varsayar; gerçek kademe kuru kütleleri farklıdır.` },
      ],
      yontem: 'Tablodaki model sütunu: motor({P, Tc, pc, ε = 100}) — pc verilmeyen satırlarda 3,5 MPa (Isp\'yi etkilemez: ideal vakum). Fark = (model − kaynak)/kaynak. Δv eğrileri: nükleer termal için seçili Tc ve ε\'daki ideal Isp, kimyasal için atlasın LOX/LH₂ değeri.',
      kaynak: `${KAYNAK} İtki/ağırlık oranları: ${WIKI_T} ("approximately 7:1", "on the order of 70:1").`,
      denetim(kap) {
        sl.oran = kaydirici(kap, 'Kütle oranı m₀/m_son', { anahtar: 'oran', min: 1.5, max: 8, adim: 0.1, deger: D.oran, bicim: (v) => sayi(v, 1) }, (v) => { D.oran = v; B.yenidenCiz(); });
        sl.Tc = kayTc(kap, B); sl.eps = kayEps(kap, B);
      },
      sec() { sl.oran?.yaz(D.oran); sl.Tc?.yaz(D.Tc); sl.eps?.yaz(D.eps); },
      ciz() {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const isp = ispHesap(D.Tc, D.eps, 'H2'), dvN = tsiolkovsky(isp, D.oran), dvK = tsiolkovsky(KIM.isp, D.oran);
        /* sol: program tablosu */
        const tw = dar ? K.w : Math.min(K.w * 0.56, 610), ty = K.y + 18, sat = dar ? 46 : 58;
        const kol = dar ? [0, 0.42, 0.72] : [0, 0.30, 0.545, 0.79];
        const bas = dar ? ['program', 'ṁ (kg/s)', 'Isp (s)'] : ['program · güç · Tc', 'ṁ (kg/s)', 'Isp (s)', 'F (kN)'];
        bas.forEach((b, i) => yaz(c, b, K.x + tw * kol[i], ty, { boy: 12, mono: true, renk: R.soluk, hale: false }));
        const fark = (mo, ka) => (ka ? ` (${mo >= ka ? '+' : '−'}${sayi(Math.abs(100 * (mo - ka) / ka), 0)} %)` : '');
        let ilkY = 0;
        PROGRAM.forEach((p, i) => {
          const y0 = ty + 14 + i * sat; if (i === 0) ilkY = y0;
          c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(K.x, y0 + 0.5); c.lineTo(K.x + tw, y0 + 0.5); c.stroke();
          const mm = p.Tc ? motor({ P: p.P, Tc: p.Tc, pc: p.pc ?? 3.5e6, eps: 100, gaz: 'H2' }) : null;
          yaz(c, p.ad, K.x, y0 + 20, { boy: 13, kalin: 600, hale: false });
          yaz(c, dar ? `${binlik(p.P / 1e6)} MW` : `${binlik(p.P / 1e6)} MW · ${p.Tc ? binlik(p.Tc) + ' K' : 'Tc verilmemiş'}`, K.x, y0 + 38, { boy: 12, mono: true, renk: R.soluk, hale: false });
          const hucre = (j, ka, mo, b = 1) => {
            const xx = K.x + tw * kol[j];
            yaz(c, ka != null ? `kaynak ${sayi(ka, b)}` : 'kaynak —', xx, y0 + 20, { boy: 12, mono: true, hale: false });
            yaz(c, mo != null ? `model ${sayi(mo, b)}${dar ? '' : fark(mo, ka)}` : 'model —', xx, y0 + 38, { boy: 12, mono: true, renk: R.k1, hale: false });
          };
          hucre(1, p.id === 'pewee' ? 18.8 : p.mdot, mm?.mdot); hucre(2, p.isp, mm?.isp, 0); if (!dar) hucre(3, p.F ? p.F / 1000 : null, mm ? mm.F / 1000 : null, 0);
        });
        const tabAlt = ty + 14 + PROGRAM.length * sat;
        if (!dar) { yaz(c, 'model: aynı güç ve Tc, ε = 100 (varsayım)', K.x, tabAlt + 18, { boy: 12, mono: true, renk: R.k1, hale: false }); yaz(c, 'kaynak: Wikipedia "NERVA" ve "Project Rover"', K.x, tabAlt + 36, { boy: 12, mono: true, renk: R.soluk, hale: false }); }
        /* sağ: Δv(R) */
        const gx = dar ? K.x + 50 : K.x + tw + 70, gy = dar ? tabAlt + 34 : K.y + 26, P = { x: gx, y: gy, w: K.x + K.w - gx - (dar ? 78 : 130), h: K.y + K.h - gy - 40 };
        const dmax = Math.ceil(tsiolkovsky(Math.max(isp, 900), 8) / 5000) * 5;
        const G = grafik(c, P, { x0: 1, x1: 8, y0: 0, y1: dmax, xTik: [1, 2, 3, 4, 5, 6, 7, 8].filter((v) => !dar || v % 2 === 0).map((v) => [v, String(v)]), yTik: guzelTikler(0, dmax, 4).tik, xAd: 'kütle oranı m₀/m_son', yAd: 'Δv (km/s)' });
        const ciz = (I, renk, kal) => { const pts = []; for (let r = 1; r <= 8.001; r += 0.1) pts.push([G.X(r), G.Y(tsiolkovsky(I, r) / 1000)]); egri(c, pts, { renk, kalin: kal }); return pts[pts.length - 1][1]; };
        const yN = ciz(isp, R.k1, 2.6), yK = ciz(KIM.isp, R.k2, 2.2);
        etiketleriDiz(c, [{ x: G.X(8) + 8, y: yN, metin: dar ? 'NTR' : `NTR ${sayi(isp, 0)} s`, renk: R.k1 }, { x: G.X(8) + 8, y: yK, metin: dar ? 'LOX/LH₂' : `LOX/LH₂ ${sayi(KIM.isp, 0)} s`, renk: R.k2 }], { boy: 12, aralik: 16 });
        imlec(c, G.X(D.oran), P.y, P.y + P.h); nokta(c, G.X(D.oran), G.Y(dvN / 1000), 5, R.vurgu); nokta(c, G.X(D.oran), G.Y(dvK / 1000), 4, R.k2);
        B.buyuk(`${sayi(dvN / 1000, 2)} km/s`);
        B.olc('dvk', `${sayi(dvK / 1000, 2)} km/s`); B.olc('kes', `% ${sayi(100 * (1 - 1 / D.oran), 0)}`); B.olc('r2', sayi(kutleOrani(KIM.isp, dvN), 1)); B.olc('tw', sayi(xe.F / (xe.kutle * G0), 2)); B.olc('twk', `≈ ${ITKI_AGIRLIK.ntr}:1 / ≈ ${ITKI_AGIRLIK.kimyasal}:1`);
        B.isaret(dar ? [{ no: 2, metin: '', capa: [G.X(D.oran), G.Y(dvN / 1000)], yer: [-26, -20] }] : [
          { no: 1, metin: 'kaynak ↔ model farkı beyanlı', capa: [K.x + tw * 0.42, tabAlt + 46], yer: [0, 40] },
          { no: 2, metin: `aynı oranda ${sayi(dvN / dvK, 1)} × Δv`, capa: [G.X(D.oran), G.Y(dvN / 1000)], yer: [-110, -46] },
        ]);
        void iticiKesri;
      },
    };
  },
};

/** Lüle renklendirmesi için alan oranından Mach (süpersonik dal, ikiye bölme). */
function machYaklasik(ar, g) {
  let lo = 1, hi = 30;
  for (let i = 0; i < 40; i++) { const M = 0.5 * (lo + hi), a = (1 / M) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * M * M)) ** ((g + 1) / (2 * (g - 1))); if (a < ar) lo = M; else hi = M; }
  return 0.5 * (lo + hi);
}
