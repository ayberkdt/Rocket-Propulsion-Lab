/* motor-ed-rde.mjs — GENLEŞME–SAPMA (E-D) lülesi ve DÖNEN PATLAMA MOTORU (RDE): donanım + akış ışıması.
 *
 * E-D: geometri lule.mjs bicimGeometrisi('tikac', { alt: 'ed' }); iç serbest sınır (iz) edIcSinir: alçakta açık iz
 * (ortam havası girer, akış halkası daralır, pe = pa), yüksekte kapalı iz (sınır eksene kapanır, sabit ε).
 * RDE: kanal boyutları lule.mjs 'rde' gösterimi; dalga hızı model.mjs RDE.D varsayımı; akış yapısı rdeMalz gösterimi.
 *
 * Besleme: E-D'de `besleme` enjektör kubbesi tepesinde (yerel 0); parca = true iken besleme.mjs gucBasiYan 'tek'
 * (tek turbopompa + GG) ve tvcKur (gimbal + iki EMA, tırmanışta ±2° yalpa — gösterim). RDE'de `besleme` besleme
 * tablası üst yüzü merkezinde; parca = true iken besleme.mjs beslemeRDE (iki ana vana, plenumlara hat). */
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { aerospikeKontur } from '../roket_motor_ortak/lule.mjs';
import { konturR } from '../roket_motor_ortak/fizik.mjs';
import { KESIT, kesikMi, daireDizisi, civataHalkasi, flansCifti, kaynak, bant, korukluHat, orguluHat, dikme, manifold, boru, tupluMalz, isilMalz, sicakIsik, donel, otele, yProf, simitGeo } from './parcalar.mjs';
import { halkaPlumKur, rdeMalz, ornekle } from './plum-ileri.mjs';
import { ustYapi } from './motor-can.mjs';
import * as MD from './model.mjs';
import { gucBasiYan, beslemeRDE, tvcKur, yalpaHesap } from './besleme.mjs';
import { parcaNoktasi } from './motor-aerospike.mjs';

const aciK = (kesit) => ({ aci: kesit ? KESIT.aci : Math.PI * 2, bas: kesit ? KESIT.bas : 0 });
const D2R = Math.PI / 180;

