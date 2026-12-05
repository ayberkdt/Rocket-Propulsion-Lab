/* bolumler.mjs — bölüm sırası (üst gezinti ile aynı, ≤ 7). Modüller ilk ziyarette yüklenir: ilk açılışta yalnız o bölümün
 * parça kütüphanesi dosyaları iner (hazır olma süresi). */
export const BOLUMLER = [
  { id: 'merlin', yukle: () => import('./bolum-merlin.mjs') },
  { id: 'raptor', yukle: () => import('./bolum-raptor.mjs') },
  { id: 'rejeneratif', yukle: () => import('./bolum-rejeneratif.mjs') },
  { id: 'cevrim', yukle: () => import('./bolum-cevrim.mjs') },
  { id: 'karsilastirma', yukle: () => import('./bolum-karsilastirma.mjs') },
];
