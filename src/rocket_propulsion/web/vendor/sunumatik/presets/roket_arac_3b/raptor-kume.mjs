/* raptor-kume.mjs — GERÇEK ROKETLER 3B: Super Heavy'nin 33 Raptor'u, roket_3b_ortak/parca/raptor.mjs (kurRaptor) ayrıntılı modeliyle.
 *
 * Yöntem: kurRaptor(detay 'dusuk', birlestir) TEK şablon olarak bir kez kurulur (≈ 27 ağ, ≈ 213 b üçgen: ön yakıcılar, iki turbopompa,
 * vanalar, gimbal, enjektör kubbesi, rejeneratif lüle, boru ve kablolar). Ağlar ornekle() ile 33 yere çoğaltılır: çizim çağrısı ≈ 27 (33 × 27 değil).
 * LOD (kamera uzaklığı, her karede): kameraya ESIK metreden yakın en çok KMAX motor ayrıntılı çizilir; ötekiler starship.mjs'in basit çan + boğazıdır
 * ('raptor:çanlar', ayrıntıya geçen motorlar basit gruptan çıkarılır: örnek sırası sıkıştırılır). Gölge: ayrıntılı örnekler gölge düşürmez;
 * 33 basit çan renksiz-derinliksiz bir vekil olarak gölge düşürür (ayrıntılı geometrinin gölge geçişi ≈ 7 M üçgen olurdu).
 * Gimbal: iç 13 motor (merkez + orta) araç yalpasına karşı döner (3 × eğim, en çok ±0,15 rad ≈ ±8,6°; kaynak ±15°); dış 20 sabit.
 * Dönüş ekseni gimbal çatalının altında (gimbal çapının yarısı); matris dönüşü motorun tamamını sert gövde kabul eder (eyleyici uzaması yok).
 * Ölçek RAPTOR.olcek (starship.mjs): yerleşim çakışmasın diye ayrıntılı motor 0,875 ile küçültülür; gerekçe starship.mjs başlığında.
 * Raptor ışıkları (PointLight) kullanılmaz: şablon sahneye eklenmez, yalnız ağları okunur (ışık sayısı değişmez). */
import { kurRaptor } from '../roket_3b_ortak/parca/index.mjs';
import { ornekle } from './ornekle.mjs';
import { RAPTOR, RAPTOR_YER, raptorYaw } from './starship.mjs';

/* Basit çan, motor matrisinin (ölçek s'li) içinde: motor matrisi S(s) içerir, bu yüzden basit çana yalnız çıkışa uyum oranı kalır:
   yarıçap RAPTOR.re / 0,51 (basit çan çıkış yarıçapı), boy −RAPTOR.cikisY / 1,7 (basit çan boyu). Çan tepesi gimbal tepesindedir. */
