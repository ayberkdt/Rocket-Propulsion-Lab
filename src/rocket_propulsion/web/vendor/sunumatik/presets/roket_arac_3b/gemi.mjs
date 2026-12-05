/* gemi.mjs — GERÇEK ROKETLER 3B: dron gemisi ("Of Course I Still Love You" sınıfı) + octagrabber robotu + iniş canlandırması (2026-12-05).
 *
 * Kaynaklı: gemi boyu 91 m (300 ft), güverte genişliği 52 m (170 ft), gövde derinliği 6,0 m (19,8 ft), dört azimut itici (300 hp, 1,0 m ağızlı),
 * OCISLY patlama duvarı taşır, octagrabber 2017'de OCISLY'de kullanıldı: inen roketin altına girip dış tutma kelepçelerini kavrar
 * (Wikipedia, "Autonomous spaceport drone ship", erişim 2026-12-05). Octagrabber ve patlama duvarı ölçüsü, konteyner yığını, direkler,
 * dalga genliği GÖSTERİMDİR. Yazı, logo ve bayrak yoktur (yalnız geometrik iniş hedefi: halkalar ve çarpı).
 * Saf canlandırma: gemiHareket(g), octagrabberDurum(g) görev saatinin saf fonksiyonudur; güverteye değen roket gemiyle birlikte sallanır. */
import { boyaDokusu, tohumlu, cubukKafes } from './parca.mjs';
import { kirisCiftleri, kafesKur, levhalar } from './kafes.mjs';

export const GEMI_KAYNAK = Object.freeze({ W_ASDS: { ad: 'Wikipedia, "Autonomous spaceport drone ship"', url: 'https://en.wikipedia.org/wiki/Autonomous_spaceport_drone_ship' } });
const sm = (a, b, x) => { const u = Math.min(1, Math.max(0, (x - a) / (b - a))); return u * u * (3 - 2 * u); };

/** Gemi hareketi (m, rad): kabarma + yalpa (z ekseni) + baş-kıç vurma (x ekseni). Gösterim genlikleri; g görev saniyesi. */
export function gemiHareket(g) {
  return { y: 0.2 * Math.sin(0.9 * g) + 0.08 * Math.sin(1.7 * g + 1), yalpa: 0.0095 * Math.sin(0.7 * g + 0.3), vurma: 0.006 * Math.sin(0.55 * g) };
}
/** Octagrabber: iniş zamanından (tInis) sonra güvertede roketin altına kayar (s: 0 park → 1 merkez), sonra kıskaçlar kapanır (k: 0 → 1). */
export function octagrabberDurum(g, tInis) {
  return { s: sm(tInis + 1.0, tInis + 3.6, g), k: sm(tInis + 3.6, tInis + 5.0, g) };
}

