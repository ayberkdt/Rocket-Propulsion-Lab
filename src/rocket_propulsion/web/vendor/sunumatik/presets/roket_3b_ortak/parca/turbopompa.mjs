/* turbopompa.mjs — tek milli turbopompa: indüktör, örtülü çark, salyangoz, rulmanlar, labirent ve itici-arası conta (IPS),
 * darbe türbini (lüle halkası + kanatlı disk), türbin manifoldu ve egzoz (2026-12-04).
 * Mil ekseni yerel +X (pompa girişi +X ucunda, türbin −X ucunda). Kesit 'ceyrekX': y > 0 ∧ z > 0 çeyreği kalkar (klasik
 * turbopompa kesit çizimi: alt yarı dış yüzüyle, üst ön çeyrek içiyle görünür); 'yarim' de verilebilir.
 * Oranlar roket_motor_turbopompa/tp-model.mjs boyutlandir('RP-1') çıktısından (r2 çark uç yarıçapı; rUc/r2 = 0,81,
 * rGöbek/r2 = 0,28, b2/r2 = 0,24, Z = 12, dMil/r2 = 0,40, rTürbin/r2 = 2,48) — temsilî tasarım noktası, VARSAYIM.
 * Akış çizgileri ve kavitasyon kabarcıkları GÖSTERİMDİR; kabarcık miktarını çağıran NPSH payından verir. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, AKIS_RENK, TAM, tohumlu, akisCizgisi, kanatGeo, supurGeo, boru, konnektor, birlestir, pahliKutuGeo, kaynakGeo, oHalkaGeo, kelepce } from './temel.mjs';

/**
 * secenek: cap (çark uç çapı 2·r2, m; varsayılan 0,128), oran { rUc, rGobek, b2, Z, dMil, rT } (r2'ye oranlar),
 * detay, kesitTur. ayarla({ aci (rotor açısı, rad), t, akis 0..1, sicak 0..1, kavitasyon 0..1 }).
 */
