/* bolum-enjektor.mjs — 4. bölüm: enjektörler. Yedi eleman tipi (eski roket_motor_enjektorler sayfasının TIPLER'i) + tam kafa.
 * Tipler: benzer ikili (ikiz) · karşıt ikili (karsit) · üçlü · pintle · koaksiyel kayma · koaksiyel girdap · duş başlığı · kafa.
 * Sayılar roket_motor_enjektorler/enj-model.mjs hesapla'dan (orifis hızı v = Cd·√(2Δp/ρ), momentum oranı, bileşke açı, girdap koni açısı).
 * URL: ?tip=ikiz|karsit|uclu|pintle|kayma|girdap|dus|kafa  &cift=LOX-LCH4|LOX-RP1|LOX-LH2 (eski sayfayla aynı anahtarlar; ?tur=<sıra> de çalışır). */
import { kurGirdapElemani, kurCarpismali, kurPintle, kurEnjektorKafasi, kurKaymaElemani, kurDusBasligi } from '../roket_3b_ortak/parca/enjektor.mjs';
import * as ENJ from '../roket_motor_enjektorler/enj-model.mjs';
import { ENJ_DONGU } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, zemineOtur } from './ortak.mjs';

const TURLER = ['ikiz', 'karsit', 'uclu', 'pintle', 'kayma', 'girdap', 'dus', 'kafa'];
const ADLAR = ['Benzer ikili', 'Karşıt ikili', 'Üçlü', 'Pintle', 'Kayma koaksiyel', 'Girdaplı', 'Duş', 'Kafa'];
const AD_UZUN = { ikiz: 'Benzer ikili', karsit: 'Karşıt ikili', uclu: 'Üçlü', pintle: 'Pintle', kayma: 'Koaksiyel kayma', girdap: 'Koaksiyel girdap', dus: 'Duş başlığı', kafa: 'Enjektör kafası' };
const CIFTLER = Object.keys(ENJ.CIFTLER);
const D2 = 180 / Math.PI;
const MOM = { ikiz: 1, karsit: 1.5, uclu: 1.5, pintle: 1, kayma: 2, girdap: 2, dus: 1 };      // eski sayfanın varsayılanları
const OZET = {
  ikiz: 'Benzer ikili: iki oksitleyici jeti birbirine, iki yakıt jeti de birbirine çarpar. Her çarpışma kendi yelpaze levhasını açar; oksitleyici ve yakıt levhaları komşu kalır ve damla düzeyinde karışır. Bileşke momentum eksendedir (δ = 0), ama karışım karşıt ikiliden daha zayıftır; dönüş sıvı-sıvı yer değiştirmeye bağlıdır.',
  karsit: 'Karşıt ikili: bir oksitleyici ve bir yakıt jeti eğik deliklerden çıkıp yüzden kısa bir mesafede çarpışır; çarpışma jetleri yelpaze biçimli ince bir levhaya çevirir, levhanın kenarında sıvı bağlar oluşur ve damlalara kırılır. İki jetin momentumu eşit değilse yelpaze güçlü jetin yönüne sapar (δ).',
  uclu: 'Üçlü: ortadaki yakıt jetine iki yandan simetrik oksitleyici jetleri çarpar. Yanal momentumlar birbirini sıfırladığı için yelpaze eksenden sapmaz (δ = 0); karışım ikiliye göre daha düzgündür, delik sayısı daha fazladır.',
  pintle: 'Pintle: merkezdeki pintle\'ın ucundaki delik sıralarından oksitleyici radyal jetler hâlinde çıkar, çevresindeki halka aralıktan eksenel akan yakıt perdesine çarpar. Bileşke akış içi boş bir koni levhası yapar; koni açısı radyal ve eksenel momentum oranından (TMR) gelir. Kısma manşonu halka aralığını daraltarak debiyi düşürür.',
  kayma: 'Koaksiyel kayma: oksitleyici düz bir postun içinden sıvı çekirdek jet olarak çıkar; çevresindeki halkadan yüksek hızlı yakıt (çoğunlukla gaz) akar. Hız farkı jetin yüzeyinde dalgalanma ve sıvı bağlar yaratır; bağlar kopup damlalara dağılır. Karışım hız oranına ve momentum akısı oranı J\'ye bağlıdır.',
  girdap: 'Koaksiyel girdap: oksitleyici teğet girişlerden girdap odasına girer ve dönerek lüleden çıkar; merkezde hava (gaz) çekirdeği kalır, sıvı içi boş bir koni levhası olarak açılır. Yakıt dış kovandaki teğet yarıklardan ikinci, daha dar bir koni yapar. Koni açısı girdap odasının geometrik karakteristiği K\'dan bulunur; lüle geri çekilmesi (recess) iki filmi yüzden önce buluşturur.',
  dus: 'Duş başlığı: paralel, eksenel delikler; oksitleyici ve yakıt dönüşümlü sıralanır. Jetler çarpışmaz; sütunlar Rayleigh kırılmasıyla damla dizilerine ayrılır. Karışım yavaştır ve düşük hız ister; basit ve kararlıdır, atomizasyonu zayıftır.',
  kafa: 'Tam enjektör kafası: LOX kubbesi üstte, yakıt manifoldu çevrede; her eş eksenli elemanın LOX postu (içi boş boru) kubbeden aradaki plakaya, oradan bakır yüz plakasına iner; yakıt postun çevresindeki halka aralıktan çıkar. Yüzlerce eleman eş merkezli halkalara dizilir. Yakıtla soğutulan bölme kanatları (baffle) yüzü sektörlere ayırır ve akustik kipleri söndürür; dış halkada film soğutma delikleri duvarı korur. Ortada ateşleyici portu durur.',
};
const GIRDI0 = (tip, cift, s, d = 0.002) => ({ tip: tip === 'ikiz' ? 'ikiz' : tip, cift, s, d, yariAci: 30 * Math.PI / 180, mom: MOM[tip] ?? 1 });

