/* ortam.mjs — GERÇEK ROKETLER 3B: gökyüzü kubbesi, rampa, zemin, deniz + dron gemisi, duman/buhar bulutları (2026-12-04).
 *
 * gokKubbe   kameraya iliştirilmiş küre; gölgelendirici bakış ışınını SANAL Dünya'yla (R = 6 371 km, kamera irtifası h) keser:
 *            alçakta alacakaranlık degradesi + ufuk ışıltısı, yüksekte kara gökyüzü + ince mavi atmosfer kuşağı + güneşli yüzey.
 *            Ufuk alçalması (dip) kesişimden kendiliğinden çıkar: h = 67 km'de ≈ 8,3°.
 * rampa      beton fırlatma tablası + alev çukuru + kafes göbek kulesi (genel, logosuz). ölçek araca göre.
 * deniz      koyu okyanus düzlemi (Fresnel + dalga gürültüsü) ve dron gemisi güvertesi (genel daire işareti, yazısız).
 * duman      faturalanmış (instanced) yüzen bulutçuklar: konum/boy/opaklık GPU'da (tohum, zaman)'ın SAF fonksiyonu.
 * Işıklar userData.source taşır. Renkler görseldir (gösterim). */
import { cubukKafes, tohumlu, boyaDokusu } from './parca.mjs';
import { gemiKur } from './gemi.mjs';

