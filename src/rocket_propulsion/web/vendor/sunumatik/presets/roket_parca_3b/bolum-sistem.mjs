/* bolum-sistem.mjs — 1. bölüm: sistem mimarisi. motorTopla (gg / kademeli / genleştirici), başlatma dizisi, plüm. */
import { motorTopla } from '../roket_3b_ortak/parca/motor.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { sistemSayilari, SISTEM } from './model.mjs';
import { sigdirSerbest, kutuKoseleri } from './sigdir-serbest.mjs';
import { cerceve, isiklar, etiket, ondalik, mpa, kgs, zemineOtur } from './ortak.mjs';

const CEVRIMLER = ['gg', 'kademeli', 'genlestirici'];
const ADLAR = ['Gaz jeneratörlü', 'Kademeli yanma', 'Genleştirici', 'Hatlar ve donanım', 'Oda ve soğutma'];
const CI = [0, 1, 2, 0, 0];   // seçenek → çevrim (4. ve 5. seçenek gaz jeneratörlü motorun yakın çekimleri)
const OZET = {
  gg: 'Açık çevrim. Küçük bir gaz jeneratörü itkilerin yüzde birkaçını yakıtça zengin yakar; sıcak gaz türbini döndürür, sonra dışarı atılır. Şema genel iki turbopompalı düzendir; örnek motor F-1\'de tek türbin ayrı yakıt ve oksijen pompalarını döndürür, türbin egzozu lüle uzantısına film soğutması olarak verilir. Pompalar LOX\'u ana oksitleyici vanasından enjektör kubbesine, yakıtı ana yakıt vanasından önce soğutma ceketine, sonra enjektöre basar.',
  kademeli: 'Kapalı çevrim. Ön yakıcı, oksitleyicinin tamamını az yakıtla yakar; türbinden çıkan oksijence zengin sıcak gaz atılmaz, ana enjektöre gider. Hiçbir itki boşa atılmadığı için oda basıncı ve özgül itki yüksektir; bedeli çok yüksek pompa basıncıdır.',
  donanim: 'Aynı gaz jeneratörlü motorun hat donanımı: boru kelepçeleri (yastıklı, kulaklı), kaynaklı ve flanşlı ekler, B-somunlu AN rakorlar, kablo demetleri ve bağlantı kutusu, türbopompa braketleri. Hat donanımı hepsi gösterimdir (genel mühendislik uygulaması; belirli bir motorun çizimi değildir); amaç boruların gerçek bir motordaki gibi tutturulduğunu göstermektir. Çalıştırınca vanalar açılır, akış çizgileri hatlarda ilerler.',
  oda: 'Aynı motorun yanma odası, kesitte: enjektör kafası ve ateşleyici portu, bakır alaşımlı iç gömlek ve frezeli soğutma kanalları, soğutucu giriş manifoldu, nikel kapama dış ceket ve lüle uzantısı. Soğutucu yakıt (RP-1), kanallarda karşı akışla ısıyı alır ve enjektöre döner. Kesit kapatılırsa dış yüzeyler görünür.',
  genlestirici: 'Kapalı çevrim, ön yakıcı yok. Yakıt (LH₂) soğutma ceketinde ısınıp gazlaşır, bu gaz türbinleri döndürür ve enjektöre gider. Türbin gücü ceketten alınabilen ısıyla sınırlı olduğundan bu çevrim orta itkili üst kademe motorlarında kullanılır.',
};
const YAKIT_PLUM = { gg: 'kerolox', kademeli: 'kerolox', genlestirici: 'hidrolox' };

