/* kafes.mjs — GERÇEK ROKETLER 3B: çubuk kafes üreteçleri (kule, kiriş, merdiven, korkuluk, kablo) — rampa ve Starship kulesi için ortak (2026-12-05).
 * Kafes kiriş çubukları iki nokta çiftidir ([[x,y,z],[x,y,z]]); çiftler malzemeye göre tek InstancedMesh'e yazılır (cubukKafes), böylece
 * 120 m'lik bir kule 3–4 çizim çağrısıdır. Boyutlar çağıranın seçimidir (gösterim); kaynaklı ölçüler çağıran modülde etiketlenir. */
import { cubukKafes } from './parca.mjs';

/** Kare kesitli kafes kule: dört akor, her katta halka ve yüz başına X çaprazı; her `ic` katta iç yatay çapraz. Döner { akor, kiris, kat[] }. */
export function kuleCiftleri({ en = 12, derin = en, boy = 100, kat = 4, taper = 0, y0 = 0, icCapraz = 2, tek = false, merkez = [0, 0] } = {}) {
  const akor = [], kiris = [], katlar = [], n = Math.max(1, Math.round(boy / kat));
  const yarim = (y) => { const k = 1 - taper * (y - y0) / boy; return [en / 2 * k, derin / 2 * k]; };
  const K = (y) => { const [a, b] = yarim(y); return [[-a, -b], [a, -b], [a, b], [-a, b]].map(([x, z]) => [x + merkez[0], z + merkez[1]]); };
  for (let i = 0; i < n; i++) {
    const ya = y0 + i * boy / n, yb = y0 + (i + 1) * boy / n, A = K(ya), B = K(yb);
    for (let k = 0; k < 4; k++) {
      const k2 = (k + 1) % 4;
      akor.push([[A[k][0], ya, A[k][1]], [B[k][0], yb, B[k][1]]]);
      kiris.push([[B[k][0], yb, B[k][1]], [B[k2][0], yb, B[k2][1]]]);
      if (tek) kiris.push([[A[k][0], ya, A[k][1]], [B[k2][0], yb, B[k2][1]]]);
      else kiris.push([[A[k][0], ya, A[k][1]], [B[k2][0], yb, B[k2][1]]], [[A[k2][0], ya, A[k2][1]], [B[k][0], yb, B[k][1]]]);
    }
    if (i === 0) for (let k = 0; k < 4; k++) kiris.push([[A[k][0], ya, A[k][1]], [A[(k + 1) % 4][0], ya, A[(k + 1) % 4][1]]]);
    if (icCapraz && i % icCapraz === 0) { kiris.push([[B[0][0], yb, B[0][1]], [B[2][0], yb, B[2][1]]], [[B[1][0], yb, B[1][1]], [B[3][0], yb, B[3][1]]]); }
    katlar.push({ y: yb, yarim: yarim(yb) });
  }
  return { akor, kiris, katlar };
}

/** Kafes kiriş a→b: kare kesit (genişlik w, yükseklik h; yukarı = +Y), her `adim` m'de çapraz. Döner { akor, kiris } çiftleri (yerel). */
export function kirisCiftleri(a, b, { w = 2, h = 2, adim = 2.2, ust = true } = {}) {
  const A = new Float64Array(a), B = new Float64Array(b), d = [B[0] - A[0], B[1] - A[1], B[2] - A[2]], L = Math.hypot(...d) || 1, u = d.map(x => x / L);
  let v = [0, 1, 0]; if (Math.abs(u[1]) > 0.95) v = [1, 0, 0];
  let s = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; const sl = Math.hypot(...s); s = s.map(x => x / sl);
  v = [s[1] * u[2] - s[2] * u[1], s[2] * u[0] - s[0] * u[2], s[0] * u[1] - s[1] * u[0]];
  const n = Math.max(1, Math.round(L / adim)), akor = [], kiris = [];
  const P = (t, i) => { const [sx, sy] = [[-1, -1], [1, -1], [1, 1], [-1, 1]][i], ay = ust || sy < 0 ? sy : sy;
    return [A[0] + d[0] * t + s[0] * sx * w / 2 + v[0] * ay * h / 2, A[1] + d[1] * t + s[1] * sx * w / 2 + v[1] * ay * h / 2, A[2] + d[2] * t + s[2] * sx * w / 2 + v[2] * ay * h / 2]; };
  for (let j = 0; j < n; j++) {
    const t0 = j / n, t1 = (j + 1) / n;
    for (let k = 0; k < 4; k++) { const k2 = (k + 1) % 4; akor.push([P(t0, k), P(t1, k)]); kiris.push([P(t1, k), P(t1, k2)], j % 2 ? [P(t0, k), P(t1, k2)] : [P(t1, k), P(t0, k2)]); }
  }
  for (let k = 0; k < 4; k++) kiris.push([P(0, k), P(0, (k + 1) % 4)]);
  return { akor, kiris };
}

