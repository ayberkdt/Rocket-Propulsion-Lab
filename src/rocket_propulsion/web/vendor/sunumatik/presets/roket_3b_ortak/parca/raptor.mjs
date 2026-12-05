/* raptor.mjs — kurRaptor: SpaceX Raptor 2 (tam akışlı kademeli yanma, LOX / CH₄) montajı; surum: 1 farkları (2026-12-05).
 *
 * Akış yolu (FFSC): iki turbopompa, iki ön yakıcı. LOX pompası çıkışının çoğu OKSİJENCE ZENGİN ön yakıcıya gider; o gaz LOX
 * türbinini döndürür ve sıcak gaz manifoldundan ana enjektörün merkezine iner. CH₄ pompası çıkışı soğutma ceketinden geçip
 * YAKITÇA ZENGİN ön yakıcıya gider; o gaz CH₄ türbinini döndürür ve enjektörün çevresel halka manifolduna girer. Ana odada iki
 * sıcak GAZ buluşur (gaz–gaz yanma). Bu montajda ön yakıcı türbinin üstünde, pompa altta durur (GÖSTERİM düzeni).
 *
 * KAYNAKLAR (erişim 2026-12-05):
 *   Wikipedia "SpaceX Raptor" (https://en.wikipedia.org/wiki/SpaceX_Raptor): Raptor 2 itkisi 230 tf (2 256 kN), çap 1,3 m,
 *   boy 3,1 m (aile), O/F 3,6, kıvılcımlı ateşleme, R2'de flanşların kaynağa çevrilmesi.
 *   Everyday Astronaut, 14.07.2022 (Raptor 1 vs 2): 300 bar; vanalar plakalarda birleşti; ana odadaki torç ateşleyiciler kalktı;
 *   gimbal ±15°.
 *   re = 0,63 m VARSAYIM (1,3 m zarf); ε = 29,15 TÜRETİLMİŞ (30 MPa ve 2 256 kN veren ideal CF, γ 1,2 — roket_motor_3b/model.mjs);
 *   rt = re/√ε. Turbopompa, ön yakıcı ölçüleri, hat yolları, konumlar VARSAYIM / GÖSTERİM.
 *
 * surum 1 (gösterim): sıcak gaz hatlarında cıvatalı flanş çiftleri, ana odada torç ateşleyici, ek algılayıcı ve kablo demeti.
 * Sözleşme: kurMerlin1D ile aynı (ad 'motor:Raptor 2', userData.motor, köken gimbal tepesi, 'cikis' alt nesnesi). */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, AKIS_RENK, TAM, akisCizgisi, boru, hatDonatimi, kabloDemeti, destekBraketi, pahliKutuGeo, konnektor, somunGeo, kaynakGeo } from './temel.mjs';
import { kurItkiOdasi, kurGazJeneratoru, kurAtesleyici } from './yanma.mjs';
import { kurTurbopompa } from './turbopompa.mjs';
import { kurKureselVana } from './vana.mjs';
import { kurGimbal, kurEyleyici } from './yapi.mjs';
import { flansCifti } from './borulama.mjs';

export const RAPTOR_GEO = Object.freeze({
  re: { v: 0.63, tur: 'varsayım', not: 'çıkış yarıçapı; 1,3 m motor zarfı içinde 1,26 m çap' },
  eps: { v: 29.15, tur: 'türetilmiş', not: '30 MPa, 2 256 kN, ideal CF (γ 1,2): roket_motor_3b/model.mjs epsCoz' },
  ec: { v: 3, tur: 'varsayım', not: 'daralma oranı' },
  gimbalCap: { v: 0.36, tur: 'varsayım', not: 'itki pulu / gimbal genişliği' },
  tpCap: { v: 0.12, tur: 'varsayım', not: 'turbopompa çark uç çapı' },
  onYakiciCap: { v: 0.09, tur: 'varsayım', not: 'ön yakıcı iç çapı' },
});

/**
 * secenek: detay ('orta'), surum (2 | 1), kesitTur, duzlemler, birlestir.
 * ayarla({ t, yanma 0..1, akis 0..1, yunus, sapma, ates (s; ateşlemeden beri) }).
 */
