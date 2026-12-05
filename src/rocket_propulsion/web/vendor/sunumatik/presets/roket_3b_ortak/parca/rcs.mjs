/* rcs.mjs — hipergolik bipropellant tutum kontrol iticisi (R-4D / Draco sınıfı) ve dörtlü (quad) pod kümesi (2026-12-05).
 * Lüle: Rao parabolik çan (fizik.mjs raoKontur, boy kesri 0,8 VARSAYIM); eski 15° konik lüle kaldırıldı.
 * Eksen: akış −Y; enjektör yüzü y = 0, kafa +Y'de, lüle çıkışı aşağıda (yanma.mjs ile aynı). Kesit 'yarim'.
 *
 * KAYNAK ve ETİKET (erişim 2026-12-05):
 *   R-4D   490 N, Isp 312 s, p_c 693 kPa, NTO/MMH, hipergolik, basınçla beslemeli; oda başta Mo + MoSi₂ kaplama, sonra niyobyum alaşımı, R-4D-14'ten itibaren
 *          iridyum astarlı renyum (https://en.wikipedia.org/wiki/R-4D). Aynı sayfadaki 150 mm çap, ε = 164 ile 490 N'a TUTMUYOR (aşağıda).
 *   Draco  400 N, Isp 300 s, NTO/MMH (https://en.wikipedia.org/wiki/SpaceX_Draco).
 *   Boğaz ve çıkış çapı TÜRETİLİR: A* = F / (C_F p_c) (C_F: izantropik, γ = 1,2 VARSAYIM, fizik.mjs itkiKatsayisi), ε görev tanımından ya da
 *   VARSAYIM; roket_tank_3b/model.mjs rcsGeometri aynı sayıları verir ve denetim.mjs bu dosyadaki TUR_OLCU ile eşitliğini sınar.
 *   Enjektör (çarpışmalı çift / unlike doublet), valf düzeni, ısı kalkanı, flanş ve bipod payandalar GÖSTERİMDİR (genel yapı; üretici çizimi değil).
 *   Lüle duvarı görselde 2,5–3 mm (gerçek ≈ 1 mm sınıfı: genel bilgi, doğrulanmadı). Silisit kaplama rengi (mor-gri) görsel tercihtir.
 * Alt parçalar: kurSolenoidVana (çift itici valfi), anRakor. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, kaynakGeo, somunGeo, pahliKutuGeo, konnektor, boru, cubuk, TAM, kelepce, AKIS_RENK } from './temel.mjs';
import { alev } from './yanma.mjs';
import { kurSolenoidVana } from './vana2.mjs';
import { anRakor, tupGovde } from './borulama.mjs';
import { yakinsakKontur, raoKontur } from '../../roket_motor_ortak/fizik.mjs';

const PI = Math.PI;
const koy = (grup, o) => { grup.add(o); return o; };

/* model.mjs rcsGeometri çıktısıyla aynı (denetim ±%0,1 sınar): boğaz yarıçapı rt (m), alan oranı ε, tür adı */
export const TUR_OLCU = Object.freeze({
  r4d164: { ad: 'R-4D (ε = 164)', rt: 0.010654044798007, eps: 164, kaplama: 'silisit' },
  r4d300: { ad: 'R-4D (ε = 300)', rt: 0.010567377747654, eps: 300, kaplama: 'renyum' },
  draco: { ad: 'Draco', rt: 0.009874524239895, eps: 40, kaplama: 'silisit' },
});

/* (r, y) çoklu çizgisini dış normal boyunca ötele */
function otele(pts, d) {
  return pts.map((p, i) => {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
    let dr = b[0] - a[0], dy = b[1] - a[1]; const L = Math.hypot(dr, dy) || 1; dr /= L; dy /= L;
    const k = typeof d === 'function' ? d(i, p) : d;
    return [p[0] - dy * k, p[1] + dr * k];
  });
}
function kabukProfil(ic, dis) {
  const p = ic.map(([r, y]) => [r, y, -1]).concat(dis.slice().reverse().map(([r, y]) => [r, y, -1]));
  p[0][2] = 0; p[ic.length - 1][2] = 0; p[ic.length][2] = 0; p[p.length - 1][2] = 0;
  return p;
}

const EKR = new WeakMap();
function rcsMalz(THREE, M) {
  if (EKR.has(M)) return EKR.get(M);
  const P = (o) => new THREE.MeshPhysicalMaterial(o);
  const E = {
    /* niyobyum alaşımı (C-103) üzerinde silisit kaplama: mat, mor-gri */
    silisit: () => P({ color: 0x5d5668, metalness: 0.7, roughness: 0.52, emissive: 0x000000 }),
    /* Ir astarlı Re: parlak gümüş-gri, yüksek sıcaklık dayanımı */
    renyum: () => P({ color: 0x9a9ca3, metalness: 1, roughness: 0.32, emissive: 0x000000 }),
    jetYak: new THREE.MeshBasicMaterial({ color: 0xcfe0c8, transparent: true, opacity: 0.85, depthWrite: false }),
    jetOks: new THREE.MeshBasicMaterial({ color: 0xc8793d, transparent: true, opacity: 0.85, depthWrite: false }),
  };
  EKR.set(M, E); return E;
}