/** Çiftleri iki yarıçapla malzemeye göre InstancedMesh'e çevirir; Group döner. */
export function kafesKur(THREE, ad, takimlar) {
  const g = new THREE.Group(); g.name = ad;
  for (const t of takimlar) if (t.ciftler.length) { const m = cubukKafes(THREE, t.ciftler, t.r, t.malz, t.radyal ?? 5); m.userData.source = `${ad}: ${t.ad ?? 'kafes'} (${t.ciftler.length} çubuk)`; g.add(m); }
  return g;
}

/** Kat döşemeleri: ızgara saç (ince kutu) örnekleri. levha: [{ merkez:[x,y,z], boyut:[w,t,d] }] → tek InstancedMesh. */
export function levhalar(THREE, liste, malz) {
  const im = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), malz, Math.max(1, liste.length)), m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3(), e = new THREE.Euler();
  liste.forEach((l, i) => { q.setFromEuler(e.set(0, l.don ?? 0, l.egim ?? 0)); m.compose(p.set(...l.merkez), q, s.set(...l.boyut)); im.setMatrixAt(i, m); });
  im.count = liste.length; im.castShadow = im.receiveShadow = true; im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere(); return im;
}

/** Korkuluk: iki sıra yatay boru + dikme; yol [[x,z], …] çokgeni, y tabanı. Döner çiftler (ince çubuk). */
export function korkulukCiftleri(yol, y, { yuk = 1.1, dikme = 2.2, kapali = false } = {}) {
  const c = [];
  const seg = kapali ? yol.length : yol.length - 1;
  for (let i = 0; i < seg; i++) {
    const a = yol[i], b = yol[(i + 1) % yol.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.round(L / dikme));
    c.push([[a[0], y + yuk, a[1]], [b[0], y + yuk, b[1]]], [[a[0], y + yuk * 0.5, a[1]], [b[0], y + yuk * 0.5, b[1]]]);
    for (let j = 0; j <= n; j++) { const t = j / n; c.push([[a[0] + (b[0] - a[0]) * t, y, a[1] + (b[1] - a[1]) * t], [a[0] + (b[0] - a[0]) * t, y + yuk, a[1] + (b[1] - a[1]) * t]]); }
  }
  return c;
}

/** Zikzak merdiven (bir yüzde): kule yüzü boyunca x konumunda, z1→z2 arası; her kat arası bir kol. Döner { ciftler (dikmeler), basamak levhaları }. */
export function merdivenKafes({ x, z0, z1, y0, y1, kolBoy = 3.6 }) {
  const ciftler = [], lev = [], n = Math.max(1, Math.round((y1 - y0) / kolBoy));
  for (let i = 0; i < n; i++) {
    const ya = y0 + i * (y1 - y0) / n, yb = y0 + (i + 1) * (y1 - y0) / n, ters = i % 2, za = ters ? z1 : z0, zb = ters ? z0 : z1;
    for (const dx of [-0.45, 0.45]) ciftler.push([[x + dx, ya, za], [x + dx, yb, zb]]);
    const adet = 9; for (let j = 0; j < adet; j++) { const t = (j + 0.5) / adet; lev.push({ merkez: [x, ya + (yb - ya) * t, za + (zb - za) * t], boyut: [0.95, 0.06, 0.34] }); }
  }
  return { ciftler, lev };
}

/** Sarkan kablo: iki uç, sarkma, boru yarıçapı → Mesh (TubeGeometry). */
export function kablo(THREE, a, b, { sark = 1, r = 0.06, malz, seg = 14 } = {}) {
  const pts = []; for (let i = 0; i <= seg; i++) { const t = i / seg; pts.push(new THREE.Vector3(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - sark * 4 * t * (1 - t), a[2] + (b[2] - a[2]) * t)); }
  const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), seg * 2, r, 6, false), malz); m.castShadow = true; return m;
}
