/* bolum-cevrim.mjs — 4. bölüm: motor çevrimleri (roket_motor_cevrimler sayfasının kapsamı). Sekiz çevrim, beş aile; aile içinde
 * tür seçimi panelde. Her çevrim 3B akış yolu şeması: tanklar, pompalar, mil(ler), türbin(ler), GG / ön yakıcı(lar), soğutma
 * ceketi, oda; akış parçacıkları akışkana göre renkli, miller döner. Güç dengesi canlı: cevrimCoz / ggCoz (model.mjs).
 * URL: ?cevrim=basinc|elektrik|gg|genlestirici|bosaltma|kademeli-yakit|kademeli-oks|tam-akis &ornek=merlin|f1 &k=0…100.
 * Şema yerleşimi GÖSTERİMDİR (ölçekli değil); yalnız akış yolu ve güç dengesi modeldendir. */
import { kurucu, donelGeo, cylGeoY, boru, akisCizgisi, AKIS_RENK, TAM, pahliKutuGeo } from '../roket_3b_ortak/parca/temel.mjs';
import { kurItkiOdasi, kurGazJeneratoru } from '../roket_3b_ortak/parca/yanma.mjs';
import { RENK } from '../roket_motor_ortak/renk.mjs';
import { AILELER, KAYDIR, kaydirVarsayilan, cevrimHesap, cevrimBul } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik } from './ortak.mjs';

const MW = (P) => (P >= 1e6 ? `${ondalik(P / 1e6, P >= 1e7 ? 1 : 2)} MW` : `${ondalik(P / 1e3, 1)} kW`);
const MPa = (p) => `${ondalik(p / 1e6, 1)} MPa`;
const yakRenk = (y) => (/H2/.test(y) ? AKIS_RENK.lh2 : /CH4/.test(y) ? AKIS_RENK.ch4 : AKIS_RENK.rp1);
const oksRenk = (o) => (/NTO|N2O4/.test(o) ? '#d9905c' : AKIS_RENK.lox);
const GAZ_F = AKIS_RENK.sicakGaz, GAZ_O = '#ffc08a';
const OZET = {
  basinc: 'Pompa yok: helyum tankları tank basıncını odanın üstünde tutar, itki maddeleri basınç farkıyla akar. Basit ve güvenilir; ama tank duvarı kalın ve ağır olur, oda basıncı düşük kalır.',
  elektrik: 'Pompaları batarya ve elektrik motorları döndürür; türbin, GG ve sıcak gaz yolu yoktur. Küçük motorlarda basit; enerji yoğunluğu bataryayla sınırlıdır.',
  gg: 'Gaz jeneratörü az miktarda yakıt ve oksitleyiciyi yakıtça zengin yakar; gaz türbini döndürür ve dışarı atılır. Atılan debi itkiye pek katkı vermez: açık çevrimin bedeli birkaç yüzde Isp. Merlin ve F-1 bu çevrimdedir.',
  genlestirici: 'Ön yakıcı yok: soğutma ceketinde ısınan hidrojen buharlaşıp türbini döndürür, sonra odaya girer (kapalı). Türbin gücü ceketin ısı alımıyla sınırlı olduğundan büyük motorlarda yetmez.',
  bosaltma: 'Ceketten ısınan yakıtın bir kısmı türbini döndürüp dışarı atılır (boşaltmalı genleştirici). Türbin basınç oranı yüksek olabilir; bedeli atılan debidir.',
  'kademeli-yakit': 'Yakıtın hepsi (ya da çoğu) ve az oksijen ön yakıcıda yakıtça zengin yanar; gaz türbini döndürdükten sonra ana enjektöre girer. Kapalı çevrim: debi kaybı yok, oda basıncı yüksek. RS-25 böyledir.',
  'kademeli-oks': 'Oksijenin hepsi ve az yakıt ön yakıcıda oksijence zengin yanar; sıcak oksijen türbini döndürüp ana odaya gider. Kerosende kurum sorununu çözer, ama sıcak oksijene dayanıklı malzeme ister. RD-180 böyledir.',
  'tam-akis': 'İki ön yakıcı: bütün oksijen oksijence zengin, bütün yakıt yakıtça zengin ön yakıcıdan geçer; her biri kendi türbinini döndürür, ana odada iki gaz buluşur. Türbin gazı sıcaklıkları düşük kalır. Raptor böyledir.',
};

