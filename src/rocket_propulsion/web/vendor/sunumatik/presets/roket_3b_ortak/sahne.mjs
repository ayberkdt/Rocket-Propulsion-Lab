/* sahne.mjs — roket 3B vitrin sahnelerinin ORTAK render hattı (2026-12-04).
 *
 * Neden ayrı bir hat: roket_motor_* sayfaları düz ton eşlemeli tek geçişle çizer; akkor lüle, plüm ve parlak metal
 * orada ya beyaza patlar ya da gri kalır. Bu hat "film" görünümünü verir, her adımı adlandırır:
 *
 *   adım                     ne yapar                                               neden
 *   ─────────────────────    ────────────────────────────────────────────────────   ──────────────────────────────────
 *   HDR + MSAA hedef         HalfFloat, 4 örnek; sahne ton eşlemesiz çizilir          bloom için 1'in üstü korunmalı
 *   ortam (PMREM)            core/studyo-ortami.mjs softbox odası                     metal yansıttığı şeyden görünür
 *   SAO (isteğe bağlı)       derinlikten ekran uzayı ortam örtmesi, yarı çözünürlük    kesitte iç köşeler okunur
 *   bloom                    eşik + yumuşak diz → 6 kademeli aşağı (13 dokunuş)        akkor yüzey ve plüm ışık saçar;
 *                            → çadır süzgeçle yukarı toplama                           yalnız eşiği aşan (emisif) piksel
 *   çıkış                    AO × renk + bloom, ACES, hafif vinyet ve gren, sRGB       tek ton eşleme, tek renk uzayı
 *
 * Kurallar: ışıklar userData.source taşır (core/scene-lighting.mjs ilkesi). Bloom ışığı kaynak değildir; yalnız
 * emisif yüzeyin (sıcak metal, plüm) objektifte saçılmasıdır. Arayüz kromunda ışıma yoktur (ux-yasalari).
 *
 * Kullanım:
 *   import { THREE, ortam, kurSahne, kameraYonetmeni, dongu } from '../roket_3b_ortak/sahne.mjs';
 *   const O = ortam();
 *   const S = kurSahne(document.querySelector('#r3-tuval'), { DISA: O.DISA, arkaPlan: 'uzay' });
 *   const Y = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
 *   dongu(S, O, (t, dt) => { Y.adim(dt); ... });
 *
 * THREE tek kopyadır (importmap: ../moon_advanced/vendor/three.module.min.js). */
import * as THREE from 'three';
import { OrbitControls } from '../moon_advanced/vendor/controls/OrbitControls.js';
import { studyoOrtami } from '../core/studyo-ortami.mjs';

export { THREE, OrbitControls };

/** URL ve kullanıcı tercihleri: ?export=1 durağan kare, ?t= zaman (s), ?sahne= bölüm, azaltılmış hareket. */
export function ortam() {
  const q = new URLSearchParams(location.search), DISA = q.get('export') === '1';
  const t = Number(q.get('t'));
  if (DISA) document.documentElement.dataset.export = 'true';   // depo sözleşmesi: html[data-export="true"] (preset-kodu, lab-scene okur)
  return { q, DISA, t: Number.isFinite(t) ? t : null, sahne: q.get('sahne'), azHareket: DISA || matchMedia('(prefers-reduced-motion: reduce)').matches };
}

const TAM_EKRAN_V = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';

