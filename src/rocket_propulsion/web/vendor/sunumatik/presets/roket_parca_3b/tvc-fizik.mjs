/* tvc-fizik.mjs — roket_motor_tvc/tvc-model.mjs dosyasının birebir kopyası (o sayfa emekliye ayrılırken gimbal bölümü bağımsız kalsın diye).
 * Formüller, kaynak notları ve KAYNAKLI_GIMBAL aşağıdaki özgün başlıkta aynen durur. */
/* tvc-model.mjs — İTKİ VEKTÖR KONTROLÜ fiziği, saf modül (THREE yok, DOM yok; Node'da denetim.mjs sınar).
 *
 * Eksenler: +Y araç ekseni (itki araca +Y yönünde etkir, egzoz −Y), gimbal merkezi orijinde.
 *   yunuslama δp : sabit Z ekseni çevresinde (dış kardan ekseni, araca bağlı)
 *   sapma     δy : taşınan X' ekseni çevresinde (iç kardan ekseni)         R = Rz(δp) · Rx(δy)
 * Eyleyici i: araç tarafı A_i (sabit), motor tarafı B_i (motor çerçevesinde) → b_i = R·B_i, boy L_i = |b_i − A_i|.
 *
 * Bağıntılar (hepsi temel mekanik; kaynak: rijit cisim statiği / sanal iş ilkesi, ders kitabı düzeyi —
 * bu oturumda bir kitaptan okunmadı, her biri denetim.mjs'te bağımsız yoldan sınanır):
 *   itki ayrışması      F = F·R·ŷ ;  yan = F sin δ, eksenel kayıp = F (1 − cos δ),  cos δ = ŷ·Rŷ
 *   kontrol momenti     M = r × F  (r: ağırlık merkezinden gimbale) ;  |M| = F l sin δ
 *   eyleyici kinematiği dL_i/dδ_j = u_i · (n_j × b_i)  (u: eyleyici doğrultusu, n: dönme ekseni) = moment kolu
 *   sanal iş            Σ f_i ṡ_i = Σ τ_j δ̇_j   →  f = (Jᵀ)⁻¹ τ
 *   itki konisi kafesi  C_i = Fy/(N cos φ) + 2 (Fx cos θ_i + Fz sin θ_i)/(N sin φ)   (eş rijitlikli N çubuk, tepe noktada
 *                       birleşir; N = 3'te statik belirli, N > 3'te elastik çözüm — tepe yer değiştirmesinden türetilir)
 *   araç dönmesi        I θ̈ = Mα θ + F l δ ,  δ = −Kp (θ − θref) − Kd θ̇      (Mα > 0: basınç merkezi önde, kararsız)
 *                       ωn² = (F l Kp − Mα)/I ,  2 ζ ωn = F l Kd / I  */
export const D2R = Math.PI / 180;
export const nokta = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const capraz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const fark = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const topla = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const olcek = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
export const boy = a => Math.hypot(a[0], a[1], a[2]);
export const birim = a => olcek(a, 1 / boy(a));

/** R = Rz(δp)·Rx(δy) uygulaması (radyan). */
export function dondur(v, dp, dy) {
  const cy = Math.cos(dy), sy = Math.sin(dy), cp = Math.cos(dp), sp = Math.sin(dp);
  const x = v[0], y = v[1] * cy - v[2] * sy, z = v[1] * sy + v[2] * cy;          // Rx(δy)
  return [x * cp - y * sp, x * sp + y * cp, z];                                     // Rz(δp)
}
/** Dönme eksenleri (dünya çerçevesi): yunuslama ẑ (sabit), sapma Rz(δp)·x̂ (taşınan). */
export const eksenler = dp => [[0, 0, 1], [Math.cos(dp), Math.sin(dp), 0]];

/** İtki ayrışması. F (N), açılar radyan. */
export function itki(F, dp, dy) {
  const u = dondur([0, 1, 0], dp, dy), cosD = u[1], sinD = Math.hypot(u[0], u[2]);
  return { u, vek: olcek(u, F), delta: Math.atan2(sinD, cosD), yan: F * sinD, eksenel: F * cosD, kayip: F * (1 - cosD) };
}
/** Ağırlık merkezi gimbalden l kadar yukarıda (0, l, 0): M = r × F, r = (0, −l, 0). */
export function moment(F, dp, dy, l) {
  const f = itki(F, dp, dy), M = capraz([0, -l, 0], f.vek);
  return { vek: M, buyukluk: boy(M), skaler: F * l * Math.sin(f.delta) };
}

