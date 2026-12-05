/* renk.mjs — roket_motor_* sahnelerinin ortak renk kuralları (saf modül).
 * Kategorik: datawiz "gece" koyu teması (gök, altın, somon, orkide) — `paletDenetle` zemin #0b0f17'de 0 HATA,
 * 1 UYARI (tritan somon~orkide ΔE00 9,3; ikisi hiçbir grafikte yalnız renkle ayrılmaz: her seri doğrudan etiketli).
 * Sıcaklık: anlamlı merkezli (ortam 300 K) ıraksak ölçek, log T. Uçlar ve merkez datawiz gece koyu tonları; merkez
 * gri #8c919b koyu zeminde görünür kalsın diye seçildi (koyu merkezli ıraksak harita ortam sıcaklığındaki akışı
 * zemine gömerdi). */
export const RENK = Object.freeze({ oks: '#5ebafc', yak: '#edca68', sicak: '#e99375', elek: '#c98ac6', he: '#b5e5c7', murekkep: '#e9ebef', soluk: '#9aa1ad', cizgi: '#262c38', zemin: '#0b0f17' });

const DURAK = [[20, '#9bd3ff'], [90, '#5ebafc'], [300, '#8c919b'], [900, '#e99375'], [3600, '#f3dda1']];
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const DURAK_RGB = DURAK.map(([T, h]) => [Math.log(T), hex(h)]);
export const SICAKLIK_DURAKLARI = DURAK;
/** T (K) → 'rgb(r,g,b)'. log T üzerinde doğrusal ara değer; 20–3600 K dışı uca kırpılır. */
export function sicaklikRengi(T, dizi = false) {
  const x = Math.log(Math.min(3600, Math.max(20, T)));
  let i = 0; while (i < DURAK_RGB.length - 2 && DURAK_RGB[i + 1][0] < x) i++;
  const [xa, a] = DURAK_RGB[i], [xb, b] = DURAK_RGB[i + 1], u = (x - xa) / (xb - xa);
  const c = a.map((v, k) => Math.round(v + (b[k] - v) * u));
  return dizi ? c : `rgb(${c[0]},${c[1]},${c[2]})`;
}
/** Lejant için CSS degradesi (log T ekseni, sol 20 K → sağ 3600 K). */
export function sicaklikDegradesi() {
  const x0 = Math.log(20), x1 = Math.log(3600);
  return `linear-gradient(90deg, ${DURAK.map(([T, h]) => `${h} ${((Math.log(T) - x0) / (x1 - x0) * 100).toFixed(1)}%`).join(', ')})`;
}

/** Ondalıklı sayı yazımı. core/tr-bicim.mjs '1.501' gibi 1–3 hane + 3 haneyi binlik sayar ve çevirmez; bu yüzden üç
 *  ondalıklı değerler Türkçe sayfada virgülle doğrudan yazılır (İngilizce seçiliyse dil.js lang="en" yapar → nokta). */
export function ondalik(n, d) {
  const s = Number(n).toFixed(d);
  return typeof document !== 'undefined' && document.documentElement.lang === 'tr' ? s.replace('.', ',') : s;
}
