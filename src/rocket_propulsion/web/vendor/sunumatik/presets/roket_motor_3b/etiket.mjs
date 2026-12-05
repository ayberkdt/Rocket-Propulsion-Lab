/* etiket.mjs — liderli 3B etiketler (HTML .r3-etiketler + SVG .r3-liderler). roket_parca_3b/etiket.mjs kopyası (2026-12-05; aynı düzen).
 * Kural (ux-yasalari): görünüm başına ≤ 7 etiket; etiketler birbirine ve başlık bloğuna binmez. Yerleşim her karede:
 *   1. çapa noktası ekrana izdüşer; kameranın arkasındaki çapa gizlenir
 *   2. ekranın sol yarısındaki çapanın etiketi solda (sağa yaslı), sağdakiler sağda; nesnenin dünya kutusu verildiyse
 *      sütunlar kutunun ekran izdüşümünün DIŞINA dizilir (etiket parçanın üstüne binmez, lider uzar)
 *   3. her sütunda y'ye göre sıralanır, en az (yükseklik + 8 px) aralıkla aşağı itilir; başlık bloğu ve alt durum
 *      satırı yasak bölgedir; taşan sütun yukarı geri itilir
 *   4. lider: çapa → dirsek → etiket kenarı (SVG polyline), çapada küçük nokta. */
import { tagLabel, labelOff } from '../core/label-layout.mjs';
const NS = 'http://www.w3.org/2000/svg';
export function etiketKatmani({ kap, ul, svg, baslik, altYasak = 44 }) {
  let liste = [], kutu = null;
  function kur(etiketler = [], dunyaKutusu = null) {
    kutu = dunyaKutusu;
    ul.textContent = ''; svg.textContent = '';
    liste = etiketler.slice(0, 7).map((e, i) => {
      const li = document.createElement('li'); li.className = 'r3-etiket';
      tagLabel(li, e.oncelik ?? (i < 3 ? 1 : 2));   /* Labels control (core/label-control.mjs): the first three are key unless the page says otherwise */
      const b = document.createElement('b'); b.textContent = e.ad; li.append(b);
      const s = document.createElement('span'); li.append(s);
      ul.append(li);
      const pl = document.createElementNS(NS, 'polyline'), c = document.createElementNS(NS, 'circle'); c.setAttribute('r', '2.5');
      svg.append(pl, c);
      return { e, li, s, pl, c, altMetin: '' };
    });
  }
  function guncelle(kamera, THREE) {
    if (!liste.length) return;
    const W = kap.clientWidth, H = kap.clientHeight, kr = kap.getBoundingClientRect(), br = baslik.getBoundingClientRect();
    const bb = { x0: br.left - kr.left - 12, x1: br.right - kr.left + 12, y0: br.top - kr.top - 12, y1: br.bottom - kr.top + 12 };
    const p = new THREE.Vector3(), sutun = { sol: [], sag: [] };
    for (const o of liste) {
      const a = o.e.alt ? o.e.alt() : '';
      if (a !== o.altMetin) { o.s.textContent = a; o.altMetin = a; o.s.hidden = !a; }
      o.e.nokta(p); p.project(kamera);
      o.gor = p.z < 1 && Math.abs(p.x) < 1.2 && Math.abs(p.y) < 1.2 && !labelOff(o.li);   // hidden by the Labels control: no slot, no leader
      o.ax = (p.x * 0.5 + 0.5) * W; o.ay = (-p.y * 0.5 + 0.5) * H;
      o.w = o.li.offsetWidth; o.h = o.li.offsetHeight;
      if (o.gor) (o.e.taraf ?? (o.ax < W * 0.5 ? 'sol' : 'sag')) === 'sol' ? sutun.sol.push(o) : sutun.sag.push(o);
      o.li.hidden = !o.gor; o.pl.style.display = o.c.style.display = o.gor ? '' : 'none';
    }
    /* nesne kutusunun ekran izdüşümü (8 köşe) */
    let kx0 = null, kx1 = null;
    if (kutu) {
      kx0 = Infinity; kx1 = -Infinity;
      for (let i = 0; i < 8; i++) { p.set(i & 1 ? kutu.max.x : kutu.min.x, i & 2 ? kutu.max.y : kutu.min.y, i & 4 ? kutu.max.z : kutu.min.z).project(kamera); const x = (p.x * 0.5 + 0.5) * W; kx0 = Math.min(kx0, x); kx1 = Math.max(kx1, x); }
      const orta = (kx0 + kx1) / 2; for (const s of [sutun.sol, sutun.sag]) s.length = 0;
      for (const o of liste) if (o.gor) (o.e.taraf ?? (o.ax < orta ? 'sol' : 'sag')) === 'sol' ? sutun.sol.push(o) : sutun.sag.push(o);
    }
    for (const [taraf, s] of Object.entries(sutun)) {
      s.sort((a, b) => a.ay - b.ay);
      for (const o of s) {
        const ofs = o.e.ofs ?? 56;
        if (kutu) o.x = taraf === 'sol' ? Math.max(24, Math.min(o.ax - ofs, kx0 - 20) - o.w) : Math.min(W - 24 - o.w, Math.max(o.ax + ofs, kx1 + 20));
        else o.x = taraf === 'sol' ? Math.max(24, o.ax - ofs - o.w) : Math.min(W - 24 - o.w, o.ax + ofs);
        o.y = o.ay - o.h / 2;
      }
      /* aşağı it: sıra, başlık bloğu */
      let alt = -Infinity;
      for (const o of s) {
        o.y = Math.max(o.y, alt + 8);
        const kesisir = () => o.x < bb.x1 && o.x + o.w > bb.x0 && o.y < bb.y1 && o.y + o.h > bb.y0;
        if (kesisir()) o.y = bb.y1;
        alt = o.y + o.h;
      }
      /* taşma: alttan yukarı it (başlık bloğuna yeniden girerse sütun sağa/sola kayar) */
      let ust = H - altYasak;
      for (let i = s.length - 1; i >= 0; i--) { const o = s[i]; if (o.y + o.h > ust) o.y = ust - o.h; ust = o.y - 8; }
      for (const o of s) {
        if (o.x < bb.x1 && o.x + o.w > bb.x0 && o.y < bb.y1 && o.y + o.h > bb.y0) o.x = taraf === 'sol' ? bb.x1 : o.x;
        o.li.style.transform = `translate(${o.x.toFixed(1)}px, ${o.y.toFixed(1)}px)`;
        const ex = taraf === 'sol' ? o.x + o.w + 6 : o.x - 6, ey = o.y + Math.min(o.h / 2, 10);
        const dx = taraf === 'sol' ? ex + 14 : ex - 14;
        o.pl.setAttribute('points', `${o.ax.toFixed(1)},${o.ay.toFixed(1)} ${dx.toFixed(1)},${ey.toFixed(1)} ${ex.toFixed(1)},${ey.toFixed(1)}`);
        o.c.setAttribute('cx', o.ax.toFixed(1)); o.c.setAttribute('cy', o.ay.toFixed(1));
      }
    }
  }
  return { kur, guncelle, get sayi() { return liste.length; } };
}
