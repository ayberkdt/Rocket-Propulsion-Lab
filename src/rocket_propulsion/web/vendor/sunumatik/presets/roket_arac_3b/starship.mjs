/* starship.mjs — GERÇEK ROKETLER 3B: Starship Super Heavy güçlendiricisi + yakalama dizisi (saf durum fonksiyonu) (2026-12-05).
 *
 * Kaynaklı: Super Heavy boyu 71 m, çap 9 m, 33 Raptor; öteki kademeler gösterimdir. Kule 146 m: ana oturum brifinden; web'de doğrulanamadı
 * (bir haber kaynağı 134 m diyor), bu yüzden 'varsayım'. Izgara kanat sayısı 4 (Block 1/2; Block 3'te 3'e iner: Wikipedia, "SpaceX Starship",
 * erişim 2026-12-05). Yakalama pimi sayısı 2 (SpaceX açıklaması, aktaran Space.com). Raptor sayıları iç 3 + orta 10 + dış 20: 'türetilmiş'
 * (13 iç motor Wikipedia'daki "13 motor TVC/iniş yakışı" ifadesiyle uyumlu; halka dağılımı gösterim). Boyutlar gösterim: pim yüksekliği, ızgara kanat
 * ölçüleri, OLM yüksekliği (20 m), kol uzunluğu (21 m), kule kesiti.
 * Yazı, logo ve bayrak yok. Raptor: yakın görünümde roket_3b_ortak/parca/raptor.mjs'in ayrıntılı modeli (raptor-kume.mjs, TEK şablon × 33 örnek);
 * uzakta ya da seçilmemişse bu dosyadaki BASİT çan + boğaz ('raptor:çanlar' / 'raptor:boğazlar', örnek sırası 0–2 merkez, 3–12 orta, 13–32 dış).
 * Raptor ölçeği: parca/raptor.mjs RAPTOR_GEO.re = 0,63 m (varsayım: Wikipedia "SpaceX Raptor" 1,3 m çap zarfı). Aşağıdaki halka yarıçapları
 * GÖSTERİMDİR ve DEĞİŞTİRİLMEDİ; 20'li dış halkada merkez aralığı 2·3,75·sin(π/20) = 1,173 m < 1,26 m çıkış çapı, bu yüzden çakışırdı:
 * kaynak boyut (1,3 m) korunmak yerine ölçek RAPTOR_OLCEK (0,875) ile düşürüldü (çıkış çapı 1,10 m; en kötü halka çifti 0,04 m aralık). */

const K = (v, k, not = '') => Object.freeze({ v, tur: 'kaynak', k, not });
const T = (v, not) => Object.freeze({ v, tur: 'türetilmiş', not });
const V = (v, not) => Object.freeze({ v, tur: 'varsayım', not });
const G = (v, not) => Object.freeze({ v, tur: 'gösterim', not });

export const STARSHIP_KAYNAK = Object.freeze({
  W_SS: { ad: 'Wikipedia, "SpaceX Starship" (Super Heavy 71 m, Ø 9 m, 33 Raptor, ızgara kanat)', url: 'https://en.wikipedia.org/wiki/SpaceX_Starship' },
  SPACE: { ad: 'Space.com, "SpaceX Starship Super Heavy catch chopsticks" (kolların ızgara kanatların altından tuttuğu, iki pim)', url: 'https://www.space.com/spacex-starship-super-heavy-catch-chopsticks-animation' },
  TWEAK: { ad: 'TweakTown, "SpaceX uses its giant robotic chopsticks to lift rocket booster" (kule 134 m / 440 ft)', url: 'https://www.tweaktown.com/news/87084/spacex-uses-its-giant-robotic-chopsticks-to-lift-rocket-booster/' },
});

