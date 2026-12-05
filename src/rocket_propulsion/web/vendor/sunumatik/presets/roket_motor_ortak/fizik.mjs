/* fizik.mjs — SIVI ROKET MOTORU FİZİĞİ, saf modül (THREE yok, DOM yok; Node'da doğrudan sınanır:
 * scripts/validate-roket-motor.mjs). roket_motor_* sahnelerinin hepsi sayıyı BURADAN alır; sahne kodu
 * sayı uydurmaz.
 *
 * Kaynaklar (README'lerde ayrıntılı):
 *   [S]   Sutton & Biblarz, Rocket Propulsion Elements, 9. bs. (2017) — izantropik bağıntılar, CF, ayrılma.
 *   [J]   J. M. Seitzman, AE6450 "Nozzle Geometries" ders notları (Georgia Tech, 2012–2018), s. 7–9 ve 15–17:
 *         konik lüle boyu, Rao yaklaşık eniyileme yapısı (R1/Rt = 1,5 boğaz öncesi, 0,382 boğaz sonrası,
 *         N noktası, %f boy formülü) ve Sutton'dan yeniden basılmış θN/θe grafiği.
 *   [RPL] D:\Rocket Propulsion Lab (kullanıcının Python kütüphanesi): compressible/isentropic.py,
 *         compressible/nozzle.py, compressible/off_design_nozzle.py (Summerfield, Schmucker),
 *         geometry/moc.py (düzlemsel MOC + eksenel eşleme), heat_transfer/regen_chamber.py (Bartz),
 *         propulsion/cycles.py (pompa/türbin güç dengesi), thermochemistry/combustion_instability.py (SP-194).
 *   [SP194] NASA SP-194 (Harrje & Reardon, 1972), Tablo 3.5.1 s. 143, Denk. 3.5.1-19 s. 144.
 *   [SP125] NASA SP-125 (1971) s. 100–101, Bartz bağıntısı (Denk. 4-10, 4-13, 4-14). */

export const G0 = 9.80665;
const D2R = Math.PI / 180;

/* ── 1. izantropik akış (tek boyutlu, mükemmel gaz) [S] [RPL isentropic.py] ── */
export const alanOrani = (M, g) => (1 / M) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * M * M)) ** ((g + 1) / (2 * (g - 1)));
export const basincOrani = (M, g) => (1 + 0.5 * (g - 1) * M * M) ** (-g / (g - 1));        // p / p0
export const sicaklikOrani = (M, g) => 1 / (1 + 0.5 * (g - 1) * M * M);                     // T / T0
export const machBasinctan = (pOran, g) => Math.sqrt((2 / (g - 1)) * (pOran ** (-(g - 1) / g) - 1));

/** A/A* → M. dal 'ust' (süpersonik) | 'alt' (sesaltı). log M üzerinde ikiye bölme: her eps ≥ 1 için yakınsar. */
export function machAlandan(eps, g, dal = 'ust') {
  if (!(eps >= 1)) throw new RangeError(`alan oranı ≥ 1 olmalı: ${eps}`);
  if (eps === 1) return 1;
  let a = dal === 'ust' ? 0 : Math.log(1e-9), b = dal === 'ust' ? Math.log(200) : 0;
  for (let i = 0; i < 200; i++) {
    const m = 0.5 * (a + b), f = alanOrani(Math.exp(m), g) - eps;
    /* süpersonik dalda A/A* M ile artar, sesaltında azalır */
    if ((dal === 'ust') === (f > 0)) b = m; else a = m;
    if (b - a < 1e-15) break;
  }
  return Math.exp(0.5 * (a + b));
}

/** Prandtl–Meyer açısı ν(M), radyan. */
export function prandtlMeyer(M, g) {
  const k = Math.sqrt((g + 1) / (g - 1));
  return k * Math.atan(Math.sqrt((M * M - 1) / k / k)) - Math.atan(Math.sqrt(M * M - 1));
}
/** ν → M (ikiye bölme). */
export function machPM(nu, g) {
  let a = 1, b = 200;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (a + b); if (prandtlMeyer(m, g) > nu) b = m; else a = m; if (b - a < 1e-13) break; }
  return 0.5 * (a + b);
}
export const machAcisi = M => Math.asin(1 / M);

