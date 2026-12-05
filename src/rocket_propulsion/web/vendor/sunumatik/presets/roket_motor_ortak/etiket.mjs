/* etiket.mjs — 3B roket_motor_* sahnelerinde ÇAKIŞMASIZ liderli etiket sütunu + kamerayı serbest dikdörtgene sığdırma.
 *
 * Sorun (2026-11-14 kareleri): etiketler çapanın hemen yanına yazılıyordu → gövdenin, başlığın ve birbirlerinin üstüne
 * biniyor, dar ekranda sağdan kırpılıyordu; kamera da modeli bütün tuvale yaydığı için başlık ve lejantla çakışıyordu.
 * Çözüm: tuvalin sağında bir ETİKET SÜTUNU ayrılır (gövde oraya hiç girmez: kamera, modelin köşe noktalarını sütunun ve
 * lejant bandının dışında kalan dikdörtgene sığdırır); etiketler çapa y'sine göre sıralanıp dikeyde itilerek dizilir,
 * her biri çapasına tek doğru parçasıyla (lider) bağlanır. Sıra korunur → liderler kesişmez.
 *
 * THREE içe aktarılmaz (vektörler kameranın kendi sınıfından türetilir); lider çizgisi SVG değil HTML'dir, çünkü
 * core/mobile.css dar ekranda bütün <svg>'lere height: auto verir ve kaplama SVG'sini çökertir. */

/** Tuvalde serbest dikdörtgen: sağda etiket sütunu, altta lejant bandı. */
export function serbestAlan(w, h, { lejant = true, sutun = true } = {}) {
  const dar = w < 560;
  const sag = sutun ? Math.round(Math.max(dar ? 128 : 200, Math.min(268, w * (dar ? 0.36 : 0.26)))) : (dar ? 8 : 20);
  return { w, h, sol: dar ? 8 : 20, sag, ust: 10, alt: lejant ? (dar ? 100 : 92) : 14, dar };
}

/** Bir Box3'ün sekiz köşesi (dünya koordinatı). */
export function kutuKoseleri(kutu) {
  const V = kutu.min.constructor, o = [];
  for (const x of [kutu.min.x, kutu.max.x]) for (const y of [kutu.min.y, kutu.max.y]) for (const z of [kutu.min.z, kutu.max.z]) o.push(new V(x, y, z));
  return o;
}

/** Kamerayı `hedef`e `yon` doğrultusundan bakacak ve `noktalar`ın hepsi serbest dikdörtgene (A) sığacak EN KISA uzaklığa
 *  koyar. Görüş kaydırması (setViewOffset) hedefi serbest dikdörtgenin ortasına taşır. Dönüş: { konum, d }.
 *  `uygula: false` ise kamera eski yerine döner (yalnız hedef konum hesaplanır — yumuşak geçiş için). */
export function kameraSigdir(kamera, hedef, yon, noktalar, A, { pay = 0.96, uygula = true } = {}) {
  const V = hedef.constructor, y = new V(yon.x, yon.y, yon.z).normalize();
  const eskiP = kamera.position.clone(), eskiQ = kamera.quaternion.clone();
  const { w, h } = A, x0 = A.sol, x1 = w - A.sag, y0 = A.ust, y1 = h - A.alt;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, yw = (x1 - x0) / 2 * pay, yh = (y1 - y0) / 2 * pay;
  kamera.aspect = w / h;
  kamera.setViewOffset(w, h, w / 2 - cx, h / 2 - cy, w, h);
  const p = new V();
  const sigar = d => {
    kamera.position.copy(hedef).addScaledVector(y, d); kamera.lookAt(hedef);
    kamera.near = d / 200; kamera.far = d * 20; kamera.updateProjectionMatrix(); kamera.updateMatrixWorld(true);
    for (const n of noktalar) {
      p.copy(n).project(kamera);
      if (!(p.z > -1 && p.z < 1)) return false;
      const px = (p.x * 0.5 + 0.5) * w, py = (-p.y * 0.5 + 0.5) * h;
      if (Math.abs(px - cx) > yw || Math.abs(py - cy) > yh) return false;
    }
    return true;
  };
  let hi = 0.05; for (let i = 0; i < 40 && !sigar(hi); i++) hi *= 1.6;
  let lo = hi / 1.6;
  for (let i = 0; i < 28; i++) { const m = 0.5 * (lo + hi); if (sigar(m)) hi = m; else lo = m; }
  sigar(hi);
  const konum = kamera.position.clone();
  if (!uygula) { kamera.position.copy(eskiP); kamera.quaternion.copy(eskiQ); kamera.updateMatrixWorld(true); }
  return { konum, d: hi };
}

