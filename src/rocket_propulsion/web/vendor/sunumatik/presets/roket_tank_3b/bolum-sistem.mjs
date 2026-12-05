/* bolum-sistem.mjs — 5. bölüm: basınçlı besleme zinciri: COPV → regülatör → çek valfler → yakıt ve oksitleyici tankları → RCS iticisi.
 * Hepsi kütüphane fabrikalarıyla (kurCOPV, kurRegulator, kurCekValf, kurBlowdownTanki, kurRcsItici) kurulur; hatlar paslanmaz borudur.
 * Yerleşim GÖSTERİMDİR (gerçek bir uzay aracının düzeni değil). Sayılar model.mjs (SIS): helyum kütle korunumu, COPV politropik boşalma. */
import { kurCOPV } from '../roket_3b_ortak/parca/yapi.mjs';
import { kurRegulator } from '../roket_3b_ortak/parca/regulator.mjs';
import { kurCekValf } from '../roket_3b_ortak/parca/vana.mjs';
import { kurBlowdownTanki } from '../roket_3b_ortak/parca/tank.mjs';
import { kurRcsItici } from '../roket_3b_ortak/parca/rcs.mjs';
import { kurucu, boru } from '../roket_3b_ortak/parca/temel.mjs';
import { anRakor } from '../roket_3b_ortak/parca/borulama.mjs';
import { regulatorDenge } from '../roket_3b_ortak/parca/yasa.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { SIS, BLOW, RCS, sistemQ, sistemDurumu, rcsDizi, rcsGeometri, evre } from './model.mjs';
import { cerceve, isiklar, ondalik, mpa, zemineOtur } from './ortak.mjs';

const SURE = 18, RC = 0.012;
const OZET = 'Basınç beslemeli bir itki sistemi: 31 MPa\'lık helyum COPV\'den çıkan gaz regülatörde sabit 2,5 MPa\'ya iner, iki çek valften geçerek iki tankın gaz kubbesine girer (ters akışı çek valf keser). Tanklar blowdown değil, regülatörlü çalışır: diyafram sıvıyı sabit basınçla iticiye iter. Sıvı azaldıkça ullage büyür, bu hacmi COPV\'nin helyumu doldurur ve COPV basıncı politropik olarak düşer. İticinin solenoid vanaları açıldıkça NTO ve MMH enjektöre akar.';

