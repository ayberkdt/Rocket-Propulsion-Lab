/* lule-akis-gpu.mjs — lüle içi akışın GPU katmanları (THREE çağırandan gelir). Hepsi motor grubunun yerel uzayında (+Y yukarı,
 * kontur x → y = −x) ve hepsi zamanın SAF fonksiyonudur: konum = f(uZaman, tohum) (export karesi belirleyici).
 *
 *   akış izleri     ≥ 36 000 iz; her biri bir akım çizgisinde (η = √ψ, ψ akım fonksiyonu payı → alan başına eşit akı)
 *                   ilerler. Konum x(τ): uçuş zamanı tablosunun tersi (lule-model akisTablolari). İz boyu sabit zaman
 *                   aralığında alınan yoldur: yavaş odada nokta, hızlı çanda uzun çizgi. Renk yerel Mach (coolwarm ters,
 *                   log M, merkez M = 1: sesaltı sıcak, süpersonik soğuk tonda).
 *   Mach haritası   kesit yüzlerinde (açık dilimin iki kenarı) M(x, r) eş renk + eş-Mach çizgileri (0,5 · 1 · 2 · 3).
 *   ses yüzeyi      M = 1 yüzeyi (eğri ses çizgisinin dönel yüzeyi; gösterim biçim).
 *   ayrılma         Summerfield halkası (yan yük salınımı gösterim) + Schmucker halkası (kesik çizgi) + geri akış girdapları
 *                   (ortam havası dudaktan içeri çekilir, duvar boyunca ayrılma noktasına akar, jet sınırında geri döner). */

const ORTAK = /* glsl */`
  uniform sampler2D uAlanT, uZamanT;
  uniform float uN, uX0, uX1, uL, uRt, uRe, uKappa;
  uniform float uAyrik, uXs, uJetTan, uMsonra, uWob, uDisTan, uMj, uZaman;
  uniform vec3 uHarita[11];
  vec4 tablo(sampler2D t, float u){
    float f = clamp(u, 0.0, 1.0) * (uN - 1.0), i0 = floor(f), w = f - i0;
    vec4 a = texture2D(t, vec2((i0 + 0.5) / uN, 0.5)), b = texture2D(t, vec2((min(i0 + 1.0, uN - 1.0) + 0.5) / uN, 0.5));
    return mix(a, b, w);
  }
  vec4 alanAl(float x){ return tablo(uAlanT, (x - uX0) / (uX1 - uX0)); }
  float xAl(float tau){ return uX0 + tablo(uZamanT, tau).r * (uX1 - uX0); }
  /* ayrılma kesiti: φ ve zamanla salınır (yan yük; gösterim) */
  float xAyr(float phi){ return uXs + uWob * (0.65 * sin(phi - uZaman * 1.9) + 0.35 * sin(2.0 * phi + uZaman * 3.1 + 1.3)); }
  /* akış sınırı yarıçapı (x: y yönünde) ve Mach dayatması (0: dayatma yok) */
  vec2 akisSiniri(float x, float phi){
    vec4 A = alanAl(min(x, uL)); float R = A.r, Mo = 0.0;
    float xs = xAyr(phi), Rs = alanAl(xs).r;
    bool ayr = uAyrik > 0.5 && x > xs;
    if (ayr) { R = min(A.r, Rs + (min(x, uL) - xs) * uJetTan); Mo = uMsonra; }
    if (x > uL) {
      float Rc = uAyrik > 0.5 ? min(uRe, Rs + (uL - xs) * uJetTan) : uRe;
      R = Rc + (x - uL) * uDisTan;
      Mo = mix(ayr ? uMsonra : A.b, uMj, smoothstep(uL, uL + 0.8 * uRe, x));
    }
    return vec2(max(R, 0.01), Mo);
  }
  float machYerel(float x, float eta, float Mo){
    if (Mo > 0.0) return Mo;
    float w = exp(-pow(x / (1.5 * uRt), 2.0));
    return alanAl(x - uKappa * uRt * (1.0 - 2.0 * eta * eta) * w).b;
  }
  float haritaT(float M){ return clamp(0.5 + log(max(M, 1e-3)) / (2.0 * log(4.5)), 0.0, 1.0); }
  vec3 harita(float M){
    float t = haritaT(M) * 10.0; int i = int(min(floor(t), 9.0));
    return mix(uHarita[i], uHarita[i + 1], t - float(i));
  }
`;

