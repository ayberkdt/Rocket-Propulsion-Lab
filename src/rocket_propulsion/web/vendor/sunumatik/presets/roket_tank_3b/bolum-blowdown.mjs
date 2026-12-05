/* bolum-blowdown.mjs — 1. bölüm: küresel titanyum blowdown tankı (elastomer diyaframlı ya da yüzey gerilimli PMD'li).
 * Sıvı boşaldıkça gaz hacmi büyür, basınç p·Vⁿ = sabit yasasıyla düşer (n: 1 izotermal … 1,4 adyabatik). Yapı GÖSTERİMDİR;
 * sayılar model.mjs (kaynak / türetim / varsayım etiketleri orada). */
import { kurBlowdownTanki } from '../roket_3b_ortak/parca/tank.mjs';
import { BLOW, blowdownSayilari, evre, yumusak, kureHacmi } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, mpa, yuzde, zemineOtur } from './ortak.mjs';

const TURLER = ['diyafram', 'pmd'], ADLAR = ['Diyaframlı', 'PMD'], SURE = 12;
const OZET = {
  diyafram: 'Küresel Ti-6Al-4V tank, ekvatorda iki yarım kabuğun kaynağıyla kapanır. İçindeki elastomer diyafram (AF-E-332 sınıfı) ekvator halkasına tutturulmuştur; sıvı boşaldıkça zar tepe bölgesinden başlayarak "yuvarlanarak ters döner" ve gaz hacmi büyür. Kapalı sistemde itki gazı yalnız gaz kubbesindedir; basınç p·Vⁿ = sabit yasasıyla düşer. Bu düşüş blowdown oranı B ile belirlenir: p₀/p_son = Bⁿ.',
  pmd: 'Diyaframsız seçenek: yerçekimsiz ortamda sıvı yüzey gerilimiyle tutulur. Çıkış yakınındaki sünger ve vane\'ler (PMD) sıvıyı çıkışa toplar; gaz ve sıvı arasında zar yoktur. Gaz hacmi ve basınç yasası aynıdır; fark, ara yüzün serbest yüzey olmasıdır (sıçrama ve gaz çekilmesi riski PMD\'nin tasarım konusudur).',
};

