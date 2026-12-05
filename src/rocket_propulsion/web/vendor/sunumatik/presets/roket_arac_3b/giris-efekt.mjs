/* giris-efekt.mjs — Falcon 9 1. kademe atmosfere dönüşü: giriş yakışında süpersonik geri itki (SRP) plüm balonu ve yakış
 * dışındaki serbest düşüşte taban ısınması.
 *
 * FİZİK (ölçek bağıntıları; katsayılar GÖSTERİM):
 *  - Geri itkide üç Merlin'in jeti karşıdan gelen süpersonik akışa doğru ateşlenir. Jet, serbest akışı itip önünde bir balon
 *    (temas yüzeyi) açar; akış balonun çevresinden dönüp gövde boyunca geri akar, böylece sıcak egzoz kademenin alt bölümünü sarar.
 *  - Balonun boyu itki katsayısıyla büyür: C_T = T / (q∞ · A_ref), q∞ = ½ ρ v². Burada r_b = k · D · √C_T (k = 0,33 varsayım).
 *    60 km'de (ρ ≈ 3·10⁻⁴ kg/m³, v ≈ 2 km/s) C_T ≈ 390 → r_b ≈ 24 m; 38 km'de (ρ ≈ 6·10⁻³, v ≈ 1,35 km/s) C_T ≈ 43 → r_b ≈ 8 m.
 *    Yani yakış ilerledikçe hava yoğunlaşır, araç yavaşlar ve kademeyi saran plüm küçülür (gözlenen eğilim; sayılar gösterim).
 *  - Yakış dışında taban kalkanına konvektif ısı akısı q̇ ∝ √ρ · v³ (Sutton–Graves biçimi); kızıllık bu oranla ölçeklenir.
 *  - ρ(h) = 1,225 · e^(−h/7200) kg/m³ (zaman.mjs disBasinc ile aynı üstel atmosfer). Hız profili v(g) GÖSTERİMDİR (tipik dron
 *    gemisi dönüşü; kaynaklı değil). İtki: 3 × 845 kN (Merlin 1D deniz seviyesi, arac-veri kaynaklı değer).
 */
const RHO0 = 1.225, H = 7200, T_MOTOR = 845e3;
/** GÖSTERİM hız profili (görev saati g [s] → m/s): giriş yakışı 365–390 s, aerodinamik iniş, iniş yakışı 472 s'den. */
const HIZ = [[150, 1900], [356, 2000], [365, 2050], [390, 1350], [430, 650], [462, 300], [495, 0]];
export const yogunluk = (h) => RHO0 * Math.exp(-Math.max(0, h) / H);
export function inisHizi(g) {
  if (g <= HIZ[0][0]) return HIZ[0][1];
  for (let i = 1; i < HIZ.length; i++) if (g <= HIZ[i][0]) { const [a, b] = HIZ[i - 1], [c, d] = HIZ[i]; return b + (d - b) * (g - a) / (c - a); }
  return 0;
}
/** Plüm balonu yarıçapı (m): r_b = k·D·√C_T, [3, 30] m aralığına kırpılır. gaz: 0..1 (üç motorun itki oranı). */
export function balonYaricapi({ h, v, gaz, D, k = 0.33 }) {
  const A = Math.PI * D * D / 4, q = 0.5 * yogunluk(h) * v * v, T = 3 * T_MOTOR * gaz;
  if (T <= 0 || q <= 0) return { rb: 0, CT: 0, q };
  const CT = T / (q * A);
  return { rb: Math.min(30, Math.max(3, k * D * Math.sqrt(CT))), CT, q };
}
/** Taban ısı akısı oranı (0..1): √ρ·v³, 60 km / 2 km/s değerine göre normlanır. */
export function isiOrani(h, v) {
  const ref = Math.sqrt(yogunluk(60e3)) * 2000 ** 3;
  return Math.min(1, Math.sqrt(yogunluk(h)) * v ** 3 / ref);
}

