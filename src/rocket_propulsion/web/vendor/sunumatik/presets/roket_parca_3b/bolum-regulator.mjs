/* bolum-regulator.mjs — 3. bölüm: helyum basınçlandırma zinciri. COPV → filtre → regülatör → patlama diski kolu → tanka.
 * COPV boşaldıkça regülatör giriş basıncı düşer; çıkış basıncı dar bir bantta kalır (regulatorDenge), giriş çıkışa
 * yaklaşınca regülatör "düşer" (dropout). */
import { kurRegulator } from '../roket_3b_ortak/parca/regulator.mjs';
import { kurCOPV, kurFiltre } from '../roket_3b_ortak/parca/yapi.mjs';
import { kurPatlamaDiski } from '../roket_3b_ortak/parca/vana2.mjs';
import { kurucu, boru, AKIS_RENK, akisCizgisi } from '../roket_3b_ortak/parca/temel.mjs';
import { regulatorZamani, regulatorSayilari, REG_DONGU, REG_SURE, REGULATOR, COPV } from './model.mjs';
import { sigdirSerbest, kutuKoseleri } from './sigdir-serbest.mjs';
import { cerceve, isiklar, etiket, ondalik, mpa, yuzde } from './ortak.mjs';

const TURLER = ['yay', 'kubbe', 'zincir'];   // zincir: yaylı regülatörlü bütün helyum hattı (COPV → filtre → regülatör → patlama diski)
const ADLAR = ['Yaylı', 'Kubbe yüklü', 'Zincir'];
const REG = { yay: 'yay', kubbe: 'kubbe', zincir: 'yay' };
const OZET = {
  yay: 'Ana yay diyaframı aşağı iter ve popeti yuvadan kaldırır; çıkış basıncı diyaframın altına etki edip yayı sıkıştırır. Çıkış basıncı ayarın üstüne çıkarsa popet kapanır, düşerse açılır: denge konumu çıkışı ayar noktasında tutar. Dengeleme pistonu, giriş basıncının popete yaptığı kuvvetin büyük kısmını sıfırlar; geri kalan pay, giriş düştükçe çıkışın hafifçe kaymasına (sarkma) yol açar.',
  zincir: 'Bütün hat: COPV’den çıkan 30 MPa helyum hat filtresinden geçer, regülatörde 2,5 MPa’ya düşer; çıkışa bağlı patlama diski hattı aşırı basınca karşı korur. Giriş (sıcak renk) ve çıkış (mavi) basınç bölgeleri kesitte renkle ayrılır.',
  kubbe: 'Kubbe yüklü regülatörde ayar kuvvetini yay yerine diyaframın üstündeki kapalı bir gaz kubbesi verir: kubbe basıncı × diyafram alanı. Yay sabiti yerine gaz hacmi çalıştığından strok boyunca ayar kuvveti daha az değişir; ayar uzaktan (pilot regülatörle) değiştirilebilir. Bu sayfada kubbe kuvveti yaylı sürümle aynı alınmıştır (varsayım).',
};