export default {
  id: 'enjektor', ad: 'Enjektörler',
  ustYazi: 'Bölüm 4 · Atomizasyon ve karışım',
  baslik: 'Enjektörler: jetler, koniler, yelpazeler',
  altBaslik: 'Delik hızı v = C_d·√(2Δp/ρ). Koni açısı girdaptan, yelpaze yönü momentum toplamından.',
  kur({ THREE, M, O }) {
    const q = O?.q ?? new URLSearchParams(typeof location !== 'undefined' ? location.search : '');
    const tipIdx = Math.max(0, TURLER.indexOf(q.get('tip') ?? 'karsit')), ciftIdx = Math.max(0, CIFTLER.indexOf(q.get('cift') ?? 'LOX-RP1'));
    /* seçim kümesi index.html'de 8 düğmelidir (statik); bölüm yalnız adları yazar */
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, 0.15, 0], r: 0.2, guc: 0.18 });
    let secim = tipIdx, kesit = true, cift = CIFTLER[ciftIdx], son = ENJ.hesapla(GIRDI0(TURLER[tipIdx] === 'kafa' ? 'girdap' : TURLER[tipIdx], cift, 0.2));
    const girdapAlfa = ENJ.hesapla(GIRDI0('girdap', CIFTLER[ciftIdx], 0.2)).alfa;
    const kurucular = {
      ikiz: () => kurCarpismali(THREE, M, { cap: 0.06, tur: 'ikiz', gama: 30 * Math.PI / 180, delta: 0 }),
      karsit: () => kurCarpismali(THREE, M, { cap: 0.06, tur: 'ikili', gama: 30 * Math.PI / 180, delta: ENJ.hesapla(GIRDI0('karsit', cift, 0.2)).delta }),
      uclu: () => kurCarpismali(THREE, M, { cap: 0.06, tur: 'uclu', gama: 30 * Math.PI / 180, delta: 0 }),
      pintle: () => kurPintle(THREE, M, { cap: 0.04, teta: ENJ.hesapla(GIRDI0('pintle', cift, 0.2)).koni }),
      kayma: () => kurKaymaElemani(THREE, M, { cap: 0.02 }),
      girdap: () => kurGirdapElemani(THREE, M, { cap: 0.02, alfa: girdapAlfa }),
      dus: () => kurDusBasligi(THREE, M, { cap: 0.04 }),
      kafa: () => kurEnjektorKafasi(THREE, M, { cap: 0.3, alfa: girdapAlfa }),
    };
    const al = (i) => {
      const k = TURLER[i];
      if (!yap[k]) {
        const p = kurucular[k](); grup.add(p); p.userData.kesit(kesit); p.userData.ayarla({ t: 0.5 });
        /* püskürtme aşağı (−Y): parçayı yukarı kaldır, sprey altında yer kalsın */
        zemineOtur(THREE, p, 0.02); p.position.y += p.userData.olcek * (k === 'kafa' ? 0.3 : k === 'ikiz' || k === 'karsit' || k === 'uclu' ? 1.9 : 3.4);
        yap[k] = p;
      }
      return yap[k];
    };
    const etiketler = {
      ikiz: (p, D) => [etiket('LOX deliği çifti (LOX ↔ LOX)', p, [-1.15 * D, 0.2 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`), etiket('Yakıt deliği çifti (yakıt ↔ yakıt)', p, [0.05 * D, 0.2 * D, 0], () => `v ${ondalik(son.vF, 1)} m/s`),
        etiket('Besleme cebi', p, [-0.75 * D, 0.28 * D, 0]), etiket('Çarpışma noktası', p, [-0.95 * D, -0.35 * D, 0], () => 'δ = 0°'), etiket('Yelpaze levhası', p.userData.parcalar.levha, [0.3 * D, -0.7 * D, 0.25 * D]), etiket('Bakır yüz plakası', p, [1.4 * D, 0.09 * D, 0])],
      karsit: (p, D) => [etiket('LOX deliği', p, [-0.2 * D, 0.2 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`), etiket('Yakıt deliği', p, [0.2 * D, 0.2 * D, 0], () => `v ${ondalik(son.vF, 1)} m/s`),
        etiket('Çarpışma noktası', p, [0, -0.35 * D, 0], () => `γ = ${ondalik(30, 0)}°`), etiket('Yelpaze levhası', p.userData.parcalar.levha, [0.35 * D, -0.7 * D, 0.25 * D], () => `δ ${ondalik((son.delta ?? 0) * D2, 1)}°`), etiket('Sıvı bağlar ve damlalar', p.userData.parcalar.fan, [1.0 * D, -1.45 * D, 0.2 * D]), etiket('Bakır yüz plakası', p, [1.4 * D, 0.09 * D, 0])],
      uclu: (p, D) => [etiket('Orta yakıt jeti', p, [0, 0.2 * D, 0], () => `v ${ondalik(son.vF, 1)} m/s`), etiket('İki LOX jeti', p, [0.19 * D, 0.28 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`),
        etiket('Çarpışma noktası', p, [-0.1 * D, -0.35 * D, 0]), etiket('Yelpaze levhası', p.userData.parcalar.levha, [0.35 * D, -0.7 * D, 0.25 * D], () => 'δ = 0° (simetrik)'), etiket('Bakır yüz plakası', p, [-1.4 * D, 0.09 * D, 0])],
      pintle: (p, D) => [etiket('Pintle (içi LOX)', p, [0, 1.6 * D, 0]), etiket('Radyal LOX delikleri', p, [0.5 * D, -0.25 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`), etiket('Kısma manşonu', p.userData.parcalar.manson, [0.7 * D, 0.3 * D, 0]),
        etiket('Yakıt manifoldu', p, [1.6 * D, 0.34 * D, 0]), etiket('Bileşke koni levhası', p.userData.parcalar.levha, [1.5 * D, -1.0 * D, 0], () => `θ ${ondalik((son.koni ?? 0) * D2, 0)}°`)],
      kayma: (p, D) => [etiket('LOX postu (düz)', p, [0.2 * D, 0.95 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`), etiket('Yakıt halkası', p, [0.35 * D, 0.3 * D, 0], () => `v ${ondalik(son.vF, 0)} m/s`),
        etiket('Çekirdek jet', p.userData.parcalar.cekirdek, [0, -0.5 * D, 0]), etiket('Sıyrılan bağlar', p.userData.parcalar.sprey, [0.3 * D, -1.6 * D, 0]), etiket('Yakıt girişi', p, [-1.5 * D, 0.35 * D, 0]), etiket('Yüz plakası', p, [1.2 * D, 0.06 * D, 0])],
      girdap: (p, D) => { const o = p.userData.parcalar.olcu; return [etiket('Girdap odası (hava çekirdeği)', p, [-0.5 * o.rs, 0.95 * D, 0]), etiket('Teğet LOX girişleri', p, [o.rPo * 0.95, o.yO0 + 0.19 * D, 0]), etiket('Geri çekilmiş lüle (recess)', p, [o.rn, o.rec, 0]),
        etiket('Yakıt halka aralığı', p, [-(o.rPo + o.rSi) / 2, 0.3 * D, 0]), etiket('Yakıt teğet yarıkları', p, [o.rSo, 0.41 * D, 0]), etiket('Bakır yüz plakası', p, [1.2 * D, 0.05 * D, 0]), etiket('LOX konisi', p.userData.parcalar.loxLevha, [0.9 * D, -1.6 * D, 0], () => `α ${ondalik((son.alfa ?? 0) * D2, 0)}°`)]; },
      dus: (p, D) => [etiket('LOX delikleri', p, [-0.85 * D, 0.1 * D, 0], () => `v ${ondalik(son.vO, 1)} m/s`), etiket('Yakıt delikleri', p, [-0.5 * D, 0.1 * D, 0], () => `v ${ondalik(son.vF, 1)} m/s`), etiket('Paralel jet sütunları', p.userData.parcalar.sutunlar[2], [0, -0.45 * D, 0]),
        etiket('Rayleigh damla dizisi', p.userData.parcalar.sprey, [0.7 * D, -1.9 * D, 0]), etiket('Bakır yüz plakası', p, [1.0 * D, 0.1 * D, 0]), etiket('LOX cebi', p, [0.85 * D, 0.55 * D, 0])],
      kafa: (p, D) => { const r = D / 2, P = p.userData.parcalar; return [etiket('LOX kubbesi', p, [0.78 * r, 0.6 * r, 0]), etiket('LOX postları (içi boş)', p, [0.3 * r, 0.14 * r, 0], () => `${P.elemanSayisi} eleman`),
        etiket('Yakıt manifoldu', p, [1.12 * r, 0.1 * r, 0]), etiket('Bakır yüz plakası', p, [0.62 * r, 0.025 * r, 0]), etiket('Sprey konileri', P.koniler[0], [0.25 * r, -0.05 * r, 0.55 * r], () => `α ${ondalik((son.alfa ?? 0) * D2, 0)}°`),
        etiket('Soğutmalı bölmeler (baffle)', p, [-0.35 * r, -0.2 * r, 0.61 * r]), etiket('Ateşleyici portu', p, [0, 1.05 * r, 0])]; },
    };
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'Enjektör', get varsayilan() { return tipIdx; }, kesitVar: true, patlatVar: false, sure: ENJ_DONGU, donukT: 2.0,
      k1: { ad: 'Basınç düşüşü Δp/p_c', min: 0.08, max: 0.3, adim: 0.01, deger: 0.2, bicim: v => `${ondalik(v * 100, 0)}%`, duraklatir: false },
      k2: { ad: 'İtki çifti', min: 0, max: CIFTLER.length - 1, adim: 1, deger: ciftIdx, bicim: v => ENJ.CIFTLER[CIFTLER[Math.round(v)]].ad, duraklatir: false },
      isik: { merkez: [0, 0.12, 0], r: 0.25 },
      kaynak: 'Bağıntılar roket_motor_enjektorler/enj-model.mjs: delik hızı v = C<sub>d</sub>√(2Δp/ρ) (C<sub>d</sub> = 0,8 varsayım), çarpışan jetlerde bileşke açı momentum vektör toplamı (fizik.mjs carpismaAcisi), momentum oranı eşit Δp ve C<sub>d</sub>\'de (d<sub>oks</sub>/d<sub>yak</sub>)², girdapta viskoz olmayan en büyük debi çözümü (ders kitabı biçimi; kaynak okunmadı), pintle koni açısı θ = atan(TMR), kayma tipinde momentum akısı oranı J. Oda basıncı ve itki çifti RD-180 / Raptor 2 / RS-25 örnekleri (cevrim.mjs, Wikipedia, erişim 2026-11-13); LOX yoğunluğu NIST WebBook (90 K); RP-1 viskozite ve yüzey gerilimi ders kitabı yaklaşığı. 3B yapı gösterimdir: eleman boyutları okunurluk için büyütülmüş, yalnız oranlar (jet açısı, koni açısı) modelden. Yapı için Wikipedia "RS-25" (ana enjektör koaksiyel, kubbeye kaynaklı), "Rocketdyne F-1" (koaksiyel enjektör denemeleri, enjektör plakası) ve "SpaceX Merlin" (pintle tipi enjektör), erişim 2026-12-05; RS-25 eleman sayısı (≈ 600) ve bölme düzeni bu oturumda doğrulanmadı, kafadaki eleman sayısı halka aralığından türer. <strong>Damla boyutu:</strong> hesaplanan bir korelasyon yoktur; ekrandaki damla çapları Rosin-Rammler dağılımından (Q = 1 − exp(−(D/X)<sup>q</sup>), q = 2,5 VARSAYIM; Sauter ortalama çapı D<sub>32</sub> = X/Γ(1 − 1/q), sayı ağırlıklı kesik örnek) yalnız çap çeşitliliğini göstermek için çekilir. Levha → bağ → damla kırılması GÖSTERİMDİR. Erişim 2026-12-05.',
      secimDegisti(i) { secim = i; for (const [k, p] of Object.entries(yap)) p.visible = k === TURLER[i]; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const p of Object.values(yap)) p.userData.kesit(b); },
      cekim(i) { const p = al(i), k = TURLER[i]; return cerceve(THREE, p, { yon: k === 'kafa' ? [0.62, 0.1, 1] : [0.45, 0.25, 1], pay: k === 'kafa' ? 0.92 : 1.25, sagPay: 0.12, kaydir: [0, k === 'kafa' ? -0.02 : -0.45, 0] }); },
      etiketler(i) { const p = al(i); return etiketler[TURLER[i]](p, p.userData.olcek); },
      guncelle(t, ui) {
        const k = TURLER[secim], p = al(secim), s = ui.k1 ?? 0.2;
        cift = CIFTLER[Math.max(0, Math.min(CIFTLER.length - 1, Math.round(ui.k2 ?? ciftIdx)))];
        son = ENJ.hesapla(GIRDI0(k === 'kafa' ? 'girdap' : k, cift, s));
        const hiz = Math.sqrt(s / 0.2);           // görsel hız ∝ √Δp (delik hızı)
        if (k === 'karsit') p.userData.ayarla({ t, akis: 1, hiz: 1.1 * hiz, delta: son.delta });
        else if (k === 'ikiz' || k === 'uclu') p.userData.ayarla({ t, akis: 1, hiz: 1.1 * hiz, delta: 0 });
        else if (k === 'pintle') p.userData.ayarla({ t, akis: 1, hiz: 0.8 * hiz, teta: son.koni });
        else p.userData.ayarla({ t, akis: 1, hiz: 0.9 * hiz });
        const say = [['Δp / p_c', `${ondalik(s * 100, 0)}%`], ['Δp', `${ondalik(son.dp / 1e6, 2)} MPa`], ['İtki çifti', `${son.C.ad} · O/F ${ondalik(son.C.MR, 2)}`],
          [k === 'girdap' || k === 'kafa' ? 'LOX girdap hızı' : 'LOX orifis hızı', `${ondalik(son.vO, 1)} m/s`], ['Yakıt hızı', `${ondalik(son.vF, 1)} m/s`]];
        if (k === 'girdap' || k === 'kafa') say.push(['LOX koni yarım açısı α', `${ondalik(son.alfa * D2, 1)}°`], ['Doluluk φ (hava çekirdeği)', ondalik(son.phi, 3)], ['Geometrik karakteristik K', ondalik(son.K, 2)]);
        if (k === 'karsit') say.push(['Momentum oranı (LOX/yakıt)', ondalik(son.momOrani, 2)], ['Bileşke sapması δ', `${ondalik(son.delta * D2, 2)}°`]);
        if (k === 'ikiz') say.push(['Bileşke sapması δ', `${ondalik(son.delta * D2, 2)}° (simetrik)`], ['Eksenel momentum kaybı 1 − cos γ', ondalik(son.momKaybi, 3)]);
        if (k === 'uclu') say.push(['Momentum oranı (2 LOX / yakıt)', ondalik(son.momOrani, 2)], ['Bileşke sapması δ', '0° (simetrik)']);
        if (k === 'pintle') say.push(['TMR', ondalik(son.TMR, 2)], ['Koni yarım açısı θ = atan(TMR)', `${ondalik(son.koni * D2, 1)}°`]);
        if (k === 'kayma') say.push(['Hız oranı (yakıt/LOX)', ondalik(son.hizOrani, 1)], ['Momentum akısı oranı J', ondalik(son.J, 2)]);
        if (k !== 'kafa' && k !== 'pintle') say.push(['Temsilî motor için eleman sayısı', String(son.n)]);
        say.push(['Debi duyarlılığı d ln ṁ / d ln p_c', ondalik(-1 / (2 * s), 2)]);
        return { ad: `${AD_UZUN[k]}${k === 'kafa' ? '' : ' enjektör elemanı'}`, ozet: OZET[k], sayilar: say };
      },
    };
    return B;
  },
};