/**
 * RCS İTİCİSİ (tek). secenek: tur 'r4d164' | 'r4d300' | 'draco' (TUR_OLCU) ya da rt, eps, kaplama; ec (daralma oranı; 4), boy (Rao çan boyu kesri; 0,8), kablo (valf kablo demeti; true), isitici (kafa ısıtıcı şeritleri; false).
 * ayarla({ valf 0..1 (valf komutu / açıklık), pc 0..1 (oda basıncı / tasarım), flas 0..1 (hipergolik tutuşma parlaması), isi 0..1 (lüle ısınması), t }).
 * baglanti: oks, yak (valf giriş ağızları), cikis (lüle çıkışı), flans (montaj flanşı merkezi), kafa.
 */
export function kurRcsItici(THREE, M, secenek = {}) {
  const ol = TUR_OLCU[secenek.tur] ?? TUR_OLCU.draco, rt = secenek.rt ?? ol.rt, eps = secenek.eps ?? ol.eps, kaplama = secenek.kaplama ?? ol.kaplama;
  const ec = secenek.ec ?? 4, rc = rt * Math.sqrt(ec), re = rt * Math.sqrt(eps);
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * re, kesitTur: 'yarim' }), g = K.kok, E = rcsMalz(THREE, M), Y = K.Y;
  const cv = yakinsakKontur({ rt, ec, betaDeg: 30, Lc: 2.0 * rc, n: Y ? 24 : 12 }), kn = raoKontur({ rt, eps, boy: secenek.boy ?? 0.8, n: Y ? 48 : 24 });   // çan: Rao parabolik yaklaşım (fizik.mjs), boy kesri 0,8 VARSAYIM
  const x0 = cv.xEnjektor, ic = cv.pts.map(([x, r]) => [r, -(x - x0)]).concat(kn.pts.slice(1).map(([x, r]) => [r, -(x - x0)]));
  const iBog = cv.pts.length - 1, yBog = ic[iBog][1], yCik = ic.at(-1)[1], Lc = -yBog, tw = Math.max(0.0022, 0.12 * rt), twN = Math.max(0.0026, 0.1 * rt);
  /* oda + yakınsak bölüm ve ıraksak lüle: farklı cidar kalınlığı; birleşim boğazda */
  const icOda = ic.slice(0, iBog + 1), icLule = ic.slice(iBog);
  const oOda = otele(icOda, tw), oLule = otele(icLule, (i) => tw + (twN - tw) * Math.min(1, i / 8));
  const odaMz = kaplama === 'renyum' ? E.renyum() : E.silisit(), luleMz = kaplama === 'renyum' ? E.renyum() : E.silisit();
  /* sıcaklık dokusu için v = (y − yÇıkış) / (0 − yÇıkış): 1 enjektör yüzünde, 0 lüle çıkışında (donelGeo'nun v'si profil sırasıdır, yüksekliği izlemez) */
  const yUv = (geo) => { const p = geo.attributes.position, uv = new Float32Array(p.count * 2); for (let i = 0; i < p.count; i++) { uv[2 * i] = 0.5; uv[2 * i + 1] = kelepce((p.getY(i) - yCik) / -yCik, 0, 1); } geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); return geo; };
  const oda = K.mesh(yUv(donelGeo(THREE, kabukProfil(icOda, oOda), { seg: K.s(72) })), odaMz, { isim: 'yanma odası (Nb alaşımı + silisit)' }); g.add(oda);
  const lule = K.mesh(yUv(donelGeo(THREE, kabukProfil(icLule, oLule), { seg: K.s(96) })), luleMz, { isim: 'ışınımla soğutulan lüle' }); g.add(lule);
  /* lüle ucu: yuvarlanmış dudak halkası ve çevresel takviye halkaları (bir tanesi lüle ortasında) */
  const halkaY = (y, r, d, ad) => { const m = K.mesh(donelGeo(THREE, [[r, y - d], [r + 2.2 * d, y - d, 0.3 * d], [r + 2.2 * d, y + d, 0.3 * d], [r, y + d]], { seg: K.s(96) }), ad, { isim: 'takviye halkası' }); return m; };
  const rAt = (y) => { for (let i = 0; i < ic.length - 1; i++) if (ic[i + 1][1] <= y) { const a = ic[i], b = ic[i + 1], u = (y - a[1]) / (b[1] - a[1] || 1); return a[0] + u * (b[0] - a[0]); } return ic.at(-1)[0]; };
  const yL1 = yBog + (yCik - yBog) * 0.55;
  g.add(halkaY(yCik + twN * 0.5, re + twN, twN * 1.2, luleMz), halkaY(yL1, rAt(yL1) + twN, twN * 0.9, luleMz));
  koy(g, K.mesh(kaynakGeo(THREE, rAt(yBog + 0.0) + tw * 1.0, 0.0012, { seg: Y ? 96 : 48, dalga: 40 }), 'paslanmaz', { golge: false, isim: 'oda–lüle birleşimi' })).position.y = yBog;

  /* ── enjektör kafası: yüz plakası, iki halka manifold (boşluk), iki yan besleme deliği, kafa gövdesi ── */
  const Rh = rc + 0.014, hKafa = 0.04;
  g.add(K.mesh(donelGeo(THREE, [[0, 0], [Rh, 0, 0.0025], [Rh, hKafa * 0.7, 0.003], [Rh * 0.55, hKafa, 0.006], [0, hKafa]], { seg: K.s(72) }), 'titanyum', { isim: 'enjektör kafası' }));
  g.add(K.mesh(donelGeo(THREE, [[0, -0.0035], [rc * 0.995, -0.0035, 0.0006], [rc * 0.995, 0], [0, 0]], { seg: K.s(64) }), 'paslanmaz', { isim: 'yüz plakası' }));
  const mR = [[0.2 * rc, 0.46 * rc], [0.62 * rc, 0.88 * rc]];
  mR.forEach(([a, b]) => g.add(K.bosluk(donelGeo(THREE, [[a, 0.004], [b, 0.004], [b, 0.02], [a, 0.02]], { seg: K.s(48) }), 'paslanmaz')));
  for (const [s, yy] of [[-1, 0.012], [1, 0.012]]) { const dl = cylGeoY(0.0035, 0.0035, Rh, 12).rotateZ(-PI / 2); dl.translate(s * Rh / 2 * 1.0, yy, 0); g.add(K.bosluk(dl, 'paslanmaz')); }
  const cvK = civatalar(K, daireKonum(Rh * 0.86, 12, hKafa * 0.72, { yon: 1 }), 0.0045, 'paslanmaz'); if (cvK) g.add(cvK);
  /* orifisler ve çarpışan jetler: 6 çift (yakıt dışta, oksitleyici içte), yarı açı 30° */
  const NE = 6, jetler = new THREE.Group(); g.add(jetler);
  const jY = K.ornekli(cylGeoY(0.00055, 0.00055, 1, 6), E.jetYak, NE, { kes: false, golge: false }), jO = K.ornekli(cylGeoY(0.00055, 0.00055, 1, 6), E.jetOks, NE, { kes: false, golge: false });
  { const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), dn = new THREE.Vector3(0, -1, 0), yv = new THREE.Vector3(0, 1, 0), dlt = 0.0045, Lj = dlt / Math.tan(30 * PI / 180), sc = new THREE.Vector3(1, 1, 1), p = new THREE.Vector3(), n = new THREE.Vector3(), orf = [];
    for (let i = 0; i < NE; i++) {
      const ph = i / NE * TAM + 0.2, rr = 0.5 * rc, er = new THREE.Vector3(Math.sin(ph), 0, Math.cos(ph));
      for (const [mz, s] of [[jY, 1], [jO, -1]]) {
        /* orifis: radyal ±δ; jet yönü: aşağı ve elemanın merkezine doğru 30° */
        const dir = new THREE.Vector3().copy(dn).multiplyScalar(Math.cos(30 * PI / 180)).addScaledVector(er, -s * Math.sin(30 * PI / 180)).normalize();
        p.copy(er).multiplyScalar(rr + s * dlt).setY(-0.0036 - Lj / 2 * Math.cos(30 * PI / 180) * 0);
        p.addScaledVector(dir, Lj / 2 / Math.cos(30 * PI / 180) * 0.0 + Lj / 2 * 1.0).setY(p.y);
        n.copy(dir); q.setFromUnitVectors(yv, n); sc.set(1, Lj / Math.cos(30 * PI / 180), 1);
        const pos = new THREE.Vector3().copy(er).multiplyScalar(rr + s * dlt).setY(-0.0036).addScaledVector(dir, sc.y / 2);
        m4.compose(pos, q, sc); mz.setMatrixAt(i, m4);
        orf.push([er.x * (rr + s * dlt), er.z * (rr + s * dlt)]);
      }
    }
    jY.instanceMatrix.needsUpdate = true; jO.instanceMatrix.needsUpdate = true;
    const od = K.ornekli(cylGeoY(0.0007, 0.0007, 0.0006, 8), 'karanlik', orf.length, { kes: false, golge: false }), mm = new THREE.Matrix4();
    orf.forEach((o, i) => { mm.makeTranslation(o[0], -0.00365, o[1]); od.setMatrixAt(i, mm); }); od.instanceMatrix.needsUpdate = true; jetler.add(od);
  }
  jetler.add(jY, jO); jY.userData.akis = true; jO.userData.akis = true;
  /* yakıt filmi soğutması (ışınımla soğutulan bipropellant iticilerde olağan: çevre orifislerinden duvara yakıt püskürtülür, yakıtça zengin soğuk bir
     sınır tabakası Nb duvarı korur; genel bilgi, R-4D/Draco'ya özgü orifis sayısı ve açısı kaynakta yok → NF = 12, 20° dışa GÖSTERİM). Film, oda boyunca
     duvarı izleyen ince yarı saydam kabuk; boğazdan önce ana akışla karışıp incelir. */
  const NF = 12, rF0 = 0.9 * rc, aF = 20 * PI / 180, LjF = (rc - rF0) / Math.sin(aF);
  const filmMz = new THREE.MeshBasicMaterial({ color: 0xcfe0c8, transparent: true, opacity: 0.85, depthWrite: false });
  const jF = K.ornekli(cylGeoY(0.00038, 0.00038, 1, 6), filmMz, NF, { kes: false, golge: false });
  { const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), yv = new THREE.Vector3(0, 1, 0), orfF = [];
    for (let i = 0; i < NF; i++) {
      const ph = (i + 0.5) / NF * TAM, er = new THREE.Vector3(Math.sin(ph), 0, Math.cos(ph));
      const dir = new THREE.Vector3(0, -Math.cos(aF), 0).addScaledVector(er, Math.sin(aF)).normalize();
      q.setFromUnitVectors(yv, dir);
      m4.compose(er.clone().multiplyScalar(rF0).setY(-0.0036).addScaledVector(dir, LjF / 2), q, new THREE.Vector3(1, LjF, 1)); jF.setMatrixAt(i, m4);
      orfF.push([er.x * rF0, er.z * rF0]);
    }
    jF.instanceMatrix.needsUpdate = true;
    const odF = K.ornekli(cylGeoY(0.0005, 0.0005, 0.0006, 8), 'karanlik', NF, { kes: false, golge: false }), mm = new THREE.Matrix4();
    orfF.forEach((o, i) => { mm.makeTranslation(o[0], -0.00365, o[1]); odF.setMatrixAt(i, mm); }); odF.instanceMatrix.needsUpdate = true; jetler.add(odF);
  }
  jetler.add(jF); jF.userData.akis = true;
  const filmKabuk = (() => {
    const y0 = -0.0036 - LjF * Math.cos(aF), y1 = yBog * 0.92, ic2 = icOda.filter(p => p[1] <= y0 && p[1] >= y1);
    if (ic2.length < 3) return null;
    /* film kalınlığı akış yönünde incelir (ana akışla karışma): 0,06 rc → 0,01 rc (GÖSTERİM) */
    const dis2 = ic2, ic3 = otele(ic2, (i) => -(0.06 - 0.05 * i / (ic2.length - 1)) * rc);
    const mz = new THREE.MeshBasicMaterial({ color: 0xcfe0c8, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide });
    const me = K.mesh(donelGeo(THREE, kabukProfil(ic3, dis2), { seg: K.s(64) }), mz, { golge: false, isim: 'yakıt filmi (duvar soğutma)' });
    g.add(me); return me;
  })();

  /* ── çift itici valfi: oksitleyici −X, yakıt +X; her biri kurSolenoidVana, kafaya AN birleşimle bağlı ── */
  const valD = Math.max(0.018, Math.min(0.028, rc * 1.1)), vd = secenek.detay === 'yuksek' || !secenek.detay ? 'orta' : (K.D ? 'dusuk' : 'orta');
  const altSec = { detay: vd, birlestir: secenek.birlestir ?? K.D, cap: valD };
  const vOks = kurSolenoidVana(THREE, M, altSec), vYak = kurSolenoidVana(THREE, M, altSec); K.alt(vOks); K.alt(vYak);
  const vb = vOks.userData.baglanti, rA = valD * 0.2, Lan = 0.9 * valD, yPort = 0.012;
  vOks.position.set(-(Rh + Lan) - vb.cikis[0], yPort - vb.cikis[1], 0);
  vYak.rotation.y = PI; vYak.position.set(Rh + Lan + vb.cikis[0], yPort - vb.cikis[1], 0);
  for (const s of [-1, 1]) { const u = anRakor(K, rA, { L: Lan, teli: false }); u.rotation.z = -s * PI / 2; u.position.set(s * (Rh), yPort, 0); g.add(u); }
  const dun = (v, p) => { const w = new THREE.Vector3(...p); v.updateMatrix(); return w.applyMatrix4(v.matrix); };
  const oksG = dun(vOks, vb.giris), yakG = dun(vYak, vb.giris), elO = dun(vOks, vb.elektrik), elY = dun(vYak, vb.elektrik);
  /* kablo demeti: iki konnektör çıkışı kafa üstünde birleşir, bantlı */
  if (secenek.kablo !== false) { const yol = (s, e) => [[e.x + s * 0.0, e.y + valD * 0.2, e.z], [s * 0.4 * valD, e.y + 1.3 * valD, 0.05 * valD], [s * 0.1 * valD, e.y + 2.3 * valD, 0.12 * valD], [0, e.y + 3.2 * valD, 0.12 * valD]];
    g.add(K.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(yol(-1, elO).map(p => new THREE.Vector3(...p))), 24, valD * 0.07, 8, false), 'kaucuk', { kes: false, golge: false, isim: 'kablo demeti' }));
    g.add(K.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(yol(1, elY).map(p => new THREE.Vector3(...p))), 24, valD * 0.07, 8, false), 'kaucuk', { kes: false, golge: false }));
    g.add(K.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([new THREE.Vector3(0, elO.y + 3.2 * valD, 0.12 * valD), new THREE.Vector3(0, elO.y + 4.3 * valD, 0.2 * valD), new THREE.Vector3(0.9 * valD, elO.y + 5.2 * valD, 0.3 * valD)]), 16, valD * 0.1, 8, false), 'kaucuk', { kes: false, golge: false })); }

  /* ── bipod payandalar, montaj flanşı ── */
  const yF = -(0.16 * Lc + 0.04), rF = Rh * 1.9;
  g.add(K.mesh(donelGeo(THREE, [[rc * 1.25, yF - 0.004], [rF, yF - 0.004, 0.002], [rF, yF + 0.004, 0.002], [rc * 1.25, yF + 0.004]], { seg: K.s(72) }), 'aluminyum', { isim: 'montaj flanşı' }));
  const cvF = civatalar(K, daireKonum(rF * 0.86, 8, yF + 0.004, { yon: 1 }), 0.0042, 'paslanmaz'); if (cvF) g.add(cvF);
  for (let i = 0; i < 3; i++) {
    const a = i * TAM / 3 + 0.5;
    g.add(cubuk(K, [Math.sin(a) * Rh * 0.8, 0.0, Math.cos(a) * Rh * 0.8], [Math.sin(a + 0.28) * rc * 1.25, yF, Math.cos(a + 0.28) * rc * 1.25], 0.0028, 'titanyum', { isim: 'bipod payanda' }));
    g.add(cubuk(K, [Math.sin(a) * Rh * 0.8, 0.0, Math.cos(a) * Rh * 0.8], [Math.sin(a - 0.28) * rc * 1.25, yF, Math.cos(a - 0.28) * rc * 1.25], 0.0028, 'titanyum'));
  }
  /* ısı kalkanı: oda boyunca çok katlı folyo kılıf (altın kaplı), 3 kelepçe */
  { const ysb = -0.012, yse = yBog - 0.012, ks = [], oc = (i) => icOda[i];
    const kisa = icOda.filter(p => p[1] <= ysb && p[1] >= yse); if (kisa.length > 3) { const inn = otele(kisa, tw + 0.006), out = otele(kisa, tw + 0.0085); g.add(K.mesh(donelGeo(THREE, kabukProfil(inn, out), { seg: K.s(64) }), 'altinFolyo', { isim: 'ısı kalkanı (çok katlı folyo)' })); }
    void ks; void oc;
    for (const f of [0.3, 0.7]) { const y = ysb + (yse - ysb) * f, r = rAt(y) + tw + 0.0095; g.add(K.mesh(donelGeo(THREE, [[r, y - 0.0018], [r + 0.0012, y - 0.0018], [r + 0.0012, y + 0.0018], [r, y + 0.0018]], { seg: K.s(48) }), 'siyahAnot', { golge: false })); } }

  /* ısıtıcı şeritleri (propelan sıcaklık denetimi; Apollo SM RCS'te enjektör valflerine ve gövdeye iletimle, enginehistory.org RPE 9.32): kafa çevresinde kapton şerit halkaları (GÖSTERİM) */
  if (secenek.isitici) for (const yy of [0.0145]) g.add(K.mesh(donelGeo(THREE, [[Rh + 0.0006, yy - 0.0098], [Rh + 0.0036, yy - 0.0098, 0.0008], [Rh + 0.0036, yy + 0.0098, 0.0008], [Rh + 0.0006, yy + 0.0098]], { seg: K.s(64) }), 'piroSari', { isim: 'ısıtıcı şeridi' }));

  /* ── yanma: katmanlı alev kabukları (oda + lüle iç yüzü boyunca), çıkış plümü sayfa düzeyinde ── */
  const Lf = -yCik * 0.98, rMaxF = re;   // egzoz lüle cidarını izler: yarıçap = 0,86 · duvar yarıçapı (oda dar, çan genişler)
  const sekilAlev = (u) => Math.min(1.0, 0.86 * rAt(-u * Lf) / rMaxF);
  const al = alev(K, { L: Lf, rMax: rMaxF, katman: 3, sekil: sekilAlev }); g.add(al);
  /* iç katmanlar uca doğru sivrilir (alev.mjs'te hepsi düz kesik biter; çekirdek dikdörtgen çubuk gibi görünüyordu); dış katman cidarın 0,86'sını izleyen açık yüzey */
  al.children.forEach((me, k) => {
    if (!me.geometry) return;
    if (!k) {   /* dış katman: cidarın 0,86 yarıçapını çıkışa dek izler, ALT DİSKİ YOK (açık dönel yüzey): düz kesik kabuğun toplamalı alt diski lülede parlak bant çiziyordu */
      const p0 = []; for (let i = 0; i <= 24; i++) { const uu = i / 24; p0.push([Math.max(1e-4, rMaxF * sekilAlev(uu)), -uu * Lf, i === 0 || i === 24 ? 0 : -1]); }
      me.geometry.dispose(); me.geometry = donelGeo(THREE, p0, { seg: K.s(32), kapali: false }); return;
    }
    const olc = 1 - k * 0.28, LL = Lf * (1 - k * 0.12), p = [];
    for (let i = 0; i <= 16; i++) { const uu = i / 16; p.push([Math.max(1e-4, rMaxF * olc * sekilAlev(uu) * (1 - 0.92 * uu ** 2.4)), -uu * LL]); }
    me.geometry.dispose(); me.geometry = donelGeo(THREE, p.map(([r, y], i) => [r, y, i === 0 || i === 16 ? 0 : -1]).concat([[1e-4, -LL, 0], [1e-4, 0, 0]]).reverse(), { seg: K.s(32) });
  });

  const isiMz = [oda.material, lule.material];
  /* ── duvar sıcaklığı (ışınım dengesi): Bartz akısı q ∝ (A_t/A)^0,9 (D^−0,2 ve özellik değişimi ihmal), dış yüz εσT⁴ = q ⇒ T ∝ (A_t/A)^0,225 = (rt/r)^0,45.
     Enjektör yanında yakıt filmi duvarı soğutur: × (1 − 0,3·e^(−s / 0,5 Lc)) (GÖSTERİM). Boğaz duvar sıcaklığı VARSAYIM: silisit kaplı C-103 1640 K,
     Ir/Re 2000 K (kullanım sınıfı; genel bilgi, doğrulanmadı). Görünür parlaklık: Wien yaklaşımı I_λ ∝ exp(−c₂ / λT) üç bantta (0,65 / 0,55 / 0,45 µm),
     boğazdaki kırmızıya normalize; ekran için ^0,35 sıkıştırma (GÖSTERİM). Böylece boğaz turuncu-sarı, oda koyu turuncu, ε yükseldikçe çan kararır
     (A/A* = 25'te T ≈ 0,48 TB: görünür ışıma yok) — fotoğraflardaki sıcak boğaz bandıyla aynı nitelik. isi ∈ [0,1]: T = 300 K + (T_denge − 300 K)·isi. */
  const TB = kaplama === 'renyum' ? 2000 : 1640, C2 = 14388, NT = 128, isiVeri = new Uint8Array(NT * 4);
  const isiDoku = new THREE.DataTexture(isiVeri, 1, NT, THREE.RGBAFormat); isiDoku.magFilter = isiDoku.minFilter = THREE.LinearFilter; isiDoku.generateMipmaps = false;
  const tDenge = (y) => { const film = 1 - 0.3 * Math.exp(Math.min(0, y) / (0.5 * Lc)); return TB * Math.pow(rt / Math.max(rt, rAt(Math.min(0, y))), 0.45) * film; };
  const isiYaz = (isi) => {
    for (let j = 0; j < NT; j++) {
      const y = yCik + ((j + 0.5) / NT) * -yCik, T = 300 + (tDenge(y) - 300) * isi;
      [0.65, 0.55, 0.45].forEach((lam, k) => { isiVeri[4 * j + k] = Math.round(255 * Math.min(1, Math.pow(Math.exp(-C2 / (lam * T) + C2 / (0.65 * TB)), 0.35))); });
      isiVeri[4 * j + 3] = 255;
    }
    isiDoku.needsUpdate = true;
  };
  isiYaz(0);
  for (const m of isiMz) { m.emissiveMap = isiDoku; m.emissive.setRGB(0, 0, 0); m.needsUpdate = true; }
  let sonIsi = -1;
  const ayarla = ({ valf = 0, pc = 0, flas = 0, isi = 0, t = 0 } = {}) => {
    vOks.userData.ayarla({ acik: valf, t, enerji: valf }); vYak.userData.ayarla({ acik: valf, t, enerji: valf });
    const aktif = valf > 0.05;
    jY.visible = jO.visible = jF.visible = aktif; if (filmKabuk) filmKabuk.visible = aktif && pc > 0.05;
    const flasK = 1 + 0.9 * flas;
    al.userData.ayarla({ yanma: kelepce(pc, 0, 1) * flasK * 0.9, renk: flas > 0.2 ? '#ffd9a0' : '#ff8a3a', cekirdek: flas > 0.2 ? '#fff4d8' : '#ffe0b0', titre: 0.6, t });
    for (const me of al.children) me.scale.y = 1;   // lüle içinde egzoz çanı hep doldurur: kısmi basınçta yalnız parlaklık düşer (alev() boyu kısaltır; kısalınca geniş kabuk dar boğaz bölgesine kalkıp duvardan taşıyordu)
    if (Math.abs(isi - sonIsi) > 1e-3) { sonIsi = isi; isiYaz(isi); for (const m of isiMz) m.emissive.setScalar(isi > 1e-3 ? 1.7 : 0); }
    return { valf, pc };
  };
  ayarla({});
  return K.bitir({ ad: `RCS iticisi (${ol.ad ?? 'özel'})`, olcek: 2 * re,
    kaynak: 'gösterim (hipergolik NTO/MMH bipropellant RCS iticisi: çift solenoid valf, çarpışmalı çift enjektör, ışınımla soğutulan lüle); F, Isp, p_c kaynaklı (R-4D, Draco: Wikipedia, erişim 2026-12-05); boğaz ve çıkış çapı F / (C_F p_c) ile TÜRETİLİR',
    baglanti: { oks: oksG.toArray(), yak: yakG.toArray(), cikis: [0, yCik, 0], flans: [0, yF, 0], kafa: [0, hKafa, 0], elektrik: [0, elO.y + 5.2 * valD, 0.3 * valD] }, ayarla,
    parcalar: { oda, lule, alev: al, vOks, vYak, jetler, jY, jO, jF, film: filmKabuk },
    ek: { rt, re, rc, eps, Lc, yBog, yCik, valD, Rh, yF, rDis: (y) => rAt(y) + twN, tur: secenek.tur ?? 'draco', TB, tDenge } });
}