/* ── 2. lüle başarımı [S §3] [RPL nozzle.py] ── */
/** c* = √(γRT0) / (γ √((2/(γ+1))^((γ+1)/(γ−1)))) */
export const cYildiz = (g, R, T0) => Math.sqrt(g * R * T0) / (g * Math.sqrt((2 / (g + 1)) ** ((g + 1) / (g - 1))));
/** İdeal itki katsayısı. pc, pa aynı birimde. Dönüş: { Me, peOran, CF, CFmomentum } */
export function itkiKatsayisi(g, eps, pc, pa) {
  const Me = machAlandan(eps, g, 'ust'), peOran = basincOrani(Me, g);
  const CFm = Math.sqrt((2 * g * g / (g - 1)) * (2 / (g + 1)) ** ((g + 1) / (g - 1)) * (1 - peOran ** ((g - 1) / g)));
  return { Me, peOran, pe: peOran * pc, CF: CFm + (peOran - pa / pc) * eps, CFmomentum: CFm };
}
/** Uyumlu genleşme (pe = pa) için alan oranı. */
export function uyumluEps(g, pc, pa) { return alanOrani(machBasinctan(pa / pc, g), g); }

/** Summerfield ölçütü: pe / pa ≤ 0,4 → ayrılma olası [RPL off_design_nozzle.py; NASA SP-8120 s. 17]. */
export const SUMMERFIELD = 0.4;
/** Ayrılmayı hesaba katan CF: duvar basıncı 0,4·pa'ya düştüğü kesitte akış ayrılır, aşağısı yaklaşık ortam
 *  basıncındadır → lüle o kesitte kesilmiş gibi davranır (birinci mertebe yaklaşım; yan yük ve yeniden tutunma yok). */
export function ayrilmaliCF(g, eps, pc, pa, kat = SUMMERFIELD) {
  const tam = itkiKatsayisi(g, eps, pc, pa);
  if (pa <= 0 || tam.pe > kat * pa) return { ...tam, ayrik: false, epsAyrilma: eps };
  const epsS = alanOrani(machBasinctan(Math.min(0.999999, kat * pa / pc), g), g);
  const kes = itkiKatsayisi(g, Math.max(1.0001, epsS), pc, pa);
  return { ...kes, ayrik: true, epsAyrilma: epsS, peTam: tam.pe };
}
/** Schmucker ayrılma ölçütü pi/pa = (1,88 Mi − 1)^(−0,64), Mi ≤ 5 [RPL off_design_nozzle.py; NASA TM-77396]. */
export function schmuckerMach(g, pc, pa, Me) {
  if (!(pa > 0) || Me <= 1) return null;
  const f = M => basincOrani(M, g) * pc / pa - (1.88 * M - 1) ** -0.64;
  const ust = Math.min(Me, 5);
  if (f(ust) > 0) return null;             // bağlı kalır
  let a = 1.0001, b = ust;
  if (f(a) < 0) return a;
  for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b); if (f(m) > 0) a = m; else b = m; }
  return 0.5 * (a + b);
}

/** Kademeli ıraksama kaybı: λ = (1 + cos α)/2 (küresel genleşme) [J s. 11; S §3.4]. */
export const iraksamaKatsayisi = aDeg => (1 + Math.cos(aDeg * D2R)) / 2;

/* ── 3. lüle konturları ── nokta = [x, r], x boğazdan eksen boyunca (m), r yarıçap (m). ── */

/** Yakınsak kısım (her lüle için ortak): oda silindiri rc, düz koni βc, boğaz önü yay R = 1,5 rt [J s. 15].
 *  Oda–koni geçişinde yarıçapı rc kadar bir yay. βc ve εc girdidir (varsayılan 30°, εc = 3: gösterim varsayımı). */
