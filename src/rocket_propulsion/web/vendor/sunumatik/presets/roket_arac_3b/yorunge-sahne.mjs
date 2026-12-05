/* yorunge-sahne.mjs — GERÇEK ROKETLER 3B: "Yörünge" bölümünün 3B sahnesi ve canlı grafikleri (2026-12-05).
 *
 * Eğri Dünya KESİTİ (düzlem dilimi, katmanlı: kara/okyanus kabuğu, manto, atmosfer kabukları) üzerinde üç aracın kalkış yörüngesi 3B tüp olarak çizilir.
 * İRTİFA ABARTILIR: çizim yarıçapı R + KK·h (KK = 5); yatay (menzil) 1:1'dir. Eksenler: x = Dünya'ya göre menzil (km), y = yüzeyin üstü (abartılı).
 * Yol, Dünya'ya göre (rampa sabit): açı = θ − ω·cosφ·t. Veri: yorunge.mjs (2B nokta kütle yerçekimi dönüşü; kaynaklı karşılaştırmalar orada).
 * Bu dosya yalnız çizim ve grafik: fizik yorunge.mjs'tedir. Sahne tembel kurulur (bölüme girilince). */
import { yukselis, donus, karsilastir, RE, KAYNAK_ARALIK, ornekAl, ARAC_YOR } from './yorunge.mjs';

export const KK = 5;                       // irtifa abartı çarpanı (etiketlenir)
export const T_MAX = 800;                  // ortak zaman ekseni (s)
export const RENK = Object.freeze({ saturn: '#ff9a55', falcon: '#5cc8ff', soyuz: '#a5e870' });
export const KM = 1e3, RD = RE / KM;
const Z_OFS = { saturn: -42, falcon: 0, soyuz: 42 };
export const OLAY_ETIKET = Object.freeze({
  saturn: [['maxq', 'Max-Q'], ['ceco', 'Merkez F-1 kesmesi'], ['oeco', 'MECO · S-IC ayrılır'], ['secoS2', 'S-II kesmesi'], ['seco', 'SECO · park yörüngesi']],
  falcon: [['maxq', 'Max-Q'], ['meco', 'MECO · ayrılma'], ['seco', 'SECO-1'], ['boostBas', 'Boostback'], ['girisBas', 'Giriş yakışı'], ['inis', 'İniş yakışı ve iniş']],
  soyuz: [['maxq', 'Max-Q'], ['itici', 'Yan itici ayrılması'], ['ayrilma', 'Çekirdek ayrılması'], ['seco', 'SECO · 3. kademe']],
});

/** Örnek → sahne noktası (km birimi): Dünya merkezi (0, −R, 0); açı Dünya'ya göre. */
export const nokta = (o, wl, z) => { const fi = o.th - wl * o.t, r = RD + KK * o.h / KM; return [r * Math.sin(fi), r * Math.cos(fi) - RD, z]; };

