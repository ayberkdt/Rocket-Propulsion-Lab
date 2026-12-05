/* grafik.mjs — panel içi SVG grafikleri (bölüm 3): üst üste iki panelli profil grafiği (ortak x, boğaz çizgisi, kesit imleci,
 * doğrudan seri etiketi; lejant yok) ve duvar kesiti büyüteci (katmanlar + sıcaklık çizgisi). Renkler roket_motor_ortak/renk.mjs
 * RENK (sicak / yak / oks / soluk), yazı 12 px (kabuk kümesi). Eksenler: x = eksenel konum (mm, boğaz = 0). */
import { RENK, ondalik } from '../roket_motor_ortak/renk.mjs';

const NS = 'http://www.w3.org/2000/svg';
const el = (ad, at = {}, ust = null) => { const e = document.createElementNS(NS, ad); for (const [k, v] of Object.entries(at)) e.setAttribute(k, v); if (ust) ust.append(e); return e; };
const yazi = (ust, x, y, s, at = {}) => { const t = el('text', { x, y, ...at }, ust); t.textContent = s; return t; };
/** Okunur tik değerleri (1-2-5 adımı). */
export function tikler(a, b, n = 4) {
  const ham = (b - a) / Math.max(1, n), us = 10 ** Math.floor(Math.log10(Math.abs(ham) || 1)), k = ham / us, adim = (k <= 1 ? 1 : k <= 2 ? 2 : k <= 5 ? 5 : 10) * us;
  const o = []; for (let v = Math.ceil(a / adim) * adim; v <= b + 1e-9 * adim; v += adim) o.push(Math.abs(v) < adim * 1e-9 ? 0 : v);
  return { o, adim };
}
const bas = (v, adim) => ondalik(v, adim >= 1 ? 0 : Math.min(2, Math.ceil(-Math.log10(adim))));

/**
 * İki panelli profil grafiği. paneller: [{ yAd, birim, seriler: [{ ad, renkAd, kesik?, pts: [[x_m, y]] }], yatay?: [{ y, ad }] }].
 * xIm: kesit imleci (m), null → yok. Döner: { tepe: [{ panel, x, y }] } (sınama için).
 */
export function profilGrafik(svg, paneller, { xIm = null, W = 312, Hp = 96, bosluk = 26 } = {}) {
  svg.textContent = '';
  const solP = 44, sagP = 88, ust = 18, alt = 34, H = paneller.length * (Hp + ust) + (paneller.length - 1) * (bosluk - ust) + alt;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('class', 'm3-grafik');
  let x0 = Infinity, x1 = -Infinity;
  for (const p of paneller) for (const s of p.seriler) for (const [x] of s.pts) { x0 = Math.min(x0, x * 1e3); x1 = Math.max(x1, x * 1e3); }
  const X = (xmm) => solP + (xmm - x0) / (x1 - x0 || 1) * (W - solP - sagP), sonuc = { tepe: [] };
  paneller.forEach((p, k) => {
    const yT = k * (Hp + bosluk), y0 = yT + ust, y1 = y0 + Hp;
    let a = Infinity, b = -Infinity;
    for (const s of p.seriler) for (const [, v] of s.pts) if (Number.isFinite(v)) { a = Math.min(a, v); b = Math.max(b, v); }
    for (const h of p.yatay ?? []) { a = Math.min(a, h.y); b = Math.max(b, h.y); }
    if (a > 0 && a < 0.35 * b) a = 0;                    // sıfıra yakınsa sıfırdan başlat
    const pay = (b - a) * 0.08 || 1; b += pay; if (a !== 0) a -= pay;
    const tk = tikler(a, b, 3), Yv = (v) => y1 - (v - a) / (b - a) * Hp;
    yazi(svg, solP, yT + 12, `${p.yAd}${p.birim ? ` (${p.birim})` : ''}`, { fill: RENK.murekkep });
    el('path', { d: `M${solP} ${y0}V${y1}H${W - sagP}`, class: 'm3-g-eksen' }, svg);
    for (const v of tk.o) { if (v < a || v > b) continue; yazi(svg, solP - 6, Yv(v) + 4, bas(v, tk.adim), { 'text-anchor': 'end' }); el('path', { d: `M${solP - 3} ${Yv(v)}H${solP}`, class: 'm3-g-eksen' }, svg); }
    if (x0 < 0 && x1 > 0) el('path', { d: `M${X(0)} ${y0}V${y1}`, class: 'm3-g-yatay' }, svg);
    if (xIm != null) el('path', { d: `M${X(xIm * 1e3)} ${y0}V${y1}`, class: 'm3-g-imlec' }, svg);
    for (const h of p.yatay ?? []) { el('path', { d: `M${solP} ${Yv(h.y)}H${W - sagP}`, class: 'm3-g-yatay' }, svg); }
    const uclar = [];
    for (const s of p.seriler) {
      const d = s.pts.filter(([, v]) => Number.isFinite(v)).map(([x, v], i) => `${i ? 'L' : 'M'}${X(x * 1e3).toFixed(1)} ${Yv(v).toFixed(1)}`).join('');
      el('path', { d, fill: 'none', stroke: RENK[s.renkAd] ?? RENK.murekkep, 'stroke-width': s.kesik ? 1.5 : 2, 'stroke-dasharray': s.kesik ? '4 3' : 'none' }, svg);
      const son = s.pts.at(-1); uclar.push({ ad: s.ad, y: Yv(son[1]), renk: RENK[s.renkAd] ?? RENK.murekkep });
      let ti = 0; s.pts.forEach(([, v], i) => { if (v > s.pts[ti][1]) ti = i; }); sonuc.tepe.push({ panel: k, seri: s.ad, x: s.pts[ti][0], y: s.pts[ti][1] });
    }
    for (const h of p.yatay ?? []) uclar.push({ ad: h.ad, y: Yv(h.y), renk: RENK.soluk });
    /* doğrudan etiketler: sağ kenarda, en az 13 px aralıkla (çakışma yok), panel sınırında kalır */
    uclar.sort((u, v) => u.y - v.y);
    for (let i = 0; i < uclar.length; i++) uclar[i].y = Math.max(uclar[i].y, i ? uclar[i - 1].y + 13 : y0 + 4);
    for (let i = uclar.length - 1; i >= 0; i--) uclar[i].y = Math.min(uclar[i].y, i < uclar.length - 1 ? uclar[i + 1].y - 13 : y1 - 4);   // en alt etiket eksen çizgisinin üstünde: x tik yazılarına değmesin
    for (const u of uclar) yazi(svg, W - sagP + 6, u.y + 4, u.ad, { fill: u.renk });
    if (k === paneller.length - 1) {
      const tx = tikler(x0, x1, 4);
      for (const v of tx.o) { yazi(svg, X(v), y1 + 16, bas(v, tx.adim), { 'text-anchor': 'middle' }); el('path', { d: `M${X(v)} ${y1}V${y1 + 3}`, class: 'm3-g-eksen' }, svg); }
      yazi(svg, solP, y1 + 31, 'x (mm) · boğaz = 0 · enjektör solda');
    }
  });
  return sonuc;
}