export const SH = Object.freeze({
  boy: K(71, 'W_SS', '71 m (233 ft)'), cap: K(9, 'W_SS', '9 m'), motor: K(33, 'W_SS', '33 Raptor'),
  ic: T(3, 'merkez 3 (halka dağılımı gösterim)'), orta: T(10, '13 iç motor = 3 + 10 (W_SS: iniş yakışında iç 13)'), dis: T(20, '33 − 13'),
  kanat: K(4, 'W_SS', 'Block 1/2: 4; Block 3: 3'), pimY: G(59.5, 'tabandan pim ekseni yüksekliği'), pimAdet: K(2, 'SPACE', 'iki pim'),
  kanatY: G(63.2, 'ızgara kanat ekseni'), kanatEn: G(2.9, 'radyal uzunluk'), kanatBoy: G(3.5, 'dikey'),
  cumbusY: G(65.4, 'sıcak ayrılma halkası altı'), qdY: G(2.6, 'booster hızlı ayrılma (BQD) portu yüksekliği: arka etekte, OLM kelepçelerinin üstünde (BQD OLM üstündedir)'),
});
export const KULE = Object.freeze({
  boy: V(146, 'ana oturum brifi: ≈ 146 m; web\'de doğrulanamadı, TweakTown 134 m der'), x: G(-26, 'kule merkezi, OLM eksenine uzaklık'), en: G(10.5, 'kare kesit kenarı'),
  olmY: G(20, 'OLM üst yüzü'), kolBoy: G(21, 'chopsticks kol uzunluğu'), kolZ: G(6.6, 'menteşe yanal konumu'), kolAciMax: G(1.05, 'tam açık (rad ≈ 60°)'),
});
export const YAKALAMA_SURE = 28;

/* ── Raptor yerleşimi (saf veri; geometri raptor-kume.mjs'te) ── */
export const RAPTOR = Object.freeze({
  /* parca/raptor.mjs ölçümü (kurRaptor, node): çıkış yarıçapı RAPTOR_GEO.re, gimbal tepesinden çıkış düzlemine uzaklık, gimbal tepesi üstü pay */
  re: G(0.63, 'RAPTOR_GEO.re (varsayım: 1,3 m zarf)'), cikisY: G(-2.9356, 'kurRaptor().userData.baglanti.cikis[1]'), ust: G(0.34, 'gimbal tepesi üstü: kurRaptor sınır kutusu'),
  plakaY: G(1.1, 'motor plakası: gimbal tepesi buraya oturur; Raptor altta asılı (çan çıkışı tabanın 1,5 m altında, OLM deliğine girer)'),
  olcek: G(0.875, 'çakışmayı gidermek için: yerleşim sabit, Raptor ölçeği 0,875 (çıkış çapı 1,10 m; kaynak 1,3 m)'),
  /* yön kayması (rad): halka içi komşu pompa/çıkıntıları birbirine girmesin (yerleşim sınaması: plan görünüşte en geniş yarıçap ≈ 0,6 m) */
  yaw: { ic: Math.PI / 2, orta: Math.PI / 6, dis: 0 },
});
/** 33 Raptor: 3 merkez (R 0,7), 10 orta (R 2,2), 20 dış (R 3,75). Örnek sırası: 0–2 merkez, 3–12 orta, 13–32 dış. gimbal: iç 13 (merkez + orta). */
export function raptorYerlesim() {
  const y = [];
  for (let i = 0; i < 3; i++) { const a = i * 2.094 + 0.5; y.push({ halka: 'ic', x: Math.sin(a) * 0.7, z: Math.cos(a) * 0.7, a, gimbal: true }); }
  for (let i = 0; i < 10; i++) { const a = i * 0.6283; y.push({ halka: 'orta', x: Math.sin(a) * 2.2, z: Math.cos(a) * 2.2, a, gimbal: true }); }
  for (let i = 0; i < 20; i++) { const a = i * 0.31416; y.push({ halka: 'dis', x: Math.sin(a) * 3.75, z: Math.cos(a) * 3.75, a, gimbal: false }); }
  return y;
}
export const RAPTOR_YER = Object.freeze(raptorYerlesim());
/** Raptor örneğinin dönüşü y ekseninde (rad): yerel +x halkada radyal dışa bakar, halka kayması eklenir. */
export const raptorYaw = (e) => e.a - Math.PI / 2 + RAPTOR.yaw[e.halka];
/** En küçük merkez aralığı (m) ve en dış motorun çıkış kenarının merkezden uzaklığı (m), verilen çıkış yarıçapı ölçeği için. */
export function raptorSigdirma(olcek = RAPTOR.olcek.v) {
  let aralik = 1e9;
  for (let i = 0; i < RAPTOR_YER.length; i++) for (let j = i + 1; j < RAPTOR_YER.length; j++) aralik = Math.min(aralik, Math.hypot(RAPTOR_YER[i].x - RAPTOR_YER[j].x, RAPTOR_YER[i].z - RAPTOR_YER[j].z));
  const cap = 2 * RAPTOR.re.v * olcek, dis = Math.max(...RAPTOR_YER.map(e => Math.hypot(e.x, e.z))) + RAPTOR.re.v * olcek;
  return { aralik, cap, bosluk: aralik - cap, dis, govdeYaricap: SH.cap.v / 2 };
}