export function gemiKur(THREE, M, { gemiEn = 52, gemiBoy = 91 } = {}) {
  const grup = new THREE.Group(); grup.name = 'dron gemisi';
  const S = (o) => new THREE.MeshStandardMaterial(o);
  /* güverte dokusu: kaymaz plaka, dikiş ızgarası, iniş hedefi (halkalar + çarpı), iniş kurumu ve ısı izi */
  const boya = boyaDokusu(THREE, { en: 1024, boy: 1024, taban: '#3a3c3e', kir: 1, pur: 0.8, tohum: 17, cizgiler: { yatay: [0.2, 0.4, 0.6, 0.8], dikey: 8, renk: 'rgba(0,0,0,0.3)', kalin: 2 } });
  const g = boya.map.image.getContext('2d');
  g.strokeStyle = 'rgba(232,232,226,0.85)'; g.lineWidth = 18; g.beginPath(); g.arc(512, 512, 300, 0, 7); g.stroke();
  g.lineWidth = 10; g.beginPath(); g.arc(512, 512, 120, 0, 7); g.stroke();
  g.lineWidth = 26; g.beginPath(); g.moveTo(512 - 118, 512 - 118); g.lineTo(512 + 118, 512 + 118); g.moveTo(512 + 118, 512 - 118); g.lineTo(512 - 118, 512 + 118); g.stroke();
  g.fillStyle = 'rgba(0,0,0,0.16)'; for (let i = 1; i < 16; i++) { g.fillRect(i * 64, 0, 2, 1024); g.fillRect(0, i * 64, 1024, 2); }
  const yanik = g.createRadialGradient(512, 512, 10, 512, 512, 300); yanik.addColorStop(0, 'rgba(12,10,8,0.85)'); yanik.addColorStop(0.45, 'rgba(18,15,12,0.55)'); yanik.addColorStop(1, 'rgba(18,15,12,0)');
  g.fillStyle = yanik; g.fillRect(0, 0, 1024, 1024);
  const isi = g.createRadialGradient(512, 512, 120, 512, 512, 220); isi.addColorStop(0, 'rgba(70,60,90,0)'); isi.addColorStop(0.5, 'rgba(92,70,58,0.28)'); isi.addColorStop(1, 'rgba(60,70,100,0)');
  g.fillStyle = isi; g.fillRect(0, 0, 1024, 1024);
  { const R = tohumlu(91); for (let i = 0; i < 70; i++) { const f = R() * 6.283, d = 140 + R() * 330, x = 512 + Math.cos(f) * d, y = 512 + Math.sin(f) * d, s = 12 + R() * 60; const l = g.createRadialGradient(x, y, 0, x, y, s); l.addColorStop(0, `rgba(14,12,10,${0.2 + R() * 0.35})`); l.addColorStop(1, 'rgba(14,12,10,0)'); g.fillStyle = l; g.fillRect(x - s, y - s, s * 2, s * 2); } }
  boya.map.needsUpdate = true;
  const guverteM = new THREE.MeshStandardMaterial({ map: boya.map, roughnessMap: boya.rough, normalMap: boya.normal, roughness: 1, metalness: 0.3 });
  const govdeM = S({ color: 0x24282c, roughness: 0.75, metalness: 0.4 }), sariM = S({ color: 0x8a7a3a, roughness: 0.7, metalness: 0.3 });
  const beyazM = S({ color: 0xcfcdc4, roughness: 0.55, metalness: 0.2 }), koyuM = S({ color: 0x15171a, roughness: 0.75, metalness: 0.6 }), korM = S({ color: 0xb8b2a0, roughness: 0.6, metalness: 0.5 });
  const govde = new THREE.Mesh(new THREE.BoxGeometry(gemiEn, 6, gemiBoy), [govdeM, govdeM, guverteM, govdeM, govdeM, govdeM]);
  govde.position.y = -3; govde.castShadow = true; govde.receiveShadow = true; grup.add(govde);
  /* patlama duvarları: uç kenarlarda kalın duvar + dikey takviye kaburgaları (tek InstancedMesh) */
  const kab = [];
  for (const sg of [-1, 1]) {
    const d = new THREE.Mesh(new THREE.BoxGeometry(gemiEn, 4.6, 2.4), govdeM); d.position.set(0, 2.3, sg * (gemiBoy / 2 - 1.2)); d.castShadow = d.receiveShadow = true; grup.add(d);
    for (let i = 0; i < 17; i++) kab.push({ merkez: [-gemiEn / 2 + 1.5 + i * (gemiEn - 3) / 16, 2.3, sg * (gemiBoy / 2 - 2.55)], boyut: [0.5, 4.3, 0.3] });
    const ust = new THREE.Mesh(new THREE.BoxGeometry(gemiEn, 0.35, 2.9), korM); ust.position.set(0, 4.75, sg * (gemiBoy / 2 - 1.25)); grup.add(ust);
  }
  grup.add(levhalar(THREE, kab, S({ color: 0x4a4e52, roughness: 0.7, metalness: 0.5 })));
  /* azimut itici bloklar: gövde yanında kutu + su altı pervane kanalı (halka) + güvertede sarı kapak + havalandırma ızgarası */
  const izgara = [], kanal = [];
  for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const px = x * (gemiEn / 2 + 2.4), pz = z * gemiBoy * 0.36;
    const b = new THREE.Mesh(new THREE.BoxGeometry(5, 5.2, 7), govdeM); b.position.set(px, -2.6, pz); b.castShadow = b.receiveShadow = true; grup.add(b);
    const k = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.4, 4.2), sariM); k.position.set(px, 1.2, pz); k.castShadow = true; grup.add(k);
    for (let i = 0; i < 5; i++) izgara.push({ merkez: [px + x * 1.62, 1.4, pz + (i - 2) * 0.7], boyut: [0.05, 1.5, 0.12] });
    const t = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 4, 16), govdeM); t.position.set(px, -5.5, pz); grup.add(t);
    const tor = new THREE.Mesh(new THREE.TorusGeometry(1.9, 0.28, 8, 24), koyuM); tor.rotation.x = Math.PI / 2; tor.position.set(px, -7.2, pz); kanal.push(tor); grup.add(tor);
  }
  grup.add(levhalar(THREE, izgara, koyuM));
  /* korkuluk: uzun kenarlar boyunca direk + iki boru */
  const kor = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), korM, 2 * 46 + 4); let ki = 0; const mx = new THREE.Matrix4();
  for (const s of [-1, 1]) {
    for (let i = 0; i < 46; i++) { const z = -gemiBoy / 2 + 3.5 + i * (gemiBoy - 7) / 45; mx.compose(new THREE.Vector3(s * (gemiEn / 2 - 0.3), 0.55, z), new THREE.Quaternion(), new THREE.Vector3(0.08, 1.1, 0.08)); kor.setMatrixAt(ki++, mx); }
    for (const y of [0.6, 1.1]) { mx.compose(new THREE.Vector3(s * (gemiEn / 2 - 0.3), y, 0), new THREE.Quaternion(), new THREE.Vector3(0.07, 0.07, gemiBoy - 7)); kor.setMatrixAt(ki++, mx); }
  }
  kor.count = ki; kor.castShadow = true; grup.add(kor);
  /* konteyner yığını (kıç uç) ve ekipman: renkli, instanceColor ile */
  const kon = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), S({ color: 0xffffff, roughness: 0.7, metalness: 0.35 }), 14), R = tohumlu(33), q0 = new THREE.Quaternion(), tonlar = [0x6b7279, 0x4c6a85, 0x8b5a3c, 0xc9c6bb, 0x5a6b55, 0x7d7f83];
  let n = 0; const c = new THREE.Color();
  for (let kat = 0; kat < 2; kat++) for (let i = 0; i < 7; i++) { if (kat === 1 && i % 3 === 2) continue; mx.compose(new THREE.Vector3(-gemiEn / 2 + 5 + i * 2.7, 1.3 + kat * 2.6, gemiBoy / 2 - 7), q0, new THREE.Vector3(2.5, 2.5, 6.1)); kon.setMatrixAt(n, mx); kon.setColorAt(n++, c.setHex(tonlar[Math.floor(R() * tonlar.length)])); }
  kon.count = n; kon.castShadow = kon.receiveShadow = true; grup.add(kon);
  const tankM = S({ color: 0xc8c5bc, roughness: 0.55, metalness: 0.3 });
  for (const [x, z] of [[14, gemiBoy / 2 - 6], [19, gemiBoy / 2 - 6]]) { const t = new THREE.Mesh(new THREE.CylinderGeometry(1.7, 1.7, 3.4, 20), tankM); t.position.set(x, 1.7, z); t.castShadow = true; grup.add(t); }
  const bit = []; for (let i = 0; i < 8; i++) { const sg = i < 4 ? -1 : 1, z = -gemiBoy / 2 + 12 + (i % 4) * 22; bit.push([[sg * (gemiEn / 2 - 1.6), 0, z], [sg * (gemiEn / 2 - 1.6), 0.7, z]]); }
  grup.add(cubukKafes(THREE, bit, 0.28, koyuM, 8));
  const direkler = []; for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) direkler.push([[x * (gemiEn / 2 - 2), 0, z * (gemiBoy / 2 - 6)], [x * (gemiEn / 2 - 2), 9, z * (gemiBoy / 2 - 6)]]);
  grup.add(cubukKafes(THREE, direkler, 0.12, korM, 6));
  /* octagrabber: alçak sekizgen gövde, dört tekerlek, dört kıskaç kolu (k ile kalkıp kelepçeye kapanır) */
  const octa = new THREE.Group(); octa.name = 'octagrabber';
  const og = new THREE.Mesh(new THREE.CylinderGeometry(2.1, 2.3, 0.5, 8), koyuM); og.rotation.y = Math.PI / 8; og.position.y = 0.55; octa.add(og);
  const ust = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.7, 0.18, 8), sariM); ust.rotation.y = Math.PI / 8; ust.position.y = 0.88; octa.add(ust);
  const tek = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.34, 0.34, 0.32, 16), S({ color: 0x0c0d0e, roughness: 0.9 }), 4);
  [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([x, z], i) => { const m = new THREE.Matrix4().compose(new THREE.Vector3(x * 1.6, 0.34, z * 1.8), new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.PI / 2, 0, 0)), new THREE.Vector3(1, 1, 1)); tek.setMatrixAt(i, m); });
  octa.add(tek);
  const kollar = [];
  for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4, p = new THREE.Group(); p.position.set(Math.sin(a) * 1.9, 0.9, Math.cos(a) * 1.9); p.rotation.y = a; const kol = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.9, 0.6), korM); kol.position.set(0, 0.45, 0.3); p.add(kol); octa.add(p); kollar.push(p); }
  octa.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  grup.add(octa);
  /* ayarla(gorevSaati, tInis, contact): gemi hareketi dışarıdan (üst grup) uygulanır; burada yalnız octagrabber */
  function ayarla(gs, tInis) {
    const o = octagrabberDurum(gs, tInis);
    octa.position.set(-21 * (1 - o.s), 0, 7.5 * (1 - o.s)); octa.rotation.y = 0.5 * (1 - o.s);
    for (const p of kollar) p.rotation.x = -0.9 * (1 - o.k);   // kıskaç kolları kalkık → kelepçeye kapanır
    octa.visible = gs > tInis - 40;
  }
  return { grup, octa, ayarla };
}
