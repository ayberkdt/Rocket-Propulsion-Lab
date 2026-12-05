/* ROKET ANATOMİSİ — prosedürel dokular: renk + normal + pürüzlülük haritaları, tohumlu ve kusursuz döşenir.
 *
 * Her doku bir YÜKSEKLİK fonksiyonundan kurulur: h(u, v) ∈ [0, 1], u, v ∈ [0, 1) ve her iki yönde periyodik.
 * Normal haritası yükseklikten merkezî farkla (sarmalı komşulukla, dikişsiz) türetilir; böylece kabartma bump
 * haritasındaki gibi ışığa göre kaba değil, yüzey normali olarak okunur. Gürültüler (değer gürültüsü, Worley)
 * periyodik ızgarada kurulur: doku kenarında kırık yok.
 *
 * Saf kısım (yukseklik, normalden) DOM'suz sınanır; doku() yalnız tarayıcıda canvas kurar. */

/* ── tohumlu rastgele ve periyodik gürültüler ── */
export const tohum = s => () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
const frac = x => x - Math.floor(x);
const sstep = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const mod = (a, n) => ((a % n) + n) % n;

/** periyodik değer gürültüsü: n×n kafes, u, v ∈ [0, 1) */
export function degerGurultu(n, s = 1) {
  const r = tohum(s * 7919 + 13), K = Float32Array.from({ length: n * n }, r);
  return (u, v) => {
    const x = u * n, y = v * n, i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, a = fx * fx * (3 - 2 * fx), b = fy * fy * (3 - 2 * fy);
    const g = (p, q) => K[mod(q, n) * n + mod(p, n)];
    return (g(i, j) * (1 - a) + g(i + 1, j) * a) * (1 - b) + (g(i, j + 1) * (1 - a) + g(i + 1, j + 1) * a) * b;
  };
}
/** fBm: oktavlar 2× sıklık, yarı genlik; hepsi periyodik */
export function fbm(n, oktav = 4, s = 1) {
  const G = Array.from({ length: oktav }, (_, k) => degerGurultu(n << k, s + k));
  return (u, v) => { let t = 0, a = 0.5, top = 0; for (const g of G) { t += a * g(u, v); top += a; a *= 0.5; } return t / top; };
}
/** periyodik Worley: n×n hücre, her hücrede bir nokta; { f1, f2 } (hücre biriminde) */
export function worley(n, s = 1) {
  const r = tohum(s * 104729 + 7), P = Array.from({ length: n * n }, () => [r(), r()]);
  return (u, v) => {
    const x = u * n, y = v * n, i = Math.floor(x), j = Math.floor(y); let f1 = 9, f2 = 9;
    for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
      const p = P[mod(j + dj, n) * n + mod(i + di, n)], dx = i + di + p[0] - x, dy = j + dj + p[1] - y, d = Math.hypot(dx, dy);
      if (d < f1) { f2 = f1; f1 = d; } else if (d < f2) f2 = d;
    }
    return { f1, f2 };
  };
}

