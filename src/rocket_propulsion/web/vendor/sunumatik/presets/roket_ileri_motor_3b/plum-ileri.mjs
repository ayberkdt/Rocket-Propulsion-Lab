/* plum-ileri.mjs — ileri lüleler için hacimsel akış ışıması: HALKA (iç + dış sınırlı) plüm ve RDE patlama cephesi.
 *
 * roket_3b_ortak/plum.mjs tek bir dış sınırla çan lüle jetini çizer. Tıkaç, E-D ve RDE'de akış iki sınır arasındadır:
 *   halka aerospike   iç: tıkaç yüzeyi → kesik tabanda dolaşım bölgesi;  dış: ortam basıncının biçimlediği serbest sınır
 *   doğrusal          aynısı düzlemde (|x|), z boyunca W genişlikte; sol/sağ rampa ayrı parlaklık (ayrımlı kısma)
 *   E-D               iç: iz (açık/kapalı) serbest sınırı;  dış: lüle duvarı
 *   çan iç akışı      iç: 0;  dış: duvar (kesitte lüle içi kara boşluk kalmasın)
 * Sınırlar 16 örnekle uniform dizide verilir (fizik model.mjs'te; burada yalnız görüntü). Işıma yoğunluğu
 * süreklilikten ölçeklenir: parlaklık ∝ A0 / A(s) (genişleyen akış söner; vakumda açılan plüm kendiliğinden soluklaşır).
 * Renk ve türbülans plum.mjs PLUM_YAKIT tablosundan (gösterim). Elmaslar yalnız birleşik sütunda, genlik çağırandan.
 *
 * Eksen: yerel y = 0 başlangıç düzlemi, akış −Y. Işın yürütme: arka yüzlü vekil silindir (plum.mjs ile aynı kuruluş). */
import { PLUM_YAKIT } from '../roket_3b_ortak/plum.mjs';

