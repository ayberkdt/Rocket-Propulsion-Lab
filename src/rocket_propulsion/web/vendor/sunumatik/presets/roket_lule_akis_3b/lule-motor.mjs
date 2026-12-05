/* lule-motor.mjs — kahraman motor: rejeneratif soğutmalı oda + boru cidarlı Rao çanı, 270° kesit (THREE çağırandan gelir).
 *
 * Parçalar (gerçek motor yapısından; ölçüler TASARIM konturundan türetilir, ek parça boyutları GÖSTERİM):
 *   oda (MCC)      bakır alaşımı iç gömlek (6 mm) + soğutma kanalı aralığı (8 mm) + nikel dış ceket (10 mm); kesitte üç katman
 *                  okunur. ε = 4'e kadar sürer, orada cıvatalı flanşla lüleye bağlanır (RS-25 düzeni gibi; gösterim).
 *   lüle           boru cidarlı çan: N tüp, çap çevreyi doldurur (d = 2π r / N), çıkıştaki yakıt giriş manifoldundan beslenir;
 *                  3 kuşak (hatband) sertleştirici. Tüpler tek geometri, InstancedMesh ile döndürülür.
 *   enjektör       düz enjektör plakası (delik halkaları dokuda) + LOX kubbesi + dirsekli LOX giriş hattı ve flanşı.
 *   yakıt hattı    pompa tarafından çıkış manifolduna inen ana yakıt kanalı; gaz jeneratörü türbin egzoz borusu.
 *   gimbal         kardan bloğu ve itki çerçevesi göbeği.
 * Eksen: yerel +Y = akışın tersi (enjektör üstte), boğaz y = 0, kontur x → y = −x. Kesit açık dilimi φ ∈ [φc − 45°, φc + 45°]. */
import { kalinDuvarDonel, isilRenk, hat, normaldenOtele } from '../roket_3b_ortak/malzeme.mjs';

const TAM = Math.PI * 2;

/** Isıl renk eksen bağdaştırıcısı: isilRenk dünya-Y'ye göre boyar; motor yatık (yerel y = −dünya x) durduğu için
 *  gölgelendiricideki tek çağrı noktası dünya-x'e çevrilir. Profil yerel y ile verilir. (İstek: malzeme.mjs'e eksen seçeneği.) */
export function isilRenkYatik(THREE, malz, profil, ops) {
  const u = isilRenk(THREE, malz, profil, ops), ob = malz.onBeforeCompile;
  malz.onBeforeCompile = (sh, r) => { ob(sh, r); sh.fragmentShader = sh.fragmentShader.replace('isT(vIsDunya.y)', 'isT(-vIsDunya.x)'); };
  malz.customProgramCacheKey = () => 'isilRenkYatik8';
  malz.needsUpdate = true;
  return u;
}

