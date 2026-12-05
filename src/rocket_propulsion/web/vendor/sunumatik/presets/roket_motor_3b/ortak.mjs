/* ortak.mjs — bölüm modüllerinin paylaştığı küçük yardımcılar (roket_parca_3b/ortak.mjs kopyası, 2026-12-05): çerçeveleme, ışıklar, etiket çapası, sayı biçimi. */
import { ondalik } from '../roket_motor_ortak/renk.mjs';
export { ondalik };

/** Nesnenin dünya sınır küresi → kamera çekimi. yon: bakış yönü (hedeften kameraya), pay: kenar boşluğu çarpanı. */
export function cerceve(THREE, nesne, { yon = [0.62, 0.34, 1], pay = 1.25, fov = 32, kaydir = [0, 0, 0], sagPay = 0.08 } = {}) {
  nesne.updateWorldMatrix(true, true);
  const kutu = new THREE.Box3();
  nesne.traverseVisible(o => { if ((o.isMesh) && !o.userData.kesitKapagi && !o.userData.akis && o.geometry) { o.geometry.computeBoundingBox?.(); const b = o.geometry.boundingBox; if (b && Number.isFinite(b.min.x)) { if (o.isInstancedMesh) { const m = new THREE.Matrix4(); for (let i = 0; i < o.count; i++) { o.getMatrixAt(i, m); kutu.union(b.clone().applyMatrix4(m).applyMatrix4(o.matrixWorld)); } } else kutu.union(b.clone().applyMatrix4(o.matrixWorld)); } } });
  const m = kutu.getCenter(new THREE.Vector3()), r = kutu.getSize(new THREE.Vector3()).length() / 2;
  const d = r / Math.sin(fov / 2 * Math.PI / 180) * pay, v = new THREE.Vector3(...yon).normalize();
  /* panelin sol kenarına doğru hafif kaydırma: başlık bloğu sol üstte olduğu için nesne biraz sağda dursun */
  const sag = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), v).normalize().multiplyScalar(-r * sagPay);
  const h = m.clone().add(new THREE.Vector3(...kaydir).multiplyScalar(r)).add(sag);
  return { hedef: h.toArray(), konum: h.clone().addScaledVector(v, d).toArray(), merkez: m, r, kutu };
}
/** Adlı ışık seti: kesit içine dolgu ve arka kenar ışığı (stüdyo yumuşak kutusu). Bölüm grubuna eklenir. */
export function isiklar(THREE, grup, { merkez = [0, 0, 0], r = 0.5, guc = 1 } = {}) {
  const dol = new THREE.PointLight(0xfff4e6, 0.5 * guc * r * r * 4, r * 8, 2); dol.position.set(merkez[0] + r * 0.6, merkez[1] + r * 0.9, merkez[2] + r * 2.2);
  dol.userData.source = 'kesit dolgu ışığı: kamera tarafında stüdyo yumuşak kutusu (kesitin iç yüzleri okunsun)';
  const ark = new THREE.SpotLight(0xcfe0ff, 3.5 * guc * r * r * 4, r * 10, 0.6, 0.5, 2); ark.position.set(merkez[0] - r * 2, merkez[1] + r * 2.4, merkez[2] - r * 2.5); ark.target.position.set(...merkez);
  ark.userData.source = 'arka üst kenar ışığı: soğuk stüdyo kutusu (silüeti fondan ayırır)';
  grup.add(dol, ark, ark.target);
  return { dol, ark };
}
/** Etiket tanımı: çapa parça-yerel noktadan dünyaya. */
export function etiket(ad, nesne, yerel = [0, 0, 0], alt = null, ek = {}) {
  return { ad, alt, ...ek, nokta: (v) => { v.set(...yerel); nesne.localToWorld(v); return v; } };
}
export const yuzde = (x, d = 0) => `${ondalik(x * 100, d)}%`;
export const mpa = (p, d = 2) => `${ondalik(p / 1e6, d)} MPa`;
export const kgs = (m, d = 2) => `${ondalik(m, d)} kg/s`;
/** Nesneyi tabanı zemine (y = taban) değecek, merkezi x = z = 0 olacak şekilde konumlar; yükseklik döner. */
export function zemineOtur(THREE, nesne, taban = 0.02) {
  nesne.updateWorldMatrix(true, true);
  const k = new THREE.Box3().setFromObject(nesne, true), c = k.getCenter(new THREE.Vector3());
  nesne.position.x -= c.x; nesne.position.z -= c.z; nesne.position.y += taban - k.min.y;
  return k.max.y - k.min.y;
}
/** Plüm rejimi (plumDurumu.tur → panel metni). */
export const REJIM = { az: 'az genleşmiş', asiri: 'aşırı genleşmiş', uyumlu: 'uyumlu', ayrik: 'lülede akış ayrılmış', vakum: 'vakum' };
/** Görünmez çerçeve vekili: cerceve() plüm örgüsünü (akis) saymaz; bu kutu çekimi çıkıştan boy kadar aşağı uzatır. */
export function plumVekili(THREE, cikis, boy, r) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(2 * r, boy, 2 * r), new THREE.MeshBasicMaterial({ visible: false }));
  m.position.y = -boy / 2; m.userData.source = 'çerçeve vekili (görünmez): çekim plümün ilk şok hücresine dek uzansın'; cikis.add(m);
  return m;
}