/**
 * RCS DÖRTLÜSÜ (quad): Apollo Servis Modülü RCS düzeni. Kavisli gövde paneline oturan küçük bir muhafaza; içinde dört itici "+" düzeninde
 * (iki teğetsel ±yuvarlanma yönü, iki eksenel ileri/geri). Lüleler muhafazadan DIŞARI çıkar; valfler, enjektör kafaları ve iki halka toplayıcı
 * (oksitleyici, yakıt) muhafazanın içindedir, kesitte görünür. Kemerli boru yok: hatlar dik açılı ve düz.
 *
 * KAYNAK ve ETİKET (erişim 2026-12-05):
 *   - 4 itici/quad, 4 quad servis modülünde 90° arayla, itici başına yaklaşık 100 lbf (445 N), NTO/MMH, hipergolik: Wikipedia R-4D, Smithsonian NASM kaydı,
 *     enginehistory.org "Rocket Propulsion Evolution 9.32 SM RCS" (arama özetinden okundu; NASA Apollo Operations Handbook bu oturumda AÇILMADI).
 *   - Propelan sıcaklığı ısıtıcılarla denetlenir, ısı gövdeye ve enjektör valflerine iletimle gider (aynı enginehistory sayfası; watt ve yerleşim kaynakta yok → GÖSTERİM).
 *   - Tek bir blog "quad 2,4 m × 0,9 m" yazar (ikinci kaynak yok, tanklar dâhil) → burada KULLANILMADI; muhafaza ölçüleri itici ölçüsünden TÜRETİLİR.
 *   - GÖSTERİM: muhafaza boyutu ve cidar kalınlığı, panel eğrilik yarıçapı (Rc = 1,2 m; SM yarıçapı ~1,95 m genel bilgi, doğrulanmadı; eğrilik okunsun diye daha dar),
 *     "+" düzeninin ince ayarı (pinwheel kayıklığı), toplayıcı boru çapları, ısıtıcı şeritleri, altın folyo kapak.
 * Eksenler (pod yerel): X teğetsel, Y eksenel, Z DIŞA (araç yüzeyinden uzağa). Kesit (kesitTur 'yarim') Z > 0 yarısını kaldırır: kapak ve üst yarı kalkar,
 * her itici kendi eksenel düzleminde (yine Z = 0) kesilir.
 * secenek: tur ('draco'), detay, birlestir. ayarla({ durum: [{valf, pc, flas, isi} × 4], t }).
 */