export function kurTurbopompa(THREE, M, secenek = {}) {
  const R = (secenek.cap ?? 0.128) / 2, K = kurucu(THREE, M, { ...secenek, olcek: 2 * R, kesitTur: secenek.kesitTur ?? 'ceyrekX' }), g = K.kok;
  const o = { rUc: 0.81, rGobek: 0.28, b2: 0.24, Z: 12, dMil: 0.4, rT: 2.48, ...(secenek.oran ?? {}) };
  const ic = new THREE.Group(); ic.rotation.z = -Math.PI / 2; g.add(ic);           // yerel +Y (iç) → kök +X
  const rotor = new THREE.Group(); ic.add(rotor);
  const sabit = new THREE.Group(); ic.add(sabit);
  const ekle = (ust, me) => { ust.add(me); return me; };
  /* ── meridyen eğrileri (çeyrek elips, merkez (R, 0,55R)) ── */
  const yG = 0.55 * R, gobek = (f) => [R - (R - o.rGobek * R * 1.07) * Math.cos(f), yG - 0.61 * R * Math.sin(f)];
  const ortu = (f, k = 0) => [R - (R - o.rUc * R - k) * Math.cos(f), yG - (yG - (o.b2 - 0.06) * R - k) * Math.sin(f)];
  const yC = ((o.b2 - 0.06) * R - 0.06 * R) / 2;                                     // çark çıkış orta yüksekliği
  /* ── ÇARK: göbek diski (dönel), örtü, 6 tam + 6 ara kanat ── */
  const gp = [[0, -0.16 * R], [R, -0.16 * R, 0.01 * R], [R, -0.06 * R, 0]];
  for (let i = 9; i >= 0; i--) gp.push([...gobek(i / 10 * Math.PI / 2), -1]);
  gp.push([0.3 * R, 0.66 * R, 0], [0, 0.66 * R]);
  ekle(rotor, K.mesh(donelGeo(THREE, gp, { seg: K.s(72) }), 'inconel', { isim: 'çark göbeği' }));
  const op = []; for (let i = 0; i <= 10; i++) op.push([...ortu(i / 10 * Math.PI / 2), -1]);
  for (let i = 10; i >= 0; i--) op.push([...ortu(i / 10 * Math.PI / 2, 0.05 * R), -1]);
  op[0][2] = 0; op[10][2] = 0; op[11][2] = 0; op[21][2] = 0; op.push([o.rUc * R + 0.05 * R, 0.68 * R, 0], [o.rUc * R, 0.68 * R, 0]);
  ekle(rotor, K.mesh(donelGeo(THREE, op, { seg: K.s(72) }), 'inconel', { isim: 'çark örtüsü' }));
  const sarim = 1.7;                                                                  // kanat sarım açısı (rad) — gösterim
  for (let k = 0; k < o.Z; k++) {
    const ara = k % 2 === 1, u0 = ara ? 0.45 : 0, th0 = k / o.Z * TAM;
    const geo = kanatGeo(THREE, (u, v) => {
      const uu = u0 + (1 - u0) * u, f = uu * Math.PI / 2, h = gobek(f), s = ortu(f), r = h[0] + (s[0] - h[0]) * v, y = h[1] + (s[1] - h[1]) * v;
      const th = th0 + sarim * uu ** 1.4;
      return { p: [Math.sin(th) * r, y, Math.cos(th) * r], d: [Math.cos(th), 0, -Math.sin(th)] };
    }, { nu: K.Y ? 18 : 8, nv: 4, kalin: (u) => 0.035 * R * Math.min(1, 6 * u + 0.3) * Math.min(1, 8 * (1 - u) + 0.4) });
    ekle(rotor, K.mesh(geo, 'inconel'));
  }
  /* çark arkası: 12 arka kanatçık (pump-out vanes: arka boşluktaki sızıntıyı dışarı iter, eksenel itkiyi azaltır) + göz aşınma halkası.
   * Gösterim: sayı ve boyut varsayım. */
  { const ar = []; for (let k = 0; k < o.Z; k++) { const c = pahliKutuGeo(0.028 * R, 0.07 * R, 0.5 * R, 0.004 * R).translate(0, -0.16 * R - 0.035 * R, 0.62 * R); c.rotateY(k / o.Z * TAM); ar.push(c); }
    ekle(rotor, K.mesh(birlestir(THREE, ar), 'inconel', { isim: 'çark arka kanatçıkları' }));
    ekle(rotor, K.mesh(donelGeo(THREE, [[o.rUc * R * 1.0, 0.64 * R], [o.rUc * R * 1.06, 0.64 * R], [o.rUc * R * 1.06, 0.74 * R], [o.rUc * R * 1.0, 0.74 * R]], { seg: K.s(72) }), 'bakir', { isim: 'göz aşınma halkası' })); }
  /* ── İNDÜKTÖR: göbek + 3 sarmal kanat (uç hatve açısı ≈ 9°) ── */
  const yI0 = 0.68 * R, yI1 = 1.42 * R, rI = o.rUc * R * 0.97, hatve = TAM * rI * Math.tan(9 * Math.PI / 180);
  ekle(rotor, K.mesh(donelGeo(THREE, [[0, yI0 - 0.02 * R], [0.27 * R, yI0 - 0.02 * R], [0.25 * R, yI1, 0.02 * R], [0.2 * R, yI1 + 0.08 * R, 0.02 * R], [0.12 * R, yI1 + 0.2 * R, 0.03 * R], [0, yI1 + 0.24 * R]], { seg: K.s(48) }), 'inconel', { isim: 'indüktör' }));
  for (let k = 0; k < 3; k++) {
    const th0 = k / 3 * TAM;
    ekle(rotor, K.mesh(kanatGeo(THREE, (u, v) => {
      const sup = 0.25 * v * v, y = yI1 - (yI1 - yI0) * (sup + (1 - sup) * u), r = 0.25 * R + (rI - 0.25 * R) * v;
      const th = th0 + (yI1 - y) / hatve * TAM, b = Math.atan2(hatve, TAM * r);
      return { p: [Math.sin(th) * r, y, Math.cos(th) * r], d: [Math.cos(th) * Math.sin(b), Math.cos(b), -Math.sin(th) * Math.sin(b)] };
    }, { nu: K.Y ? 40 : 16, nv: 4, kalin: (u) => 0.03 * R * Math.min(1, 10 * u + 0.25) }), 'inconel'));
  }
  /* ── MİL, rulman iç bilezikleri, türbin diski ── */
  const rM = o.dMil / 2 * R, yT = -3.3 * R;
  ekle(rotor, K.mesh(donelGeo(THREE, [[0, yT - 0.1 * R], [rM, yT - 0.1 * R, 0.005 * R], [rM, -0.16 * R, 0], [0, -0.16 * R]], { seg: K.s(32) }), 'paslanmaz', { isim: 'mil' }));
  const rulman = (y, ad) => {
    ekle(rotor, K.mesh(donelGeo(THREE, [[rM, y - 0.08 * R], [rM + 0.08 * R, y - 0.08 * R, 0.006 * R], [rM + 0.08 * R, y - 0.025 * R, 0], [rM + 0.065 * R, y, 0], [rM + 0.08 * R, y + 0.025 * R, 0], [rM + 0.08 * R, y + 0.08 * R, 0.006 * R], [rM, y + 0.08 * R]], { seg: K.s(48) }), 'paslanmaz'));
    ekle(sabit, K.mesh(donelGeo(THREE, [[rM + 0.2 * R, y - 0.08 * R], [rM + 0.28 * R, y - 0.08 * R], [rM + 0.28 * R, y + 0.08 * R, 0], [rM + 0.2 * R, y + 0.08 * R, 0.006 * R], [rM + 0.2 * R, y + 0.025 * R, 0], [rM + 0.215 * R, y, 0], [rM + 0.2 * R, y - 0.025 * R, 0]], { seg: K.s(48) }), 'paslanmaz', { isim: ad }));
    for (const dy of [-0.062, 0.062]) ekle(rotor, K.mesh(donelGeo(THREE, [[rM + 0.125 * R, y + dy * R - 0.008 * R], [rM + 0.155 * R, y + dy * R - 0.008 * R], [rM + 0.155 * R, y + dy * R + 0.008 * R], [rM + 0.125 * R, y + dy * R + 0.008 * R]], { seg: K.s(48) }), 'titanyum', { isim: 'rulman kafesi' }));
    const n = 11, b = K.ornekli(new THREE.SphereGeometry(0.068 * R, K.Y ? 14 : 8, K.Y ? 10 : 6), 'paslanmaz', n, { kes: false }), m4 = new THREE.Matrix4();
    for (let i = 0; i < n; i++) { const f = i / n * TAM; m4.makeTranslation(Math.sin(f) * (rM + 0.14 * R), y, Math.cos(f) * (rM + 0.14 * R)); b.setMatrixAt(i, m4); }
    ekle(rotor, b); return b;
  };
  rulman(-0.62 * R, 'pompa rulmanı'); rulman(-2.55 * R, 'türbin rulmanı');
  const rD = o.rT * R - 0.16 * R;
  ekle(rotor, K.mesh(donelGeo(THREE, [[rM, yT - 0.26 * R], [0.55 * R, yT - 0.26 * R, 0.04 * R], [0.9 * R, yT - 0.1 * R, 0.3 * R], [rD - 0.2 * R, yT - 0.07 * R, 0.1 * R], [rD - 0.08 * R, yT - 0.15 * R, 0.03 * R], [rD, yT - 0.15 * R, 0.01 * R], [rD, yT + 0.15 * R, 0.01 * R], [rD - 0.08 * R, yT + 0.15 * R, 0.03 * R], [rD - 0.2 * R, yT + 0.07 * R, 0.1 * R], [0.9 * R, yT + 0.1 * R, 0.3 * R], [0.55 * R, yT + 0.26 * R, 0.04 * R], [rM, yT + 0.26 * R]], { seg: K.s(96) }), 'parlakInconel', { kes: false, isim: 'türbin diski' }));
  /* türbin kanatları: darbe kanadı (hilal kesit) radyal uzatılmış, örnekli */
  const kanatSay = K.Y ? 64 : 40, kh = 0.3 * R;
  const ks = new THREE.Shape(); ks.moveTo(-0.07 * R, -0.1 * R); ks.quadraticCurveTo(0.06 * R, 0, -0.07 * R, 0.1 * R); ks.lineTo(-0.05 * R, 0.1 * R); ks.quadraticCurveTo(0.1 * R, 0, -0.05 * R, -0.1 * R); ks.closePath();
  const kGeo = new THREE.ExtrudeGeometry(ks, { depth: kh, bevelEnabled: false, curveSegments: K.Y ? 6 : 3 });   // kesit (teğet, eksen) düzleminde, +Z radyal
  const kanatlar = K.ornekli(kGeo, 'parlakInconel', kanatSay, { kes: false });   // kesit illüstrasyonu geleneği: dönen türbin diski bütün kalır, gövde kesilir
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  const bas = new THREE.Matrix4().makeBasis(new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1));
  for (let i = 0; i < kanatSay; i++) {
    const f = i / kanatSay * TAM; e.set(0, f, 0); q.setFromEuler(e);
    m4.compose(new THREE.Vector3(Math.sin(f) * (rD - 0.01 * R), yT, Math.cos(f) * (rD - 0.01 * R)), q, new THREE.Vector3(1, 1, 1)).multiply(bas); kanatlar.setMatrixAt(i, m4);
  }
  ekle(rotor, kanatlar);
  ekle(rotor, K.mesh(donelGeo(THREE, [[rD + kh - 0.01 * R, yT - 0.11 * R], [rD + kh + 0.03 * R, yT - 0.11 * R, 0.005 * R], [rD + kh + 0.03 * R, yT + 0.11 * R, 0.005 * R], [rD + kh - 0.01 * R, yT + 0.11 * R]], { seg: K.s(96) }), 'inconel', { kes: false, isim: 'kanat örtü bandı' }));
  const somun = K.mesh(donelGeo(THREE, [[0, yT - 0.42 * R], [0.24 * R, yT - 0.42 * R, 0], [0.24 * R, yT - 0.27 * R, 0], [0, yT - 0.27 * R]], { seg: 6, duz: true }), 'paslanmaz'); ekle(rotor, somun);

  /* ── SABİT: giriş kanalı, pompa gövdesi, salyangoz, yatak gövdesi, contalar, lüle halkası, manifold, egzoz ── */
  const rG = o.rUc * R + 0.015 * R;
  ekle(sabit, K.mesh(donelGeo(THREE, [[rG, 0.6 * R], [rG + 0.08 * R, 0.6 * R, 0.01 * R], [rG + 0.08 * R, 2.05 * R, 0], [1.25 * R, 2.05 * R, 0.01 * R], [1.25 * R, 2.2 * R, 0.01 * R], [rG + 0.08 * R, 2.2 * R], [rG, 2.2 * R]], { seg: K.s(72) }), 'aluminyum', { isim: 'pompa girişi' }));
  const cvG = civatalar(K, daireKonum(1.1 * R, K.Y ? 12 : 0, 2.2 * R), 0.06 * R); if (cvG) sabit.add(cvG);
  /* ön kapak (giriş tarafı) ve arka kapak: göz contası, kanatsız difüzör duvarları */
  const yO = (o.b2 - 0.06) * R;
  ekle(sabit, K.mesh(donelGeo(THREE, [[rG + 0.08 * R, 0.6 * R], [rG + 0.08 * R, 0.72 * R, 0], [o.rUc * R + 0.06 * R, 0.72 * R, 0], [o.rUc * R + 0.06 * R, 0.62 * R, 0], [R * 0.98, yO + 0.08 * R, -1], [1.14 * R, yO + 0.02 * R, 0], [1.4 * R, yO + 0.02 * R, 0], [1.4 * R, 0.6 * R, 0.02 * R]], { seg: K.s(72) }), 'aluminyum', { isim: 'ön kapak' }));
  ekle(sabit, K.mesh(donelGeo(THREE, [[rM + 0.3 * R, -0.34 * R], [0.98 * R, -0.34 * R, 0], [1.14 * R, -0.08 * R, 0], [1.4 * R, -0.08 * R, 0], [1.4 * R, -0.4 * R, 0.02 * R], [0.62 * R, -0.5 * R, 0.05 * R], [0.62 * R, -2.75 * R, 0.03 * R], [1.0 * R, -2.85 * R, 0.02 * R], [1.0 * R, -3.0 * R, 0.01 * R], [rM + 0.3 * R, -3.0 * R], [rM + 0.3 * R, -2.47 * R, 0], [rM + 0.2 * R, -2.47 * R, 0], [rM + 0.2 * R, -0.7 * R, 0], [rM + 0.3 * R, -0.7 * R, 0]], { seg: K.s(72) }), 'aluminyum', { isim: 'yatak gövdesi' }));
  /* labirent conta (çark arkası) ve IPS paketi: dişli halkalar */
  const dis = (y0, y1, n, ad, isim) => { const p = [[rM + 0.01 * R, y0]]; for (let i = 0; i <= n; i++) { const y = y0 + (y1 - y0) * i / n; p.push([rM + 0.06 * R, y, 0], [rM + 0.02 * R, y + (y1 - y0) / n * 0.5, 0]); } p.pop(); p.push([rM + 0.06 * R, y1, 0], [rM + 0.18 * R, y1, 0], [rM + 0.18 * R, y0, 0]); return ekle(sabit, K.mesh(donelGeo(THREE, p, { seg: K.s(48) }), ad, { isim })); };
  dis(-0.48 * R, -0.22 * R, 5, 'bakir', 'labirent conta');
  dis(-2.15 * R, -1.15 * R, 9, 'bakir', 'itici-arası conta (IPS)');
  const purj = boru(K, [[0.6 * R, -1.65 * R, 0], [1.1 * R, -1.65 * R, 0], [1.5 * R, -1.7 * R, 0.3 * R]], 0.05 * R, 'paslanmaz'); sabit.add(purj);   // helyum arındırma girişi (alt)
  /* kanatlı difüzör: 11 logaritmik sarmal kanat (çark kanat sayısı 12 ile asal: kanat geçiş frekansı çakışmasın — genel pratik, doğrulanmadı) */
  { const nd = 11, rd0 = 1.06 * R, rd1 = 1.34 * R, kv = Math.log(rd1 / rd0) / Math.tan(22 * Math.PI / 180), yd0 = -0.075 * R, yd1 = 0.195 * R, par = [];
    for (let k = 0; k < nd; k++) {
      const th0 = k / nd * TAM + 0.2;
      par.push(kanatGeo(THREE, (u, v) => { const r = rd0 * Math.exp(Math.log(rd1 / rd0) * u), th = th0 + kv * u, y = yd0 + (yd1 - yd0) * v; return { p: [Math.sin(th) * r, y, Math.cos(th) * r], d: [Math.cos(th), 0, -Math.sin(th)] }; },
        { nu: K.Y ? 14 : 6, nv: 1, kalin: (u) => 0.035 * R * Math.min(1, 7 * u + 0.35) * Math.min(1, 6 * (1 - u) + 0.3) }));
    }
    ekle(sabit, K.mesh(birlestir(THREE, par), 'inconel', { isim: 'difüzör kanatları' })); }
  /* gövde ek yeri: pompa gövdesi–yatak gövdesi flanşı, cıvata halkası, çevre kaynakları; enstrümantasyon portları (basınç, sıcaklık) */
  ekle(sabit, K.mesh(donelGeo(THREE, [[1.36 * R, -0.34 * R], [1.52 * R, -0.34 * R, 0.01 * R], [1.52 * R, -0.18 * R, 0.01 * R], [1.36 * R, -0.18 * R]], { seg: K.s(72) }), 'aluminyum', { isim: 'gövde ek yeri flanşı' }));
  { const cvF = civatalar(K, daireKonum(1.45 * R, K.Y ? 16 : 0, -0.18 * R), 0.05 * R); if (cvF) sabit.add(cvF);
    for (const [r, y] of [[1.4 * R, 0.62 * R], [rG + 0.08 * R, 2.05 * R]]) { const w = K.mesh(kaynakGeo(THREE, r, 0.012 * R, { seg: K.s(96) }), 'aluminyum', { isim: 'çevre kaynağı' }); w.position.y = y; sabit.add(w); }
    const port = (f, y, r, ad) => { const b = K.mesh(donelGeo(THREE, [[0, 0], [0.085 * R, 0, 0.01 * R], [0.085 * R, 0.12 * R, 0], [0.05 * R, 0.14 * R, 0], [0.05 * R, 0.2 * R], [0, 0.2 * R]], { seg: 10, duz: false }), 'paslanmaz', { isim: ad });
      b.position.set(Math.sin(f) * r, y, Math.cos(f) * r); b.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(Math.sin(f), 0, Math.cos(f))); sabit.add(b); };
    port(Math.PI * 1.25, yC, 1.42 * R, 'çıkış basıncı portu'); port(Math.PI * 1.1, -1.9 * R, 0.62 * R, 'IPS arındırma basıncı portu'); port(Math.PI * 1.4, yT + 0.1 * R, 1.02 * R, 'türbin sıcaklık portu'); }
  /* salyangoz: değişken kesitli sarmal + konik difüzör çıkışı */
  /* salyangoz dili φ0 + 0,25'te, en geniş kesit φ0 + 2π'de (kesit çeyreğinin kenarında görünür); çıkış teğet */
  const nv = K.Y ? 64 : 32, mer = [], yar = [], ici = [], f0 = secenek.salyangozAci ?? 1.45 * Math.PI;
  const vA = (th) => 0.07 * R + 0.24 * R * (th / TAM), vP = (th, k = 1) => { const rv = 1.16 * R + vA(th) * k, f = f0 + th; return [Math.sin(f) * rv, Math.cos(f) * rv]; };
  for (let i = 0; i <= nv; i++) { const th = 0.25 + i / nv * (TAM - 0.25), [x, z] = vP(th); mer.push(new THREE.Vector3(x, yC, z)); yar.push(vA(th) + 0.06 * R); ici.push(vA(th)); }
  const son = mer[nv], ty = new THREE.Vector3(Math.cos(f0), 0, -Math.sin(f0));       // θ = 2π'de teğet
  for (let i = 1; i <= 8; i++) { mer.push(son.clone().addScaledVector(ty, i / 8 * 1.5 * R)); yar.push(yar[nv] * (1 + 0.2 * i / 8)); ici.push(ici[nv] * (1 + 0.2 * i / 8)); }
  ekle(sabit, K.mesh(supurGeo(THREE, mer, yar, { radyal: K.s(28) }), 'aluminyum', { isim: 'salyangoz' }));
  sabit.add(K.bosluk(supurGeo(THREE, mer, ici, { radyal: K.s(28) }), 'aluminyum'));
  const cikis = mer[mer.length - 1], fl = K.mesh(donelGeo(THREE, [[ici[ici.length - 1], 0], [yar[yar.length - 1] + 0.12 * R, 0, 0.01 * R], [yar[yar.length - 1] + 0.12 * R, 0.1 * R, 0.01 * R], [ici[ici.length - 1], 0.1 * R]], { seg: K.s(48), eksen: 'x' }), 'aluminyum');
  fl.position.copy(cikis); fl.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), ty); sabit.add(fl);
  /* lüle halkası (stator) + toroidal manifold + giriş borusu; egzoz toplayıcı */
  const nS = K.Y ? 28 : 18, stat = K.ornekli(kGeo, 'inconel', nS), yS = yT + 0.28 * R, flip = new THREE.Matrix4().makeScale(-1, 1, 1);
  for (let i = 0; i < nS; i++) { const f = i / nS * TAM; e.set(0, f, 0); q.setFromEuler(e); m4.compose(new THREE.Vector3(Math.sin(f) * (rD - 0.01 * R), yS, Math.cos(f) * (rD - 0.01 * R)), q, new THREE.Vector3(1, 1, 1)).multiply(bas).multiply(flip); stat.setMatrixAt(i, m4); }
  ekle(sabit, stat);
  const rMan = o.rT * R, aM = 0.3 * R, yM = yS + 0.42 * R;
  ekle(sabit, K.mesh(donelGeo(THREE, [[rD - 0.04 * R, yS - 0.12 * R], [rD + kh + 0.08 * R, yS - 0.12 * R, 0.01 * R], [rD + kh + 0.08 * R, yS + 0.13 * R, 0], [rMan + aM + 0.04 * R, yM - 0.1 * R, -1], [rMan + aM + 0.06 * R, yM + 0.1 * R, -1], [rMan, yM + aM + 0.06 * R, -1], [rMan - aM - 0.06 * R, yM + 0.06 * R, -1], [rD - 0.04 * R, yS + 0.13 * R, 0]], { seg: K.s(96) }), 'inconel', { isim: 'türbin manifoldu' }));
  sabit.add(K.bosluk(donelGeo(THREE, [[rD + 0.02 * R, yS + 0.13 * R], [rD + kh + 0.02 * R, yS + 0.13 * R], [rMan + aM - 0.02 * R, yM, -1], [rMan, yM + aM - 0.02 * R, -1], [rMan - aM + 0.02 * R, yM + 0.04 * R, -1]], { seg: K.s(96) }), 'inconel'));
  const giris = boru(K, [[rMan + aM * 0.7, yM + 0.05 * R, 0], [rMan + 0.9 * R, yM + 0.3 * R, 0], [rMan + 1.4 * R, yM + 0.9 * R, 0]], 0.2 * R, 'inconel'); sabit.add(giris);
  ekle(sabit, K.mesh(donelGeo(THREE, [[rD - 0.04 * R, yT - 0.16 * R], [rD - 0.04 * R, yT - 0.5 * R, 0.1 * R], [0.9 * R, yT - 0.9 * R, -1], [0.95 * R, yT - 2.0 * R, 0], [1.05 * R, yT - 2.0 * R, 0.01 * R], [1.05 * R, yT - 2.1 * R, 0.01 * R], [0.87 * R, yT - 2.1 * R], [0.82 * R, yT - 0.95 * R, -1], [rD - 0.12 * R, yT - 0.55 * R, -1], [rD + kh + 0.04 * R, yT - 0.42 * R, 0.1 * R], [rD + kh + 0.08 * R, yT - 0.16 * R, 0]], { seg: K.s(96) }), 'inconel', { isim: 'egzoz toplayıcı' }));
  const cvT = civatalar(K, daireKonum(0.97 * R, K.Y ? 10 : 0, -3.0 * R, { yon: -1 }), 0.05 * R); if (cvT) sabit.add(cvT);
  const sens = konnektor(K, { r: 0.07 * R }), fs = Math.PI / 4; sens.position.set(Math.sin(fs) * 0.62 * R, -1.0 * R, Math.cos(fs) * 0.62 * R); sens.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(Math.sin(fs), 0, Math.cos(fs))); sabit.add(sens);   // devir algılayıcı (alt ön)

  /* ── akış: sıvı (girişten indüktör/çark kanalından salyangoza), sıcak gaz (manifold → lüle → kanat → egzoz) ── */
  const akislar = [];
  /* görünür iç bölge (kesitTur 'ceyrekX'): iç φ ∈ (π, 1,5π) — akış yolları bu açılarda */
  for (const [k, fz] of [[0, 1.12 * Math.PI], [1, 1.24 * Math.PI], [2, 1.36 * Math.PI]]) {
    const p = [[Math.sin(fz) * 0.55 * R, 2.4 * R, Math.cos(fz) * 0.55 * R]];
    for (let i = 0; i <= 8; i++) { const y = yI1 - (yI1 - yI0) * i / 8, f = fz + i / 8 * 0.12, r = 0.55 * R; p.push([Math.sin(f) * r, y, Math.cos(f) * r]); }
    for (let i = 1; i <= 8; i++) { const fm = i / 8 * Math.PI / 2, h = gobek(fm), s2 = ortu(fm), f = fz + 0.12 + i / 8 * 0.18, r = (h[0] + s2[0]) / 2, y = (h[1] + s2[1]) / 2; p.push([Math.sin(f) * r, y, Math.cos(f) * r]); }
    const fg = fz + 0.3; let th = (((fg - f0) % TAM) + TAM) % TAM; if (th < 0.3) th += TAM;
    for (let i = 0; th < TAM - 0.02 && i < 40; i++) { const [x, z] = vP(th, 0.6 + 0.1 * k); p.push([x, yC + (k - 1) * 0.04 * R, z]); th += 0.12; }
    p.push([son.x + ty.x * 0.3 * R, yC, son.z + ty.z * 0.3 * R], [son.x + ty.x * 1.6 * R, yC, son.z + ty.z * 1.6 * R]);
    const c = akisCizgisi(K, p, { n: K.Y ? 70 : 36, renk: AKIS_RENK.rp1, kalin: 0.018 * R, uzun: 0.12 * R }); sabit.add(c); akislar.push({ c, tur: 'sivi' });
  }
  for (const fz of [1.18 * Math.PI, 1.34 * Math.PI]) {
    const p = [[rMan + 1.4 * R, yM + 0.9 * R, 0], [rMan + 0.6 * R, yM + 0.2 * R, 0]];
    for (let i = 0; i <= 8; i++) { const f = Math.PI / 2 + i / 8 * (fz - Math.PI / 2); p.push([Math.sin(f) * rMan, yM, Math.cos(f) * rMan]); }
    p.push([Math.sin(fz) * (rD + 0.15 * R), yS + 0.1 * R, Math.cos(fz) * (rD + 0.15 * R)], [Math.sin(fz + 0.15) * (rD + 0.15 * R), yT, Math.cos(fz + 0.15) * (rD + 0.15 * R)], [Math.sin(fz + 0.1) * rD, yT - 0.5 * R, Math.cos(fz + 0.1) * rD], [Math.sin(fz) * 0.88 * R, yT - 1.0 * R, Math.cos(fz) * 0.88 * R], [Math.sin(fz) * 0.6 * R, yT - 2.3 * R, Math.cos(fz) * 0.6 * R]);
    const c = akisCizgisi(K, p, { n: K.Y ? 70 : 36, renk: AKIS_RENK.sicakGaz, kalin: 0.025 * R, uzun: 0.16 * R, parlak: 1.4 }); sabit.add(c); akislar.push({ c, tur: 'gaz' });
  }
  /* kavitasyon kabarcıkları: indüktör ucu hücum kenarı (en düşük statik basınç) — rotorla döner */
  const nK = K.Y ? 140 : 60, kab = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 8, 6), new THREE.MeshStandardMaterial({ color: 0xf2f6ff, roughness: 0.15, metalness: 0, transparent: true, opacity: 0.85 }), nK);
  kab.frustumCulled = false; kab.userData.akis = true; rotor.add(kab);
  const rnd = tohumlu(17), KB = Array.from({ length: nK }, () => ({ f: rnd(), a: rnd(), b: rnd(), c: rnd() }));
  /* kavitasyon (gösterim): iki küme. (1) levha kavitasyonu: kanat emme yüzünde hücum kenarından başlar, ilerledikçe kalınlaşır, kanat
   * boyunun ~0,7'sinde çöker (küçülür); (2) uç girdabı: kanat ucundan sızıntı girdabı boyunca uzamış kabarcıklar. Hepsi rotorla döner. */
  const kabAyarla = (t, oran) => {
    for (let i = 0; i < nK; i++) {
      const d = KB[i], u = ((d.f + t * 0.7) % 1 + 1) % 1, on = i / nK < oran, vort = d.a > 0.72;
      const kn = Math.floor(d.c * 3), th0 = kn * TAM / 3 + 0.15;
      let y, r, th, s;
      if (!vort) {
        y = yI1 - u * 0.62 * (yI1 - yI0); r = rI * (0.5 + 0.48 * d.b ** 0.6); th = th0 + (yI1 - y) / hatve * TAM - 0.05 - 0.07 * u * d.a;
        s = on ? 0.011 * R * (0.7 + 1.5 * d.a) * Math.sin(Math.PI * Math.min(1, u * 1.45)) * (u > 0.7 ? Math.max(0.15, 1 - (u - 0.7) * 3) : 1) : 0;
      } else {
        y = yI1 - u * 0.9 * (yI1 - yI0); r = rI * (0.95 + 0.05 * d.b); th = th0 + (yI1 - y) / hatve * TAM + 0.22 + 0.5 * u;
        s = on ? 0.007 * R * (1 + d.b) * Math.sin(Math.PI * Math.min(1, u * 1.2)) : 0;
      }
      m4.makeScale(s, s * (vort ? 1.8 : 1), s).setPosition(Math.sin(th) * r, y, Math.cos(th) * r); kab.setMatrixAt(i, m4);
    }
    kab.instanceMatrix.needsUpdate = true;
  };
  kabAyarla(0, 0);

  const ayarla = ({ aci = 0, t = 0, akis = 1, sicak = akis, kavitasyon = 0 } = {}) => {
    rotor.rotation.y = aci;
    for (const { c, tur } of akislar) c.userData.ayarla({ t, hiz: (tur === 'gaz' ? 2.6 : 1.2) * R / 0.064 * 0.3, yogun: tur === 'gaz' ? sicak : akis });
    kabAyarla(t, Math.max(0, Math.min(1, kavitasyon)));
    return {};
  };
  ayarla({ t: 0.6 });
  const kok = (x, y, z) => [y, -x, z];       // iç → kök (ic.rotation.z = −π/2: kök x = iç y, kök y = −iç x)
  return K.bitir({ ad: 'Turbopompa', kaynak: 'oranlar tp-model.mjs boyutlandir(\'RP-1\') (temsilî tasarım noktası, varsayım); yapı gösterim (tek milli pompa + darbe türbini, F-1 / Mk-10 sınıfı düzen)', olcek: 2 * R,
    baglanti: { giris: kok(0, 2.2 * R, 0), cikis: kok(cikis.x + ty.x * 0.1 * R, cikis.y, cikis.z + ty.z * 0.1 * R), gazGiris: kok(rMan + 1.4 * R, yM + 0.9 * R, 0), egzoz: kok(0, yT - 2.1 * R, 0), purj: kok(1.5 * R, -1.7 * R, 0.3 * R) },
    ayarla, parcalar: { rotor, sabit, kabarcik: kab, akislar, ic, yT, rD, rI, R, yC, yI0, yI1, yM, rMan, rM, kanatSayisi: kanatSay, nozulSayisi: nS, difuzorKanat: 11 } });
}