/** Arka plan: ekran uzayı degrade (CanvasTexture). 'uzay' neredeyse siyah, 'studyo' koyu kömür sonsuz fon. */
function arkaPlanDokusu(THREE, tur) {
  const c = document.createElement('canvas'); c.width = 16; c.height = 512;
  const g = c.getContext('2d'), d = g.createLinearGradient(0, 0, 0, 512);
  if (tur === 'studyo') { d.addColorStop(0, '#1a1d23'); d.addColorStop(0.55, '#121418'); d.addColorStop(1, '#08090b'); }
  else { d.addColorStop(0, '#05070b'); d.addColorStop(0.6, '#07090e'); d.addColorStop(1, '#0b0e14'); }
  g.fillStyle = d; g.fillRect(0, 0, 16, 512);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

/** Yıldız alanı (tohumlu, belirleyici): uzay sahnelerinde ufuk duygusu. Sahneye eklenir, döndürülür. */
export function yildizlar(THREE, { n = 2200, r = 400, tohum = 7 } = {}) {
  let a = tohum >>> 0; const rnd = () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const p = new Float32Array(n * 3), c = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = rnd() * 2 - 1, f = rnd() * Math.PI * 2, s = Math.sqrt(1 - u * u);
    p.set([r * s * Math.cos(f), r * u, r * s * Math.sin(f)], i * 3);
    const k = 0.35 + 0.65 * rnd() ** 3, sic = rnd();
    c.set([k * (0.85 + 0.15 * sic), k * 0.9, k * (1.05 - 0.15 * sic)], i * 3);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('color', new THREE.BufferAttribute(c, 3));
  const m = new THREE.Points(g, new THREE.PointsMaterial({ size: 1.4, sizeAttenuation: false, vertexColors: true, depthWrite: false, fog: false }));
  m.userData.source = 'yıldız alanı (dekor değil: uzay ortamında ufuk ve dönüş ipucu)';
  return m;
}

/** Stüdyo zemini: kenara doğru sönen koyu disk; gölge alır. Yarıçap r (m). */
export function zemin(THREE, { r = 30, renk = 0x0c0e12, y = 0 } = {}) {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'), d = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  d.addColorStop(0, '#fff'); d.addColorStop(0.55, '#bbb'); d.addColorStop(1, '#000');
  g.fillStyle = d; g.fillRect(0, 0, 256, 256);
  const alfa = new THREE.CanvasTexture(c);
  const m = new THREE.Mesh(new THREE.CircleGeometry(r, 96), new THREE.MeshStandardMaterial({ color: renk, roughness: 0.62, metalness: 0.0, alphaMap: alfa, transparent: true, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = y; m.receiveShadow = true; m.renderOrder = -1;
  return m;
}

/**
 * Renderer + sahne + kamera + ışık + son işleme. kap: tuvalin konacağı öğe (boyutu buradan okunur).
 * Seçenekler: DISA (export: preserveDrawingBuffer), arkaPlan 'uzay' | 'studyo', pozlama, ortamGuc,
 * bloom { guc, esik, diz }, ao (true/false), golge (true/false), fov.
 * Döner: { renderer, scene, kamera, kontrol, isiklar, boyut(), ciz(), ayar, yildizEkle() }.
 * WebGL yoksa kap içine okunur bir hata yazar ve fırlatır.
 */
export function kurSahne(kap, { DISA = false, arkaPlan = 'uzay', pozlama = 1.0, ortamGuc = 1.0, bloom = {}, ao = true, golge = true, fov = 32 } = {}) {
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: DISA, powerPreference: 'high-performance' }); }
  catch (hata) {
    kap.closest('[aria-busy]')?.removeAttribute('aria-busy');
    kap.insertAdjacentHTML('beforeend', '<p class="r3-hata" role="alert"><b>3B sahne açılamadı.</b> Bu sayfa WebGL2 ister; tarayıcıda donanım hızlandırmayı açıp sayfayı yenileyin.</p>');
    throw hata;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = pozlama;
  renderer.shadowMap.enabled = golge; renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.localClippingEnabled = true;
  renderer.autoClear = false;
  renderer.domElement.classList.add('r3-3b');
  kap.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = arkaPlanDokusu(THREE, arkaPlan);
  scene.environment = studyoOrtami(THREE, renderer, { yukari: 'y', guc: 1.0 });
  scene.environmentIntensity = ortamGuc;

  const kamera = new THREE.PerspectiveCamera(fov, 16 / 9, 0.02, 2000);
  kamera.position.set(6, 3, 8);
  const kontrol = new OrbitControls(kamera, renderer.domElement);
  kontrol.enableDamping = true; kontrol.dampingFactor = 0.07; kontrol.enablePan = false; kontrol.rotateSpeed = 0.7; kontrol.zoomSpeed = 0.8;

  /* ışık: anahtar (sıcak, gölgeli), karşı kenar (soğuk), yarıküre dolgu. Oranlar stüdyo; her biri kaynağını adlandırır. */
  const anahtar = new THREE.DirectionalLight(0xfff1e0, 2.6); anahtar.position.set(6, 9, 5);
  anahtar.userData.source = 'anahtar ışık: stüdyo softbox (studyo-ortami.mjs sıcak kutusuyla aynı yön)';
  if (golge) { anahtar.castShadow = true; anahtar.shadow.mapSize.set(2048, 2048); anahtar.shadow.bias = -0.0004; anahtar.shadow.normalBias = 0.02; }
  const kenar = new THREE.DirectionalLight(0xcfe0ff, 1.6); kenar.position.set(-7, 4, -6);
  kenar.userData.source = 'kenar ışığı: soğuk karşı softbox (silueti fondan ayırır)';
  const dolgu = new THREE.HemisphereLight(0x8090a8, 0x0a0b0e, 0.35);
  dolgu.userData.source = 'yarıküre dolgu: oda sıçraması';
  scene.add(anahtar, anahtar.target, kenar, dolgu);
  /** Gölge kamerasını (merkez, yarıçap) kutusuna oturtur. */
  const golgeKutusu = (merkez = [0, 0, 0], r = 5) => {
    const k = anahtar.shadow.camera; k.left = -r; k.right = r; k.top = r; k.bottom = -r; k.near = 0.1; k.far = r * 6; k.updateProjectionMatrix();
    anahtar.target.position.set(...merkez);
    const yon = new THREE.Vector3(6, 9, 5).normalize().multiplyScalar(r * 2.5);
    anahtar.position.set(merkez[0] + yon.x, merkez[1] + yon.y, merkez[2] + yon.z);
  };
  golgeKutusu();

  const post = sonIslem(THREE, renderer, scene, kamera, { bloom, ao });
  const boyut = () => {
    const w = Math.max(1, kap.clientWidth), h = Math.max(1, kap.clientHeight);
    renderer.setSize(w, h, false); kamera.aspect = w / h; kamera.updateProjectionMatrix(); post.boyut(w, h);
  };
  boyut();
  new ResizeObserver(boyut).observe(kap);

  return { renderer, scene, kamera, kontrol, isiklar: { anahtar, kenar, dolgu }, golgeKutusu, boyut, ciz: post.ciz, ayar: post.ayar, hedef: post.ana,
    yildizEkle: (o) => { const y = yildizlar(THREE, o); scene.add(y); return y; } };
}

/** Son işleme: HDR MSAA → (SAO) → bloom → ACES çıkış. */
export function sonIslem(THREE, renderer, scene, kamera, { bloom = {}, ao = true } = {}) {
  const B = { guc: 0.9, esik: 1.0, diz: 0.6, ...bloom };
  const KADEME = 6;
  const derinlik = new THREE.DepthTexture(1, 1); derinlik.type = THREE.UnsignedIntType;
  const ana = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4, depthTexture: derinlik, depthBuffer: true });
  const rtOpt = { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
  const mip = Array.from({ length: KADEME }, () => new THREE.WebGLRenderTarget(1, 1, rtOpt));
  const aoRT = new THREE.WebGLRenderTarget(1, 1, rtOpt), aoRT2 = aoRT.clone();
  const dortgen = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); dortgen.frustumCulled = false;
  const ortoK = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const gec = (malz, hedef) => { dortgen.material = malz; renderer.setRenderTarget(hedef); renderer.render(dortgen, ortoK); };
  const SM = (u, f, o = {}) => new THREE.ShaderMaterial({ uniforms: u, vertexShader: TAM_EKRAN_V, fragmentShader: f, depthTest: false, depthWrite: false, ...o });

  /* bloom: ön süzgeç (eşik, yumuşak diz, Karis ağırlığı → ateş böceği yok) */
  const onSuz = SM({ tKay: { value: null }, uTx: { value: new THREE.Vector2() }, uEsik: { value: B.esik }, uDiz: { value: B.diz } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tKay; uniform vec2 uTx; uniform float uEsik, uDiz;
    vec3 al(vec2 o){ vec3 c = texture2D(tKay, vUv + o * uTx).rgb; return c / (1.0 + dot(c, vec3(0.2126, 0.7152, 0.0722)) * 0.25); }
    void main(){
      vec3 c = (al(vec2(-1.0,-1.0)) + al(vec2(1.0,-1.0)) + al(vec2(-1.0,1.0)) + al(vec2(1.0,1.0))) * 0.25;
      float p = max(c.r, max(c.g, c.b));
      float r = clamp(p - uEsik + uDiz, 0.0, 2.0 * uDiz); r = r * r / (4.0 * uDiz + 1e-4);
      c *= max(r, p - uEsik) / max(p, 1e-4);
      gl_FragColor = vec4(max(c, 0.0), 1.0);
    }`);
  const asagi = SM({ tKay: { value: null }, uTx: { value: new THREE.Vector2() } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tKay; uniform vec2 uTx;
    vec3 T(float x, float y){ return texture2D(tKay, vUv + vec2(x, y) * uTx).rgb; }
    void main(){
      vec3 e = T(0.0,0.0);
      vec3 k4 = T(-2.0,2.0) + T(2.0,2.0) + T(-2.0,-2.0) + T(2.0,-2.0);
      vec3 a4 = T(0.0,2.0) + T(-2.0,0.0) + T(2.0,0.0) + T(0.0,-2.0);
      vec3 i4 = T(-1.0,1.0) + T(1.0,1.0) + T(-1.0,-1.0) + T(1.0,-1.0);
      gl_FragColor = vec4(e * 0.125 + k4 * 0.03125 + a4 * 0.0625 + i4 * 0.125, 1.0);
    }`);
  const yukari = SM({ tKay: { value: null }, uTx: { value: new THREE.Vector2() }, uAg: { value: 1 } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tKay; uniform vec2 uTx; uniform float uAg;
    vec3 T(float x, float y){ return texture2D(tKay, vUv + vec2(x, y) * uTx).rgb; }
    void main(){
      vec3 c = T(-1.0,1.0) + 2.0*T(0.0,1.0) + T(1.0,1.0) + 2.0*T(-1.0,0.0) + 4.0*T(0.0,0.0) + 2.0*T(1.0,0.0) + T(-1.0,-1.0) + 2.0*T(0.0,-1.0) + T(1.0,-1.0);
      gl_FragColor = vec4(c / 16.0 * uAg, 1.0);
    }`, { blending: THREE.AdditiveBlending, transparent: true });

  /* SAO: core/gorunum-3b.mjs sonIsleme ile aynı kuruluş (derinlikten görüş uzayı, 14 örnek, iki taraflı bulanıklaştırma) */
  const ortak = { tDerinlik: { value: derinlik }, uProjTers: { value: new THREE.Matrix4() }, uProj: { value: new THREE.Matrix4() }, uCoz: { value: new THREE.Vector2(1, 1) } };
  const aoMalz = SM({ ...ortak, uYaricap: { value: 0.35 }, uGuc: { value: 0.8 } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tDerinlik; uniform mat4 uProjTers, uProj; uniform vec2 uCoz; uniform float uYaricap, uGuc;
    vec3 gorus(vec2 uv){ float d = texture2D(tDerinlik, uv).x; vec4 p = uProjTers * vec4(uv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0); return p.xyz / p.w; }
    float h12(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
    void main(){
      float d0 = texture2D(tDerinlik, vUv).x;
      if (d0 >= 0.99999) { gl_FragColor = vec4(1.0); return; }
      vec3 P = gorus(vUv); vec3 N = normalize(cross(dFdx(P), dFdy(P)));
      float rEkran = uYaricap * uProj[1][1] / max(0.05, -P.z) * 0.5;
      float aci = h12(gl_FragCoord.xy) * 6.2831853, top = 0.0;
      for (int i = 0; i < 14; i++){
        float t = (float(i) + 0.5) / 14.0, a = aci + float(i) * 2.3999632;
        vec3 Q = gorus(vUv + vec2(cos(a), sin(a)) * t * rEkran * vec2(uCoz.y / uCoz.x, 1.0));
        vec3 v = Q - P; float vv = dot(v, v);
        float w = 1.0 - smoothstep(0.0, uYaricap * uYaricap * 4.0, vv);
        top += w * max(0.0, dot(v, N) - 0.02 * -P.z) / (vv + 0.02);
      }
      gl_FragColor = vec4(vec3(clamp(1.0 - uGuc * 2.0 * top / 14.0, 0.0, 1.0)), 1.0);
    }`);
  const bulanik = (yon) => SM({ ...ortak, tAO: { value: null }, uYon: { value: new THREE.Vector2(...yon) } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tAO, tDerinlik; uniform vec2 uYon, uCoz; uniform mat4 uProjTers;
    float lin(vec2 uv){ float d = texture2D(tDerinlik, uv).x; vec4 p = uProjTers * vec4(uv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0); return -p.z / p.w; }
    void main(){
      float z0 = lin(vUv), s = 0.0, w = 0.0;
      for (int i = -4; i <= 4; i++){
        vec2 uv = vUv + uYon * float(i) / uCoz;
        float k = exp(-float(i * i) / 10.0) * (1.0 - smoothstep(0.0, 0.04 * z0, abs(lin(uv) - z0)));
        s += texture2D(tAO, uv).r * k; w += k;
      }
      gl_FragColor = vec4(vec3(s / max(w, 1e-4)), 1.0);
    }`);
  const bulX = bulanik([1, 0]), bulY = bulanik([0, 1]);

  const cikis = SM({ tRenk: { value: ana.texture }, tBloom: { value: mip[0].texture }, tAO: { value: aoRT.texture }, uAOAcik: { value: ao ? 1 : 0 },
    uBloom: { value: B.guc }, uVinyet: { value: 0.28 }, uGren: { value: 0.018 }, uZaman: { value: 0 } }, /* glsl */`
    varying vec2 vUv; uniform sampler2D tRenk, tBloom, tAO; uniform float uAOAcik, uBloom, uVinyet, uGren, uZaman;
    float h12(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
    void main(){
      vec3 c = texture2D(tRenk, vUv).rgb * mix(1.0, texture2D(tAO, vUv).r, uAOAcik);
      c += texture2D(tBloom, vUv).rgb * uBloom;
      vec2 q = vUv - 0.5; c *= 1.0 - uVinyet * dot(q, q) * 2.0;
      gl_FragColor = vec4(c, 1.0);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
      gl_FragColor.rgb += (h12(gl_FragCoord.xy + uZaman) - 0.5) * uGren;
    }`);

  let W = 1, H = 1;
  function boyut(w, h) {
    const pr = renderer.getPixelRatio(); W = Math.max(1, Math.floor(w * pr)); H = Math.max(1, Math.floor(h * pr));
    ana.setSize(W, H);
    let mw = W, mh = H;
    for (const m of mip) { mw = Math.max(1, mw >> 1); mh = Math.max(1, mh >> 1); m.setSize(mw, mh); }
    aoRT.setSize(Math.ceil(W / 2), Math.ceil(H / 2)); aoRT2.setSize(Math.ceil(W / 2), Math.ceil(H / 2));
    ortak.uCoz.value.set(Math.ceil(W / 2), Math.ceil(H / 2));
  }
  let sayac = 0;
  function ciz() {
    renderer.setRenderTarget(ana); renderer.clear(true, true, true); renderer.render(scene, kamera);
    if (cikis.uniforms.uAOAcik.value > 0) {
      ortak.uProj.value.copy(kamera.projectionMatrix); ortak.uProjTers.value.copy(kamera.projectionMatrixInverse);
      gec(aoMalz, aoRT); bulX.uniforms.tAO.value = aoRT.texture; gec(bulX, aoRT2); bulY.uniforms.tAO.value = aoRT2.texture; gec(bulY, aoRT);
    }
    if (cikis.uniforms.uBloom.value > 0) {
      onSuz.uniforms.tKay.value = ana.texture; onSuz.uniforms.uTx.value.set(1 / W, 1 / H); gec(onSuz, mip[0]);
      for (let i = 1; i < KADEME; i++) { asagi.uniforms.tKay.value = mip[i - 1].texture; asagi.uniforms.uTx.value.set(1 / mip[i - 1].width, 1 / mip[i - 1].height); gec(asagi, mip[i]); }
      for (let i = KADEME - 1; i > 0; i--) { yukari.uniforms.tKay.value = mip[i].texture; yukari.uniforms.uTx.value.set(1 / mip[i].width, 1 / mip[i].height); gec(yukari, mip[i - 1]); }
    }
    cikis.uniforms.uZaman.value = (sayac++ % 64) * 1.7;
    gec(cikis, null);
  }
  return { ciz, boyut, ana, ayar: { bloom: { esik: onSuz.uniforms.uEsik, diz: onSuz.uniforms.uDiz }, ao: aoMalz.uniforms, cikis: cikis.uniforms } };
}

/**
 * Kamera yönetmeni: çekimden çekime yumuşak geçiş (hedef doğrusal, bakış vektörü küresel ara değer, smootherstep).
 * Kullanıcı sürüklemeye başlarsa geçiş bırakılır (Jakob: kamerayı elden almayız).
 *   Y.git({ konum: [x, y, z], hedef: [x, y, z], sure: 1.8 });  Y.adim(dt) her karede.
 *   Y.git({ ..., kay: [fx, fy] }): görüntü kaydırması (tuval eni / boyu kesri; + sağa / aşağı). Verilmezse kameranın
 *   görüntü kaydırmasına dokunulmaz (sahne kendi yönetiyorsa, ör. roket_arac_3b, bozulmaz).
 */
export function kameraYonetmeni(kamera, kontrol, azHareket = false) {
  let g = null, kay = [0, 0];
  const v = new THREE.Vector3(), s0 = new THREE.Spherical(), s1 = new THREE.Spherical();
  kontrol.addEventListener('start', () => { g = null; });   // kaydırma kalır: model ekranda yerinden sıçramaz
  const sm = x => x * x * x * (x * (x * 6 - 15) + 10);
  return {
    git({ konum, hedef, sure = 1.8, kay: kay1 }) {
      const h1 = new THREE.Vector3(...hedef), p1 = new THREE.Vector3(...konum);
      if (azHareket || sure <= 0) { kontrol.target.copy(h1); kamera.position.copy(p1); if (kay1) { kay = [...kay1]; kayUygula(kamera, kay); } kontrol.update(); g = null; return; }
      const h0 = kontrol.target.clone();
      s0.setFromVector3(v.subVectors(kamera.position, h0)); s1.setFromVector3(v.subVectors(p1, h1));
      let dTheta = s1.theta - s0.theta; dTheta -= Math.round(dTheta / (2 * Math.PI)) * 2 * Math.PI;
      g = { h0, h1, a: s0.clone(), b: new THREE.Spherical(s1.radius, s1.phi, s0.theta + dTheta), t: 0, sure, k0: [...kay], k1: kay1 ? [...kay1] : null };
    },
    adim(dt) {
      if (!g) return false;
      g.t = Math.min(1, g.t + dt / g.sure); const k = sm(g.t);
      kontrol.target.lerpVectors(g.h0, g.h1, k);
      const s = new THREE.Spherical(g.a.radius + (g.b.radius - g.a.radius) * k, g.a.phi + (g.b.phi - g.a.phi) * k, g.a.theta + (g.b.theta - g.a.theta) * k);
      kamera.position.copy(kontrol.target).add(v.setFromSpherical(s));
      if (g.k1) { kay = [g.k0[0] + (g.k1[0] - g.k0[0]) * k, g.k0[1] + (g.k1[1] - g.k0[1]) * k]; kayUygula(kamera, kay); }
      if (g.t >= 1) g = null;
      return true;
    },
    get aktif() { return !!g; },
  };
}

/** Görüntü kaydırması: kesir (fx, fy) kadar içerik sağa / aşağı. Yeniden boyutlamada (aspect değişimi) kesir korunur. */
export function kayUygula(kamera, [fx, fy]) {
  if (Math.abs(fx) < 1e-5 && Math.abs(fy) < 1e-5) { kamera.clearViewOffset(); return; }
  const a = kamera.aspect; kamera.setViewOffset(a, 1, -fx * a, -fy, a, 1);
}

/**
 * Döndürme / yakınlaştırma ekseni modelin merkezinde kalsın diye çekimi dönüştürür. Serbest dikdörtgene sığdırma (sigdirSerbest)
 * modeli ekranda yerleştirmek için hedefi modelin dışına kaydırır; kullanıcı sürükleyince model o boş nokta çevresinde savrulup
 * sayfa dışına (başlık altına) kayıyordu. Burada hedef, model merkezinin bakış düzlemindeki izdüşümüne taşınır (saf kaydırma,
 * bakış yönü ve uzaklık aynı) ve aradaki ekran farkı görüntü kaydırmasına (kay) aktarılır: başlangıç karesi hedef derinliğindeki
 * noktalar için birebir aynı kalır, döndürme ve yakınlaştırma model merkezinde olur.
 *   const c2 = pivotKay(THREE, kamera, c, merkez)  →  { ...c, hedef, konum, kay }
 */
export function pivotKay(THREE, kamera, c, merkez) {
  if (!merkez || !c?.hedef || !c?.konum) return { ...c, kay: [0, 0] };
  const T = new THREE.Vector3(...c.hedef), P = new THREE.Vector3(...c.konum), M = merkez.clone();
  const n = P.clone().sub(T).normalize(), Mp = M.sub(n.clone().multiplyScalar(M.clone().sub(T).dot(n)));
  const cam = new THREE.PerspectiveCamera(kamera.fov, kamera.aspect, kamera.near, kamera.far);
  cam.position.copy(P); cam.up.set(0, 1, 0); cam.lookAt(T); cam.updateMatrixWorld(); cam.updateProjectionMatrix();
  const q = Mp.clone().project(cam), t = Mp.clone().sub(T);
  return { ...c, hedef: Mp.toArray(), konum: P.add(t).toArray(), kay: [q.x / 2, -q.y / 2] };
}

/**
 * Gölgelendiricileri ana iş parçacığını kilitlemeden derler (KHR_parallel_shader_compile). Program anahtarı (ton eşleme,
 * renk uzayı) çizim hedefine bağlıdır: sahne HDR hedefine (S.hedef) çizildiği için onunla derlenir; tuvale derlemek aynı
 * malzemeyi ikinci kez derletir. kok görünür alt ağacı derlenir; gizli nesne derlenmez (önce görünür yapın).
 * Sınır (three r184): compile yerel kırpma düzlemi sayısını görmez (o durum yalnız render'da kurulur), gölge derinlik
 * ve son işlem programları da derlenmez; kesitli malzemeler ilk karede yine eşzamanlı derlenir (2026-12-04 ölçümü: parça
 * sayfasında 25 program). Ana iş parçacığının en uzun kilidi 11–12 s'den 3–7 s'ye indi.
 * Döner: derleme bitince çözülen Promise (hata yutulur).
 */
export function derleEszamansiz(S, kok = S.scene, sahne = null) {
  const r = S.renderer;
  const onceki = r.getRenderTarget(); if (S.hedef) r.setRenderTarget(S.hedef);
  try { r.compile(kok, S.kamera, sahne); } catch { /* derlenemeyen malzeme ilk karede yine denenir */ } finally { r.setRenderTarget(onceki); }
  /* Hazırlığı kendimiz yoklarız: compileAsync'in denetçisi derlemeden sonra atılan malzemede (sayfa sahneyi yeniden
     kurunca) setTimeout içinde hata verip söz hiç çözülmüyordu; burada canlı program listesi yoklanır, en çok 15 s. */
  if (!r.extensions?.get?.('KHR_parallel_shader_compile')) return Promise.resolve();
  return new Promise((coz) => {
    const bas = performance.now();
    const bak = () => {
      let tamam = true;
      try { for (const p of r.info.programs) if (p.isReady && !p.isReady()) { tamam = false; break; } } catch { tamam = true; }
      if (tamam || performance.now() - bas > 15000) coz(); else setTimeout(bak, 16);
    };
    bak();
  });
}

/**
 * Ana döngü. guncelle(t, dt) her kare; sonra kontrol.update() ve S.ciz().
 * export (?export=1): t = O.t ?? 0 ile tek kare çizer, sonra kap[aria-busy] kaldırılır.
 * azaltılmış hareket: zaman akmaz (t sabit), etkileşimde yeniden çizilir.
 * Sekme gizliyken çizmez. Döner: { ciz() } — dışarıdan tek kare istemek için.
 */
export function dongu(S, O, guncelle, { meşgul = null } = {}) {
  const hazir = () => { (meşgul ?? S.renderer.domElement.closest('[aria-busy]'))?.removeAttribute('aria-busy'); document.documentElement.dataset.r3Hazir = '1'; };
  let t = O.t ?? 0, son = performance.now(), istek = true;
  const tekKare = () => { guncelle(t, 0); S.kontrol.update(); S.ciz(); };
  /* tuval boyu değişince (kurSahne'nin gözlemcisi tuvali temizler) yeniden çiz: azaltılmış harekette ve export'ta kare kararmasın */
  const kap = S.renderer.domElement.parentElement;
  /* Gölgelendiriciler ilk kareden önce eşzamansız derlenir (KHR_parallel_shader_compile): eşzamanlı derleme ana iş
     parçacığını 5–13 s kilitliyordu (2026-12-04 ölçümü, 28–60 program). Sahne t anına kurulup derlenir; ilk kare ve
     hazır işareti derleme bitince gelir. compileAsync yoksa (eski three) hemen çizilir. */
  let derlendi = false;
  const derle = (() => { try { guncelle(t, 0); S.kontrol.update(); return derleEszamansiz(S); } catch { return Promise.resolve(); } })()
    .then(() => { derlendi = true; });
  if (O.DISA) {
    if (kap) new ResizeObserver(() => { if (derlendi) tekKare(); }).observe(kap);
    /* hazır işareti yalnız rAF'a bağlı kalmasın: arka plandaki sekmede (aynı tarayıcıda eşzamanlı kare çeken iki işlem)
       rAF hiç gelmez ve sayfa "hazırlanıyor"da kalırdı. Hangisi önce gelirse (rAF ya da 250 ms) son kare çizilir. */
    derle.then(() => {
      tekKare(); let bitti = false;
      const bitir = () => { if (bitti) return; bitti = true; tekKare(); hazir(); };
      requestAnimationFrame(bitir); setTimeout(bitir, 250);
    });
    return { ciz: () => { if (derlendi) tekKare(); }, get t() { return t; } };   // derleme bitmeden çizim eşzamanlı beklemeye düşer; bitince zaten çizilir
  }
  S.kontrol.addEventListener('change', () => { istek = true; });
  if (kap) new ResizeObserver(() => { istek = true; }).observe(kap);
  function kare(simdi) {
    const dt = Math.max(0, Math.min(0.05, (simdi - son) / 1000)); son = simdi;   // ilk rAF zamanı performance.now()'dan önce olabilir
    if (!document.hidden) {
      if (!O.azHareket) t += dt;
      const devingen = !O.azHareket || istek;
      if (devingen) { guncelle(t, O.azHareket ? 0 : dt); S.kontrol.update(); S.ciz(); istek = false; }
    }
    requestAnimationFrame(kare);
  }
  derle.then(() => { son = performance.now(); tekKare(); hazir(); requestAnimationFrame(kare); });
  return { ciz: () => { istek = true; }, get t() { return t; }, set t(v) { t = v; istek = true; } };
}
