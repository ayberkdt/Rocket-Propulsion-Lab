/* merlin.mjs — kurMerlin1D: SpaceX Merlin 1D (deniz seviyesi) ve Merlin 1D Vacuum montajı (2026-12-05).
 *
 * Yapı (gaz jeneratörlü açık çevrim, LOX / RP-1):
 *   gimbal yatağı → itki pulu + LOX kubbesi → pintle enjektör → rejeneratif soğutmalı bakır gömlekli oda ve lüle
 *   (RP-1 lüle çıkışındaki manifolddan girer, enjektöre doğru ters akar) → tek milli turbopompa (türbin altta, RP-1 çarkı
 *   ortada, LOX çarkı üstte) → GG → kısa, kara türbin egzozu (lüle yanından atılır) → MOV / MFV → TEA-TEB kartuşu →
 *   RP-1 ile çalışan iki hidrolik TVC eyleyicisi → ısı kalkanı arayüz halkası ve körüğü; kablo demeti, algılayıcılar.
 *   vakum: true → MVac: ε 165, rejeneratif bölüm ε ≈ 12,9'da biter, ışınımla soğutulan niyobyum uzantı, egzoz halka
 *   manifoldu (gösterim).
 *
 * KAYNAKLAR (erişim 2026-12-05):
 *   Wikipedia "SpaceX Merlin" (https://en.wikipedia.org/wiki/SpaceX_Merlin): 1D çıkış çapı 0,92 m, pc 9,7 MPa,
 *   pintle enjektör, tek mil çift çark turbopompa, TEA-TEB ateşleme, rejeneratif (kerosen) soğutma, MVac çıkış çapı 3,3 m,
 *   ε 165, niyobyum uzantı; 1C boyu 2,92 m (1D boyu kaynakta yok). EA, 14.07.2022: Merlin gimbal ±5°.
 *   rt = (3,3/2)/√165 = 0,1285 m TÜRETİLMİŞ; deniz seviyesi ε = (0,46/rt)² = 12,8 TÜRETİLMİŞ (kaynaktaki "ε 16" 2011 hedefidir:
 *   0,92 m çıkış ve 9,7 MPa ile 16 alınırsa ideal itki 657 kN çıkar, 845 kN tutmaz — roket_motor_3b/model.mjs tutarlilik()).
 *   ec = 3, gimbal genişliği 0,30 m, turbopompa ve GG ölçüleri, hat yolları, eyleyici konumları VARSAYIM / GÖSTERİM.
 *
 * Sözleşme: parça kütüphanesi (kurXxx(THREE, M, secenek) → Group; userData ad/kaynak/olcek/baglanti/ayarla/kesit/ucgen/cizim)
 * ve roket_arac_3b/motor.mjs: ad 'motor:Merlin 1D' (MVac: 'motor:MVac'), userData.motor = { tip, baglanti, olcek, cikisY, re },
 * yerel köken gimbal tepesi, lüle −Y, 'cikis' alt nesnesi y = cikisY'de (gimbal ile birlikte döner), ölçek 1 = metre. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, AKIS_RENK, TAM, akisCizgisi, boru, hatDonatimi, kabloDemeti, destekBraketi, pahliKutuGeo, konnektor, somunGeo, kaynakGeo } from './temel.mjs';
import { kurItkiOdasi, kurGazJeneratoru, kurAtesleyici } from './yanma.mjs';
import { kurPintle } from './enjektor.mjs';
import { kurTurbopompa } from './turbopompa.mjs';
import { kurKureselVana } from './vana.mjs';
import { kurGimbal, kurEyleyici } from './yapi.mjs';
import { flansCifti } from './borulama.mjs';

/** Geometri sabitleri (metre). tur: kaynak | türetilmiş | varsayım. */
export const MERLIN_GEO = Object.freeze({
  rt: { v: 1.65 / Math.sqrt(165), tur: 'türetilmiş', not: 'MVac De 3,3 m ve ε 165 → rt = (De/2)/√ε' },
  reDeniz: { v: 0.46, tur: 'kaynak', not: 'Merlin 1D çıkış çapı 0,92 m (Wikipedia)' },
  reVakum: { v: 1.65, tur: 'kaynak', not: 'MVac çıkış çapı 3,3 m (Wikipedia)' },
  epsRegVakum: { v: 12.9, tur: 'varsayım', not: 'rejeneratif bölüm deniz seviyesi lülesi boyunca; uzantı ε ≈ 12,9\'da başlar' },
  ec: { v: 3, tur: 'varsayım', not: 'daralma oranı, kaynak yok' },
  gimbalCap: { v: 0.30, tur: 'varsayım', not: 'gimbal yatağı genişliği' },
  tpCap: { v: 0.11, tur: 'varsayım', not: 'turbopompa çark uç çapı' },
  ggCap: { v: 0.07, tur: 'varsayım', not: 'GG oda iç çapı' },
});