export function yakinsakKontur({ rt, ec = 3, betaDeg = 30, Lc = null, n = 40 }) {
  const rc = rt * Math.sqrt(ec), b = betaDeg * D2R, R1 = 1.5 * rt, R2 = 0.5 * rc;
  const pts = [];
  /* boğaz önü yay: merkez (0, rt + R1); açı −90° → −90° − β */
  const yay1 = [];
  for (let i = 0; i <= n; i++) { const a = -Math.PI / 2 - b * i / n; yay1.push([R1 * Math.cos(a), rt + R1 + R1 * Math.sin(a)]); }
  const [xa, ra] = yay1[n];
  /* oda tarafı yay: r = rc'ye teğet, koniye teğet; merkez (xc, rc − R2) */
  const rb = rc - R2 * (1 - Math.cos(b));                 // koni bitiş yarıçapı
  const xb = xa - (rb - ra) / Math.tan(b);
  const xm = xb - R2 * Math.sin(b);                         // yayın oda ucu
  const yay2 = [];
  for (let i = 0; i <= n / 2; i++) { const a = b * (i / (n / 2)); yay2.push([xm + R2 * Math.sin(a), rc - R2 + R2 * Math.cos(a)]); }   // x artan: (xm, rc) → (xb, rb)
  const Lsil = Lc ?? 2.0 * rc;                              // silindirik oda boyu (gösterim)
  pts.push([xm - Lsil, rc]);
  for (const p of yay2) pts.push(p);
  for (let i = n; i >= 0; i--) pts.push(yay1[i]);
  return { pts, rc, xEnjektor: xm - Lsil };
}

/** Konik lüle: boğaz sonrası yay R1 = 1,5 rt ile α'ya, sonra doğru [J s. 7–9]. L kapalı biçimi aynı kaynaktan. */
export function konikKontur({ rt, eps, alfaDeg = 15, R1oran = 1.5, n = 60 }) {
  const a = alfaDeg * D2R, R1 = R1oran * rt, re = rt * Math.sqrt(eps);
  const pts = [];
  for (let i = 0; i <= n / 3; i++) { const t = a * i / (n / 3); pts.push([R1 * Math.sin(t), rt + R1 * (1 - Math.cos(t))]); }
  const [xN, rN] = pts[pts.length - 1];
  const L = xN + (re - rN) / Math.tan(a);
  for (let i = 1; i <= n; i++) { const s = i / n; pts.push([xN + (L - xN) * s, rN + (re - rN) * s]); }
  return { pts, L, re, Lformul: (rt / Math.tan(a)) * (Math.sqrt(eps) - 1 + R1oran * (1 / Math.cos(a) - 1)), xN, rN };
}

/* Rao 80 % ve diğer boy oranları için θN, θe (derece) — [J] s. 17'deki Sutton grafiğinin BU OTURUMDA piksel
 * sayısallaştırması (400 dpi; eksen ölçeği 14,7 px/derece; okuma belirsizliği ≈ ±0,5°). ε > 50 için grafik yok:
 * ε = 50 değeri tutulur ve `disarida: true` döner. Satır: ε; sütun: boy oranı 0,6 0,7 0,8 0,9 1,0. */