/** Eyleyici bağlantı geometrisi: rA yapı tarafı yarıçapı, hA yapı tarafı yüksekliği (gimbalin üstünde),
 *  rB motor tarafı yarıçapı, hB motor tarafı kolu (gimbalin altında). Yunuslama eyleyicisi +X'te, sapma +Z'de (90°). */
export function baglanti({ rA, hA, rB, hB }) {
  return [{ A: [rA, hA, 0], B: [rB, -hB, 0] }, { A: [0, hA, rA], B: [0, -hB, rB] }];
}
/** Gerçek 3B kinematik: boy, strok, doğrultu, Jacobian J[i][j] = dL_i/dδ_j (m/rad) = moment kolu. */
export function eyleyiciler(geo, dp, dy) {
  const bag = baglanti(geo), n = eksenler(dp);
  return bag.map(({ A, B }) => {
    const b = dondur(B, dp, dy), d = fark(b, A), L = boy(d), u = olcek(d, 1 / L), L0 = boy(fark(B, A));
    return { A, b, L, L0, strok: L - L0, u, J: n.map(nj => nokta(u, capraz(nj, b))) };
  });
}
/** Küçük açı yaklaşımı Δs ≈ r0·δ: r0 yansız konumdaki moment kolu. */
export function kucukAci(geo, dp, dy) {
  const e0 = eyleyiciler(geo, 0, 0);
  return [e0[0].J[0] * dp + e0[0].J[1] * dy, e0[1].J[0] * dp + e0[1].J[1] * dy];
}
/** Sanal iş: gimbal eksen momentleri τ = [τp, τy] (N·m) → eyleyici kuvvetleri f (N); hızlar ṡ = J δ̇. */
export function eyleyiciYuku(geo, dp, dy, tau, hiz = [0, 0]) {
  const e = eyleyiciler(geo, dp, dy), a = e[0].J[0], b = e[0].J[1], c = e[1].J[0], d = e[1].J[1];
  /* τ_j = Σ_i f_i J_ij  →  [a c; b d] f = τ */
  const det = a * d - b * c, f = [(tau[0] * d - c * tau[1]) / det, (a * tau[1] - b * tau[0]) / det];
  const sHiz = [a * hiz[0] + b * hiz[1], c * hiz[0] + d * hiz[1]];
  return { e, f, sHiz, det, gucEyleyici: f[0] * sHiz[0] + f[1] * sHiz[1], gucGimbal: tau[0] * hiz[0] + tau[1] * hiz[1] };
}
/** Gimbal eksenlerindeki moment talebi: körük/hat rijitliği k·δ + motor ataleti Im·δ̈ + itki kaçıklığı F·e (yunuslamada). */
export function momentTalebi({ F, e = 0, k = 0, Im = 0, ivme = [0, 0] }, dp, dy) {
  return [k * dp + Im * ivme[0] + F * e, k * dy + Im * ivme[1]];
}
/** Gimbal yatağına gelen yük (statik): motorun yatağa ilettiği kuvvet = itki + eyleyicilerin motora uyguladığı
 *  kuvvetler (f_i > 0: eyleyici uzamaya çalışır, motoru +u_i yönünde iter). */
export function yatakYuku(F, dp, dy, yuk) {
  let R = itki(F, dp, dy).vek;
  yuk.e.forEach((ey, i) => { R = topla(R, olcek(ey.u, yuk.f[i])); });
  return { vek: R, buyukluk: boy(R) };
}

/** İtki konisi kafesi: N çubuk, eksenle φ açılı, tepe (gimbal bloğu) → halka. Çubuk basınç kuvvetleri C_i (N, + basınç). */
export function kafes(N, phi, Fvek) {
  const out = [];
  for (let i = 0; i < N; i++) {
    const th = (i + 0.5) / N * 2 * Math.PI, e = [Math.sin(phi) * Math.cos(th), Math.cos(phi), Math.sin(phi) * Math.sin(th)];
    out.push({ th, e, C: Fvek[1] / (N * Math.cos(phi)) + 2 * (Fvek[0] * Math.cos(th) + Fvek[2] * Math.sin(th)) / (N * Math.sin(phi)) });
  }
  return out;
}
export const kafesBileske = cubuklar => cubuklar.reduce((s, c) => topla(s, olcek(c.e, c.C)), [0, 0, 0]);

