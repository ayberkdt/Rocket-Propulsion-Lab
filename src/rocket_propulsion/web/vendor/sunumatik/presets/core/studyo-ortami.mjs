// studyo-ortami.mjs — STÜDYO ORTAM HARİTASI: koyu oda + yumuşak kutular (softbox) → PMREM.
//
// Neden: boya, saten kaplama ve çıplak metal görüntüsünü YANSITTIĞI şeyden alır. Sahnede ortam haritası
// yoksa (ya da yalnız koyu bir degradeyse) metal parçalar siyaha, boyalı gövde düz griye düşer —
// "parçalar karanlıkta boğuluyor". Üç yumuşak kutu (tepe, anahtar yanı, karşı yan) ve alçak bir bant,
// gövdelerde uzun yansıma çizgileri ve okunur bir ışık–gölge geçişi verir; arka plan değişmez.
//
//   import { studyoOrtami } from '../core/studyo-ortami.mjs';
//   scene.environment = studyoOrtami(THREE, renderer, { yukari: 'y' });
//   scene.environmentIntensity = 1;
//
// yukari: 'z' (Z-yukarı blok sözleşmesi) | 'y' (three varsayılanı). guc: bütün kutuların çarpanı.
export function studyoOrtami(THREE, renderer, { yukari = 'z', guc = 1, oda = 0x101318, sicak = 0xfff1dd, soguk = 0xdde8ff } = {}) {
  const es = new THREE.Scene(); es.background = new THREE.Color(oda);
  const v = (x, y, z) => yukari === 'y' ? [x, z, -y] : [x, y, z];   // (x, y, z) Z-yukarı tanımı → hedef eksen
  const panel = (w, h, renk, k, p) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(renk).multiplyScalar(k * guc), side: THREE.DoubleSide }));
    m.position.set(...v(...p)); m.lookAt(0, 0, 0); es.add(m);
  };
  panel(60, 10, 0xffffff, 6.0, [0, 0, 40]);            // tepe şeridi: üst yüzeylerde uzun parlak çizgi
  panel(30, 18, sicak, 3.6, [-45, -35, 18]);           // anahtar yanı (sıcak)
  panel(30, 18, soguk, 2.4, [45, 30, 14]);             // karşı yan (soğuk dolgu)
  panel(200, 6, 0xffffff, 0.7, [0, -70, 2]);           // alçak bant: alt yüzeylere ve kenarlara ufuk yansıması
  panel(200, 6, 0xffffff, 0.45, [0, 70, 2]);
  const pm = new THREE.PMREMGenerator(renderer), env = pm.fromScene(es, 0.03).texture; pm.dispose();
  es.traverse(n => { n.geometry?.dispose(); n.material?.dispose(); });
  return env;
}