/* coolwarm (Moreland; datawiz paletler.json "coolwarm" 11 durak) TERS: düşük M kırmızı, yüksek M mavi */
const COOLWARM = ['#3b4cc0', '#5977e3', '#7b9ff9', '#9ebeff', '#c0d4f5', '#dddcdc', '#f2cbb7', '#f7ac8e', '#ee8468', '#d65244', '#b40426'];
export const MACH_HARITASI = Object.freeze([...COOLWARM].reverse());
export const MACH_ARALIK = Object.freeze({ alt: 1 / 4.5, ust: 4.5 });       // harita uçları (log simetrik, merkez M = 1)
/** M → harita konumu [0, 1] (lejant için; gölgelendiricideki haritaT ile aynı). */
export const machHaritaT = (M) => Math.min(1, Math.max(0, 0.5 + Math.log(M) / (2 * Math.log(4.5))));

const tohumlu = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

const IZ_V = /* glsl */`
  ${ORTAK}
  attribute vec4 aTohum;
  uniform float uDongu, uIz, uKalin, uParlak;
  varying vec3 vRenk; varying float vA; varying vec2 vQ;
  vec3 nokta(float x, float eta, float phi){ vec2 S = akisSiniri(x, phi); float r = eta * S.x; return vec3(r * sin(phi), -x, r * cos(phi)); }
  void main(){
    float eta = sqrt(aTohum.x) * 0.965, phi = aTohum.y;
    float tH = fract(uZaman / uDongu + aTohum.z), tT = tH - uIz;
    float xH = xAl(tH), xT = xAl(max(tT, 0.0));
    vec3 PH = nokta(xH, eta, phi), PT = nokta(xT, eta, phi);
    vec4 h = modelViewMatrix * vec4(PH, 1.0), t = modelViewMatrix * vec4(PT, 1.0);
    vec2 d = h.xy - t.xy; float L = length(d); vec2 yon = L > 1e-6 ? d / L : vec2(1.0, 0.0), n = vec2(-yon.y, yon.x);
    vec4 p = mix(t, h, position.x);
    p.xy += n * position.y * uKalin + yon * (position.x - 0.5) * uKalin * 2.0;
    gl_Position = projectionMatrix * p;
    vec2 S = akisSiniri(xH, phi);
    float M = machYerel(xH, eta, S.y);
    vRenk = harita(M) * uParlak * (1.0 + 0.35 * exp(-pow((M - 1.0) / 0.05, 2.0)));
    float giris = smoothstep(0.0, 0.02, tT), cikis = 1.0 - smoothstep(uL, uL + 0.6 * uRe, xH);
    vA = giris * cikis * (0.55 + 0.45 * aTohum.w);
    vQ = position.xy;
  }`;
const IZ_F = /* glsl */`
  varying vec3 vRenk; varying float vA; varying vec2 vQ;
  void main(){
    float yan = 1.0 - vQ.y * vQ.y, boy = smoothstep(0.0, 0.85, vQ.x);
    float a = vA * yan * boy; if (a < 0.01) discard;
    gl_FragColor = vec4(vRenk, a);
  }`;