const BASIT_XZ = RAPTOR.re.v / 0.51, BASIT_Y = -RAPTOR.cikisY.v / 1.7;
export function raptorKume(THREE, M, sh, { kmax = 33, esik = 38 } = {}) {
  const sab = kurRaptor(THREE, M, { detay: 'dusuk', birlestir: true });
  const re = sab.userData.motor.re, cy = sab.userData.baglanti.cikis[1];
  if (Math.abs(re - RAPTOR.re.v) > 1e-6 || Math.abs(cy - RAPTOR.cikisY.v) > 0.01) console.warn('raptor-kume: starship.mjs RAPTOR sabitleri kurRaptor ile uyuşmuyor', re, cy);
  const s = RAPTOR.olcek.v, N = RAPTOR_YER.length, plakaY = RAPTOR.plakaY.v, pivot = 0.18 * s;   // gimbal çapı 0,36 m: kardan merkezi çatalın 0,18 m altı
  const kure = { merkez: [0, plakaY - 0.9, 0], r: 5.6 };
  const kume = ornekle(THREE, sab, N, { golge: false, kure });
  kume.grup.name = 'Raptor ayrıntı (kurRaptor dusuk × ' + N + ')'; sh.grup.add(kume.grup);
  const { cumbus } = sh.basit;
  for (const im of [cumbus]) { im.boundingSphere = new THREE.Sphere(new THREE.Vector3(...kure.merkez), kure.r); im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); im.frustumCulled = true; }
  /* gölge vekili: basit çan, renk ve derinlik yazmaz; yalnız gölge geçişinde çizilir */
  const vekilM = new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false });
  const golgeCan = new THREE.InstancedMesh(cumbus.geometry, vekilM, N); golgeCan.name = 'raptor:gölge vekili'; golgeCan.castShadow = true; golgeCan.receiveShadow = false; golgeCan.count = N;
  golgeCan.boundingSphere = new THREE.Sphere(new THREE.Vector3(...kure.merkez), kure.r); golgeCan.instanceMatrix.setUsage(THREE.DynamicDrawUsage); sh.grup.add(golgeCan);
  cumbus.castShadow = false;   // görünür basit çanlar gölge düşürmez; vekil düşürür (ayrıntıya geçenlerin gölgesi de kalsın)
  const mats = Array.from({ length: N }, () => new THREE.Matrix4()), tmp = new THREE.Matrix4(), tp = new THREE.Matrix4(), ry = new THREE.Matrix4(), sc = new THREE.Matrix4().makeScale(s, s, s);
  const rg = new THREE.Matrix4(), rx = new THREE.Matrix4(), rz = new THREE.Matrix4(), Pn = new THREE.Matrix4().makeTranslation(0, -pivot, 0), Pp = new THREE.Matrix4().makeTranslation(0, pivot, 0);
  const basitOran = new THREE.Matrix4().makeScale(BASIT_XZ, BASIT_Y, BASIT_XZ);
  const kamYerel = new THREE.Vector3(), sira = RAPTOR_YER.map((_, i) => i), uzak = new Float64Array(N), secili = [], yakinKume = new Uint8Array(N);
  const E = RAPTOR_YER;
  /* motor matrisi (grup yerel uzayı): T(x, plakaY, z) · T(P) · Rx(gx)·Rz(gz) · T(−P) · Ry(φ) · S;  P = (0, −pivot, 0): Pn = T(P), Pp = T(−P) */
  const motorMat = (i, gx, gz, hedef) => {
    const e = E[i];
    ry.makeRotationY(raptorYaw(e));
    if (e.gimbal && (gx || gz)) { rx.makeRotationX(gx); rz.makeRotationZ(gz); rg.multiplyMatrices(rx, rz); hedef.multiplyMatrices(Pn, rg).multiply(Pp).multiply(ry).multiply(sc); }
    else hedef.copy(ry).multiply(sc);
    tp.makeTranslation(e.x, plakaY, e.z); return hedef.premultiply(tp);
  };
  let sonYakin = 0;
  return {
    grup: kume.grup, sablon: sab, kume, olcek: s, golgeCan,
    /** d: yakalamaDurum çıktısı (egimX, egimZ, gaz); kamera: THREE.Camera (dünya konumu). */
    ayarla(d, kamera) {
      sh.grup.updateWorldMatrix(true, false);
      kamYerel.copy(kamera.position); sh.grup.worldToLocal(kamYerel);
      const yanma = d.gaz > 0.01, gx = yanma ? Math.max(-0.15, Math.min(0.15, -3 * d.egimZ)) : 0, gz = yanma ? Math.max(-0.15, Math.min(0.15, -3 * d.egimX)) : 0;
      for (let i = 0; i < N; i++) { const e = E[i]; uzak[i] = (e.x - kamYerel.x) ** 2 + (plakaY - 0.9 - kamYerel.y) ** 2 + (e.z - kamYerel.z) ** 2; motorMat(i, gx, gz, mats[i]); golgeCan.setMatrixAt(i, tmp.copy(mats[i]).multiply(basitOran)); }
      /* yakın küme: en yakın kmax ve esik içinde */
      sira.sort((a, b) => uzak[a] - uzak[b]); secili.length = 0; yakinKume.fill(0);
      for (const i of sira) { if (secili.length >= kmax || uzak[i] > esik * esik) break; secili.push(i); yakinKume[i] = 1; }
      const detayMat = secili.map(i => mats[i]);
      kume.guncelle(detayMat, secili.length);
      let nf = 0;
      for (let i = 0; i < N; i++) {
        if (yakinKume[i]) continue;
        tmp.copy(mats[i]).multiply(basitOran); cumbus.setMatrixAt(nf++, tmp);
      }
      cumbus.count = nf; cumbus.instanceMatrix.needsUpdate = true;
      golgeCan.instanceMatrix.needsUpdate = true; kume.grup.visible = secili.length > 0; sonYakin = secili.length;
    },
    /** Gölgelendiricileri önceden derlemek için: bütün ağlar geçici olarak görünür (1 örnek), fn() çalışır, durum geri yüklenir. */
    isit(fn) {
      const on = kume.grup.children.map(im => [im, im.visible, im.count]), gv = kume.grup.visible;
      kume.grup.visible = true; for (const im of kume.grup.children) { im.visible = true; im.count = 1; }
      try { return fn(); } finally { kume.grup.visible = gv; for (const [im, v, c] of on) { im.visible = v; im.count = c; } }
    },
    get yakinSayisi() { return sonYakin; },
    ucgen() { return sonYakin * kume.ucgenTek; },
    cizim() { return (sonYakin ? kume.cizim : 0) + 2; },   // + basit çanlar + gölge vekili
  };
}