/** Şema kurucu: id → Group (userData: ayarla, etiketler(son)). Yerleşim: tanklar üstte, mil(ler) arkada (z = −0,35), oda ortada. */
function semaKur(THREE, M, id, s) {
  const K = kurucu(THREE, M, { detay: 'orta', olcek: 2.4, birlestir: false }), g = K.kok, V = (x, y, z) => new THREE.Vector3(x, y, z);
  const oR = oksRenk(s.motor.oks), yR = yakRenk(s.motor.yak), akislar = [], miller = [], alevler = [], E = {};
  const zM = -0.38, yM = 1.22;
  /* tank: kapsül, kaynak dikişi halkaları */
  const tank = (x, ad, renk) => {
    const t = new THREE.Group(); t.position.set(x, 1.82, 0); g.add(t);
    const p = [[0, 0.42]]; for (let i = 1; i <= 8; i++) { const a = i / 8 * Math.PI / 2; p.push([0.2 * Math.sin(a), 0.22 + 0.2 * Math.cos(a), -1]); }
    p.push([0.2, -0.22, -1]); for (let i = 1; i <= 8; i++) { const a = i / 8 * Math.PI / 2; p.push([0.2 * Math.cos(a), -0.22 - 0.2 * Math.sin(a), -1]); }
    t.add(K.mesh(donelGeo(THREE, p, { seg: 48 }), 'aluminyum', { isim: ad }));
    for (const y of [0.22, -0.22]) t.add(K.mesh(donelGeo(THREE, [[0.201, y - 0.006], [0.206, y - 0.006], [0.206, y + 0.006], [0.201, y + 0.006]], { seg: 48 }), 'paslanmaz'));
    t.add(K.mesh(donelGeo(THREE, [[0.2005, -0.12], [0.2015, -0.12], [0.2015, 0.12], [0.2005, 0.12]], { seg: 48 }), renk === oR ? 'maviAnot' : 'zeytin'));
    E[ad] = t; return t;
  };
  const pompa = (x, ad) => {
    const p = new THREE.Group(); p.position.set(x, yM, zM); g.add(p);
    const gv = K.mesh(donelGeo(THREE, [[0.03, -0.05], [0.075, -0.05, 0.01], [0.09, 0, -1], [0.075, 0.05, 0.01], [0.03, 0.06], [0.03, 0.1, 0], [0.045, 0.1, 0.004], [0.045, 0.12], [0, 0.12], [0, -0.05]], { seg: 40, eksen: 'x' }), 'aluminyum', { isim: ad });
    p.add(gv); E[ad] = p; return p;
  };
  const turbin = (x, ad) => {
    const t = new THREE.Group(); t.position.set(x, yM, zM); g.add(t);
    t.add(K.mesh(donelGeo(THREE, [[0.03, -0.045], [0.12, -0.045, 0.01], [0.13, 0, -1], [0.12, 0.045, 0.01], [0.03, 0.045]], { seg: 48, eksen: 'x' }), 'inconel', { isim: ad }));
    E[ad] = t; return t;
  };
  const mil = (x0, x1, renk = 0xd0d4dc) => {   // dönen mil: görünür olsun diye üç boyalı şerit (gösterim)
    const m = new THREE.Group(); m.position.set((x0 + x1) / 2, yM, zM); g.add(m);
    const c = K.mesh(cylGeoY(0.018, 0.018, Math.abs(x1 - x0), 20).rotateZ(Math.PI / 2), 'satenPaslanmaz', { isim: 'mil' }); m.add(c);
    for (let i = 0; i < 3; i++) { const b = K.mesh(pahliKutuGeo(Math.abs(x1 - x0) * 0.9, 0.006, 0.01, 0.002), 'siyahAnot'); b.position.set(0, Math.sin(i / 3 * TAM) * 0.019, Math.cos(i / 3 * TAM) * 0.019); b.rotation.x = -i / 3 * TAM; m.add(b); }
    miller.push(m); return m;
  };
  /* ön yakıcı / GG: y ekseninde 180° döndürülür → oksitleyici girişi −x (sol, O pompası tarafı), yakıt girişi +x (sağ): ince besleme hatları kesişmez */
  const yakici = (x, y, ad) => { const gg = kurGazJeneratoru(THREE, M, { cap: 0.06, detay: 'dusuk' }); gg.position.set(x, y, zM); gg.rotation.y = Math.PI; gg.updateMatrix(); g.add(gg); gg.name = ad; alevler.push(gg); E[ad] = gg; return gg; };
  const ag = (gg, ad) => V(...gg.userData.baglanti[ad]).applyMatrix4(gg.matrix);   // bağlantı noktası, şema koordinatında
  const hat = (pts, r, renk, ad, tur = 'sivi') => {
    const me = boru(K, pts.map(v => (v.isVector3 ? v.toArray() : v)), r, tur === 'gaz' ? 'inconel' : tur === 'elek' ? 'kaucuk' : 'paslanmaz', { gerilim: 0.2, kes: false }); me.name = ad; g.add(me);
    const c = akisCizgisi(K, me.userData.egri, { n: 34, renk, kalin: r * 0.6, uzun: r * 3.5, parlak: tur === 'gaz' ? 1.5 : 1.1, kes: false }); g.add(c);
    akislar.push({ c, tur }); return me;
  };
  /* oda (kendi kurucusu; dusuk ayrıntı) */
  const oda = kurItkiOdasi(THREE, M, { rt: 0.05, eps: 10, epsReg: 4, ec: 3, detay: 'dusuk', birlestir: true, akisRenk: yR }); oda.position.set(0, 0.98, 0); g.add(oda); alevler.push(oda); E.oda = oda;
  const op = oda.userData.parcalar, yG = op.regSon[1] + 0.98, rG = op.regSon[0] + 0.05;
  const kubbe = K.mesh(donelGeo(THREE, [[0, 0.1], [0.05, 0.1, 0.01], [0.09, 0.03, -1], [0.1, 0], [0, 0]], { seg: 40 }), 'paslanmaz', { isim: 'enjektör kubbesi' }); kubbe.position.y = 0.98; g.add(kubbe);
  const eO = V(-0.04, 1.08, 0), eF = V(0.05, 1.07, 0), ceketGir = V(rG, yG, 0), ceketCik = V(op.rC + 0.07, 0.94, 0);
  tank(-0.7, 'Oksitleyici tankı', oR); tank(0.7, 'Yakıt tankı', yR);
  const tO = V(-0.7, 1.4, 0), tF = V(0.7, 1.4, 0);
  const egzoz = (bas, ad) => { const uc = V(0.42, 0.42, -0.18); hat([bas, V(bas.x + 0.06, bas.y - 0.25, bas.z + 0.05), V(uc.x, uc.y + 0.25, uc.z), uc], 0.028, GAZ_F, ad, 'gaz');
    const a = K.mesh(donelGeo(THREE, [[0.028, 0.02], [0.034, 0.02], [0.05, -0.06], [0.044, -0.06], [0.026, 0.0]], { seg: 24 }), 'siyahBoya', { isim: 'egzoz ağzı' }); a.position.copy(uc); g.add(a); E.egzoz = a; };
  const aile = s.aile ?? id;
  if (id === 'basinc') {
    const he = new THREE.Group(); he.position.set(0, 1.9, -0.3); g.add(he);
    he.add(K.mesh(new THREE.SphereGeometry(0.13, 32, 20), 'karbonSarim', { isim: 'Helyum tüpü (COPV)' })); E['Helyum tüpü'] = he;
    const reg = K.mesh(pahliKutuGeo(0.08, 0.06, 0.06, 0.008), 'maviAnot', { isim: 'regülatör' }); reg.position.set(0, 1.68, -0.3); g.add(reg); E['Basınç regülatörü'] = reg;
    hat([V(0, 1.77, -0.3), V(0, 1.7, -0.3)], 0.01, AKIS_RENK.helyum, 'He', 'gaz');
    hat([V(-0.04, 1.68, -0.3), V(-0.4, 1.95, -0.2), V(-0.7, 2.28, 0)], 0.01, AKIS_RENK.helyum, 'He → O tankı', 'gaz');
    hat([V(0.04, 1.68, -0.3), V(0.4, 1.95, -0.2), V(0.7, 2.28, 0)], 0.01, AKIS_RENK.helyum, 'He → F tankı', 'gaz');
    hat([tO, V(-0.6, 1.25, 0), V(-0.2, 1.2, 0), eO], 0.022, oR, 'oksitleyici → enjektör');
    hat([tF, V(0.65, 1.0, 0.05), V(rG + 0.12, yG + 0.1, 0.05), ceketGir], 0.022, yR, 'yakıt → ceket');
    hat([ceketCik, V(ceketCik.x + 0.05, 1.08, 0), eF], 0.02, yR, 'ceket → enjektör');
  } else {
    const iki = id === 'tam-akis' || id === 'elektrik';
    const xPO = iki ? -0.62 : -0.42, xPF = iki ? 0.62 : 0.42;
    pompa(xPO, 'Oksitleyici pompası'); pompa(xPF, 'Yakıt pompası');
    hat([tO, V(tO.x, 1.3, zM * 0.4), V(xPO, yM + 0.16, zM)], 0.024, oR, 'O pompa girişi');
    hat([tF, V(tF.x, 1.3, zM * 0.4), V(xPF, yM + 0.16, zM)], 0.024, yR, 'F pompa girişi');
    const pOc = V(xPO, yM - 0.06, zM + 0.08), pFc = V(xPF, yM - 0.06, zM + 0.08);
    if (id === 'elektrik') {
      for (const [x, ad] of [[xPO + 0.2, 'Elektrik motoru (O)'], [xPF - 0.2, 'Elektrik motoru (F)']]) { const m = K.mesh(cylGeoY(0.05, 0.05, 0.16, 28).rotateZ(Math.PI / 2), 'siyahAnot', { isim: ad }); m.position.set(x, yM, zM); g.add(m); E[ad] = m; }
      mil(xPO, xPO + 0.13); mil(xPF - 0.13, xPF);
      const bat = K.mesh(pahliKutuGeo(0.34, 0.16, 0.16, 0.01), 'siyahAnot', { isim: 'Batarya' }); bat.position.set(0, 1.55, zM); g.add(bat); E.Batarya = bat;
      for (let i = 0; i < 6; i++) { const c = K.mesh(cylGeoY(0.018, 0.018, 0.02, 12), 'aluminyum'); c.position.set(-0.13 + i * 0.052, 1.64, zM); g.add(c); }
      hat([V(-0.12, 1.5, zM), V(xPO + 0.22, 1.36, zM), V(xPO + 0.2, yM + 0.05, zM)], 0.008, RENK.elek, 'kablo (O)', 'elek');
      hat([V(0.12, 1.5, zM), V(xPF - 0.22, 1.36, zM), V(xPF - 0.2, yM + 0.05, zM)], 0.008, RENK.elek, 'kablo (F)', 'elek');
      hat([pOc, V(-0.25, 1.12, -0.1), eO], 0.02, oR, 'O → enjektör');
      hat([pFc, V(0.5, 0.9, -0.05), V(rG + 0.1, yG + 0.08, 0), ceketGir], 0.02, yR, 'F → ceket');
      hat([ceketCik, V(ceketCik.x + 0.05, 1.08, 0), eF], 0.018, yR, 'ceket → enjektör');
    } else if (id === 'tam-akis') {
      turbin(-0.3, 'Oksitleyici türbini'); turbin(0.3, 'Yakıt türbini'); mil(-0.62, -0.3); mil(0.3, 0.62);
      const pbO = yakici(-0.3, 1.62, 'Oksijence zengin ön yakıcı'), pbF = yakici(0.3, 1.62, 'Yakıtça zengin ön yakıcı');
      const oO = ag(pbO, 'oks'), yO = ag(pbO, 'yak'), cO = ag(pbO, 'cikis'), oF = ag(pbF, 'oks'), yF = ag(pbF, 'yak'), cF = ag(pbF, 'cikis');
      hat([pOc, V(xPO - 0.06, 1.45, zM + 0.06), V(oO.x - 0.06, oO.y + 0.06, zM), oO], 0.018, oR, 'O → OR ön yakıcı');
      hat([pFc, V(0.5, 0.9, -0.05), V(rG + 0.1, yG + 0.08, 0), ceketGir], 0.018, yR, 'F → ceket');
      hat([ceketCik, V(0.5, 1.1, -0.1), V(yF.x + 0.08, yF.y - 0.02, zM), yF], 0.018, yR, 'ceket → FR ön yakıcı');
      /* küçük çapraz beslemeler: O pompasından FR'ye, F pompasından OR'ye; ön yakıcıların üstünden kemerle (kesişmez) */
      hat([V(pOc.x + 0.05, pOc.y, pOc.z), V(xPO + 0.05, 1.86, zM + 0.04), V(oF.x, 1.86, zM + 0.04), oF], 0.008, oR, 'O → FR ön yakıcı');
      hat([V(pFc.x - 0.05, pFc.y, pFc.z), V(xPF - 0.05, 1.5, zM - 0.06), V(yO.x + 0.05, yO.y, zM - 0.04), yO], 0.008, yR, 'F → OR ön yakıcı');
      hat([cO, V(cO.x, cO.y - 0.06, zM), V(-0.3, yM + 0.05, zM)], 0.025, GAZ_O, 'OR gaz → türbin', 'gaz');
      hat([cF, V(cF.x, cF.y - 0.06, zM), V(0.3, yM + 0.05, zM)], 0.025, GAZ_F, 'FR gaz → türbin', 'gaz');
      hat([V(-0.3, yM - 0.05, zM + 0.06), V(-0.15, 1.18, -0.15), eO], 0.03, GAZ_O, 'O-zengin gaz → enjektör', 'gaz');
      hat([V(0.3, yM - 0.05, zM + 0.06), V(0.15, 1.16, -0.15), eF], 0.03, GAZ_F, 'F-zengin gaz → enjektör', 'gaz');
    } else {
      turbin(0, aile === 'gg' ? 'GG türbini' : id.startsWith('kademeli') ? 'Türbin' : 'Genleştirici türbini'); mil(xPO, xPF);
      if (id === 'gg') {
        const gj = yakici(0.02, 1.64, 'Gaz jeneratörü'), gO = ag(gj, 'oks'), gF = ag(gj, 'yak'), gC = ag(gj, 'cikis');
        hat([pOc, V(-0.25, 1.12, -0.1), eO], 0.02, oR, 'O → enjektör');
        hat([pFc, V(0.5, 0.9, -0.05), V(rG + 0.1, yG + 0.08, 0), ceketGir], 0.02, yR, 'F → ceket');
        hat([ceketCik, V(ceketCik.x + 0.05, 1.08, 0), eF], 0.018, yR, 'ceket → enjektör');
        hat([V(pOc.x + 0.03, pOc.y, pOc.z), V(xPO + 0.03, 1.55, zM + 0.04), V(gO.x - 0.1, gO.y + 0.03, zM), gO], 0.007, oR, 'O → GG');
        hat([V(pFc.x - 0.03, pFc.y, pFc.z), V(xPF - 0.03, 1.5, zM + 0.04), V(gF.x + 0.1, gF.y, zM), gF], 0.007, yR, 'F → GG');
        hat([gC, V(gC.x, gC.y - 0.08, zM), V(0, yM + 0.05, zM)], 0.025, GAZ_F, 'GG gazı → türbin', 'gaz');
        egzoz(V(0.06, yM - 0.04, zM + 0.04), 'türbin egzozu (atılır)');
      } else if (id === 'genlestirici' || id === 'bosaltma') {
        hat([pOc, V(-0.25, 1.12, -0.1), eO], 0.02, oR, 'O → enjektör');
        hat([pFc, V(0.5, 0.9, -0.05), V(rG + 0.1, yG + 0.08, 0), ceketGir], 0.02, yR, 'F → ceket');
        hat([ceketCik, V(0.25, 1.35, -0.1), V(0.05, yM + 0.06, zM)], 0.02, GAZ_F === yR ? GAZ_F : '#bfe9ff', 'ısınmış H₂ → türbin', 'gaz');
        if (id === 'genlestirici') hat([V(-0.04, yM - 0.05, zM + 0.05), V(0.02, 1.14, -0.15), eF], 0.02, '#bfe9ff', 'türbin → enjektör', 'gaz');
        else { hat([V(ceketCik.x + 0.02, ceketCik.y, 0.02), V(ceketCik.x + 0.05, 1.08, 0.02), eF], 0.016, yR, 'ceket → enjektör'); egzoz(V(0.06, yM - 0.04, zM + 0.04), 'türbin egzozu (boşaltma)'); }
      } else {   // kademeli: tek ön yakıcı; yakıtça zenginde yakıt ceketten ön yakıcıya, oksijence zenginde oksijen ön yakıcıya
        const fz = id === 'kademeli-yakit';
        const pb = yakici(0.02, 1.64, fz ? 'Yakıtça zengin ön yakıcı' : 'Oksijence zengin ön yakıcı'), bO = ag(pb, 'oks'), bF = ag(pb, 'yak'), bC = ag(pb, 'cikis');
        hat([pFc, V(0.5, 0.9, -0.05), V(rG + 0.1, yG + 0.08, 0), ceketGir], 0.02, yR, 'F → ceket');
        if (fz) {
          hat([ceketCik, V(0.3, 1.3, -0.1), V(bF.x + 0.1, bF.y, zM), bF], 0.02, yR, 'ceket → ön yakıcı');
          hat([V(pOc.x + 0.03, pOc.y, pOc.z), V(xPO + 0.03, 1.55, zM + 0.04), V(bO.x - 0.1, bO.y + 0.03, zM), bO], 0.008, oR, 'O → ön yakıcı');
          hat([pOc, V(-0.25, 1.12, -0.1), eO], 0.02, oR, 'O → enjektör');
          hat([V(0, yM - 0.05, zM + 0.06), V(0.08, 1.15, -0.15), eF], 0.03, GAZ_F, 'F-zengin gaz → enjektör', 'gaz');
        } else {
          hat([pOc, V(xPO, 1.55, zM + 0.04), V(bO.x - 0.1, bO.y + 0.03, zM), bO], 0.02, oR, 'O → ön yakıcı');
          hat([V(ceketCik.x, ceketCik.y, 0.02), V(0.3, 1.3, -0.1), V(bF.x + 0.1, bF.y, zM), bF], 0.008, yR, 'F → ön yakıcı');
          hat([ceketCik, V(ceketCik.x + 0.05, 1.08, 0), eF], 0.018, yR, 'ceket → enjektör');
          hat([V(0, yM - 0.05, zM + 0.06), V(-0.08, 1.15, -0.15), eO], 0.03, GAZ_O, 'O-zengin gaz → enjektör', 'gaz');
        }
        hat([bC, V(bC.x, bC.y - 0.08, zM), V(0, yM + 0.05, zM)], 0.025, fz ? GAZ_F : GAZ_O, 'ön yakıcı gazı → türbin', 'gaz');
      }
    }
  }
  const ayarla = ({ t = 0, akis = 1 } = {}) => {
    for (const { c, tur } of akislar) c.userData.ayarla({ t, hiz: tur === 'gaz' ? 0.8 : tur === 'elek' ? 1.2 : 0.45, yogun: akis });
    for (const m of miller) m.rotation.x = t * 14 * akis;
    for (const a of alevler) a.userData.ayarla({ t, yanma: akis });
    return {};
  };
  ayarla({ t: 0 });
  K.bitir({ ad: `çevrim şeması: ${id}`, kaynak: 'gösterim (akış yolu topolojisi cevrim.mjs çevrim tanımından; yerleşim ölçeksiz)', olcek: 2.4, ayarla });
  g.userData.E = E;
  return g;
}