export default {
  id: 'blowdown', ad: 'Blowdown',
  ustYazi: 'Bölüm 1 · Basınç beslemeli tank',
  baslik: 'Blowdown tankı: sıvı boşalır, gaz genleşir, basınç düşer',
  altBaslik: 'Sıvı boşalırken ullage büyür, p·Vⁿ = sabit: basınç B ile n üstünde düşer.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, 0.3, 0], r: 0.5, guc: 0.6 });
    let secim = 0, kesit = true, son = null, sonF = 0, sonB = BLOW.B.v;
    const al = (i) => {
      const k = TURLER[i];
      if (!yap[k]) { const p = kurBlowdownTanki(THREE, M, { ri: BLOW.Ri.v, tur: k }); p.userData.kesit(kesit); grup.add(p); zemineOtur(THREE, p, 0.06); yap[k] = p; }
      return yap[k];
    };
    /* diyafram üstünde r'de nokta (tank yerel): tank.mjs ile aynı tersleme (r < r_f ise 2·y_f − y_küre) */
    const zarNokta = (r) => {
      const R = BLOW.Ri.v, yo = Math.sqrt(Math.max(0, R * R - r * r));
      if (!son || son.yf == null) return -yo;
      const rf = Math.sqrt(Math.max(0, R * R - son.yf * son.yf));
      return r < rf ? 2 * son.yf - yo : yo;
    };
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Tank türü', varsayilan: 0, kesitVar: true, patlatVar: false, sure: SURE, donukT: 5.2,
      k1: { ad: 'Boşalan sıvı', min: 0, max: 1, adim: 0.01, deger: 0.3, bicim: (v) => yuzde(v) },
      k2: { ad: 'Blowdown oranı B', min: 2, max: 6, adim: 0.1, deger: BLOW.B.v, bicim: (v) => `${ondalik(v, 1)}` , duraklatir: false },
      isik: { merkez: [0, 0.3, 0], r: 0.5 },
      kaynak: 'Yapı GÖSTERİMDİR: küresel Ti-6Al-4V tank, AF-E-332 sınıfı elastomer diyafram (Northrop Grumman diyaframlı tank veri sayfası listesi, erişim 2026-12-05; ayrı veri sayfası okunmadı) ya da PMD; üretici çizimi değil. Yasa: p·Vⁿ = sabit (Sutton &amp; Biblarz, <i>Rocket Propulsion Elements</i>, basınç beslemeli sistemler; kitap bu oturumda açılmadı, bağıntı ideal gaz ve politropik süreçten TÜRETİLDİ, denetim.mjs sayısal olarak sınar). Gaz hacmi: ters dönen zar için V<sub>g</sub> = 2·V<sub>kap</sub>(h) (türetim). Cidar t = SF·p·R/(2σ) (türetim; σ<sub>Ti</sub> = 880 MPa genel bilgi, doğrulanmadı), görselde 6× kalın. Girdiler VARSAYIM: iç yarıçap 250 mm, p₀ = 2,4 MPa, B = 3,5, n = 1,2, MMH 875 kg/m³ (roket_motor_ortak/cevrim.mjs). Zaman gösterimdir.',
      secimDegisti(i) { secim = i; for (const [k, p] of Object.entries(yap)) p.visible = k === TURLER[i]; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const p of Object.values(yap)) p.userData.kesit(b); },
      cekim(i) { const p = al(i); return cerceve(THREE, p, { yon: [0.5, 0.2, 1], pay: 0.82, sagPay: 0.22, kaydir: [0, 0.02, 0] }); },
      etiketler(i) {
        const p = al(i), b = p.userData.baglanti, k = TURLER[i], R = BLOW.Ri.v;
        const L = [
          etiket('Gaz kubbesi (N₂)', p, [0, 0.55 * R, 0], () => `p ${mpa(son?.p ?? 0, 2)}`),
          etiket('Sıvı (MMH)', p, [0, -0.55 * R, 0], () => `${ondalik((son?.Vs ?? 0) * 1000, 1)} L`),
          etiket('Ekvator kaynağı', p, [-(R + 0.005), 0, 0]),   // kaynak bütün ekvatoru dolaşır: sol kenar (sağda montaj kulağının lideriyle kesişiyordu)
          etiket('Montaj kulağı ve braket', p, b.kulak),
          etiket('Gaz doldurma / boşaltma vanası', p, b.gaz),
          etiket('Sıvı çıkışı', p, b.cikis),
        ];
        L.splice(2, 0, k === 'diyafram' ? { ad: 'Elastomer diyafram', alt: () => `ters dönme h ${ondalik((son?.h ?? 0) * 1000, 0)} mm`, nokta: (v) => { v.set(0.55 * R, zarNokta(0.55 * R), 0); p.localToWorld(v); return v; } }
          : etiket('Sünger ve vane (PMD)', p, [0.03, -R + 0.03, 0]));
        return L;
      },
      guncelle(t, ui) {
        const p = al(secim), u = evre(t, SURE);
        const f = ui.k1Elle ? ui.k1 : 0.96 * yumusak(0.04, 0.92, u), Bv = ui.k2Elle ? ui.k2 : BLOW.B.v;
        son = { ...p.userData.ayarla({ f, B: Bv, t }), ...blowdownSayilari({ f, B: Bv }) }; sonF = f; sonB = Bv;
        const S = son, k = TURLER[secim];
        return {
          ad: secim ? "Blowdown tankı, PMD" : "Blowdown tankı, diyaframlı", ozet: OZET[k], k1: f,
          sayilar: [
            ['Gaz basıncı p', mpa(S.p, 3)], ['Son basınç (tam boşalma)', mpa(S.pSon, 2)],
            ['İzotermal (n = 1) / adyabatik (n = 1,4)', `${ondalik(S.pIso / 1e6, 2)} / ${ondalik(S.pAd / 1e6, 2)} MPa`],
            ['Gaz hacmi / tank hacmi', `${ondalik(S.Vg * 1000, 1)} / ${ondalik(S.Vt * 1000, 1)} L`], ['Kalan MMH kütlesi', `${ondalik(S.mSivi, 1)} kg`],
            ['Cidar (türetim, SF 1,5)', `${ondalik(S.tGerek * 1000, 2)} mm → imalat ${ondalik(S.t * 1000, 1)} mm`], ['Kabuk kütlesi (Ti)', `${ondalik(S.mKabuk, 2)} kg`],
          ],
        };
      },
    };
    void kureHacmi; void sonF; void sonB;
    return B;
  },
};
