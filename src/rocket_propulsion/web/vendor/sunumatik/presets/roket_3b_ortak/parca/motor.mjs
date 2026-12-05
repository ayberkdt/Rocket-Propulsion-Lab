/* motor.mjs — motorTopla: parça kütüphanesinden tam sıvı yakıtlı motor (2026-12-04; borulama gerçekçiliği 2026-12-05: hatlarda yastıklı kelepçe
 * ve kaynak halkaları, kablo demeti + bağlantı kutusu, turbopompa braketleri, vanalar uzatılmış bonnet'li gerçekçi küresel vana).
 * cevrim 'gg' (gaz jeneratörlü, açık çevrim: türbin egzozu lüle yanından atılır), 'kademeli' (ön yakıcılı kapalı çevrim:
 * türbin egzozu enjektöre gider), 'genlestirici' (ön yakıcı yok: soğutma ceketinde ısınan yakıt türbini döndürür).
 * İki ayrı turbopompa (LOX ve yakıt) — J-2 / RS-68 düzeni (GG gazı iki türbine paralel dağıtılır; gösterim).
 * Başlatma dizisi yasa.mjs BASLATMA (gösterim zamanları). Bütün parçalar TEK dünya düzlemiyle kesilir.
 * Eksen +Y yukarı; enjektör yüzü y = 0; olcek ≈ motor boyu (m). */
import { kurucu, AKIS_RENK, akisCizgisi, boru, hatDonatimi, kabloDemeti, destekBraketi, pahliKutuGeo, anRakor, yonlendir } from './temel.mjs';
import { kurItkiOdasi, kurGazJeneratoru, kurAtesleyici } from './yanma.mjs';
import { kurEnjektorKafasi } from './enjektor.mjs';
import { kurTurbopompa } from './turbopompa.mjs';
import { kurKureselVana } from './vana.mjs';
import { kurGimbal } from './yapi.mjs';
import { baslatmaDurumu, milAcisi } from './yasa.mjs';

const CEVRIM_AD = { gg: 'Gaz jeneratörlü motor', kademeli: 'Kademeli yanmalı motor (ön yakıcılı)', genlestirici: 'Genleştirici çevrimli motor' };

