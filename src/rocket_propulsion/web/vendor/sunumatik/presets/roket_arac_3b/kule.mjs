/* kule.mjs — GERÇEK ROKETLER 3B: Starship fırlatma kulesi, "chopsticks" kolları, ray ve taşıyıcı, hızlı ayrılma kolu, OLM (2026-12-05).
 *
 * Kafes çelik kule (kare kesit, dört akor, X çaprazlı katlar), tırmanan taşıyıcı (iki ray üzerinde), iki chopsticks kolu (kafes kiriş + iç ray + menteşe,
 * kolAci ile açılır/kapanır), OLM üstünde booster hızlı ayrılma ünitesi (BQD), asansör ve merdiven, tepede vinç ve yıldırım direği.
 * OLM (orbital launch mount): 6 bacak, halka çelik masa, 20 tutucu kelepçe, su soğutmalı çelik plaka ve su perdesi (su ile açılıp söner), beton önlük.
 * Ölçüler starship.mjs KULE / SH sabitlerinde etiketlidir (kule 146 m: varsayım; web'de kaynak bulunamadı). Çubuk kesitleri, kat aralıkları, tank çiftliği: GÖSTERİM. */
import { kuleCiftleri, kirisCiftleri, kafesKur, levhalar, korkulukCiftleri, merdivenKafes } from './kafes.mjs';
import { cubukKafes, boyaDokusu, tohumlu } from './parca.mjs';
import { KULE, SH } from './starship.mjs';