/** Enjektör yüzü dokusu: eş merkezli delik halkaları (çarpışan çift delik düzeni gibi; gösterim). */
function enjektorDokusu(THREE) {
  const c = document.createElement('canvas'); c.width = c.height = 512;
  const g = c.getContext('2d');
  const d = g.createRadialGradient(256, 256, 20, 256, 256, 256); d.addColorStop(0, '#b98a66'); d.addColorStop(1, '#8a6248');
  g.fillStyle = d; g.fillRect(0, 0, 512, 512);
  for (let k = 1; k <= 9; k++) {
    const R = k * 26, n = Math.round(k * 9);
    for (let i = 0; i < n; i++) {
      const a = (i + (k % 2) * 0.5) / n * TAM;
      for (const ofs of [-4, 4]) {
        const x = 256 + (R + ofs) * Math.cos(a), y = 256 + (R + ofs) * Math.sin(a);
        g.fillStyle = ofs < 0 ? '#1d140f' : '#2a1d15'; g.beginPath(); g.arc(x, y, ofs < 0 ? 3.2 : 2.4, 0, TAM); g.fill();
      }
    }
  }
  g.strokeStyle = 'rgba(40,25,18,0.6)'; g.lineWidth = 3; for (const R of [40, 140, 250]) { g.beginPath(); g.arc(256, 256, R, 0, TAM); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}

/** Torus yayını Lathe açı tanımına (x = r sin φ, z = r cos φ) oturtur: φ ∈ [bas, bas + aci]. */
function yayHizala(geo, bas, aci) { geo.rotateX(Math.PI / 2); geo.rotateY(bas + aci - Math.PI / 2); return geo; }

/** Profil boyunca süpürülen TEK tüp (φ = 0 düzleminde); yarıçap tr(i) = π·r/N·k. Döner BufferGeometry. */
function tupGeometrisi(THREE, prof, N, { radyal = 8, k = 0.97 } = {}) {
  const n = prof.length, p = [], nr = [], idx = [];
  for (let i = 0; i < n; i++) {
    const a = prof[Math.max(0, i - 1)], b = prof[Math.min(n - 1, i + 1)];
    let ty = b[0] - a[0], tr = b[1] - a[1]; const L = Math.hypot(ty, tr) || 1; ty /= L; tr /= L;
    let ny = -tr, nrr = ty; if (nrr < 0) { ny = -ny; nrr = -nrr; }           // düzlem içi dışa normal
    const rt = Math.PI * prof[i][1] / N * k, cy = prof[i][0] + ny * rt, cr = prof[i][1] + nrr * rt;
    for (let j = 0; j <= radyal; j++) {
      const q = j / radyal * TAM, cq = Math.cos(q), sq = Math.sin(q);
      const ox = sq, oy = ny * cq, oz = nrr * cq;                              // B = x (çevresel), N = (ny, nr)
      p.push(ox * rt, cy + oy * rt, cr + oz * rt); nr.push(ox, oy, oz);
    }
  }
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < radyal; j++) {
    const a = i * (radyal + 1) + j, b = a + radyal + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nr, 3)); g.setIndex(idx);
  return g;
}

/**
 * Motoru kurar. geo: lule-model geometri(). M: malzemeler(THREE). secenek: kesit (270° açık dilim), phiMerkez (açık dilimin ortası).
 * Döner: { grup, capa: { ad: Vector3 (yerel) }, isiklar, bas, aci, dispose() }.
 */