/** secenek: cevrim, olcek (m; 3), detay ('orta' varsayılan: montajda parça başına üçgen azaltılır), eps, kesitTur. */
export function motorTopla(THREE, M, secenek = {}) {
  const cevrim = ['gg', 'kademeli', 'genlestirici'].includes(secenek.cevrim) ? secenek.cevrim : 'gg';
  const H = secenek.olcek ?? 3, detay = secenek.detay ?? 'orta';
  const K = kurucu(THREE, M, { ...secenek, detay, olcek: H, kesitTur: secenek.kesitTur ?? 'yarim' }), g = K.kok;
  const ortak = { detay, duzlemler: K.duzlemler, ...(secenek.birlestir != null ? { birlestir: secenek.birlestir } : {}) };   // birlestir alt parçalara iletilir
  const rt = 0.05 * H, eps = secenek.eps ?? 14;
  const oda = K.alt(kurItkiOdasi(THREE, M, { ...ortak, rt, eps, epsReg: 5, uzanti: cevrim === 'genlestirici' ? 'niyobyum' : 'inconel' }));
  const rC = oda.userData.parcalar.rC;
  const enj = K.alt(kurEnjektorKafasi(THREE, M, { ...ortak, cap: 2 * rC, halka: 4, bolme: 6 }));
  const enjUst = enj.userData.parcalar.ust;
  const gim = K.alt(kurGimbal(THREE, M, { ...ortak, cap: 0.6 * rC })); gim.position.y = enjUst + 0.55 * 0.6 * rC;
  /* turbopompalar: mil dikey (pompa girişi yukarı), odanın iki yanında */
  const R2 = 0.022 * H, tpY = -0.02 * H;
  const tpYak = K.alt(kurTurbopompa(THREE, M, { ...ortak, cap: 2 * R2, salyangozAci: Math.PI })); tpYak.rotation.z = Math.PI / 2; tpYak.position.set(rC + 0.2 * H, tpY, 0);
  const tpOks = K.alt(kurTurbopompa(THREE, M, { ...ortak, cap: 2 * R2, salyangozAci: Math.PI })); tpOks.rotation.z = Math.PI / 2; tpOks.position.set(-(rC + 0.2 * H), tpY, 0);
  /* ana vanalar */
  const mov = K.alt(kurKureselVana(THREE, M, { ...ortak, cap: 0.045 * H, eyleyici: 'pnomatik' }));
  const mfv = K.alt(kurKureselVana(THREE, M, { ...ortak, cap: 0.045 * H, eyleyici: 'pnomatik' }));
  mov.position.set(-0.5 * rC, enjUst + 0.02 * H, -0.12 * H); mov.rotation.y = 0.5;
  mfv.position.set(rC + 0.08 * H, -0.2 * H, -0.12 * H); mfv.rotation.y = Math.PI / 2;
  /* GG / ön yakıcı + TEA-TEB */
  let gg = null, tea = null;
  if (cevrim !== 'genlestirici') {
    gg = K.alt(kurGazJeneratoru(THREE, M, { ...ortak, cap: 0.045 * H })); gg.position.set(rC + 0.16 * H, 0.2 * H, 0); gg.rotation.y = Math.PI;
    tea = K.alt(kurAtesleyici(THREE, M, { ...ortak, cap: 0.012 * H, tur: cevrim === 'gg' ? 'teateb' : 'torc' })); tea.position.set(rC + 0.16 * H, 0.34 * H, -0.1 * H);
  }
  g.updateMatrixWorld(true);
  const port = (p, ad) => { const b = p.userData.baglanti[ad]; if (!b) return null; const v = new THREE.Vector3(...b); p.localToWorld(v); return g.worldToLocal(v); };
  const hatlar = [];
  const hat = (noktalar, r, renk, anahtar, ad) => {
    const pts = noktalar.filter(Boolean).map(v => (v.isVector3 ? v.toArray() : v));
    const me = boru(K, pts, r, 'paslanmaz', { gerilim: 0.3 }); me.name = ad; g.add(me);
    const c = akisCizgisi(K, me.userData.egri, { n: K.Y ? 50 : 30, renk, kalin: r * 0.5, uzun: r * 3, parlak: anahtar === 'gaz' ? 1.4 : 1 }); g.add(c);
    /* hat donanımı (orta/yüksek ayrıntı): iki yastıklı kelepçe + bir kaynak halkası; uzak görünümde yok (çizim çağrısı) */
    if (!K.D && r > 0.0035 * H) g.add(hatDonatimi(K, me.userData.egri, r, { kelepceAralik: 0.34, ilk: 0.28, kaynak: [0.5] }));
    hatlar.push({ me, c, anahtar, ad }); return me;
  };
  const ust = (v, dy) => v.clone().add(new THREE.Vector3(0, dy, 0));
  const rh = 0.012 * H;
  /* LOX: tank → LOX pompası girişi; pompa çıkışı → MOV → LOX kubbesi */
  const oGir = port(tpOks, 'giris'), oCik = port(tpOks, 'cikis'), movG = port(mov, 'giris'), movC = port(mov, 'cikis'), kubbe = port(enj, 'oks');
  hat([ust(oGir, 0.25 * H), ust(oGir, 0.08 * H), oGir], rh * 1.4, AKIS_RENK.lox, 'oksBesleme', 'LOX besleme hattı');
  hat([oCik, oCik.clone().add(new THREE.Vector3(-0.04 * H, 0.02 * H, -0.05 * H)), ust(movG, -0.02 * H).add(new THREE.Vector3(-0.04 * H, 0, 0)), movG], rh, AKIS_RENK.lox, 'oks', 'LOX pompa çıkışı');
  hat([movC, movC.clone().add(new THREE.Vector3(0.05 * H, 0.03 * H, 0)), ust(kubbe, 0.06 * H), kubbe], rh, AKIS_RENK.lox, 'oks', 'LOX kubbe hattı');
  /* yakıt: tank → yakıt pompası; çıkış → MFV → soğutma ceketi girişi */
  const yGir = port(tpYak, 'giris'), yCik = port(tpYak, 'cikis'), mfvG = port(mfv, 'giris'), mfvC = port(mfv, 'cikis'), ceket = port(oda, 'yakitGiris');
  const yakRenk = cevrim === 'genlestirici' ? AKIS_RENK.lh2 : cevrim === 'kademeli' ? AKIS_RENK.rp1 : AKIS_RENK.rp1;
  hat([ust(yGir, 0.25 * H), ust(yGir, 0.08 * H), yGir], rh * 1.4, yakRenk, 'yakBesleme', 'Yakıt besleme hattı');
  hat([yCik, yCik.clone().add(new THREE.Vector3(0.04 * H, 0, -0.04 * H)), ust(mfvG, 0.05 * H), mfvG], rh, yakRenk, 'yak', 'Yakıt pompa çıkışı');
  hat([mfvC, mfvC.clone().add(new THREE.Vector3(0, -0.06 * H, 0.02 * H)), ceket.clone().add(new THREE.Vector3(0.06 * H, 0, 0)), ceket], rh, yakRenk, 'yak', 'Soğutma ceketi besleme');
  /* türbin sürüşü */
  const tgY = port(tpYak, 'gazGiris'), tgO = port(tpOks, 'gazGiris'), egY = port(tpYak, 'egzoz'), egO = port(tpOks, 'egzoz');
  if (gg) {
    const ggC = port(gg, 'cikis');
    hat([ggC, ggC.clone().add(new THREE.Vector3(0, -0.04 * H, 0.04 * H)), tgY.clone().add(new THREE.Vector3(0, 0.03 * H, 0)), tgY], rh * 0.9, AKIS_RENK.sicakGaz, 'gaz', cevrim === 'gg' ? 'GG gazı → yakıt türbini' : 'Ön yakıcı gazı → yakıt türbini');
    hat([ggC, ggC.clone().add(new THREE.Vector3(-0.1 * H, 0.06 * H, -0.04 * H)), new THREE.Vector3(0, enjUst + 0.1 * H, -0.2 * H), tgO.clone().add(new THREE.Vector3(0, 0.05 * H, 0)), tgO], rh * 0.9, AKIS_RENK.sicakGaz, 'gaz', cevrim === 'gg' ? 'GG gazı → LOX türbini' : 'Ön yakıcı gazı → LOX türbini');
    hat([port(tea, tea.userData.baglanti.cikis ? 'cikis' : 'azot'), port(gg, 'atesleyici')], rh * 0.3, AKIS_RENK.teateb, 'tea', 'Ateşleyici hattı');
  } else {
    const donus = ceket.clone().add(new THREE.Vector3(0, 0.1 * H, 0));
    hat([donus, donus.clone().add(new THREE.Vector3(0.08 * H, 0.05 * H, 0)), tgY], rh, AKIS_RENK.sicakGaz, 'gaz', 'Isınmış yakıt → yakıt türbini');
    hat([tgY.clone().add(new THREE.Vector3(0, 0.02 * H, 0.02 * H)), new THREE.Vector3(0, enjUst + 0.08 * H, -0.16 * H), tgO], rh * 0.8, AKIS_RENK.sicakGaz, 'gaz', 'Isınmış yakıt → LOX türbini');
  }
  /* türbin egzozu: gg → lüle yanından atılır; kademeli/genleştirici → enjektör yakıt girişine */
  const egzozAlt = new THREE.Vector3(oda.userData.parcalar.re * 0.6 + 0.08 * H, -oda.userData.parcalar.L * 0.62, 0.06 * H);
  if (cevrim === 'gg') {
    hat([egY, egY.clone().add(new THREE.Vector3(0, -0.06 * H, 0)), egzozAlt.clone().add(new THREE.Vector3(0.02 * H, 0.15 * H, 0)), egzozAlt], rh * 1.3, AKIS_RENK.sicakGaz, 'egzoz', 'Türbin egzozu (yakıtça zengin, atılır)');
    const egzozAlt2 = egzozAlt.clone(); egzozAlt2.x *= -1;
    hat([egO, egO.clone().add(new THREE.Vector3(0, -0.06 * H, 0)), egzozAlt2.clone().add(new THREE.Vector3(-0.02 * H, 0.15 * H, 0)), egzozAlt2], rh * 1.3, AKIS_RENK.sicakGaz, 'egzoz', 'LOX türbini egzozu');
  } else {
    const enjY = port(enj, 'yak');
    hat([egY, egY.clone().add(new THREE.Vector3(0.04 * H, -0.04 * H, 0)), enjY.clone().add(new THREE.Vector3(0.1 * H, 0, 0)), enjY], rh * 1.2, AKIS_RENK.sicakGaz, 'egzoz', 'Türbin egzozu → enjektör');
    hat([egO, egO.clone().add(new THREE.Vector3(-0.04 * H, -0.04 * H, 0)), new THREE.Vector3(-rC * 1.3, 0.03 * H, 0.1 * H), enjY.clone().add(new THREE.Vector3(0, 0.02 * H, 0.06 * H))], rh * 1.2, AKIS_RENK.sicakGaz, 'egzoz', 'LOX türbini egzozu → enjektör');
  }
  /* ── tesisat: kablo demetleri (bağlantı kutusu → vana eyleyicileri, ateşleyici) ve turbopompa braketleri ── */
  if (!K.D) {
    const kutuP = new THREE.Vector3(0.12 * H, enjUst + 0.15 * H, -0.2 * H);
    const bkutu = K.mesh(pahliKutuGeo(0.07 * H, 0.04 * H, 0.05 * H, 0.004 * H), 'siyahAnot', { isim: 'bağlantı kutusu' }); bkutu.position.copy(kutuP); g.add(bkutu);
    const rc = 0.0016 * H;
    const kablo = (hedef, ek = 0.05) => { if (!hedef) return; const h = hedef.clone(); g.add(kabloDemeti(K, [kutuP.toArray(), kutuP.clone().add(new THREE.Vector3((h.x - kutuP.x) * 0.3, ek * H, (h.z - kutuP.z) * 0.2)).toArray(), h.clone().add(new THREE.Vector3(0, ek * 0.6 * H, 0)).toArray(), h.toArray()], { r: rc, n: 3, baglar: 4 })); };
    kablo(port(mov, 'eyleyici')); kablo(port(mfv, 'eyleyici'), 0.08);
    if (tea) kablo(port(tea, 'azot') ?? port(tea, 'cikis'), 0.04);
    if (gg) kablo(port(gg, 'atesleyici'), 0.06);
    /* turbopompa braketleri: yanma odası cidarından pompa gövdesine yatay destek (titreşim ve ağırlık yükü) */
    for (const s of [-1, 1]) g.add(destekBraketi(K, [s * rC * 1.02, tpY, -0.04 * H], [s * (rC + 0.2 * H - 0.045 * H), tpY, -0.04 * H], { kalin: 0.003 * H, genis: 0.012 * H }));
  }
  let son = null;
  const ayarla = ({ t = 0, faz = null } = {}) => {
    const d = baslatmaDurumu(t, cevrim); son = d;
    const aci = milAcisi(t, cevrim);
    mov.userData.ayarla({ acik: d.mov, t, akis: d.mov * d.devir });
    mfv.userData.ayarla({ acik: d.mfv, t, akis: d.mfv * d.devir });
    for (const tp of [tpYak, tpOks]) tp.userData.ayarla({ aci, t, akis: d.devir, sicak: d.gg, kavitasyon: 0 });
    gg?.userData.ayarla({ yanma: d.gg, yesil: d.yesilGG, t });
    tea?.userData.ayarla({ ates: d.igGG, t, yesil: d.yesilGG, flas: d.igGG >= 0 && d.igGG < 0.4 ? 1 : 0 });
    oda.userData.ayarla({ yanma: d.oda, yesil: d.yesilOda, t, akis: d.mfv * d.devir });
    enj.userData.ayarla({ t, akis: Math.min(d.mov, 0.3 + d.oda) * (d.oda > 0.02 || d.mov > 0.5 ? 1 : 0) });
    const yogun = { oksBesleme: Math.max(d.mov, d.arindirma * 0.2), oks: d.mov * Math.max(0.25, d.devir), yakBesleme: Math.max(d.mfv, 0.15 * d.devir), yak: d.mfv * Math.max(0.25, d.devir), gaz: d.gg, egzoz: d.gg * d.devir, tea: d.igGG >= 0 && d.igGG < 0.6 ? 1 : 0 };
    for (const h of hatlar) h.c.userData.ayarla({ t, hiz: (h.anahtar === 'gaz' || h.anahtar === 'egzoz' ? 0.6 : 0.3) * H / 3, yogun: yogun[h.anahtar] ?? 0 });
    void faz;
    return d;
  };
  ayarla({ t: 0 });
  return K.bitir({ ad: CEVRIM_AD[cevrim], kaynak: 'montaj gösterimdir: parça boyutları olcek\'e orantılı, J-2 / RS-68 düzeni (iki turbopompa); başlatma dizisi yasa.mjs BASLATMA (gösterim zamanları); çevrim güç dengesi sayfada roket_motor_ortak/cevrim.mjs', olcek: H,
    baglanti: { oksGiris: ust(oGir, 0.25 * H).toArray(), yakGiris: ust(yGir, 0.25 * H).toArray(), gimbal: [0, gim.position.y + 0.3 * rC, 0], cikis: port(oda, 'cikis').toArray() }, ayarla,
    parcalar: { oda, enj, gim, tpYak, tpOks, mov, mfv, gg, tea, hatlar, cevrim, durum: () => son } });
}