export default {
  id: 'sistem', ad: 'Sistem',
  ustYazi: 'Bölüm 1 · Sistem mimarisi',
  baslik: 'Motorun çalışması: vanalar, pompalar ve ateşleme',
  altBaslik: 'Çalıştır: helyum arındırması, LOX öncülüğü, GG ateşlemesi, pompaların hızlanması, oda ateşlemesi, ana kademe.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), H = 1.6, yap = {}, plum = {};
    isiklar(THREE, grup, { merkez: [0, 0.9, 0], r: 1.2, guc: 0.2 });   // zayıf dolgu: bakır gömlek içinde yansıması alev sanılıyordu
    let secim = 0, kesit = true, son = null;
    const al = (i) => {
      const k = CEVRIMLER[CI[i]];
      if (!yap[k]) {
        const m = motorTopla(THREE, M, { cevrim: k, olcek: H }); grup.add(m); m.userData.kesit(kesit);
        m.userData.ayarla({ t: 0 }); zemineOtur(THREE, m, 0.02 + 0.55 * H); m.updateMatrixWorld(true); yap[k] = m;
        const P = m.userData.parcalar.oda.userData.parcalar, re = P.re;
        const pl = plumKur(THREE, { re, uzunluk: 0.5 * H, yakit: YAKIT_PLUM[k], parlak: 0.16 });
        const cik = new THREE.Vector3(...m.userData.baglanti.cikis); m.localToWorld(cik); grup.worldToLocal(cik);
        pl.mesh.position.copy(cik); pl.mesh.userData.akis = true; grup.add(pl.mesh);
        /* plüm ışıması uzantının tüplü iç yüzünü aydınlatır (gösterim; şiddet oda basıncıyla) */
        const pI = new THREE.PointLight(0xffb070, 0, re * 7, 2); pI.position.copy(cik).add(new THREE.Vector3(0, 0.6 * re, 0)); pI.userData.source = 'plüm ışıması (lüle iç yüzü; gösterim)'; grup.add(pI);
        plum[k] = { pl, re, pI };
      }
      return yap[k];
    };
    /* ad ile bulunan nesnenin dünya kutusu merkezi çapa olur (kelepçe, kablo demeti, kaynaklı ek gibi çok parçalı donanım) */
    const bul = (kok, ad, n = 0) => { const r = []; kok.traverse(o => { if (o.name === ad) r.push(o); }); return r[Math.min(n, r.length - 1)] ?? kok; };
    const kutu = new THREE.Box3();
    const adli = (ad, alt, kok, nesneAd, n = 0) => { let o = null; return { ad, alt, nokta: (v) => { o ??= bul(kok, nesneAd, n); kutu.setFromObject(o).getCenter(v); return v; } }; };
    const donanimEtiketleri = (m, P, sd) => [
      adli('Kablo demeti', null, m, 'kablo demeti', 0), adli('Bağlantı kutusu', null, m, 'bağlantı kutusu'), adli('Turbopompa braketi', null, m, 'braket dikmesi'),
      adli('Boru kelepçesi', () => 'yastık, kulak, cıvata', m, 'yastık', 2), adli('LOX besleme hattı', null, m, 'LOX besleme hattı'),
      etiket('Ana oksitleyici vanası', P.mov, [0, 0, 0], () => `açıklık %${ondalik((sd()?.mov ?? 0) * 100, 0)}`),
    ];
    const odaEtiketleri = (m, P) => [
      etiket('Enjektör kafası', P.enj, [0, 0.05 * H, 0]), adli('Ateşleyici portu', null, m, 'ateşleyici portu'), adli('Bakır alaşımlı iç gömlek (kanallı)', null, m, 'iç gömlek (bakır alaşım)'),
      adli('Yakıt giriş manifoldu', null, m, 'yakıt giriş manifoldu'), adli('Nikel kapama (dış ceket)', null, m, 'nikel kapama'), adli('Lüle uzantısı', null, m, 'lüle uzantısı'), adli('Oda flanşı', null, m, 'oda flanşı'),
    ];
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Çevrim ve görünüm', varsayilan: 0, kesitVar: true, patlatVar: false, sure: 0, donukT: SISTEM.donukT,
      dizi: { bitis: SISTEM.bitis }, k1: null, k2: null,
      isik: { merkez: [0, 0.9, 0], r: 1.4 },
      kaynak: 'Motor verisi roket_motor_ortak/cevrim.mjs: F-1 (gaz jeneratörlü; Wikipedia "Rocketdyne F-1"), RD-180 (oksijence zengin kademeli yanma; Wikipedia "RD-180"), Vinci (genleştirici; Wikipedia "Vinci (rocket engine)"), erişim 2026-11-13; bu sayfada 2026-12-04\'te yeniden kullanıldı. Pompa ve türbin gücü cevrimCoz güç dengesi (fizik.mjs pompaIsi / turbinIsi); başlatma sırasında P ∝ devir³ (benzerlik, varsayım). Montaj GÖSTERİMDİR: bütün çevrimler aynı ölçekte çizilir (gerçek motorlar arasında boyut farkı büyüktür), iki ayrı turbopompa J-2 / RS-68 düzenidir. Başlatma zamanları roket_3b_ortak/parca/yasa.mjs BASLATMA, gösterim (gerçek motorlarda süreler ve sıra motordan motora değişir). TEA-TEB yeşili craft_blocks/ignition-model.mjs yesilPay. Plüm roket_3b_ortak/plum.mjs (deniz seviyesi, ε = 14 geometrisiyle).',
      secimDegisti(i) { secim = i; for (const [k, m] of Object.entries(yap)) { m.visible = k === CEVRIMLER[CI[i]]; plum[k].pl.mesh.visible = m.visible; } al(i).visible = true; plum[CEVRIMLER[CI[i]]].pl.mesh.visible = true; },
      kesitAyarla(b) { kesit = b; for (const m of Object.values(yap)) m.userData.kesit(b); },
      cekim(i) {
        const m = al(i);
        if (i >= 3) {
          const c = cerceve(THREE, m, { yon: [0.55, 0.2, 1], pay: 1 }), k = c.kutu, h = k.max.y - k.min.y;
          const odak = i === 3 ? new THREE.Box3(new THREE.Vector3(k.min.x, k.min.y + 0.4 * h, k.min.z), k.max.clone()) : new THREE.Box3(k.min.clone(), new THREE.Vector3(k.max.x, k.min.y + 0.72 * h, k.max.z));
          const g = sigdirSerbest(THREE, { P: kutuKoseleri(THREE, odak), yon: [0.55, 0.2, 1], merkez: odak.getCenter(new THREE.Vector3()), yanPay: 0.24 });
          if (g) return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), merkez: c.merkez, r: c.r, kutu: odak };
        }
        if (i === 3) return cerceve(THREE, m, { yon: [0.55, 0.2, 1], pay: 0.62, sagPay: 0.4, kaydir: [0, 0.18, 0] });
        if (i === 4) return cerceve(THREE, m, { yon: [0.5, 0.12, 1], pay: 0.66, sagPay: 0.4, kaydir: [0, -0.22, 0] });
        return cerceve(THREE, m, { yon: [0.55, 0.18, 1], pay: 0.92, sagPay: 0.42, kaydir: [0, -0.06, 0] });
      },   // motor büyük: besleme hatları üst kenardan çıkar, başlık bloğunun sağında kalır
      etiketler(i) {
        const m = al(i), P = m.userData.parcalar, sd = () => son?.d;
        if (i >= 3) return i === 3 ? donanimEtiketleri(m, P, sd) : odaEtiketleri(m, P);
        const L = [
          etiket('Gimbal yatağı', P.gim, [0, 0.1 * H * 0.1, 0]),
          etiket('Ana oksitleyici vanası', P.mov, [0, 0, 0], () => `açıklık %${ondalik((sd()?.mov ?? 0) * 100, 0)}`),
          etiket('Ana yakıt vanası', P.mfv, [0, 0, 0], () => `açıklık %${ondalik((sd()?.mfv ?? 0) * 100, 0)}`),
          etiket('Turbopompalar', P.tpYak, [0, 0, 0], () => `devir %${ondalik((sd()?.devir ?? 0) * 100, 0)}`),
          etiket('Enjektör kafası', P.enj, [0, 0.05 * H, 0]),
          etiket('İtki odası ve lüle', P.oda, [P.oda.userData.parcalar.re * 0.7, -P.oda.userData.parcalar.L * 0.7, 0], () => `p_c ${mpa(son?.pc ?? 0, 1)}`),
        ];
        if (P.gg) L.push(etiket(CEVRIMLER[CI[i]] === 'gg' ? 'Gaz jeneratörü' : 'Ön yakıcı', P.gg, [0, 0, 0], () => (sd()?.gg ?? 0) > 0.05 ? 'yanıyor' : 'sönük'));
        return L;
      },
      guncelle(t, ui) {
        const k = CEVRIMLER[CI[secim]], m = al(secim);
        const d = m.userData.ayarla({ t }); son = sistemSayilari(t, k); son.d = d;
        const C = son.C, { pl, re, pI } = plum[k];
        if (d.oda > 0.02) { const pd = plumDurumu({ g: 1.2, eps: 14, pc: Math.max(0.3e6, son.pc), pa: 101325, re }); pl.guncelle(pd, { zaman: t, gaz: d.oda }); pl.mesh.visible = true; } else pl.mesh.visible = false;
        for (const [kk, v] of Object.entries(plum)) v.pI.intensity = kk === k ? 2.2 * re * re * Math.max(0, d.oda) : 0;
        void ui;
        const olay = d.olaylar.filter(o => o.basladi).at(-1);
        return {
          ad: secim >= 3 ? ADLAR[secim] : `${ADLAR[secim]} çevrim · örnek ${C.motor.ad}`, ozet: secim === 3 ? OZET.donanim : secim === 4 ? OZET.oda : OZET[k],
          sayilar: [
            ['Örnek motor', `${C.motor.ad} · ${C.motor.oks}/${C.motor.yak}`], ['Tasarım oda basıncı', mpa(C.pc, 1)],
            ['Anlık oda basıncı', mpa(son.pc, 2)], ['Toplam debi (anlık)', kgs(son.mOda, 0)],
            ['Pompa gücü (anlık)', `${ondalik(son.Ppompa / 1e6, 1)} MW`], ['Türbin gücü (anlık)', `${ondalik(son.Pturbin / 1e6, 1)} MW`],
            ...(k === 'gg' ? [['GG debi kesri (tasarım)', `${ondalik(son.ggKesri * 100, 1)}%`]] : []),
            ['Dizi zamanı', `${ondalik(t, 1)} s`],
          ],
          faz: `${ondalik(t, 1)} s · ${olay ? olay.ad : 'Hazır: Çalıştır düğmesi başlatma dizisini oynatır'}`,
        };
      },
    };
    return B;
  },
};
