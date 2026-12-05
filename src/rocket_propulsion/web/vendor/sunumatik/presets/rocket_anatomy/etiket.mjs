/* ROKET ANATOMİSİ — kılavuz çizgili etiket yerleşimi (saf; DOM ölçüsü çağırandan gelir).
 *
 *   yerlestir(capalar, { mod, W, H, pay, satirUst, satirAlt, bosluk })
 *     capalar: [{ id, x, y, w, h, taraf? }]  x, y = parçanın ekrandaki çapa noktası; w, h = ölçülmüş etiket kutusu
 *     mod 'satir' : etiketler üst ve alt bantta (çapa ekranın üst yarısındaysa üstte); bant içinde soldan sağa sıralı,
 *                   sol kenar çapanın x'inde istenir, çakışırsa sağa itilir, taşarsa sağdan geri itilir
 *     mod 'sutun' : etiketler sol ve sağ sütunda; sütun içinde yukarıdan aşağı, aynı itme kuralı
 *   → [{ id, x, y, cizgi: [[x, y], …] }]   x, y = etiket kutusunun sol üstü; çizgi çapadan etiket kenarına
 *
 * Garanti (validate-roket-anatomi sınar): aynı banttaki iki etiket örtüşmez, hepsi [pay, W − pay] içinde kalır
 * (bant sığdığı sürece). */
export function yerlestir(capalar, { mod = 'satir', W, H, pay = 56, satirUst = 150, satirAlt = H - 230, bosluk = 18, sutunSol = pay, sutunSag = W - pay, sutunUst = 120, sutunAlt = H - 150 } = {}) {
  const sonuc = [];
  if (mod === 'satir') {
    for (const ust of [true, false]) {
      const L = capalar.filter(c => (c.taraf ? c.taraf === 'ust' : c.y < H / 2) === ust).sort((a, b) => a.x - b.x);
      const x = itme(L.map(c => c.x), L.map(c => c.w + bosluk), pay, W - pay);
      L.forEach((c, i) => { const y = ust ? satirUst : satirAlt, kx = x[i], ky = ust ? y + c.h : y; sonuc.push({ id: c.id, x: kx, y, cizgi: [[c.x, c.y], [kx, ky]] }); });
    }
  } else {
    for (const sol of [true, false]) {
      const L = capalar.filter(c => (c.taraf ? c.taraf === 'sol' : c.x < W / 2) === sol).sort((a, b) => a.y - b.y);
      const y = itme(L.map(c => c.y - c.h / 2), L.map(c => c.h + bosluk), sutunUst, sutunAlt);
      L.forEach((c, i) => { const x = sol ? sutunSol : sutunSag - c.w, kx = sol ? x + c.w : x, ky = y[i] + c.h / 2; sonuc.push({ id: c.id, x, y: y[i], cizgi: [[c.x, c.y], [kx + (sol ? 14 : -14), ky], [kx, ky]] }); });
    }
  }
  return sonuc;
}
/** tek boyutta itme: istenen başlangıçlar a, uzunluklar L (aralık dahil); [lo, hi] içine sıralı ve örtüşmesiz yerleştirir */
export function itme(a, L, lo, hi) {
  const n = a.length, x = a.slice();
  for (let i = 0; i < n; i++) x[i] = Math.max(x[i], i ? x[i - 1] + L[i - 1] : lo);
  for (let i = n - 1; i >= 0; i--) x[i] = Math.min(x[i], i < n - 1 ? x[i + 1] - L[i] : hi - L[i]);
  for (let i = 0; i < n; i++) x[i] = Math.max(x[i], i ? x[i - 1] + L[i - 1] : lo);   // bant yetmezse soldan sabitle (taşma sağda kalır, doğrulayıcı yakalar)
  return x;
}
