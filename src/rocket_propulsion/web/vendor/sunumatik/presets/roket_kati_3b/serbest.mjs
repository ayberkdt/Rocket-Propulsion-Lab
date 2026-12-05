/* serbest.mjs — modeli SERBEST DİKDÖRTGENE sığdıran kamera (roket_parca_3b/bolum-turbopompa.mjs sigdirSerbest deseninden uyarlandı; orası değiştirilmedi).
 * Serbest dikdörtgen DOM'dan ölçülür: tuval, başlık bloğunun (.r3-baslik-blok) altından tuvalin altına; sol ve sağ etiket sütunları için pay ayrılır.
 * P: modelin yüzey örnekleri (dünya noktaları, hepsi dikdörtgende kalır). Piksel uzayında yineleme: ölçekle, ortala. */
export function sigdirSerbest(THREE, { P, yon, merkez, sol = 0, sag = 0, fov = 32 }) {
  const kap = document.getElementById('r3-sahne'), blok = kap?.querySelector('.r3-baslik-blok');
  const W = kap?.clientWidth || 1200, H = kap?.clientHeight || 700, kr = kap?.getBoundingClientRect(), br = blok?.getBoundingClientRect();
  const altBas = br && kr ? br.bottom - kr.top + 10 : 0;
  const F = { x0: 12 + sol, x1: W - 12 - sag, y0: altBas + 6, y1: H - 50 };
  const cam = new THREE.PerspectiveCamera(fov, W / H, 0.01, 200), v = new THREE.Vector3(...yon).normalize();
  const hedef = merkez.clone();
  let d = new THREE.Box3().setFromPoints(P).getSize(new THREE.Vector3()).length() / 2 / Math.sin(fov / 2 * Math.PI / 180) * 1.1;
  const koy = () => { cam.position.copy(hedef).addScaledVector(v, d); cam.up.set(0, 1, 0); cam.lookAt(hedef); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); };
  const px = (p) => { const q = p.clone().project(cam); return { x: (q.x + 1) / 2 * W, y: (1 - q.y) / 2 * H }; };
  const kutu = () => { let a = 1e9, b = -1e9, c = 1e9, e = -1e9; for (const p of P) { const q = px(p); a = Math.min(a, q.x); b = Math.max(b, q.x); c = Math.min(c, q.y); e = Math.max(e, q.y); } return { x0: a, x1: b, y0: c, y1: e }; };
  const kaydir = (dx, dy) => {
    koy(); const r = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0), u = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1), k = 2 * d * Math.tan(fov / 2 * Math.PI / 180) / H;
    hedef.addScaledVector(r, -dx * k).addScaledVector(u, dy * k);
  };
  for (let it = 0; it < 16; it++) {
    koy(); const b = kutu(), s = Math.min((F.x1 - F.x0) / (b.x1 - b.x0), (F.y1 - F.y0) / (b.y1 - b.y0)) * 0.97;
    d /= s; koy(); const b2 = kutu();
    kaydir((F.x0 + F.x1) / 2 - (b2.x0 + b2.x1) / 2, (F.y0 + F.y1) / 2 - (b2.y0 + b2.y1) / 2);
  }
  koy();
  return { hedef: hedef.clone(), konum: cam.position.clone() };
}
/** Grafik panelli bölüm çekimi: cerceve() çıktısının kutusunu, sol etiket sütunu ile sağ alttaki sahne içi grafik paneli (grafik.mjs,
 *  genişlik min(540, 0,46·W) + 20 px kenar) arasındaki serbest dikdörtgene sığdırır; model panelin altında kalmaz. */
export function panelliCekim(THREE, c, { yon, sol = 270, panelPx = 540 }) {
  const W = document.getElementById('r3-sahne')?.clientWidth || 1200, sag = Math.min(panelPx, W * 0.46) + 20 + 16, k = c.kutu, P = [];
  for (const x of [k.min.x, k.max.x]) for (const y of [k.min.y, k.max.y]) for (const z of [k.min.z, k.max.z]) P.push(new THREE.Vector3(x, y, z));
  const g = sigdirSerbest(THREE, { P, yon, merkez: c.merkez, sol, sag });
  return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), kutu: c.kutu };
}
/** Kutu köşeleri + yüzey ızgarası (dünya): yerel kutu → nesne.localToWorld. */
export function kutuOrnek(THREE, nesne, [x0, x1, y0, y1, z0, z1], n = 3) {
  const o = [];
  for (let i = 0; i <= n; i++) for (let j = 0; j <= n; j++) for (let k = 0; k <= n; k++) o.push(nesne.localToWorld(new THREE.Vector3(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, z0 + (z1 - z0) * k / n)));
  return o;
}
