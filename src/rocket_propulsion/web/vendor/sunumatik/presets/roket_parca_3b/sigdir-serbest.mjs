/* sigdir-serbest.mjs — kamerayı, verilen dünya noktalarını sahnenin SERBEST dikdörtgenine (başlık bloğunun altı, yanlarda etiket
 * sütunu payı) sığdıracak biçimde kurar. Desen bolum-turbopompa.mjs sigdirSerbest ile aynı (piksel uzayında yineleme);
 * burada gimbal, vana ve sistem bölümleri kullanır. Tarayıcı dışında (document yok) yedek olarak null döner. */
export function sigdirSerbest(THREE, { P, yon, merkez, fov = 32, yanPay = 0.18, kenar = [] }) {
  if (typeof document === 'undefined') return null;
  const kap = document.getElementById('r3-sahne'), blok = kap?.querySelector('.r3-baslik-blok');
  const W = kap?.clientWidth || 1200, H = kap?.clientHeight || 700, kr = kap?.getBoundingClientRect(), br = blok?.getBoundingClientRect();
  const bas = br && kr ? { sag: br.right - kr.left + 10, alt: br.bottom - kr.top + 10 } : { sag: 0, alt: 0 };
  const F = { x0: W * yanPay, x1: W * (1 - yanPay), y0: bas.alt + 8, y1: H - 40 };
  const cam = new THREE.PerspectiveCamera(fov, W / H, 0.01, 100), v = new THREE.Vector3(...yon).normalize();
  const hedef = merkez.clone(); let d = new THREE.Box3().setFromPoints(P).getSize(new THREE.Vector3()).length() / 2 / Math.sin(fov / 2 * Math.PI / 180) * 1.1;
  const koy = () => { cam.position.copy(hedef).addScaledVector(v, d); cam.up.set(0, 1, 0); cam.lookAt(hedef); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); };
  const px = (p) => { const q = p.clone().project(cam); return { x: (q.x + 1) / 2 * W, y: (1 - q.y) / 2 * H }; };
  const kutu = (N) => { let a = 1e9, b = -1e9, c = 1e9, e = -1e9; for (const p of N) { const q = px(p); a = Math.min(a, q.x); b = Math.max(b, q.x); c = Math.min(c, q.y); e = Math.max(e, q.y); } return { x0: a, x1: b, y0: c, y1: e }; };
  const kaydir = (dx, dy) => { koy(); const r = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0), u = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1), k = 2 * d * Math.tan(fov / 2 * Math.PI / 180) / H; hedef.addScaledVector(r, -dx * k).addScaledVector(u, dy * k); };
  for (let it = 0; it < 14; it++) {
    koy(); const b = kutu(P), s = Math.min((F.x1 - F.x0) / (b.x1 - b.x0), (F.y1 - F.y0) / (b.y1 - b.y0)) * 0.97;
    d /= s; koy(); const b2 = kutu(P);
    kaydir((F.x0 + F.x1) / 2 - (b2.x0 + b2.x1) / 2, (F.y0 + F.y1) / 2 - (b2.y0 + b2.y1) / 2);
  }
  const carpar = () => kenar.some(p => { const q = px(p); return q.x < bas.sag && q.y < bas.alt; });
  for (let n = 0; n < 60 && (koy(), carpar()); n++) d *= 1.03;
  koy();
  return { hedef: hedef.clone(), konum: cam.position.clone() };
}
export const kutuKoseleri = (THREE, k) => { const n = []; for (const x of [k.min.x, k.max.x]) for (const y of [k.min.y, k.max.y]) for (const z of [k.min.z, k.max.z]) n.push(new THREE.Vector3(x, y, z)); return n; };