/** Etiket katmanı: var olan <ul class="rm-etiketler">'i kullanır, liderleri aynı kaba HTML olarak ekler. */
export function etiketKatmani(ul) {
  const lider = document.createElement('div'); lider.className = 'rm-liderler'; lider.setAttribute('aria-hidden', 'true');
  ul.parentNode.insertBefore(lider, ul);
  return { ul, lider, dugum: new Map() };
}

/** maddeler: [{ k, ad, alt, x, y }] — x, y çapanın tuval içi piksel konumu. A: serbestAlan çıktısı.
 *  Görünmeyen (listede olmayan) etiketler kaldırılır. Dönüş: yerleştirilen kutular [{ k, x, y, w, h }]. */
import { tagLabel, labelOff } from '../core/label-layout.mjs';
export function etiketYerlestir(K, maddeler, A) {
  const gen = A.sag - 18, x0 = A.w - A.sag + 8, var_ = new Set();
  const liste = [];
  let sira = 0;
  for (const m of maddeler) {
    const si = sira++;
    if (!(m.x > -50 && m.x < A.w + 50 && m.y > -50 && m.y < A.h + 50)) continue;
    let d = K.dugum.get(m.k);
    if (!d) {
      d = { li: document.createElement('li'), cizgi: document.createElement('i'), nokta: document.createElement('i'), metin: null, gen: 0, h: 0 };
      d.li.className = 'rm-etiket rm-etiket--sutun'; d.cizgi.className = 'rm-lider-cizgi'; d.nokta.className = 'rm-lider-nokta';
      tagLabel(d.li, m.oncelik ?? (si < 3 ? 1 : 2));   /* Labels control: the first three are key */
      K.ul.appendChild(d.li); K.lider.append(d.cizgi, d.nokta); K.dugum.set(m.k, d);
    }
    if (labelOff(d.li)) { d.cizgi.style.display = d.nokta.style.display = 'none'; var_.add(m.k); continue; }   // hidden by the control: no slot
    d.cizgi.style.display = d.nokta.style.display = '';
    const metin = `${m.ad}\u0001${m.alt ?? ''}`;
    if (d.metin !== metin || d.gen !== gen) {
      d.li.replaceChildren(document.createTextNode(m.ad));
      if (m.alt) d.li.appendChild(Object.assign(document.createElement('span'), { textContent: m.alt }));
      d.li.style.maxWidth = `${gen}px`; d.metin = metin; d.gen = gen;
    }
    d.h = d.li.offsetHeight || 40;   // her çağrıda: web yazı tipi geç yüklenince satır sayısı (yükseklik) değişir
    var_.add(m.k); liste.push({ m, d });
  }
  for (const [k, d] of K.dugum) if (!var_.has(k)) { d.li.remove(); d.cizgi.remove(); d.nokta.remove(); K.dugum.delete(k); }
  liste.sort((a, b) => a.m.y - b.m.y);
  const ara = 6, ust = A.ust, altSinir = A.h - 8;
  let y = ust;
  for (const e of liste) { e.y = Math.max(y, e.m.y - e.d.h / 2); y = e.y + e.d.h + ara; }
  /* alttan taşarsa geriye doğru it */
  let tavan = altSinir;
  for (let i = liste.length - 1; i >= 0; i--) { const e = liste[i]; if (e.y + e.d.h > tavan) e.y = tavan - e.d.h; tavan = e.y - ara; }
  const out = [];
  for (const e of liste) {
    const { d, m } = e, yy = Math.round(Math.max(ust, e.y));
    d.li.style.transform = `translate(${x0}px, ${yy}px)`;
    const ax = m.x, ay = m.y, bx = x0 - 3, by = yy + Math.min(13, d.h / 2), L = Math.hypot(bx - ax, by - ay), aci = Math.atan2(by - ay, bx - ax);
    d.cizgi.style.width = `${L.toFixed(1)}px`; d.cizgi.style.transform = `translate(${ax.toFixed(1)}px, ${ay.toFixed(1)}px) rotate(${aci.toFixed(4)}rad)`;
    d.nokta.style.transform = `translate(${(ax - 3).toFixed(1)}px, ${(ay - 3).toFixed(1)}px)`;
    out.push({ k: m.k, x: x0, y: yy, w: gen, h: d.h });
  }
  return out;
}
