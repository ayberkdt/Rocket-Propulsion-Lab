/* bolum-gimbal.mjs — 7. bölüm: itki vektör denetimi (TVC), beş odak tek bölümde.
 *   Odaklar (URL: &odak=gimbal|eyleyici|yapi|yontem|dinamik; bölüm içi seçim aynı anahtarlar):
 *     gimbal    gimbal ve kuvvetler  — motor δp, δy ile gerçekten döner; itki oku, yan bileşen, kontrol momenti
 *     eyleyici  eyleyici kinematiği  — ters kinematikle boy / strok / moment kolu (rA, hB kaydırıcıları)
 *     yapi      itki yapısı ve yük yolu — itki konisi kafesi, montaj halkası; çubuk yükü renkle
 *     yontem    TVC yöntemleri       — gimbal, esnek yatak, jet kanatçığı, ikincil enjeksiyon (&yontem=)
 *     dinamik   araç dinamiği        — α = F·sinδ·l/I, PD kontrolle adım yanıtı, araç ağırlık merkezi çevresinde döner
 * Fizik: tvc-fizik.mjs (roket_motor_tvc/tvc-model.mjs kopyası; temel mekanik, kaynakları başlığında).
 * Kaynak: gimbal aralığı için tek kaynaklı değer RS-25 ±10,5° (Wikipedia "RS-25", 14.11.2026). Geri kalan boyut ve sayılar
 * VARSAYIM ya da GÖSTERİM: F = 1000 kN, l = 12 m, I = 2·10⁶ kg·m², rA = 0,9 m, hA = 0,3 m, rB = 0,3 m, hB = 0,6 m,
 * hat rijitliği k = 2·10⁴ N·m/rad, motor ataleti 500 kg·m², N = 8, φ = 45° (hiçbiri belirli bir aracın değeri değildir).
 * Çizim ölçeği: 0,4 sahne birimi / m (araç dinamiğinde l için 0,06 / m, gösterim). */
import * as T from './tvc-fizik.mjs';
import { kurGimbal, kurEyleyici, kurKorukluHat } from '../roket_3b_ortak/parca/yapi.mjs';
import { kurItkiOdasi } from '../roket_3b_ortak/parca/yanma.mjs';
import { kurEnjektorKafasi } from '../roket_3b_ortak/parca/enjektor.mjs';
import { kurucu, pahliKutuGeo, AKIS_RENK, boru, donelGeo, cylGeoY, oHalkaGeo } from '../roket_3b_ortak/parca/temel.mjs';
import { raoKontur } from '../roket_motor_ortak/fizik.mjs';
import { GIMBAL } from './model.mjs';
import { isiklar, etiket, ondalik } from './ortak.mjs';
import { sigdirSerbest, kutuKoseleri } from './sigdir-serbest.mjs';

const D2R = Math.PI / 180, K0 = 0.4, HA = 0.3, RB = 0.3, KS = 0.06;
const q = typeof location !== 'undefined' ? new URLSearchParams(location.search) : new URLSearchParams('');
const ODAKLAR = [
  { k: 'gimbal', ad: 'Gimbal ve kuvvetler' }, { k: 'eyleyici', ad: 'Eyleyici kinematiği' }, { k: 'yapi', ad: 'İtki yapısı ve yük yolu' },
  { k: 'yontem', ad: 'TVC yöntemleri' }, { k: 'dinamik', ad: 'Araç dinamiği' },
];
const YONTEMLER = [{ k: 'gimbal', ad: 'Gimbal (kardan)' }, { k: 'esnek', ad: 'Esnek yatak' }, { k: 'kanat', ad: 'Jet kanatçığı' }, { k: 'litvc', ad: 'İkincil enjeksiyon' }];
const sayiUrl = (ad, a, b, v) => { const u = parseFloat(q.get(ad)); return Number.isFinite(u) ? Math.min(b, Math.max(a, u)) : v; };
const yIdx = (() => { const s = q.get('yontem'), i = YONTEMLER.findIndex(y => y.k === s); return i >= 0 ? i : Math.round(sayiUrl('yontemNo', 0, 3, 0)); })();
const P = {
  dp: sayiUrl('dp', -12, 12, 5), dy: sayiUrl('dy', -12, 12, -3), F: sayiUrl('F', 100, 3000, 1000), l: sayiUrl('l', 3, 30, 12), logI: sayiUrl('logI', 5, 8, 6.3),
  rA: sayiUrl('rA', 0.5, 1.2, 0.9), hB: sayiUrl('hB', 0.35, 0.9, 0.6), N: Math.round(sayiUrl('N', 3, 12, 8)), phi: sayiUrl('phi', 25, 65, 45),
  Kp: sayiUrl('Kp', 0.1, 5, 1.2), Kd: sayiUrl('Kd', 0, 3, 0.5), Ma: sayiUrl('Ma', 0, 20, 3), ref: sayiUrl('ref', 1, 10, 5), yontem: yIdx, dY: sayiUrl('dY', 0, 12, 6),
};
const IL = Math.max(0, ODAKLAR.findIndex(o => o.k === q.get('odak')));
const SABIT = { kHat: 2e4, Im: 500, ivme: 1.0, e: 0.005, hiz: 10 * D2R };
const m2 = v => `${ondalik(v, 2)} m`, kN = v => `${ondalik(v / 1e3, 0)} kN`;
const SL = {
  gimbal: [['dp', 'Yunuslama açısı δp', -12, 12, 0.1, v => `${ondalik(v, 1)}°`], ['dy', 'Sapma açısı δy', -12, 12, 0.1, v => `${ondalik(v, 1)}°`]],
  eyleyici: [['rA', 'Yapı bağlantı yarıçapı rA', 0.5, 1.2, 0.01, m2], ['hB', 'Motor bağlantı kolu hB', 0.35, 0.9, 0.01, m2]],
  yapi: [['F', 'İtki F', 100, 3000, 10, v => `${ondalik(v, 0)} kN`], ['dp', 'Yunuslama açısı δp', -12, 12, 0.1, v => `${ondalik(v, 1)}°`]],
  yontem: [['yontem', 'Yöntem', 0, 3, 1, v => YONTEMLER[Math.round(v)].ad], ['dY', 'Sapma genliği δ', 0, 12, 0.1, v => `${ondalik(v, 1)}°`]],
  dinamik: [['l', 'Gimbal – ağırlık merkezi kolu l', 3, 30, 0.5, v => `${ondalik(v, 1)} m`], ['logI', 'Araç atalet momenti I', 5, 8, 0.01, v => `10^${ondalik(v, 2)} kg·m²`]],
};
const OZET = {
  gimbal: 'Motor, kardan yatağında iki eksen çevresinde döner: yunuslama Z, sapma ise taşınan X ekseni çevresinde (R = Rz(δp)·Rx(δy)). İtki hep nozul ekseni boyunca etkir; eksenden sapınca yan bileşen F·sinδ ağırlık merkezinde F·l·sinδ momenti üretir, eksenel bileşen yalnız F·(1−cosδ) kadar azalır. Okun yan bileşeni daha okunur olsun diye 3 kat büyük çizilir.',
  eyleyici: 'Her eyleyici yapıdaki bir noktayı (yarıçap rA, gimbalin hA üstü) motordaki bir noktaya (rB, hB altı) bağlar. Motor döndükçe iki uç arasındaki uzaklık değişir: boy, strok ve dönme eksenlerine göre moment kolu 3B ters kinematikle bulunur. Küçük açı yaklaşımı Δs ≈ r0·δ büyük açıda sapar. Çizimde yunuslama eyleyicisi hidrolik, sapma eyleyicisi elektromekanik (EMA) gösterilir; iki tür birlikte kıyaslansın diye, gerçek bir araçta ikisi de aynı türdendir.',
  yapi: 'Motor itkisi gimbal bloğundan itki konisi kafesine, oradan tank tabanı halkasına geçer. Kafes çubukları eksenle φ açı yapar ve eşit rijitliktedir; yük eksenden sapınca çubuklara eşit dağılmaz. Mavi çubuk basınç, kırmızı çubuk (yatay bileşen büyükse) çekme yüküne yakındır; renk ölçeği en büyük çubuk yüküne göre normlanır. Eyleyici kökleri ayrı bir montaj halkasına, o da kafesin çubuklarına eklidir.',
  yontem: 'Aynı itki vektörü dört yolla saptırılır. Gimbal: bütün motor döner, kayıp yalnız kosinüs terimi. Esnek yatak: yalnız lüle, boğaz çevresindeki katmanlı elastomer–çelik yatakta döner (çizimde motor gövdesi bütün olarak döner, basitleştirme). Jet kanatçığı: motor sabit, egzozdaki grafit kanatçıklar akışı saptırır (kanat sürüklemesi, aşınma). İkincil enjeksiyon: lüle duvarından yan püskürtme eğik şok yaratır. Yön oklarının açısı gösterim: dört yöntemin etkinliği aynı değildir.',
  dinamik: 'Araç ağırlık merkezi çevresinde döner: I·θ̈ = F·l·sinδ. Gimbal PD yönelim kontrolüyle sürülür: δ = −Kp(θ−θref) − Kd·θ̇. Çizimde araç gövdesi şematiktir; ağırlık merkezi (siyah–beyaz küre) gimbalden l kadar yukarıdadır (l ölçeği 0,06/m, gösterim). Araç, adım komutuna doğru kapalı çevrim yanıtıyla döner.',
};