/* ── yükseklik fonksiyonları (her biri u, v → [0, 1]; periyodik) ── */
export const YUKSEKLIK = {
  /** izogrid: eşkenar üçgen kafes kaburgaları + düğüm göbekleri; nu × nv hücre (v yönü √3 periyodlu, tam döşenir) */
  izogrid({ nu = 6, nv = 3, kaburga = 0.07 } = {}) {
    const R3 = Math.sqrt(3);
    return (u, v) => {
      const x = u * nu, y = v * nv * R3;                          // kafes birimi a = 1
      const d0 = Math.abs(frac(y / (R3 / 2) + 0.5) - 0.5) * (R3 / 2);
      const t1 = (x * R3 / 2 + y * 0.5) / (R3 / 2), d1 = Math.abs(frac(t1 + 0.5) - 0.5) * (R3 / 2);
      const t2 = (-x * R3 / 2 + y * 0.5) / (R3 / 2), d2 = Math.abs(frac(t2 + 0.5) - 0.5) * (R3 / 2);
      const d = Math.min(d0, d1, d2), rib = 1 - sstep(kaburga * 0.55, kaburga, d);
      /* düğüm: üç ailenin ikisi birden yakınsa kesişim; göbek biraz daha yüksek ve yuvarlak */
      const dugum = 1 - sstep(kaburga * 1.4, kaburga * 2.3, Math.max(...[d0, d1, d2].sort((a, b) => a - b).slice(0, 2)));
      const cep = 0.12 * sstep(0.1, 0.4, d);                       // cep tabanı köşelere doğru hafif iç bükey (frezeleme)
      return Math.min(1, 0.15 + 0.75 * rib + 0.15 * dugum * rib - cep * (1 - rib));
    };
  },
  /** rejeneratif çan boruları: u yönünde n boru (silindirik kesit), v yönünde lehim bantları */
  boru({ n = 96 } = {}) { return (u) => { const f = frac(u * n) * 2 - 1; return Math.sqrt(Math.max(0, 1 - f * f)) * 0.9 + 0.1; }; },
  /** 2×2 dimi (twill) karbon örgü: n demet; demetler alttan/üstten geçer, her demet enine silindirik */
  dimi({ n = 24 } = {}) {
    return (u, v) => {
      const x = u * n, y = v * n, i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j;
      const ust = mod(i + j, 4) < 2, f = ust ? fx : fy;            // üstteki demetin enine profili
      const p = Math.sin(Math.PI * Math.min(Math.max(ust ? fy : fx, 0.04), 0.96));
      return (ust ? 0.55 : 0.35) + 0.4 * p * Math.sin(Math.PI * f) ** 0.5;
    };
  },
  /** MLI kırışığı: Worley yüzeyleri (her hücre bir düzlemsel faset, kenarlar kat izi) + ince gürültü */
  mli({ n = 9 } = {}) {
    const W = worley(n, 3), W2 = worley(n * 3, 5), N = fbm(16, 3, 9);
    return (u, v) => { const a = W(u, v), b = W2(u, v); return 0.55 * sstep(0, 0.55, a.f2 - a.f1) + 0.25 * sstep(0, 0.5, b.f2 - b.f1) + 0.2 * N(u, v); };
  },
  /** SOFI: püskürtme köpük hücreleri (küçük Worley çukurları) + püskürtme dalgası */
  kopuk({ n = 14 } = {}) {
    /* püskürtme köpük karnabahar gibi kabarır: iki ölçekte kabarcık (ters Worley f1) + geniş püskürtme dalgası */
    const W = worley(n, 11), W2 = worley(n * 3, 17), N = fbm(6, 4, 21);
    return (u, v) => { const a = W(u, v), b = W2(u, v); return 0.45 * (1 - Math.min(1, a.f1 * 1.25)) ** 1.5 + 0.25 * (1 - Math.min(1, b.f1 * 1.3)) ** 1.5 + 0.3 * N(u, v); };
  },
  /** güneş hücresi: n × n psödo-kare hücre (köşeleri kırpık), aralarda çukur */
  hucre({ n = 4 } = {}) {
    return (u, v) => { const fu = frac(u * n), fv = frac(v * n), k = Math.min(fu, 1 - fu, fv, 1 - fv), kose = Math.min(fu + fv, 2 - fu - fv, 1 - fu + fv, 1 + fu - fv); return sstep(0.012, 0.03, k) * sstep(0.08, 0.11, kose); };
  },
  /** akustik battaniye: kapitone yastıklar + dikiş çizgileri */
  kapitone({ nu = 8, nv = 6 } = {}) {
    return (u, v) => { const fu = frac(u * nu), fv = frac(v * nv), y = Math.sin(Math.PI * fu) * Math.sin(Math.PI * fv); return 0.15 + 0.85 * Math.sqrt(y); };
  },
  /** COPV sarımı: ±helis lifler (iki aile) */
  sarim({ n = 40, m = 14 } = {}) {
    return (u, v) => { const a = Math.abs(Math.sin(Math.PI * (u * n + v * m))), b = Math.abs(Math.sin(Math.PI * (u * n - v * m))); return 0.5 * Math.sqrt(a) * (mod(Math.floor(v * m * 2), 2) ? 1 : 0.85) + 0.5 * Math.sqrt(b) * 0.8; };
  },
  /** boya: portakal kabuğu + yatay kaynak dikişleri (v yönünde nv panel) + dikiş boyu perçin dizisi */
  boya({ nv = 6, perçin = 64 } = {}) {
    const N = fbm(32, 3, 31);
    return (u, v) => {
      const fv = frac(v * nv), dikis = sstep(0, 0.006, Math.min(fv, 1 - fv));
      const pu = frac(u * perçin) - 0.5, pv = (Math.min(fv, 1 - fv) - 0.018) * nv * perçin * 0.18;
      const percin = Math.max(0, 1 - Math.hypot(pu, pv) / 0.22);
      return 0.78 + 0.04 * N(u, v) + 0.18 * dikis - 0.18 + 0.12 * Math.sqrt(percin);
    };
  },
  /** OSR radyatör: n × n kare ayna karo, aralarda ince yapıştırma çizgisi */
  osr({ n = 8 } = {}) { return (u, v) => { const fu = frac(u * n), fv = frac(v * n); return sstep(0.01, 0.035, Math.min(fu, 1 - fu, fv, 1 - fv)); }; },
  /** düz gürültü (pürüzlülük çeşitlemesi için) */
  gurultu({ n = 16, oktav = 4, s = 1 } = {}) { return fbm(n, oktav, s); },
};