export function gokKubbe(THREE) {
  const u = { uH: { value: 0 }, uGunes: { value: new THREE.Vector3(0.45, 0.35, 0.82).normalize() }, uGece: { value: 1 }, uZaman: { value: 0 }, uGun: { value: 1 } };
  const malz = new THREE.ShaderMaterial({
    uniforms: u, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    vertexShader: 'varying vec3 vD; void main(){ vD = normalize((modelMatrix * vec4(position, 1.0)).xyz - cameraPosition); gl_Position = projectionMatrix * viewMatrix * vec4((modelMatrix * vec4(position,1.0)).xyz, 1.0); gl_Position.z = gl_Position.w * 0.99999; }',
    fragmentShader: /* glsl */`
      varying vec3 vD; uniform float uH, uGece, uZaman, uGun; uniform vec3 uGunes;
      float h13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
      float gur(vec3 p){ vec3 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
        return mix(mix(mix(h13(i), h13(i+vec3(1,0,0)), f.x), mix(h13(i+vec3(0,1,0)), h13(i+vec3(1,1,0)), f.x), f.y),
                   mix(mix(h13(i+vec3(0,0,1)), h13(i+vec3(1,0,1)), f.x), mix(h13(i+vec3(0,1,1)), h13(i+vec3(1,1,1)), f.x), f.y), f.z); }
      float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++){ s += a * gur(p); p = p * 2.07 + 3.1; a *= 0.5; } return s; }
      void main(){
        vec3 d = normalize(vD); const float R = 6371000.0;
        vec3 o = vec3(0.0, R + max(uH, 2.0), 0.0);
        float b = dot(o, d), c = dot(o, o) - R * R, disk = b * b - c;
        float hN = clamp(uH / 100000.0, 0.0, 1.0);                       // 0 yer, 1 ≈ 100 km
        float dip = acos(clamp(R / (R + max(uH, 2.0)), 0.0, 1.0));
        float yuk = asin(clamp(d.y, -1.0, 1.0)) + dip;                    // ufuktan açı (rad)
        float gs = max(dot(d, uGunes), 0.0);
        vec3 col;
        if (disk > 0.0 && -b - sqrt(disk) > 0.0) {
          /* yüzey */
          vec3 p = o + d * (-b - sqrt(disk)); vec3 n = normalize(p);
          float bulut = smoothstep(0.52, 0.78, fbm(n * 420.0 + vec3(0.0, 0.0, uZaman * 0.0)));
          float kara = smoothstep(0.55, 0.62, fbm(n * 90.0 + 11.0));
          vec3 yuzey = mix(mix(vec3(0.02, 0.07, 0.16), vec3(0.09, 0.12, 0.07), kara), vec3(0.85, 0.88, 0.92), bulut);
          float isik = clamp(dot(n, uGunes) * 0.8 + 0.25, 0.0, 1.0);
          float pus = exp(-max(0.0, -yuk) * mix(40.0, 9.0, hN));          // ufka yakın atmosfer pusu
          vec3 gun = yuzey * isik * mix(0.0, 1.0, hN) ;
          vec3 geceZemin = vec3(0.012, 0.014, 0.02) * (1.0 + 0.4 * fbm(n * 3000.0));
          col = mix(geceZemin, gun, smoothstep(0.02, 0.25, hN));
          col = mix(col, mix(vec3(0.05, 0.07, 0.12), vec3(0.45, 0.62, 0.95), hN), pus * mix(0.6, 0.85, hN));
          /* gündüz, yere yakın: uzak kara pusa karışır (zemin diskinin ötesi koyu bant olmasın) */
          col = mix(col, mix(vec3(0.16, 0.19, 0.16), vec3(0.50, 0.60, 0.74), pus), uGun * (1.0 - smoothstep(0.0, 0.3, hN)));
        } else {
          /* gökyüzü: alçakta alacakaranlık, yüksekte siyah + ince atmosfer kuşağı */
          float a = max(yuk, 0.0);
          vec3 alacaUst = vec3(0.012, 0.022, 0.06), alacaUfuk = vec3(0.32, 0.17, 0.12);
          vec3 alaca = mix(alacaUfuk, alacaUst, smoothstep(0.0, 0.5, a)) + vec3(0.25, 0.12, 0.06) * pow(gs, 6.0) * exp(-a * 6.0);
          float kusak = exp(-a * mix(10.0, 90.0, hN));
          vec3 uzay = vec3(0.0) + vec3(0.18, 0.4, 1.0) * kusak * 0.9 + vec3(0.6, 0.75, 1.0) * kusak * kusak * 0.6;
          /* gündüz (sabah) gökyüzü: ufukta soluk, tepede derin mavi, güneş çevresinde saçılma halesi */
          /* irtifa koyulaşması: 0 → 20 km tepe rengi laciverde iner; ufuk pusu (beyazımsı bant) ve güneş yanında sıcak saçılma */
          float koy = smoothstep(0.0, 0.2, hN);
          vec3 tepe = mix(vec3(0.028, 0.1, 0.36), vec3(0.01, 0.04, 0.16), koy), ufuk = mix(vec3(0.42, 0.53, 0.7), vec3(0.24, 0.38, 0.72), koy);
          vec3 orta = mix(mix(vec3(0.12, 0.25, 0.56), tepe, smoothstep(0.25, 1.1, a)), tepe, koy);
          vec3 gunduz = mix(ufuk, orta, 1.0 - exp(-a * 11.0)) + vec3(0.7, 0.74, 0.8) * exp(-a * 55.0) * 0.22 * (1.0 - koy)
                      + vec3(1.0, 0.7, 0.42) * pow(gs, 5.0) * exp(-a * 5.0) * 0.55 + vec3(0.9, 0.8, 0.6) * pow(gs, 24.0) * 0.5 + vec3(3.0) * pow(gs, 3000.0);
          col = mix(mix(alaca, gunduz, uGun), uzay, smoothstep(0.05, 0.45, hN));
          col += vec3(1.0, 0.95, 0.85) * pow(gs, 900.0) * 3.0 * smoothstep(0.1, 0.6, hN);   // güneş diski (yüksekte)
        }
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  malz.toneMapped = false;
  const m = new THREE.Mesh(new THREE.SphereGeometry(1500, 48, 24), malz);
  m.frustumCulled = false; m.renderOrder = -100;
  m.onBeforeRender = (_r, _s, kamera) => { m.position.copy(kamera.position); m.updateMatrixWorld(); };
  m.userData.source = 'gökyüzü kubbesi: sanal Dünya küresiyle ışın kesişimi (sabah ya da alacakaranlık / yüksek irtifa)';
  return { mesh: m, u };
}

/** Geniş zemin: koyu, hafif dokulu, ufka doğru sönen disk (gölge alır). */
export function zeminKur(THREE, { r = 900 } = {}) {
  const c = document.createElement('canvas'); c.width = c.height = 512;
  const g = c.getContext('2d'); g.fillStyle = '#34372f'; g.fillRect(0, 0, 512, 512);
  const R = tohumlu(31);
  for (let i = 0; i < 3000; i++) { const k = 40 + R() * 36; g.fillStyle = `rgba(${k},${k + 4},${k - 4},0.35)`; g.fillRect(R() * 512, R() * 512, 2 + R() * 6, 2 + R() * 6); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(60, 60); t.colorSpace = THREE.SRGBColorSpace;
  const a = document.createElement('canvas'); a.width = a.height = 256; const ga = a.getContext('2d'), d = ga.createRadialGradient(128, 128, 0, 128, 128, 128);
  d.addColorStop(0, '#fff'); d.addColorStop(0.7, '#ddd'); d.addColorStop(1, '#000'); ga.fillStyle = d; ga.fillRect(0, 0, 256, 256);
  const m = new THREE.Mesh(new THREE.CircleGeometry(r, 96), new THREE.MeshStandardMaterial({ map: t, roughness: 0.95, metalness: 0, alphaMap: new THREE.CanvasTexture(a), transparent: true, depthWrite: true }));
  m.material.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 vZx;').replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvZx = (modelMatrix * vec4(transformed, 1.0)).xz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
      varying vec2 vZx;
      float zh(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float zg(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(zh(i), zh(i + vec2(1, 0)), f.x), mix(zh(i + vec2(0, 1)), zh(i + vec2(1, 1)), f.x), f.y); }`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        { float b = zg(vZx * 0.012) * 0.55 + zg(vZx * 0.05) * 0.3 + zg(vZx * 0.21) * 0.15;
          diffuseColor.rgb *= mix(vec3(0.62, 0.66, 0.6), vec3(1.25, 1.18, 1.05), smoothstep(0.25, 0.75, b)); }`);
  };
  m.rotation.x = -Math.PI / 2; m.position.y = -0.02; m.receiveShadow = true;
  return m;
}

/**
 * Rampa: beton tabla (kare, kenar s), ortasında alev deliği (motor kümesi çapı d), altında alev çukuru; yanda kafes kule.
 * kuleBoy: kule yüksekliği, kuleX: kule eksen uzaklığı, kollar: [y…] salınan kol yükseklikleri. Döner { grup, kollar: [Group] }.
 */
export function rampaKur(THREE, M, { s = 40, d = 12, yuk = 6, kuleBoy = 120, kuleX = 30, kuleEn = 12, kollar = [], tohum = 3, direk = null, kuleVar = true, cukurAgzi = false } = {}) {
  const grup = new THREE.Group(); grup.name = 'rampa';
  const boya = boyaDokusu(THREE, { en: 512, boy: 512, taban: cukurAgzi ? '#80868a' : '#6d6c68', kir: 0.9, pur: 0.85, tohum, cizgiler: { yatay: [0.25, 0.5, 0.75], dikey: 4, renk: 'rgba(0,0,0,0.25)' } });
  const beton = new THREE.MeshStandardMaterial({ map: boya.map, roughnessMap: boya.rough, roughness: 1, metalness: 0 });
  /* tabla: delikli kare (Shape + delik, ekstrüzyon) */
  const sh = new THREE.Shape(); sh.moveTo(-s / 2, -s / 2); sh.lineTo(s / 2, -s / 2); sh.lineTo(s / 2, s / 2); sh.lineTo(-s / 2, s / 2); sh.closePath();
  const del = new THREE.Path(); del.absarc(0, 0, d / 2, 0, Math.PI * 2, true); sh.holes.push(del);
  if (cukurAgzi) { const ct = cukurluTabla(THREE, beton, { s, d, yuk }); ct.rotation.y = -Math.PI / 2; grup.add(ct); }   // kanal +Z yönüne (kahraman kamerasına dönük) açılır
  else {
    const tabla = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: yuk, bevelEnabled: false, curveSegments: 48 }), beton);
    tabla.rotation.x = -Math.PI / 2; tabla.position.y = -yuk; tabla.castShadow = true; tabla.receiveShadow = true; grup.add(tabla);
  }
  /* tabla üstü çelik ızgara kenarı ve alev deliği halkası */
  const celik = M.paslanmaz.clone(); celik.roughness = 0.55; celik.color.set(0x8a8c8e);
  const halka = new THREE.Mesh(new THREE.TorusGeometry(d / 2, 0.25, 8, 64), celik); halka.rotation.x = Math.PI / 2; halka.position.y = 0.05; halka.visible = !cukurAgzi; grup.add(halka);
  /* tutma direkleri (hold-down): araç tabanı direk.y yükseklikte, motor çıkışları tabla üstünde görünür (gösterim) */
  if (direk) {
    const kolM = celik.clone(); kolM.color.set(0x9a9c9e); kolM.roughness = 0.45;
    const kolKoyu = new THREE.MeshStandardMaterial({ color: 0x2a2b2d, roughness: 0.6, metalness: 0.5 });
    for (let i = 0; i < 4; i++) {
      const a = direk.aci0 + i * Math.PI / 2, kol = new THREE.Group(); kol.name = 'tutma kolu'; kol.rotation.y = -a; grup.add(kol);
      const e = direk.en, h = direk.y, rD = direk.r + e * 1.7;   // kaide aracın dışında; kol içe eğilip etek halkasını kıskaçlar
      const kaide = new THREE.Mesh(new THREE.BoxGeometry(e * 2.2, h * 0.55, e * 1.8), kolM); kaide.position.set(rD, h * 0.275, 0); kol.add(kaide);
      const omuz = new THREE.Mesh(new THREE.CylinderGeometry(e * 0.32, e * 0.32, e * 1.9, 16), kolKoyu); omuz.rotation.x = Math.PI / 2; omuz.position.set(rD - e * 0.4, h * 0.6, 0); kol.add(omuz);
      const L = Math.hypot(rD - e * 0.4 - direk.r, h * 0.45), kolG = new THREE.Mesh(new THREE.BoxGeometry(L, e * 0.55, e * 1.2), kolM);
      kolG.position.set((rD - e * 0.4 + direk.r) / 2, h * 0.83, 0); kolG.rotation.z = -Math.atan2(h * 0.45, rD - e * 0.4 - direk.r); kol.add(kolG);
      const bas = new THREE.Mesh(new THREE.BoxGeometry(e * 0.9, e * 0.7, e * 1.4), kolKoyu); bas.position.set(direk.r, h + e * 0.1, 0); kol.add(bas);
      const piston = new THREE.Mesh(new THREE.CylinderGeometry(e * 0.14, e * 0.14, h * 0.7, 10), kolM); piston.position.set(rD + e * 0.6, h * 0.75, 0); piston.rotation.z = 0.5; kol.add(piston);
      kol.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    }
  }
  /* alev çukuru (yönlendirici kama) */
  const cukur = new THREE.Mesh(new THREE.BoxGeometry(d * 1.1, 0.5, s * 2.2), new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 1 }));
  cukur.position.y = -yuk - 0.3; cukur.visible = !cukurAgzi; grup.add(cukur);
  const kama = new THREE.Mesh(new THREE.CylinderGeometry(0.01, d * 0.5, d * 0.45, 4, 1), new THREE.MeshStandardMaterial({ color: 0x3a3632, roughness: 0.9 }));
  kama.rotation.y = Math.PI / 4; kama.scale.set(1, 1, 0.35); kama.position.y = -yuk + d * 0.2; kama.visible = !cukurAgzi; grup.add(kama);
  /* kafes kule: 4 dikme + yatay ve çapraz çubuklar her 'kat'ta */
  const kat = 6, n = Math.ceil(kuleBoy / kat), ciftler = [], e = kuleEn / 2;
  const kose = [[-e, -e], [e, -e], [e, e], [-e, e]];
  for (let i = 0; i < n; i++) {
    const y0 = i * kat, y1 = Math.min(kuleBoy, y0 + kat);
    for (let k = 0; k < 4; k++) {
      const a = kose[k], b = kose[(k + 1) % 4];
      ciftler.push([[a[0], y0, a[1]], [a[0], y1, a[1]]], [[a[0], y1, a[1]], [b[0], y1, b[1]]], [[a[0], y0, a[1]], [b[0], y1, b[1]]]);
    }
  }
  const kuleM = new THREE.MeshStandardMaterial({ color: 0x6a2a1a, roughness: 0.78, metalness: 0.25 });
  const kule = cubukKafes(THREE, ciftler, 0.22, kuleM, 6); kule.position.set(kuleX, 0, 0); kule.visible = kuleVar; grup.add(kule);
  const tepe = new THREE.Mesh(new THREE.ConeGeometry(0.4, 14, 8), celik); tepe.position.set(kuleX, kuleBoy + 7, 0); tepe.visible = kuleVar; grup.add(tepe);   // yıldırım direği
  /* salınan kollar: kuleden araca uzanan kafes kirişler (pivot kulede) */
  const kolG = [];
  for (const y of kollar) {
    const pivot = new THREE.Group(); pivot.position.set(kuleX - e, y, 0);
    const L = kuleX - e - (d * 0.35), kc = [];
    for (let j = 0; j < 6; j++) { const x0 = -j * L / 6, x1 = -(j + 1) * L / 6; kc.push([[x0, 0, -1], [x1, 0, -1]], [[x0, 0, 1], [x1, 0, 1]], [[x0, 0, -1], [x1, 0, 1]], [[x0, 1.6, 0], [x1, 1.6, 0]], [[x0, 0, -1], [x0, 1.6, 0]], [[x0, 0, 1], [x0, 1.6, 0]]); }
    pivot.add(cubukKafes(THREE, kc, 0.12, kuleM, 6)); grup.add(pivot); kolG.push(pivot);
  }
  /* gündüz sahnesi: rampa projektörleri yok (düz dolgu ışığı aracı plastikleştiriyordu) */
  return { grup, kollar: kolG, kule };
}

/** Okyanus + dron gemisi (gemi.mjs). Döner { grup, guverteY, u, gemi }. */
export function denizKur(THREE, M, { gemiEn = 52, gemiBoy = 91 } = {}) {
  const grup = new THREE.Group(); grup.name = 'deniz';
  const u = { uZaman: { value: 0 } };
  const su = new THREE.MeshPhysicalMaterial({ color: 0x1a4560, roughness: 0.26, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.12 });
  su.onBeforeCompile = (sh) => {
    sh.uniforms.uZaman = u.uZaman;
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vDz;').replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvDz = (modelMatrix * vec4(transformed,1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vDz; uniform float uZaman;')
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        vec2 q = vDz.xz * 0.12; float t = uZaman;
        vec2 e = vec2(cos(q.x * 1.7 + t) + cos(q.y * 2.3 - t * 1.3) * 0.6 + cos((q.x + q.y) * 4.1 + t * 2.0) * 0.3,
                      sin(q.y * 1.9 + t * 0.8) + sin(q.x * 2.9 - t * 1.1) * 0.6 + sin((q.x - q.y) * 3.7 - t * 1.7) * 0.3) * 0.05;
        vec2 q2 = vDz.xz * 0.9; vec2 e2 = vec2(cos(q2.x * 1.3 + t * 3.1 + sin(q2.y)), sin(q2.y * 1.6 - t * 2.7 + cos(q2.x))) * 0.035;
        normal = normalize(normal + vec3(e.x + e2.x, 0.0, e.y + e2.y) * 1.8);`)
      .replace('#include <fog_fragment>', `#include <fog_fragment>
        float dd = length(vDz.xz - cameraPosition.xz);
        gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.62, 0.69, 0.78), smoothstep(120.0, 1350.0, dd) * 0.9);   // ufuk pusu`);
  };
  const deniz = new THREE.Mesh(new THREE.CircleGeometry(1400, 64), su); deniz.rotation.x = -Math.PI / 2; deniz.position.y = -2.5; deniz.receiveShadow = true; grup.add(deniz);
  /* gemi: gemi.mjs (güverte, patlama duvarları, azimut itici blokları, konteyner yığını, octagrabber) */
  const gemi = gemiKur(THREE, M, { gemiEn, gemiBoy }); grup.add(gemi.grup);
  return { grup, guverteY: 0, u, gemi };
}