export default {
  id: 'gimbal', ad: 'Gimbal',
  ustYazi: 'Bölüm 7 · İtki vektör denetimi',
  baslik: 'Gimbal ve itki vektör denetimi',
  altBaslik: 'Motor iki eksende döner; eyleyiciler, itki yapısı ve araç dinamiği aynı sahnede.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), Yv = new THREE.Vector3(0, 1, 0);
    isiklar(THREE, grup, { merkez: [0, -0.2, 0], r: 0.6, guc: 0.25 });
    const donus = new THREE.Group(), govde = new THREE.Group(); donus.add(govde); grup.add(donus);
    const Kp = kurucu(THREE, M, { olcek: 0.4 }); govde.add(Kp.kok);
    const mat = (renk, ek = {}) => new THREE.MeshStandardMaterial({ color: renk, metalness: 0.55, roughness: 0.42, ...ek });
    const sade = (geo, malz, ad) => { const m = new THREE.Mesh(geo, malz); m.name = ad; m.castShadow = true; return m; };

    /* ── gimbal: kütüphane halkaları X/Z eksenli; Y çevresinde π/2 döndürülür → dış halka dünya Z (yunuslama), iç çatal dünya X (sapma) ── */
    const gim = kurGimbal(THREE, M, { cap: 0.16 }); gim.rotation.y = Math.PI / 2; govde.add(gim);
    const motorK = new THREE.Group(); gim.userData.parcalar.alt.add(motorK); motorK.rotation.y = -Math.PI / 2;   // dünya hizalı motor çerçevesi (orijin = gimbal merkezi)
    const ic = new THREE.Group(); motorK.add(ic);
    const rt = 0.06, oda = kurItkiOdasi(THREE, M, { rt, eps: 12, detay: 'orta' }), rC = oda.userData.parcalar.rC;
    const enj = kurEnjektorKafasi(THREE, M, { cap: 2 * rC, detay: 'orta', halka: 3, kesitTur: 'yarim' });
    const ust = enj.userData.parcalar.ust, YM = -0.55 * 0.16;
    const govMotor = new THREE.Group(); govMotor.position.y = YM; govMotor.rotation.y = -Math.PI / 2; ic.add(govMotor);   // LOX girişi −Z tarafına bakar
    enj.position.y = -ust; oda.position.y = -ust; govMotor.add(enj, oda);
    const yBogaz = YM - ust + oda.userData.parcalar.yBogaz, yCikis = YM - ust - oda.userData.parcalar.L;
    const rao = raoKontur({ rt, eps: 12, boy: 0.8, n: 60 }).pts;
    const rLule = (y) => { const x = yBogaz - y; if (x <= 0) return rt; for (let i = 1; i < rao.length; i++) if (rao[i][0] >= x) { const a = rao[i - 1], b = rao[i]; return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0] || 1); } return rao[rao.length - 1][1]; };

    /* motor bağlantı halkası (kaynaklı flanş) ve iki uç mafsal kulağı */
    const halkaMotor = Kp.mesh(donelGeo(THREE, [[rC - 0.004, -0.014], [0.122, -0.014, 0.004], [0.122, 0.014, 0.004], [rC - 0.004, 0.014]], { seg: 64 }), 'titanyum', { isim: 'motor bağlantı halkası' });
    ic.add(halkaMotor);
    const kulakM = [0, 1].map(() => { const g = new THREE.Group(); for (const s of [-1, 1]) { const k = Kp.mesh(pahliKutuGeo(0.03, 0.036, 0.008, 0.003), 'titanyum'); k.position.z = s * 0.011; g.add(k); } ic.add(g); return g; });
    kulakM[1].rotation.y = -Math.PI / 2;

    /* ── itki yapısı: gimbal bloğu, konik kafes (N çubuk), tank tabanı halkası, eyleyici montaj halkası ve ışınsal kirişler ── */
    const yApex = 0.087 + 0.02, Rt = 0.5, Hc = Rt / Math.tan(P.phi * D2R), yHalka = yApex + Hc, N = P.N;
    Kp.kok.add(Kp.mesh(donelGeo(THREE, [[0.0, 0.087], [0.082, 0.087, 0.004], [0.082, 0.126, 0.006], [0, 0.126]], { seg: 48 }), 'titanyum', { isim: 'gimbal bloğu' }));
    const tepe = new THREE.Vector3(0, yApex, 0), cubuklar = [], basliklar = [];
    const cubukGeo = new THREE.CylinderGeometry(1, 1, 1, 14, 1).translate(0, 0.5, 0);
    for (let i = 0; i < N; i++) {
      const th = (i + 0.5) / N * 2 * Math.PI, ucNok = new THREE.Vector3(Rt * Math.cos(th), yHalka, Rt * Math.sin(th)), d = ucNok.clone().sub(tepe), L = d.length();
      const m = sade(cubukGeo, mat(0x9aa4b0, { metalness: 0.7, roughness: 0.32 }), `kafes çubuğu ${i + 1}`); m.position.copy(tepe); m.quaternion.setFromUnitVectors(Yv, d.clone().normalize()); m.scale.set(0.011, L, 0.011);
      govde.add(m); cubuklar.push(m);
      for (const [p, r] of [[tepe, 0.016], [ucNok, 0.016]]) { const c = sade(new THREE.SphereGeometry(r, 14, 10), Kp.m('paslanmaz'), 'çubuk başlığı'); c.position.copy(p); govde.add(c); basliklar.push(c); }
    }
    const halkaUst = Kp.mesh(oHalkaGeo(THREE, Rt, 0.02), 'aluminyum', { isim: 'tank tabanı halkası' }); halkaUst.position.y = yHalka; Kp.kok.add(halkaUst);
    const ringMat = Kp.m('aluminyum'); let rAson = -1;
    const montajHalka = sade(new THREE.BufferGeometry(), ringMat, 'eyleyici montaj halkası'); govde.add(montajHalka);
    const kirisGeo = new THREE.BoxGeometry(1, 1, 1).translate(0.5, 0, 0), kirisler = [];
    for (let i = 0; i < N; i++) { const m = sade(kirisGeo, Kp.m('aluminyum'), 'ışınsal kiriş'); govde.add(m); kirisler.push(m); }
    const kokKulak = [0, 1].map(() => { const g = new THREE.Group(); for (const s of [-1, 1]) { const k = Kp.mesh(pahliKutuGeo(0.04, 0.05, 0.008, 0.003), 'titanyum'); k.position.z = s * 0.011; g.add(k); } govde.add(g); return g; });
    kokKulak[1].rotation.y = -Math.PI / 2;
    const montajKurulus = () => {
      const R = P.rA * K0, yh = HA * K0;
      montajHalka.geometry.dispose(); montajHalka.geometry = new THREE.TorusGeometry(R, 0.012, 12, 96).rotateX(Math.PI / 2); montajHalka.position.y = yh;
      kirisler.forEach((m, i) => {
        const th = (i + 0.5) / N * 2 * Math.PI, rK = Math.max(0.02, (yh - yApex) * Math.tan(P.phi * D2R));
        m.position.set(Math.cos(th) * Math.max(0.0, Math.min(rK, R - 0.03)), yh, Math.sin(th) * Math.max(0.0, Math.min(rK, R - 0.03)));
        m.rotation.set(0, -th, 0); m.scale.set(Math.max(0.02, R - m.position.length()), 0.014, 0.012);
      });
      kokKulak[0].position.set(R, yh, 0); kokKulak[1].position.set(0, yh, R);
    };

    /* ── eyleyiciler: tür ve eksene göre tembel; boy L0 = en kısa boy (gövde), mil geri kalanı uzatır ── */
    const L0 = 0.3, aky = {};
    const eyl = (e, tur) => { const k = `${e}-${tur}`; if (!aky[k]) { aky[k] = kurEyleyici(THREE, M, { boy: L0, cap: 0.06, tur }); aky[k].visible = false; govde.add(aky[k]); aky[k].userData.kesit(false); } return aky[k]; };

    /* ── körüklü LOX hattı: pimi gimbal yunuslama (Z) ekseni üzerinde, z = −0,2; alt uç motorla yunus kadar döner ── */
    const Dk = 0.07, koruk = kurKorukluHat(THREE, M, { cap: Dk, renk: AKIS_RENK.lox }), korukPim = new THREE.Group(), korukIc = new THREE.Group();
    const Lk = koruk.userData.baglanti.cikis[1] - 1.2 * Dk;
    korukIc.rotation.y = Math.PI / 2; koruk.position.y = -Lk / 2; korukIc.add(koruk); korukPim.add(korukIc); korukPim.position.set(0, 0, -0.2); govde.add(korukPim);
    const ustUc = Lk / 2 + 1.2 * Dk;
    Kp.kok.add(boru(Kp, [[0, ustUc - 0.01, -0.2], [0, yHalka + 0.1, -0.2]], Dk / 2, 'paslanmaz'));
    for (const [y0, isim] of [[0.45 * (yHalka), 'hat geçiş flanşı'], [yHalka + 0.09, 'tank hattı flanşı']]) Kp.kok.add(Kp.mesh(donelGeo(THREE, [[Dk * 0.4, y0], [Dk * 0.85, y0, 0.004], [Dk * 0.85, y0 + 0.022, 0.004], [Dk * 0.4, y0 + 0.022]], { seg: 28 }).translate(0, 0, 0), 'paslanmaz', { isim }).translateZ(-0.2));
    const rcE = enj.userData.olcek / 2, aG = 0.3, yKe = enj.userData.parcalar.yK;
    const girE = new THREE.Vector3(-1.12 * rcE * Math.cos(aG), yKe + 0.06 * rcE + 0.42 * rcE * Math.sin(aG), 0), nG = new THREE.Vector3(-0.42 * Math.cos(aG), 1.12 * Math.sin(aG), 0).normalize();
    const boyun = Kp.mesh(cylGeoY(Dk * 0.42, Dk * 0.5, 0.05, 20).translate(0, 0.02, 0), 'paslanmaz', { isim: 'LOX giriş boynu' });
    boyun.position.copy(girE); boyun.quaternion.setFromUnitVectors(Yv, nG); enj.add(boyun);
    const hatMz = Kp.m('paslanmaz').clone(); hatMz.side = THREE.DoubleSide;
    const altHat = new THREE.Mesh(new THREE.BufferGeometry(), hatMz); altHat.castShadow = true; altHat.name = 'körük → LOX kubbesi hattı'; govde.add(altHat);
    const v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), v3 = new THREE.Vector3(), v4 = new THREE.Vector3();
    const altHatKur = () => {
      govde.updateMatrixWorld(true); const ka = koruk.userData.parcalar.alt;
      ka.localToWorld(v1.set(0, -1.2 * Dk + 0.005, 0)); ka.localToWorld(v2.set(0, -1.2 * Dk - 0.05, 0));
      enj.localToWorld(v4.copy(girE).addScaledVector(nG, 0.045)); enj.localToWorld(v3.copy(girE).addScaledVector(nG, 0.08));
      for (const v of [v1, v2, v3, v4]) govde.worldToLocal(v);
      const egri = new THREE.CatmullRomCurve3([v1.clone(), v2.clone(), v3.clone(), v4.clone()], false, 'catmullrom', 0.4);
      altHat.geometry.dispose(); altHat.geometry = new THREE.TubeGeometry(egri, 40, Dk / 2, 16, false);
    };

    /* ── oklar ── */
    const okYap = (renk) => {
      const g = new THREE.Group(), ml = mat(renk, { emissive: renk, emissiveIntensity: 0.55, metalness: 0.1, roughness: 0.5 });
      const sap = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 14).translate(0, 0.5, 0), ml), uc = new THREE.Mesh(new THREE.ConeGeometry(1, 1, 18).translate(0, 0.5, 0), ml);
      g.add(sap, uc); g.userData = { sap, uc }; govde.add(g); return g;
    };
    const okAyarla = (g, bas, vek, kalin = 0.011) => {
      const L = vek.length(); g.visible = L > 0.012; if (!g.visible) return;
      g.position.copy(bas); g.quaternion.setFromUnitVectors(Yv, vek.clone().normalize());
      const bo = Math.min(L * 0.42, kalin * 4.5); g.userData.sap.scale.set(kalin, Math.max(1e-4, L - bo), kalin);
      g.userData.uc.position.y = L - bo; g.userData.uc.scale.set(kalin * 2.3, bo, kalin * 2.3);
    };
    const okF = okYap(0xff8a3d), okYan = okYap(0xff4d4d), okEks = okYap(0x9fb3c8), okMom = okYap(0xc8a0ff);
    const yan3 = 3;

    /* ── araç gövdesi ve ağırlık merkezi (yalnız araç dinamiği) ── */
    const tankMz = mat(0xaeb8c4, { transparent: true, opacity: 0.28, metalness: 0.2, roughness: 0.5, side: THREE.DoubleSide, depthWrite: false });
    const tank = sade(new THREE.CylinderGeometry(Rt, Rt, 1, 56, 1, true).translate(0, 0.5, 0), tankMz, 'araç gövdesi (şematik)'); tank.castShadow = false; govde.add(tank);
    const cg = new THREE.Group(); govde.add(cg);
    for (const [bas, renk] of [[0, 0x15171b], [1, 0xf2f2f2]]) cg.add(new THREE.Mesh(new THREE.SphereGeometry(0.05, 24, 12, bas * Math.PI / 2, Math.PI / 2), mat(renk, { metalness: 0.1, roughness: 0.5, side: THREE.DoubleSide })));
    for (const [bas, renk] of [[Math.PI, 0xf2f2f2], [3 * Math.PI / 2, 0x15171b]]) cg.add(new THREE.Mesh(new THREE.SphereGeometry(0.05, 24, 12, bas, Math.PI / 2), mat(renk, { metalness: 0.1, roughness: 0.5, side: THREE.DoubleSide })));
    const kolCizgi = sade(new THREE.CylinderGeometry(0.004, 0.004, 1, 8).translate(0, 0.5, 0), mat(0xffffff, { emissive: 0xffffff, emissiveIntensity: 0.4 }), 'kol l'); govde.add(kolCizgi);

    /* ── yöntem donanımı: jet kanatçıkları ve ikincil enjeksiyon portları ── */
    const kanatlar = [], enjPortlari = [], spreyMz = mat(0xffb35a, { transparent: true, opacity: 0.55, emissive: 0xff8a2d, emissiveIntensity: 0.5, depthWrite: false, metalness: 0, roughness: 0.6 });
    const yK = yCikis - 0.07;
    for (let i = 0; i < 4; i++) {
      const th = i * Math.PI / 2, g = new THREE.Group(); g.position.set(0.13 * Math.cos(th), yK, 0.13 * Math.sin(th)); g.rotation.y = -th;
      const kt = Kp.mesh(pahliKutuGeo(0.17, 0.17, 0.02, 0.004), 'titanyum', { isim: 'jet kanatçığı' }); g.add(kt);
      const mil = Kp.mesh(cylGeoY(0.006, 0.006, 0.07, 10).rotateX(Math.PI / 2), 'paslanmaz'); mil.position.set(0.0, 0.0, 0); g.add(mil);
      const kol = Kp.mesh(pahliKutuGeo(0.07, 0.01, 0.01, 0.002), 'paslanmaz'); kol.position.set(0.08, 0, 0); g.add(kol);
      ic.add(g); g.visible = false; kanatlar.push({ g, kt, th });
    }
    const yEn = YM - ust - 0.5 * oda.userData.parcalar.L * 1.0 + 0.0, yPort = Math.min(yBogaz - 0.2, yEn);
    for (let i = 0; i < 4; i++) {
      const th = i * Math.PI / 2, rw = rLule(yPort) + 0.02, g = new THREE.Group(); g.position.set(rw * Math.cos(th), yPort, rw * Math.sin(th)); g.rotation.y = -th; g.rotation.z = 0;
      const vk = Kp.mesh(cylGeoY(0.022, 0.022, 0.06, 20).rotateZ(Math.PI / 2), 'paslanmaz', { isim: 'enjeksiyon valfi' }); vk.position.x = 0.03; g.add(vk);
      const fl = Kp.mesh(cylGeoY(0.03, 0.03, 0.01, 24).rotateZ(Math.PI / 2), 'siyahAnot'); fl.position.x = 0.005; g.add(fl);
      const pa = sade(new THREE.SphereGeometry(0.026, 18, 12), spreyMz, 'etkin valf parıltısı'); pa.position.x = 0.07; pa.visible = false; pa.castShadow = false; g.add(pa);
      const sp = sade(new THREE.ConeGeometry(0.03, 0.17, 18, 1, true).rotateZ(Math.PI / 2).translate(-0.085, 0, 0), spreyMz, 'püskürtülen akışkan'); sp.castShadow = false; sp.visible = false; g.add(sp);
      ic.add(g); g.visible = false; enjPortlari.push({ g, sp, pa, th });
    }
    const esnekHalka = new THREE.Group(), esY = yBogaz - 0.0;
    for (let i = 0; i < 7; i++) { const lm = Kp.mesh(donelGeo(THREE, [[0.098, -0.0045], [0.127, -0.0045, 0.002], [0.127, 0.0045, 0.002], [0.098, 0.0045]], { seg: 64 }), i % 2 ? 'paslanmaz' : 'kaucuk', { isim: i % 2 ? 'çelik takviye levhası' : 'elastomer katman' }); lm.position.y = (i - 3) * 0.0095; esnekHalka.add(lm); }
    esnekHalka.position.y = esY; ic.add(esnekHalka); esnekHalka.visible = false;

    /* ── durum ── */
    let secim = IL, kesit = false, son = {}, yontemDon = 0;
    const tum = () => [gim, oda, enj, koruk, ...Object.values(aky)];
    const A = (tur) => (tur === 0 ? ['hidrolik', 'ema'] : ['ema', 'ema']);
    const tur2 = () => { const o = q.get('eyleyici'); if (o === 'ema' || o === 'hidrolik') return [o, o]; return secim === 1 ? ['hidrolik', 'ema'] : ['ema', 'ema']; };
    void A;
    const lCGsahne = () => P.l * KS;
    const yer = (parca, a, b) => parca.userData.yerlestir(a, b);
    const geoM = () => ({ rA: P.rA, hA: HA, rB: RB, hB: P.hB });
    const ayarMotor = (dp, dy, esnekYon = 0) => {
      gim.userData.ayarla({ yunus: -dp, sapma: dy }); ic.position.set(0, 0, 0); ic.rotation.set(0, 0, 0);
      if (esnekYon) { ic.rotation.z = esnekYon; const px = 0, py = yBogaz; ic.position.set(px - (Math.cos(esnekYon) * px - Math.sin(esnekYon) * py), py - (Math.sin(esnekYon) * px + Math.cos(esnekYon) * py), 0); }
    };
    const kolAyarla = (dp) => { korukPim.rotation.z = dp / 2; koruk.userData.ayarla({ aci: dp, t: 0, akis: 1 }); };

    const sayfa = (t, ui) => {
      const key = ODAKLAR[secim].k, sl = SL[key];
      if (ui?.k1 != null) P[sl[0][0]] = key === 'yontem' ? Math.round(ui.k1) : ui.k1;
      if (ui?.k2 != null) P[sl[1][0]] = ui.k2;
      let dp = P.dp * D2R, dy = P.dy * D2R, esnek = 0, vurgu = 0;
      const sayilar = []; yontemDon = 0;
      if (key === 'eyleyici') { const a = GIMBAL.dongu, f = 2 * Math.PI * t / a; dp = 8 * D2R * Math.sin(f); dy = 8 * D2R * 0.6 * Math.sin(2 * f); }
      let dinH = null;
      if (key === 'yontem') { dp = P.dY * D2R * Math.sin(2 * Math.PI * t / GIMBAL.dongu); dy = 0; }
      if (key === 'dinamik') {
        const p = { F: P.F * 1e3, l: P.l, I: 10 ** P.logI, Malfa: P.Ma * 1e6, Kp: P.Kp, Kd: P.Kd, ref: P.ref * D2R }, kd = T.kapaliDongu(p), kararli = kd.k > 0 && kd.c > 0;
        const tSon = kararli ? Math.min(40, Math.max(3, 8 / Math.max(0.05, Math.min(kd.zeta, 1) * kd.wn))) : 8, ts = ((t % (tSon + 1.5)) + (tSon + 1.5)) % (tSon + 1.5), tt = Math.min(ts, tSon);
        let th, om, delta;
        if (kararli) { [th, om] = T.adimKapali(tt, { c: kd.c, k: kd.k, g: kd.muC * p.Kp, ref: p.ref }); delta = -p.Kp * (th - p.ref) - p.Kd * om; }
        else { const f = T.aracTurev({ ...p, dMax: 12 * D2R }); [th, om] = T.rk4(f, [0, 0], 0, tt, 120); delta = Math.max(-12 * D2R, Math.min(12 * D2R, -p.Kp * (th - p.ref) - p.Kd * om)); }
        delta = Math.max(-12 * D2R, Math.min(12 * D2R, delta)); dinH = { p, kd, kararli, th, om, delta, tSon };
        dp = -delta; dy = 0;
      }
      if (key === 'yontem') { const y = Math.round(P.yontem); if (y === 1) { esnek = dp; dp = 0; } else if (y >= 2) { yontemDon = dp; dp = 0; } }
      ayarMotor(dp, dy, esnek); kolAyarla(dp); govde.updateMatrixWorld(true);
      /* eyleyiciler */
      const y0 = Math.round(P.yontem), gos = (key === 'gimbal' || key === 'eyleyici' || key === 'yapi' || (key === 'yontem' && Math.round(P.yontem) === 0));
      const tr = tur2(), ey = [eyl('x', tr[0]), eyl('z', tr[1])];
      for (const a of Object.values(aky)) a.visible = false;
      const gm = geoM(), ek = T.eyleyiciler(gm, dp, dy), tau = T.momentTalebi({ F: P.F * 1e3, e: SABIT.e, k: SABIT.kHat, Im: SABIT.Im, ivme: [SABIT.ivme, SABIT.ivme] }, dp, dy);
      const yuk = T.eyleyiciYuku(gm, dp, dy, tau, [SABIT.hiz, SABIT.hiz]), kucuk = T.kucukAci(gm, dp, dy);
      if (gos) {
        ey.forEach((a, i) => { a.visible = true; const A0 = new THREE.Vector3(...ek[i].A).multiplyScalar(K0), B0 = new THREE.Vector3(...ek[i].b).multiplyScalar(K0); yer(a, A0, B0); });
      }
      /* motor tarafı kulaklar, montaj halkası, motor halkası */
      const kk = ek.map(e => e);
      kulakM[0].position.set(RB * K0, -P.hB * K0, 0); kulakM[1].position.set(0, -P.hB * K0, RB * K0); halkaMotor.position.y = -P.hB * K0;
      kulakM.forEach(g => { g.visible = gos; }); kokKulak.forEach(g => { g.visible = gos || key === 'yapi'; }); void kk;
      if (rAson !== P.rA) { rAson = P.rA; montajKurulus(); }
      montajHalka.visible = gos || key === 'yapi'; kirisler.forEach(m => { m.visible = montajHalka.visible; });
      for (const o of [...cubuklar, ...basliklar, halkaUst]) o.visible = key !== 'yontem';
      if (key === 'yontem') { montajHalka.visible = false; kirisler.forEach(m => { m.visible = false; }); kokKulak.forEach(g => { g.visible = false; }); }
      /* itki yapısı: çubuk yükleri */
      const dEf = esnek || yontemDon * (key === 'yontem' && y0 >= 2 ? 1 : 0) || dp, it = T.itki(P.F * 1e3, dEf, dy), mo = T.moment(P.F * 1e3, dp, dy, P.l), kaf = T.kafes(N, P.phi * D2R, it.vek), cmax = Math.max(1, ...kaf.map(c => Math.abs(c.C)));
      cubuklar.forEach((m, i) => {
        const c = kaf[i].C, o = Math.min(1, Math.abs(c) / cmax), renk = key === 'yapi' ? new THREE.Color().setHSL(c >= 0 ? 0.58 : 0.02, 0.75, 0.34 + 0.2 * o) : new THREE.Color(0x9aa4b0);
        m.material.color.copy(renk); m.material.emissive.copy(renk).multiplyScalar(key === 'yapi' ? 0.35 : 0);
      });
      /* oklar */
      const kolL = key === 'dinamik' ? lCGsahne() : 0.45 * Math.min(P.l / 12, 2), uzun = 0.22 + 0.34 * P.F / 3000;
      const u = new THREE.Vector3(...it.u), fv = u.clone().multiplyScalar(uzun), org = new THREE.Vector3(0, 0, 0);
      okAyarla(okF, org, fv, 0.012);
      const ek3 = new THREE.Vector3(0, fv.y, 0), yn = new THREE.Vector3(fv.x, 0, fv.z).multiplyScalar(yan3);
      okAyarla(okEks, org, ek3.clone(), 0.007); okAyarla(okYan, ek3, yn, 0.007);
      okEks.visible = okEks.visible && key === 'gimbal'; okYan.visible = okYan.visible && (key === 'gimbal' || key === 'yapi');
      okF.visible = okF.visible && key !== 'eyleyici';
      /* araç / CG / moment */
      tank.visible = key === 'dinamik'; cg.visible = key === 'dinamik'; kolCizgi.visible = key === 'dinamik'; okMom.visible = false;
      if (key === 'dinamik') {
        const lc = lCGsahne(); donus.position.set(0, lc, 0); govde.position.set(0, -lc, 0);
        tank.position.y = yHalka; tank.scale.set(1, lc + 1.25 - yHalka, 1); cg.position.set(0, lc, 0); kolCizgi.position.set(0.12, 0, 0); kolCizgi.scale.set(1, lc, 1);
        donus.rotation.z = dinH.th; okAyarla(okMom, new THREE.Vector3(0, lc, 0), new THREE.Vector3(0, 0, 0), 0.01);
      } else { donus.position.set(0, 0, 0); govde.position.set(0, 0, 0); donus.rotation.z = 0; }
      /* yöntem donanımı */
      const y = Math.round(P.yontem), yd = key === 'yontem';
      kanatlar.forEach(k => { k.g.visible = yd && y === 2; const dik = Math.abs(Math.abs(k.th) - Math.PI / 2) < 1e-6 || Math.abs(k.th - 3 * Math.PI / 2) < 1e-6; k.kt.rotation.x = dik ? 2 * yontemDon * (k.th < Math.PI ? 1 : -1) : 0; });
      enjPortlari.forEach(k => { k.g.visible = yd && y === 3; if (k.g.visible) { const aktif = (k.th === 0 && yontemDon > 1e-3) || (Math.abs(k.th - Math.PI) < 1e-6 && yontemDon < -1e-3); k.sp.visible = aktif; k.pa.visible = aktif; k.sp.scale.set(0.4 + 6 * Math.abs(yontemDon), 0.4 + 6 * Math.abs(yontemDon), 0.4 + 6 * Math.abs(yontemDon)); } });
      esnekHalka.visible = yd && y === 1;
      const yDef = yd && y >= 2 ? yontemDon : 0;
      if (yd && y >= 2) { const a = yDef; okAyarla(okF, org, new THREE.Vector3(-Math.sin(a), Math.cos(a), 0).multiplyScalar(uzun), 0.012); }
      if (yd && y === 1) { const a = esnek; okAyarla(okF, org, new THREE.Vector3(-Math.sin(a), Math.cos(a), 0).multiplyScalar(uzun), 0.012); }
      altHatKur();
      oda.userData.ayarla({ yanma: 0 });
      son = { dEf, dp, dy, ek, yuk, it, mo, kaf, kucuk, dinH, uzun, fv, cmax, tau, yd, y };
      /* panel */
      const dg = x => `${ondalik(x / D2R, 1)}°`;
      let ad = ODAKLAR[secim].ad, ozet = OZET[key];
      if (key === 'gimbal') {
        const yt = T.yatakYuku(P.F * 1e3, dp, dy, yuk);
        sayilar.push(['Toplam sapma δ (türetilmiş)', dg(it.delta)], ['Yan bileşen F·sinδ', kN(it.yan)], ['Eksenel bileşen F·cosδ', kN(it.eksenel)], ['Kosinüs kaybı F(1−cosδ)', `${ondalik(it.kayip / 1e3, 1)} kN`],
          [`Kontrol momenti M (l = ${ondalik(P.l, 0)} m, varsayım)`, `${ondalik(mo.buyukluk / 1e6, 2)} MN·m`], ['Gimbal yatağı yükü', kN(yt.buyukluk)], ['Gimbal sınırı (kaynaklı: RS-25)', `±${T.KAYNAKLI_GIMBAL[0].aralikDerece}°`]);
      } else if (key === 'eyleyici') {
        sayilar.push(['Yunuslama eyleyicisi boyu', m2(ek[0].L)], ['Sapma eyleyicisi boyu', m2(ek[1].L)], ['Strok (yunuslama / sapma)', `${ondalik(ek[0].strok * 1e3, 0)} / ${ondalik(ek[1].strok * 1e3, 0)} mm`],
          ['Moment kolu J11 · J22', `${ondalik(ek[0].J[0], 2)} · ${ondalik(ek[1].J[1], 2)} m`], ['Eyleyici kuvvetleri f1 · f2', `${ondalik(yuk.f[0] / 1e3, 0)} · ${ondalik(yuk.f[1] / 1e3, 0)} kN`],
          ['Küçük açı hatası (yunus. boyu)', `${ondalik(kucuk[0] * 1e3, 0)} mm ile ${ondalik(ek[0].strok * 1e3, 0)} mm`], ['Eyleyici gücü (türetilmiş)', `${ondalik(yuk.gucEyleyici / 1e3, 0)} kW`]);
      } else if (key === 'yapi') {
        const yt = T.yatakYuku(P.F * 1e3, dp, dy, yuk), ss = kaf.map(c => c.C);
        sayilar.push([`Kafes: N = ${N} çubuk, φ = ${P.phi}° (varsayım)`, `${ondalik(Hc, 2)} m`], ['En çok basılan çubuk', kN(Math.max(...ss))], ['En az basılan çubuk', kN(Math.min(...ss))], ['Çubuk yükü toplamı → itki', kN(Math.hypot(...T.kafesBileske(kaf)))],
          ['Yan itki F·sinδ', kN(it.yan)], ['Gimbal yatağı yükü', kN(yt.buyukluk)]);
      } else if (key === 'yontem') {
        const NOT = [['Kayıp', 'yalnız kosinüs'], ['Kayıp', 'küçük; yatak torku (esnek tork)'], ['Kayıp', 'kanat sürüklemesi, aşınma'], ['Kayıp', 'püskürtülen akışkan']];
        ad = YONTEMLER[y].ad; sayilar.push(['Sapma açısı δ', dg(Math.abs(dp || esnek || yDef))], ['Yan itki F·sinδ', kN(P.F * 1e3 * Math.sin(Math.abs(dp || esnek || yDef)))], NOT[y], ['Hareketli kütle', ['bütün motor', 'yalnız lüle', 'kanatçıklar', 'yalnız valfler'][y]]);
      } else {
        const h = dinH, ak = h.p.F * Math.sin(Math.abs(h.delta)) * h.p.l / h.p.I;
        sayilar.push(['Açısal ivme α = F·sinδ·l/I', `${ondalik(ak / D2R, 2)} °/s²`], ['Gimbal komutu δ', dg(h.delta)], ['Araç yönelimi θ', dg(h.th)], [h.kararli ? 'Doğal frekans ωn' : 'Kararsız (Kp·F·l/I < Mα/I)', h.kararli ? `${ondalik(h.kd.wn, 2)} rad/s` : '—'],
          ['Sönüm oranı ζ', h.kararli ? ondalik(h.kd.zeta, 2) : '—'], ['Aşım', h.kararli && h.kd.zeta < 1 ? `${ondalik(100 * Math.exp(-Math.PI * h.kd.zeta / Math.sqrt(1 - h.kd.zeta ** 2)), 0)}%` : 'yok']);
      }
      return { ad, ozet, sayilar };
    };

    const etn = (ad, alt, nesne, yerel) => etiket(ad, nesne, yerel, alt);
    const etp = (ad, alt, f) => ({ ad, alt, nokta: (v) => { v.copy(f()); govde.localToWorld(v); return v; } });
    const kam = (hedef, r, yon, sag = 0.16) => { const v = new THREE.Vector3(...yon).normalize(), h = new THREE.Vector3(...hedef).add(new THREE.Vector3().crossVectors(Yv, v).normalize().multiplyScalar(-r * sag)), k = new THREE.Box3(new THREE.Vector3(hedef[0] - r * 0.6, hedef[1] - r * 0.92, hedef[2] - r * 0.6), new THREE.Vector3(hedef[0] + r * 0.6, hedef[1] + r * 0.92, hedef[2] + r * 0.6));
      const g = sigdirSerbest(THREE, { P: kutuKoseleri(THREE, k), yon, merkez: new THREE.Vector3(...hedef), yanPay: 0.1 });
      if (g) return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), merkez: h, r, kutu: k };
      return { hedef: h.toArray(), konum: h.clone().addScaledVector(v, r / Math.sin(16 * D2R) * 0.95).toArray(), merkez: h, r, kutu: k }; };
    const B = {
      grup, secenekler: ODAKLAR.map(o => o.ad), secimAdi: 'Odak', varsayilan: IL, kesitVar: false, patlatVar: false, sure: GIMBAL.dongu, donukT: 1.6,
      get k1() { const [a, ad, mn, mx, st, bic] = SL[ODAKLAR[secim].k][0]; return { ad, min: mn, max: mx, adim: st, deger: P[a], bicim: bic, duraklatir: false }; },
      get k2() { const [a, ad, mn, mx, st, bic] = SL[ODAKLAR[secim].k][1]; return { ad, min: mn, max: mx, adim: st, deger: P[a], bicim: bic, duraklatir: false }; },
      isik: { merkez: [0, -0.25, 0], r: 1.0 },
      kaynak: 'Kinematik, itki ayrışması, sanal iş, kafes yükü ve PD adım yanıtı: temel mekanik (tvc-fizik.mjs; bu oturumda kitaptan okunmadı). Kaynaklı tek değer: RS-25 gimbal aralığı ±10,5° (Wikipedia “RS-25”, erişim 14.11.2026). F = 1000 kN, l = 12 m, I = 2·10⁶ kg·m², rA, hA, rB, hB, N, φ, hat rijitliği ve motor ataleti VARSAYIMDIR; sahne ölçeği, oklar, araç gövdesi ve yöntem donanımı GÖSTERİMDİR (belirli bir araca ait değildir).',
      secimDegisti(i) { secim = i; for (const k of Object.keys(aky)) aky[k].visible = false; },
      kesitAyarla() { for (const p of tum()) p.userData.kesit(false); Kp.kesit(false); },
      cekim(i) {
        const k = ODAKLAR[i].k;
        if (k === 'dinamik') return kam([0, 0.5, 0], 1.62, [0.9, 0.22, 1], 0.2);
        if (k === 'yapi') return kam([0, -0.1, 0], 1.0, [0.8, 0.3, 1], 0.3);
        if (k === 'yontem') return kam([0, -0.42, 0], 0.86, [0.85, 0.2, 1], 0.2);
        return kam([0, -0.14, 0], 0.98, [0.78, 0.26, 1], 0.3);
      },
      etiketler(i) {
        const k = ODAKLAR[i].k, aks = (n) => { const tr = tur2(); return eyl(n, tr[n === 'x' ? 0 : 1]); };
        const L = (j) => () => `boy ${ondalik(son.ek?.[j]?.L ?? 0, 2)} m · strok ${ondalik((son.ek?.[j]?.strok ?? 0) * 1e3, 0)} mm`;
        const gimE = etn('Gimbal yatağı (kardan)', () => `δp ${ondalik((son.dp ?? 0) / D2R, 1)}° · δy ${ondalik((son.dy ?? 0) / D2R, 1)}°`, gim, [0, 0.0, 0.076]);
        const eP = etn('Yunuslama eyleyicisi', L(0), aks('x'), [0.03, L0 * 0.55, 0]), eS = etn('Sapma eyleyicisi', L(1), aks('z'), [0.03, L0 * 0.55, 0]);
        const kor = etn('Gimbal mafsallı körük', null, koruk, [0, Lk / 2 + 0.06, 0.06]);
        const itkiE = etp('İtki vektörü', () => `F = ${ondalik(P.F, 0)} kN · δ = ${ondalik((son.it?.delta ?? 0) / D2R, 1)}°`, () => (son.fv ?? new THREE.Vector3(0, 0.3, 0)).clone().multiplyScalar(0.5));
        if (k === 'gimbal') return [gimE, eP, eS, itkiE,
          etp('Yan bileşen F·sinδ (çizim ×3)', () => kN(son.it?.yan ?? 0), () => new THREE.Vector3(((son.fv?.x ?? 0) * yan3) * 0.5, son.fv?.y ?? 0.3, ((son.fv?.z ?? 0) * yan3) * 0.5)), kor, etn('İtki odası', null, oda, [rC, -0.3, 0])];
        if (k === 'eyleyici') return [gimE, eP, eS, etp('Yapı tarafı mafsal A', () => `rA = ${ondalik(P.rA, 2)} m · hA = 0,30 m`, () => new THREE.Vector3(P.rA * K0, HA * K0, 0)),
          etn('Motor tarafı mafsal B', () => `rB = 0,30 m · hB = ${ondalik(P.hB, 2)} m`, ic, [RB * K0, -P.hB * K0, 0]), etn('Motor bağlantı halkası', null, halkaMotor, [-0.122, 0, 0]),
          etp('Eyleyici montaj halkası', null, () => new THREE.Vector3(-P.rA * K0 * 0.7, HA * K0, -P.rA * K0 * 0.7))];
        if (k === 'yapi') return [etp('İtki konisi kafesi', () => `${N} çubuk · φ = ${P.phi}°`, () => new THREE.Vector3(Rt * 0.42 * Math.cos(0.5 / N * 2 * Math.PI), yApex + Hc * 0.42, Rt * 0.42 * Math.sin(0.5 / N * 2 * Math.PI))),
          etp('Tank tabanı halkası', null, () => new THREE.Vector3(Rt * 0.98, yHalka, 0)), etp('Eyleyici montaj halkası', () => `rA = ${ondalik(P.rA, 2)} m`, () => new THREE.Vector3(-P.rA * K0 * 0.7, HA * K0, P.rA * K0 * 0.7)),
          etp('Gimbal bloğu', null, () => new THREE.Vector3(0.082, 0.105, 0)), eP, itkiE, etp('Yan bileşen (çizim ×3)', () => kN(son.it?.yan ?? 0), () => new THREE.Vector3(((son.fv?.x ?? 0) * yan3) * 0.5, son.fv?.y ?? 0.3, ((son.fv?.z ?? 0) * yan3) * 0.5))];
        if (k === 'yontem') {
          const y = Math.round(P.yontem);
          if (y === 0) return [gimE, eP, itkiE, kor, etn('İtki odası', null, oda, [rC, -0.3, 0])];
          if (y === 1) return [etn('Esnek yatak (elastomer–çelik katmanlar)', null, esnekHalka, [0.127, 0, 0]), itkiE, etn('Gimbal yatağı (kilitli)', null, gim, [0, 0, 0.076]), etn('İtki odası', null, oda, [rC, -0.15, 0])];
          if (y === 2) return [etn('Jet kanatçığı', () => `δ ${ondalik(Math.abs(son.dEf ?? 0) / D2R, 1)}°`, kanatlar[1].g, [0.0, 0.0, 0.0]), itkiE, etn('Gimbal yatağı (kilitli)', null, gim, [0, 0, 0.076]), etn('İtki odası', null, oda, [rC, -0.3, 0])];
          return [etn('İkincil enjeksiyon valfi', null, enjPortlari[0].g, [0.03, 0.0, 0.0]), etn('Püskürtülen akışkan (etkin valf)', null, enjPortlari[0].g, [0.07, 0, 0]), itkiE, etn('Gimbal yatağı (kilitli)', null, gim, [0, 0, 0.076]), etn('İtki odası', null, oda, [rC, -0.3, 0])];
        }
        return [etp('Ağırlık merkezi', () => `l = ${ondalik(P.l, 1)} m`, () => new THREE.Vector3(0, lCGsahne(), 0)), etp('Araç gövdesi (şematik)', null, () => new THREE.Vector3(Rt, lCGsahne() + 0.1, 0)), gimE, itkiE,
          etp('İtki konisi kafesi', null, () => new THREE.Vector3(-Rt * 0.4, yApex + Hc * 0.4, Rt * 0.4)), etn('İtki odası', null, oda, [rC, -0.3, 0])];
      },
      guncelle(t, ui) { return sayfa(t, ui); },
    };
    altHatKur();
    return B;
  },
};
