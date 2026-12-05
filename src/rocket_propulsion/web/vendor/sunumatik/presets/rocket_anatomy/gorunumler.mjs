/* ROKET ANATOMİSİ — yedi görünüm. Her görünüm: sahnedeki parçalar, her parçanın ayrılma ofseti (m) ve dönüşü (rad,
 * k = 1'de), ayrılma sırası (gecikme), etiketler (çapa yerel noktası + hesaptan gelen metin), bakış yönü ve kesit.
 * Metindeki her sayı arac.mjs / lv-parts.mjs'ten okunur. */
import * as A from './arac.mjs';
import { partById, STAGES } from '../launch_vehicle/lv-parts.mjs';

const tr = (v, n = 0) => (Math.abs(v) < 0.5 * 10 ** -n ? 0 : v).toFixed(n).replace('.', ',').replace('-', '−').replace(/\B(?=(\d{3})+(?!\d))(?=[^,]*(,|$))/g, ' ');
const ton = kg => `${tr(kg / 1000, 1)} t`;
export const GORUNUMLER = [
  { id: 'arac', ad: 'Araç', ust: 'Q1 · Alt sistemler', baslik: 'Önce alt sistemleri ayır', yol: ['Fırlatma aracı', 'Alt sistemler'], faz: 'Rampada' },
  { id: 'yuk', ad: 'Faydalı yük', ust: 'Q2 · Kaporta altı', baslik: 'Yükü taşıyan her şey', yol: ['Fırlatma aracı', '2. kademe', 'Faydalı yük'], faz: 'Kaporta ayrılması' },
  { id: 'ust', ad: 'Üst kademe', ust: 'Q3 · 2. kademe', baslik: 'Yörüngeyi bitiren kademe', yol: ['Fırlatma aracı', '2. kademe'], faz: 'Kademe ayrılması' },
  { id: 'lox', ad: 'LOX tankı', ust: 'Q4 · Kriyojenik rampa', baslik: '300 K dünyada 90 K bir sistem', yol: ['Fırlatma aracı', '1. kademe', 'LOX tankı'], faz: 'Rampada · dolu' },
  { id: 'rp1', ad: 'RP-1 ve ara tank', ust: 'Q5 · Yakıt bölümü', baslik: 'Oksijen yakıtın içinden geçer', yol: ['Fırlatma aracı', '1. kademe', 'RP-1 tankı'], faz: 'Rampada · dolu' },
  { id: 'motorlar', ad: 'Motor bölümü', ust: 'Q6 · Arka bölüm', baslik: 'Dokuz motor, bir itki yapısı', yol: ['Fırlatma aracı', '1. kademe', 'Arka bölüm'], faz: 'Kalkış' },
  { id: 'motor', ad: 'Motor', ust: 'Q7 · Tek motor', baslik: 'Bir motorun içi', yol: ['Fırlatma aracı', '1. kademe', 'Motor'], faz: 'Ateşleme' },
];