export function yakalamaKulesiKur(THREE, M) {
  const S = (o) => new THREE.MeshStandardMaterial(o);
  const galv = S({ color: 0x9fa4a7, roughness: 0.45, metalness: 0.8 }), koyu = S({ color: 0x2a2d30, roughness: 0.6, metalness: 0.6 }), beyaz = S({ color: 0x555a5e, roughness: 0.5, metalness: 0.75 });
  const sari = S({ color: 0xd8b020, roughness: 0.55, metalness: 0.2 }), plaka = S({ color: 0x585c5f, roughness: 0.72, metalness: 0.5 }), turuncu = S({ color: 0xa4a9ad, roughness: 0.38, metalness: 0.85 });
  const celikM = M.paslanmaz.clone(); celikM.color.set(0xb7babd); celikM.roughness = 0.35;
  const grup = new THREE.Group(); grup.name = 'yakalama kulesi + OLM';
  const gol = (o) => { o.traverse(x => { if (x.isMesh) { x.castShadow = true; x.receiveShadow = true; } }); return o; };
  const kx = KULE.x.v, en = KULE.en.v, H = KULE.boy.v, yO = KULE.olmY.v, zk = KULE.kolZ.v;
  /* ── beton önlük ve zemin ── */
  const bd = boyaDokusu(THREE, { en: 512, boy: 512, taban: '#8a8d8e', kir: 0.9, pur: 0.8, tohum: 61, cizgiler: { yatay: [0.5], dikey: 2, renk: 'rgba(0,0,0,0.28)' } });
  bd.map.wrapS = bd.map.wrapT = THREE.RepeatWrapping; bd.map.repeat.set(10, 10); bd.rough.wrapS = bd.rough.wrapT = THREE.RepeatWrapping; bd.rough.repeat.set(10, 10);
  const beton = S({ map: bd.map, roughnessMap: bd.rough, roughness: 1, metalness: 0 });
  const onluk = new THREE.Mesh(new THREE.CircleGeometry(78, 96), beton); onluk.rotation.x = -Math.PI / 2; onluk.position.y = 0.04; onluk.receiveShadow = true; grup.add(onluk);
  const temel = new THREE.Mesh(new THREE.BoxGeometry(en + 8, 3.2, en + 8), beton); temel.position.set(kx, 1.6, 0); temel.castShadow = temel.receiveShadow = true; grup.add(temel);
  /* ── OLM ── */
  const olm = new THREE.Group(); olm.name = 'OLM (orbital launch mount)'; grup.add(olm);
  const bacak = [], Rb = 10.2;
  for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3 + Math.PI / 6; bacak.push({ merkez: [Math.sin(a) * Rb, (yO - 3) / 2, Math.cos(a) * Rb], boyut: [2.4, yO - 3, 2.4], don: -a }); }
  olm.add(levhalar(THREE, bacak, beton));
  const capraz = []; for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3 + Math.PI / 6, b = (i + 1) * Math.PI / 3 + Math.PI / 6; for (const y of [5, 12]) capraz.push([[Math.sin(a) * Rb, y, Math.cos(a) * Rb], [Math.sin(b) * Rb, y + 7, Math.cos(b) * Rb]]); }
  olm.add(cubukKafes(THREE, capraz, 0.22, galv, 6));
  const prof = [new THREE.Vector2(5.5, yO - 3.2), new THREE.Vector2(13.8, yO - 3.2), new THREE.Vector2(14.2, yO - 2.6), new THREE.Vector2(14.2, yO - 0.4), new THREE.Vector2(13.6, yO), new THREE.Vector2(5.9, yO), new THREE.Vector2(5.5, yO - 0.5), new THREE.Vector2(5.5, yO - 3.2)];
  const masa = new THREE.Mesh(new THREE.LatheGeometry(prof, 96), celikM); masa.name = 'OLM masası (çelik halka)'; olm.add(masa);
  const ic = new THREE.Mesh(new THREE.CylinderGeometry(5.5, 5.5, 3.2, 64, 1, true), koyu); ic.material.side = THREE.BackSide; ic.position.y = yO - 1.6; olm.add(ic);   // delik iç duvarı
  const kel = new THREE.InstancedMesh(new THREE.BoxGeometry(1.5, 1.0, 1.1), koyu, 20), mk = new THREE.Matrix4(), qk = new THREE.Quaternion();
  for (let i = 0; i < 20; i++) { const a = i / 20 * Math.PI * 2; qk.setFromAxisAngle(new THREE.Vector3(0, 1, 0), a); mk.compose(new THREE.Vector3(Math.sin(a) * 4.9, yO + 0.5, Math.cos(a) * 4.9), qk, new THREE.Vector3(1, 1, 1)); kel.setMatrixAt(i, mk); }
  olm.add(kel);
  const tut = new THREE.InstancedMesh(new THREE.BoxGeometry(0.9, 0.6, 1.5), sari, 20);
  for (let i = 0; i < 20; i++) { const a = i / 20 * Math.PI * 2; qk.setFromAxisAngle(new THREE.Vector3(0, 1, 0), a); mk.compose(new THREE.Vector3(Math.sin(a) * 4.9, yO + 1.25, Math.cos(a) * 4.9), qk, new THREE.Vector3(1, 1, 1)); tut.setMatrixAt(i, mk); }
  olm.add(tut);   // kelepçe üst kilitleri (sarı)
  const kor = []; for (let i = 0; i < 48; i++) { const a = i / 48 * Math.PI * 2, b = (i + 1) / 48 * Math.PI * 2; kor.push([[Math.sin(a) * 13.9, yO + 1.1, Math.cos(a) * 13.9], [Math.sin(b) * 13.9, yO + 1.1, Math.cos(b) * 13.9]], [[Math.sin(a) * 13.9, yO, Math.cos(a) * 13.9], [Math.sin(a) * 13.9, yO + 1.1, Math.cos(a) * 13.9]]); }
  olm.add(cubukKafes(THREE, kor, 0.05, sari, 4));
  const su = new THREE.Mesh(new THREE.CylinderGeometry(17, 17, 0.55, 96), plaka); su.position.y = 6.5; su.name = 'su soğutmalı çelik plaka'; olm.add(su);
  const delik = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.42, 0.42, 0.06, 10), koyu, 160), tr = tohumlu(7); let dn = 0;
  for (let i = 0; i < 160; i++) { const a = tr() * 6.283, r = 5 + tr() * 11.4; mk.makeTranslation(Math.sin(a) * r, 6.8, Math.cos(a) * r); delik.setMatrixAt(dn++, mk); }
  olm.add(delik);
  const suMalz = new THREE.MeshBasicMaterial({ color: 0xcfe6f4, transparent: true, opacity: 0, depthWrite: false });
  const jet = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.04, 0.22, 6, 8, 1, true), suMalz, 48); olm.add(jet);
  for (let i = 0; i < 48; i++) { const a = i / 48 * Math.PI * 2, r = 16.2; const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.cos(a) * 0.35, 0, -Math.sin(a) * 0.35)); mk.compose(new THREE.Vector3(Math.sin(a) * r, 9.5, Math.cos(a) * r), q, new THREE.Vector3(1, 1, 1)); jet.setMatrixAt(i, mk); }
  jet.frustumCulled = false; gol(olm); jet.castShadow = false; delik.castShadow = false;
  /* ── kule ── */
  const kule = new THREE.Group(); kule.name = 'fırlatma kulesi'; kule.position.set(kx, 3.2, 0); grup.add(kule);
  const c = kuleCiftleri({ en, derin: en, boy: H - 3.2, kat: 6, icCapraz: 2 });
  kule.add(kafesKur(THREE, 'kule kafesi', [{ ciftler: c.akor, r: 0.4, malz: galv, ad: 'akor' }, { ciftler: c.kiris, r: 0.18, malz: galv, ad: 'çapraz' }]));
  const kat = []; for (let i = 1; i * 12 <= H - 3.2; i++) { const y = i * 12, e = en / 2 - 0.9; for (const sg of [-1, 1]) kat.push({ merkez: [sg * e, y, 0], boyut: [1.8, 0.14, en - 1.4] }, { merkez: [0, y, sg * e], boyut: [en - 3.6, 0.14, 1.8] }); }
  kule.add(levhalar(THREE, kat, plaka));
  const korTum = [], k0 = korkulukCiftleri([[-en / 2, -en / 2], [en / 2, -en / 2], [en / 2, en / 2], [-en / 2, en / 2]], 0, { kapali: true, dikme: 2.6 });
  for (let i = 1; i * 12 <= H - 3.2; i++) for (const [a, b] of k0) korTum.push([[a[0], a[1] + i * 12, a[2]], [b[0], b[1] + i * 12, b[2]]]);
  kule.add(cubukKafes(THREE, korTum, 0.045, sari, 4));
  const asan = new THREE.Mesh(new THREE.BoxGeometry(3.0, H - 12, 3.4), beyaz); asan.position.set(-en / 2 - 1.8, (H - 12) / 2 + 3, 0); kule.add(asan);
  const mer = merdivenKafes({ x: en / 2 + 0.8, z0: -en / 2 + 1.2, z1: en / 2 - 1.2, y0: 0, y1: H - 12, kolBoy: 6 });
  kule.add(cubukKafes(THREE, mer.ciftler, 0.05, galv, 4), levhalar(THREE, mer.lev, galv));
  /* ray çifti (OLM'ye bakan yüzde) */
  const rayY0 = 24, rayY1 = H - 16;
  for (const sg of [-1, 1]) { const r = new THREE.Mesh(new THREE.BoxGeometry(0.9, rayY1 - rayY0, 1.1), koyu); r.position.set(en / 2 + 0.45, 3.2 * 0 + (rayY0 + rayY1) / 2 - 3.2, sg * 2.7); kule.add(r); }
  const vinc = kirisCiftleri([-en * 0.9, H - 3.2 + 1.8, 0], [en * 1.4, H - 3.2 + 1.8, 0], { w: 2.2, h: 2.4, adim: 2.4 });
  kule.add(kafesKur(THREE, 'kule vinci', [{ ciftler: vinc.akor, r: 0.14, malz: turuncu, ad: 'akor' }, { ciftler: vinc.kiris, r: 0.07, malz: turuncu, ad: 'çapraz' }]));
  const mast = cubukKafes(THREE, [[[0, H - 3.2, 0], [0, H - 3.2 + 14, 0]]], 0.2, galv, 6); kule.add(mast);
  gol(kule);
  /* ── tırmanan taşıyıcı + chopsticks ── */
  const tas = new THREE.Group(); tas.name = 'taşıyıcı (carriage)'; grup.add(tas);
  const fx = kx + en / 2 + 0.9;   // ray yüzü
  const cerceve = new THREE.Mesh(new THREE.BoxGeometry(3.4, 8, 2 * zk + 3.2), koyu); cerceve.position.set(fx + 1.5, 0, 0); cerceve.castShadow = true; tas.add(cerceve);
  const tkafes = kirisCiftleri([fx + 1.6, -4.5, -zk - 1], [fx + 1.6, 4.5, -zk - 1], { w: 2.4, h: 2.4, adim: 2.2 });
  const cap = (zz) => { const k = kirisCiftleri([fx + 1.6, 4.2, zz], [fx + 1.6, 4.2, -zz], { w: 3.0, h: 1.8, adim: 2.2 }); return k; };
  const ust = cap(zk + 1.4); tas.add(kafesKur(THREE, 'taşıyıcı kafesi', [{ ciftler: ust.akor.concat(tkafes.akor), r: 0.16, malz: koyu, ad: 'akor' }, { ciftler: ust.kiris.concat(tkafes.kiris), r: 0.08, malz: koyu, ad: 'çapraz' }]));
  const kollar = [];
  for (const sg of [-1, 1]) {
    const p = new THREE.Group(); p.name = 'chopsticks kolu'; p.position.set(fx + 0.2, 0, sg * zk); tas.add(p);
    const L = KULE.kolBoy.v + 0.6, kk = kirisCiftleri([0, 0, 0], [L, 0, 0], { w: 2.6, h: 3.8, adim: 2.2 });
    /* kafes kol, menteşeden araca doğru +x'e uzanır (kule x = −26'da, araç x = 0'da) */
    p.add(kafesKur(THREE, 'kol kafesi', [{ ciftler: kk.akor, r: 0.2, malz: turuncu, ad: 'akor' }, { ciftler: kk.kiris, r: 0.1, malz: turuncu, ad: 'çapraz' }]));
    const ray = new THREE.Mesh(new THREE.BoxGeometry(L - 3.2, 0.7, 1.5), celikM); ray.position.set(3 + (L - 3.2) / 2, 2.15, -sg * 0.95); p.add(ray);   // iç ray: pim burada durur
    const dur = new THREE.Mesh(new THREE.BoxGeometry(0.8, 1.4, 1.5), koyu); dur.position.set(L - 0.5, 2.5, -sg * 0.95); p.add(dur);   // uç tamponu
    const mentese = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 4.6, 24), koyu); mentese.position.set(-0.4, 0, 0); p.add(mentese);
    gol(p); p.userData.sg = sg; kollar.push(p);
  }
  /* ── KOL EYLEYİCİLERİ: her kolu taşıyıcıya bağlayan büyük hidrolik silindir (gövde taşıyıcıdaki kulağa, mil kolun 5,5 m'sindeki
     kulağa). Kol açıldıkça mil içeri girer (kapalı ≈ 6,4 m, tam açık ≈ 3,7 m). Kol başına tek silindir ve kulak konumları GÖSTERİM
     (gerçek kulede kol başına birden çok eyleyici görülür; sayı ve bağlantı noktaları kaynakta okunmadı). Eski küçük sabit piston
     kol ile birlikte dönüyor ve taşıyıcıya bağlanmıyordu. */
  const eyl = [], Lg = 3.4, BUL = 5.5, yE = 1.2, YUK = new THREE.Vector3(0, 1, 0);
  for (const p of kollar) {
    const sg = p.userData.sg, A = new THREE.Vector3(p.position.x - 0.3, yE, p.position.z + sg * 2.6);
    const kul = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.4, 1.4), koyu); kul.position.set(A.x + 0.2, yE, p.position.z + sg * 1.9); tas.add(kul);   // taşıyıcı kulağı (çerçeveden dışa)
    const ey = new THREE.Group(); ey.position.copy(A); tas.add(ey);
    const gov = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, Lg, 20).translate(0, Lg / 2, 0), koyu); ey.add(gov);
    const bilezik = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.25, 20).translate(0, Lg - 0.12, 0), galv); ey.add(bilezik);
    const mil = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 1, 14).translate(0, 0.5, 0), celikM); ey.add(mil);
    const uc = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.9, 0.9), koyu); tas.add(uc);   // kol kulağı (mil ucu)
    gol(ey); uc.castShadow = true; eyl.push({ p, sg, A, ey, mil, uc });
  }
  const eylYerlestir = () => {
    for (const e of eyl) {
      const f = e.p.rotation.y, B = new THREE.Vector3(e.p.position.x + BUL * Math.cos(f), yE, e.p.position.z - BUL * Math.sin(f));
      const v = B.clone().sub(e.A), L = v.length();
      e.ey.quaternion.setFromUnitVectors(YUK, v.normalize());
      e.mil.position.y = Math.max(0.3, Lg - 0.4); e.mil.scale.y = Math.max(0.05, L - (Lg - 0.4));
      e.uc.position.copy(B);
    }
  };
  /* ── TAŞIYICI KALDIRMA DÜZENİ: taşıyıcı tepedeki makara bloğundan geçen çelik halatlarla, kule tabanındaki vinç (drawworks)
     evinden çekilir (makara bloğu ve vinç evi kulelerde görülen genel düzen; halat sayısı, makara çapı, ev boyutları GÖSTERİM).
     İki halat çifti taşıyıcının üst kirişinden makaraya çıkar, makaradan kule içinden vince iner. */
  const xM = fx + 1.5, yMk = H - 1.6, halatZ = [-1.6, -0.8, 0.8, 1.6], halatR = 0.07;
  const blok = new THREE.Mesh(new THREE.BoxGeometry(en * 0.55 + 3.2, 1.4, 6.4), koyu); blok.position.set(kx + en * 0.22 + 1.2, yMk + 1.6, 0); blok.castShadow = true; grup.add(blok);
  for (const z of [-1.2, 1.2]) {
    const mak = new THREE.Mesh(new THREE.CylinderGeometry(1.25, 1.25, 0.5, 32), galv); mak.rotation.x = Math.PI / 2; mak.position.set(xM - 1.25 + 1.25, yMk, z); grup.add(mak);
    const mak2 = mak.clone(); mak2.position.x = kx + 0.5; grup.add(mak2);   // dönüş makarası (kule içi, vince iniş)
    const gob = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.35, 0.7, 16), koyu); gob.rotation.x = Math.PI / 2; gob.position.copy(mak.position); grup.add(gob);
  }
  const ev = new THREE.Mesh(new THREE.BoxGeometry(7.5, 6.2, 8.5), beyaz); ev.position.set(kx - en / 2 - 5.2, 3.1, 0); ev.castShadow = ev.receiveShadow = true; ev.name = 'vinç evi (drawworks)'; grup.add(ev);
  const tambur = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.1, 5.2, 28), koyu); tambur.rotation.x = Math.PI / 2; tambur.position.set(kx - en / 2 - 1.2, 3.2 + 1.15, 0); grup.add(tambur);
  const halatMalz = S({ color: 0x3b3e41, roughness: 0.55, metalness: 0.7 }), halatGeo = new THREE.CylinderGeometry(halatR, halatR, 1, 6).translate(0, 0.5, 0);
  const hareketli = [];
  const sabitHalat = (a, b) => { const v = b.clone().sub(a), m = new THREE.Mesh(halatGeo, halatMalz); m.position.copy(a); m.scale.y = v.length(); m.quaternion.setFromUnitVectors(YUK, v.normalize()); grup.add(m); };
  for (const z of halatZ) {
    const m = new THREE.Mesh(halatGeo, halatMalz); m.position.set(xM + 1.2, 0, z); grup.add(m); hareketli.push(m);   // taşıyıcı → makara (dikey, boyu ayarla'da)
    sabitHalat(new THREE.Vector3(xM, yMk + 1.25, z), new THREE.Vector3(kx + 0.5, yMk + 1.25, z));                     // makaralar arası (üstten)
    sabitHalat(new THREE.Vector3(kx + 0.5 - 1.25, 3.2 + 2.7, z), new THREE.Vector3(kx + 0.5 - 1.25, yMk, z));        // kule içinden vince iniş
    sabitHalat(new THREE.Vector3(kx - en / 2 - 1.2, 3.2 + 2.25, z), new THREE.Vector3(kx + 0.5 - 1.25, 3.2 + 2.7, z)); // vinç tamburuna
  }
  const halatYerlestir = (yT) => { for (const m of hareketli) { m.position.y = yT + 4.2; m.scale.y = Math.max(0.1, yMk - (yT + 4.2)); } };
  /* ── booster hızlı ayrılma ünitesi (BQD): OLM masasının kuleye bakan yanında, iki kelepçe arasında. Gövde (sabit) + koruyucu başlık +
     raylı taşıyıcı: taşıyıcı d.qd ile içeri kayıp bağlantı plakasını booster etek yüzündeki porta (SH.qdY) dayar; kalkışta geri çekilir,
     başlık kapanır. Kuledeki QD kolu Starship üst kademesi içindir (gemi QD); yalnız booster yakalamasında kullanılmaz. Ölçüler GÖSTERİM. */
  const qdG = new THREE.Group(); qdG.name = 'booster hızlı ayrılma ünitesi (BQD)'; grup.add(qdG);
  const qa = Math.PI / 20, qx = -Math.cos(qa), qz = -Math.sin(qa), qR = 7.0, qy = yO + SH.qdY.v;   // kuleye (−x) bakan, iki kelepçe arası
  const govQ = new THREE.Group(); govQ.position.set(qx * qR, yO, qz * qR); govQ.rotation.y = Math.atan2(-qz, qx) ; qdG.add(govQ);
  const kutuQ = (b, p, m, ana = govQ) => { const o = new THREE.Mesh(new THREE.BoxGeometry(...b), m); o.position.set(...p); ana.add(o); return o; };
  kutuQ([2.6, Math.max(1.2, qy - yO + 1.4), 3.0], [0.6, Math.max(1.2, qy - yO + 1.4) / 2, 0], beyaz);          // gövde
  kutuQ([3.4, 0.25, 3.4], [0.2, Math.max(1.2, qy - yO + 1.4) + 0.12, 0], koyu);                                 // koruyucu başlık
  for (const z of [-0.9, 0.9]) kutuQ([2.6, 0.18, 0.22], [-0.9, qy - yO - 0.9, z], galv);                         // taşıyıcı rayları
  const tasQ = new THREE.Group(); govQ.add(tasQ);
  kutuQ([0.5, 1.6, 2.2], [-0.95, qy - yO, 0], koyu, tasQ);                                                       // bağlantı plakası
  for (const z of [-0.6, 0, 0.6]) { const fq = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.35, 12), galv); fq.rotation.z = Math.PI / 2; fq.position.set(-1.35, qy - yO + (z === 0 ? 0.35 : -0.25), z); tasQ.add(fq); }
  const qdYol = qR - SH.cap.v / 2 - 1.55;   // taşıyıcı stroku: plaka booster yüzüne kadar
  gol(qdG);
  /* gemi hızlı ayrılma kolu (SQD): kuledeki QD kolu Starship üst kademesine yakıt ve elektrik verir (Wikipedia "SpaceX Starbase", oturumda
     alt ajanla okundu). Yalnız booster yakalamasında kullanılmaz: kolu kuleye katlı (yana açılmış) park konumunda durur. Yükseklik
     (booster tepesinin 6 m üstü, gemi arka eteği hizası), boy ve kesit GÖSTERİM. */
  { const sq = new THREE.Group(); sq.name = 'gemi hızlı ayrılma kolu (SQD, park)'; sq.position.set(kx + en / 2 - 0.6, yO + SH.boy.v + 6, en / 2); grup.add(sq);
    const sL = 14, sk = kirisCiftleri([0, 0, 0], [0, 0, sL], { w: 1.9, h: 2.4, adim: 2.0 });
    sq.add(kafesKur(THREE, 'SQD kafesi', [{ ciftler: sk.akor, r: 0.12, malz: beyaz, ad: 'akor' }, { ciftler: sk.kiris, r: 0.06, malz: beyaz, ad: 'çapraz' }]));
    const ub = new THREE.Mesh(new THREE.BoxGeometry(1.4, 3.2, 1.6), koyu); ub.position.set(0, -0.2, sL + 0.6); sq.add(ub);      // gemi QD plakası
    const mf = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 3.4, 16), galv); mf.position.set(0, 0, 0); sq.add(mf);           // döner mafsal
    gol(sq); }
  /* ── tank çiftliği: arka planda düz dikey tanklar (gösterim) ── */
  const tk = new THREE.InstancedMesh(new THREE.CylinderGeometry(1, 1, 1, 24), S({ color: 0xcdd0d2, roughness: 0.4, metalness: 0.7 }), 7), tt = tohumlu(11);
  for (let i = 0; i < 7; i++) { const r = 3.2 + tt() * 2.4, h = 14 + tt() * 14; mk.compose(new THREE.Vector3(-70 + (i % 4) * 14, h / 2, 46 + Math.floor(i / 4) * 16), new THREE.Quaternion(), new THREE.Vector3(r, h, r)); tk.setMatrixAt(i, mk); }
  tk.castShadow = tk.receiveShadow = true; grup.add(tk);
  /* ayarla: durum d (starship.yakalamaDurum) */
  function ayarla(d) {
    tas.position.y = d.tasiyiciY;
    for (const p of kollar) p.rotation.y = d.kolAci * (p.userData.sg > 0 ? -1 : 1);
    eylYerlestir(); halatYerlestir(d.tasiyiciY);
    tasQ.position.x = -qdYol * d.qd; suMalz.opacity = 0.42 * d.su; jet.visible = d.su > 0.01;
    tut.position.y = 0.12 * (1 - d.kelepce);   // kilitler açık: biraz yukarıda
  }
  return { grup, ayarla, kule, tas, olm, kollar, qd: qdG, onluk };
}