const RAO_EPS = [6, 8, 10, 15, 20, 25, 30, 40, 50];
const RAO_TN = [[29.3, 26.1, 23.2, 21.6, 20.3], [31.1, 27.2, 24.3, 22.6, 21.3], [32.3, 28.1, 25.2, 23.5, 22.2], [34.1, 30.1, 27.4, 25.6, 23.9], [35.1, 31.7, 29.0, 27.1, 25.2], [35.9, 32.7, 29.9, 28.1, 26.2], [36.6, 33.3, 30.5, 28.8, 27.1], [37.5, 34.1, 31.3, 29.6, 28.4], [38.1, 34.4, 31.8, 30.1, 28.9]];
const RAO_TE = [[18.9, 15.5, 12.5, 10.4, 7.8], [17.8, 14.6, 11.4, 9.3, 6.9], [17.0, 13.9, 10.7, 8.4, 6.4], [15.5, 12.6, 9.5, 7.6, 5.7], [14.5, 11.6, 9.0, 7.3, 5.4], [13.8, 10.9, 8.7, 7.0, 5.2], [13.3, 10.5, 8.5, 6.8, 5.0], [12.7, 9.9, 8.0, 6.4, 4.8], [12.6, 9.8, 7.5, 6.2, 4.5]];
export const RAO_TABLO = Object.freeze({ eps: RAO_EPS, boy: [0.6, 0.7, 0.8, 0.9, 1.0], thetaN: RAO_TN, thetaE: RAO_TE });
export function raoAcilari(eps, boy = 0.8) {
  const disarida = eps < RAO_EPS[0] || eps > RAO_EPS.at(-1) || boy < 0.6 || boy > 1;
  const e = Math.min(RAO_EPS.at(-1), Math.max(RAO_EPS[0], eps)), f = Math.min(1, Math.max(0.6, boy));
  let i = 0; while (i < RAO_EPS.length - 2 && RAO_EPS[i + 1] < e) i++;
  const u = (e - RAO_EPS[i]) / (RAO_EPS[i + 1] - RAO_EPS[i]);
  const j = Math.min(3, Math.floor((f - 0.6) / 0.1 + 1e-9)), v = (f - 0.6 - 0.1 * j) / 0.1;
  const ara = T => { const a = T[i][j] + (T[i][j + 1] - T[i][j]) * v, b = T[i + 1][j] + (T[i + 1][j + 1] - T[i + 1][j]) * v; return a + (b - a) * u; };
  return { thetaN: ara(RAO_TN), thetaE: ara(RAO_TE), disarida };
}

/** Rao yaklaşık eniyileme çanı (TOP) [J s. 15–16]: boğaz sonrası 0,382 rt yayı N'ye (θN), N'den çıkışa
 *  ikinci derece Bézier (parabol) — iki uçta da teğet (θN, θe). Boy: L = f·rt/tan15°·[√ε − 1 + 1,5(1/cos15° − 1)]. */
export function raoKontur({ rt, eps, boy = 0.8, thetaN = null, thetaE = null, n = 80 }) {
  const ac = raoAcilari(eps, boy), tN = (thetaN ?? ac.thetaN) * D2R, tE = (thetaE ?? ac.thetaE) * D2R;
  const re = rt * Math.sqrt(eps), R = 0.382 * rt;
  const L = boy * (rt / Math.tan(15 * D2R)) * (Math.sqrt(eps) - 1 + 1.5 * (1 / Math.cos(15 * D2R) - 1));
  const pts = [];
  const nYay = Math.max(6, Math.round(n / 6));
  for (let i = 0; i <= nYay; i++) { const t = tN * i / nYay; pts.push([R * Math.sin(t), rt + R * (1 - Math.cos(t))]); }
  const [xN, rN] = pts[nYay];
  /* kontrol noktası Q: N'deki ve E'deki teğetlerin kesişimi */
  const m1 = Math.tan(tN), m2 = Math.tan(tE);
  const xQ = (re - rN + m1 * xN - m2 * L) / (m1 - m2), rQ = rN + m1 * (xQ - xN);
  const gecerli = tN > tE && xQ > xN && xQ < L;           // parabol dışbükey, kontrol noktası N–E arasında
  for (let i = 1; i <= n; i++) {
    const s = i / n, a = (1 - s) ** 2, b = 2 * (1 - s) * s, c = s * s;
    pts.push([a * xN + b * xQ + c * L, a * rN + b * rQ + c * re]);
  }
  return { pts, L, re, xN, rN, xQ, rQ, thetaN: tN / D2R, thetaE: tE / D2R, gecerli, disarida: ac.disarida };
}

/** Düzlemsel en kısa boy MOC lülesi (keskin köşe, N karakteristik) + eksenel yarıçapa doğrusal eşleme
 *  ([RPL moc.py] ile aynı eşleme: duvar yüksekliği [1, ye] → [rt, rt√ε], x aynı çarpanla). θ_k = θmax·k/N.
 *  Alan kapalı biçimi: K−_k = 2θ_k (köşeden), satır j'de K+ = −2θ_j → θ(j,k) = θ_k − θ_j, ν(j,k) = θ_k + θ_j. */