const N = 16;
const V = /* glsl */`varying vec3 vPos; void main(){ vPos = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const F = /* glsl */`
  precision highp float;
  varying vec3 vPos;
  uniform vec3 uKamera;
  uniform float uR, uL, uSpan, uIc[${N}], uDis[${N}], uA0, uRef, uPlanar, uW, uParlak, uZaman, uElmas, uLc, uYayil, uTaban, uIcKat, uAdim, uKurum, uYogun;
  uniform float uCekMerkez, uKesme, uCep, uCepR, uCepS, uYelpaze, uKesit;
  uniform vec2 uSolSag;
  uniform vec3 uCekirdek, uKenar, uDiskRenk;

  float h13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
  float gurultu(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(h13(i), h13(i + vec3(1,0,0)), f.x), mix(h13(i + vec3(0,1,0)), h13(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(h13(i + vec3(0,0,1)), h13(i + vec3(1,0,1)), f.x), mix(h13(i + vec3(0,1,1)), h13(i + vec3(1,1,1)), f.x), f.y), f.z); }
  float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 3; i++){ s += a * gurultu(p); p = p * 2.07 + 5.3; a *= 0.5; } return s; }

  float rIc(float s){
    if (s >= uSpan) return uIc[${N - 1}] * exp(-(s - uSpan) / (0.25 * uSpan + 1e-3));
    float u = clamp(s / uSpan, 0.0, 1.0) * ${(N - 1).toFixed(1)}; int i = int(min(floor(u), ${(N - 2).toFixed(1)})); return mix(uIc[i], uIc[i + 1], u - float(i));
  }
  float rDis(float s){
    if (s >= uSpan){ float d = s - uSpan; float r = uDis[${N - 1}] + d * uYayil; return r * (1.0 + 0.10 * uElmas * cos(6.2831853 * d / uLc) * exp(-d / (3.0 * uLc))); }
    float u = clamp(s / uSpan, 0.0, 1.0) * ${(N - 1).toFixed(1)}; int i = int(min(floor(u), ${(N - 2).toFixed(1)})); return mix(uDis[i], uDis[i + 1], u - float(i));
  }

  vec3 isima(vec3 p){
    float s = -p.y; if (s < 0.0 || s > uL) return vec3(0.0);
    /* kesit: lüle içinde kameraya bakan çeyrekteki (φ ∈ (0, π/2)) gaz da çıkarılır → iç yapı (iz, halka) görünür */
    if (uKesit > 0.5 && s < uSpan) { float ph = atan(p.x, p.z); if (ph > 0.0 && ph < 1.5707963) return vec3(0.0); }
    float r = uPlanar > 0.5 ? abs(p.x) : length(p.xz);
    float ri = rIc(s), ro = rDis(s), w = max(ro - ri, 0.004 * uRef);
    float eta = (r - ri) / w;
    if (eta > 1.5) return vec3(0.0);
    float n = fbm(vec3(p.x * 7.0 / uRef, (s - uZaman * uRef * 3.0) * 3.2 / uRef, p.z * 7.0 / uRef));
    float govde = smoothstep(-0.04, 0.05, eta) * smoothstep(1.18 + 0.3 * n, 0.62, eta);
    float alan = uPlanar > 0.5 ? w : (ro * ro - ri * ri);
    float yog = clamp(uA0 / max(alan, 1e-5), 0.08, 1.4);
    float sonum = exp(-s / (uL * 0.42));
    float cekPay = exp(-pow(eta - uCekMerkez, 2.0) * 5.0);
    vec3 c = mix(uKenar, uCekirdek, cekPay) * govde * (0.55 + 0.75 * n * smoothstep(0.25, 1.0, eta));
    /* iç sıcak tabaka: akış duvara (tıkaç yüzeyine) yaslandığı yerde parlak, ince */
    c += uCekirdek * exp(-eta * eta * 60.0) * step(-0.02, eta) * uIcKat * step(s, uSpan);
    /* iç boşluk (kesik taban ya da E-D izi): dolaşan, soğumuş gaz; sönük sıcak */
    if (eta < 0.0) c += uKenar * uTaban * exp(eta * 2.5) * (0.4 + 0.6 * n) * step(s, uSpan * 1.3);
    /* kesme tabakası: iç serbest sınırda (eta ≈ 0) gürültüyle titreyen ince bant (E-D izi) */
    if (uKesme > 0.0) c += mix(uKenar, uCekirdek, 0.35) * exp(-eta * eta * 90.0) * (0.25 + 1.3 * n * n) * uKesme * step(s, uSpan);
    /* iz cebi: tablanın arkasında dönen sıcak gaz (halka girdap kesiti; sarmal desen zamanla döner) — gösterim */
    if (uCep > 0.0 && eta < 0.15) {
      vec2 q = vec2(r - uCepR, s - uCepS); float rho = length(q) / (0.6 * uCepR + 1e-4), psi = atan(q.y, q.x);
      float sarmal = 0.5 + 0.5 * sin(psi * 2.0 - rho * 5.0 + uZaman * 3.0);
      c += mix(uKenar, vec3(1.0, 0.45, 0.15), 0.6) * exp(-rho * rho * 1.4) * (0.3 + 0.7 * sarmal) * (0.5 + 0.8 * n) * uCep;
    }
    /* genleşme yelpazesi: tabla kenarından (r = ri, s = 0) yayılan Mach çizgileri — akış içinde ince ışınlar */
    if (uYelpaze > 0.0 && eta > -0.05 && eta < 1.1) {
      vec2 q = vec2(r - uIc[0], s); float a = atan(q.y, q.x), dq = length(q);
      float isin = pow(0.5 + 0.5 * cos(a * 14.0), 16.0) * step(0.0, a);
      c += mix(uCekirdek, vec3(1.0), 0.4) * isin * exp(-dq / (1.1 * uIc[0] + 1e-4)) * smoothstep(0.004, 0.03, dq) * uYelpaze;
    }
    /* elmaslar: birleşik sütunda eksen üzerinde düğümler */
    float d = s - uSpan;
    if (d > 0.0 && uElmas > 0.0){
      float f = fract(d / uLc);
      float dugum = exp(-pow((f - 0.5) / 0.09, 2.0)) * exp(-pow(r / (0.38 * ro + 1e-3), 2.0));
      c += uDiskRenk * dugum * uElmas * exp(-d / (uLc * 4.5)) * 2.6;
    }
    float kenarZ = uPlanar > 0.5 ? smoothstep(uW + 0.08 * s + 0.03 * uRef, uW - 0.03 * uRef, abs(p.z)) : 1.0;
    float yan = uPlanar > 0.5 ? (p.x < 0.0 ? uSolSag.x : uSolSag.y) : 1.0;
    c *= mix(1.0, 0.55, uKurum * smoothstep(0.55, 1.1, eta));
    return c * sonum * yog * kenarZ * yan * uYogun;
  }

  void main(){
    vec3 o = uKamera, d = normalize(vPos - uKamera);
    float a = dot(d.xz, d.xz), b = 2.0 * dot(o.xz, d.xz), c = dot(o.xz, o.xz) - uR * uR;
    float disk = b * b - 4.0 * a * c; if (disk < 0.0 || a < 1e-8) discard;
    float sq = sqrt(disk), t0 = (-b - sq) / (2.0 * a), t1 = (-b + sq) / (2.0 * a);
    float ty0 = (0.0 - o.y) / d.y, ty1 = (-uL - o.y) / d.y; float tyMin = min(ty0, ty1), tyMax = max(ty0, ty1);
    t0 = max(max(t0, tyMin), 0.0); t1 = min(t1, tyMax); if (t1 <= t0) discard;
    float dt = (t1 - t0) / uAdim, j = h13(vec3(gl_FragCoord.xy, uZaman * 60.0));
    vec3 top = vec3(0.0);
    for (int i = 0; i < 64; i++){
      if (float(i) >= uAdim) break;
      top += isima(o + d * (t0 + (float(i) + j) * dt)) * dt;
    }
    gl_FragColor = vec4(top * uParlak / uRef, 1.0);
  }`;

/**
 * Halka plüm. L: vekil boyu (m), R: vekil yarıçapı (m), ref: ölçek uzunluğu (çıkış yarıçapı), planar/W: doğrusal.
 * guncelle({ ic: [16], dis: [16], span, A0, elmas, Lc, yayil, taban, icKat, zaman, gaz, solSag }).
 * vekil: [[s, r]] (s aşağı, 0 → L): akış bir CİDARIN İÇİNDEYSE (E-D, çan iç akışı) vekil yüzey cidarın hemen içinden geçen
 *   kapalı dönel yüzeydir ve ÖN yüzü çizilir. Arka yüzlü silindir burada çalışmaz: arka yüzü lülenin arka iç duvarının
 *   gerisinde kalır, derinlik sınamasında elenir ve iç akış hiç görünmez. Işın aralığı yine R yarıçaplı silindirden hesaplanır.
 */
export function halkaPlumKur(THREE, { L = 4, R = 1.5, ref = 0.5, planar = false, W = 0.5, yakit = 'hidrolox', parlak = 0.2, adim = 48, vekil = null } = {}) {
  const Y = PLUM_YAKIT[yakit] ?? PLUM_YAKIT.hidrolox;
  const Rv = planar ? Math.hypot(R, W * 1.4) : R;
  let geo, yuz = THREE.BackSide;
  if (vekil && !planar) {
    /* alttan üste sıralı profil → LatheGeometry sarımı dışa bakar (ön yüz dışarıda); iki uç eksende kapalı */
    const p = [new THREE.Vector2(0, -L)];
    for (const [s, r] of vekil.slice().sort((a, b) => b[0] - a[0])) p.push(new THREE.Vector2(Math.max(1e-4, Math.min(r, Rv)), -Math.min(s, L)));
    p.push(new THREE.Vector2(0, 0));
    geo = new THREE.LatheGeometry(p, 96); yuz = THREE.FrontSide;
  } else { geo = new THREE.CylinderGeometry(Rv, Rv, L, 40, 1, false); geo.translate(0, -L / 2, 0); }
  const u = {
    uKamera: { value: new THREE.Vector3() }, uR: { value: Rv }, uL: { value: L }, uSpan: { value: L * 0.5 },
    uIc: { value: new Float32Array(N) }, uDis: { value: new Float32Array(N).fill(ref) }, uA0: { value: ref * ref }, uRef: { value: ref },
    uPlanar: { value: planar ? 1 : 0 }, uW: { value: W }, uParlak: { value: parlak }, uZaman: { value: 0 }, uElmas: { value: 0 }, uLc: { value: ref * 3 },
    uYayil: { value: 0.03 }, uTaban: { value: 0.25 }, uIcKat: { value: 0.5 }, uAdim: { value: adim }, uKurum: { value: Y.kurum }, uYogun: { value: Y.yogunluk },
    uSolSag: { value: new THREE.Vector2(1, 1) },
    uCekMerkez: { value: 0.3 }, uKesme: { value: 0 }, uCep: { value: 0 }, uCepR: { value: ref * 0.3 }, uCepS: { value: ref * 0.3 }, uYelpaze: { value: 0 }, uKesit: { value: 0 },
    uCekirdek: { value: new THREE.Vector3(...Y.cekirdek) }, uKenar: { value: new THREE.Vector3(...Y.kenar) }, uDiskRenk: { value: new THREE.Vector3(...Y.disk) },
  };
  const malz = new THREE.ShaderMaterial({ uniforms: u, vertexShader: V, fragmentShader: F, side: yuz, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false });
  const mesh = new THREE.Mesh(geo, malz); mesh.frustumCulled = false; mesh.renderOrder = 10;
  mesh.userData.source = 'akış ışıması (emisif, gösterim rengi; plum-ileri.mjs)';
  const tmp = new THREE.Vector3();
  mesh.onBeforeRender = (_r, _s, kamera) => { u.uKamera.value.copy(mesh.worldToLocal(tmp.copy(kamera.position))); };
  return {
    mesh, uniforms: u,
    guncelle({ ic, dis, span, A0, elmas = 0, Lc = null, yayil = 0.03, taban = 0.25, icKat = 0.5, zaman = 0, gaz = 1, solSag = [1, 1], cekMerkez = 0.3, kesme = 0, cep = 0, cepR = null, cepS = null, yelpaze = 0, kesit = false }) {
      for (let i = 0; i < N; i++) { u.uIc.value[i] = ic[i] ?? 0; u.uDis.value[i] = dis[i] ?? dis.at(-1); }
      u.uSpan.value = Math.max(1e-3, span); u.uA0.value = A0; u.uElmas.value = elmas; u.uLc.value = Lc ?? ref * 3;
      u.uYayil.value = yayil; u.uTaban.value = taban; u.uIcKat.value = icKat; u.uZaman.value = zaman; u.uParlak.value = parlak * gaz;
      u.uSolSag.value.set(solSag[0], solSag[1]);
      u.uCekMerkez.value = cekMerkez; u.uKesme.value = kesme; u.uCep.value = cep; u.uYelpaze.value = yelpaze; u.uKesit.value = kesit ? 1 : 0;
      if (cepR != null) u.uCepR.value = cepR; if (cepS != null) u.uCepS.value = cepS;
    },
  };
}

/** [x, r] kontur dizisini s ∈ [0, span] aralığında N örneğe indirir (r(x) doğrusal ara değer). f: r'ye uygulanacak işlev. */
export function ornekle(pts, span, f = r => r, x0 = 0) {
  const o = [];
  for (let i = 0; i < N; i++) {
    const x = x0 + span * i / (N - 1); let r = pts[0][1];
    if (x >= pts.at(-1)[0]) r = pts.at(-1)[1];
    else for (let k = 1; k < pts.length; k++) if (pts[k][0] >= x) { const [xa, ra] = pts[k - 1], [xb, rb] = pts[k]; r = ra + (rb - ra) * (x - xa) / ((xb - xa) || 1); break; }
    o.push(f(r, x));
  }
  return o;
}
export const ORNEK = N;

/* ── RDE patlama cephesi: halka kanalın orta yarıçapında silindir yüzü, (θ, z) düzleminde akış yapısı ──
 * Bilinen RDE akış resmi (açılmış kanal): enjektör yüzünde taze karışım tabakası; cephe geçtikten sonra tabaka sıfırdan
 * büyür ve bir sonraki cepheye kadar h0'a ulaşır; cephe yüksekliği h0; cephenin tepesinden ürünlerin içine eğik şok
 * uzanır; eski ve yeni ürünleri kayma çizgisi ayırır; ürünler genişleyerek soğur ve kanaldan eksenel çıkar.
 * Oranlar (h0/Lc, eğik şok eğimi) GÖSTERİMDİR; sayısal benzetim çıktısı değildir. */
export function rdeMalz(THREE, { Lc, h0 = 0.28, parlak = 1 } = {}) {
  const u = { uFaz: { value: 0 }, uN: { value: 2 }, uLc: { value: Lc }, uH0: { value: h0 }, uParlak: { value: parlak }, uZaman: { value: 0 }, uKabuk: { value: 1 } };
  const m = new THREE.ShaderMaterial({
    uniforms: u, side: THREE.DoubleSide, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
    /* vMu: yüzey normali ile bakış doğrultusu arasındaki |cos|. Teğet bakışta ince kabuklar sınırsız toplanır (kenar
     * parlaması); gerçek kanalda teğet ışın iç/dış cidara çarpar, bu yüzden teğete yakın katkı söndürülür. */
    vertexShader: `varying vec3 vP; varying float vMu; void main(){ vP = position; vec4 wp = modelMatrix * vec4(position, 1.0);
      vec3 n = normalize(mat3(modelMatrix) * vec3(position.x, 0.0, position.z)); vMu = abs(dot(n, normalize(cameraPosition - wp.xyz)));
      gl_Position = projectionMatrix * viewMatrix * wp; }`,
    fragmentShader: /* glsl */`
      precision highp float; varying vec3 vP; varying float vMu; uniform float uFaz, uN, uLc, uH0, uParlak, uZaman, uKabuk;
      float h12(vec2 p){ p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
      float gur(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(h12(i), h12(i + vec2(1, 0)), f.x), mix(h12(i + vec2(0, 1)), h12(i + vec2(1, 1)), f.x), f.y); }
      float fbm(vec2 p){ float a = 0.5, t = 0.0; for (int i = 0; i < 4; i++){ t += a * gur(p); p = p * 2.03 + 7.1; a *= 0.5; } return t; }
      /* ürün sıcaklık rampası: sarı-turuncu → turuncu → koyu kırmızı (gösterim) */
      vec3 urunRenk(float T){ return mix(mix(vec3(0.35, 0.03, 0.01), vec3(1.0, 0.32, 0.05), smoothstep(0.0, 0.5, T)), vec3(1.0, 0.78, 0.38), smoothstep(0.55, 1.0, T)); }
      void main(){
        float th = atan(vP.x, vP.z);
        float z = clamp(0.5 - vP.y / uLc, 0.0, 1.0);          /* 0: enjektör yüzü, 1: kanal çıkışı */
        float per = 6.2831853 / uN;
        float f = mod(uFaz - th, per) / per;                    /* 0: cephe; artan f: cephenin arkası */
        float sP = th * 6.0;                                     /* gürültü için çevresel koordinat */
        /* taze karışım tabakası: cephenin arkasında sıfırdan büyür (üçgen), sınırı hafif dalgalı */
        float hT = uH0 * f * (0.92 + 0.16 * gur(vec2(sP * 2.0, uZaman * 0.7)));
        float taze = smoothstep(hT + 0.015, hT - 0.015, z);
        float tazeKenar = exp(-pow((z - hT) / 0.012, 2.0)) * step(0.02, f);
        /* patlama cephesi: f = 0 (ve 1) çizgisi, yalnız taze tabaka yüksekliğinde; çok ince ve HDR */
        float df = min(f, 1.0 - f) * per * 0.07 / uLc;          /* cepheye çevresel uzaklık ~ m / Lc */
        float cepheY = smoothstep(uH0 + 0.03, uH0 - 0.02, z);
        float cephe = exp(-pow(df / 0.012, 2.0)) * cepheY;
        float hale = exp(-df / 0.06) * cepheY * step(f, 0.5);
        /* eğik şok: cephe tepesinden ürünlerin içine (geriye ve aşağı) uzanan ince parlak çizgi */
        float zs = uH0 + f * 2.2, sok = exp(-pow((z - zs) / 0.008, 2.0)) * step(uH0, z) * exp(-f * 1.6);
        /* kayma çizgisi: taze yanmış ürün ile eski ürün arası, daha yatık; kesme gürültüsüyle titrek */
        float zk = uH0 + f * 0.9 + 0.012 * (gur(vec2(sP * 3.0, z * 30.0 - uZaman * 2.0)) - 0.5);
        float kayma = exp(-pow((z - zk) / 0.007, 2.0)) * step(uH0, z) * exp(-f * 1.8);
        /* ürünler: cephede sıcak, eksenel akışla taşınan gürültü (aşağı akar), çıkışa ve cepheden uzaklaştıkça soğur */
        float n = fbm(vec2(sP * 1.6 + f * 3.0, z * 9.0 - uZaman * 1.8));
        float T = exp(-f * 2.6) * (1.0 - 0.7 * z) * (0.6 + 0.8 * n);
        vec3 c = vec3(0.0);
        c += vec3(0.02, 0.05, 0.16) * taze * (0.4 + 0.6 * gur(vec2(sP * 4.0, z * 20.0)));   /* taze karışım: koyu, soğuk */
        c += vec3(0.25, 0.45, 1.0) * tazeKenar * 0.45;                                     /* temas yüzeyi */
        c += urunRenk(T) * (1.0 - taze) * (0.05 + 1.1 * T * T);                             /* ürünler */
        c += vec3(0.75, 0.88, 1.0) * cephe * 14.0 + vec3(0.6, 0.75, 1.0) * hale * 0.9;     /* cephe (HDR, bloom) */
        c += vec3(1.0, 0.92, 0.8) * sok * 3.2 + vec3(1.0, 0.6, 0.3) * kayma * 1.1;
        float kenar = smoothstep(0.0, 0.03, z) * smoothstep(1.0, 0.9, z);
        gl_FragColor = vec4(c * uParlak * uKabuk * kenar * smoothstep(0.08, 0.55, vMu), 1.0);
      }`,
  });
  return { malz: m, u };
}