/**
 * secenek: detay ('orta' varsayılan), vakum (false), kesitTur ('yarim'), duzlemler, birlestir, isiKalkani (true).
 * ayarla({ t, yanma 0..1, akis 0..1, yunus, sapma (rad), ates (s; TEA-TEB ateşlemesinden beri, < 0 bekliyor), vana 0..1 }).
 */
export function kurMerlin1D(THREE, M, secenek = {}) {
  const vakum = !!secenek.vakum, detay = secenek.detay ?? 'orta', G = MERLIN_GEO;
  const rt = G.rt.v, re = vakum ? G.reVakum.v : G.reDeniz.v, eps = (re / rt) ** 2, Dg = G.gimbalCap.v;
  const K = kurucu(THREE, M, { ...secenek, detay, olcek: vakum ? 4.5 : 2.6, kesitTur: secenek.kesitTur ?? 'yarim' }), g = K.kok;
  const ortak = { detay, duzlemler: K.duzlemler, ...(secenek.birlestir != null ? { birlestir: secenek.birlestir } : {}) };
  /* gimbal: üst çatal kökte (y = 0 tepe); salınan grup kardan merkezinde döner */
  const gim = K.alt(kurGimbal(THREE, M, { ...ortak, cap: Dg })); gim.position.y = -0.5 * Dg;
  const sal = new THREE.Group(); sal.name = 'salınan motor'; sal.position.y = -0.5 * Dg; g.add(sal);
  const yUst = -0.55 * Dg, yE = yUst - 0.26;                       // salınan çerçevede: itki pulu tabanı, enjektör yüzü
  const altP = (p) => { K.alt(p); sal.add(p); return p; };   // K.alt köke ekler (kesit/vurgu iletimi); salınan gruba taşı
  /* ── itki odası ── */
  const temper = (L) => [[-L, 520], [-0.62 * L, 640], [-0.38 * L, 780], [-0.2 * L, 700], [0, 560]];   // dış ceket temper rengi (gösterim)
  const odaSec = vakum ? { epsReg: G.epsRegVakum.v, uzanti: 'niyobyum', uzantiTup: false, boy: 0.75 } : { epsReg: eps, boy: 0.9 };   // Rao boy kesri 0,9 (varsayım; 1D boyu kaynakta yok)
  const oda = altP(kurItkiOdasi(THREE, M, { ...ortak, rt, eps, ec: G.ec.v, ...odaSec, disMalz: 'fircaInconel', disIsil: temper, akisRenk: AKIS_RENK.rp1 }));
  oda.position.y = yE;
  const op = oda.userData.parcalar, L = op.L, rC = op.rC;
  /* ── LOX kubbesi + itki pulu (dönel; kesitte kubbe boşluğu) ── */
  const rK = rC + 0.05, kub = [[0, yUst], [0.14, yUst, 0.004], [0.14, yUst - 0.035, 0.01]];
  for (let i = 1; i <= 10; i++) { const a = i / 10 * Math.PI / 2; kub.push([0.12 + (rK - 0.12) * Math.sin(a), yUst - 0.035 - (yUst - 0.035 - yE - 0.05) * (1 - Math.cos(a)), -1]); }
  kub.push([rK + 0.03, yE + 0.05, 0.004], [rK + 0.03, yE, 0.004], [0, yE]);
  sal.add(K.mesh(donelGeo(THREE, kub, { seg: K.s(96) }), 'paslanmaz', { isim: 'LOX kubbesi' }));
  const kubIc = [[0, yUst - 0.03]]; for (let i = 0; i <= 10; i++) { const a = i / 10 * Math.PI / 2; kubIc.push([0.1 + (rK - 0.13) * Math.sin(a), yUst - 0.045 - (yUst - 0.045 - yE - 0.06) * (1 - Math.cos(a))]); }
  kubIc.push([0, yE + 0.06]); sal.add(K.bosluk(donelGeo(THREE, kubIc, { seg: K.s(72) })));
  sal.add(K.mesh(kaynakGeo(THREE, 0.125, 0.006, { seg: K.s(96) }).translate(0, yUst - 0.035, 0), 'paslanmaz'));
  const cvK = civatalar(K, daireKonum(rK + 0.015, K.Y ? 36 : (K.D ? 0 : 24), yE + 0.05), 0.01); if (cvK) sal.add(cvK);
  /* pintle enjektör (gövde yarıçapı 2,4·D ≤ oda yarıçapı) */
  const pin = altP(kurPintle(THREE, M, { ...ortak, cap: rC / 2.6 })); pin.position.y = yE;
  /* ── turbopompa: mil dikey, LOX çarkı üstte (ek gövde), RP-1 çarkı ve türbin alttan ── */
  const tpR = G.tpCap.v / 2, xTP = rC + 0.30;
  const tp = altP(kurTurbopompa(THREE, M, { ...ortak, cap: 2 * tpR, salyangozAci: Math.PI, kesitTur: 'yarim' }));
  tp.rotation.z = Math.PI / 2; tp.position.set(xTP, yE - 0.02, -0.04);
  sal.updateMatrixWorld(true); g.updateMatrixWorld(true);
  const port = (p, ad) => { const b = p.userData.baglanti[ad]; if (!b) return null; const v = new THREE.Vector3(...b); p.localToWorld(v); return sal.worldToLocal(v); };
  const tGir = port(tp, 'giris'), tCik = port(tp, 'cikis'), tGaz = port(tp, 'gazGiris'), tEgz = port(tp, 'egzoz');
  /* LOX çarkı gövdesi: salyangoz halkası + giriş boğazı + mil kaplini (gösterim) */
  const yL = tGir.y + 0.07, lox = new THREE.Group(); lox.position.set(tGir.x, yL, tGir.z); sal.add(lox);
  lox.add(K.mesh(donelGeo(THREE, [[0.018, -0.07], [0.034, -0.07, 0.004], [0.034, -0.035, 0.004], [0.075, -0.03, 0.01], [0.092, -0.005, -1], [0.092, 0.02, -1], [0.07, 0.04, 0.01], [0.045, 0.045, 0.006], [0.045, 0.1, 0.004], [0.058, 0.1, 0.003], [0.058, 0.12, 0.003], [0.035, 0.12], [0.035, 0.05, 0], [0.018, 0.04]], { seg: K.s(64) }), 'aluminyum', { isim: 'LOX pompası gövdesi' }));
  lox.add(K.bosluk(donelGeo(THREE, [[0.02, -0.03], [0.07, -0.02], [0.08, 0.005, -1], [0.065, 0.03], [0.034, 0.04], [0.034, 0.12], [0.02, 0.12]], { seg: K.s(48) }), 'aluminyum'));
  const sarmal = []; for (let i = 0; i <= 24; i++) { const a = i / 24 * 1.6 * Math.PI, rr = 0.088 + 0.012 * i / 24; sarmal.push([Math.cos(a) * rr, 0.005, Math.sin(a) * rr]); }
  sarmal.push([0.11, 0.005, -0.05], [0.13, 0.005, -0.12]);
  lox.add(boru(K, sarmal, 0.024, 'aluminyum', { gerilim: 0.2 }));
  const cvL = civatalar(K, daireKonum(0.05, K.Y ? 12 : 0, 0.12), 0.006); if (cvL) lox.add(cvL);
  const loxCik = new THREE.Vector3(tGir.x + 0.13, yL + 0.005, tGir.z - 0.12), loxGir = new THREE.Vector3(tGir.x, yL + 0.12, tGir.z);
  /* ── GG + TEA-TEB ── */
  const gg = altP(kurGazJeneratoru(THREE, M, { ...ortak, cap: G.ggCap.v })); gg.position.set(xTP - 0.17, yE + 0.05, -0.24); gg.rotation.y = -Math.PI / 2;
  const tea = altP(kurAtesleyici(THREE, M, { ...ortak, cap: 0.028, tur: 'teateb' })); tea.position.set(xTP + 0.1, yE + 0.12, -0.2);
  /* ── ana vanalar (pnömatik değil, RP-1 hidroliği; gövde aynı sınıf) ── */
  const mov = altP(kurKureselVana(THREE, M, { ...ortak, cap: 0.05, eyleyici: 'pnomatik' })); mov.position.set(0.22, yUst - 0.02, -0.26); mov.rotation.y = 0.3;
  const mfv = altP(kurKureselVana(THREE, M, { ...ortak, cap: 0.045, eyleyici: 'pnomatik' })); mfv.position.set(xTP + 0.06, yE - 0.36, -0.12); mfv.rotation.z = -Math.PI / 2;
  sal.updateMatrixWorld(true);
  const odaPt = (yy) => { const d = op.disKontur; let best = d[0]; for (const p of d) if (Math.abs(p[1] + yE - yy) < Math.abs(best[1] + yE - yy)) best = p; return best[0]; };   // dış ceket yarıçapı
  /* ── hatlar ── */
  const hatlar = [];
  const hat = (pts, r, renk, ad, { tur = 'sivi', mat = 'paslanmaz', donanim = true } = {}) => {
    const p = pts.filter(Boolean).map(v => (v.isVector3 ? v.toArray() : v));
    const me = boru(K, p, r, mat, { gerilim: 0.25 }); me.name = ad; sal.add(me);
    const c = akisCizgisi(K, me.userData.egri, { n: K.Y ? 46 : 26, renk, kalin: r * 0.5, uzun: r * 3, parlak: tur === 'gaz' ? 1.4 : 1 }); sal.add(c);
    if (donanim && !K.D) sal.add(hatDonatimi(K, me.userData.egri, r, { kelepceAralik: 0.4, ilk: 0.3, kaynak: [0.55] }));
    hatlar.push({ c, tur, ad }); return me;
  };
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const movG = port(mov, 'giris'), movC = port(mov, 'cikis'), mfvG = port(mfv, 'giris'), mfvC = port(mfv, 'cikis');
  const kubbeGir = V(0.1, yUst - 0.05, -0.08), yakGir = port(oda, 'yakitGiris');
  /* LOX: araç hattı → LOX çarkı; çark çıkışı → MOV → kubbe */
  hat([V(loxGir.x, yUst + 0.1, loxGir.z), V(loxGir.x, yUst + 0.0, loxGir.z), loxGir], 0.04, AKIS_RENK.lox, 'LOX giriş hattı');
  hat([loxCik, V(loxCik.x - 0.05, loxCik.y + 0.05, loxCik.z - 0.06), V(movG.x + 0.08, movG.y, movG.z - 0.02), movG], 0.026, AKIS_RENK.lox, 'LOX pompa çıkışı');
  hat([movC, V(movC.x - 0.06, movC.y - 0.01, movC.z + 0.05), V(kubbeGir.x + 0.02, kubbeGir.y + 0.04, kubbeGir.z - 0.04), kubbeGir], 0.026, AKIS_RENK.lox, 'LOX kubbe hattı');
  /* RP-1: araç hattı → RP-1 çarkı (yandan); çıkış → MFV → lüle çıkış manifoldu (iniş borusu) */
  const rpGir = V(tGir.x, tGir.y + 0.015, tGir.z);
  hat([V(rpGir.x + 0.24, yUst + 0.1, rpGir.z + 0.02), V(rpGir.x + 0.2, rpGir.y + 0.03, rpGir.z + 0.02), V(rpGir.x + 0.06, rpGir.y, rpGir.z), rpGir], 0.034, AKIS_RENK.rp1, 'RP-1 giriş hattı');
  hat([tCik, V(tCik.x + 0.03, tCik.y - 0.06, tCik.z - 0.04), V(mfvG.x, mfvG.y + 0.06, mfvG.z), mfvG], 0.024, AKIS_RENK.rp1, 'RP-1 pompa çıkışı');
  const yIn = yakGir.y, rIn = Math.hypot(yakGir.x, yakGir.z);
  hat([mfvC, V(mfvC.x, mfvC.y - 0.12, mfvC.z), V(odaPt(yE - 0.9 * L) + 0.07, yE - 0.55 * L, -0.12), V(odaPt(yE - 0.85 * L) + 0.05, yIn + 0.12, -0.1), V(rIn * 0.94, yIn + 0.03, -0.12), yakGir], 0.022, AKIS_RENK.rp1, 'RP-1 iniş borusu (soğutma ceketi girişi)');
  /* GG beslemesi ve türbin sürüşü */
  const ggO = port(gg, 'oks'), ggY = port(gg, 'yak'), ggC = port(gg, 'cikis'), ggA = port(gg, 'atesleyici');
  hat([V(movG.x + 0.04, movG.y - 0.02, movG.z), V(ggO.x + 0.02, ggO.y + 0.06, ggO.z), ggO], 0.009, AKIS_RENK.lox, 'GG LOX hattı', { donanim: false });
  hat([V(tCik.x + 0.02, tCik.y - 0.03, tCik.z - 0.02), V(ggY.x, ggY.y - 0.04, ggY.z - 0.05), ggY], 0.009, AKIS_RENK.rp1, 'GG RP-1 hattı', { donanim: false });
  hat([ggC, V(ggC.x + 0.04, ggC.y - 0.02, ggC.z + 0.04), V(tGaz.x, tGaz.y + 0.05, tGaz.z - 0.04), tGaz], 0.03, AKIS_RENK.sicakGaz, 'GG gazı → türbin', { tur: 'gaz', mat: 'inconel' });
  const teaC = port(tea, 'cikis');
  hat([teaC, V(teaC.x - 0.02, teaC.y - 0.04, teaC.z), ggA], 0.005, AKIS_RENK.teateb, 'TEA-TEB → GG', { donanim: false });
  hat([teaC, V(teaC.x - 0.1, teaC.y + 0.02, teaC.z + 0.05), V(0.05, yUst - 0.03, -0.05)], 0.005, AKIS_RENK.teateb, 'TEA-TEB → ana oda', { donanim: false });
  /* türbin egzozu: kısa, kara boru; lüle yanından aşağı atılır (MVac: uzantı başındaki halka manifolda) */
  let egzUc, ggJet = null;
  if (!vakum) {
    const yAlt = yE - 0.62 * L, xA = odaPt(yAlt) + 0.13;
    const yol = [tEgz, V(tEgz.x + 0.01, tEgz.y - 0.12, tEgz.z), V(xA + 0.02, yAlt + 0.25, -0.05), V(xA, yAlt, -0.05)];
    hat(yol, 0.055, AKIS_RENK.sicakGaz, 'türbin egzozu', { tur: 'gaz', mat: 'siyahBoya' });
    egzUc = new THREE.Group(); egzUc.position.set(xA, yAlt, -0.05); sal.add(egzUc);
    egzUc.add(K.mesh(donelGeo(THREE, [[0.055, 0.03], [0.062, 0.03, 0.003], [0.062, 0.0, 0], [0.085, -0.09, 0], [0.079, -0.09], [0.05, 0.0]], { seg: K.s(40) }), 'siyahBoya', { isim: 'egzoz ağzı' }));
    /* GG egzoz jeti: gaz jeneratörü yakıtça zengin yanar (türbin giriş sıcaklığını sınırlamak için), türbinden çıkan gaz kurum ve yanmamış
       RP-1 taşır. Lüle yanından atıldığında çıkışta havayla karışıp kısmen yanar (turuncu çekirdek), aşağıda koyu kurum sütununa döner (görünüm
       GÖSTERİM, görüntü kaynağıyla karşılaştırılmadı). Jet açılır koni (yarı açı ≈ 7°), boy GÖSTERİM; MVac'ta yoktur (egzoz
       uzantı manifolduna gider). Kesit düzlemi bu jete uygulanmaz (gaz, katı değil). */
    { const jL = 1.7, geo = new THREE.CylinderGeometry(0.075, 0.075 + jL * Math.tan(7 * Math.PI / 180), jL, 28, 20, true); geo.translate(0, -jL / 2 - 0.09, 0);
      /* sınır kutusu yalnız egzoz ağzı: Box3.setFromObject (karşılaştırmadaki motor boyu etiketi, çerçeveleme, zemine oturtma) gazı
         katı gövde saymasın. Jetin tam kutusu motoru 2,50 m'den 3,57 m'ye uzatıyordu (node ölçümü; karşılaştırma etiketi "3,6 m" yazıyordu).
         frustumCulled false olduğundan görünürlük etkilenmez. cerceve() kutuyu yeniden hesaplar; onu aşağıdaki userData.akis atlatır. */
      geo.boundingBox = new THREE.Box3(new THREE.Vector3(-0.09, -0.1, -0.09), new THREE.Vector3(0.09, 0.0, 0.09));
      const mz = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uYanma: { value: 0 } }, transparent: true, depthWrite: false, side: THREE.DoubleSide,
        vertexShader: 'varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv = uv; vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }',
        fragmentShader: [
          'uniform float uT; uniform float uYanma; varying vec2 vUv; varying vec3 vN; varying vec3 vV;',
          'float hs(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }',
          'float gr(vec2 p, float P){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); float x0 = mod(i.x, P), x1 = mod(i.x + 1.0, P);',
          '  return mix(mix(hs(vec2(x0, i.y)), hs(vec2(x1, i.y)), f.x), mix(hs(vec2(x0, i.y + 1.0)), hs(vec2(x1, i.y + 1.0)), f.x), f.y); }',
          'void main(){',
          '  float s = 1.0 - vUv.y;',
          '  float tur = 0.6 * gr(vec2(vUv.x * 6.0, s * 6.0 - uT * 4.0), 6.0) + 0.4 * gr(vec2(vUv.x * 12.0, s * 13.0 - uT * 7.0), 12.0);',
          '  float kenar = pow(abs(dot(normalize(vN), normalize(vV))), 1.3);',
          '  float a = kenar * smoothstep(0.0, 0.06, s) * (1.0 - smoothstep(0.5, 1.0, s)) * (0.12 + 0.88 * smoothstep(0.3, 0.8, tur)) * uYanma;',
          '  float sicak = (1.0 - smoothstep(0.02, 0.34, s)) * (0.45 + 0.55 * tur);',
          '  vec3 c = mix(vec3(0.075, 0.065, 0.06), vec3(1.0, 0.48, 0.14) * 1.7, sicak);',
          '  gl_FragColor = vec4(c, clamp(a * (0.75 + 0.25 * sicak), 0.0, 0.9));',
          '}'].join(String.fromCharCode(10)) });
      const jet = new THREE.Mesh(geo, mz); jet.name = 'GG egzoz jeti (kurumlu, kısmen yanan)'; jet.renderOrder = 3; jet.castShadow = false; jet.receiveShadow = false; jet.frustumCulled = false;
      jet.userData.akis = true;   // akış/gaz ağı sözleşmesi (enjektor2, rcs jetleri gibi): cerceve() bunu çerçeveye katmaz ve sınır kutusunu yeniden hesaplamaz
      egzUc.add(jet); ggJet = mz; }
  } else {
    const yM = yE + oda.userData.parcalar.regSon[1] + 0.03, rM = oda.userData.parcalar.regSon[0] + 0.12;
    const man = []; for (let i = 0; i <= 18; i++) { const f = i / 18 * TAM; man.push([rM + 0.05 * Math.cos(f), yM + 0.05 * Math.sin(f), -1]); } man.pop();
    sal.add(K.mesh(donelGeo(THREE, man, { seg: K.s(96) }), 'siyahBoya', { isim: 'egzoz halka manifoldu (gösterim)' }));
    hat([tEgz, V(tEgz.x + 0.01, tEgz.y - 0.1, tEgz.z), V(rM * 0.9, yM + 0.12, -0.12), V(rM * 0.98, yM + 0.04, -0.06)], 0.05, AKIS_RENK.sicakGaz, 'türbin egzozu', { tur: 'gaz', mat: 'siyahBoya' });
  }
  /* ── TVC: iki hidrolik eyleyici (RP-1 basıncıyla); kök kökte (sabit), uç oda yakasında (salınır) ── */
  const eyl = [];
  for (const [ax, az, ad] of [[-1, 0, 'yunus'], [0, -1, 'sapma']]) {
    const e = K.alt(kurEyleyici(THREE, M, { ...ortak, tur: 'hidrolik', boy: 0.36, cap: 0.06 }));
    const zK = az ? 0 : -0.07;   // yunus eyleyicisi kesit düzleminin (z = 0) hemen arkasında: yarım kesitte mili kaybolmasın
    const A = V(ax * 0.40, -0.02, az * 0.40 + zK), B = V(ax * (rK + 0.06), yE + 0.02, az * (rK + 0.06) + zK);
    const tab = K.mesh(pahliKutuGeo(0.08, 0.05, 0.08, 0.008), 'titanyum', { isim: 'eyleyici bağlantı kulağı' }); tab.position.copy(A).add(V(0, 0.04, 0)); g.add(tab);
    const yaka = K.mesh(pahliKutuGeo(0.07, 0.05, 0.07, 0.008), 'titanyum', { isim: 'oda yakası kulağı' }); yaka.position.copy(B).add(V(-ax * 0.02, 0, -az * 0.02)); sal.add(yaka);
    eyl.push({ e, A, B, ad });
    /* RP-1 hidrolik hortumları: pompa çıkış tapı → servo valf (salınan çerçevede, yaklaşık) */
    hat([V(tCik.x, tCik.y - 0.02, tCik.z - 0.05), V(0.1, yE + 0.08, -0.3), V(ax * 0.3 + (az ? 0.05 : 0), yE + 0.1, az * 0.3 + (ax ? -0.05 : 0))], 0.006, AKIS_RENK.rp1, `TVC hidrolik hattı (${ad})`, { donanim: false });
  }
  /* ── ısı kalkanı arayüzü: boğaz altında halka + kırışık körük (gösterim) ── */
  if (secenek.isiKalkani !== false) {
    const yH = yE + op.yBogaz - 0.12, rH = odaPt(yH) + 0.012, kor = [];
    kor.push([rH, yH - 0.02], [rH + 0.035, yH - 0.02, 0.004], [rH + 0.035, yH + 0.02, 0.004], [rH, yH + 0.02]);
    sal.add(K.mesh(donelGeo(THREE, kor, { seg: K.s(96) }), 'titanyum', { isim: 'ısı kalkanı arayüz halkası' }));
    /* körük (boot): oda boğazından oktaweb ısı kalkanına uzanan esnek yalıtım örtüsü. Profil sarkık (gimbal payı için bol bırakılmış
     * kumaş), dört çevresel akordeon kıvrımı, 3,5 cm dolgu kalınlığı; açıya göre 20 dikiş kıvrımı aşağı sarkar. Huni biçimi:
     * boğaz altındaki halkadan ısı kalkanı deliğine ~50° yükselir (yandan bakışta kanat değil etek okunsun). Biçim GÖSTERİM. */
    const N = 40, alt = [], ust = [], kal = 0.035;
    for (let j = 0; j <= N; j++) {
      const u = j / N, r = rH + 0.03 + 0.25 * u, w = Math.sin(Math.PI * u);
      const y = yH + 0.02 + 0.30 * u - 0.04 * w + 0.016 * Math.sin(2 * Math.PI * 4 * u) * w;
      alt.push([r + 0.012 * Math.sin(2 * Math.PI * 4 * u) * w, y]); ust.push([r - 0.02 * (0.4 + 0.6 * w), y + kal * (0.6 + 0.4 * w)]);
    }
    const bg = donelGeo(THREE, [...alt, ...ust.reverse()], { seg: K.s(160), kose: 2 }), bp = bg.attributes.position;
    for (let i = 0; i < bp.count; i++) {
      const x = bp.getX(i), z = bp.getZ(i), r = Math.hypot(x, z), f = Math.atan2(x, z), u = Math.min(1, Math.max(0, (r - rH - 0.03) / 0.25));
      const w = Math.sin(Math.PI * u), c = 0.5 + 0.5 * Math.cos(f * 20), k = 1 + 0.03 * Math.sin(f * 20) * w;
      bp.setX(i, x * k); bp.setZ(i, z * k); bp.setY(i, bp.getY(i) - 0.03 * c * c * w);
    }
    bg.computeVertexNormals();
    /* örtü tonu: koyu gri-bej yalıtım kumaşı (seramik beyazı alev ışığında düz beyaz levha gibi parlıyordu; gösterim) */
    const bt = (M.seramik ?? K.E.seramik).clone(); bt.color.set(0x4a4540); bt.roughness = 0.97; bt.metalness = 0;
    if (bt.emissive) bt.emissive.set(0x000000); if ('envMapIntensity' in bt) bt.envMapIntensity = 0.35; if ('clearcoat' in bt) bt.clearcoat = 0;
    sal.add(K.mesh(bg, bt, { isim: 'ısı kalkanı körüğü (yalıtım battaniyesi)' }));
  }
  /* ── algılayıcılar, kablo demeti, bağlantı kutusu, braketler ── */
  const kutu = K.mesh(pahliKutuGeo(0.11, 0.08, 0.05, 0.008), 'siyahAnot', { isim: 'motor bağlantı kutusu' }); kutu.position.set(xTP - 0.02, yE + 0.2, -0.36); sal.add(kutu);
  const alg = (p, n) => { const a = new THREE.Group(); a.position.copy(p); a.quaternion.setFromUnitVectors(V(0, 1, 0), n.clone().normalize()); a.add(K.mesh(somunGeo(THREE, 0.022, 0.012), 'paslanmaz'), K.mesh(cylGeoY(0.008, 0.008, 0.05, 12).translate(0, 0.035, 0), 'paslanmaz', { isim: 'basınç algılayıcı' })); const k = konnektor(K, { r: 0.007 }); k.position.y = 0.06; a.add(k); sal.add(a); return p.clone().addScaledVector(n.clone().normalize(), 0.07); };
  const aP = [alg(V(-0.12, yUst - 0.08, -0.16), V(-0.4, 1, -0.6)), alg(V(-(rC + 0.035), yE - 0.08, -0.06), V(-1, 0, -0.2)), alg(V(tGaz.x + 0.06, tGaz.y - 0.02, tGaz.z - 0.05), V(0.3, 0.2, -1)), alg(V(rC + 0.04, yE - 0.12, -0.12), V(0.6, 0, -1))];
  if (!K.D) {
    const kp = kutu.position.clone();
    sal.add(kabloDemeti(K, [kp.toArray(), [kp.x - 0.1, kp.y + 0.02, kp.z + 0.02], [aP[0].x + 0.05, aP[0].y + 0.02, aP[0].z - 0.05], aP[0].toArray()], { r: 0.006, n: 3, baglar: 4 }));
    sal.add(kabloDemeti(K, [kp.toArray(), [kp.x - 0.2, kp.y - 0.15, kp.z + 0.1], [aP[1].x - 0.02, aP[1].y, aP[1].z - 0.08], aP[1].toArray()], { r: 0.005, n: 3, baglar: 4 }));
    sal.add(kabloDemeti(K, [kp.toArray(), [kp.x + 0.08, kp.y - 0.1, kp.z + 0.05], aP[2].toArray()], { r: 0.005, n: 2, baglar: 3 }));
    sal.add(kabloDemeti(K, [kp.toArray(), [kp.x + 0.02, kp.y - 0.2, kp.z + 0.1], aP[3].toArray()], { r: 0.005, n: 2, baglar: 3 }));
    sal.add(destekBraketi(K, [rC + 0.03, yE - 0.06, -0.03], [tp.position.x - 0.06, tp.position.y - 0.05, tp.position.z], { kalin: 0.01, genis: 0.03 }));
    sal.add(destekBraketi(K, [rC + 0.03, yE + 0.03, -0.12], [gg.position.x, gg.position.y - 0.02, gg.position.z + 0.04], { kalin: 0.008, genis: 0.025 }));
    const fc = flansCifti(K, { r: 0.04, n: K.Y ? 12 : 8 }); fc.position.set(loxGir.x, yUst + 0.1, loxGir.z); sal.add(fc);
    const fr = flansCifti(K, { r: 0.034, n: K.Y ? 12 : 8 }); fr.position.set(rpGir.x + 0.24, yUst + 0.1, rpGir.z + 0.02); sal.add(fr);
  }
  /* ── çıkış düğümü (plüm bağlantısı) ── */
  const cikisYsal = yE - L, cikisY = sal.position.y + cikisYsal;
  const cik = new THREE.Object3D(); cik.name = 'cikis'; cik.position.y = cikisYsal; sal.add(cik);
  const Wv = new THREE.Vector3();
  /* imzada yalnız geometriyi hareket ettiren anahtarlar (birleştirme sınaması bunları dener; ötekiler malzeme / akış) */
  const ayarla = ({ t = 0, yunus = 0, sapma = 0, ...ek } = {}) => {
    const yanma = ek.yanma ?? 0, akis = ek.akis ?? yanma, ates = ek.ates ?? -1, vana = ek.vana ?? (akis > 0 ? 1 : 0);
    gim.userData.ayarla({ yunus, sapma }); sal.rotation.set(yunus, 0, sapma); sal.updateMatrix(); sal.updateMatrixWorld(true);
    for (const { e, A, B } of eyl) { Wv.copy(B); sal.localToWorld(Wv); g.worldToLocal(Wv); e.userData.yerlestir(A, Wv.clone()); }
    oda.userData.ayarla({ yanma, t, akis });
    gg.userData.ayarla({ yanma: Math.min(1, yanma * 1.1), t, yesil: ates >= 0 && ates < 0.4 ? 1 - ates / 0.4 : 0 });
    tea.userData.ayarla({ ates, t, yesil: ates >= 0 && ates < 0.4 ? 1 : 0 });
    tp.userData.ayarla({ aci: t * 26 * akis, t, akis, sicak: yanma });
    if (ggJet) { ggJet.uniforms.uT.value = t; ggJet.uniforms.uYanma.value = Math.min(1, yanma * 1.1); }
    pin.userData.ayarla?.({ t, akis });
    mov.userData.ayarla({ acik: vana, t, akis }); mfv.userData.ayarla({ acik: vana, t, akis });
    for (const { c, tur } of hatlar) c.userData.ayarla({ t, hiz: tur === 'gaz' ? 0.9 : 0.5, yogun: tur === 'gaz' ? yanma : akis });
    return { yanma, akis };
  };
  ayarla({});
  const tip = vakum ? 'MVac' : 'Merlin 1D';
  return K.bitir({ ad: 'motor:' + tip,
    kaynak: 'Wikipedia "SpaceX Merlin" (erişim 2026-12-05): çıkış çapları, ε 165, pintle, tek mil çift çark, TEA-TEB, rejeneratif soğutma; EA 2022: gimbal ±5°. rt ve deniz seviyesi ε türetilmiş; iç oranlar, hat yolları gösterim.',
    olcek: 1, baglanti: { yapi: [0, 0, 0], cikis: [0, cikisY, 0] }, ayarla,
    parcalar: { sal, oda, gim, tp, gg, tea, mov, mfv, pin, lox, hatlar, eyleyiciler: eyl.map(o => o.e), cikis: cik, yE, yUst, L, rt, re, eps, rC },
    ek: { motor: { tip, baglanti: [0, 0, 0], olcek: 1, cikisY, re, eps } } });
}
