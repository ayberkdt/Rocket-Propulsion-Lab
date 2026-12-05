/* bolum-vana.mjs — 2. bölüm: vanalar (küresel, kelebek, solenoid, çek valf, piro + patlama diski). Seçilen vana ilk seçimde kurulur.
 * Piro seçeneği iki tek kullanımlık elemanı yan yana gösterir: piro vana (solda) ve patlama diski (sağda). Yapılar GÖSTERİMDİR. */
import { kurKureselVana, kurKelebekVana, kurCekValf } from '../roket_3b_ortak/parca/vana.mjs';
import { kurSolenoidVana, kurPiroVana, kurPatlamaDiski } from '../roket_3b_ortak/parca/vana2.mjs';
import { vanaAcikligi, cekValfDp, piroAtes, vanaSayilari, VANA_DONGU, VANA_KOSUL } from './model.mjs';
import { CEK_VALF } from '../roket_3b_ortak/parca/yasa.mjs';
import { sigdirSerbest, kutuKoseleri } from './sigdir-serbest.mjs';
import { cerceve, isiklar, etiket, yuzde, kgs, ondalik, zemineOtur } from './ortak.mjs';
import { yumusak } from '../roket_3b_ortak/parca/temel.mjs';

const TURLER = ['kuresel', 'kelebek', 'solenoid', 'cek', 'piro'];
const ADLAR = ['Küresel', 'Kelebek', 'Solenoid', 'Çek valf', 'Piro + disk'];
const OZET = {
  kuresel: 'Kriyojenik ana itki vanası (RS-25 MOV/MFV sınıfı yapı): iki parçalı dövme gövde orta flanşta saplamalarla birleşir; muylulu küre yaylı PCTFE yuvalara oturur. Açıkken delik hatla aynı çaptadır (tam geçiş); döndükçe örtüşme daralır ve 2α ≈ 84°\'de akış kesilir. Uzatılmış bonnet eyleyiciyi soğuktan yalıtır; mil, V-halka yığınlı salmastradan geçer. Kremayer–pinyon eyleyicinin pistonları ters yönde kayıp pinyonu çevirir; sarı gösterge ve konum vericisi konumu dışarı verir.',
  kelebek: 'Büyük çaplı, düşük basınçlı hatlarda kısa ve hafif vana: mercek kesitli disk mili çevresinde döner. Açıklık izdüşümle A/A₀ = 1 − cos θ büyür; tam açıkta disk akışın ortasında kalır, bu yüzden basınç kaybı küresel vanadan büyüktür.',
  solenoid: 'Helyum arındırma ve pilot hatlarında hızlı aç-kapa: bobin enerjilenince manyetik akı dalgıcı kutup parçasına çeker, popet yuvadan kalkar. Enerji kesilince yay ve popetin üstündeki giriş basıncı vanayı kapatır (normalde kapalı).',
  cek: 'Ters akışı engeller: Δp açma basıncını aşınca popet yayı sıkıştırarak yuvadan kalkar, Δp düşünce yay geri oturtur. Helyum basınçlandırma hattında tanktan geri kaçağı ve itkilerin karışmasını önler.',
  piro: 'Solda piro vana, sağda patlama diski: ikisi de tek kullanımlıktır. Piro vana: bir kez açılan, hiç sızdırmayan vana: başlatıcının gazı pistonu iter, piston ana metal tüpün kapalı makas kesitini koparıp cebe sürer ve kendi yan deliğiyle akış yolunu tamamlar. Uzun görevlerde itki tanklarını uçuşa kadar kaynaklı gibi kapalı tutar. Patlama diski ise çentikli kubbesi basınçla şişer, çentik çizgilerinden dört yaprak olarak açılır ve tankı aşırı basınçtan korur.',
};

