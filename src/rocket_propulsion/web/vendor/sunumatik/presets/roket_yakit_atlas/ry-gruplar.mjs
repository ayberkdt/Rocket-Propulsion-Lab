/* ry-gruplar.mjs — roket yakıtı sahnelerinin İKİ birleşik sayfası (2026-11-16).
   Önce sekiz ayrı sayfaydı (atlas, kriyojenik, hipergolik, tek yakıtlı, tane, hibrit/elektrik, nükleer termal, plüm);
   kabukları aynıydı (ry-sayfa.mjs), yalnız başlık ve sahne listesi değişiyordu. Şimdi:
     SIVI  → roket_yakit_atlas/index.html  (Sıvı roket yakıtları: atlas, kriyojenik, hipergolik, tek yakıtlı)
     ITKI  → roket_yakit_tane/index.html   (İtki türleri ve egzoz plümü: katı, hibrit/elektrik, nükleer, plüm)

   Üç düzey: KISIM (eski sayfa; sağ sütunun üstünde, #kisimNav) → BÖLÜM ve SAHNE (eski sayfanın kendi şeridi, aynen).
   Neden üç düzey: iki düzeye düzleştirilince bölüm başına 7 sahne çıktı, şerit 1024 px'de üç satıra kırıldı, tuval
   49–113 px kısaldı ve altı sahnede yazı çakışması doğdu (tuval fillText kutusu ölçümü, eski sayfayla aynı boyda
   karşılaştırma, 2026-11-16). Eski şerit aynen kalınca tuval eski boyundadır; kısım satırı panelin üstündedir.

   Sahne modülleri eski klasörlerinde durur (veri yolları import.meta.url'ye göre). Önek: URL kimliği `${onek}-${yerel}`;
   ev sahibi kısmın öneki yok (eski adresler aynen çalışır). Eski sayfalar <meta name="sunumatik-yonlendirme"> ile buraya
   yönlenir (YONLENDIRME tablosu, validate-roket-yakit E7–E8 sınar). Kısım ≤ 7, kısım başına bölüm ≤ 7, bölüm başına
   sahne ≤ 5 (ux-yasalari Hick/Miller; bölüm/sahne adları eski sayfalardakiyle aynı). */

export const SIVI = [
  { id: 'atlas', ad: 'Atlas', dizin: 'roket_yakit_atlas', modul: () => import('./atlas-sahneler.mjs'), bolumler: [
    { id: 'atlas', ad: 'Atlas', sahneler: [['kart', 'On yakıt'], ['elleclik', 'Depolama ve güvenlik']] },
    { id: 'of', ad: 'Karışım oranı', sahneler: [['isp-of', 'Isp ve O/F'], ['tc-m', 'Sıcaklık ve molekül kütlesi']] },
    { id: 'yogunluk', ad: 'Yoğunluk', sahneler: [['yogunluk-isp', 'Yoğunluk–Isp'], ['tank', 'Aynı tank, farklı Δv'], ['yesil', 'Aynı tank: yeşil tek yakıtlılar']] },
  ] },
  { id: 'kriyo', onek: 'kriyo', ad: 'Kriyojenik', dizin: 'roket_yakit_kriyojenik', modul: () => import('../roket_yakit_kriyojenik/kriyo-sahneler.mjs'), bolumler: [
    { id: 'tank', ad: 'Tank', sahneler: [['tank', 'Tank kesiti'], ['perde', 'Ortak perde ve boyut']] },
    { id: 'doyma', ad: 'Doyma', sahneler: [['doyma', 'Doyma eğrileri']] },
    { id: 'kayip', ad: 'Kaynama kaybı', sahneler: [['kaynama', 'Isı sızıntısı ve kare–küp'], ['basinc', 'Kendi kendine basınçlanma'], ['sifir', 'Sıfır kaynama']] },
    { id: 'yukleme', ad: 'Yükleme', sahneler: [['yukleme', 'Ön soğutma ve tamamlama']] },
  ] },
  { id: 'hip', onek: 'hip', ad: 'Hipergolik', dizin: 'roket_yakit_hipergolik', modul: () => import('../roket_yakit_hipergolik/hip-sahneler.mjs'), bolumler: [
    { id: 'tutusma', ad: 'Tutuşma', sahneler: [['tutusma', 'Temasla tutuşma']] },
    { id: 'sistem', ad: 'Sistem', sahneler: [['besleme', 'Basınç beslemeli sistem'], ['depolama', 'Depolanabilirlik ve bedeli']] },
  ] },
  { id: 'tek', onek: 'tek', ad: 'Tek yakıtlı', dizin: 'roket_yakit_tek_yakit', modul: () => import('../roket_yakit_tek_yakit/tek-sahneler.mjs'), bolumler: [
    { id: 'itici', ad: 'İtici', sahneler: [['kesit', 'Kesit ve yatak profili'], ['ayrisma', 'Ayrışma kesri x'], ['peroksit', 'Peroksit ve yeşiller']] },
    { id: 'sistem', ad: 'Sistem', sahneler: [['blowdown', 'Blowdown'], ['darbe', 'Darbe ve itki biti']] },
  ] },
];