/* ── araç dinamiği: PD yönelim kontrolü ── */
/** Kapalı döngü katsayıları. Mα (N·m/rad) > 0 kararsız araç. */
export function kapaliDongu({ F, l, I, Malfa = 0, Kp, Kd }) {
  const muC = F * l / I, muA = Malfa / I, k = muC * Kp - muA, c = muC * Kd;
  return { muC, muA, k, c, wn: k > 0 ? Math.sqrt(k) : NaN, zeta: k > 0 ? c / (2 * Math.sqrt(k)) : NaN, kazancDC: k !== 0 ? muC * Kp / k : NaN, KpEnAz: muA / muC };
}
/** θ̈ + c θ̇ + k θ = g·θref, θ(0) = θ̇(0) = 0 için kapalı biçim (k > 0). Dönüş [θ, θ̇]. */
export function adimKapali(t, { c, k, g = k, ref = 1 }) {
  const ss = g * ref / k, disk = c * c - 4 * k;
  if (Math.abs(disk) < 1e-12 * Math.max(1, c * c)) {                 // kritik sönüm
    const r = -c / 2, e = Math.exp(r * t);
    return [ss * (1 - e * (1 - r * t)), ss * r * r * t * e];
  }
  if (disk > 0) {                                                    // aşırı sönümlü: iki gerçek kök
    const s = Math.sqrt(disk), r1 = (-c + s) / 2, r2 = (-c - s) / 2, A = ss * r2 / (r1 - r2), B = -ss * r1 / (r1 - r2);
    return [ss + A * Math.exp(r1 * t) + B * Math.exp(r2 * t), A * r1 * Math.exp(r1 * t) + B * r2 * Math.exp(r2 * t)];
  }
  const a = -c / 2, w = Math.sqrt(-disk) / 2, e = Math.exp(a * t), C = Math.cos(w * t), S = Math.sin(w * t);   // az sönümlü
  return [ss * (1 - e * (C - a / w * S)), ss * e * (a * a / w + w) * S];
}
/** Genel RK4: y' = f(t, y), sabit adım. Dönüş son durum. */
export function rk4(f, y0, t0, t1, n) {
  let y = y0.slice(), t = t0; const h = (t1 - t0) / n, ek = (a, b, s) => a.map((v, i) => v + s * b[i]);
  for (let i = 0; i < n; i++) {
    const k1 = f(t, y), k2 = f(t + h / 2, ek(y, k1, h / 2)), k3 = f(t + h / 2, ek(y, k2, h / 2)), k4 = f(t + h, ek(y, k3, h));
    y = y.map((v, j) => v + h / 6 * (k1[j] + 2 * k2[j] + 2 * k3[j] + k4[j])); t += h;
  }
  return y;
}
/** Doğrusal araç modelinin sağ tarafı (durum [θ, θ̇]); δ = −Kp(θ − ref) − Kd θ̇, isteğe bağlı ±δmax doyması. */
export function aracTurev({ F, l, I, Malfa = 0, Kp, Kd, ref = 1, dMax = Infinity }) {
  const muC = F * l / I, muA = Malfa / I;
  return (t, y) => { const d = Math.max(-dMax, Math.min(dMax, -Kp * (y[0] - ref) - Kd * y[1])); return [y[1], muA * y[0] + muC * d]; };
}
/** Adım yanıtı örnekleri (çizim için): t, θ (kapalı biçim), δ komutu. */
export function adimYaniti(p, tSon, n = 240) {
  const kd = kapaliDongu(p), out = [];
  for (let i = 0; i <= n; i++) {
    const t = tSon * i / n, [th, om] = adimKapali(t, { c: kd.c, k: kd.k, g: kd.muC * p.Kp, ref: p.ref });
    out.push({ t, th, om, delta: -p.Kp * (th - p.ref) - p.Kd * om });
  }
  return out;
}
/** Kararsız araçta denge (trim) gimbal açısı: F l sin δ = Mα α → δ = asin(Mα α / (F l)); yetki yetmezse NaN. */
export function trimAcisi({ F, l, Malfa }, alfa) { const s = Malfa * alfa / (F * l); return Math.abs(s) <= 1 ? Math.asin(s) : NaN; }

/** Kaynaklı gimbal aralığı: yalnız bu oturumda okunan değer. Wikipedia "RS-25" (WebFetch ile 14.11.2026'da okundu):
 *  "…pivoted around two axes of freedom with a range of ±10.5°". F-1 ve Shuttle SRB makalelerinde derece değeri yok. */
export const KAYNAKLI_GIMBAL = Object.freeze([{ ad: 'RS-25', aralikDerece: 10.5, kaynak: 'Wikipedia “RS-25”, erişim 14.11.2026' }]);