const GERI_V = /* glsl */`
  ${ORTAK}
  attribute vec4 aTohum;
  uniform float uKalin, uGor;
  varying vec3 vRenk; varying float vA; varying vec2 vQ;
  /* geri akış girdabı: (xc, η) düzleminde elips; dış kol (duvar) akış yukarı, iç kol (jet sınırı) akış aşağı */
  vec3 nokta(float th, float k, float phi){
    float xs = xAyr(phi), xe = uL + 0.35 * uRe * k;
    float xc = mix(xs, xe, 0.55), a = (xe - xs) * (0.28 + 0.24 * k);
    float x = xc + a * cos(th);
    float Rd = x < uL ? alanAl(x).r : uRe + (x - uL) * 0.9;
    float Rs = alanAl(xs).r, Rj = min(Rd, Rs + (min(x, uL) - xs) * uJetTan);
    float u = 0.5 + (0.18 + 0.27 * k) * sin(th);
    float r = mix(Rj, Rd, clamp(u, 0.04, 0.97));
    return vec3(r * sin(phi), -x, r * cos(phi));
  }
  void main(){
    float k = aTohum.z, phi = aTohum.y, w = 0.55 + 0.45 * aTohum.w;
    float th = 6.2831853 * (aTohum.x + uZaman * (0.16 + 0.1 * (1.0 - k))), dth = 0.22;
    vec3 PH = nokta(th, k, phi), PT = nokta(th - dth, k, phi);
    vec4 h = modelViewMatrix * vec4(PH, 1.0), t = modelViewMatrix * vec4(PT, 1.0);
    vec2 d = h.xy - t.xy; float L = length(d); vec2 yon = L > 1e-6 ? d / L : vec2(1.0, 0.0), n = vec2(-yon.y, yon.x);
    vec4 p = mix(t, h, position.x); p.xy += n * position.y * uKalin + yon * (position.x - 0.5) * uKalin * 2.0;
    gl_Position = projectionMatrix * p;
    vRenk = vec3(0.62, 0.72, 0.86) * 0.95;
    vA = uGor * uAyrik * w; vQ = position.xy;
  }`;

const HALKA_V = /* glsl */`
  ${ORTAK}
  uniform float uSabitX, uSalin;
  varying float vPhi;
  void main(){
    float u = atan(position.y, position.x); vec2 ru = vec2(cos(u), sin(u));
    float ro = dot(position.xy, ru) - 1.0, ax = position.z;
    float x = uSalin > 0.5 ? xAyr(u) : uSabitX;
    float R = alanAl(x).r - 0.007;
    vec3 P = vec3((R + ro) * sin(u), -x + ax, (R + ro) * cos(u));
    vPhi = u;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(P, 1.0);
  }`;
const HALKA_F = /* glsl */`
  uniform vec3 uRenk; uniform float uKesik, uGor;
  varying float vPhi;
  void main(){
    if (uKesik > 0.5 && fract(vPhi * 18.0 / 6.2831853) > 0.55) discard;
    if (uGor < 0.01) discard;
    gl_FragColor = vec4(uRenk * uGor, 1.0);
  }`;

const HARITA_V = /* glsl */`
  ${ORTAK}
  uniform float uPhi;
  varying float vX, vQ;
  void main(){
    float x = mix(uX0, uL, position.x), q = position.y;
    float R = alanAl(x).r - 0.0015;
    vX = x; vQ = q;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(q * R * sin(uPhi), -x, q * R * cos(uPhi), 1.0);
  }`;
const HARITA_F = /* glsl */`
  ${ORTAK}
  uniform float uPhi, uGor;
  varying float vX, vQ;
  void main(){
    vec2 S = akisSiniri(vX, uPhi); float Rd = alanAl(vX).r, r = vQ * Rd;
    if (r > S.x + 1e-4) {                          /* ayrılmış bölge: ortam basıncında ölü / geri akış bölgesi */
      float c = 0.5 + 0.5 * sin((vX * 40.0 - r * 25.0) * 3.0);
      gl_FragColor = vec4(vec3(0.10, 0.12, 0.15) + c * 0.03, 0.62 * uGor); return;
    }
    float eta = r / S.x, M = machYerel(vX, eta, S.y);
    vec3 c = harita(M);
    float lM = log(M), fw = fwidth(lM), cizgi = 0.0;
    for (int i = 0; i < 4; i++){
      float m = i == 0 ? 0.5 : i == 1 ? 1.0 : i == 2 ? 2.0 : 3.0;
      float d = abs(lM - log(m)) / max(fw, 1e-5);
      cizgi = max(cizgi, (1.0 - smoothstep(0.6, 1.6, d)) * (i == 1 ? 1.0 : 0.55));
    }
    c = mix(c * 0.62, vec3(1.0) * 1.3, cizgi * 0.8);
    gl_FragColor = vec4(c, (0.55 + 0.4 * cizgi) * uGor);
  }`;

const SES_V = /* glsl */`
  varying vec3 vN, vV;
  void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`;