const sm = (a, b, x) => { const u = Math.min(1, Math.max(0, (x - a) / (b - a))); return u * u * (3 - 2 * u); };

/**
 * Yakalama dizisi durumu (saf, a: s). y: güçlendirici tabanının zemin üstü yüksekliği (m).
 * 0–7,2 s: son yanma, sabit yavaşlama (v0 = 100 m/s → vA = 0,8 m/s; 13 motor → 3 motor); güçlendirici pimler raydan 2 m yukarıdayken
 *   kolların arasına girer · 5,8–8 s: kollar, güçlendirici hâlâ inerken kapanır (pimler kolların üstünde kalır, çarpışma yok)
 * 7,2–9 s: son 2 m yumuşak oturma (Hermite: başlangıç hızı vA, bitiş 0) · 9 s: pimler raya oturur, motorlar 9–9,5 s'de kesilir
 * 14–19 s: kollar güçlendiriciyi OLM'ye indirir · 19–21 s: tutucu kelepçeler kapanır · 21–24 s: OLM üstündeki booster hızlı ayrılma ünitesi (BQD) bağlanır.
 * Sıra kaynaklı (TechCrunch 13.10.2024: güçlendirici kolların arasında yavaşlar, kollar kapanır, motorlar kesilince kollar taşır);
 * saniyeler gösterim. Yavaşlama sabit ivme: y(a) = yH + vA(τ − a) + ((v0 − vA)·τ/2)(1 − a/τ)²; ivme = (v0 − vA)/τ = 13,8 m/s².
 */
export function yakalamaDurum(a) {
  const tau = 7.2, tB = 9.0, v0 = 100, vA = 0.8, yYak = 22.0, yH = yYak + 2.0, yOlm = KULE.olmY.v + 0.6;
  const u = Math.max(0, 1 - a / tau), m0 = vA * (tB - tau) / (yH - yYak), tb = Math.min(1, Math.max(0, (a - tau) / (tB - tau)));
  const otur = (tb * tb * tb - 2 * tb * tb + tb) * m0 + (-2 * tb * tb * tb + 3 * tb * tb), oturHiz = ((3 * tb * tb - 4 * tb + 1) * m0 + (-6 * tb * tb + 6 * tb)) * (yH - yYak) / (tB - tau);
  const inis = a < tau ? yH + vA * (tau - a) + (v0 - vA) * tau / 2 * u * u : a < tB ? yH - (yH - yYak) * otur : yYak;
  const kon = sm(14, 19, a), y = a < 14 ? inis : yYak + (yOlm - yYak) * kon;
  const sal = a < tau ? u * u : 0;   // yatay sapma ve eğim sönümlenir
  const kayma = [3.2 * sal * Math.cos(a * 0.9), 2.4 * sal * Math.sin(a * 0.7)], egim = [0.035 * sal * Math.sin(a * 1.3), 0.03 * sal * Math.cos(a * 1.1)];
  const motorSon = sm(tB, tB + 0.5, a), gaz13 = a < 5.2 ? 0.92 - 0.1 * Math.sin(a * 2) : 0, gaz3 = a >= 5.2 ? 0.64 * (1 - motorSon) * (0.9 + 0.1 * Math.sin(a * 9)) : 0;
  const acik = 1 - sm(5.8, 8.0, a);
  const pimY = y + SH.pimY.v;
  return {
    a, y, x: kayma[0], z: kayma[1], egimX: egim[0], egimZ: egim[1],
    gaz13: a < 5.2 ? gaz13 : 0, gaz3, gaz: Math.max(gaz13, gaz3),
    kanatAci: a < 9 ? 0.42 * Math.sin(a * 1.9) * (1 - sm(7, 9, a)) : 0,
    acik, kolAci: KULE.kolAciMax.v * acik, tasiyiciY: Math.min(pimY, yYak + SH.pimY.v) - 2.78,   // taşıyıcı yakalama yüksekliğinde bekler, güçlendirici oturunca birlikte iner
    kelepce: sm(19, 21, a), qd: sm(21, 24, a), su: sm(2.0, 3.2, a) * (1 - sm(17, 20, a)),
    pimRayda: a >= tB ? 1 : 0, hiz: a < tau ? -(vA + (v0 - vA) * u) : a < tB ? -oturHiz : 0,
  };
}
/** Kamera çekimleri (a, s): konum k0→k1 (mutlak), bakış h0→h1 (izle: güçlendirici orta noktasına göre; yoksa mutlak). etiket: yalnız bu kimlikli etiketler görünür (verilmezse hepsi). */
export const YAKALAMA_CEKIM = Object.freeze([
  /* Kadraj kuralı: model başlık bloğunun (sol üst ≈ 0–480 × 0–190 px) sağındaki serbest dikdörtgende kalır (kay ≈ 0,19: grup merkezi ekranın ≈ 0,69'unda). */
  { a: 0, k0: [400, 18, 540], k1: [200, 30, 270], h0: [-12, -192, 0], h1: [-12, -14, 0], izle: true, fov: 38, kay: 0.2, etiket: ['y-sh', 'y-motor', 'y-kule', 'y-kol'], ad: 'son yanma' },
  { a: 5, k0: [24, 102, 118], k1: [18, 98, 106], h0: [-13, 74, 0], h1: [-13, 76, 0], fov: 32, kay: 0.19, ad: 'kollar kapanır' },
  { a: 8.4, k0: [24, 94, 98], k1: [18, 90, 90], h0: [-13, 79, 0], h1: [-13, 79, 0], fov: 34, kay: 0.19, ad: 'pimler raya oturur' },
  { a: 14.5, k0: [34, 50, 118], k1: [28, 52, 108], h0: [-9, 46, 0], h1: [-9, 48, 0], fov: 36, kay: 0.19, ad: "OLM'ye indirme" },
  { a: 21, k0: [52, 74, 164], k1: [46, 74, 152], h0: [-13, 72, 0], h1: [-13, 72, 0], fov: 36, kay: 0.19, ad: 'son: kulede' },
  { a: 24.5, k0: [0.5, 10.5, 9.0], k1: [7.8, 11.0, 4.5], h0: [0, 19.8, -0.4], h1: [0, 19.8, -0.4], fov: 56, kay: 0, etiket: ['y-motor'], ad: 'motor bölmesi: 33 Raptor' },
]);