export function kurRaptor(THREE, M, secenek = {}) {
  const detay = secenek.detay ?? 'orta', surum = secenek.surum === 1 ? 1 : 2, G = RAPTOR_GEO;
  const re = G.re.v, eps = G.eps.v, rt = re / Math.sqrt(eps), Dg = G.gimbalCap.v;
  const K = kurucu(THREE, M, { ...secenek, detay, olcek: 3.1, kesitTur: secenek.kesitTur ?? 'yarim' }), g = K.kok;
  const ortak = { detay, duzlemler: K.duzlemler, ...(secenek.birlestir != null ? { birlestir: secenek.birlestir } : {}) };
  const gim = K.alt(kurGimbal(THREE, M, { ...ortak, cap: Dg })); gim.position.y = -0.5 * Dg;
  const sal = new THREE.Group(); sal.name = 'salınan motor'; sal.position.y = -0.5 * Dg; g.add(sal);
  const altP = (p) => { K.alt(p); sal.add(p); return p; };
  const yUst = -0.55 * Dg, yE = yUst - 0.34;
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  /* ── ana yanma odası + lüle (tam boy rejeneratif; CH₄ çıkış manifoldundan girer) ── */
  const temper = (L) => [[-L, 480], [-0.6 * L, 600], [-0.35 * L, 760], [-0.18 * L, 690], [0, 540]];
  const oda = altP(kurItkiOdasi(THREE, M, { ...ortak, rt, eps, ec: G.ec.v, epsReg: eps, boy: 0.8, disMalz: 'fircaInconel', disIsil: temper, akisRenk: AKIS_RENK.ch4 }));
  oda.position.y = yE;
  const op = oda.userData.parcalar, L = op.L, rC = op.rC;
  const odaPt = (yy) => { let best = op.disKontur[0]; for (const p of op.disKontur) if (Math.abs(p[1] + yE - yy) < Math.abs(best[1] + yE - yy)) best = p; return best[0]; };
  /* ── ana enjektör kubbesi: merkezde oksijence zengin gaz girişi, çevrede yakıtça zengin halka manifoldu ── */
  const rK = rC + 0.06, kub = [[0.11, yUst + 0.0], [0.17, yUst, 0.004], [0.17, yUst - 0.03, 0.01]];
  for (let i = 1; i <= 10; i++) { const a = i / 10 * Math.PI / 2; kub.push([0.15 + (rK - 0.15) * Math.sin(a), yUst - 0.03 - (yUst - 0.03 - yE - 0.06) * (1 - Math.cos(a)), -1]); }
  kub.push([rK + 0.03, yE + 0.06, 0.004], [rK + 0.03, yE, 0.004], [0.11, yE]);
  sal.add(K.mesh(donelGeo(THREE, kub, { seg: K.s(96) }), 'paslanmaz', { isim: 'ana enjektör kubbesi (oksijence zengin gaz)' }));
  const kubIc = [[0, yUst + 0.05], [0.1, yUst + 0.05]]; for (let i = 0; i <= 10; i++) { const a = i / 10 * Math.PI / 2; kubIc.push([0.13 + (rK - 0.16) * Math.sin(a), yUst - 0.045 - (yUst - 0.045 - yE - 0.07) * (1 - Math.cos(a))]); }
  kubIc.push([0, yE + 0.07]); sal.add(K.bosluk(donelGeo(THREE, kubIc, { seg: K.s(72) })));
  /* merkez gaz boğazı (kubbe tepesinden yukarı: OR sıcak gaz hattı buraya kaynaklı) */
  sal.add(K.mesh(donelGeo(THREE, [[0.1, yUst - 0.01], [0.115, yUst - 0.01, 0.003], [0.115, yUst + 0.05, 0.003], [0.1, yUst + 0.05]], { seg: K.s(64) }), 'inconel', { isim: 'merkez gaz boğazı' }));
  /* yakıtça zengin halka manifoldu */
  const yM = yE + 0.11, rM = rK + 0.05, aM = 0.05, man = [];
  for (let i = 0; i <= 18; i++) { const f = i / 18 * TAM; man.push([rM + aM * Math.cos(f), yM + aM * Math.sin(f), -1]); } man.pop();
  sal.add(K.mesh(donelGeo(THREE, man, { seg: K.s(96) }), 'inconel', { isim: 'yakıtça zengin gaz halka manifoldu' }));
  const manIc = []; for (let i = 0; i <= 14; i++) { const f = i / 14 * TAM; manIc.push([rM + 0.8 * aM * Math.cos(f), yM + 0.8 * aM * Math.sin(f)]); } manIc.pop();
  sal.add(K.bosluk(donelGeo(THREE, manIc, { seg: K.s(72) }), 'inconel'));
  for (const yy of [yM + aM * 0.2, yUst - 0.03]) sal.add(K.mesh(kaynakGeo(THREE, yy === yUst - 0.03 ? 0.17 : rM + aM * 0.95, 0.006, { seg: K.s(96) }).translate(0, yy, 0), 'paslanmaz'));
  const cvK = civatalar(K, daireKonum(rK + 0.015, K.Y ? 40 : (K.D ? 0 : 24), yE + 0.06), 0.01); if (cvK) sal.add(cvK);
  /* ── iki turbopompa (pompa altta, türbin üstte) + üstlerinde ön yakıcılar ── */
  const tpR = G.tpCap.v / 2, xTP = rK + 0.2, yTP = yE + 0.12;
  const tpO = altP(kurTurbopompa(THREE, M, { ...ortak, cap: 2 * tpR, salyangozAci: Math.PI }));
  tpO.rotation.z = -Math.PI / 2; tpO.position.set(-xTP, yTP, 0);
  const tpF = altP(kurTurbopompa(THREE, M, { ...ortak, cap: 2 * tpR, salyangozAci: Math.PI }));
  tpF.rotation.z = -Math.PI / 2; tpF.rotation.y = Math.PI; tpF.position.set(xTP, yTP, 0);
  sal.updateMatrixWorld(true);
  const port = (p, ad) => { const b = p.userData.baglanti[ad]; if (!b) return null; const v = new THREE.Vector3(...b); p.localToWorld(v); return sal.worldToLocal(v); };
  const P = (p) => ({ gir: port(p, 'giris'), cik: port(p, 'cikis'), gaz: port(p, 'gazGiris'), egz: port(p, 'egzoz') });
  const O = P(tpO), F = P(tpF);
  const pbO = altP(kurGazJeneratoru(THREE, M, { ...ortak, cap: G.onYakiciCap.v })), pbF = altP(kurGazJeneratoru(THREE, M, { ...ortak, cap: G.onYakiciCap.v }));
  pbO.position.set(-xTP - 0.02, O.egz.y + 0.42, 0.0); pbO.rotation.y = Math.PI;        // dirsek −X → türbin girişine döner
  pbF.position.set(xTP + 0.02, F.egz.y + 0.42, 0.0);
  pbO.name = 'Oksijence zengin ön yakıcı'; pbF.name = 'Yakıtça zengin ön yakıcı';
  const igO = altP(kurAtesleyici(THREE, M, { ...ortak, cap: 0.024, tur: 'torc' })), igF = altP(kurAtesleyici(THREE, M, { ...ortak, cap: 0.024, tur: 'torc' }));
  sal.updateMatrixWorld(true);
  const pO = { o: port(pbO, 'oks'), y: port(pbO, 'yak'), c: port(pbO, 'cikis'), a: port(pbO, 'atesleyici') }, pF = { o: port(pbF, 'oks'), y: port(pbF, 'yak'), c: port(pbF, 'cikis'), a: port(pbF, 'atesleyici') };
  igO.position.copy(pO.a).add(V(0, 0.03, -0.03)); igO.rotation.x = -Math.PI / 2; igF.position.copy(pF.a).add(V(0, 0.03, -0.03)); igF.rotation.x = -Math.PI / 2;
  let igC = null;
  if (surum === 1) { igC = altP(kurAtesleyici(THREE, M, { ...ortak, cap: 0.024, tur: 'torc' })); igC.position.set(0.12, yUst - 0.06, -0.14); igC.rotation.z = 0.6; }
  /* ── ana vanalar ── */
  const mov = altP(kurKureselVana(THREE, M, { ...ortak, cap: 0.06, eyleyici: 'pnomatik' })); mov.position.set(-xTP + 0.02, yTP - 0.42, -0.22); mov.rotation.y = 0.2;
  const mfv = altP(kurKureselVana(THREE, M, { ...ortak, cap: 0.05, eyleyici: 'pnomatik' })); mfv.position.set(xTP + 0.0, yTP - 0.42, -0.22); mfv.rotation.y = Math.PI - 0.2;
  sal.updateMatrixWorld(true);
  const movG = port(mov, 'giris'), movC = port(mov, 'cikis'), mfvG = port(mfv, 'giris'), mfvC = port(mfv, 'cikis');
  /* ── hatlar ── */
  const hatlar = [];
  const hat = (pts, r, renk, ad, { tur = 'sivi', mat = 'paslanmaz', donanim = true, flans = false } = {}) => {
    const p = pts.filter(Boolean).map(v => (v.isVector3 ? v.toArray() : v));
    const me = boru(K, p, r, mat, { gerilim: 0.25 }); me.name = ad; sal.add(me);
    const c = akisCizgisi(K, me.userData.egri, { n: K.Y ? 46 : 26, renk, kalin: r * 0.5, uzun: r * 3, parlak: tur === 'gaz' ? 1.4 : 1 }); sal.add(c);
    if (donanim && !K.D) sal.add(hatDonatimi(K, me.userData.egri, r, { kelepceAralik: 0.45, ilk: 0.3, kaynak: surum === 2 ? [0.25, 0.75] : [0.5] }));
    if (flans && surum === 1 && !K.D) {   // Raptor 1: cıvatalı flanş çifti (R2'de kaynak)
      const e = me.userData.egri, q = e.getPointAt(0.5), tn = e.getTangentAt(0.5), fc = flansCifti(K, { r: r * 1.02, n: K.Y ? 16 : 10 });
      fc.position.copy(q); fc.quaternion.setFromUnitVectors(V(0, 1, 0), tn); sal.add(fc);
    }
    hatlar.push({ c, tur, ad }); return me;
  };
  /* LOX: araç → LOX pompası → MOV → OR ön yakıcı; küçük kol → FR ön yakıcı */
  hat([V(O.gir.x - 0.05, O.gir.y - 0.05, O.gir.z - 0.3), V(O.gir.x, O.gir.y - 0.08, O.gir.z - 0.12), O.gir], 0.045, AKIS_RENK.lox, 'LOX giriş hattı');
  hat([O.cik, V(O.cik.x, O.cik.y - 0.05, O.cik.z - 0.08), V(movG.x - 0.05, movG.y, movG.z), movG], 0.03, AKIS_RENK.lox, 'LOX pompa çıkışı → MOV');
  hat([movC, V(movC.x - 0.12, movC.y + 0.1, movC.z - 0.06), V(pO.o.x - 0.1, pO.o.y + 0.02, pO.o.z - 0.12), pO.o], 0.028, AKIS_RENK.lox, 'MOV → OR ön yakıcı');
  hat([V(movC.x + 0.02, movC.y, movC.z), V(0, yUst + 0.12, -0.32), V(pF.o.x + 0.1, pF.o.y + 0.04, pF.o.z - 0.12), pF.o], 0.012, AKIS_RENK.lox, 'LOX → FR ön yakıcı', { donanim: false });
  /* CH₄: araç → CH₄ pompası → MFV → iniş boruları → lüle çıkış manifoldu; ceket dönüşü → FR ön yakıcı */
  const yakGir = port(oda, 'yakitGiris'), yIn = yakGir.y, rIn = Math.hypot(yakGir.x, yakGir.z);
  hat([V(F.gir.x + 0.05, F.gir.y - 0.05, F.gir.z - 0.3), V(F.gir.x, F.gir.y - 0.08, F.gir.z - 0.12), F.gir], 0.045, AKIS_RENK.ch4, 'CH₄ giriş hattı');
  hat([F.cik, V(F.cik.x, F.cik.y - 0.05, F.cik.z - 0.08), V(mfvG.x + 0.05, mfvG.y, mfvG.z), mfvG], 0.03, AKIS_RENK.ch4, 'CH₄ pompa çıkışı → MFV');
  hat([mfvC, V(mfvC.x - 0.02, mfvC.y - 0.15, mfvC.z), V(odaPt(yE - 0.55 * L) + 0.07, yE - 0.55 * L, -0.16), V(odaPt(yIn + 0.1) + 0.05, yIn + 0.12, -0.12), V(rIn * 0.95, yIn + 0.03, -0.1), yakGir], 0.026, AKIS_RENK.ch4, 'CH₄ iniş borusu (soğutma ceketi girişi)');
  const donus = V(rC + 0.08, yE - 0.07, -0.1);
  hat([donus, V(donus.x + 0.1, donus.y + 0.2, donus.z - 0.12), V(pF.y.x + 0.04, pF.y.y - 0.05, pF.y.z - 0.1), pF.y], 0.026, AKIS_RENK.ch4, 'Ceket dönüşü → FR ön yakıcı');
  hat([V(mfvC.x - 0.02, mfvC.y + 0.02, mfvC.z), V(-0.1, yUst + 0.08, -0.3), V(pO.y.x - 0.04, pO.y.y - 0.05, pO.y.z - 0.1), pO.y], 0.01, AKIS_RENK.ch4, 'CH₄ → OR ön yakıcı', { donanim: false });
  /* ön yakıcı → türbin (kısa dirsek), türbin egzozu → ana enjektör (sıcak gaz manifoldları) */
  hat([pO.c, V(pO.c.x, pO.c.y - 0.03, pO.c.z), O.gaz], 0.04, AKIS_RENK.sicakGaz, 'OR gaz → LOX türbini', { tur: 'gaz', mat: 'inconel' });
  hat([pF.c, V(pF.c.x, pF.c.y - 0.03, pF.c.z), F.gaz], 0.04, AKIS_RENK.sicakGaz, 'FR gaz → CH₄ türbini', { tur: 'gaz', mat: 'inconel' });
  hat([O.egz, V(O.egz.x, O.egz.y + 0.12, O.egz.z), V(-0.12, yUst + 0.14, 0), V(0, yUst + 0.1, 0), V(0, yUst + 0.05, 0)], 0.075, '#ffb27a', 'Oksijence zengin sıcak gaz manifoldu', { tur: 'gaz', mat: 'inconel', flans: true });
  hat([F.egz, V(F.egz.x, F.egz.y + 0.08, F.egz.z), V(rM + 0.18, yM + 0.1, -0.03), V(rM + aM * 0.9, yM, 0)], 0.07, AKIS_RENK.sicakGaz, 'Yakıtça zengin sıcak gaz manifoldu', { tur: 'gaz', mat: 'inconel', flans: true });
  /* ateşleyici hatları (kıvılcımlı torç: GOX + GCH₄ küçük hatlar) */
  for (const [ig, kaynak] of [[igO, pO.o], [igF, pF.y]]) { const a = port(ig, 'oks'), b = port(ig, 'yak'); hat([a, V(a.x, a.y + 0.04, a.z - 0.03), kaynak], 0.004, AKIS_RENK.lox, 'torç GOX hattı', { donanim: false }); hat([b, V(b.x, b.y + 0.05, b.z - 0.04), V(kaynak.x, kaynak.y - 0.02, kaynak.z)], 0.004, AKIS_RENK.ch4, 'torç CH₄ hattı', { donanim: false }); }
  /* ── TVC eyleyicileri ── */
  const eyl = [];
  for (const [ax, az, ad] of [[-1, 0, 'yunus'], [0, -1, 'sapma']]) {
    const e = K.alt(kurEyleyici(THREE, M, { ...ortak, tur: 'hidrolik', boy: 0.42, cap: 0.07 }));
    const A = V(ax * 0.3 + (az ? 0.2 : 0), -0.02, az * 0.5), B = V(ax * (rK + 0.05) + (az ? 0.05 : 0), yE + 0.0, az * (rK + 0.05));
    const tab = K.mesh(pahliKutuGeo(0.08, 0.05, 0.08, 0.008), 'titanyum', { isim: 'eyleyici bağlantı kulağı' }); tab.position.copy(A).add(V(0, 0.04, 0)); g.add(tab);
    const yaka = K.mesh(pahliKutuGeo(0.07, 0.05, 0.07, 0.008), 'titanyum', { isim: 'oda yakası kulağı' }); yaka.position.copy(B); sal.add(yaka);
    eyl.push({ e, A, B, ad });
  }
  /* ── algılayıcılar ve kablo demeti (R2 sade; R1'de fazla algılayıcı) ── */
  const kutu = K.mesh(pahliKutuGeo(0.12, 0.08, 0.05, 0.008), 'siyahAnot', { isim: 'motor denetleyici bağlantı kutusu' }); kutu.position.set(0.05, yUst - 0.02, -0.42); sal.add(kutu);
  const alg = (p, n) => { const a = new THREE.Group(); a.position.copy(p); a.quaternion.setFromUnitVectors(V(0, 1, 0), n.clone().normalize()); a.add(K.mesh(somunGeo(THREE, 0.022, 0.012), 'paslanmaz'), K.mesh(cylGeoY(0.008, 0.008, 0.05, 12).translate(0, 0.035, 0), 'paslanmaz', { isim: 'algılayıcı' })); const k = konnektor(K, { r: 0.007 }); k.position.y = 0.06; a.add(k); sal.add(a); return p.clone().addScaledVector(n.clone().normalize(), 0.07); };
  const aP = [alg(V(-0.1, yUst - 0.1, -0.2), V(-0.3, 1, -0.7)), alg(V(pbO.position.x, pbO.position.y - 0.12, -0.05), V(0, 0, -1)), alg(V(pbF.position.x, pbF.position.y - 0.12, -0.05), V(0, 0, -1))];
  if (surum === 1) aP.push(alg(V(-(rC + 0.04), yE - 0.1, -0.08), V(-1, 0, -0.4)), alg(V(rC + 0.04, yE - 0.18, -0.1), V(1, 0, -0.6)), alg(V(0.2, yUst - 0.12, -0.18), V(0.3, 1, -0.6)));
  if (!K.D) {
    const kp = kutu.position;
    for (const a of aP) sal.add(kabloDemeti(K, [kp.toArray(), [(kp.x + a.x) / 2, Math.max(kp.y, a.y) + 0.05, (kp.z + a.z) / 2 - 0.05], a.toArray()], { r: 0.005, n: 2, baglar: 3 }));
    for (const s of [-1, 1]) sal.add(destekBraketi(K, [s * (rK + 0.02), yE + 0.03, -0.04], [s * (xTP - 0.08), yTP - 0.1, -0.02], { kalin: 0.01, genis: 0.03 }));
  }
  /* ── çıkış düğümü ── */
  const cikisYsal = yE - L, cikisY = sal.position.y + cikisYsal;
  const cik = new THREE.Object3D(); cik.name = 'cikis'; cik.position.y = cikisYsal; sal.add(cik);
  const Wv = new THREE.Vector3();
  const ayarla = ({ t = 0, yunus = 0, sapma = 0, ...ek } = {}) => {   // imzada yalnız geometriyi hareket ettirenler (birleştirme sınaması)
    const yanma = ek.yanma ?? 0, akis = ek.akis ?? yanma, ates = ek.ates ?? -1;
    gim.userData.ayarla({ yunus, sapma }); sal.rotation.set(yunus, 0, sapma); sal.updateMatrix(); sal.updateMatrixWorld(true);
    for (const { e, A, B } of eyl) { Wv.copy(B); sal.localToWorld(Wv); g.worldToLocal(Wv); e.userData.yerlestir(A, Wv.clone()); }
    oda.userData.ayarla({ yanma, t, akis });
    pbO.userData.ayarla({ yanma, t }); pbF.userData.ayarla({ yanma, t });
    for (const ig of [igO, igF, igC]) ig?.userData.ayarla({ ates, t });
    tpO.userData.ayarla({ aci: t * 30 * akis, t, akis, sicak: yanma }); tpF.userData.ayarla({ aci: -t * 34 * akis, t, akis, sicak: yanma });
    mov.userData.ayarla({ acik: akis > 0 ? 1 : 0, t, akis }); mfv.userData.ayarla({ acik: akis > 0 ? 1 : 0, t, akis });
    for (const { c, tur } of hatlar) c.userData.ayarla({ t, hiz: tur === 'gaz' ? 0.9 : 0.5, yogun: tur === 'gaz' ? yanma : akis });
    return { yanma, akis };
  };
  ayarla({});
  const tip = surum === 1 ? 'Raptor 1' : 'Raptor 2';
  return K.bitir({ ad: 'motor:' + tip,
    kaynak: 'Wikipedia "SpaceX Raptor" ve Everyday Astronaut 14.07.2022 (erişim 2026-12-05): FFSC akış yolu, 300 bar, 1,3 m çap, R1→R2 farkları, ±15° gimbal. re varsayım, ε türetilmiş; ön yakıcı/turbopompa yerleşimi ve ölçüleri gösterim.',
    olcek: 1, baglanti: { yapi: [0, 0, 0], cikis: [0, cikisY, 0] }, ayarla,
    parcalar: { sal, oda, gim, tpO, tpF, pbO, pbF, mov, mfv, hatlar, cikis: cik, yE, yUst, L, rt, re, eps, rC, xTP },
    ek: { motor: { tip, baglanti: [0, 0, 0], olcek: 1, cikisY, re, eps } } });
}
