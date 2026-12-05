/* bolum-atesleme.mjs — 6. bölüm: ateşleme. TEA-TEB kartuşu, torç ateşleyici, gaz jeneratörü (yeşil bor alevi). */
import { kurAtesleyici, kurGazJeneratoru } from '../roket_3b_ortak/parca/yanma.mjs';
import { yesilPay, ignitorFlasi } from '../craft_blocks/ignition-model.mjs';
import { atesZamani, ATES_DONGU } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, zemineOtur } from './ortak.mjs';

const TURLER = ['teateb', 'torc', 'gg'];
const ADLAR = ['TEA-TEB kartuşu', 'Torç ateşleyici', 'GG ateşlemesi'];
const OZET = {
  teateb: 'Trietilalüminyum ve trietilboran karışımı (TEA-TEB) havayla ya da oksijenle temas eder etmez kendiliğinden tutuşur. Kartuş iki patlama diyaframı arasında bu sıvıyı taşır; ateşleme anında yakıt basıncı diyaframları patlatır ve sıvı enjektöre itilir. Bor yanmasının parlak yeşili alevin ilk anını boyar. Kartuş başına tek ateşleme yapılır; yeniden ateşleme için ikinci kartuş gerekir.',
  torc: 'Küçük bir yanma odası: buji kıvılcımı az miktarda oksijen ve yakıtı tutuşturur, torç tüpünden çıkan sıcak jet ana enjektörün ortasından odaya girer ve ana itkileri tutuşturur. Kıvılcım ve vanalar çalıştıkça tekrar tekrar ateşlenebilir.',
  gg: 'Gaz jeneratörü de bir yanma odasıdır ve kendi ateşleyicisi vardır. Burada TEA-TEB jeti GG odasına girer: önce yeşil bir flaş, ardından yakıtça zengin, koyu turuncu GG alevi. GG gazı turbopompayı döndürmeye başlar; ana oda ateşlemesi bundan sonra gelir.',
};