export function kurRcsDortlu(THREE, M, secenek = {}) {
  const tur = secenek.tur ?? 'draco', ol = TUR_OLCU[tur] ?? TUR_OLCU.draco;
  const alt = { tur, detay: secenek.detay ?? 'orta', birlestir: secenek.birlestir ?? true, kablo: false, isitici: true };
  /* dört itici: ölçüler ilkinden okunur (valf yan uzantısı Wl, arka uç, lüle boyu) */
  const it0 = kurRcsItici(THREE, M, alt); it0.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(it0), u0 = it0.userData;
  const Wl = Math.max(-bb.min.x, bb.max.x), geri = bb.max.y, Lcik = -u0.yCik, rN = u0.re;
  const po = 0.72 * Wl, s0 = Wl + geri + 0.03 - po;          // pinwheel: komşu itici arka ucu ile valf ucu arasında 30 mm boşluk
  const lat = po + Wl, Lh = lat + 0.018, hOx = Math.abs(po - Wl), Hw = Lh + 0.02, hz = 0.085, tw = 0.01, Rc = 1.2, zO = -0.055, zF = -0.07, rb = 0.006;
  const sag = (x) => Rc - Math.sqrt(Rc * Rc - x * x), W = 2 * (Hw + 0.06);
  const K = kurucu(THREE, M, { ...secenek, olcek: W, kesitTur: 'yarim' }), g = K.kok;
  /* kavisli bant: X boyunca yay (iki yüzü sag(x) kadar aşağı kıvrık), Y boyunca düz; zAlt..zUst dikey kalınlık, yc merkezi, Ly uzunluğu */
  const bant = (zAlt, zUst, x0, x1, yc, Ly) => {
    const sh = new THREE.Shape(), n = 28; for (let i = 0; i <= n; i++) { const x = x0 + (x1 - x0) * i / n; if (i) sh.lineTo(x, zUst - sag(x)); else sh.moveTo(x, zUst - sag(x)); }
    for (let i = n; i >= 0; i--) { const x = x0 + (x1 - x0) * i / n; sh.lineTo(x, zAlt - sag(x)); }
    const geo = new THREE.ExtrudeGeometry(sh, { depth: Ly, bevelEnabled: false, steps: 1, curveSegments: 1 }); geo.rotateX(Math.PI / 2); geo.translate(0, yc + Ly / 2, 0); return geo;
  };
  const Pw = Hw + 0.06;
  g.add(K.mesh(bant(-hz - 0.022, -hz, -Pw, Pw, 0, 2 * Pw), 'beyazBoya', { isim: 'gövde paneli (kavisli)' }));
  for (const s of [-1, 1]) {
    g.add(K.mesh(bant(-hz, hz, -Hw, Hw, s * (Hw - tw / 2), tw), 'aluminyum', { isim: 'muhafaza duvarı' }));
    g.add(K.mesh(pahliKutuGeo(tw, 2 * Hw, 2 * hz, 0.003).translate(s * (Hw - tw / 2), 0, -sag(Hw - tw / 2)), 'aluminyum', { isim: 'muhafaza duvarı' }));
  }
  const kapak = K.mesh(bant(hz - 0.006, hz, -Hw, Hw, 0, 2 * Hw), 'altinFolyo', { isim: 'kapak: ısı kalkanı (altın folyo)' }); g.add(kapak);
  /* dört itici: yön d (düzlemde), kayıklık p = d'nin 90° saat-ters döndürülmüşü · po; yerel +X = p yönü (oksitleyici girişi içte, yakıt girişi dışta) */
  const ith = [], dirler = [[1, 0], [0, 1], [-1, 0], [0, -1]], vec = (x, y, z = 0) => new THREE.Vector3(x, y, z);
  const girisO = [], girisY = [], halkaO = [], halkaY = [];
  dirler.forEach(([dx, dy], i) => {
    const it = i === 0 ? it0 : kurRcsItici(THREE, M, alt), px = -dy, py = dx;
    it.position.set(dx * s0 + px * po, dy * s0 + py * po, 0);
    it.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(vec(px, py), vec(-dx, -dy), vec(0, 0, 1)));
    it.updateMatrix(); K.alt(it); ith.push(it);
    /* lüle geçiş yakası (muhafaza duvarında), montaj dikmesi (flanştan taban paneline) */
    const yk = new THREE.Group(); yk.position.copy(it.position); yk.quaternion.copy(it.quaternion);
    const yw = -(Hw - s0), rw = it.userData.rDis(yw); yk.add(K.mesh(donelGeo(THREE, [[rw, yw - 0.005], [rw + 0.012, yw - 0.005, 0.002], [rw + 0.012, yw + 0.005, 0.002], [rw, yw + 0.005]], { seg: K.s(48) }), 'aluminyum', { isim: 'lüle geçiş yakası' })); g.add(yk);
    const fl = vec(0, it.userData.baglanti.flans[1], 0).applyMatrix4(it.matrix), zt = -hz - sag(fl.x) + 0.011, zf = -it.userData.Rh * 1.9 - 0.004;   // flanş alt yüzü
    if (zf - zt > 0.006) g.add(K.mesh(pahliKutuGeo(0.03, 0.03, zf - zt, 0.003).translate(fl.x, fl.y, (zf + zt) / 2), 'aluminyum', { isim: 'montaj dikmesi' }));
    const b = it.userData.baglanti; girisO.push(vec(...b.oks).applyMatrix4(it.matrix)); girisY.push(vec(...b.yak).applyMatrix4(it.matrix));
  });
  /* halka toplayıcılar: her giriş az önce hesaplanan noktadan aşağı iner, düz bir bacakla çerçeveye bağlanır; çerçeve kare halka */
  const kose = (p, h) => { const q = [p.x, p.y]; const k = Math.abs(q[0]) > Math.abs(q[1]) ? 0 : 1; q[k] = Math.sign(q[k]) * h; return q; };
  const hatlar = [];
  const halka = (girisler, h, z, ad, isim) => {
    const ucl = girisler.map((p) => kose(p, h));
    girisler.forEach((p, i) => hatlar.push(boru(K, [[p.x, p.y, 0], [p.x, p.y, z], [ucl[i][0], ucl[i][1], z]], rb, ad, { kes: true, gerilim: 0.02 })));
    const cr = [[h, h], [-h, h], [-h, -h], [h, -h]], yol = cr.concat([cr[0]]).map(([x, y]) => [x, y, z]);
    const hh = boru(K, yol, rb, ad, { kes: true, gerilim: 0.02 }); hh.name = isim; hatlar.push(hh); return hh;
  };
  const halkaOks = halka(girisO, hOx, zO, 'maviAnot', 'oksitleyici halka hattı'), halkaYak = halka(girisY, Lh, zF, 'kirmizi', 'yakıt halka hattı');
  for (const [x, y, z, ad] of [[hOx, 0, zO, 'maviAnot'], [Lh, 0, zF, 'kirmizi']]) g.add(boru(K, [[x, y, z], [x, y, -hz - sag(x) - 0.05]], rb * 1.3, ad, { kes: true, gerilim: 0.02 }));   // araç hattına giden besleme geçişi
  hatlar.forEach((h) => g.add(h));
  const ayarla = ({ durum = [], t = 0 } = {}) => { ith.forEach((it, i) => it.userData.ayarla({ ...(durum[i] ?? {}), t })); return {}; };
  ayarla({});
  return K.bitir({ ad: 'RCS dörtlüsü (quad pod)', olcek: W,
    kaynak: `gösterim (Apollo SM tipi RCS quad: kavisli panel, '+' düzeninde 4 itici, iç halka toplayıcılar); itici boyutları türetilmiş (${ol.ad}); 4 itici/quad ve ~100 lbf: Wikipedia R-4D, Smithsonian NASM, enginehistory.org RPE 9.32 (erişim 2026-12-05); muhafaza ölçüleri gösterim`,
    baglanti: { merkez: [0, 0, 0] }, ayarla, parcalar: { ithaliciler: ith, kapak, halkaOks, halkaYak }, ek: { itici: ith, W, Hw, Lh, hOx, hz, s0, po, Wl, lat, zO, zF, Lcik, rN, Pw, zPanel: (x) => -hz - sag(x) } });
}
void somunGeo; void konnektor; void AKIS_RENK; void tupGovde;