export function motorKur(THREE, M, geo, { kesit = true, phiMerkez = 0.3, tupSayisi = 132 } = {}) {
  const grup = new THREE.Group(); grup.name = 'motor';
  const aci = kesit ? Math.PI * 1.5 : TAM, bas = kesit ? phiMerkez + Math.PI / 4 : 0;
  const atilacak = [];
  const ekle = (o) => { grup.add(o); o.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; if (m.geometry) atilacak.push(m.geometry); } }); return o; };
  const P = (pts) => pts.map(([x, r]) => [-x, r]);                       // kontur [x, r] → [y, r]
  const xJ = geo.xAlan(4), yJ = -xJ, yEnj = -geo.xEnj, yCik = -geo.L;
  const konturArasi = (x0, x1) => { const k = geo.kontur.filter(([x]) => x > x0 && x < x1); return [[x0, geo.R(x0)], ...k, [x1, geo.R(x1)]]; };

  /* ── malzemeler: sıcak yüzler ısıl renk alır (profil yerel y; değerler VARSAYIM: sıcak gaz tarafı duvar sıcaklığı mertebesi) ── */
  const bakirIc = M.bakir.clone(), inconelIc = M.inconel.clone();
  // İç yüzler pürüzlü (oksitli, kurumlu cidar): düzgün metalde anahtar ışık çan içinde beyaz parlama bırakıyordu.
  bakirIc.roughness = 0.55; inconelIc.roughness = 0.9; inconelIc.metalness = Math.min(inconelIc.metalness, 0.5);   // çan iç cidarı: anahtar ışığın beyaz benek bırakmaması (ışık kapatma sınamasıyla doğrulandı)
  const profil = [[yCik, 640], [yCik * 0.6, 700], [yJ, 780], [-0.06, 900], [0.0, 960], [0.08, 900], [0.25, 800], [yEnj, 760]];
  isilRenkYatik(THREE, bakirIc, profil, { guc: 1.0 });
  isilRenkYatik(THREE, inconelIc, profil, { guc: 1.0 });
  const nikel = M.inconel.clone(); nikel.color.set(0x9ea3aa); nikel.roughness = 0.32;
  const tupMalz = M.inconel.clone(); tupMalz.color.set(0xc4b9aa); tupMalz.roughness = 0.3;
  const koyuIc = new THREE.MeshStandardMaterial({ color: 0x2a2523, roughness: 0.7, metalness: 0.4 });
  const kesitBakir = M.kesit.clone(); kesitBakir.color.set(0xd88a5a);
  const kesitNikel = M.kesit.clone(); kesitNikel.color.set(0x8d939b);
  const isilBoya = new THREE.MeshPhysicalMaterial({ color: 0x3a3634, metalness: 0.6, roughness: 0.55 });
  const tmp = [bakirIc, inconelIc, nikel, tupMalz, koyuIc, kesitBakir, kesitNikel, isilBoya];

  /* ── 1. yanma odası: bakır gömlek + kanal aralığı + nikel ceket ── */
  const odaProf = P(konturArasi(geo.xEnj, xJ));
  ekle(kalinDuvarDonel(THREE, { ic: odaProf, kalinlik: 0.006, aci, bas, seg: 160, malz: koyuIc, icMalz: bakirIc, kesitMalz: kesitBakir, ucKapat: false }));
  const ceketIc = normaldenOtele(odaProf, 0.014);
  ekle(kalinDuvarDonel(THREE, { ic: ceketIc, kalinlik: 0.010, aci, bas, seg: 160, malz: nikel, icMalz: koyuIc, kesitMalz: kesitNikel, ucKapat: kesit }));
  /* ceket kuşakları (oda silindirinde iki takviye halkası) */
  for (const y of [yEnj - 0.09, yEnj - 0.2]) {
    const r = geo.R(-y) + 0.024;
    ekle(kalinDuvarDonel(THREE, { ic: [[y - 0.012, r], [y + 0.012, r]], kalinlik: 0.008, aci, bas, seg: 160, malz: nikel, kesitMalz: kesitNikel }));
  }

  /* ── 2. boru cidarlı çan: ince sıcak gömlek + tüpler + kuşaklar ── */
  const luleProf = P(konturArasi(xJ, geo.L));
  ekle(kalinDuvarDonel(THREE, { ic: luleProf, kalinlik: 0.003, aci, bas, seg: 192, malz: koyuIc, icMalz: inconelIc, kesitMalz: M.kesit, ucKapat: false }));
  const tupProf = normaldenOtele(luleProf, 0.003);
  const tGeo = tupGeometrisi(THREE, tupProf, tupSayisi); atilacak.push(tGeo);
  const nGor = Math.round(tupSayisi * aci / TAM), tup = new THREE.InstancedMesh(tGeo, tupMalz, nGor);
  const mt = new THREE.Matrix4();
  for (let i = 0; i < nGor; i++) tup.setMatrixAt(i, mt.makeRotationY(bas + (i + 0.5) / tupSayisi * TAM));
  tup.castShadow = tup.receiveShadow = true; grup.add(tup);
  const tupDis = (y) => { const x = -y, r = geo.R(x); return r + 0.003 + 2 * Math.PI * r / tupSayisi * 0.97; };
  for (const f of [0.22, 0.5, 0.78]) {
    const y = yJ + (yCik - yJ) * f, r0 = tupDis(y), r1 = tupDis(y - 0.03);
    const band = new THREE.Mesh(new THREE.CylinderGeometry(r0 + 0.004, r1 + 0.004, 0.03, 160, 1, true, bas, aci), M.paslanmaz);
    band.position.y = y - 0.015; ekle(band);
  }

  /* ── 3. çıkış: yakıt giriş manifoldu (torus) + dudak ── */
  const rCik = tupDis(yCik + 0.002);
  ekle(new THREE.Mesh(yayHizala(new THREE.TorusGeometry(rCik + 0.03, 0.034, 18, 200, aci), bas, aci), M.paslanmaz)).position.y = yCik + 0.045;
  ekle(new THREE.Mesh(yayHizala(new THREE.TorusGeometry(geo.re + 0.004, 0.006, 10, 200, aci), bas, aci), inconelIc)).position.y = yCik;

  /* ── 4. flanşlar + cıvatalar (tek InstancedMesh) ── */
  const civatalar = [];
  const flansKur = (y, r0, r1, h, n, malz = M.paslanmaz) => {
    ekle(kalinDuvarDonel(THREE, { ic: [[y - h / 2, r0], [y + h / 2, r0]], dis: [[y - h / 2, r1], [y + h / 2, r1]], aci, bas, seg: 160, malz, kesitMalz: M.kesit }));
    const rc = r1 - (r1 - r0) * 0.38;
    for (let i = 0; i < n; i++) {
      const f = (i + 0.5) / n * TAM;
      if (kesit && ((f - bas + TAM * 4) % TAM) > aci) continue;
      civatalar.push([rc * Math.sin(f), y + h / 2 + 0.006, rc * Math.cos(f), f], [rc * Math.sin(f), y - h / 2 - 0.006, rc * Math.cos(f), f]);
    }
  };
  const rOda = geo.rc + 0.024;
  flansKur(yEnj + 0.012, geo.rc - 0.002, rOda + 0.055, 0.03, 36);                     // enjektör–oda
  flansKur(yJ + 0.01, geo.R(xJ) + 0.002, geo.R(xJ) + 0.075, 0.024, 40);               // oda–lüle (ε = 4)
  const cGeo = new THREE.CylinderGeometry(0.0085, 0.0085, 0.012, 6); atilacak.push(cGeo);
  const civ = new THREE.InstancedMesh(cGeo, M.titanyum, civatalar.length);
  civatalar.forEach(([x, y, z, f], i) => civ.setMatrixAt(i, mt.makeRotationY(f).setPosition(x, y, z)));
  civ.castShadow = true; grup.add(civ);

  /* ── 5. enjektör plakası (yüzü odaya bakar) + LOX kubbesi + giriş hattı ── */
  const plaka = new THREE.Group();
  const yuz = enjektorDokusu(THREE);
  const plakaMalz = new THREE.MeshPhysicalMaterial({ map: yuz, metalness: 0.85, roughness: 0.42, color: 0xffffff });
  const pg = new THREE.CylinderGeometry(geo.rc - 0.001, geo.rc - 0.001, 0.028, 128, 1, false, bas, aci);
  const pm = new THREE.Mesh(pg, [M.paslanmaz, M.paslanmaz, plakaMalz]); pm.position.y = yEnj + 0.014; plaka.add(pm);
  if (kesit) for (const f of [bas, bas + aci]) {
    const k = new THREE.Mesh(new THREE.PlaneGeometry(geo.rc, 0.028), M.kesit);
    k.position.set(Math.sin(f) * geo.rc / 2, yEnj + 0.014, Math.cos(f) * geo.rc / 2); k.rotation.y = f - Math.PI / 2; plaka.add(k);
  }
  ekle(plaka); tmp.push(plakaMalz);
  const kubbe = [];
  for (let i = 0; i <= 24; i++) { const a = (i / 24) * Math.PI * 0.42; kubbe.push([yEnj + 0.03 + Math.sin(a) * 0.2, Math.max(0.075, (geo.rc + 0.03) * Math.cos(a))]); }
  kubbe.push([yEnj + 0.3, 0.075]);
  ekle(kalinDuvarDonel(THREE, { ic: kubbe, kalinlik: 0.012, aci, bas, seg: 128, malz: M.paslanmaz, icMalz: koyuIc, kesitMalz: M.kesit, ucKapat: false }));
  const yUst = yEnj + 0.3;
  flansKur(yUst + 0.01, 0.06, 0.12, 0.022, 12);
  /* LOX hattı: yukarı çıkar, dünya yukarısına (yerel +x) döner */
  ekle(hat(THREE, [[0, yUst + 0.02, 0], [0, yUst + 0.14, 0], [0.05, yUst + 0.24, 0], [0.22, yUst + 0.3, 0], [0.5, yUst + 0.32, 0]], 0.068, M.paslanmaz, { radyal: 28 }));

  /* ── 6. yakıt kanalı (pompadan çıkış manifolduna) + türbin egzoz borusu ── */
  const yanP = (f, r, y) => [r * Math.sin(f), y, r * Math.cos(f)];
  const fY = phiMerkez + Math.PI * 0.62, fG = phiMerkez - Math.PI * 0.66;
  const yolY = [yanP(fY, 0.55, yUst + 0.1), yanP(fY, 0.36, yEnj - 0.05), yanP(fY, tupDis(yJ) + 0.07, yJ - 0.05)];
  for (const f of [0.35, 0.7, 0.95]) { const y = yJ + (yCik - yJ) * f; yolY.push(yanP(fY, tupDis(y) + 0.075, y)); }
  yolY.push(yanP(fY, rCik + 0.03, yCik + 0.06));
  ekle(hat(THREE, yolY, 0.042, M.paslanmaz, { radyal: 20 }));
  const yolG = [yanP(fG, 0.42, yEnj - 0.02), yanP(fG, tupDis(yJ) + 0.09, yJ - 0.02)];
  for (const f of [0.4, 0.75, 1.0]) { const y = yJ + (yCik - yJ) * f - (f === 1 ? 0.04 : 0); yolG.push(yanP(fG, tupDis(Math.max(yCik, y)) + 0.1, y)); }
  const ggBoru = ekle(hat(THREE, yolG, 0.05, isilBoya, { radyal: 20 }));
  const ggUc = yolG.at(-1);
  /* hat başları: ekran dışındaki pompa / türbine bağlanan flanşlı vana gövdeleri (gösterim) */
  for (const [nokta, sonraki, r] of [[yolY[0], yolY[1], 0.075], [yolG[0], yolG[1], 0.08]]) {
    const v = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.09, 32), M.paslanmaz);
    v.position.set(...nokta); v.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...sonraki).sub(new THREE.Vector3(...nokta)).normalize()); ekle(v);
  }

  /* ── 7. gimbal bloğu ve itki çerçevesi göbeği ── */
  const gimbal = new THREE.Group();
  const blok = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.12, 0.16), M.titanyum); blok.position.y = yUst + 0.12;
  const mil = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.26, 24), M.paslanmaz); mil.rotation.z = Math.PI / 2; mil.position.y = yUst + 0.12;
  const mil2 = mil.clone(); mil2.rotation.set(Math.PI / 2, 0, 0);
  gimbal.add(blok, mil, mil2);
  for (let i = 0; i < 4; i++) {
    const f = phiMerkez + Math.PI + (i - 1.5) * 0.5, a = [0.09 * Math.sin(f), yUst + 0.16, 0.09 * Math.cos(f)], b = [0.36 * Math.sin(f), yUst + 0.42, 0.36 * Math.cos(f)];
    gimbal.add(hat(THREE, [a, b], 0.016, M.titanyum, { seg: 4, radyal: 10 }));
  }
  /* LOX hattı gimbalın içinden geçmez: blok hattın yanına kaydırılır */
  gimbal.position.set(-0.17 * Math.sin(phiMerkez + Math.PI / 2), 0, -0.17 * Math.cos(phiMerkez + Math.PI / 2));
  ekle(gimbal);

  /* ── 8. ışık: plüm ışıması (çıkışın dışı). Oda ve çan içine nokta ışık konmaz: düzgün metal
     boşlukta parlak aynasal benek bırakıyordu (ekran görüntüsünde doğrulandı); iç sıcak gaz rengi
     malzemenin ısıl ışımasından (isilRenkYatik) gelir. ── */
  const isikPlum = new THREE.PointLight(0xffb070, 7, 0, 2); isikPlum.position.set(0, yCik - 2.2, 0);
  isikPlum.userData.source = 'sıcak gaz ışıması: plüm çekirdeği (çıkışın aşağısı; parlaklık gösterim)';
  grup.add(isikPlum);

  const capa = {
    enjektor: new THREE.Vector3(0, yEnj - 0.002, 0), kubbe: yanP(phiMerkez + Math.PI, geo.rc * 0.7, yEnj + 0.2), loxHatti: [0.42, yUst + 0.32, 0],
    oda: yanP(phiMerkez - 0.9, rOda + 0.01, yEnj - 0.12), flans: yanP(phiMerkez + 1.25, geo.R(xJ) + 0.07, yJ + 0.03),
    tup: yanP(phiMerkez + 1.0, tupDis(yJ + (yCik - yJ) * 0.62), yJ + (yCik - yJ) * 0.62), manifold: yanP(phiMerkez + 1.0, rCik + 0.06, yCik + 0.045),
    ggEgzoz: ggUc, yakitKanali: yolY[3], bogazDuvar: yanP(phiMerkez + Math.PI * 0.75, geo.rt, 0),
  };
  for (const k of Object.keys(capa)) if (Array.isArray(capa[k])) capa[k] = new THREE.Vector3(...capa[k]);
  return {
    grup, capa, isiklar: { isikPlum }, bas, aci, ggBoru,
    dispose() { for (const g of atilacak) g.dispose(); for (const m of tmp) m.dispose(); yuz.dispose(); },
  };
}