/**
 * Duvar kesiti büyüteci (rejeneratif / film): gaz sınır tabakası → astar → kanal (soğutucu) → ceket; sıcaklık çizgisi
 * Taw → Twg → Twc → Tb. k: { Taw, Twg, Twc, Tb, t, h } (mm). Katman genişlikleri okunurluk için sabit oranlı (GÖSTERİM).
 */
export function duvarGrafik(svg, k, { W = 312, H = 136 } = {}) {   // H: panelin ilk ekranına sığsın (1600×900)
  svg.textContent = ''; svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('class', 'm3-grafik');
  const solP = 44, sagP = 8, y0 = 22, y1 = H - 36, gen = W - solP - sagP;
  /* katman adı alt satırda, kalınlık onun altında: dar katmanda yazılar yan yana binmesin */
  const kat = [['gaz', '', 0.28, 'rgba(233,147,117,0.10)'], ['astar', `${ondalik(k.t, 1)} mm`, 0.2, 'rgba(184,112,60,0.35)'], ['kanal', `${ondalik(k.h, 1)} mm`, 0.32, 'rgba(94,186,252,0.14)'], ['ceket', '', 0.2, 'rgba(154,161,173,0.25)']];
  let x = solP; const sinir = [x];
  for (const [ad, kal, w, renk] of kat) { el('rect', { x, y: y0, width: w * gen, height: y1 - y0, fill: renk }, svg); yazi(svg, x + 4, y1 + 15, ad); if (kal) yazi(svg, x + 4, y1 + 29, kal); x += w * gen; sinir.push(x); }
  const Tmax = Math.max(k.Taw, k.Twg) * 1.05, Tmin = Math.min(k.Tb, k.Twc) * 0.8, Yv = (T) => y1 - (T - Tmin) / (Tmax - Tmin) * (y1 - y0);
  const pts = [[solP, k.Taw], [sinir[1] - 0.02 * gen, k.Taw * 0.97], [sinir[1], k.Twg], [sinir[2], k.Twc], [sinir[2] + 0.04 * gen, k.Tb], [sinir[3] - 0.04 * gen, k.Tb]];
  el('path', { d: pts.map(([px, T], i) => `${i ? 'L' : 'M'}${px.toFixed(1)} ${Yv(T).toFixed(1)}`).join(''), fill: 'none', stroke: RENK.sicak, 'stroke-width': 2 }, svg);
  for (const [px, T] of [pts[2], pts[3], pts[4]]) el('circle', { cx: px.toFixed(1), cy: Yv(T).toFixed(1), r: 2.5, fill: RENK.sicak }, svg);
  /* değer yazıları sabit satırlarda, kendi katmanlarının içinde (Taw gazda, Twg astarda, Twc ve Tb kanalda): eğri ne olursa olsun çakışmaz */
  const satir = (n) => y0 + 20 + 13 * n;
  for (const [px, n, s] of [[solP + 4, 0, `Taw ${Math.round(k.Taw)}`], [sinir[1] + 4, 1, `Twg ${Math.round(k.Twg)}`], [sinir[2] + 4, 2, `Twc ${Math.round(k.Twc)}`], [sinir[2] + 4, 3, `Tb ${Math.round(k.Tb)}`]])
    yazi(svg, px, satir(n), s, { fill: RENK.murekkep });
  yazi(svg, solP, 12, 'Duvar kesiti, seçili x · T (K)', { fill: RENK.murekkep });
  for (const T of tikler(Tmin, Tmax, 2).o) { if (T < Tmin || T > Tmax) continue; yazi(svg, solP - 6, Yv(T) + 4, String(Math.round(T)), { 'text-anchor': 'end' }); }
}