/** görünümü kur: { kok, parcalar: [{ obj, ofset, don, gecikme }], etiketler, bakis, mod, kesit, lejant, merkez } */
export function kurGorunum(THREE, K, id) {
  /* her parça kendi sınır kutusu merkezindeki bir pivota sarılır: dönüş parçanın kendi merkezinde olur (aracın z = 0 noktasında değil) */
  const G = new THREE.Group(), P = [], E = [], ekle = (obj, ofset = [0, 0, 0], { don = [0, 0, 0], gecikme = 0, olcek = 1 } = {}) => {
    const c = new THREE.Box3().setFromObject(obj).getCenter(new THREE.Vector3()), piv = new THREE.Group();
    piv.position.copy(c); obj.position.sub(c); piv.add(obj); G.add(piv);
    P.push({ obj: piv, ofset, don, gecikme, olcek, taban: piv.position.clone(), tabanDon: piv.rotation.clone() }); return obj;
  };
  const etiket = (obj, nokta, ad, alt, taraf) => E.push({ obj, nokta, ad, alt, taraf });
  const I = A.IST, sL = A.sivi('s1-lox-tank'), sR = A.sivi('s1-rp1-tank'), s2L = A.sivi('s2-lox-tank'), s2R = A.sivi('s2-rp1-tank'), isil = A.isil(), H9 = A.motorHalkasi();
  const st1 = STAGES[0], st2 = STAGES[1], ms1 = A.motorProfil('s1'), ms2 = A.motorProfil('s2'), kap = A.kaportaGeo(), og = A.ogive(kap.R, kap.L);
  const s2Taban = s2MotorTaban();
  let v = { kok: G, parcalar: P, etiketler: E, bakis: [1, 0.25, 1.6], mod: 'satir', kesit: false, lejant: false };

  if (id === 'arac') {
    /* tüm araç, eksen çaprazda; montaj grupları eksen boyunca, kaporta yarıları yanlara açılır */
    const motorlar = new THREE.Group(); for (const [x, z] of H9.konum) motorlar.add(K.at(K.motorS1(), x, I.itki.z0, z));
    const it = K.itkiYapisi(), arka = new THREE.Group(); arka.add(it.yapi, it.kalkan);
    const rp1 = new THREE.Group(); rp1.add(K.tank('s1-rp1-tank', { kesit: false, sivi: false, kopuk: false }), K.isaret(A.R_CEKIRDEK, I.rp1.sil0 + 1.2, I.rp1.sil1 - 1.0, 0, 1.1, 'SUNUMATİK')); for (let i = 0; i < 4; i++) rp1.add(K.inisAyagi(i * Math.PI / 2 + Math.PI / 4));
    const ara = K.silindirKabuk(I.araTank.z0, I.araTank.z1, K.M.boya, K.M.boyaIc, { cerceve: 1 });
    const lox = new THREE.Group(); lox.add(K.tank('s1-lox-tank', { kesit: false, sivi: false }), K.kabloYolu(I.rp1.z0 + 0.4, I.lox.sil1)); for (let i = 0; i < 4; i++) lox.add(K.izgaraKanat(i * Math.PI / 2 + Math.PI / 4));
    const ak = K.araKademe(), m2 = K.at(K.motorS2(), 0, s2Taban, 0);
    const ust = new THREE.Group(), ie = K.ileriEtek({ kesit: false }); ust.add(K.tank('s2-rp1-tank', { kesit: false, sivi: false, kopuk: false }), K.tank('s2-lox-tank', { kesit: false, sivi: false, kopuk: false }), K.itkiKonisi(), ie.etek, ie.rcs);
    const yuk = new THREE.Group(), u = K.uydu(), ad = K.adaptor(); yuk.add(ad.govde, ad.kelepce, u.govde, u.ara, u.kanatSol, u.kanatSag, u.anten, u.yildiz);
    const kS = K.kaportaYarisi(-1), kG = K.kaportaYarisi(1);
    const adim = 2.6;
    ekle(motorlar, [0, -2.4 * adim, 0], { gecikme: 0.36 }); ekle(arka, [0, -1.6 * adim, 0], { gecikme: 0.3 }); ekle(rp1, [0, -0.8 * adim, 0], { gecikme: 0.24 });
    ekle(ara, [0, 0, 0]); ekle(lox, [0, 0.8 * adim, 0], { gecikme: 0.06 }); ekle(ak, [0, 1.8 * adim, 0], { gecikme: 0.12 }); ekle(m2, [0, 2.6 * adim, 0], { gecikme: 0.18 });
    ekle(ust, [0, 3.3 * adim, 0], { gecikme: 0.2 }); ekle(yuk, [0, 4.1 * adim, 0], { gecikme: 0.12 });
    ekle(kS, [-1.6, 5.0 * adim, 0], { don: [0, 0, 0.32], gecikme: 0 }); ekle(kG, [1.6, 5.0 * adim, 0], { don: [0, 0, -0.32], gecikme: 0 });
    const mT = partById('s1-motor'), it2 = partById('itki-yapisi');
    etiket(motorlar, [0, -1.0, 0], `${H9.n} motor`, `LOX/RP-1 · ${tr(mT.massKg, 0)} kg · ${tr(st1.itkiN / 1000, 0)} kN`, 'alt');
    etiket(arka, [0, 1.4, 0], 'Arka bölüm', `itki yapısı ve ısı kalkanı · ${tr(it2.massKg / 1000, 1)} t`, 'ust');
    etiket(rp1, [0, (I.rp1.z0 + I.rp1.z1) / 2, 0], 'RP-1 tankı', `${tr(sR.V, 1)} m³ kerosen · ${ton(sR.kg)}`, 'alt');
    etiket(ara, [0, (I.araTank.z0 + I.araTank.z1) / 2, 0], 'Ara tank', 'tanklar arası yapı', 'ust');
    etiket(lox, [0, (I.lox.z0 + I.lox.z1) / 2, 0], '1. kademe LOX tankı', `${tr(sL.V, 1)} m³ · ${ton(sL.kg)} · 90 K`, 'ust');
    etiket(ak, [0, (I.araKademe.z0 + I.araKademe.z1) / 2, 0], 'Ara kademe', 'vakum çanını barındırır', 'alt');
    etiket(m2, [0, -2.2, 0], 'Vakum motoru', `ε = ${ms2.eps} · ${tr(st2.itkiN / 1000, 0)} kN`, 'ust');
    etiket(ust, [0, (I.s2rp1.z0 + I.s2lox.z1) / 2, 0], 'Üst kademe', `LOX/RP-1 · ${ton(s2L.kg + s2R.kg)} itici`, 'alt');
    etiket(yuk, [0, I.yuk.pos?.[2] ?? (I.yuk.z0 + I.yuk.z1) / 2, 0], 'Faydalı yük + adaptör', `${ton(partById('faydali-yuk').massKg)} · LEO`, 'alt');
    etiket(kG, [kap.R * 0.7, kap.z1, 0], 'Kaporta', `teğet ogive · Ø ${tr(2 * kap.R, 1)} m`, 'ust');
    v = { ...v, merkez: [0, 36, 0], kokDon: [0, 0.3, -1.38], bakis: [0, 0.16, 1], mesafeCarpani: 0.6 };
  }

  if (id === 'yuk') {
    const u = K.uydu(), ad = K.adaptor(), kS = K.kaportaYarisi(-1), kG = K.kaportaYarisi(1), ie = K.ileriEtek({ kesit: false });
    const etek = new THREE.Group(); etek.add(ie.etek, ie.rcs);
    ekle(etek, [0, -1.6, 0], { gecikme: 0.3 }); ekle(ad.govde); ekle(ad.kelepce, [0, 0.7, 0], { gecikme: 0.25 }); ekle(ad.yay, [0, 1.05, 0], { gecikme: 0.25 });
    ekle(u.ara, [0, 1.5, 0], { gecikme: 0.2 }); ekle(u.govde, [0, 2.1, 0], { gecikme: 0.18 }); ekle(u.itici, [0, 1.8, 0], { gecikme: 0.18 });
    ekle(u.kanatSol, [-1.25, 2.1, 0], { gecikme: 0.12 }); ekle(u.kanatSag, [1.25, 2.1, 0], { gecikme: 0.12 }); ekle(u.anten, [0.2, 3.1, 0], { gecikme: 0.1 }); ekle(u.yildiz, [0, 2.8, 0], { gecikme: 0.1 });
    ekle(kS, [-3.4, 0.2, -2.6], { don: [0, -0.55, 0.12], gecikme: 0 }); ekle(kG, [3.4, 0.2, -2.6], { don: [0, 0.55, -0.12], gecikme: 0 });
    const z = I.yuk.z0;
    etiket(kG, [kap.R, kap.z1 + 1.2, 0], 'Kaporta yarısı', `teğet ogive · ρ = ${tr(og.rho, 2)} m`, 'sag');
    etiket(kS, [-kap.R + 0.1, kap.z0 + 2, 0], 'Akustik battaniye', 'kaportanın iç yüzü', 'sol');
    etiket(u.govde, [0.85, z + 1.6, 0.85], 'Uydu gövdesi', 'çok katlı yalıtım (MLI)', 'sag');
    etiket(u.kanatSag, [1.0, z + 1.4, 0.4], 'Güneş kanadı', '4 panel, katlı', 'sag');
    etiket(u.anten, [0, 0.12, 0], 'Yüksek kazançlı anten', 'parabolik, f = 0,42 m', 'sol');
    etiket(u.yildiz, [0.45, z + 2.95, -0.55], 'Yıldız izleyiciler', 'yönelim belirleme', 'sol');
    etiket(ad.kelepce, [0.5, I.adaptor.z1 + 0.02, 0], 'Marman kelepçe', 'ayrılma arayüzü · Ø 0,94 m', 'sag');
    etiket(ad.yay, [0.3, I.adaptor.z1 + 0.07, 0.3], 'Ayırma yayları', '4 adet', 'sol');
    etiket(ad.govde, [1.0, (I.adaptor.z0 + I.adaptor.z1) / 2, 0.6], 'Yük adaptörü', 'Ø 3,0 → 0,94 m · karbon', 'sag');
    etiket(etek, [-A.R_CEKIRDEK, I.s2lox.sil1 + 0.6, 0], 'İleri etek ve RCS', 'aviyonik bölmesi', 'sol');
    v = { ...v, merkez: [0, 64.2, 0], bakis: [0.35, 0.2, 1], mod: 'sutun', mesafeCarpani: 0.74, kamera: { hedef: [0, 63.8, 0], uzaklik: 25 } };
  }

  if (id === 'ust') {
    const ie = K.ileriEtek({ kesit: true }), lox = K.tank('s2-lox-tank', { kopuk: false }), rp = K.tank('s2-rp1-tank', { kopuk: false }), koni = K.itkiKonisi(), m2 = K.at(K.motorS2(), 0, s2Taban, 0);
    const copv = new THREE.Group(); for (const a of [Math.PI * 0.75, Math.PI * 1.25]) copv.add(K.at(K.copv(0.36), 1.35 * Math.cos(a), 48.75, 1.35 * Math.sin(a)));
    /* kablo yolu kesit boşluğunun dışında, görünen yüzde (φ ≈ 1,3 rad) */
    lox.add(K.kabloYolu(I.s2lox.sil0 - 0.3, I.s2lox.sil1 + 0.3, 0.27)); rp.add(K.kabloYolu(I.s2rp1.sil0 - 0.3, I.s2rp1.sil1 + 0.3, 0.27));
    ekle(ie.etek, [0, 1.8, 0], { gecikme: 0.1 }); ekle(ie.rcs, [0, 1.8, 0], { gecikme: 0.1 }); ekle(ie.aviyonik, [-0.4, 2.6, 0.5], { gecikme: 0.02 }); ekle(ie.batarya, [0.4, 2.6, 0.5], { gecikme: 0.02 });
    ekle(lox, [0, 0.7, 0], { gecikme: 0.16 }); ekle(rp, [0, -0.4, 0], { gecikme: 0.2 }); ekle(koni, [0, -1.4, 0], { gecikme: 0.24 }); ekle(copv, [0, -1.4, 0.9], { gecikme: 0.24 }); ekle(m2, [0, -3.0, 0], { gecikme: 0.3 });
    etiket(lox, [0.6, (I.s2lox.sil0 + I.s2lox.sil1) / 2, 0.9], 'LOX tankı', `${tr(s2L.V, 1)} m³ · ${ton(s2L.kg)} · %${tr(s2L.bosluk * 100, 1)} boşluk`, 'sag');
    etiket(rp, [0.6, (I.s2rp1.sil0 + I.s2rp1.sil1) / 2, 0.9], 'RP-1 tankı', `${tr(s2R.V, 1)} m³ · ${ton(s2R.kg)}`, 'sag');
    etiket(ie.aviyonik, [0, 0, 0], 'Aviyonik', 'uçuş bilgisayarı, telemetri', 'sol');
    etiket(ie.batarya, [0, 0, 0], 'Batarya', 'Li-ion', 'sag');
    etiket(ie.rcs, [A.R_CEKIRDEK * 0.71, I.s2lox.sil1 + 0.6, A.R_CEKIRDEK * 0.71], 'RCS paketleri', '4 × soğuk gaz', 'sol');
    etiket(copv, [1.35 * Math.cos(Math.PI * 0.75), 48.75, 1.35 * Math.sin(Math.PI * 0.75)], 'Helyum COPV', `${partById('s2-copv').qty} adet · 350 bar`, 'sol');
    etiket(koni, [1.6, (I.s2koni.z0 + I.s2koni.z1) / 2, 0], 'İtki konisi', 'motor yükünü tank halkasına yayar', 'sag');
    etiket(m2, [ms2.Re * 0.7, -2.6, ms2.Re * 0.7], 'Niyobyum uzatma', 'radyasyonla soğur', 'sag');
    etiket(m2, [0.2, -0.3, 0], 'Vakum motoru', `ε = ${ms2.eps} · çıkış M ${tr(ms2.Me, 2)}`, 'sol');
    v = { ...v, merkez: [0, 53.2, 0], kokDon: [0, 0.3, 0], bakis: [0.55, 0.24, 1], mod: 'sutun', kesit: true, mesafeCarpani: 0.93 };
  }

  if (id === 'lox') {
    const t = K.tank('s1-lox-tank', { kalinlik: { duvar: 0.07, kopuk: 0.2 } }), ic = K.loxIc('s1-lox-tank'), G1 = I.lox, copvlar = new THREE.Group();
    for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4; copvlar.add(K.at(K.copv(0.5), 1.2 * Math.cos(a), partById('helyum-copv').pos[2], 1.2 * Math.sin(a))); }
    const vana = K.vana(G1.z1), ara = K.silindirKabuk(I.araTank.z0, I.araTank.z1, K.M.boya, K.M.boyaIc, { kesit: true, cerceve: 1, kiriş: 14 }), bh = K.beslemeHatti({ alt: I.araTank.z0 - 1.2 });
    ekle(t); ekle(ic); ekle(copvlar, [0, 14.5, 2.9], { gecikme: 0.1 }); ekle(vana, [0, 2.0, 0], { gecikme: 0.05 }); ekle(ara, [0, -2.2, 0], { gecikme: 0.2 }); ekle(bh, [0, -2.2, 0], { gecikme: 0.2 });
    /* kesit boşluğundan çıkarılmış duvar numunesi: katmanlar kameraya doğru ve yana açılır, her kesit yüzü sıcaklık rengi taşır */
    const nz0 = 34, nz1 = 37.2, dn = K.duvarNumunesi({ z0: nz0, z1: nz1 }), nm = (nz0 + nz1) / 2, R = A.R_CEKIRDEK;
    /* DETAY A: birleşikte gerçek boy ve yerinde; ayrılınca × 2,5 büyür, katmanlar yan yana açılır, kesit ve üst yüzleri kameraya döner */
    const dd = [0.35, -1.0, 0], BUY = 2.5;
    ekle(dn.sivi, [3.6, 0.4, 3.4], { don: dd, gecikme: 0.3, olcek: BUY }); ekle(dn.duvar, [6.8, 0.4, 3.0], { don: dd, gecikme: 0.34, olcek: BUY }); ekle(dn.kopuk, [9.8, 0.4, 2.6], { don: dd, gecikme: 0.38, olcek: BUY });
    const yz = G1.sil1 - 0.6, fiE = 0.3, ux = r => Math.sin(fiE) * r, uz = r => Math.cos(fiE) * r;
    etiket(t, [0, (sL.seviye + G1.z1) / 2 + 0.1, 0.6], 'Boşluk gazı', `GOX + helyum · %${tr(sL.bosluk * 100, 1)}`, 'sag');
    etiket(dn.kopuk, [ux(R + dn.K.kopuk), nz1, uz(R + dn.K.kopuk)], 'SOFI köpük', `${tr(A.ISIL.kopuk.t * 1000, 0)} mm · ${tr(isil.Tduvar, 0)} → ${tr(isil.Tdis, 0)} K · ΔT'nin %${tr(isil.payKopuk * 100, 0)}'ü burada`, 'sag');
    etiket(dn.duvar, [ux(R), nm, uz(R)], 'Al-Li duvar', `${tr(A.ISIL.duvar.t * 1000, 0)} mm · ΔT = ${tr((isil.Tduvar - isil.Tic) * 1000, 0)} mK`, 'sag');
    etiket(dn.sivi, [ux(R - dn.K.duvar), nz0 + 0.4, uz(R - dn.K.duvar)], 'Detay A · duvar numunesi', `× ${tr(BUY, 1)} büyütme · q ≈ ${tr(isil.q, 0)} W/m²`, 'sag');
    etiket(t, [0, (G1.sil0 + G1.sil1) / 2, 0.4], 'LOX ≈ 90 K', `${tr(sL.V, 1)} m³ · ${ton(sL.kg)}`, 'sol');
    etiket(copvlar, [1.2 * Math.cos(Math.PI / 4), partById('helyum-copv').pos[2], 1.2 * Math.sin(Math.PI / 4)], 'Helyum COPV', `yeri z = ${tr(partById('helyum-copv').pos[2], 0)} m · 350 → 6 bar`, 'sol');
    etiket(ic, [0, G1.sil0 + 2.4 + 3.2 * 3, G1.R - 0.2], 'Çalkalanma perdeleri', 'her 3,2 m', 'sol');
    etiket(ic, [0, G1.z0 + 0.35, 0.2], 'Girdap önleyici', 'çıkışta dönmeyi keser', 'sol');
    etiket(vana, [0, G1.z1 + 0.3, 0], 'Tahliye / emniyet vanası', 'kaynama gazı tahliyesi', 'sag');
    etiket(ara, [A.R_CEKIRDEK * 0.4, I.araTank.z1 - 0.4, A.R_CEKIRDEK * 0.9], 'Ara tank eteği', 'sıcak yapı · 290 K', 'sag');
    etiket(bh, [0, I.araTank.z0 - 0.4, 0.15], 'LOX besleme hattı', 'Ø 0,30 m · RP-1 tankından geçer', 'sol');
    etiket(t, [-(G1.R + 0.1), yz - 4, 0], 'Dış hava ≈ 300 K', `doğal taşınım · h = ${tr(A.ISIL.h, 0)} W/m²K`, 'sol');
    v = { ...v, merkez: [0, 32, 0], kokDon: [0, 0.3, 0], bakis: [0.55, 0.1, 1], mod: 'sutun', kesit: true, lejant: true, kamera: { hedef: [4.6, 34.2, 1.5], uzaklik: 39 } };
  }

  if (id === 'rp1') {
    const t = K.tank('s1-rp1-tank', { kopuk: false }), bh = K.beslemeHatti(), ara = K.silindirKabuk(I.araTank.z0, I.araTank.z1, K.M.boya, K.M.boyaIc, { kesit: true, cerceve: 1, kiriş: 18 });
    const ayak = new THREE.Group(); for (let i = 0; i < 4; i++) ayak.add(K.inisAyagi(i * Math.PI / 2 + Math.PI / 4));
    const ky = K.kabloYolu(I.rp1.z0 + 0.4, I.araTank.z1);
    ekle(t); ekle(bh, [0, 4.2, 0], { gecikme: 0.12 }); ekle(ara, [0, 2.4, 0], { gecikme: 0.05 }); ekle(ky, [1.2, 0, 0], { gecikme: 0.2 });
    ayak.children.forEach((a, i) => { const q = i * Math.PI / 2 + Math.PI / 4; ekle(a, [1.3 * Math.cos(q), 0, 1.3 * Math.sin(q)], { gecikme: 0.25 }); });
    const mid = (I.rp1.sil0 + I.rp1.sil1) / 2;
    etiket(t, [0, mid - 2, 0.6], 'RP-1 ≈ 288 K', `${tr(sR.V, 1)} m³ · ${ton(sR.kg)} · ρ = ${tr(sR.rho, 0)} kg/m³`, 'sol');
    etiket(t, [Math.sin(0.33) * I.rp1.R, mid + 3, Math.cos(0.33) * I.rp1.R], 'Al-Li duvar', 'köpüksüz: kerosen oda sıcaklığında', 'sag');
    etiket(bh, [0, mid + 1, 0.15], 'LOX besleme hattı', `Ø 0,30 m · 90 K, ${tr(sR.V, 0)} m³ kerosenin içinden`, 'sag');
    etiket(ara, [A.R_CEKIRDEK * 0.4, I.araTank.z1 - 0.3, A.R_CEKIRDEK * 0.9], 'Ara tank', 'kiriş takviyeli silindir', 'sag');
    etiket(t, [0, I.rp1.z0 + 0.6, 0.4], 'Alt kubbe', `elips 1 : ${tr(A.tankGeo('s1-rp1-tank').k, 1)}`, 'sol');
    etiket(ayak.children[0], [0, 6, 0.1], 'İniş ayakları', '4 × katlı · 9 m', 'sag');
    etiket(ky, [0, mid - 4, 0], 'Kablo yolu', 'aviyonik kablo demeti', 'sol');
    v = { ...v, merkez: [0, 11.5, 0], kokDon: [0, 0.3, 0], bakis: [0.55, 0.1, 1], mod: 'sutun', kesit: true, lejant: true, kamera: { hedef: [0, 14.5, 0], uzaklik: 24 } };
  }

  if (id === 'motorlar') {
    const it = K.itkiYapisi(), motorlar = H9.konum.map(([x, z]) => K.at(K.motorS1(), x, I.itki.z0, z));
    ekle(it.yapi); ekle(it.kalkan, [0, -0.9, 0], { gecikme: 0.05 });
    motorlar.forEach((m, i) => { const [x, z] = H9.konum[i], L = Math.hypot(x, z) || 1; ekle(m, i ? [x / L * 0.9, -2.6, z / L * 0.9] : [0, -3.6, 0], { gecikme: i ? 0.12 + 0.02 * i : 0.3 }); });
    etiket(it.yapi, [0, I.itki.z0 + 0.6, 0], 'Sekizgen itki yapısı', `${H9.n} motor yatağı · 2195 Al-Li`, 'ust');
    etiket(it.kalkan, [A.R_CEKIRDEK * 0.8, I.itki.z0 + 0.3, 0.8], 'Isı kalkanı', 'egzozun geri akışına karşı', 'ust');
    etiket(motorlar[0], [0, -1.0, ms1.Re], 'Merkez motor', 'iniş yanmasında tek başına', 'alt');
    etiket(motorlar[1], [ms1.Re, -1.1, 0], 'Dış halka', `8 motor · r = ${tr(H9.r, 2)} m · aralık ${tr(H9.kiris, 2)} m`, 'alt');
    etiket(motorlar[3], [0, -0.1, 0.2], 'Kardan eyleyicileri', 'itki yönlendirme', 'ust');
    etiket(motorlar[7], [0.32, 0.05, 0.05], 'Turbopompa', 'LOX + RP-1 pompası', 'ust');
    etiket(motorlar[5], [0, -0.9, -ms1.Re], 'Rejeneratif çan', `ε = ${ms1.eps} · Ø ${tr(A.MOTOR.s1.cikisCap, 2)} m`, 'alt');
    v = { ...v, merkez: [0, -0.8, 0], bakis: [0.6, -0.42, 1], mesafeCarpani: 0.86 };
  }

  if (id === 'motor') {
    const al = K.motorS1({ parcali: true }), yb = ms1.P[0][1];
    ekle(al.can, [0, -0.9, 0], { gecikme: 0.2 }); ekle(al.oda, [0, -0.3, 0], { gecikme: 0.15 }); ekle(al.enj, [0, 0.45, 0], { gecikme: 0.1 });
    ekle(al.tp, [0.85, 0.2, 0.2], { gecikme: 0.05 }); ekle(al.gu, [0.55, -0.1, -0.45], { gecikme: 0.08 }); ekle(al.egz, [1.1, -0.35, 0.25], { gecikme: 0.12 });
    ekle(al.kardan, [-0.7, 0.25, 0], { gecikme: 0.04 }); ekle(al.besleme, [0, 0.75, 0.4], { gecikme: 0 });
    const bog = ms1.P.reduce((m, p) => (p[0] < m[0] ? p : m));
    etiket(al.enj, [0, yb + 0.16, 0], 'Enjektör', 'LOX + RP-1 karışım plakası', 'ust');
    etiket(al.oda, [ms1.P[4][0], ms1.P[4][1], 0], 'Yanma odası', `R = ${tr(ms1.P[0][0], 2)} m · bakır alaşım`, 'sol');
    etiket(al.oda, [bog[0], bog[1], 0], 'Boğaz', `R* = ${tr(ms1.Rt, 3)} m · M = 1`, 'sol');
    etiket(al.can, [ms1.Re * 0.9, ms1.P.at(-1)[1] + 0.2, 0], 'Rejeneratif çan', `ε = ${ms1.eps} · çıkış M ${tr(ms1.Me, 2)}`, 'sag');
    etiket(al.tp, [0, 0.1, 0], 'Turbopompa', 'tek mil, iki pompa', 'sag');
    etiket(al.gu, [0, 0, 0], 'Gaz üreteci', 'türbini döndürür', 'sag');
    etiket(al.egz, [0.42, yb - 0.5, 0.1], 'GG egzozu', 'açık çevrim', 'sag');
    etiket(al.kardan, [0, yb + 0.02, 0], 'Kardan eyleyicileri', '2 eksen', 'sol');
    etiket(al.besleme, [0.22, yb + 0.32, 0.02], 'Besleme hatları', 'pompadan enjektöre', 'sol');
    v = { ...v, merkez: [0.2, yb - 0.4, 0], bakis: [0.5, 0.2, 1], mod: 'sutun', mesafeCarpani: 0.84 };
  }
  return v;
}
/** S2 motorunun yatak düzlemi: çan ağzı 1. kademe LOX üst kubbesinden temiz olacak biçimde (katalogdaki z, kubbeye girer) */
export function s2MotorTaban() {
  const m = A.motorProfil('s2'), G = A.tankGeo('s1-lox-tank'), boy = -m.P.at(-1)[1];
  const kubbeZ = r => G.sil1 + G.h * Math.sqrt(Math.max(0, 1 - (r / G.R) ** 2));
  return kubbeZ(m.Re) + 0.15 + boy;   // çıkış düzlemi = kubbe yüksekliği (r = Re) + 0,15 m
}