export default {
  id: 'atesleme', ad: 'Ateşleme',
  ustYazi: 'Bölüm 6 · Ateşleme',
  baslik: 'Ateşleme: kıvılcım, piroforik sıvı, yeşil flaş',
  altBaslik: 'TEA-TEB oksijenle temasta kendiliğinden tutuşur; bor yanması alevi kısa süre yeşile boyar.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, 0.1, 0], r: 0.15, guc: 0.6 });
    let secim = 0, kesit = true, son = { ates: -1, yesil: 0, flas: 0 };
    const kurucular = { teateb: () => kurAtesleyici(THREE, M, { cap: 0.03, tur: 'teateb' }), torc: () => kurAtesleyici(THREE, M, { cap: 0.03, tur: 'torc' }), gg: () => kurGazJeneratoru(THREE, M, { cap: 0.08 }) };
    const al = (i) => {
      const k = TURLER[i];
      if (!yap[k]) { const p = kurucular[k](); grup.add(p); p.userData.kesit(kesit); p.userData.ayarla({}); zemineOtur(THREE, p, 0.02); if (k !== 'gg') p.position.y += 0.06; yap[k] = p; }
      return yap[k];
    };
    const etiketler = {
      teateb: (p, D) => [etiket('Kartuş gövdesi', p, [0.5 * D, 1.6 * D, 0]), etiket('TEA-TEB (piroforik sıvı)', p, [0, 1.2 * D, -0.01 * D], () => son.ates < 0 ? 'dolu' : son.ates < 0.3 ? 'azotla itiliyor' : 'boşaldı'), etiket('Patlama diyaframları', p, [0.24 * D, 2.28 * D, 0], () => son.ates < 0 ? 'sağlam' : 'patladı'),
        etiket('Azot itme hattı ve çek valf', p, [0.9 * D, 3.2 * D, 0]), etiket('Çıkış hattı', p, [0.15 * D, -0.6 * D, 0]), etiket('Yeşil jet', p.userData.parcalar.jet, [0, -1.0 * D, 0], () => `yeşil payı %${ondalik(son.yesil * 100, 0)}`)],
      torc: (p, D) => [etiket('Buji', p, [0, 1.9 * D, 0]), etiket('Küçük yanma odası', p, [0.3 * D, 0.55 * D, 0]), etiket('GOX girişi', p, [0.95 * D, 0.55 * D, 0]), etiket('Yakıt girişi', p, [-0.95 * D, 0.75 * D, 0]),
        etiket('Torç tüpü', p, [0.16 * D, -0.5 * D, 0]), etiket('Torç jeti', p.userData.parcalar.jet, [0, -1.0 * D, 0], () => son.ates >= 0 && son.ates < 4 ? 'yanıyor' : 'kapalı')],
      gg: (p, D) => [etiket('GG kubbesi', p, [0.3 * D, 0.45 * D, 0]), etiket('Eleman plakası', p, [0.35 * D, 0.03 * D, 0]), etiket('GG odası', p, [0.55 * D, -1.2 * D, 0]),
        etiket('Ateşleyici bossu', p, [0, -0.28 * D, -0.6 * D]), etiket('GG alevi', p.userData.parcalar.alev, [0, -1.0 * D, 0], () => son.yesil > 0.05 ? 'yeşil flaş' : son.ates > 0.05 ? 'yakıtça zengin' : 'sönük'), etiket('Çıkış dirseği → türbin', p, [1.1 * D, -2.9 * D, 0])],
    };
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Ateşleyici', varsayilan: 0, kesitVar: true, patlatVar: false, sure: ATES_DONGU, donukT: 1.06,
      k1: null, k2: null,
      isik: { merkez: [0, 0.1, 0], r: 0.25 },
      kaynak: 'TEA-TEB yeşil payının zamanlaması ve ateşleyici flaş zarfı craft_blocks/ignition-model.mjs (yesilPay: 20 ms yükseliş, 0,12 s plato, 0,10 s sönüm; ignitorFlasi) — o dosyadaki notlara göre illüstratif, ölçülmüş ışınım değildir. TEA-TEB\'nin piroforik olması ve bor yeşili Merlin / F-1 ateşleme düzenlerinden bilinen genel olgudur; bu oturumda birincil kaynaktan okunmadı. Kartuş, torç ve GG yapıları GÖSTERİMDİR. Döngü 6 s (gösterim), alev zamanlaması sayfada yavaşlatılmadı.',
      secimDegisti(i) { secim = i; for (const [k, p] of Object.entries(yap)) p.visible = k === TURLER[i]; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const p of Object.values(yap)) p.userData.kesit(b); },
      cekim(i) { const p = al(i); return cerceve(THREE, p, { yon: [0.5, 0.25, 1], pay: i === 2 ? 1.0 : 1.35, sagPay: 0.12, kaydir: [0, -0.1, 0] }); },
      etiketler(i) { const p = al(i); return etiketler[TURLER[i]](p, p.userData.olcek); },
      guncelle(t) {
        const k = TURLER[secim], p = al(secim), a = atesZamani(t);
        const yesil = k === 'torc' ? 0 : yesilPay(a, 'tea-teb'), flas = ignitorFlasi(a);
        son = { ates: a, yesil, flas };
        if (k === 'gg') p.userData.ayarla({ yanma: a < 0 ? 0 : Math.min(1, a / 0.4) * (a < 4.2 ? 1 : 0), yesil, t });
        else p.userData.ayarla({ ates: a < 4.2 ? a : -1, t, yesil, flas, yanma: k === 'teateb' ? (a >= 0 && a < 0.6 ? Math.max(yesil, flas, 0.35 * (1 - a / 0.6)) : 0) : null });
        return {
          ad: ADLAR[secim], ozet: OZET[k],
          sayilar: [
            ['Ateşlemeden beri', a < 0 ? `${ondalik(-a, 2)} s sonra` : `${ondalik(a, 2)} s`],
            ['Yeşil (bor) payı', `${ondalik(yesil * 100, 0)}%`], ['Ateşleyici flaşı (zarf)', `${ondalik(flas * 100, 0)}%`],
            ['Yeniden ateşleme', k === 'torc' ? 'var (kıvılcım + vanalar)' : k === 'teateb' ? 'kartuş başına bir' : 'ateşleyiciye bağlı'],
          ],
          faz: a < 0 ? 'Hazır: arındırma tamam, ateşleme bekleniyor' : yesil > 0.05 ? 'Yeşil flaş: TEA-TEB oksijenle temas etti' : a < 4.2 ? 'Yanma sürüyor' : 'Kapatma',
        };
      },
    };
    return B;
  },
};