export const ITKI = [
  { id: 'tane', ad: 'Katı tane', dizin: 'roket_yakit_tane', modul: () => import('../roket_yakit_tane/tane-sahneler.mjs'), bolumler: [
    { id: 'galeri', ad: 'Tane şekilleri', sahneler: [['galeri', 'Altı tane']] },
    { id: 'yanma', ad: 'İtki eğrisi', sahneler: [['yanma', 'Ab → pc → F'], ['saint-robert', 'Saint-Robert ve kararlılık']] },
    { id: 'bates', ad: 'Doğrulama', sahneler: [['bates', 'BATES kapalı biçim']] },
  ] },
  { id: 'he', onek: 'he', ad: 'Hibrit ve elektrikli', dizin: 'roket_yakit_hibrit_elektrik', modul: () => import('../roket_yakit_hibrit_elektrik/he-sahneler.mjs'), bolumler: [
    { id: 'hibrit', ad: 'Hibrit', sahneler: [['hibrit', 'Gerileme ve O/F kayması']] },
    { id: 'elektrik', ad: 'Elektrikli itki', sahneler: [['iyon', 'Izgaralı iyon'], ['hall', 'Hall itici'], ['guc', 'Güç, itki ve Isp']] },
  ] },
  { id: 'nt', onek: 'nt', ad: 'Nükleer termal', dizin: 'roket_yakit_nukleer_termal', modul: () => import('../roket_yakit_nukleer_termal/nt-sahneler.mjs'), bolumler: [
    { id: 'motor', ad: 'Motor', sahneler: [['kesit', 'Boyuna kesit ve akış'], ['cekirdek', 'Çekirdek ve tamburlar'], ['eksenel', 'Eksenel sıcaklık']] },
    { id: 'basarim', ad: 'Başarım', sahneler: [['isp', 'Isp ve itici gaz'], ['gorev', 'Program ve görev']] },
  ] },
  { id: 'plum', onek: 'plum', ad: 'Egzoz plümü', dizin: 'roket_yakit_plum', modul: () => import('../roket_yakit_plum/plum-sahneler.mjs'), bolumler: [
    { id: 'irtifa', ad: 'İrtifa', sahneler: [['irtifa', 'Genişleme ve irtifa']] },
    { id: 'sok', ad: 'Şok yapısı', sahneler: [['sok', 'Mach diski ve hücreler']] },
    { id: 'renk', ad: 'Renk', sahneler: [['renkler', 'Yakıta göre renk'], ['art-yanma', 'Art yanma']] },
  ] },
];

/** Kısmın bütün sahne kimlikleri (yerel, sırayla). */
export const kisimSahneleri = (k) => k.bolumler.flatMap((b) => b.sahneler.map(([s]) => s));

/* Ev sahibi sayfa içindeki eski kimlikler (ör. atlasın kaldırılan "hidrazin" sahnesi tek yakıtlı kısmındaki kopyasına). */
export const TAKMA = { hidrazin: 'tek-ayrisma' };

/* Eski sayfa → ev sahibi + önek: yönlendirme sayfaları bu tabloyla yazıldı, validate-roket-yakit karşılaştırır. */
export const YONLENDIRME = Object.fromEntries([['roket_yakit_atlas', SIVI], ['roket_yakit_tane', ITKI]].flatMap(([ev, g]) =>
  g.filter((k) => k.dizin !== ev).map((k) => { const S = kisimSahneleri(k); return [k.dizin, { ev, onek: k.onek, ilk: S[0], sahneler: S }]; })));
