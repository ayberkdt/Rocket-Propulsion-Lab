/* ml-renk.mjs — ML sayfalarının renk haritaları (koyu zemin için ayarlı).

   Sıralı haritalar (büyüklük: kayıp, genlik, olasılık) parlaklıkta tekdüze artar;
   ıraksak harita (işaretli değer: ağırlık, artık, mod katsayısı) ortada zemine yakın
   koyudur, iki ucu açık — sıfır "görünmez", büyüklük iki yönde parlar.
   scripts/validate-ml-cekirdek.mjs bu iki özelliği sınar. */

const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];

export const RENK_HARITALARI = {
  /* büyüklük — koyu mor → mercan → krem (magma ailesi) */
  magma: { tur: 'sirali', duraklar: [[0, '#0C0B14'], [0.16, '#2A1546'], [0.33, '#5B1F72'], [0.5, '#A23366'], [0.68, '#E25C4C'], [0.84, '#F9A36A'], [1, '#FCF2C5']] },
  /* büyüklük — gece mavisi → camgöbeği → açık sarı (viridis ailesi) */
  okyanus: { tur: 'sirali', duraklar: [[0, '#0E1420'], [0.25, '#1F3A5F'], [0.5, '#24797E'], [0.75, '#6DBE7A'], [1, '#EEE7A2']] },
  /* tek ton — öğrenilen/etkin olan, vurgu rengine doğru */
  sampanya: { tur: 'sirali', duraklar: [[0, '#121419'], [0.5, '#6B5A3A'], [1, '#F0D9A0']] },
  /* işaretli — buz mavisi ← koyu sıfır → bakır */
  buzAtes: { tur: 'iraksak', duraklar: [[0, '#A9D2F5'], [0.22, '#3E7DBA'], [0.5, '#1A1D24'], [0.78, '#C7653A'], [1, '#F6C99A']] },
};

const onbellek = new Map();
function tablo(ad) {
  if (onbellek.has(ad)) return onbellek.get(ad);
  const h = RENK_HARITALARI[ad] || RENK_HARITALARI.magma;
  const d = h.duraklar.map(([t, c]) => [t, hex(c)]);
  const T = new Uint8ClampedArray(256 * 3);
  for (let i = 0; i < 256; i++) {
    const t = i / 255;
    let k = 0;
    while (k < d.length - 2 && t > d[k + 1][0]) k++;
    const [t0, c0] = d[k], [t1, c1] = d[k + 1];
    const u = Math.min(1, Math.max(0, (t - t0) / (t1 - t0 || 1)));
    const s = u * u * (3 - 2 * u) * 0.35 + u * 0.65; // durak geçişlerini yumuşat, tekdüzeliği bozmadan
    for (let j = 0; j < 3; j++) T[i * 3 + j] = c0[j] + (c1[j] - c0[j]) * s;
  }
  onbellek.set(ad, T);
  return T;
}

/** t ∈ [0,1] → [r,g,b] (0–255). */
export function renk(ad, t) {
  const T = tablo(ad);
  const i = Math.max(0, Math.min(255, Math.round((Number.isFinite(t) ? t : 0) * 255)));
  return [T[i * 3], T[i * 3 + 1], T[i * 3 + 2]];
}

export const renkCss = (ad, t, alfa = 1) => {
  const [r, g, b] = renk(ad, t);
  return alfa >= 1 ? `rgb(${r},${g},${b})` : `rgba(${r},${g},${b},${alfa})`;
};

/** Değeri haritaya oturtur: sıralı → [lo,hi], ıraksak → simetrik ±m. */
export function normalle(ad, x, lo, hi) {
  const h = RENK_HARITALARI[ad] || RENK_HARITALARI.magma;
  if (h.tur === 'iraksak') {
    const m = Math.max(Math.abs(lo), Math.abs(hi)) || 1;
    return 0.5 + 0.5 * x / m;
  }
  return (x - lo) / ((hi - lo) || 1);
}

/** Değer dizisini RGBA piksel dizisine çevirir (ImageData için). */
export function pikseller(ad, degerler, lo, hi, alfa = 255) {
  const T = tablo(ad);
  const out = new Uint8ClampedArray(degerler.length * 4);
  for (let i = 0; i < degerler.length; i++) {
    const t = normalle(ad, degerler[i], lo, hi);
    const k = Math.max(0, Math.min(255, Math.round(t * 255))) * 3;
    out[i * 4] = T[k]; out[i * 4 + 1] = T[k + 1]; out[i * 4 + 2] = T[k + 2]; out[i * 4 + 3] = alfa;
  }
  return out;
}