export default {
  id: 'regulator', ad: 'Regülatör',
  ustYazi: 'Bölüm 3 · Basınçlandırma',
  baslik: 'Regülatör: düşen giriş, sabit çıkış',
  altBaslik: 'COPV boşaldıkça giriş basıncı 30 MPa\'dan düşer; çıkış 2,5 MPa bandında kalır, sonunda regülatör düşer.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, 0.2, 0], r: 0.25, guc: 0.6 });
    const Kh = kurucu(THREE, M, { olcek: 0.02 }); grup.add(Kh.kok);
    const copv = kurCOPV(THREE, M, { cap: 0.14 }); copv.rotation.z = -Math.PI / 2; copv.position.set(-0.36, 0.08, -0.42); grup.add(copv);   // yatık: çıkış rakoru +X'e, filtreye bakar; başlığın altında kalır
    const fil = kurFiltre(THREE, M, { cap: 0.012, renk: AKIS_RENK.helyum }); fil.position.set(-0.17, 0.11, 0); grup.add(fil);
    const disk = kurPatlamaDiski(THREE, M, { cap: 0.012 }); disk.position.set(0.09, 0.14, 0); grup.add(disk);
    const yer = (p, ad) => { p.updateMatrixWorld(true); const v = new THREE.Vector3(...p.userData.baglanti[ad]); p.localToWorld(v); grup.worldToLocal(v); return v; };
    let secim = 0, kesit = true, son = null;
    const al = (i) => {
      const k = REG[TURLER[i]];
      if (!yap[k]) { const r = kurRegulator(THREE, M, { cap: 0.012, tur: k }); r.position.set(0, 0.112, 0); r.scale.setScalar(1); grup.add(r); r.userData.kesit(kesit); yap[k] = r; }
      return yap[k];
    };
    const reg0 = al(0);
    /* hatlar: COPV → filtre → regülatör → T → tank; T'den patlama diskine */
    const copvC = yer(copv, 'cikis'), fG = yer(fil, 'giris'), fC = yer(fil, 'cikis'), rG = yer(reg0, 'giris'), rC = yer(reg0, 'cikis'), dG = yer(disk, 'giris');
    const T = new THREE.Vector3(0.09, rC.y, 0), tank = new THREE.Vector3(0.15, rC.y, 0);
    const hatlar = [
      [[copvC, copvC.clone().add(new THREE.Vector3(0.04, 0, 0)), new THREE.Vector3(fG.x - 0.05, fG.y, -0.08), fG], 0.003],
      [[fC, fC.clone().add(new THREE.Vector3(0.03, 0, 0)), rG.clone().add(new THREE.Vector3(-0.03, 0, 0)), rG], 0.003],
      [[rC, rC.clone().add(new THREE.Vector3(0.04, 0, 0)), T, tank], 0.003],
      [[T, T.clone().add(new THREE.Vector3(0, 0.012, 0)), dG], 0.003],
    ];
    const akislar = hatlar.map(([p, r], i) => { Kh.kok.add(boru(Kh, p.map(v => v.toArray()), r, 'paslanmaz', { gerilim: 0.2 })); if (i === 3) return null; const c = akisCizgisi(Kh, p.map(v => v.toArray()), { n: 30, renk: AKIS_RENK.helyum, kalin: r * 0.4, uzun: r * 3 }); Kh.kok.add(c); return c; }).filter(Boolean);
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Ayar kuvveti', varsayilan: 0, kesitVar: true, patlatVar: false, sure: REG_DONGU, donukT: 6.5,
      k1: { ad: 'COPV basıncı', min: 3e6, max: 30e6, adim: 0.1e6, deger: 18e6, bicim: v => mpa(v, 1) },
      k2: null,
      isik: { merkez: [-0.1, 0.15, 0], r: 0.4 },
      kaynak: 'Regülatör modeli roket_3b_ortak/parca/yasa.mjs regulatorDenge (türetim: diyafram–yay–popet kuvvet dengesi, dengeleme pistonu payı %5, sıkışabilir delik akışı; helyum γ = 5/3, M = 4,0026 g/mol). Boyutlar, yay sabitleri, 2,5 MPa ayar, 0,04 kg/s talep ve 250 K gaz sıcaklığı VARSAYIM (gerçek bir regülatörün verisi değildir). COPV boşalması politropik (n = 1,3, V = 100 L, 30 → 2,4 MPa) — varsayım; gerçek süre ' + ondalik(REG_SURE, 0) + ' s, sayfada 12 s\'lik döngüye sıkıştırılır (gösterim). Kubbe yüklü sürümde kubbe kuvveti yaylı ile aynı alındı (varsayım). COPV sarım açısı Clairaut jeodezik koşulundan (yapi.mjs clairautAcisi). Parçalar arası ölçek oranı korunmuştur; hat boyları kısaltılmıştır. Erişim 2026-12-04.',
      secimDegisti(i) {
        secim = i; const yakin = TURLER[i] !== 'zincir';
        for (const [k, r] of Object.entries(yap)) r.visible = k === REG[TURLER[i]]; al(i).visible = true;
        /* regülatör yakın çekimde zincirin öteki parçaları gizlenir (yakın plan ayrıntısı) */
        for (const o of [copv, fil, disk, Kh.kok]) o.visible = !yakin;
      },
      kesitAyarla(b) { kesit = b; for (const r of Object.values(yap)) r.userData.kesit(b); copv.userData.kesit(b); fil.userData.kesit(b); disk.userData.kesit(b); Kh.kesit(b); },
      cekim(i) {
        const r = al(i);
        if (TURLER[i] !== 'zincir') return cerceve(THREE, r, { yon: [0.3, 0.22, 1], pay: 0.9, sagPay: 0.1, kaydir: [0, 0.02, 0] });
        const c = cerceve(THREE, r, { yon: [0.35, 0.3, 1], pay: 1.7, sagPay: 0.05, kaydir: [-0.7, 0.15, 0] });
        /* sol etiket sütunu filtrenin de dışına yerleşsin: kutu = regülatör ∪ filtre */
        c.kutu.union(new THREE.Box3().setFromObject(fil));
        const tum = new THREE.Box3().setFromObject(copv).union(new THREE.Box3().setFromObject(fil)).union(new THREE.Box3().setFromObject(r)).union(new THREE.Box3().setFromObject(disk));
        const g = sigdirSerbest(THREE, { P: kutuKoseleri(THREE, tum), yon: [0.35, 0.3, 1], merkez: tum.getCenter(new THREE.Vector3()), yanPay: 0.14 });
        return g ? { hedef: g.hedef.toArray(), konum: g.konum.toArray(), merkez: c.merkez, r: c.r, kutu: tum } : c;
      },
      etiketler(i) {
        const r = al(i), P = r.userData.parcalar, D = 0.012, yay = TURLER[i] !== 'kubbe';
        if (TURLER[i] === 'zincir') return [
          etiket('COPV (30 MPa helyum)', copv, [0, 0.02, 0.07], () => mpa(son?.p1 ?? 0, 1)),
          etiket('Hat filtresi', fil, [0, 0.01, 0]),
          etiket('Yaylı regülatör', r, [0, 1.5 * D, 0], () => `çıkış ${mpa(son?.p2 ?? 0, 3)}`),
          /* emniyet tahliye valfi yakın çekimlerde etiketli; zincirde çapası sağ etiket sütununa çok yakın, çizgisi yazısına değiyordu */
          etiket('Patlama diski', disk, [0, 0.01, 0], () => 'sağlam'),
        ];
        return [
          etiket('Giriş (yüksek basınç) odası', r, [-0.2 * D, -1.45 * D, 0], () => mpa(son?.p1 ?? 0, 1)),
          etiket('Popet ve yuva', P.popet, [0.3 * D, -1.0 * D, 0], () => `kalkma ${ondalik((son?.x ?? 0) * 1000, 2)} mm`),
          etiket('Diyafram', P.diyafram, [0.9 * D, 0, 0]),
          etiket(yay ? 'Ana yay' : 'Kubbe (gaz yükü)', P.yay ?? r, yay ? [0, 0, 0] : [0, 1.1 * D, 0]),
          etiket(yay ? 'Ayar vidası ve kilit somunu' : 'Kubbe yükleme portu', yay ? P.vida : r, yay ? [0, 1.0 * D, 0] : [-1.9 * D, 2.0 * D, 0]),
          etiket('Emniyet tahliye valfi', r, [3.35 * D, -1.0 * D, 0], () => `açma ${mpa(1.2 * REGULATOR.pAyar, 1)}`),
          etiket('Algılama hattı · çıkış', r, [2.3 * D, 0.1 * D, 0], () => mpa(son?.p2 ?? 0, 3)),
        ];
      },
      guncelle(t, ui) {
        const r = al(secim);
        const s = ui.k1Elle ? regulatorSayilari({ p1: ui.k1 }) : regulatorSayilari({ tGercek: regulatorZamani(t) });
        son = s;
        r.userData.ayarla({ p1: s.p1, p2: s.p2, x: s.x, xMax: s.S.xMax, t });
        copv.userData.ayarla({ p: s.p1, pMax: COPV.p0 });
        const akis = s.debi / REGULATOR.mTalep;
        fil.userData.ayarla({ t, akis: Math.min(1, akis) });
        for (const c of akislar) c.userData.ayarla({ t, hiz: 0.05 * Math.max(0.2, akis), yogun: Math.min(1, akis) });
        disk.userData.ayarla({ oran: s.p2 / (1.6 * REGULATOR.pAyar), patladi: false });
        const bant = Math.abs(s.sapma) <= REGULATOR.bant;
        return {
          ad: `${ADLAR[secim]} basınç regülatörü`, ozet: OZET[TURLER[secim]], k1: s.p1,
          sayilar: [
            ['Giriş (COPV) basıncı', mpa(s.p1, 2)], ['Çıkış basıncı', mpa(s.p2, 3)], ['Ayar noktası (varsayım)', mpa(REGULATOR.pAyar, 2)],
            ['Ayardan sapma', `${s.sapma >= 0 ? '+' : ''}${yuzde(s.sapma, 1)} ${bant ? '(bantta)' : '(bant dışı)'}`], ['Popet kalkması', `${ondalik(s.x * 1000, 3)} mm`],
            ['Helyum debisi', `${ondalik(s.debi * 1000, 1)} g/s (talep ${ondalik(REGULATOR.mTalep * 1000, 0)})`],
            ...(ui.k1Elle ? [] : [['COPV boşalma zamanı', `${ondalik(s.tGercek, 0)} / ${ondalik(REG_SURE, 0)} s (sıkıştırılmış)`]]),
          ],
          faz: s.dustu ? 'Regülatör düştü: giriş basıncı çıkışı taşıyamıyor, popet tam açık' : s.bogulmus ? 'Popet yuvasında boğulmuş (ses hızında) akış; çıkış bantta' : 'Çıkış bantta',
        };
      },
    };
    return B;
  },
};
