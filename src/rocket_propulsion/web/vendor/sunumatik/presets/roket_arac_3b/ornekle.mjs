/* ornekle.mjs — GERÇEK ROKETLER 3B: ayrıntılı bir motor şablonunu (kurMerlin1D, kurRaptor) N kopyada TEK çizim kümesiyle çizer.
 *
 * Neden: kurMerlin1D (orta + birlestir) ≈ 100 ağ, ≈ 400 b üçgen; sekiz-dokuz motoru ayrı ayrı kurmak hem kurulum süresini hem çizim
 * çağrısını (motor başına ≈ 100) katlar. Şablon BİR kez kurulur; her durağan ağ bir InstancedMesh olur (geometri ve malzeme
 * paylaşılır), kopya sayısı kadar örnek matrisi yazılır. Çizim çağrısı kopya sayısından bağımsızdır.
 *
 * Şablon sahneye EKLENMEZ: yalnız ağları ve ayarla() durumu okunur. Hareketli düğümler (mil, çark, eyleyici çubuğu) için her
 * guncelle() çağrısında şablonun matrixWorld'ü yenilenir; örnek matrisi = kopya matrisi × (ağın şablon köküne göre matrisi).
 * Dışarıda kalanlar: InstancedMesh çocukları (cıvata, akış çizgisi), saydam, gölgelendirici ve görünmez ağlar (kamera uzaklığında
 * görünmezler; ışıklar da dahil).
 *
 * ornekle(THREE, sablon, kapasite, { golge, kure }) → { grup, sayi, guncelle(matrisler, adet), ucgen, cizim }
 *   golge: örneklerin gölge düşürmesi (varsayılan false; ağır sahnede gölge geçişi üçgeni ikiye katlar)
 *   kure: { merkez: [x, y, z], r } (grup yerel uzayı) → kare dışı kırpma; verilmezse kırpma kapalı (çizim her karede) */
export function ornekle(THREE, sablon, kapasite, { golge = false, kure = null } = {}) {
  sablon.updateMatrixWorld(true);
  const ters = new THREE.Matrix4().copy(sablon.matrixWorld).invert();
  const dugumler = [];
  const gez = (o, gorunur) => {
    const v = gorunur && o.visible;
    if (o.isMesh && !o.isInstancedMesh && v && !Array.isArray(o.material)) {
      const m = o.material, g = o.geometry;
      if (!m.transparent && !m.isShaderMaterial && g.attributes.position) dugumler.push(o);
    }
    for (const c of o.children) gez(c, v);
  };
  gez(sablon, true);
  const grup = new THREE.Group(); grup.name = 'örnekli ayrıntı (' + (sablon.userData.ad ?? sablon.name) + ')';
  const kume = [];
  for (const o of dugumler) {
    const im = new THREE.InstancedMesh(o.geometry, o.material, kapasite); im.count = 0; im.name = o.name || o.parent?.name || 'ağ';
    im.castShadow = golge; im.receiveShadow = true; im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    if (kure) { im.boundingSphere = new THREE.Sphere(new THREE.Vector3(...kure.merkez), kure.r); im.frustumCulled = true; } else im.frustumCulled = false;
    grup.add(im); kume.push({ im, o, bagil: new THREE.Matrix4() });
  }
  let ucgenTek = 0;
  for (const { o } of kume) { const g = o.geometry; ucgenTek += (g.index ? g.index.count : g.attributes.position.count) / 3; }
  const tmp = new THREE.Matrix4();
  return {
    grup, sayi: kume.length, ucgenTek: Math.round(ucgenTek), get cizim() { return kume.length; },
    /** matrisler: kopya başına Matrix4 (grup yerel uzayında); adet ≤ kapasite. Önce şablon durumunu (ayarla) uygulayın. */
    guncelle(matrisler, adet) {
      sablon.updateMatrixWorld(true);
      for (const k of kume) k.bagil.multiplyMatrices(ters, k.o.matrixWorld);
      for (const k of kume) {
        for (let i = 0; i < adet; i++) { tmp.multiplyMatrices(matrisler[i], k.bagil); k.im.setMatrixAt(i, tmp); }
        k.im.count = adet; k.im.instanceMatrix.needsUpdate = true; k.im.visible = adet > 0;
      }
    },
  };
}