export default {
  id: 'sistem', ad: 'Sistem',
  ustYazi: 'Bölüm 5 · Basınçlı besleme zinciri',
  baslik: 'Helyum COPV\'den iticiye: basınçlı besleme zinciri',
  altBaslik: 'Sıvı boşalırken ullage büyür ve COPV helyumu onu doldurur; iticiler darbe verir.',
  kur({ THREE, M }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0.4, 0.8, 0], r: 1.4, guc: 0.3 });
    const copv = kurCOPV(THREE, M, { cap: 0.4, boy: 1.2, detay: 'orta' });
    const reg = kurRegulator(THREE, M, { cap: RC, tur: 'yay', detay: 'orta' });
    /* soldaki tank (tYak değişkeni) OKSİTLEYİCİ, sağdaki (tOks değişkeni) YAKIT: iticinin oksitleyici girişi solda, yakıt girişi sağdadır (hatlar çaprazlanmasın) */
    const tYak = kurBlowdownTanki(THREE, M, { ri: SIS.Rtank.v, tur: 'diyafram', detay: 'orta', ayak: false }), tOks = kurBlowdownTanki(THREE, M, { ri: SIS.Rtank.v, tur: 'diyafram', detay: 'orta', ayak: false });
    const cvY = kurCekValf(THREE, M, { cap: 0.04, detay: 'orta' }), cvO = kurCekValf(THREE, M, { cap: 0.04, detay: 'orta' });
    const itici = kurRcsItici(THREE, M, { tur: 'draco', detay: 'orta', birlestir: true });
    const e = itici.userData, bi = itici.userData.baglanti, SK = 2.0;
    /* SIKI YERLEŞİM (grup yerel, m): COPV yatık, sol altta; regülatör hattın içinde COPV'nin sağ üstünde; iki tank yan yana; itici tankların arasında altta.
     * Her hat dik açılıdır; çek valfler, ortak gaz baradan tanklara inen kollardadır (paralel, birbirine seri değil). */
    const Y1 = 1.1, XT = [0.7, 1.42];
    copv.rotation.z = -Math.PI / 2; copv.position.set(-0.95, 0.38, 0);
    reg.scale.setScalar(4.2);
    tYak.position.set(XT[0], Y1, 0); tOks.position.set(XT[1], Y1, 0);
    cvY.rotation.z = -Math.PI / 2; cvO.rotation.z = -Math.PI / 2;   // varsayılan akış +X; kol aşağı iner → −Y
    cvY.scale.setScalar(1.6); cvO.scale.setScalar(1.6);
    itici.scale.setScalar(SK);
    for (const o of [copv, reg, tYak, tOks, cvY, cvO, itici]) { o.userData.kesit?.(true); grup.add(o); }
    grup.updateMatrixWorld(true);
    const W = (o, v) => { const r = new THREE.Vector3(...v); o.updateWorldMatrix(true, false); o.localToWorld(r); return grup.worldToLocal(r); };
    const cp = W(copv, [0, 0.42, 0]);                                   // COPV çıkışı (yatık: sağ uçta)
    reg.position.set(cp.x + 0.22, 0.78, 0); grup.updateMatrixWorld(true);
    { const ig = W(reg, reg.userData.baglanti.giris); reg.position.x += cp.x + 0.22 - ig.x; reg.position.y += 0.78 - ig.y; grup.updateMatrixWorld(true); }
    const ig = W(reg, reg.userData.baglanti.giris), og = W(reg, reg.userData.baglanti.cikis);
    const gazY = W(tYak, tYak.userData.baglanti.gaz), gazO = W(tOks, tOks.userData.baglanti.gaz);
    const cikY = W(tYak, tYak.userData.baglanti.cikis), cikO = W(tOks, tOks.userData.baglanti.cikis);
    const YB = Math.max(gazY.y, gazO.y) + 0.34, yv = (g) => g.y + 0.16;      // bara yüksekliği, çek valf merkezi
    cvY.position.set(gazY.x, yv(gazY), 0); cvO.position.set(gazO.x, yv(gazO), 0);
    itici.position.set((cikY.x + cikO.x) / 2, 0, 0); grup.updateMatrixWorld(true);
    { const v = W(itici, bi.oks); itici.position.y += 0.52 - v.y; itici.position.x += (cikY.x + cikO.x) / 2 - (W(itici, bi.oks).x + W(itici, bi.yak).x) / 2; } grup.updateMatrixWorld(true);
    const iOks = W(itici, bi.oks), iYak = W(itici, bi.yak);
    /* hatlar: hepsi dik açılı */
    const K = kurucu(THREE, M, { olcek: 1, kesitTur: 'yarim' }), G = K.kok;
    const kuru = [];
    const hat = (pts, ad, r = RC) => { const b = boru(K, pts.map((p) => [p.x ?? p[0], p.y ?? p[1], p.z ?? p[2]]), r, ad ?? 'paslanmaz', { kes: true, gerilim: 0.02 }); G.add(b); kuru.push(b); return b; };
    hat([[cp.x, cp.y, 0], [cp.x + 0.0, cp.y + 0.0, 0], [cp.x + 0.1, cp.y, 0], [cp.x + 0.1, ig.y, 0], [ig.x, ig.y, 0]], null, 0.016);                          // COPV → regülatör girişi
    hat([[og.x, og.y, 0], [og.x + 0.12, og.y, 0], [og.x + 0.12, YB, 0], [gazO.x, YB, 0]], null, 0.016);                                                     // regülatör çıkışı → bara
    for (const [c, gz, cv] of [[null, gazY, cvY], [null, gazO, cvO]]) { void c;
      hat([[gz.x, YB, 0], [gz.x, cv.position.y + 0.12, 0]]); hat([[gz.x, cv.position.y - 0.12, 0], [gz.x, gz.y + 0.02, 0]]); }
    hat([[cikY.x, cikY.y, 0], [cikY.x, iOks.y + 0.14, 0], [iOks.x, iOks.y + 0.14, 0], [iOks.x, iOks.y, 0]]);
    hat([[cikO.x, cikO.y, 0], [cikO.x, iYak.y + 0.14, 0], [iYak.x, iYak.y + 0.14, 0], [iYak.x, iYak.y, 0]]);
    const rak = (x, y, z = 0, rz = 0) => { const a = anRakor(K, 0.014, { L: 0.1 }); a.position.set(x, y, z); a.rotation.z = rz; G.add(a); };
    rak(gazY.x, cvY.position.y + 0.12, 0, Math.PI); rak(gazO.x, cvO.position.y + 0.12, 0, Math.PI);
    const Gh = K.bitir({ ad: 'Besleme hatları', kaynak: 'gösterim (paslanmaz hatlar)', olcek: 1, ayarla: () => ({}) }); grup.add(Gh); Gh.userData.kesit(true);
    /* vakum plümü (hipergolik) iticinin lüle çıkışında; itici SK kat büyütüldüğü için plüm de */
    const g = rcsGeometri('draco'), pl = plumKur(THREE, { re: e.re, uzunluk: 9 * e.re, yakit: 'hipergolik', parlak: 0.2 });
    const cu = W(itici, bi.cikis); pl.mesh.position.copy(cu); pl.mesh.scale.setScalar(SK); pl.mesh.userData.akis = true; pl.mesh.visible = false; grup.add(pl.mesh);
    zemineOtur(THREE, grup, 0.0); grup.updateMatrixWorld(true);
    let kesit = true, son = null;
    const nok = (o, v3) => (v) => { v.set(...v3); o.localToWorld(v); return v; };
    const nokG = (x, y, z = 0) => (v) => { v.set(x, y, z); grup.localToWorld(v); return v; };
    const L = (ad, nokta, alt = null) => ({ ad, alt, nokta });
    const B = {
      grup, secenekler: null, varsayilan: 0, kesitVar: true, patlatVar: false, sure: SURE, donukT: 7.5, k1: null, k2: null, isik: { merkez: [0.4, 0.8, 0], r: 1.6 },
      kaynak: 'Yerleşim GÖSTERİMDİR (zincirin iç düzeni genel bir basınçlı itki sistemidir; belirli bir uzay aracı değil). Tüm parçalar kütüphane fabrikalarıdır (COPV, regülatör, çek valf, diyaframlı tank, RCS iticisi); ölçekler sabit değildir (regülatör ve çek valf görünsün diye büyütüldü). Varsayım: COPV 31 MPa ve ≈ 0,075 m³ (kurCOPV geometrisinden türetildi), COPV boşalma politropik üssü n = 1,3 (yasa.mjs ile aynı), regülatör ayar basıncı 2,5 MPa (yasa.mjs REGULATOR; denge basıncı regulatorDenge ile hesaplanır), tank iç yarıçapı 250 mm, ilk ullage = hacim/4, T = 293 K. Türetim: helyum kütlesi m = p·V/(R·T) (HELYUM.R, ideal gaz), COPV kalan kütle korunumu ve politropik p ∝ mⁿ; tank ullage helyumu 2·p_reg·V_g/(R·T) (iki tank). MMH 875 ve NTO 1442,46 kg/m³ (roket_motor_ortak/cevrim.mjs). İtici sayıları rcsGeometri (Draco 400 N, Isp 300 s: Wikipedia "SpaceX Draco", erişim 2026-12-05; p_c varsayım).',
      secimDegisti() {}, kesitAyarla(b) { kesit = b; for (const o of [copv, reg, tYak, tOks, cvY, cvO, itici, Gh]) o.userData.kesit?.(b); },
      cekim() { return cerceve(THREE, grup, { yon: [0.4, 0.28, 1], pay: 0.86, sagPay: 0.1, kaydir: [0, 0, 0] }); },
      etiketler() {
        const so = (s) => (son ? s(son) : '');
        return [
          { ...L('Helyum COPV', nok(copv, [0.1, 0.0, 0]), () => so((z) => mpa(z.pCopv, 1))), taraf: 'sol' }, { ...L('Basınç düşürücü regülatör', nok(reg, [0, 0, 0]), () => so((z) => mpa(z.pReg, 2))), taraf: 'sol' },
          { ...L('Çek valf (×2)', nok(cvY, [0, 0, 0])), taraf: 'sol' }, { ...L('Oksitleyici tankı (NTO)', nok(tYak, [-0.2, 0.05, 0]), () => so((z) => `boşalan ${ondalik(z.mOks, 1)} kg`)), taraf: 'sol' },
          { ...L('Yakıt tankı (MMH)', nok(tOks, [0.2, 0.05, 0]), () => so((z) => `boşalan ${ondalik(z.mYak, 1)} kg`)), taraf: 'sag' },
          { ...L('Gaz barası', nokG((og.x + gazO.x) / 2 + 0.1, YB)), taraf: 'sag' }, { ...L('RCS iticisi', nok(itici, [0, e.yBog * 0.4, 0]), () => (son?.pcF ? `F ${ondalik(son.pcF, 0)} N` : '')), taraf: 'sag' },
        ];
      },
      guncelle(t) {
        const u = evre(t, SURE), q = sistemQ(u), S = sistemDurumu(q), d = rcsDizi(t);
        copv.userData.ayarla({ p: S.pCopv, pMax: SIS.p0.v });
        const rd = regulatorDenge(Math.max(S.pCopv, 6e6));
        reg.userData.ayarla({ p1: S.pCopv, p2: rd.p2, x: rd.x, t });
        tYak.userData.ayarla({ f: q, B: SIS.B.v, t }); tOks.userData.ayarla({ f: q, B: SIS.B.v, t });
        itici.userData.ayarla({ valf: d.valf, pc: d.pc, flas: d.flas, isi: d.isi, t });
        pl.mesh.visible = d.pc > 0.04;
        if (d.pc > 0.04) pl.guncelle(plumDurumu({ g: RCS.gamma.v, eps: g.eps.v, pc: Math.max(0.15e6, d.pc * g.pc.v), pa: 0, re: e.re }), { zaman: t, gaz: d.pc });
        son = { ...S, pReg: rd.p2, pcF: d.pc * g.F.v };
        return {
          ad: 'Basınçlı besleme zinciri', ozet: OZET,
          sayilar: [
            ['COPV basıncı', mpa(S.pCopv, 2)], ['COPV helyum kütlesi', `${ondalik(S.mCopv, 2)} kg (ilk ${ondalik(S.m0, 2)})`],
            ['Regülatör çıkışı p_reg', mpa(rd.p2, 2)], ['Tank ullage (her biri)', `${ondalik(S.Vg * 1000, 1)} / ${ondalik(S.Vt * 1000, 1)} L`],
            ['Tankların aldığı helyum', `${ondalik(S.mHeKullan, 3)} kg`], ['Boşalan MMH · NTO', `${ondalik(S.mYak, 1)} kg · ${ondalik(S.mOks, 1)} kg`],
            ['İtici itkisi (anlık)', `${ondalik(d.pc * g.F.v, 0)} N`],
          ],
        };
      },
    };
    void kesit; void BLOW;
    return B;
  },
};