export function yorungeKur(THREE) {
  const grup = new THREE.Group(); grup.name = 'yörünge sahnesi';
  const Y = { saturn: yukselis('saturn'), falcon: yukselis('falcon', { donus: 'ASDS' }), soyuz: yukselis('soyuz') };
  const D = donus('ASDS');
  /* ── Dünya kesiti: katmanlı annülüs dilimleri (z boyunca ekstrüzyon) ── */
  const KALIN = 150, a0 = -0.05, a1 = 0.5, dilim = (r0, r1, malz, aa0 = a0, aa1 = a1) => {
    const sh = new THREE.Shape(); sh.absarc(0, 0, r1, Math.PI / 2 - aa1, Math.PI / 2 - aa0, false); sh.absarc(0, 0, r0, Math.PI / 2 - aa0, Math.PI / 2 - aa1, true); sh.closePath();
    const g = new THREE.ExtrudeGeometry(sh, { depth: KALIN, bevelEnabled: false, curveSegments: 160 }); g.translate(0, 0, -KALIN / 2);
    const m = new THREE.Mesh(g, malz); m.position.y = -RD; m.receiveShadow = true; grup.add(m); return m;
  };
  const S = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.85, metalness: 0, ...o });
  const kara = S(0x5d6a3c), okyanus = new THREE.MeshPhysicalMaterial({ color: 0x1d5278, roughness: 0.22, metalness: 0, clearcoat: 0.6 });
  /* KATMANLAR (derinlik 1:1; yuvarlak PREM sınıfı değerler, genel jeofizik bilgisi): kıyıda kalkış tarafı kıta kabuğu ~35 km
     (üstte ince toprak), ötesi okyanus: ~4 km su + ~7 km okyanus kabuğu (bazalt); üst manto → 410 km, geçiş bölgesi 410–660 km,
     alt manto 660–2 890 km, sıvı dış çekirdek 2 890 km'den (dilim 3 000 km'de biter). Önceki sürümde kabuk 70 km, manto sınırları
     700 / 2 200 km idi. Kesit yüzünde okunur; üstten bakışta yüzey kara/okyanus. */
  const aK = 0.004, ustManto = S(0x7a4a2e, { roughness: 0.9 });
  dilim(RD - 1.5, RD, kara, a0, aK); dilim(RD - 35, RD - 1.5, S(0x8c8072, { roughness: 0.95 }), a0, aK);
  dilim(RD - 4, RD, okyanus, aK, a1); dilim(RD - 11, RD - 4, S(0x3d3b3a, { roughness: 0.9 }), aK, a1);
  dilim(RD - 410, RD - 35, ustManto, a0, aK); dilim(RD - 410, RD - 11, ustManto, aK, a1);
  dilim(RD - 660, RD - 410, S(0x8a4226, { roughness: 0.85 })); dilim(RD - 2890, RD - 660, S(0x9a3b21, { roughness: 0.8 }));
  dilim(RD - 3000, RD - 2890, S(0xd08a2c, { roughness: 0.5, emissive: 0x3a1a04 }));
  /* ATMOSFER: tek kabuk (0–120 km, irtifa ×KK), yoğunluk oranı ρ/ρ0 = exp(−h/H), H = 7,2 km (yorunge.mjs sürükleme modeliyle
     aynı). Renk Rayleigh saçılımından: yoğun alt katmanda çoklu saçılım açık mavi-beyaz, yukarıda koyu mavi → mor-siyah;
     örtme ρ^0,55 (GÖRÜNTÜ eşlemesi). ~95 km'de ince yeşil hava ışıması kuşağı (atomik oksijen 557,7 nm; uzaydan çekilen ufuk
     fotoğraflarında görülen katman, kalınlık ~10 km). Önceki üç düz saydam kabuk (15/50/100 km) yoğunluk dağılımını göstermiyordu. */
  const atmMalz = new THREE.ShaderMaterial({
    uniforms: { uRD: { value: RD }, uKK: { value: KK }, uH: { value: 7.2 } }, transparent: true, depthWrite: false,
    vertexShader: 'varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform float uRD, uKK, uH; varying vec2 vP;
      void main(){
        float h = max(0.0, (length(vP) - uRD) / uKK), rho = exp(-h / uH);
        vec3 c = mix(vec3(0.08, 0.09, 0.28), vec3(0.22, 0.45, 0.95), smoothstep(0.0, 0.12, rho));
        c = mix(c, vec3(0.72, 0.85, 1.0), smoothstep(0.3, 1.0, rho));
        float a = 0.5 * pow(rho, 0.55) + 0.04 * exp(-h / 30.0);
        float ag = 0.07 * exp(-pow((h - 95.0) / 3.5, 2.0));
        gl_FragColor = vec4((c * a + vec3(0.36, 0.95, 0.48) * ag) / max(a + ag, 1e-4), min(1.0, a + ag));
      }`,
  });
  const atmK = dilim(RD, RD + KK * 120, atmMalz); atmK.renderOrder = 2; atmK.receiveShadow = false; atmK.name = 'atmosfer (üstel yoğunluk)';
  /* irtifa yayları: 100 km (Kármán) kalın, 50 ve 200 km ince */
  const yayMalz = (op) => new THREE.LineBasicMaterial({ color: 0xbfd6f2, transparent: true, opacity: op });
  for (const [h, op] of [[50, 0.35], [100, 0.8], [150, 0.35], [200, 0.5]]) {
    const p = []; for (let i = 0; i <= 200; i++) { const f = a0 + (a1 - a0) * i / 200, r = RD + KK * h; p.push(new THREE.Vector3(r * Math.sin(f), r * Math.cos(f) - RD, KALIN / 2 + 0.5)); }
    grup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(p), yayMalz(op)));
  }
  /* rampa işareti */
  const pad = new THREE.Mesh(new THREE.CylinderGeometry(3, 3, 60, 8), S(0xdddddd, { roughness: 0.4 })); pad.position.set(0, 30, 0); grup.add(pad);
  /* ── yörünge tüpleri: ilerleme (uT) ShaderMaterial'de; t < uT parlak, sonrası soluk. Dakika işaretleri: her 60 s'de (T+60, 120 …)
     bant (seçili araçta koyu çentik, ötekilerde açık); bantlar arası yay uzunluğu o dakikadaki ortalama hızı gösterir (kesikli dönüş yolunda yok). ── */
  const tupMalz = (renk, kesikli = false) => new THREE.ShaderMaterial({
    uniforms: { uT: { value: 0 }, uRenk: { value: new THREE.Color(renk) }, uKesik: { value: kesikli ? 1 : 0 }, uDim: { value: 1 } }, transparent: true, depthWrite: false, toneMapped: false,
    vertexShader: 'attribute float aT; varying float vT; varying vec3 vN; void main(){ vT = aT; vN = normalize(normalMatrix * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform float uT; uniform vec3 uRenk; uniform float uKesik; uniform float uDim; varying float vT; varying vec3 vN; void main(){ float on = step(vT, uT); float k = uKesik > 0.5 ? step(0.45, fract(vT * 0.5)) : 1.0; float r = 0.55 + 0.45 * abs(vN.z); float dm = mod(vT, 60.0); dm = min(dm, 60.0 - dm); float tik = uKesik > 0.5 ? 0.0 : (1.0 - smoothstep(1.6, 3.2, dm)) * step(30.0, vT); vec3 c = mix(uRenk, uDim > 0.5 ? vec3(0.04) : vec3(1.0), 0.75 * tik); float bas = on * exp(-max(0.0, uT - vT) / 16.0) * uDim; gl_FragColor = vec4(c * r * mix(0.55, 1.6, on) * mix(0.45, 1.0, uDim) + mix(uRenk, vec3(1.0), 0.6) * 1.4 * bas, (on > 0.5 ? 0.95 : 0.38) * k * mix(0.35, 1.0, uDim)); }',
  });
  const malzler = {}, tupYap = (ornekler, wl, z, renk, yaricap, kesikli = false, t0 = 0) => {
    const ad = [], pts = [], zT = []; for (let t = ornekler[0].t; t <= ornekler[ornekler.length - 1].t + 1e-6; t += 4) { const o = ornekAl(ornekler, t); pts.push(new THREE.Vector3(...nokta(o, wl, z))); zT.push(t); }
    const egri = new THREE.CatmullRomCurve3(pts, false, 'centripetal'), seg = pts.length * 2, geo = new THREE.TubeGeometry(egri, seg, yaricap, 6, false);
    /* tüp parametresi yay uzunluğuna göre: yay → zaman tablosu */
    const L = [0]; for (let i = 1; i < pts.length; i++) L.push(L[i - 1] + pts[i].distanceTo(pts[i - 1]));
    const tm = new Float32Array(geo.attributes.position.count), halka = 7;
    for (let i = 0; i < tm.length; i++) { const u = Math.floor(i / halka) / seg * L[L.length - 1]; let k = 1; while (k < L.length - 1 && L[k] < u) k++; const f = (u - L[k - 1]) / Math.max(1e-9, L[k] - L[k - 1]); tm[i] = zT[k - 1] + (zT[k] - zT[k - 1]) * Math.min(1, Math.max(0, f)); }
    geo.setAttribute('aT', new THREE.BufferAttribute(tm, 1));
    const m = tupMalz(renk, kesikli), mesh = new THREE.Mesh(geo, m); mesh.frustumCulled = false; mesh.renderOrder = 5; grup.add(mesh); return { mesh, m, t0 };
  };
  const tup = {};
  for (const k of ['saturn', 'falcon', 'soyuz']) tup[k] = tupYap(Y[k].ornekler, Y[k].wl, Z_OFS[k], RENK[k], 5.5);
  const donT = tupYap(D.ornekler, D.wl, Z_OFS.falcon, '#e8f3ff', 3.4, true);
  /* hareketli işaretler: araç glifi (gövde + burun, +y ekseni burun) ve itki sürerken kıç tarafında alev. Glif hız yönüne döner
     (yükselişte burun önde; dönüşte birinci kademe motorlar önde yakar, alev hız yönüne). Alev boyu √(F/F_tepe) ile ölçeklenir
     (GÖRÜNTÜ eşlemesi: üst kademe itkisi birinci kademenin %3–15'i, doğrusal ölçekte görünmezdi); itki sıfırken alev yok (kesme, koast). */
  const alevMalz = (renk) => new THREE.ShaderMaterial({
    uniforms: { uRenk: { value: new THREE.Color(renk) }, uG: { value: 0 } }, transparent: true, depthWrite: false, toneMapped: false, blending: THREE.AdditiveBlending,
    vertexShader: 'varying float vY; varying vec3 vN; void main(){ vY = uv.y; vN = normalize(normalMatrix * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform vec3 uRenk; uniform float uG; varying float vY; varying vec3 vN; void main(){ float s = 1.0 - vY; float a = uG * pow(s, 1.6) * (0.35 + 0.65 * abs(vN.z)); vec3 c = mix(uRenk, vec3(1.0, 0.95, 0.85), s * s); gl_FragColor = vec4(c * a, a); }',
  });
  const glif = (renk, olcek, alevRenk) => {
    const g = new THREE.Group(); g.renderOrder = 8; grup.add(g);
    const m = new THREE.MeshBasicMaterial({ color: renk, toneMapped: false });
    const govde = new THREE.Mesh(new THREE.CylinderGeometry(5, 5, 30, 14), m); govde.position.y = 0;
    const burun = new THREE.Mesh(new THREE.ConeGeometry(5, 14, 14), m); burun.position.y = 22;
    const alev = new THREE.Mesh(new THREE.ConeGeometry(6.5, 1, 18, 1, true), alevMalz(alevRenk)); alev.rotation.x = Math.PI; alev.position.y = -15;   // uç aşağıda; uv.y = 1 tabanda (meme çıkışı)
    for (const p of [govde, burun, alev]) { p.renderOrder = 8; p.frustumCulled = false; g.add(p); }
    const hale = new THREE.Mesh(new THREE.SphereGeometry(10, 16, 10), new THREE.MeshBasicMaterial({ color: renk, transparent: true, opacity: 0.14, depthWrite: false, toneMapped: false })); hale.renderOrder = 7; g.add(hale);
    g.scale.setScalar(olcek); g.userData = { alev, govdeMalz: m }; return g;
  };
  const isaret = { saturn: glif(RENK.saturn, 1, '#ffb066'), falcon: glif(RENK.falcon, 1, '#ffb066'), soyuz: glif(RENK.soyuz, 1, '#ffb066'), booster: glif('#ffffff', 2.4, '#ffb066') };
  const fTepe = {}; for (const k of ['saturn', 'falcon', 'soyuz']) fTepe[k] = Math.max(...Y[k].ornekler.map(p => p.F || 0));
  const _y = new THREE.Vector3(0, 1, 0), _d = new THREE.Vector3(), _a = new THREE.Vector3(), _b = new THREE.Vector3();
  /** Glifi ornekler yolunda T anına koy, hız yönüne çevir (ters: burun hızın tersine), alevi itki oranına göre aç. */
  function glifKoy(g, ornekler, wl, z, T, itki, ters) {
    const n = ornekler.length, t0 = ornekler[0].t, t1 = ornekler[n - 1].t, t = Math.min(Math.max(T, t0), t1);
    const o = ornekAl(ornekler, t); g.position.set(...nokta(o, wl, z));
    const ta = Math.max(t0, t - 1.5), tb = Math.min(t1, t + 1.5);
    _a.set(...nokta(ornekAl(ornekler, ta), wl, z)); _b.set(...nokta(ornekAl(ornekler, tb), wl, z)); _d.subVectors(_b, _a);
    if (_d.lengthSq() > 1e-6) { _d.normalize(); if (ters) _d.negate(); g.quaternion.setFromUnitVectors(_y, _d); }
    const f = Math.max(0, Math.min(1, itki(o))), alev = g.userData.alev, tit = 0.9 + 0.1 * Math.sin(T * 9.1) * Math.sin(T * 5.3 + 1.2);
    alev.visible = f > 0.005 && t < t1; alev.scale.set(1, (22 + 44 * Math.sqrt(f)) * tit, 1); alev.position.y = -15 - alev.scale.y / 2; alev.material.uniforms.uG.value = 0.6 + 0.4 * Math.sqrt(f);
  }
  /* olay çapaları (etiket + küçük halka işaretleri) */
  const cap = {};
  for (const k of ['saturn', 'falcon', 'soyuz']) {
    cap[k] = {};
    for (const [id, ad] of OLAY_ETIKET[k]) {
      let o;
      if (id === 'maxq') o = ornekAl(Y[k].ornekler, Y[k].ozet.maxQ.t);
      else if (['boostBas', 'girisBas', 'inis'].includes(id)) { const e = D.olaylar[id]; if (!e) continue; o = ornekAl(D.ornekler, e.t); }
      else { const e = Y[k].olaylar[id]; if (!e) continue; o = ornekAl(Y[k].ornekler, e.t); }
      const wl = ['boostBas', 'girisBas', 'inis'].includes(id) ? D.wl : Y[k].wl, p = nokta(o, wl, Z_OFS[k]);
      const d = new THREE.Object3D(); d.position.set(...p); grup.add(d);
      const h = new THREE.Mesh(new THREE.TorusGeometry(13, 2.4, 8, 28), new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false, transparent: true, depthWrite: false })); h.position.set(...p); h.renderOrder = 7; h.frustumCulled = false; grup.add(h);
      cap[k][id] = { nesne: d, t: o.t, h: o.h, vef: o.vef, ad, halka: h, d };
    }
  }
  /* seçili araç dışındaki işaretleri gizlemek için halkaları araca göre tut */
  function ayarla(T, secili) {
    for (const k of ['saturn', 'falcon', 'soyuz']) {
      glifKoy(isaret[k], Y[k].ornekler, Y[k].wl, Z_OFS[k], T, (o) => (o.F || 0) / fTepe[k], false);
      isaret[k].scale.setScalar(k === secili ? 3.2 : 2.1); isaret[k].userData.govdeMalz.color.set(RENK[k]).multiplyScalar(k === secili ? 1 : 0.55);
      tup[k].m.uniforms.uT.value = T; tup[k].mesh.visible = true; tup[k].m.uniforms.uDim.value = k === secili ? 1 : 0;
      /* olay nabzı: olay anından sonraki 8 s'de halka büyüyüp söner, sonra küçük işaret olarak kalır */
      for (const e of Object.values(cap[k])) {
        e.halka.visible = k === secili; const dt = T - e.t, u = dt >= 0 && dt < 8 ? dt / 8 : -1;
        e.halka.scale.setScalar(u >= 0 ? 1 + 2.6 * Math.sqrt(u) : 1); e.halka.material.opacity = u >= 0 ? 1 - 0.75 * u : dt < 0 ? 0.45 : 0.85;
      }
    }
    glifKoy(isaret.booster, D.ornekler, D.wl, Z_OFS.falcon, T, (o) => o.gaz ?? 0, true); isaret.booster.visible = T >= D.ornekler[0].t;
    donT.m.uniforms.uT.value = T; donT.m.uniforms.uDim.value = 1; donT.mesh.visible = secili === 'falcon'; isaret.booster.visible = isaret.booster.visible && secili === 'falcon';
  }
  /** Etiket listesi (en çok 7): arac.mjs etiketKur biçimi. */
  function etiketler(secili) {
    const L = [];
    for (const [id] of OLAY_ETIKET[secili]) { const e = cap[secili][id]; if (!e) continue; L.push({ id: `y-${id}`, ad: e.ad, alt: `T+${Math.round(e.t)} s · ${(e.h / KM).toFixed(0)} km · ${(e.vef / KM).toFixed(2).replace('.', ',')} km/s`, nesne: grup, yerel: [e.d.position.x, e.d.position.y, e.d.position.z], ...(e.h / KM < 15 ? { taraf: 'sol' } : {}) }); }   // alçak çapalar sol sütunda: kılavuz Dünya kesitini kesmesin
    L.push({ id: 'y-kar', ad: 'Kármán çizgisi · 100 km', alt: `irtifa ×${KK} abartılı çizilir`, nesne: grup, yerel: [1720, KK * 100, KALIN / 2] });
    return L.slice(0, 7);
  }
  return { grup, Y, D, ayarla, etiketler, cap, KALIN };
}

/* ── canlı grafikler (SVG): irtifa ve Dünya-sabit hız ↔ zaman; üç araç, seçili vurgulu; imleç T'de ── */
export function grafikKur(host, Y, D) {
  const W = 316, H = 100, sol = 34, alt = 16, ust = 6, sag = 6;
  const OL = [{ ad: 'İrtifa (km)', al: (p) => p.h / KM, max: 220 }, { ad: 'Hız (km/s)', al: (p) => p.vef / KM, max: 8 }];
  const x = (t) => sol + (W - sol - sag) * Math.min(1, t / T_MAX), y = (v, mx) => H - alt - (H - alt - ust) * Math.min(1, v / mx);
  host.innerHTML = '';
  const cizgiler = [];
  OL.forEach((ol, i) => {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', `0 0 ${W} ${H}`); s.setAttribute('class', 'ry-grafik'); s.setAttribute('role', 'img'); s.setAttribute('aria-label', `${ol.ad} zamana karşı: üç araç`);
    let h = '';
    for (const f of [0, 0.5, 1]) h += `<line x1="${sol}" x2="${W - sag}" y1="${y(ol.max * f, ol.max)}" y2="${y(ol.max * f, ol.max)}" class="ry-izgara"/><text x="${sol - 4}" y="${y(ol.max * f, ol.max) + 4}" text-anchor="end" class="ry-eksen">${(ol.max * f).toFixed(f && ol.max < 10 ? 0 : 0)}</text>`;
    for (const t of [0, 200, 400, 600, 800]) h += `<text x="${x(t)}" y="${H - 3}" text-anchor="middle" class="ry-eksen">${t}</text>`;
    s.innerHTML = h;
    const mk = (cls, renk, kalin) => { const e = document.createElementNS('http://www.w3.org/2000/svg', 'polyline'); e.setAttribute('class', cls); e.setAttribute('stroke', renk); e.setAttribute('stroke-width', kalin); e.setAttribute('fill', 'none'); return e; };
    const per = {};
    for (const k of ['saturn', 'falcon', 'soyuz']) {
      const pts = Y[k].ornekler.filter((_, j) => j % 4 === 0).map(p => `${x(p.t).toFixed(1)},${y(ol.al(p), ol.max).toFixed(1)}`).join(' ');
      const e = mk('ry-egri', RENK[k], 1.6); e.setAttribute('points', pts); s.append(e); per[k] = e;
    }
    const dv = mk('ry-egri', '#e8f3ff', 1.2); dv.setAttribute('stroke-dasharray', '3 3'); dv.setAttribute('points', D.ornekler.filter((_, j) => j % 4 === 0).map(p => `${x(p.t).toFixed(1)},${y(ol.al(p), ol.max).toFixed(1)}`).join(' ')); s.append(dv);
    const im = document.createElementNS('http://www.w3.org/2000/svg', 'line'); im.setAttribute('class', 'ry-imlec'); im.setAttribute('y1', ust); im.setAttribute('y2', H - alt); s.append(im);
    const nk = {}; for (const k of ['saturn', 'falcon', 'soyuz']) { const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); c.setAttribute('r', 3.6); c.setAttribute('fill', RENK[k]); s.append(c); nk[k] = c; }
    const bn = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); bn.setAttribute('r', 3); bn.setAttribute('fill', '#ffffff'); s.append(bn);
    const bas = document.createElement('p'); bas.className = 'ry-baslik'; bas.textContent = ol.ad; host.append(bas, s);
    cizgiler.push({ ol, per, im, nk, bn, dv });
  });
  return {
    guncelle(T, secili) {
      for (const c of cizgiler) {
        c.im.setAttribute('x1', x(T)); c.im.setAttribute('x2', x(T));
        for (const k of ['saturn', 'falcon', 'soyuz']) {
          const o = ornekAl(Y[k].ornekler, Math.min(T, Y[k].ornekler[Y[k].ornekler.length - 1].t));
          c.nk[k].setAttribute('cx', x(o.t)); c.nk[k].setAttribute('cy', y(c.ol.al(o), c.ol.max)); c.per[k].setAttribute('opacity', k === secili ? 1 : 0.38); c.per[k].setAttribute('stroke-width', k === secili ? 2.6 : 1.4);
        }
        const ob = ornekAl(D.ornekler, Math.min(Math.max(T, D.ornekler[0].t), D.ornekler[D.ornekler.length - 1].t));
        c.bn.setAttribute('cx', x(ob.t)); c.bn.setAttribute('cy', y(c.ol.al(ob), c.ol.max)); c.bn.style.display = T >= D.ornekler[0].t ? '' : 'none'; c.dv.setAttribute('opacity', secili === 'falcon' ? 1 : 0.25);
      }
    },
  };
}

/** Panel sayıları ve kaynak karşılaştırma tablosu (HTML dize). */
export function karsilastirmaHtml(arac, Y) {
  const f = (v) => v.toFixed(Math.abs(v) < 10 ? 2 : 0).replace('.', ',');
  const L = karsilastir(arac, Y[arac]);
  return L.map(r => `<dt>${r.ad}</dt><dd>${f(r.deger)}<small> ${r.tamam ? '✓' : '✗'} ${f(r.aralik[0])}–${f(r.aralik[1])} (${r.tur === 'kaynak' ? 'kaynaklı' : r.tur})</small></dd>`).join('');
}
export { ARAC_YOR, KAYNAK_ARALIK };