export default {
  id: 'vana', ad: 'Vanalar',
  ustYazi: 'Bölüm 2 · Akış denetimi',
  baslik: 'Vanalar: dönen bilye, kalkan popet, kopan kapak',
  altBaslik: 'Kesitte iç parçalar hareket eder; akış çizgileri açıklıkla hızlanır.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {}, isik = isiklar(THREE, grup, { merkez: [0, 0.3, 0], r: 0.45 });
    let secim = 0, kesit = true;
    const kurucular = { kuresel: () => kurKureselVana(THREE, M, { cap: 0.1, eyleyici: 'pnomatik' }), kelebek: () => kurKelebekVana(THREE, M, { cap: 0.15 }),
      solenoid: () => kurSolenoidVana(THREE, M, { cap: 0.04 }), cek: () => kurCekValf(THREE, M, { cap: 0.07 }),
      piro: () => {
        const w = new THREE.Group(), pv = kurPiroVana(THREE, M, { cap: 0.03 }), pd = kurPatlamaDiski(THREE, M, { cap: 0.03 });
        pv.position.x = -0.07; pd.position.set(0.105, 0.0, 0); pd.rotation.z = -Math.PI / 2; w.add(pv, pd);   // disk de hat doğrultusunda (eksen +X)
        const diskDurum = (t) => { const u = ((t % VANA_DONGU) + VANA_DONGU) % VANA_DONGU; return { oran: 0.2 + 0.85 * yumusak(0.4, 5.4, u), patladi: yumusak(5.5, 6.3, u) }; };
        w.userData = { ad: 'Piro vana ve patlama diski', olcek: pv.userData.olcek, pv, pd,
          kesit: (b) => { pv.userData.kesit(b); pd.userData.kesit(b); },
          ayarla: ({ ates = -1, t = 0 } = {}) => { pd.userData.ayarla(diskDurum(t)); return pv.userData.ayarla({ ates, t }); },
          parcalar: { ...pv.userData.parcalar, disk: pd } };
        return w;
      } };
    const al = (i) => {
      const k = TURLER[i];
      if (!yap[k]) { const p = kurucular[k](); p.userData.kesit(kesit); grup.add(p); p.userData.ayarla(k === 'piro' ? { ates: -1, t: 0 } : { acik: 0.5, t: 0 }); zemineOtur(THREE, p, 0.04); yap[k] = p; }
      return yap[k];
    };
    const etiketler = {
      kuresel: (p, D) => [etiket('Muylulu delikli küre', p.userData.parcalar.bilye, [0, 0.62 * D, 0], () => `dönme ${ondalik(sonSay.aciDer ?? 0, 0)}°`),
        etiket('Yaylı PCTFE yuva', p, [-0.62 * D, -0.6 * D, 0]), etiket('Uzatılmış (soğuk) bonnet', p, [0.31 * D, 1.75 * D, 0]), etiket('Mil salmastrası', p, [0.15 * D, 2.35 * D, 0]),
        etiket('Orta flanş saplamaları', p, [0.46 * D, -1.24 * D, 0]), etiket('Kremayer–pinyon eyleyici', p.userData.parcalar.eyleyici, [-0.9 * D, 0, 0.1 * D]),
        etiket('LOX akışı', p, [1.9 * D, 0, 0], () => kgs(sonSay.debi ?? 0, 1))],
      kelebek: (p, D) => [etiket('Mercek kesitli disk', p.userData.parcalar.disk, [0, 0.3 * D, 0], () => `açı ${ondalik(sonSay.aciDer ?? 0, 0)}°`),
        etiket('PTFE yuva gömleği', p, [0, -0.5 * D, 0]), etiket('Mil', p, [0, 1.05 * D, 0]), etiket('Elektrikli eyleyici', p.userData.parcalar.eyleyici, [0.4 * D, 0, 0]),
        etiket('Wafer gövde ve saplamalar', p, [-0.3 * D, -0.95 * D, 0.4 * D]), etiket('RP-1 akışı', p, [1.0 * D, 0.15 * D, 0], () => kgs(sonSay.debi ?? 0, 0))],
      solenoid: (p, D) => [etiket('Sargı (bobin)', p.userData.parcalar.sargi, [0.7 * D, 2.2 * D, 0]), etiket('Dalgıç (armatür)', p.userData.parcalar.dalgic, [0.2 * D, 0.8 * D, 0], () => `strok ${ondalik(sonSay.strokMm ?? 0, 1)} mm`),
        etiket('Kapatma yayı', p.userData.parcalar.yay, [0.1 * D, 0.2 * D, 0]), etiket('Kutup parçası', p, [0, 3.4 * D, 0]), etiket('Popet ve yuva', p, [0.2 * D, 0.05 * D, 0]),
        etiket('Konnektör', p, [1.6 * D, 2.5 * D, 0]), etiket('Helyum çıkışı', p, [2.0 * D, -0.47 * D, 0])],
      cek: (p, D) => [etiket('Popet ve O-halka', p.userData.parcalar.popet, [0, 0.38 * D, 0]), etiket('Kapatma yayı', p, [0.9 * D, 0.28 * D, 0], () => `kalkma ${yuzde(sonSay.kalkma ?? 0)}`),
        etiket('Yuva', p, [-0.1 * D, -0.38 * D, 0]), etiket('AN rakor ucu', p, [-1.45 * D, 0.62 * D, 0]), etiket('Helyum akışı', p, [-1.9 * D, 0, 0], () => `Δp ${ondalik((sonSay.dp ?? 0) / 1e3, 0)} kPa`)],
      piro: (p, D) => [etiket('Başlatıcı (NSI sınıfı)', p.userData.parcalar.baslatici, [0.4 * D, 0.6 * D, 0]), etiket('Piston (ram)', p.userData.parcalar.piston, [0.3 * D, 1.2 * D, 0]),
        etiket('Makas kesiti (ana metal)', p.userData.parcalar.makas, [0, -0.5 * D, 0]), etiket('Giriş tüpü', p.userData.pv, [-2.6 * D, 0.5 * D, 0]),
        etiket('Piro çıkışı', p.userData.pv, [2.8 * D, 0.5 * D, 0], () => sonSay.oran > 0.5 ? 'açık' : 'kapalı'),
        etiket('Çentikli kubbe (patlama diski)', p.userData.pd, [0, 0.034, 0.0])],
    };
    let sonSay = {};
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Vana türü', varsayilan: 0, kesitVar: true, patlatVar: false, sure: VANA_DONGU, donukT: 2.2,
      get k1() {
        const k = TURLER[secim];
        if (k === 'piro') return null;
        if (k === 'cek') return { ad: 'Δp', min: 0, max: CEK_VALF.pAcma * 3.4, adim: 500, deger: CEK_VALF.pAcma * 2, bicim: v => `${ondalik(v / 1e3, 0)} kPa` };
        return { ad: 'Açıklık', min: 0, max: 1, adim: 0.01, deger: 0.6, bicim: v => yuzde(v) };
      },
      isik: { merkez: [0, 0.2, 0], r: 0.6 },
      kaynak: 'Vana yapıları GÖSTERİMDİR (genel havacılık vanası yapısı; belirli üretici çizimi değil). Açıklık yasaları roket_3b_ortak/parca/yasa.mjs: küresel vana bilye–yuva açısal örtüşmesi (iki dairenin kesişimi, kapanma 2·asin(a/R_b)), kelebek A/A₀ = 1 − cos θ (disk kalınlığı yok sayılır), çek valf açma basıncı 35 kPa (varsayım). Debi: sıvı ṁ = C<sub>d</sub>·A·√(2ρΔp), helyum için sıkışabilir delik akışı; Δp, C<sub>d</sub> ve çaplar VARSAYIM (model.mjs VANA_KOSUL). Yoğunluk LOX 1190,6 kg/m³, RP-1 810 kg/m³ (cevrim.mjs: NIST WebBook / Wikipedia "RP-1", erişim 2026-11-13). Zamanlama 8 s döngü (gösterim); piro vananın milisaniyelik stroku yavaşlatıldı.',
      secimDegisti(i) { secim = i; for (const [k, p] of Object.entries(yap)) p.visible = k === TURLER[i]; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const p of Object.values(yap)) p.userData.kesit(b); },
      cekim(i) {
        const p = al(i), c = cerceve(THREE, p, { yon: [0.45, 0.25, 1], pay: 0.9, sagPay: 0.14 }), yon = [0.45, 0.25, 1];
        const g = sigdirSerbest(THREE, { P: kutuKoseleri(THREE, c.kutu), yon, merkez: c.merkez, yanPay: 0.2 });
        return g ? { hedef: g.hedef.toArray(), konum: g.konum.toArray(), merkez: c.merkez, r: c.r, kutu: c.kutu } : c;
      },
      etiketler(i) { const p = al(i); return etiketler[TURLER[i]](p, p.userData.olcek); },
      guncelle(t, ui) {
        const k = TURLER[secim], p = al(secim), u = p.userData;
        let s;
        if (k === 'cek') { const dp = ui.k1Elle ? ui.k1 : cekValfDp(t); const r = u.ayarla({ dp, t }); s = { ...vanaSayilari('cek', { dp }), ...r }; }
        else if (k === 'piro') { const a = piroAtes(t); u.ayarla({ ates: a, t }); s = vanaSayilari('piro', { ates: a }); }
        else { const acik = ui.k1Elle ? ui.k1 : vanaAcikligi(t); const r = u.ayarla({ acik, t }); s = { ...vanaSayilari(k, { acik }), ...r }; }
        sonSay = s; void isik;
        const C = VANA_KOSUL[k], say = [];
        if (k === 'kuresel' || k === 'kelebek') say.push(['Açıklık komutu', yuzde(k === 'kuresel' || k === 'kelebek' ? (ui.k1Elle ? ui.k1 : vanaAcikligi(t)) : 0)], ['Dönme', `${ondalik(s.aciDer, 0)}°`], ['Açık alan / tam alan', yuzde(s.oran, 1)], [`${C.akiskan} debisi (Δp ${ondalik(C.dp / 1e6, 1)} MPa, varsayım)`, kgs(s.debi, 1)], ['Anma çapı', `${ondalik(C.D * 1000, 0)} mm`]);
        else if (k === 'solenoid') say.push(['Strok', `${ondalik(s.strokMm ?? 0, 2)} mm`], ['Yuva çapı (varsayım)', `${ondalik(C.dYuva * 1000, 1)} mm`], ['Helyum debisi (2,5 MPa, boğulmuş)', `${ondalik(s.debi * 1000, 1)} g/s`]);
        else if (k === 'cek') say.push(['Δp', `${ondalik(s.dp / 1e3, 1)} kPa`], ['Açma basıncı (varsayım)', `${ondalik(CEK_VALF.pAcma / 1e3, 0)} kPa`], ['Popet kalkması', yuzde(s.kalkma)]);
        else say.push(['Ateşlemeden beri', s.ates < 0 ? 'kurulu' : `${ondalik(s.ates, 2)} s (yavaşlatılmış)`], ['Akış yolu', s.oran > 0.5 ? 'açık' : 'kapalı'], [`RP-1 debisi (Δp ${ondalik(C.dp / 1e6, 1)} MPa)`, kgs(s.debi, 2)]);
        return { ad: `${ADLAR[secim]} vana`.replace('Çek valf vana', 'Çek valf'), ozet: OZET[k], sayilar: say, k1: k === 'piro' ? null : k === 'cek' ? s.dp : (ui.k1Elle ? ui.k1 : vanaAcikligi(t)) };
      },
    };
    return B;
  },
};