export function mocKontur({ rt = 1, eps, g = 1.22, N = 20 }) {
  const Me = machAlandan(eps, g, 'ust'), thMax = prandtlMeyer(Me, g) / 2;
  const th = k => thMax * k / N;
  const nok = (t, nu) => { const M = machPM(Math.max(1e-12, nu), g); return { t, nu, M, mu: machAcisi(M) }; };
  /* köşe A = (0, 1) — her C− çizgisinin başlangıç değeri */
  const kose = k => ({ x: 0, y: 1, ...nok(th(k), th(k)) });
  const ag = [];                                   // ag[j][k] (1 tabanlı), k = N+1 duvar
  const kes = (p, mp, q, mq) => {                  // p'den eğim mp, q'dan eğim mq doğruları
    const x = (q.y - p.y + mp * p.x - mq * q.x) / (mp - mq); return { x, y: p.y + mp * (x - p.x) };
  };
  const duvar = [{ x: 0, y: 1, t: thMax }];
  for (let j = 1; j <= N; j++) {
    ag[j] = [];
    /* eksen noktası (j, j) */
    const ust = j === 1 ? kose(1) : ag[j - 1][j];
    const e = nok(0, 2 * th(j));
    const egim = Math.tan(0.5 * ((ust.t - ust.mu) + (e.t - e.mu)));
    ag[j][j] = { ...e, x: ust.x - ust.y / egim, y: 0 };
    for (let k = j + 1; k <= N; k++) {
      const p = ag[j][k - 1], u = j === 1 ? kose(k) : ag[j - 1][k];
      const v = nok(th(k) - th(j), th(k) + th(j));
      const xy = kes(p, Math.tan(0.5 * ((p.t + p.mu) + (v.t + v.mu))), u, Math.tan(0.5 * ((u.t - u.mu) + (v.t - v.mu))));
      ag[j][k] = { ...v, ...xy };
    }
    /* duvar noktası: son iç noktadan C+ ile önceki duvar noktasından duvar doğrusu kesişir */
    const p = ag[j][N], w0 = duvar[duvar.length - 1];
    const v = { t: p.t, nu: p.nu, M: p.M, mu: p.mu };
    const xy = kes(p, Math.tan(p.t + p.mu), w0, Math.tan(0.5 * (w0.t + v.t)));
    const w = { ...v, ...xy }; ag[j][N + 1] = w; duvar.push(w);
  }
  const ye = duvar.at(-1).y, sx = rt * (Math.sqrt(eps) - 1) / (ye - 1);
  const rMap = y => rt * (1 + (y - 1) / (ye - 1) * (Math.sqrt(eps) - 1));
  return {
    Me, thMaxDeg: thMax / D2R, yeDuzlem: ye, alanDuzlem: alanOrani(Me, g), Lduzlem: duvar.at(-1).x,
    MeAg: ag[N][N + 1].M, pts: duvar.map(p => [p.x * sx, rMap(p.y)]), L: duvar.at(-1).x * sx, re: rt * Math.sqrt(eps),
    /* karakteristik ağ (çizim için): her satır bir yansıyan C+ çizgisi; iç noktalar duvar yüksekliğiyle ölçeklenir */
    ag: ag.slice(1).map(sat => sat.filter(Boolean).map(p => { const yw = Math.max(1, duvarY(duvar, p.x), p.y); return { x: p.x * sx, r: rMap(yw) * p.y / yw, M: p.M }; })),
  };
}
function duvarY(duvar, x) {
  for (let i = 1; i < duvar.length; i++) if (duvar[i].x >= x) { const a = duvar[i - 1], b = duvar[i]; return a.y + (b.y - a.y) * (x - a.x) / ((b.x - a.x) || 1); }
  return duvar.at(-1).y;
}