const SES_F = /* glsl */`
  uniform float uGor; varying vec3 vN, vV;
  void main(){ float f = 1.0 - abs(dot(normalize(vN), normalize(vV))); float a = (0.16 + 0.9 * pow(f, 2.5)) * uGor; gl_FragColor = vec4(vec3(1.0, 0.98, 0.94) * (0.9 + 0.9 * f), a); }`;

/** sRGB hex → doğrusal Vector3 */
const dogrusal = (THREE, h) => { const c = new THREE.Color(h); return new THREE.Vector3(c.r, c.g, c.b); };

/**
 * Akış katmanlarını kurar. tab: akisTablolari(); geo: geometri(); ses: sesCizgisi(); secenek: n (iz), nGeri, bas/aci (kesit yüzleri).
 * Döner: { grup, durumAyarla(d), gorunum({ iz, harita, ses, ayrilma }), zaman(t), kesitAyarla(bas, aci, acik), dispose() }.
 */
export function akisKur(THREE, { tab, geo, ses, g = 1.2, kappa, n = 36000, nGeri = 3200, bas, aci }) {
  const grup = new THREE.Group(); grup.name = 'akis';
  const doku = (veri) => { const t = new THREE.DataTexture(veri, tab.n, 1, THREE.RGBAFormat, THREE.FloatType); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t; };
  const alanT = doku(tab.alan), zamanT = doku(tab.zaman);
  const U = {
    uAlanT: { value: alanT }, uZamanT: { value: zamanT }, uN: { value: tab.n }, uX0: { value: tab.x0 }, uX1: { value: tab.x1 }, uL: { value: geo.L },
    uRt: { value: geo.rt }, uRe: { value: geo.re }, uKappa: { value: kappa }, uAyrik: { value: 0 }, uXs: { value: geo.L }, uJetTan: { value: 0 },
    uMsonra: { value: 3 }, uWob: { value: 0 }, uDisTan: { value: 0 }, uMj: { value: 3.9 }, uZaman: { value: 0 },
    uHarita: { value: MACH_HARITASI.map((h) => dogrusal(THREE, h)) },
  };
  const atilacak = [alanT, zamanT];
  const kur = (geom, mat) => { atilacak.push(geom, mat); const m = new THREE.Mesh(geom, mat); m.frustumCulled = false; grup.add(m); return m; };

  /* dörtgen iz örneği */
  const dortgen = () => {
    const ig = new THREE.InstancedBufferGeometry();
    ig.setAttribute('position', new THREE.Float32BufferAttribute([0, -1, 0, 1, -1, 0, 0, 1, 0, 1, 1, 0], 3)); ig.setIndex([0, 1, 2, 2, 1, 3]);
    return ig;
  };
  /* 1. akış izleri */
  const rnd = tohumlu(20261204), tA = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) tA.set([rnd(), rnd() * Math.PI * 2, rnd(), rnd()], i * 4);
  const izG = dortgen(); izG.setAttribute('aTohum', new THREE.InstancedBufferAttribute(tA, 4)); izG.instanceCount = n;
  const izU = { ...U, uDongu: { value: 7.5 }, uIz: { value: 0.014 }, uKalin: { value: 0.0017 }, uParlak: { value: 0.95 } };
  const izMalz = new THREE.ShaderMaterial({ uniforms: izU, vertexShader: IZ_V, fragmentShader: IZ_F, transparent: true, depthWrite: false, toneMapped: false });
  const iz = kur(izG, izMalz); iz.renderOrder = 5;

  /* 2. geri akış girdapları (yalnız ayrılmada görünür) */
  const gA = new Float32Array(nGeri * 4);
  for (let i = 0; i < nGeri; i++) gA.set([rnd(), rnd() * Math.PI * 2, Math.sqrt(rnd()), rnd()], i * 4);
  const gG = dortgen(); gG.setAttribute('aTohum', new THREE.InstancedBufferAttribute(gA, 4)); gG.instanceCount = nGeri;
  const gU = { ...U, uKalin: { value: 0.0022 }, uGor: { value: 0.5 } };
  const geri = kur(gG, new THREE.ShaderMaterial({ uniforms: gU, vertexShader: GERI_V, fragmentShader: IZ_F, transparent: true, depthWrite: false, toneMapped: false }));
  geri.renderOrder = 5;

  /* 3. ayrılma halkaları */
  const halka = (renk, salin, kesik, kalin) => {
    const u = { ...U, uSabitX: { value: geo.L }, uSalin: { value: salin }, uRenk: { value: new THREE.Vector3(...renk) }, uKesik: { value: kesik }, uGor: { value: 0 } };
    const m = kur(new THREE.TorusGeometry(1, kalin, 8, 256), new THREE.ShaderMaterial({ uniforms: u, vertexShader: HALKA_V, fragmentShader: HALKA_F, toneMapped: false }));
    m.renderOrder = 6; return { m, u };
  };
  const hSum = halka([3.2, 1.9, 1.0], 1, 0, 0.0075), hSch = halka([0.75, 0.86, 1.05], 0, 1, 0.0045);

  /* 4. Mach haritası: kesit yüzlerinin iki yarım düzlemi (ızgara: x ∈ [0, 1] × q ∈ [0, 1]; konum gölgelendiricide) */
  const izgara = (nx = 260, nq = 18) => {
    const p = [], idx = [];
    for (let i = 0; i <= nx; i++) for (let j = 0; j <= nq; j++) p.push(i / nx, j / nq, 0);
    for (let i = 0; i < nx; i++) for (let j = 0; j < nq; j++) { const a = i * (nq + 1) + j, b = a + nq + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    const gg = new THREE.BufferGeometry(); gg.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); gg.setIndex(idx); return gg;
  };
  const haritalar = [0, 1].map((k) => {
    const u = { ...U, uPhi: { value: k ? bas + aci : bas }, uGor: { value: 1 } };
    const m = kur(izgara(), new THREE.ShaderMaterial({ uniforms: u, vertexShader: HARITA_V, fragmentShader: HARITA_F, side: THREE.DoubleSide, transparent: true, depthWrite: false, toneMapped: false }));
    m.renderOrder = 3; return { m, u };
  });

  /* 5. ses yüzeyi (M = 1): ses çizgisinin dönel yüzeyi + duvardaki halka */
  const sesG = new THREE.LatheGeometry(ses.map(([x, r]) => new THREE.Vector2(Math.max(1e-4, r * 0.995), -x)), 160);
  const sesU = { uGor: { value: 0.6 } };
  const sesM = kur(sesG, new THREE.ShaderMaterial({ uniforms: sesU, vertexShader: SES_V, fragmentShader: SES_F, side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
  sesM.renderOrder = 4;

  return {
    grup, uniforms: U,
    /** model durum() çıktısından ayrılma, jet ve çıkış açıları. */
    durumAyarla(d) {
      const a = d.ayrilma;
      U.uAyrik.value = a ? 1 : 0;
      U.uXs.value = a ? a.x : geo.L;
      U.uJetTan.value = a ? Math.tan(Math.max(-0.35, Math.min(0.35, a.jetAci))) : 0;
      U.uWob.value = a ? 0.035 * geo.L : 0;
      const Mj = d.Mj ?? d.Me * 1.25;
      U.uMsonra.value = Mj; U.uMj.value = Mj;
      U.uDisTan.value = Math.tan(Math.max(-0.4, Math.min(0.9, (d.sinirAci ?? 0) * 0.6)));
      hSum.u.uGor.value = a ? 1 : 0;
      if (d.schmucker && d.schmucker.x < geo.L) { hSch.u.uSabitX.value = d.schmucker.x; hSch.u.uGor.value = 1; } else hSch.u.uGor.value = 0;
    },
    /** görünürlük ağırlıkları [0, 1] */
    gorunum(o = {}) {
      const w = { iz: 1, harita: 1, ses: 0.6, ayrilma: 1, ...o };
      iz.visible = w.iz > 0.01; izU.uParlak.value = 0.95 * w.iz;
      for (const h of haritalar) { h.m.visible = w.harita > 0.01; h.u.uGor.value = w.harita; }
      sesM.visible = w.ses > 0.01; sesU.uGor.value = w.ses;
      gU.uGor.value = 0.5 * w.ayrilma; geri.visible = w.ayrilma > 0.01;
      hSum.m.visible = hSch.m.visible = w.ayrilma > 0.01;
    },
    zaman(t) { U.uZaman.value = t; },
    dispose() { for (const o of atilacak) o.dispose(); },
  };
}