const VS = /* glsl */`
  varying vec3 vN; varying vec3 vV; varying vec3 vP;
  void main() {
    vec4 w = modelMatrix * vec4(position, 1.0);
    vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - w.xyz); vP = position;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;
const FS = /* glsl */`
  uniform float uGuc, uZaman; uniform vec3 uCekirdek, uKenar;
  varying vec3 vN; varying vec3 vV; varying vec3 vP;
  float h3(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
  float gurultu(vec3 p) {
    vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(h3(i), h3(i + vec3(1,0,0)), f.x), mix(h3(i + vec3(0,1,0)), h3(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(h3(i + vec3(0,0,1)), h3(i + vec3(1,0,1)), f.x), mix(h3(i + vec3(0,1,1)), h3(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
  float fbm(vec3 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { s += a * gurultu(p); p = p * 2.03 + 1.7; a *= 0.5; } return s; }
  void main() {
    /* dolu, saydam ışıyan gaz hacmi: parlaklık görüş yolu boyunca toplanır; küresel hacimde yol ≈ kiriş ∝ cos (kenarda sıfır),
       bu yüzden kenar yumuşak söner (kabuk değil hacim). Sıcaklık jet çıkışına uzaklıkla düşer (genleşen gaz soğur). */
    float c = abs(dot(normalize(vN), normalize(vV)));
    float yol = pow(c, 0.85);
    float r = length(vP - vec3(0.0, 0.15, 0.0));
    float sicak = exp(-r * 1.9);
    vec3 q = vP * 2.4 + vec3(0.0, -uZaman * 1.1, 0.0);              // akış gövde boyunca yukarı (kademe aşağı düşer)
    float n = fbm(q); n = smoothstep(0.18, 0.85, n);
    float yuk = smoothstep(1.55, 0.15, vP.y);                         // gövde boyunca geriye akan kılıf incelir
    float a = uGuc * yol * (0.06 + 0.94 * sicak) * (0.35 + 0.65 * n) * yuk;
    vec3 renk = mix(uKenar, uCekirdek, sicak) * (0.55 + 0.9 * n);
    gl_FragColor = vec4(renk * a * 1.7, a * 0.3);
  }`;

/**
 * Kur: R kademe yarıçapı (m), tabanY taban kalkanı yüksekliği (kademe yerel). Döner { grup, guncelle(d, { zaman, irtifa, ortam }) }.
 * guncelle: d = falconDurum çıktısı (g, gaz.giris). Grup kademe yerel ekseninde: +y burun yönü.
 */
export function girisEfektKur(THREE, { R, tabanY }) {
  const grup = new THREE.Group(); grup.name = 'giriş efektleri';
  /* balon profili (birim r_b): akış yukarıdan değil, aşağıdan gelir (kademe motor önde düşer). y < 0: jetin karşı akışı ittiği
     burun; y > 0: gövde boyunca geri akan kılıf, kademe çapına doğru daralır. */
  const egri = new THREE.CatmullRomCurve3([[0.0, -1.0], [0.36, -0.93], [0.64, -0.76], [0.86, -0.5], [0.97, -0.18], [0.96, 0.14], [0.84, 0.48], [0.66, 0.82], [0.5, 1.17], [0.4, 1.55]]
    .map(([r, y]) => new THREE.Vector3(r, y, 0)), false, 'centripetal');
  const P = egri.getPoints(48).map(p => new THREE.Vector2(Math.max(0, p.x), p.y)); P[0].x = 0;
  const geo = new THREE.LatheGeometry(P, 96);
  /* renk: jet çıkışına yakın kerosen alevi sarı-turuncu (≈ 1 900 K kara cisim tonu), dışta soğuyan, isli koyu turuncu-kahve */
  const u = { uGuc: { value: 0 }, uZaman: { value: 0 }, uCekirdek: { value: new THREE.Color(1.0, 0.66, 0.3) }, uKenar: { value: new THREE.Color(0.62, 0.26, 0.09) } };
  const malz = new THREE.ShaderMaterial({ uniforms: u, vertexShader: VS, fragmentShader: FS, side: THREE.FrontSide, transparent: true, depthWrite: false, toneMapped: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  const balon = new THREE.Mesh(geo, malz); balon.name = 'SRP plüm balonu'; balon.frustumCulled = false; balon.renderOrder = 3;
  balon.userData.akis = true; balon.userData.source = 'süpersonik geri itki: plüm balonu, r_b = 0,33·D·√C_T (gösterim katsayısı)';
  grup.add(balon);
  /* taban kalkanı kızıllığı: motor çevresindeki ısı kalkanı halkası, √ρ·v³ ile */
  const kizil = new THREE.Mesh(new THREE.RingGeometry(0.55, R * 0.98, 64), new THREE.MeshBasicMaterial({ color: 0xff6a2a, transparent: true, opacity: 0, depthWrite: false, toneMapped: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }));
  kizil.rotation.x = Math.PI / 2; kizil.position.y = tabanY - 0.02; kizil.name = 'taban ısınması'; kizil.userData.akis = true; grup.add(kizil);
  const isik = new THREE.PointLight(0xff9a50, 0, 0, 1.4); isik.name = 'SRP plüm ışıması'; grup.add(isik);
  const D = 2 * R;
  let son = { rb: 0, CT: 0, v: 0, isi: 0 };
  function guncelle(d, { zaman = 0, irtifa = 0, ortam = 'rampa' } = {}) {
    const etkin = ortam === 'ucus' && d.g > 300;
    const v = inisHizi(d.g), gz = etkin ? d.gaz.giris : 0, b = balonYaricapi({ h: irtifa, v, gaz: gz, D });
    const isi = etkin ? isiOrani(irtifa, v) * (1 - Math.min(1, gz * 3)) : 0;   // yakış sürerken taban plüm içinde: kızıllık söner
    balon.visible = b.rb > 0 && gz > 0.01;
    if (balon.visible) {
      balon.scale.setScalar(b.rb); balon.position.y = tabanY - 0.15 * b.rb;
      u.uGuc.value = Math.min(1, gz) * (0.55 + 0.45 * Math.min(1, b.rb / 20)); u.uZaman.value = zaman;
      isik.position.set(0, tabanY - 0.6 * b.rb, 0); isik.intensity = 900 * gz * Math.min(1, b.rb / 10);
    } else isik.intensity = 0;
    kizil.visible = isi > 0.02; kizil.material.opacity = 0.85 * isi;
    son = { rb: b.rb, CT: b.CT, v, isi };
  }
  return { grup, guncelle, get son() { return son; } };
}