/** yükseklik ızgarası → normal haritası (RGBA8); sarmalı merkezî fark, güç = eğim ölçeği */
export function normalden(H, w, h, guc = 2) {
  const out = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const hx = H[y * w + mod(x + 1, w)] - H[y * w + mod(x - 1, w)], hy = H[mod(y + 1, h) * w + x] - H[mod(y - 1, h) * w + x];
    let nx = -hx * guc, ny = hy * guc, nz = 1; const L = Math.hypot(nx, ny, nz); nx /= L; ny /= L; nz /= L;
    const i = (y * w + x) * 4; out[i] = (nx * 0.5 + 0.5) * 255; out[i + 1] = (ny * 0.5 + 0.5) * 255; out[i + 2] = (nz * 0.5 + 0.5) * 255; out[i + 3] = 255;
  }
  return out;
}
/** önceden örneklenmiş periyodik ızgaradan en yakın değer (renk/pürüzlülük çeşitlemesi için ucuz gürültü) */
export function izgaraOrnek(H, n) { return (u, v) => H[(((Math.floor(v * n) % n) + n) % n) * n + (((Math.floor(u * n) % n) + n) % n)]; }
/** yükseklik fonksiyonunu w×h ızgarada örnekle */
export function yukseklik(f, w, h) { const H = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) H[y * w + x] = f((x + 0.5) / w, (y + 0.5) / h); return H; }

/** tarayıcıda: { renk?, normal, purus? } THREE dokuları. renk(h, u, v) → [r, g, b] 0–255, purus(h, u, v) → 0–1 */
export function dokuKur(THREE, { f, H: H0 = null, w = 512, h = 512, guc = 2, renk = null, purus = null, tekrar = [1, 1], anizo = 8 }) {
  const H = H0 ?? yukseklik(f, w, h), yap = (veri, srgb) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h; c.getContext('2d').putImageData(new ImageData(veri, w, h), 0, 0);
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...tekrar); t.anisotropy = anizo; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; return t;
  };
  const sonuc = { normal: yap(normalden(H, w, h, guc), false) };
  const doldur = fn => { const d = new Uint8ClampedArray(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = y * w + x, c = fn(H[i], (x + 0.5) / w, (y + 0.5) / h); d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255; } return d; };
  if (renk) sonuc.renk = yap(doldur(renk), true);
  if (purus) sonuc.purus = yap(doldur((hh, u, v) => { const p = Math.round(purus(hh, u, v) * 255); return [p, p, p]; }), false);   // roughnessMap G kanalını okur
  return sonuc;
}