/* ═════════════ E-D ═════════════ */
export function kurED(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const geo = MD.ed(), t = 0.014, A = aciK(kesit);
  const grup = new THREE.Group(), salinan = new THREE.Group(), donanim = new THREE.Group(); grup.add(salinan); salinan.add(donanim);
  /* dış cidar: oda silindiri + dudak + çan (tek kalın cidar), oda bölümü soğutma tüplü */
  const duvar = [[geo.xEnjektor, geo.rc], [geo.xBogaz - 0.03, geo.rc], ...geo.kontur];
  const isil1 = isilMalz(THREE, tupluMalz(THREE, M.inconel, { n: 150, aci: A.aci, guc: 0.8 }), [[-geo.L, 640], [-0.3, 720], [0.02, 860], [0.3, 760]]);
  /* iç astar: yanma görmüş bakır, pürüzlü; parlak bakırda çan içi ışıklar arka duvarda nokta yansıması yapıyordu */
  const astarIc = M.bakir.clone(); astarIc.roughness = 0.7; astarIc.color.multiplyScalar(0.45); astarIc.envMapIntensity = 0.5;
  donanim.add(kalinDuvarDonel(THREE, { ic: yProf(duvar), kalinlik: t, ...A, seg: 160, malz: isil1.malz, kesitMalz: M.kesit, icMalz: astarIc }));
  for (const f of [0.3, 0.6, 0.88]) { const x = geo.L * f; donanim.add(bant(THREE, { r: konturR(geo.kontur, x) + t * 0.8, y: -x, h: 0.03, t: 0.009, malz: M.titanyum, kesit })); }
  donanim.add(flansCifti(THREE, { r0: geo.rc + t * 0.5, r1: geo.rc + 0.06, y: -0.06, h: 0.016, n: 24, malz: M.inconel, civataMalz: M.paslanmaz, contaMalz: M.kaucuk, kesit }));
  donanim.add(manifold(THREE, { R: konturR(geo.kontur, geo.L * 0.92) + t + 0.03, r: 0.026, y: -geo.L * 0.92, malz: M.paslanmaz, kesit, n: 40, agizBoy: 0.025, agizR: 0.006, agizYon: 1 }));
  donanim.add(kaynak(THREE, { r: konturR(geo.kontur, geo.L * 0.45) + t, y: -geo.L * 0.45, malz: M.inconel, kesit }));
  const yEnj = -geo.xEnjektor, ust = ustYapi(THREE, M, { yEnj, rc: geo.rc, t, kesit, parca }); donanim.add(ust.grup);
  const rM = konturR(geo.kontur, geo.L * 0.92) + t + 0.03;
  let besleme = ust.besleme, tvc = null;
  if (parca) {
    const yT = ust.yTop, kut = (r, phi, y) => [r * Math.sin(phi), y - yT, r * Math.cos(phi)], phiY = 1.77 + Math.PI;
    /* yakıt: tek turbopompa → MFV → çıkış manifoldu (soğutma girişi); LOX: tank → körüklü hat → MOV → kubbe */
    const kubbe = { p: [0.564 * ust.R * Math.sin(1.9), yEnj + 0.16 - yT, 0.564 * ust.R * Math.cos(1.9)], d: [0.6 * Math.sin(1.9), 0.8, 0.6 * Math.cos(1.9)] };
    besleme = gucBasiYan(THREE, M, { kesit, s: 1, R: ust.R, cevrim: 'tek', hedef: {
      lox: kubbe, yak: { p: kut(rM, phiY, -geo.L * 0.92 + 0.026), d: [0, 1, 0], ara: [kut(rM + 0.12, phiY, -geo.L * 0.45)] },
      ust: 0.22, dokum: -0.75 } });
    besleme.position.y = yT; donanim.add(besleme);
    tvc = tvcKur(THREE, M, { kesit, s: 1, yTop: yT, R: ust.R, yEnj, salinan }); grup.add(tvc.sabit);
  } else {
    const phiH = Math.PI * 1.15;
    donanim.add(korukluHat(THREE, [[Math.sin(phiH) * rM, -geo.L * 0.92, Math.cos(phiH) * rM], [Math.sin(phiH) * (rM + 0.1), -geo.L * 0.5, Math.cos(phiH) * (rM + 0.1)], [Math.sin(phiH) * 0.36, ust.yTop - 0.06, Math.cos(phiH) * 0.36], [-0.3, ust.yTop - 0.05, -0.12]], 0.026, M.inconel));
  }
  /* merkez gövde (sapma tablası): sap + içbükey tabla, kenarı akkor (ısıl, gösterim); taban düz */
  const tabla = yProf(geo.tabla);
  const isilT = isilMalz(THREE, M.inconel, [[0, 1500], [0.03, 1250], [0.12, 800], [0.3, 650]]);
  donanim.add(donel(THREE, tabla.slice().reverse(), isilT.malz, { seg: 128 }));
  const tabanMalz = M.inconel.clone(); tabanMalz.emissive.set(0xff6a20); tabanMalz.emissiveIntensity = 0;
  const tb = new THREE.Mesh(new THREE.CircleGeometry(geo.ri, 96), tabanMalz); tb.rotation.x = Math.PI / 2; tb.position.y = -0.0015; donanim.add(tb);
  donanim.add(civataHalkasi(THREE, { r: geo.ri * 0.62, y: -0.0015, n: 12, boyut: 0.007, malz: M.paslanmaz, ters: true }));
  /* sap tutucu: enjektörden geçen sabitleme kolları (kesitte görünür) */
  for (let i = 0; i < 3; i++) { const phi = i / 3 * Math.PI * 2 + 0.4; if (kesikMi(phi, kesit)) continue; const y = -geo.xEnjektor - 0.03; donanim.add(boru(THREE, [Math.sin(phi) * 0.045, y, Math.cos(phi) * 0.045], [Math.sin(phi) * (geo.rc - 0.005), y, Math.cos(phi) * (geo.rc - 0.005)], 0.008, M.titanyum)); }

  const isik1 = sicakIsik(THREE, { renk: 0xffa060, guc: 2.2, mesafe: 1.8, kaynak: 'sıcak gaz ışıması: halka boğaz ve tabla kenarı' }); isik1.position.set(0, -0.15, 0); salinan.add(isik1);
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 3, mesafe: 3, kaynak: 'plüm ışıması: çıkış altı' }); isik2.position.set(0, -geo.L - 0.4, 0); salinan.add(isik2);
  /* çan içi aydınlatma: eksen üstünde üç zayıf ışık; tek güçlü ışık arka duvarda sıcak leke yapıp izi aydınlık gösteriyordu.
     güç, duvar uzaklığının karesiyle büyür (alt kısımda çan geniş) */
  const isik3 = [[0.2, 0.04], [0.45, 0.09], [0.7, 0.16]].map(([y, g], i) => {
    const l = sicakIsik(THREE, { renk: 0xffc4a0, guc: g, mesafe: 2.2, kaynak: `akış halkası ışıması: çan içi ${i + 1}` });
    l.position.set(0, -geo.L * y, 0); l.userData.guc = g; salinan.add(l); return l; });
  /* iç akış çanın içinde: vekil yüzey duvarın hemen içinden, çıkıştan sonra plüm yarıçapına açılır (plum-ileri.mjs vekil) */
  const Lp = geo.L + geo.re * 8;
  const vekil = [[0, geo.rc * 0.99], ...geo.kontur.filter(p => p[0] > 0).map(([x, r]) => [x, r * 0.985]), [geo.L + geo.re * 0.6, geo.re * 1.3], [geo.L + geo.re * 2.5, geo.re * 1.9], [Lp, geo.re * 2.2]];
  const plum = halkaPlumKur(THREE, { L: Lp, R: geo.re * 2.2, ref: geo.re, yakit: 'hidrolox', parlak: 6, adim, vekil }); salinan.add(plum.mesh);   // ince akış tabakası: çizgi integrali küçük → parlaklık çarpanı büyük (gösterim)

  let iz = null, izYazi = '';
  const etiketler = [];
  etiketler.push({ k: 'tabla', ad: 'Sapma tablası (merkez gövde)', alt: `ri = ${MD.ondalik(geo.ri * 100, 1)} cm · kenarda genleşme yelpazesi`, p: () => new THREE.Vector3(geo.ri * 0.7, -0.01, geo.ri * 0.7) });
  etiketler.push({ k: 'bogaz', ad: 'Halka boğaz', alt: `akış dışa ${Math.round(geo.bogazAci / D2R)}° döner`, p: () => new THREE.Vector3(-geo.rc * 0.72, -geo.xBogaz + 0.01, -geo.rc * 0.72) });
  etiketler.push({ k: 'can', ad: 'Dış çan', alt: `ε = ${geo.eps} · süreklilikten kontur`, p: () => { const x = geo.L * 0.62, r = konturR(geo.kontur, x) + t; return new THREE.Vector3(Math.sin(-0.5) * r, -x, Math.cos(-0.5) * r); } });
  etiketler.push({ k: 'iz', ad: 'İz bölgesi (iç serbest sınır)', alt: () => izYazi, p: () => izP });
  if (parca) {
    etiketler.push({ k: 'enj', ad: 'Gimbal ve TVC eyleyicileri', alt: 'kardan yatak · 2 EMA · yalpa ±2° (gösterim)', p: () => tvc.pivot.clone().add(new THREE.Vector3(0, 0, 0.05)) });
    etiketler.push({ k: 'tp', ad: 'Turbopompa', alt: 'tek mil · GG sürüşlü (gösterim)', p: () => parcaNoktasi(THREE, besleme, 'tpY', 0.08) });
    etiketler.push({ k: 'gg', ad: 'Gaz jeneratörü', alt: 'türbini sürer · egzoz atılır', p: () => parcaNoktasi(THREE, besleme, 'gg', 0.03) });
  } else etiketler.push({ k: 'enj', ad: 'Enjektör ve gimbal', alt: 'sap enjektörden geçer', p: () => new THREE.Vector3(0, ust.yTop + 0.15, 0.05) });
  let izP = new THREE.Vector3(0, -0.4, 0);
  const yalpa = {};

  function guncelle({ oz, t: zaman, k, azHareket, tirman }) {
    if (parca) { const y = yalpaHesap(yalpa, { t: zaman, tirman, azHareket }); tvc.ayarla(y); besleme.userData.ayarla({ t: zaman, k, azHareket, yunus: y.yunus }); }
    iz = oz.iz; const L = geo.L, ri = geo.ri;
    /* iç sınır örnekleri: açık izde Bézier (tabla kenarından ilk açıyla, çıkışta rCikis'te eksenel); kapalıda doğru */
    const icPts = [];
    for (let i = 0; i <= 30; i++) {
      const s = i / 30, x = L * s; let r;
      if (iz.tur === 'acik') { const r2 = iz.rCikis, ta = Math.tan(Math.max(1e-3, iz.aci)); let x1 = Math.min(0.9 * L, Math.max(0.05 * L, (r2 - ri) / ta)); const u = solveU(x, x1, L); r = (1 - u) ** 2 * ri + 2 * (1 - u) * u * r2 + u * u * r2; }
      else r = Math.max(0, ri * (1 - x / iz.xKapanma));
      icPts.push([x, r]);
    }
    const dis = ornekle([[0, geo.rc], ...geo.kontur.filter(p => p[0] > 0)], L, r => r * 0.99);
    const ic = ornekle(icPts, L);
    const acik = iz.tur === 'acik';
    const peT = MD.basincOrani(geo.ek.Me, MD.G) * oz.pc, oran = oz.pa > 0 ? peT / oz.pa : Infinity;
    /* A0: boğaz alanı (π atıldı). Boğaz eğik (akış dışa ~87° döner), radyal aralık değil: çıkış halkası π(re² − ri²) = ε·A* */
    plum.guncelle({ ic, dis, span: L, A0: (geo.re * geo.re - ri * ri) / geo.eps, elmas: acik ? 0.15 : oz.pa > 0 ? Math.min(0.85, Math.log(Math.max(1, oran)) / 1.6) : 0, Lc: geo.re * 2.4,
      yayil: oz.pa > 0 ? 0.04 : 0.3, taban: 0, icKat: 0.9, zaman, gaz: k,
      /* akış halkası dış çana yaslı (ışıma duvara yakın), iz sınırında kesme tabakası, izde dönen cep (kapalıda sıcak), yelpaze */
      cekMerkez: 0.85, kesme: 0.5, cep: acik ? 0.06 : 0.2, cepR: ri * 0.55, cepS: ri * 0.55, yelpaze: 2.2, kesit });
    const kk = 0.6 + 0.4 * k;
    isilT.u.uIsGuc.value = kk; isil1.u.uIsGuc.value = kk; tabanMalz.emissiveIntensity = (acik ? 0.05 : 0.3) * kk;
    isik1.intensity = 5 * kk; isik2.intensity = 9 * kk; isik3.forEach(l => { l.intensity = l.userData.guc * kk; });
    const q = icPts[12]; izP = new THREE.Vector3(Math.max(0.02, q[1]) * 0.7, -q[0], Math.max(0.02, q[1]) * 0.7);
    izYazi = acik ? `açık iz · ortam havası girer · ilk açı +${MD.ondalik(iz.aci / D2R, 1)}°` : `kapalı iz · ${Number.isFinite(iz.xKapanma) && iz.xKapanma < L ? 'eksene kapanır' : 'yavaş kapanır'} · ilk açı −${MD.ondalik(Math.abs(iz.aci) / D2R, 1)}°`;
  }
  return { grup, donanim, besleme, tvc: tvc?.sabit ?? null, cerceve: tvc ? [donanim, tvc.sabit] : null, guncelle, etiketler, kamera: { yon: [1.0, -0.1, 1.0], hedefY: 0 } };
}
/** Bézier x(u) = 2(1−u)u·x1 + u²·L → u (ikinci derece çözüm). */
function solveU(x, x1, L) { const a = L - 2 * x1, b = 2 * x1; if (Math.abs(a) < 1e-9) return x / b; const d = Math.max(0, b * b + 4 * a * x); return (-b + Math.sqrt(d)) / (2 * a); }