/**
 * Duman / buhar bulutçukları: n adet faturalanmış dörtgen, kameraya döner. Her bulutçuğun (tohum) doğum zamanı, yönü, hızı
 * GPU'da sabittir; konum = kaynak + yön · s(yaş) (sürüklenmeyle yavaşlayan), boy √yaş ile büyür. uZaman kaynağın ateşlemesinden
 * bu yana geçen süre (s). Saf: aynı uZaman aynı kare.
 * secenek: yayilma (m/s başlangıç hızı), yatay (0..1: yere yayılan bulut / 0 dikey sütun), omur (s), boy0, boy1, renk.
 */
export function dumanKur(THREE, { n = 220, yayilma = 40, yatay = 1, omur = 14, boy0 = 6, boy1 = 40, renk = [0.62, 0.6, 0.58], tohum = 5, dogum = 6, yukselme = 0.15, dongu = false } = {}) {
  /* Işık alan duman/buhar: her sprite bir küre gibi gölgelenir (sahte normal), güneşten Lambert + kendi gölgesi + alttan alev ışığı.
   * dongu: parçacık ömrünü bitirince yeniden doğar (sürekli buhar tahliyesi). uKaynakN > 0 ise parçacıklar uKaynaklar[]
   * arasından dağıtılır (çok noktalı tahliye). uRuzgar: yaşla artan sürüklenme. */
  const geo = new THREE.InstancedBufferGeometry(); const q = new THREE.PlaneGeometry(1, 1);
  geo.index = q.index; geo.setAttribute('position', q.attributes.position); geo.setAttribute('uv', q.attributes.uv);
  const R = tohumlu(tohum), a = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) a.set([R(), R(), R(), R()], i * 4);
  geo.setAttribute('aT', new THREE.InstancedBufferAttribute(a, 4)); geo.instanceCount = n;
  const u = {
    uZaman: { value: -1 }, uKaynak: { value: new THREE.Vector3() }, uYayilma: { value: yayilma }, uYatay: { value: yatay }, uOmur: { value: omur },
    uBoy0: { value: boy0 }, uBoy1: { value: boy1 }, uRenk: { value: new THREE.Vector3(...renk) }, uIsik: { value: new THREE.Vector3(0, 0, 0) },
    uIsikKonum: { value: new THREE.Vector3() }, uOpak: { value: 0.85 }, uDogum: { value: dogum }, uYuk: { value: yukselme }, uGunes: { value: new THREE.Vector3(0.5, 0.6, 0.6).normalize() }, uOrtam: { value: 0.18 }, uKanal: { value: 0 },
    uDongu: { value: dongu ? 1 : 0 }, uKaynakN: { value: 0 }, uKaynaklar: { value: Array.from({ length: 8 }, () => new THREE.Vector3()) }, uRuzgar: { value: new THREE.Vector3() },
    uGunesRenk: { value: new THREE.Vector3(1.0, 0.86, 0.7) }, uAtes: { value: 0 }, uKeskin: { value: 0 }, uUzama: { value: 0 }, uKanalAci: { value: 0 }, uGok: { value: new THREE.Vector3(0.42, 0.52, 0.66) },
  };
  const malz = new THREE.ShaderMaterial({
    uniforms: u, transparent: true, depthWrite: false,
    vertexShader: /* glsl */`
      attribute vec4 aT; uniform float uZaman, uYayilma, uYatay, uOmur, uBoy0, uBoy1, uDogum, uYuk, uKanal, uDongu, uKaynakN, uUzama, uKanalAci; uniform vec3 uKaynak, uRuzgar; uniform vec3 uKaynaklar[8];
      varying vec2 vUv; varying float vYas, vSoluk, vYakin; varying vec3 vP; varying float vTohum; varying vec3 vSag, vYuk, vIleri;
      void main(){
        float dog = aT.x * uDogum, yas = uZaman - dog;
        if (uDongu > 0.5) yas = mod(uZaman + aT.x * uOmur, uOmur);
        vYas = yas / uOmur; vUv = uv; vTohum = aT.w;
        if (yas < 0.0 || yas > uOmur) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
        vec3 kay = uKaynak;
        if (uKaynakN > 0.5) { int k = int(min(floor(aT.w * uKaynakN), uKaynakN - 1.0)); for (int i = 0; i < 8; i++) if (i == k) kay = uKaynaklar[i]; }
        float f = aT.y * 6.2831853, sp = uYayilma * (0.45 + 0.75 * aT.z);
        if (uKanal > 0.5) f = 1.5707963 + step(0.5, aT.y) * 3.1415927 + (fract(aT.y * 2.0) - 0.5) * 0.9;   // alev çukuru iki ağızlı: buhar ±z yönünde çıkar
        if (uKanal > 1.5) f = uKanalAci + (aT.y - 0.5) * 0.8;   // tek ağızlı kanal (Soyuz), yön uKanalAci
        float s = sp * 1.1 * (1.0 - exp(-yas / 1.1));                       // sürüklenmeyle yavaşlayan yol
        vec3 yon = normalize(vec3(cos(f) * uYatay, (1.0 - uYatay) + 0.06 * aT.w, sin(f) * uYatay));
        vec3 p = kay + yon * s + vec3(0.0, uYuk * yas * yas * (0.4 + aT.w) + aT.z * 2.0 * uYatay, 0.0) + uRuzgar * yas * (0.6 + 0.8 * aT.z);
        float boy = mix(uBoy0, uBoy1, sqrt(clamp(yas / uOmur, 0.0, 1.0))) * (0.6 + 0.8 * aT.w);
        vec3 sag = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]), yuk = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]);
        vSag = sag; vYuk = yuk; vIleri = vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
        float don = aT.z * 6.28 + yas * 0.1 * (aT.w - 0.5); vec2 k = (uv - 0.5);
        if (uUzama > 0.0) { vec3 v = yon * sp * exp(-yas / 1.1) + vec3(0.0, 2.0 * uYuk * yas * (0.4 + aT.w), 0.0) + uRuzgar * (0.6 + 0.8 * aT.z) + vec3(0.0, 1e-3, 0.0);
          don = atan(dot(v, yuk), dot(v, sag)); k.x *= 1.0 + uUzama; k.y /= 1.0 + 0.45 * uUzama; }
        vec2 c = vec2(cos(don), sin(don)); k = vec2(k.x * c.x - k.y * c.y, k.x * c.y + k.y * c.x);
        vec3 w = p + (sag * k.x + yuk * k.y) * boy; vP = p;
        vSoluk = smoothstep(0.0, 0.08, yas / uOmur) * (1.0 - smoothstep(0.55, 1.0, yas / uOmur));
        vYakin = -(viewMatrix * vec4(p, 1.0)).z / max(boy, 0.1);   // derinlik / sprite boyu: kameraya çok yakın sprite ekranı örtmesin
        gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.0);
      }`,
    fragmentShader: /* glsl */`
      varying vec2 vUv; varying float vYas, vSoluk, vYakin; varying vec3 vP; varying float vTohum; varying vec3 vSag, vYuk, vIleri;
      uniform vec3 uRenk, uIsik, uIsikKonum, uGunes, uGunesRenk, uGok; uniform float uOpak, uOrtam, uAtes, uKeskin;
      float h(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
      float g2(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
      void main(){
        vec2 c = vUv - 0.5; float r = length(c) * 2.0;
        float n = g2(vUv * 4.0 + vTohum * 17.0) * 0.5 + g2(vUv * 9.0 - vTohum * 5.0) * 0.3 + g2(vUv * 19.0 + vTohum) * 0.2;
        float n3 = g2(vUv * 31.0 + vTohum * 7.0);
        float kenar = mix(smoothstep(1.0, 0.2 + 0.45 * n, r), smoothstep(0.9, 0.74, r + (n * 0.8 + n3 * 0.2 - 0.5) * 0.6), uKeskin);   // keskin: kıvrımlı, gürültülü sınır
        float a = kenar * vSoluk * uOpak * smoothstep(0.6, 1.8, vYakin);
        if (a < 0.004) discard;
        /* sahte küre normali (görüş uzayından dünyaya): kenarlar dışa, merkez kameraya bakar; gürültü kabarcık verir */
        vec2 cc = c * 2.0 + (vec2(n, g2(vUv * 6.0 + 3.0)) - 0.5) * 0.7;
        float zz = sqrt(max(0.0, 1.0 - min(1.0, dot(cc, cc))));
        vec3 N = normalize(vSag * cc.x + vYuk * cc.y + vIleri * zz);
        float lam = clamp(dot(N, uGunes) * mix(0.65, 0.95, uKeskin) + mix(0.35, 0.05, uKeskin), 0.0, 1.0);
        float ic = mix(1.0, mix(0.55, 0.16, uKeskin), smoothstep(0.0, 1.0, 1.0 - r) * (0.5 + 0.5 * n));           // kalın yerde öz gölge
        float alt = clamp(0.5 - dot(N, vec3(0.0, 1.0, 0.0)) * 0.5, 0.0, 1.0);                     // alttan bakan yüz alevi görür
        float d = length(vP - uIsikKonum); float sicak = 1.0 / (1.0 + d * d * 0.0022);
        vec3 col = uRenk * (uGok * uOrtam * (0.7 + 0.3 * N.y) * mix(1.0, 0.55, uKeskin) * mix(1.0, ic, 0.5 * uKeskin) + uGunesRenk * lam * ic * 0.95) + uIsik * sicak * (0.35 + 1.1 * alt) * ic;
        /* uAtes > 0: yakıtça zengin ateş topu: türbülanslı sıcak öz (turuncu-sarı dil) + koyu is kenarı */
        if (uAtes > 0.0) {
          float n2 = g2(vUv * 13.0 + vTohum * 31.0 + vYas * 3.0);
          float fa = smoothstep(0.38, 0.82, (n * 0.6 + n2 * 0.4) * (1.0 - r * 0.75)) * (1.0 - smoothstep(0.25, 0.85, vYas));
          vec3 ates = mix(vec3(0.85, 0.3, 0.05), vec3(1.0, 0.82, 0.5), fa * fa) * (0.5 + 2.6 * pow(fa, 5.0));   // gövde orta ton; yalnız en sıcak öz 1'in üstü: bloom orada
          col = mix(col * 0.42, ates, fa * uAtes);
          a = mix(a, min(1.0, a * 1.5), fa * uAtes);
        }
        gl_FragColor = vec4(min(col, vec3(uAtes > 0.0 ? 3.0 : 1.0)), a);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const m = new THREE.Mesh(geo, malz); m.frustumCulled = false; m.renderOrder = 5;
  return { mesh: m, u };
}

/**
 * Kıvılcım ve sıcak parçacık: ateşleme anında lüle çevresinden fırlayan akkor çizgiler (faturalanmış dörtgen, eklemeli).
 * Her parçacık (tohum, zaman)'ın saf fonksiyonudur: doğum, hız, yerçekimiyle yay; ekranda hız yönünde uzayan çizgi.
 * Renk 1'in üstündedir (bloom). Sayılar gösterimdir.
 */
export function kivilcimKur(THREE, { n = 260, tohum = 41 } = {}) {
  const geo = new THREE.InstancedBufferGeometry(); const q = new THREE.PlaneGeometry(1, 1);
  geo.index = q.index; geo.setAttribute('position', q.attributes.position); geo.setAttribute('uv', q.attributes.uv);
  const R = tohumlu(tohum), a = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) a.set([R(), R(), R(), R()], i * 4);
  geo.setAttribute('aT', new THREE.InstancedBufferAttribute(a, 4)); geo.instanceCount = n;
  const u = { uZaman: { value: -1 }, uKaynak: { value: new THREE.Vector3() }, uYaricap: { value: 5 }, uHiz: { value: 26 }, uOmur: { value: 1.6 }, uDogum: { value: 5 }, uParlak: { value: 1 }, uKalin: { value: 0.09 } };
  const malz = new THREE.ShaderMaterial({
    uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: /* glsl */`
      attribute vec4 aT; uniform float uZaman, uYaricap, uHiz, uOmur, uDogum, uKalin; uniform vec3 uKaynak; varying float vS; varying vec2 vUv;
      void main(){
        float yas = mod(uZaman - aT.x * uDogum, uOmur * (0.6 + 0.4 * aT.w));
        if (uZaman < aT.x * uDogum || uZaman <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
        float f = aT.y * 6.2831853;
        vec3 yon = normalize(vec3(cos(f), 0.15 + 0.9 * aT.z, sin(f)));
        vec3 v = yon * uHiz * (0.4 + 0.8 * aT.w);
        vec3 p0 = uKaynak + vec3(cos(f), 0.0, sin(f)) * uYaricap * (0.3 + 0.7 * aT.z);
        vec3 p = p0 + v * yas + vec3(0.0, -4.9 * yas * yas, 0.0);
        vec3 vel = v + vec3(0.0, -9.8 * yas, 0.0);
        vec3 sag = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]), yuk = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]);
        vec2 e = vec2(dot(vel, sag), dot(vel, yuk)); float L = length(e) * 0.045 + 0.2; e = normalize(e + 1e-4);
        vec2 k = uv - 0.5; vec2 w2 = e * k.x * L + vec2(-e.y, e.x) * k.y * uKalin;
        vec3 w = p + sag * w2.x + yuk * w2.y;
        vS = 1.0 - yas / (uOmur * (0.6 + 0.4 * aT.w)); vUv = uv;
        gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.0);
      }`,
    fragmentShader: /* glsl */`
      varying float vS; varying vec2 vUv; uniform float uParlak;
      void main(){
        float y = 1.0 - abs(vUv.y - 0.5) * 2.0, x = smoothstep(0.0, 0.35, vUv.x) * (1.0 - smoothstep(0.75, 1.0, vUv.x));
        float a = y * y * x * vS * uParlak; if (a < 0.003) discard;
        vec3 c = mix(vec3(4.5, 1.4, 0.3), vec3(6.0, 4.2, 2.2), vS * vS);
        gl_FragColor = vec4(c * a, a);
      }`,
  });
  const m = new THREE.Mesh(geo, malz); m.frustumCulled = false; m.renderOrder = 7;
  return { mesh: m, u };
}

/**
 * Soyuz rampası (gösterim): devasa alev çukurunun üstüne çıkıntı yapan beton platform. Araç, platformdaki kare çukur ağzının
 * üstünde asılı durur; alev ağızdan aşağı inen eğik saptırıcıya çarpar ve açık kanaldan çıkar (yerel +X; rampada +Z'ye döndürülür).
 * Kaynak: RussianSpaceWeb (RSW_R7) rampanın büyük bir alev çukurunun kenarında olduğunu anlatır; ölçüler gösterimdir.
 */
function cukurluTabla(THREE, _beton, { s, d, yuk }) {
  const g = new THREE.Group(); g.name = 'beton platform + alev çukuru';
  const bd = betonDokusu(THREE, 61), beton = new THREE.MeshStandardMaterial({ map: bd.map, roughnessMap: bd.rough, roughness: 1, metalness: 0 });
  const kurum = new THREE.MeshStandardMaterial({ color: 0x1b1a19, roughness: 0.95 });
  /* pahlı kutu: ExtrudeGeometry eğimi kenarlara 45° pah verir; UV metre cinsinden (doku 6 m'de bir tekrarlanır) */
  const kutu = (w, h, dz, x, y, z, m = beton, pah = 0.35) => {
    const p = Math.min(pah, w / 4, h / 4, dz / 4), sh = new THREE.Shape();
    sh.moveTo(-w / 2 + p, -dz / 2 + p); sh.lineTo(w / 2 - p, -dz / 2 + p); sh.lineTo(w / 2 - p, dz / 2 - p); sh.lineTo(-w / 2 + p, dz / 2 - p); sh.closePath();
    const geo = new THREE.ExtrudeGeometry(sh, { depth: h - 2 * p, bevelEnabled: p > 0.01, bevelThickness: p, bevelSize: p, bevelSegments: 1, curveSegments: 1 });
    geo.rotateX(-Math.PI / 2); geo.translate(0, p - h / 2, 0);
    const b = new THREE.Mesh(geo, m); b.position.set(x, y, z); b.castShadow = true; b.receiveShadow = true; g.add(b); return b; };
  const a = d / 2, yanZ = (s / 2 - a);
  /* iki yan blok (kanal boyunca), arka blok, kanal üstünde ince köprü-plaka (kol menteşesi taşır) */
  kutu(s, yuk, yanZ, 0, -yuk / 2, a + yanZ / 2); kutu(s, yuk, yanZ, 0, -yuk / 2, -a - yanZ / 2);
  kutu(s / 2 - a, yuk, d, -(a + (s / 2 - a) / 2), -yuk / 2, 0);
  kutu(3.2, 1.4, d, a + 1.6, -0.7, 0);
  /* çukur: ağızdan aşağı inen iç duvarlar (kurumlu), eğik saptırıcı, kanal tabanı ve çıkışta yanık alan */
  const derin = yuk - 0.3;   // çukur tabanı zemin düzleminin hemen üstünde (zemin düzlemi delinmez)
  kutu(0.4, derin, d, -a + 0.2, -derin / 2, 0, kurum);
  for (const z of [-1, 1]) kutu(s / 2 + a, derin, 0.4, (s / 2 - a) / 2, -derin / 2, z * (a - 0.2), kurum);
  const sap = new THREE.Mesh(new THREE.BoxGeometry(d * 1.3, 0.8, d - 0.8), kurum);
  sap.position.set(-a * 0.15, -derin * 0.62, 0); sap.rotation.z = -0.55; sap.receiveShadow = true; g.add(sap);
  kutu(s / 2 + a, 0.4, d - 0.8, (s / 2 - a) / 2, -derin, 0, kurum);
  /* platform kenarında korkuluk dikmeleri ve ağız çevresinde çelik kenar (ince) */
  const celik = new THREE.MeshStandardMaterial({ color: 0x8a8d90, roughness: 0.5, metalness: 0.7 });
  for (const [x, z, w, dz] of [[0, a + 0.15, d, 0.3], [0, -a - 0.15, d, 0.3], [-a - 0.15, 0, 0.3, d]]) kutu(w, 0.35, dz, x, 0.17, z, celik, 0);
  /* kurum lekeleri: ağız kenarından dışa sönen is şeritleri (iki yan, arka) ve kanal çıkışı boyunca yanık */
  const km = new THREE.MeshStandardMaterial({ map: kurumSeridi(THREE, 71), transparent: true, depthWrite: false, roughness: 1, polygonOffset: true, polygonOffsetFactor: -2 });
  const serit = (L, W, x, z, don) => { const p = new THREE.Mesh(new THREE.PlaneGeometry(L, W), km); p.rotation.set(-Math.PI / 2, 0, don); p.position.set(x, 0.03, z); p.receiveShadow = true; g.add(p); };
  serit(d + 2, 6, 0, a + 0.3 + 3, 0); serit(d + 2, 6, 0, -a - 0.3 - 3, Math.PI); serit(d, 6, -a - 0.3 - 3, 0, -Math.PI / 2);
  return g;
}

/** Beton dokusu (gösterim): soğuk gri taban, kum taneciği, döküm lekeleri, kalıp derzleri ve ince çatlaklar. Tekrarlı; 1 birim = 6 m. */
function betonDokusu(THREE, tohum) {
  const N = 512, c = document.createElement('canvas'), r = document.createElement('canvas'); c.width = c.height = r.width = r.height = N;
  const g = c.getContext('2d'), q = r.getContext('2d'), R = tohumlu(tohum);
  g.fillStyle = '#8b9297'; g.fillRect(0, 0, N, N); q.fillStyle = '#d8d8d8'; q.fillRect(0, 0, N, N);
  for (let i = 0; i < 70; i++) { const x = R() * N, y = R() * N, s = 20 + R() * 90, k = R() < 0.5 ? '40,44,48' : '190,196,200'; const l = g.createRadialGradient(x, y, 0, x, y, s); l.addColorStop(0, `rgba(${k},${0.06 + R() * 0.1})`); l.addColorStop(1, `rgba(${k},0)`); g.fillStyle = l; g.fillRect(x - s, y - s, 2 * s, 2 * s); }
  for (let i = 0; i < 14000; i++) { const k = 90 + R() * 90 | 0; g.fillStyle = `rgba(${k},${k + 4},${k + 8},0.28)`; const x = R() * N, y = R() * N, s = 0.6 + R() * 1.8; g.fillRect(x, y, s, s); q.fillStyle = `rgba(${k + 60},${k + 60},${k + 60},0.3)`; q.fillRect(x, y, s, s); }
  g.fillStyle = 'rgba(30,34,38,0.35)'; for (const v of [0, N / 2]) { g.fillRect(v, 0, 2, N); g.fillRect(0, v, N, 2); }
  g.strokeStyle = 'rgba(35,38,42,0.35)'; g.lineWidth = 1;
  for (let i = 0; i < 9; i++) { let x = R() * N, y = R() * N; g.beginPath(); g.moveTo(x, y); for (let j = 0; j < 8; j++) { x += (R() - 0.5) * 40; y += (R() - 0.5) * 40; g.lineTo(x, y); } g.stroke(); }
  const T = (cv, srgb) => { const t = new THREE.CanvasTexture(cv); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(1 / 6, 1 / 6); t.anisotropy = 8; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
  return { map: T(c, true), rough: T(r, false) };
}

/** Kurum şeridi: v = 0 kenarında koyu is, dışa doğru düzensiz lekelerle sönen alfa (çukur ağzı çevresi). */
function kurumSeridi(THREE, tohum) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 128; const g = c.getContext('2d'), R = tohumlu(tohum);
  const d = g.createLinearGradient(0, 128, 0, 0); d.addColorStop(0, 'rgba(18,16,14,0.85)'); d.addColorStop(0.45, 'rgba(18,16,14,0.35)'); d.addColorStop(1, 'rgba(18,16,14,0)');
  g.fillStyle = d; g.fillRect(0, 0, 512, 128);
  for (let i = 0; i < 90; i++) { const x = R() * 512, y = 128 - R() * R() * 120, s = 6 + R() * 30; const l = g.createRadialGradient(x, y, 0, x, y, s); l.addColorStop(0, `rgba(14,12,10,${0.15 + R() * 0.4})`); l.addColorStop(1, 'rgba(14,12,10,0)'); g.fillStyle = l; g.fillRect(x - s, y - s, 2 * s, 2 * s); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