/** Kontur üzerinde x'te yarıçap (doğrusal ara değer; nokta dizisi x'e göre artan). */
export function konturR(pts, x) {
  if (x <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (pts[i][0] >= x) { const [xa, ra] = pts[i - 1], [xb, rb] = pts[i]; return ra + (rb - ra) * (x - xa) / ((xb - xa) || 1); }
  return pts.at(-1)[1];
}
/** Kontur eğimi (derece) — i noktasında merkezî fark. */
export function konturAci(pts, i) {
  const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
  return Math.atan2(b[1] - a[1], b[0] - a[0]) / D2R;
}

/* ── 4. Bartz ısı akısı [SP125 s. 100–101; RPL regen_chamber.py bartz_coefficient] ──
 *  h = 0,026 cp μ^0,2 Pr^−0,6 D^−0,2 (pc/c*)^0,8 (D/Rc)^0,1 (A/A*)^−0,9 σ ;  σ = B^−0,68 C^−0,12
 *  C = 1 + (γ−1)M²/2, B = (Tw/Tc · C + 1)/2 ;  Taw = Tc (1 + Pr^(1/3)(C−1))/C */
export function bartz(gaz, { rt, alanO, M, Tw }) {
  const D = 2 * rt, C = 1 + 0.5 * (gaz.gamma - 1) * M * M, B = 0.5 * (Tw / gaz.Tc * C + 1);
  const h = 0.026 * gaz.cp * gaz.mu ** 0.2 * gaz.Pr ** -0.6 * D ** -0.2 * (gaz.pc / gaz.cYildiz) ** 0.8
    * (D / gaz.Rc) ** 0.1 * alanO ** -0.9 * B ** -0.68 * C ** -0.12;
  const Taw = gaz.Tc * (1 + gaz.Pr ** (1 / 3) * (C - 1)) / C;
  return { h, Taw, q: h * (Taw - Tw) };
}
/** Kontur boyunca istasyon yürüyüşü: her istasyonda A/A*, M (boğaz öncesi sesaltı), Bartz q; soğutucu karşı
 *  akışlı (çıkıştan enjektöre) enerji dengesi dT = q dA / (ṁ cp) — sabit cp, tek boyutlu, duvar sıcaklığı sabit
 *  (gösterim yaklaşımı; RPL regen_chamber.py gerçek akışkan ve duvar iletimiyle çözer). */
export function sogutmaYuruyusu(pts, gaz, { rt, Tw = 800, mDot, cpSog, Tgiris, filmKesir = 0 }) {
  const ist = pts.map(([x, r], i) => {
    const alanO = (r / rt) ** 2, M = alanO <= 1 + 1e-9 ? 1 : machAlandan(alanO, gaz.gamma, x < 0 ? 'alt' : 'ust');
    const b = bartz(gaz, { rt, alanO, M, Tw });
    return { x, r, alanO, M, ...b };
  });
  /* film soğutma: enjektör yakınında sınır tabakaya verilen yakıt adyabatik duvar sıcaklığını düşürür; burada
     etkinlik η = filmKesir · exp(−s/(40 rt)) ile basit üstel sönüm (gösterim modeli, kaynaklı katsayı değil). */
  if (filmKesir > 0) {
    let s = 0;
    for (let i = 0; i < ist.length; i++) {
      if (i) s += Math.hypot(ist[i].x - ist[i - 1].x, ist[i].r - ist[i - 1].r);
      const eta = filmKesir * Math.exp(-s / (40 * rt)), Tf = Tgiris + 200;
      ist[i].Taw = ist[i].Taw - eta * (ist[i].Taw - Tf); ist[i].q = ist[i].h * Math.max(0, ist[i].Taw - Tw); ist[i].film = eta;
    }
  }
  let T = Tgiris, Q = 0;
  for (let i = ist.length - 1; i >= 0; i--) {
    ist[i].Tsog = T;
    if (i > 0) {
      const a = ist[i], b = ist[i - 1], dA = Math.PI * (a.r + b.r) * Math.hypot(a.x - b.x, a.r - b.r);
      const dQ = 0.5 * (a.q + b.q) * dA; Q += dQ; T += dQ / (mDot * cpSog);
    }
  }
  return { ist, Q, Tcikis: T };
}

/* ── 5. çevrim güç dengesi [RPL cycles.py, docs/CYCLE_COMPONENT_REVIEW.md] ──
 *  pompa özgül işi s = Δp/(ρ ηp); türbin özgül işi w = ηt cp T0 (1 − PR^(−(γ−1)/γ)).
 *  Gaz jeneratörü (ortak pompa): g = m s/(w − s), türbin gazı atılır. Kademeli yanma: g = m s / w, türbin gazı odaya döner. */
export const turbinIsi = ({ etaT, cp, T0, gamma, PR }) => etaT * cp * T0 * (1 - PR ** (-(gamma - 1) / gamma));
export const pompaIsi = ({ dp, rho, etaP }) => dp / (rho * etaP);

/* ── 6. yanma odası akustik modları [SP194 Tablo 3.5.1, Denk. 3.5.1-19; RPL combustion_instability.py] ──
 *  f = (a/2π) √((s_mn/rc)² + (jπ/L)²) ; saf boyuna modda f·(1 − M²). s_mn: J_m'(s) = 0'ın n. kökü. */
export function besselJ(m, x) {      // seri + büyük x için asimptotik değil; 0 ≤ x ≤ 25 için seri yeterli
  let t = (x / 2) ** m, top = 0; for (let k = 1; k <= m; k++) t /= k;
  for (let k = 0; k < 80; k++) { top += t; t *= -(x * x / 4) / ((k + 1) * (k + 1 + m)); if (Math.abs(t) < 1e-17 * Math.abs(top)) break; }
  return top;
}
export const besselJTurev = (m, x) => m === 0 ? -besselJ(1, x) : 0.5 * (besselJ(m - 1, x) - besselJ(m + 1, x));
/** J_m'(s) = 0'ın n. pozitif kökü (m = 0 için s = 0 kökü n = 1 sayılır: SP-194'te (0,1) boyuna/düzlem dalga). */
export function enineOzdeger(m, n) {
  if (m === 0 && n === 1) return 0;
  const kok = []; let x0 = 1e-3, f0 = besselJTurev(m, x0);
  for (let x = x0 + 0.01; x < 40 && kok.length < n + 1; x += 0.01) {
    const f = besselJTurev(m, x);
    if (f0 * f < 0) { let a = x - 0.01, b = x; for (let i = 0; i < 80; i++) { const c = 0.5 * (a + b); if (besselJTurev(m, a) * besselJTurev(m, c) <= 0) b = c; else a = c; } kok.push(0.5 * (a + b)); }
    f0 = f;
  }
  return m === 0 ? kok[n - 2] : kok[n - 1];
}
export function akustikFrekans({ a, rc, L, m = 0, n = 1, j = 0, Mort = 0 }) {
  const s = enineOzdeger(m, n);
  const f = (a / (2 * Math.PI)) * Math.sqrt((s / rc) ** 2 + (j * Math.PI / L) ** 2);
  return s === 0 ? f * (1 - Mort * Mort) : f;        // saf boyuna modda (1 − M²) [SP194 s. 182]
}

/* ── 7. enjektör: delik hızı ve çarpışma momentumu ──
 *  delik hızı v = Cd √(2Δp/ρ) (Bernoulli; Cd varsayımdır). İki jet çarpışınca bileşke yönü momentum korunumundan:
 *  tan δ = (ṁ1 v1 sin γ1 − ṁ2 v2 sin γ2) / (ṁ1 v1 cos γ1 + ṁ2 v2 cos γ2)   (γ: jetlerin eksenle açısı, karşılıklı).
 *  Pintle: radyal ve eksenel tabakanın momentum oranı TMR = (ṁ v)radyal / (ṁ v)eksenel; bileşke açı atan(TMR). */
export const delikHizi = (Cd, dp, rho) => Cd * Math.sqrt(2 * dp / rho);
export function carpismaAcisi(m1, v1, g1, m2, v2, g2) {
  return Math.atan2(m1 * v1 * Math.sin(g1) - m2 * v2 * Math.sin(g2), m1 * v1 * Math.cos(g1) + m2 * v2 * Math.cos(g2));
}

/* ── 8. yardımcılar ── */
export const kutleDebisi = (F, Isp) => F / (Isp * G0);
export const lerp = (a, b, t) => a + (b - a) * t;
export const kelepce = (x, a, b) => Math.min(b, Math.max(a, x));