/* ═════════════ RDE ═════════════ */
export function kurRDE(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const R = MD.rde(), { Ro, Ri, Lc } = R, A = aciK(kesit);
  const grup = new THREE.Group(), donanim = new THREE.Group(); grup.add(donanim);
  const rDis = Ro + 0.024;
  /* dış gövde: kalın cidar, iki flanş, enstrüman ağızları */
  const dis = [[0.02, Ro], [-Lc, Ro]];
  const isilD = isilMalz(THREE, M.bakir, [[-Lc, 700], [-0.03, 820], [0, 760]]);
  /* kesitte iki katman okunur: ince bakır astar (sıcak yüz, Ro … Ro + 5 mm) ve koyu çelik gövde */
  const astarK = M.bakir.clone(); astarK.side = THREE.DoubleSide; astarK.roughness = 0.35;
  const govdeK = M.paslanmaz.clone(); govdeK.side = THREE.DoubleSide; govdeK.color.multiplyScalar(0.45); govdeK.roughness = 0.7;
  const rAs = Ro + 0.005;
  donanim.add(kalinDuvarDonel(THREE, { ic: dis, dis: [[0.02, rAs], [-Lc, rAs]], ...A, seg: 128, malz: M.bakir, kesitMalz: astarK, icMalz: isilD.malz }));
  donanim.add(kalinDuvarDonel(THREE, { ic: [[0.02, rAs + 0.0005], [-Lc, rAs + 0.0005]], dis: [[0.02, rDis], [-Lc, rDis]], ...A, seg: 128, malz: M.paslanmaz, kesitMalz: govdeK, icMalz: M.paslanmaz }));
  donanim.add(flansCifti(THREE, { r0: Ro + 0.002, r1: rDis + 0.03, y: 0.022, h: 0.01, n: 16, malz: M.paslanmaz, civataMalz: M.titanyum, contaMalz: M.kaucuk, kesit }));
  donanim.add(donel(THREE, [[-Lc - 0.012, Ro + 0.001], [-Lc - 0.012, rDis + 0.022], [-Lc + 0.004, rDis + 0.022], [-Lc + 0.004, rDis]], M.paslanmaz, { kesit }));
  donanim.add(civataHalkasi(THREE, { r: rDis + 0.012, y: -Lc - 0.012, n: 16, boyut: 0.005, malz: M.titanyum, kesit, ters: true }));
  /* basınç ölçer ağızları: üç yükseklikte, radyal, altıgen somunlu (yüksek frekanslı ölçerler — gösterim) */
  const olcer = new THREE.CylinderGeometry(0.0045, 0.0045, 0.03, 12); olcer.rotateX(Math.PI / 2); olcer.translate(0, 0, rDis + 0.012);
  const somun = new THREE.CylinderGeometry(0.0065, 0.0065, 0.006, 6); somun.rotateX(Math.PI / 2); somun.translate(0, 0, rDis + 0.004);
  for (const [y, n, f] of [[-0.022, 12, 0], [-0.055, 8, 0.2], [-0.088, 8, 0.6]]) { donanim.add(daireDizisi(THREE, olcer, M.titanyum, { n, r: 0, y, kesit, faz: f })); donanim.add(daireDizisi(THREE, somun, M.paslanmaz, { n, r: 0, y, kesit, faz: f })); }
  /* iç gövde + çıkışta kısa tıkaç (lule.mjs aerospikeKontur, ε = 8; iç gövde yarıçapına ölçekli — gösterim) */
  const sp = aerospikeKontur({ re: 1, eps: R.eps, n: 50 });
  const kTk = Ri / sp.pts[0].r;
  const plug = sp.pts.filter((_, i) => i % 2 === 0).map(p => [-Lc - p.x * kTk * 0.6, p.r * kTk]).filter(([, r]) => r > 0.004);
  const icProf = [[0.03, Ri], [-Lc, Ri], ...plug, [plug.at(-1)[0] - 0.003, 0.0005]];
  const isilI = isilMalz(THREE, M.bakir, [[-Lc - 0.08, 900], [-Lc, 820], [-0.03, 860], [0, 760]]);
  donanim.add(donel(THREE, icProf, isilI.malz, { seg: 128 }));
  /* enjektör tablası: halka (Ri…Ro), delik sıraları; üstte iki plenum + besleme ağızları */
  const plaka = new THREE.Mesh(new THREE.RingGeometry(Ri, Ro, 96, 1), M.paslanmaz); plaka.rotation.x = Math.PI / 2; plaka.position.y = -0.0005; donanim.add(plaka);
  const delik = new THREE.CircleGeometry(0.0011, 8); delik.rotateX(Math.PI / 2);
  const kara = new THREE.MeshBasicMaterial({ color: 0x050505 });
  donanim.add(daireDizisi(THREE, delik, kara, { n: 120, r: Ri + 0.0035, y: -0.0012, faz: 0 }));
  donanim.add(daireDizisi(THREE, delik, kara, { n: 120, r: Ro - 0.0035, y: -0.0012, faz: 0.026 }));
  const ust = new THREE.Group(); ust.position.y = 0.032; donanim.add(ust);
  ust.add(donel(THREE, [[0, 0.02], [0, rDis + 0.03], [0.018, rDis + 0.03], [0.018, 0.02]], M.aluminyum, { kesit }));
  ust.add(manifold(THREE, { R: Ro + 0.018, r: 0.011, y: 0.03, malz: M.paslanmaz, kesit, n: 4, agizBoy: 0.03, agizR: 0.006, agizYon: 1 }));
  ust.add(manifold(THREE, { R: Ri - 0.02, r: 0.009, y: 0.028, malz: M.inconel, kesit, n: 4, agizBoy: 0.03, agizR: 0.005, agizYon: 1 }));
  /* ön patlatıcı (ateşleyici) tüpü: kanala teğet girer */
  const phiP = Math.PI * 1.25, px = Math.sin(phiP), pz = Math.cos(phiP), tx = Math.cos(phiP), tz = -Math.sin(phiP);
  donanim.add(boru(THREE, [px * rDis + tx * 0.0, -0.012, pz * rDis + tz * 0.0], [px * (rDis + 0.05) + tx * 0.06, 0.0, pz * (rDis + 0.05) + tz * 0.06], 0.006, M.inconel));
  /* deney tezgâhı bağlantısı: üst tabla + dört yük hücresi dikmesi (itki ölçümü — gösterim) */
  /* tezgâh tablası çerçeve: ortası açık (oksitleyici hattı plenuma yukarıdan iner), yakıt plenumunun üstünde boşluk */
  const tez = new THREE.Group(); tez.position.y = parca ? 0.085 : 0.07; donanim.add(tez);
  if (parca) { for (const [x, z, w, d] of [[0, 0.1, 0.24, 0.04], [0, -0.1, 0.24, 0.04], [0.1, 0, 0.04, 0.16], [-0.1, 0, 0.04, 0.16]]) { const b = new THREE.Mesh(new THREE.BoxGeometry(w, 0.012, d), M.siyahBoya); b.position.set(x, 0, z); tez.add(b); } }
  else tez.add(new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.012, 0.24), M.siyahBoya));
  for (const [x, z] of [[0.095, 0.095], [-0.095, 0.095], [0.095, -0.095], [-0.095, -0.095]]) { if (kesit && x > 0 && z > 0) continue; tez.add(boru(THREE, [x, 0, z], [x, 0.12, z], 0.009, M.paslanmaz)); const lc = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.03, 20), M.siyahBoya); lc.position.set(x, 0.1, z); tez.add(lc); }
  tez.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  const y0 = 0.032 + 0.018;
  let besleme;
  if (parca) {
    /* plenumlar: yakıt R = Ro + 0,018 (r 0,011), oksitleyici R = Ri − 0,02 (r 0,009); merkezleri y = 0,062 / 0,060 */
    const phY = Math.PI * 0.6, phO = Math.PI * 1.9, rY = Ro + 0.018 + 0.011, rO = Ri - 0.02;
    besleme = beslemeRDE(THREE, M, { kesit, hedef: {
      yak: { p: [rY * Math.sin(phY), 0.062 - y0, rY * Math.cos(phY)], d: [Math.sin(phY), 0, Math.cos(phY)] },
      oks: { p: [rO * Math.sin(phO), 0.06 + 0.009 - y0, rO * Math.cos(phO)], d: [0, 1, 0], ara: [[rO * 1.4 * Math.sin(phO), 0.075, rO * 1.4 * Math.cos(phO)]] },
      ust: 0.14 } });
  } else {
    besleme = new THREE.Group(); besleme.name = 'besleme';
    besleme.userData.baglanti = { aciklama: 'yerel 0: besleme tablası üst yüzü merkezi; yakıt plenumu R = Ro + 0,018, oksitleyici plenumu R = Ri − 0,02 (4 ağız)' };
    for (const [phi, mz, rr] of [[Math.PI * 0.9, M.paslanmaz, Ro + 0.018], [Math.PI * 1.6, M.inconel, Ri - 0.02]]) {
      if (kesikMi(phi, kesit)) continue;
      besleme.add(orguluHat(THREE, [[Math.sin(phi) * rr, 0.04, Math.cos(phi) * rr], [Math.sin(phi) * (rr + 0.02), 0.09, Math.cos(phi) * (rr + 0.02)], [Math.sin(phi) * 0.2, 0.12, Math.cos(phi) * 0.2]], 0.007, mz, M.paslanmaz));
    }
  }
  besleme.position.y = y0; donanim.add(besleme);
  /* patlama alanı (kanal ortası) + dalga cephesini izleyen ışıklar */
  const rM = 0.5 * (Ro + Ri), dalga = rdeMalz(THREE, { Lc });
  /* hacim izlenimi: kanal genişliğine yayılmış dört eş merkezli yarı saydam kabuk (toplamalı, derinlik yazmaz) */
  /* kabuklar kesitte de tam tur kalır: iç gövde arkadaki kanalı örttüğü için cephe deseni yalnız açılan dilimde, yarı saydam gaz olarak görünür */
  const tA = [0, Math.PI * 2];
  for (const dr of [-0.0036, -0.0012, 0.0012, 0.0036]) { const a = new THREE.Mesh(new THREE.CylinderGeometry(rM + dr, rM + dr, Lc, 256, 1, true, ...tA), dalga.malz); a.position.y = -Lc / 2; a.renderOrder = 9; grup.add(a); }
  const cIsik = [0, 1].map(i => { const l = sicakIsik(THREE, { renk: 0xffc080, guc: 0.004, mesafe: 0.12, kaynak: `patlama cephesi ışıması ${i + 1}` }); grup.add(l); return l; });
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 0.25, mesafe: 0.5, kaynak: 'plüm ışıması: tıkaç altı' }); isik2.position.set(0, -Lc - 0.12, 0); grup.add(isik2);
  const plum = halkaPlumKur(THREE, { L: 0.9, R: 0.24, ref: Ro, yakit: 'metalox', parlak: 0.42, adim }); plum.mesh.position.y = -Lc; grup.add(plum.mesh);

  const W = MD.rdeDalga();
  const etiketler = [];
  etiketler.push({ k: 'dalga', ad: `${W.n} patlama cephesi`, alt: `D = ${W.D} m/s (varsayım) · f = ${MD.ondalik(W.f / 1000, 1)} kHz`, p: () => cepheP });
  etiketler.push({ k: 'kanal', ad: 'Halka kanal', alt: `Ro − Ri = ${MD.ondalik((Ro - Ri) * 1000, 0)} mm · boy ${MD.ondalik(Lc * 100, 0)} cm (gösterim)`, p: () => new THREE.Vector3(Math.sin(Math.PI * 1.75) * rDis, -0.07, Math.cos(Math.PI * 1.75) * rDis) });
  etiketler.push({ k: 'enj', ad: 'Enjektör halkası', alt: '2 × 120 delik · iki plenum', p: () => new THREE.Vector3(Math.sin(Math.PI * 1.75) * (rDis + 0.03), 0.04, Math.cos(Math.PI * 1.75) * (rDis + 0.03)) });
  etiketler.push({ k: 'tikac', ad: 'Kısa tıkaç', alt: `ε = ${R.eps} · iç gövdenin devamı`, p: () => new THREE.Vector3(Ri * 0.5, -Lc - 0.03, Ri * 0.5) });
  etiketler.push({ k: 'olcer', ad: 'Basınç ölçer ağızları', alt: 'üç yükseklikte (gösterim)', p: () => new THREE.Vector3(Math.sin(Math.PI * 0.95) * (rDis + 0.03), -0.055, Math.cos(Math.PI * 0.95) * (rDis + 0.03)) });
  if (parca) {
    etiketler.push({ k: 'mfv', ad: 'Ana yakıt vanası', alt: 'pnömatik küresel vana → yakıt plenumu', p: () => parcaNoktasi(THREE, besleme, 'mfv', 0.02) });
    etiketler.push({ k: 'mov', ad: 'Ana oksitleyici vanası', alt: 'pnömatik küresel vana → LOX plenumu', p: () => parcaNoktasi(THREE, besleme, 'mov', 0.02) });
  }
  let cepheP = new THREE.Vector3(rM, -0.03, 0);

  function guncelle({ oz, t: zaman, k, azHareket }) {
    if (parca) besleme.userData.ayarla({ t: zaman, k, azHareket });
    const tt = azHareket ? 0.35 : zaman;
    const faz = 2 * Math.PI * W.gorselHz * tt;
    dalga.u.uFaz.value = faz; dalga.u.uN.value = W.n; dalga.u.uZaman.value = tt; dalga.u.uParlak.value = 0.3 * (0.6 + 0.4 * k);   // dört kabuk toplanır
    /* cephe θ = faz + 2πj/n (gölgelendiricide f = 0) */
    cIsik.forEach((l, j) => { const th = faz + j * 2 * Math.PI / W.n; l.position.set(rM * Math.sin(th), -0.025, rM * Math.cos(th)); l.intensity = 0.004 * (0.6 + 0.4 * k); });   // cidara ~5 mm: yakın alanda 1/d² patlamasın
    /* etiket: kameraya bakan çeyrekteki cephe */
    let en = null; for (let j = 0; j < W.n; j++) { const th = faz + j * 2 * Math.PI / W.n; const p = new THREE.Vector3(rM * Math.sin(th), -0.02, rM * Math.cos(th)); if (!en || p.x + p.z > en.x + en.z) en = p; }
    cepheP = en;
    const span = 0.6 * kTk * (sp.pts.at(-1).x) * 0.95;
    const icPts = plug.map(([y, r]) => [-(y + Lc), r]);
    plum.guncelle({ ic: ornekle(icPts, span), dis: ornekle([[0, Ro], [span * 0.4, Ro * 0.97], [span, Ro * 0.8]], span), span, A0: Ro * Ro - Ri * Ri, elmas: oz.pa > 0 ? 0.25 : 0, Lc: Ro * 1.6, yayil: oz.pa > 0 ? 0.05 : 0.3, taban: 0.3, icKat: 0.7, zaman, gaz: k });
    isilD.u.uIsGuc.value = 0.6 + 0.4 * k; isilI.u.uIsGuc.value = 0.6 + 0.4 * k; isik2.intensity = 0.25 * (0.6 + 0.4 * k);
  }
  return { grup, donanim, besleme, guncelle, etiketler, kamera: { yon: [1.0, 0.32, 1.05], hedefY: -0.03 }, dalga: W };
}