export default {
  id: 'cevrim', ad: 'Çevrimler',
  ustYazi: 'Bölüm 4 · Motor çevrimleri',
  baslik: 'Çevrimler: türbini kim döndürüyor?',
  altBaslik: 'Sekiz çevrim, beş aile; güç dengesi canlı: türbin gücü pompa gücüne eşit olmalı.',
  kur({ THREE, M, O }) {
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, 1.3, 0], r: 1.3, guc: 0.6 });
    let aile = 2, tur = 0, deger = null, s = null, cekimYenile = null, yenile = null;
    const q = O.q, bul = cevrimBul(q.get('cevrim'), q.get('ornek'));
    if (bul) [aile, tur] = bul;
    const sec = () => AILELER[aile].turler[Math.min(tur, AILELER[aile].turler.length - 1)];
    const kq = parseFloat(q.get('k'));
    if (Number.isFinite(kq)) { const K2 = KAYDIR[sec().id]; deger = K2.alt + (K2.ust - K2.alt) * Math.min(1, Math.max(0, kq / 100)); }
    const hesap = () => { s = cevrimHesap(sec().id, sec().ornek, deger); };
    const al = () => { const k = sec().id + ':' + sec().ornek; for (const [a, m] of Object.entries(yap)) m.visible = a === k; if (!yap[k]) { yap[k] = semaKur(THREE, M, sec().id, s); grup.add(yap[k]); } yap[k].visible = true; return yap[k]; };
    const bicimK = (K2, v) => (K2.bicim === 'yuzde' ? `${ondalik(v * 100, 0)}%` : K2.bicim === 'x' ? `${ondalik(v, 2)}×` : `${ondalik(v, 0)} ${K2.bicim}`);
    hesap();
    const B = {
      grup, secenekler: AILELER.map(a => a.ad), secimAdi: 'Çevrim ailesi', varsayilan: 2, kesitVar: false, sure: 6, donukT: 1.3, k1: null,
      isik: { merkez: [0, 1.3, 0], r: 2.2 },
      kaynak: 'Çevrim çözümleri roket_motor_ortak/cevrim.mjs (cevrimCoz; eski roket_motor_cevrimler sayfasıyla aynı): pompa özgül işi Δp/(ρ·ηp), türbin özgül işi cp·T0·ηt·(1 − PR^−(γ−1)/γ), güç dengesi kapalı çevrimde basınç ya da sıcaklık çözümüyle, açık çevrimde GG debisiyle sağlanır. Örnek motor verileri (itki, Isp, pc, O/F) Wikipedia sayfalarından, o dosyada kaynaklı; verimler, türbin giriş sıcaklıkları, basınç kayıp kesirleri VARSAYIM. Merlin 1D GG çözümü model.mjs ggCoz (aynı bağıntı; O/F 2,36 varsayım). Not: NK-33 oksijence zengin kademeli yanmalıdır; yakıtça zengin örnek RS-25. Kapalı genleştirici örneği cevrim.mjs\'deki Vinci (RL10 aynı aileden). Şema yerleşimi ölçeksiz GÖSTERİMDİR.',
      urlSecim() { return aile; },
      secimDegisti(i) { if (i !== aile) { aile = i; tur = AILELER[i].anahtar === 'kademeli' ? 2 : 0; deger = null; } hesap(); al(); },
      cekim() { const m = al(); return cerceve(THREE, m, { yon: [0.35, 0.28, 1], pay: 1.04, sagPay: 0.12, kaydir: [0, 0.05, 0] }); },
      etiketler() {
        const m = al(), E = m.userData.E, L = [];
        const ek = (ad, o, yerel, alt) => { if (o) L.push(etiket(ad, o, yerel, alt)); };
        const pomp = s.pompalar, tb = s.turbinler;
        ek('Oksitleyici tankı', E['Oksitleyici tankı'], [0, 0.3, 0], () => s.motor.oks);
        ek('Yakıt tankı', E['Yakıt tankı'], [0, 0.3, 0], () => s.motor.yak);
        const pO = pomp.find(p => /Oksit/.test(p.ad)), pF = pomp.find(p => /Yakıt/.test(p.ad));
        if (pO) ek('Oksitleyici pompası', E['Oksitleyici pompası'], [0, 0.08, 0], () => MW(pO.P));
        if (pF) ek('Yakıt pompası', E['Yakıt pompası'], [0, 0.08, 0], () => MW(pF.P));
        for (const t of tb) { const o = E[Object.keys(E).find(k => /türbin/i.test(k) && (tb.length === 1 || (/Oksit/.test(t.ad) ? /Oksit/.test(k) : /Yakıt/.test(k))))]; if (o && L.length < 6) ek(tb.length > 1 ? (/Oksit/.test(t.ad) ? 'O türbini' : 'F türbini') : 'Türbin', o, [0, -0.1, 0], () => `${MW(t.P)} · ${ondalik(t.T0, 0)} K`); }
        for (const k of Object.keys(E)) if (/ön yakıcı|Gaz jeneratörü|Helyum|Batarya|regülatör/i.test(k) && L.length < 7) ek(k, E[k], [0, k === 'Batarya' ? 0.1 : -0.02, 0], k === 'Batarya' && s.elektrik ? () => `${ondalik(s.elektrik.bataryaKutlesi, 1)} kg (model)` : undefined);
        if (L.length < 7 && E.egzoz) ek('Türbin egzozu', E.egzoz, [0, -0.06, 0], () => `atılan pay %${ondalik((s.ggKesri ?? 0) * 100, 1)}`);
        if (L.length < 7) ek('Ana oda + soğutma ceketi', E.oda, [0.1, -0.3, 0], () => `pc ${MPa(s.pc)}`);
        return L.slice(0, 7);
      },
      ekKur(el, f) {
        f.baslik('Tür ve ayar'); cekimYenile = f.cekimYenile; yenile = f.yenile;
        const A = AILELER[aile];
        if (A.turler.length > 1) {
          const fs = document.createElement('fieldset'); fs.className = 'm3-ek-secim';
          fs.innerHTML = `<legend>${A.ad}: tür</legend>` + A.turler.map((t, i) => `<label><input type="radio" name="m3-ctur" value="${i}"${i === tur ? ' checked' : ''}><span>${t.ad}</span></label>`).join('');
          fs.addEventListener('change', (e) => { tur = Number(e.target.value); deger = null; hesap(); al(); B._kaydirKur(); cekimYenile(); yenile(); });
          el.append(fs);
        }
        const kap = document.createElement('div'); kap.className = 'm3-ayarlar'; el.append(kap);
        B._kaydirKur = () => {
          const K2 = KAYDIR[sec().id], v = deger ?? kaydirVarsayilan(sec().id), adim = (K2.ust - K2.alt) / 100;
          kap.innerHTML = `<label class="m3-ayar"><span>${K2.ad}</span><output></output><input type="range" min="${K2.alt}" max="${K2.ust}" step="${adim}"></label>`;
          const inp = kap.querySelector('input'), out = kap.querySelector('output'); inp.value = v; out.textContent = bicimK(K2, v);
          inp.addEventListener('input', () => { deger = Number(inp.value); out.textContent = bicimK(K2, deger); hesap(); yenile(); });
        };
        B._kaydirKur();
        const tab = document.createElement('table'); tab.className = 'm3-tablo'; tab.id = 'm3-merdiven'; el.append(tab);
        const not = document.createElement('p'); not.className = 'm3-not'; not.textContent = 'Basınç merdiveni: pompa girişinden odaya (model).'; el.append(not);
      },
      guncelle(t) {
        const m = al(); m.userData.ayarla({ t, akis: s.uygulanabilir ? 1 : 0.15 });
        const tab = document.getElementById('m3-merdiven');
        if (tab) { const o = s.merdiven.oks, y = s.merdiven.yak, n = Math.max(o.length, y.length); let h = '<thead><tr><th>Konum</th><th>Oksitleyici</th><th>Yakıt</th></tr></thead><tbody>'; for (let i = 0; i < n; i++) h += `<tr><td>${(o[i] ?? y[i]).ad}${o[i] && y[i] && o[i].ad !== y[i].ad ? ' / ' + y[i].ad : ''}</td><td>${o[i] ? MPa(o[i].p) : '–'}</td><td>${y[i] ? MPa(y[i].p) : '–'}</td></tr>`; if (tab.dataset.h !== h) { tab.innerHTML = h + '</tbody>'; tab.dataset.h = h; } }
        const say = [['Örnek motor', `${s.motor.ad} (${s.motor.oks} / ${s.motor.yak})`], ['Oda basıncı', `${MPa(s.pc)}${s.etiket?.pc === 'kaynak' ? ' (kaynaklı)' : ' (varsayım)'}`], ['Toplam debi', `${ondalik(s.toplamDebi ?? s.m, 1)} kg/s`]];
        if (s.turbinler.length) { say.push(['Pompa gücü (toplam)', MW(s.Ppompa)], ['Türbin gücü (toplam)', MW(s.Pturbin)], ['Güç dengesi artığı', `${ondalik(s.artik * 100, 4)} %`]); for (const tb of s.turbinler) say.push([tb.ad, `PR ${ondalik(tb.PR, 2)} · ${ondalik(tb.akis, 1)} kg/s${tb.atilir ? ' · atılır' : ''}`]); }
        if (s.ggKesri != null) say.push(['Atılan debi payı', `${ondalik(s.ggKesri * 100, 2)}%`]);
        if (s.onYakiciMR != null) say.push(['Ön yakıcı O/F', ondalik(s.onYakiciMR, 2)]);
        if (s.elektrik) say.push(['Mil gücü (iki pompa)', MW(s.elektrik.Pmil)], ['Batarya kütlesi', `${ondalik(s.elektrik.bataryaKutlesi, 1)} kg`]);
        if (s.tankBasinci) say.push(['Tank basıncı (O / F)', `${MPa(s.tankBasinci.oks)} / ${MPa(s.tankBasinci.yak)}`]);
        say.push(['En yüksek pompa çıkışı', MPa(s.pompaCikisMax)]);
        return { ad: `${AILELER[aile].ad}${AILELER[aile].turler.length > 1 ? ` · ${sec().ad}` : ''}`, ozet: OZET[sec().id], sayilar: say,
          faz: s.uygulanabilir ? (s.turbinler.length ? `Güç dengesi: <b>türbin ${MW(s.Pturbin)} = pompa ${MW(s.Ppompa)}</b>` : s.elektrik ? `Batarya → motor → pompa · <b>${MW(s.elektrik.Pelek)}</b> elektrik` : `Tank basıncı itkiyi besler · <b>pompa yok</b>`) : `<b>Uygulanamaz:</b> ${s.uyari.join(' ')}` };
      },
    };
    al();
    return B;
  },
};