/* ───────────────────────── geometri ───────────────────────── */
export function superHeavyKur(THREE, M) {
  const R = SH.cap.v / 2, H = SH.boy.v, grup = new THREE.Group(); grup.name = 'Super Heavy';
  /* 304L paslanmaz: fırçalanmış (anisotropi), parlak, yansımalı; vertexColors ısıl karartı ve LOX buzlanması için */
  const celik = new THREE.MeshPhysicalMaterial({ color: 0xeef1f4, metalness: 0.88, roughness: 0.26, anisotropy: 0.75, anisotropyRotation: Math.PI / 2, clearcoat: 0.12, clearcoatRoughness: 0.4, vertexColors: true });
  const koyu = new THREE.MeshStandardMaterial({ color: 0x3a3d40, roughness: 0.55, metalness: 0.7 }), mat = new THREE.MeshStandardMaterial({ color: 0x1a1b1d, roughness: 0.8, metalness: 0.4 });
  const cizgi = new THREE.MeshStandardMaterial({ color: 0x9a9da0, roughness: 0.5, metalness: 0.9 });
  /* gövde: dikey duman (is) geçişli paslanmaz silindir (vertexColors) */
  const gov = new THREE.CylinderGeometry(R, R, H - 6.4, 96, 80, true), pos = gov.attributes.position, col = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i++) { const yl = pos.getY(i) + (H - 6.4) / 2 + 3.2, k = yl < 22 ? 0.42 + 0.58 * Math.pow(Math.max(0, (yl - 3.2) / 18.8), 0.7) : 1; const a = Math.atan2(pos.getX(i), pos.getZ(i)), ln = Math.sin(a * 5 + yl * 0.31) * Math.sin(a * 3 - yl * 0.11 + 1.3), leke = ln > 0.55 ? 0.8 : 1, buz = yl > 28 && yl < 46 && Math.sin(a * 2 + 0.7) > 0.2 ? 1.08 : 1, g = Math.min(1, k * leke * buz * (0.97 + 0.03 * Math.sin(a * 12))); col[i * 3] = g; col[i * 3 + 1] = g * 0.98; col[i * 3 + 2] = g * 0.95; }
  gov.setAttribute('color', new THREE.BufferAttribute(col, 3)); gov.translate(0, 3.2 + (H - 6.4) / 2, 0);
  const g1 = new THREE.Mesh(gov, celik); g1.name = 'gövde (paslanmaz)'; grup.add(g1);
  /* kaynak halkaları (1,83 m'de bir) ve dikey dikişler */
  const halkaG = new THREE.TorusGeometry(R + 0.004, 0.011, 4, 96), halkalar = new THREE.InstancedMesh(halkaG, cizgi, 40), m = new THREE.Matrix4(); let n = 0;
  for (let y = 3.2 + 1.83; y < H - 3.2; y += 1.83) { m.makeRotationX(Math.PI / 2); m.setPosition(0, y, 0); halkalar.setMatrixAt(n++, m); } halkalar.count = n; grup.add(halkalar);
  const dik = new THREE.InstancedMesh(new THREE.BoxGeometry(0.05, 1.83, 0.03), cizgi, 36 * 34), q = new THREE.Quaternion(), s1 = new THREE.Vector3(1, 1, 1); let dn = 0;
  for (let k = 0, y = 3.2; y + 1.83 <= H - 3.2 + 0.01; y += 1.83, k++) for (let i = 0; i < 36; i++) { const a = (i + (k % 2) * 0.5) / 36 * Math.PI * 2; q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), a); m.compose(new THREE.Vector3(Math.sin(a) * (R + 0.008), y + 0.915, Math.cos(a) * (R + 0.008)), q, s1); dik.setMatrixAt(dn++, m); }
  dik.count = 0;   // dikey dikişler kaldırıldı: tuğla paneli deseni yok; yalnız ince halka dikişleri
  /* üst kubbe tabanı + sıcak ayrılma halkası: dikey kirişli açık halka (alt halka, üst halka, 40 kiriş) */
  const ustHalka = new THREE.Mesh(new THREE.TorusGeometry(R, 0.12, 8, 96), koyu); ustHalka.rotation.x = Math.PI / 2; ustHalka.position.y = H; grup.add(ustHalka);
  const altHalka = ustHalka.clone(); altHalka.position.y = SH.cumbusY.v; grup.add(altHalka);
  const kir = new THREE.InstancedMesh(new THREE.BoxGeometry(0.28, H - SH.cumbusY.v, 0.18), koyu, 40);
  for (let i = 0; i < 40; i++) { const a = i / 40 * Math.PI * 2; q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), a); m.compose(new THREE.Vector3(Math.sin(a) * R, (H + SH.cumbusY.v) / 2, Math.cos(a) * R), q, s1); kir.setMatrixAt(i, m); }
  grup.add(kir);
  const ici = new THREE.Mesh(new THREE.CylinderGeometry(R * 0.985, R * 0.985, H - SH.cumbusY.v, 64, 1, true), mat); ici.position.y = (H + SH.cumbusY.v) / 2; grup.add(ici);   // halka içi: koyu boşluk
  const kapak = new THREE.Mesh(new THREE.CircleGeometry(R * 0.97, 64), koyu); kapak.rotation.x = -Math.PI / 2; kapak.position.y = SH.cumbusY.v + 0.35; grup.add(kapak);
  /* etek ve motor plakası: koyu ısı kalkanı */
  const etek = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 1.012, 3.2, 96, 1, true), mat); etek.position.y = 1.6; grup.add(etek);
  const plaka = new THREE.Mesh(new THREE.CircleGeometry(R * 0.995, 96), mat); plaka.rotation.x = Math.PI / 2; plaka.position.y = 1.1; grup.add(plaka);
  const etekHalka = new THREE.Mesh(new THREE.TorusGeometry(R * 1.006, 0.09, 6, 96), koyu); etekHalka.rotation.x = Math.PI / 2; etekHalka.position.y = 3.2; grup.add(etekHalka);
  /* 33 Raptor, BASİT çan + boğaz (uzak LOD / ayrıntı kurulmadığında). Dağılım: RAPTOR_YER (3 merkez R 0,7, 10 orta R 2,2, 20 dış R 3,75).
     Çan, ayrıntılı Raptor'un çıkış düzlemine ve çıkış yarıçapına uyacak biçimde ölçeklenir: ayrıntıya geçişte silüet sıçramaz. */
  const profil = []; for (let i = 0; i <= 14; i++) { const t = i / 14; profil.push(new THREE.Vector2(0.17 + 0.34 * Math.pow(t, 0.62), -1.7 * t)); }
  const cumbus = new THREE.InstancedMesh(new THREE.LatheGeometry(profil, 24), new THREE.MeshStandardMaterial({ color: 0x8c857b, roughness: 0.42, metalness: 0.95, side: THREE.DoubleSide }), 33), kol = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.3, 0.34, 0.8, 16), koyu, 33);
  const RK = RAPTOR, ok = RK.olcek.v, canXZ = RK.re.v * ok / 0.51, canY = -RK.cikisY.v * ok / 1.7, plakaY = RK.plakaY.v;
  const basitMat = (e) => { m.makeTranslation(e.x, plakaY, e.z).multiply(new THREE.Matrix4().makeScale(canXZ, canY, canXZ)); return m; };
  RAPTOR_YER.forEach((e, i) => { cumbus.setMatrixAt(i, basitMat(e)); m.makeTranslation(e.x, plakaY + 0.3, e.z).multiply(new THREE.Matrix4().makeScale(ok, ok, ok)); kol.setMatrixAt(i, m); });
  cumbus.name = 'raptor:çanlar'; kol.name = 'raptor:boğazlar'; cumbus.userData.source = 'Raptor çanları: basit model, 33 adet (örnek sırası 0–2 merkez, 3–12 orta, 13–32 dış)'; grup.add(cumbus, kol);
  const basit = { cumbus, kol, basitMat, canXZ, canY };
  /* kablo yolları (iki şerit) ve hızlı ayrılma portu */
  for (const sg of [-1, 1]) { const y = new THREE.Mesh(new THREE.BoxGeometry(0.28, H - 12, 0.8), koyu); y.position.set(0, 3.8 + (H - 12) / 2, sg * (R + 0.14)); y.rotation.y = Math.PI / 2; y.position.set(sg * (R + 0.14), 3.8 + (H - 12) / 2, 0); y.rotation.y = 0; grup.add(y); }
  const qd = new THREE.Mesh(new THREE.BoxGeometry(0.6, 2.6, 2.2), koyu); qd.position.set(-R - 0.25, SH.qdY.v, 0); qd.name = 'hızlı ayrılma portu'; grup.add(qd);
  /* yakalama pimleri: iki yanda (±z), taşıyıcı kollara bakar */
  const pimM = new THREE.MeshStandardMaterial({ color: 0x6d7074, roughness: 0.4, metalness: 0.95 });
  for (const sg of [-1, 1]) {
    const p = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.3, 1.8, 20), pimM); p.rotation.x = Math.PI / 2; p.position.set(0, SH.pimY.v, sg * (R + 0.9)); p.name = 'yakalama pimi'; grup.add(p);
    const kulak = new THREE.Mesh(new THREE.BoxGeometry(1.2, 1.4, 0.6), koyu); kulak.position.set(0, SH.pimY.v, sg * (R + 0.15)); grup.add(kulak);
  }
  /* ızgara kanatlar: 4 adet, radyal paneller; her biri kendi grubunda (kanatAci ile döner) */
  const kanatlar = [];
  for (let i = 0; i < SH.kanat.v; i++) {
    const a = Math.PI / 4 + i * Math.PI / 2, kg = new THREE.Group(); kg.name = 'ızgara kanat'; kg.position.set(Math.sin(a) * R, SH.kanatY.v, Math.cos(a) * R); kg.rotation.y = a - Math.PI / 2;
    const ic = new THREE.Group(); kg.add(ic);
    const en = SH.kanatEn.v, bo = SH.kanatBoy.v, th = 0.42, par = [];
    for (const yy of [-bo / 2, bo / 2]) par.push({ p: [en / 2 + 0.2, yy, 0], b: [en + 0.4, 0.14, th] });
    for (const xx of [0.0, en + 0.4]) par.push({ p: [xx, 0, 0], b: [0.14, bo, th] });
    for (let j = 1; j < 6; j++) par.push({ p: [en / 2 + 0.2, -bo / 2 + j * bo / 6, 0], b: [en + 0.4, 0.07, th] });
    for (let j = 1; j < 5; j++) par.push({ p: [j * (en + 0.4) / 5, 0, 0], b: [0.07, bo, th] });
    const im = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), koyu, par.length);
    par.forEach((e, k) => { m.compose(new THREE.Vector3(...e.p), new THREE.Quaternion(), new THREE.Vector3(...e.b)); im.setMatrixAt(k, m); }); ic.add(im);
    const mil = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.9, 12), cizgi); mil.rotation.x = Math.PI / 2; mil.position.set(0.1, 0, 0); ic.add(mil);
    grup.add(kg); kanatlar.push(ic);
  }
  grup.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  function ayarla(d) { for (const k of kanatlar) k.rotation.z = d.kanatAci; }
  return { grup, ayarla, kanatlar, basit };
}
