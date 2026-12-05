/* tane-isci.mjs — Web Worker: tane kesitinin işaretli uzaklık alanı (kesin EDT) ve web boyunca çevre / kanal alanı.
   Ana iş parçacığını kilitlememek için (256² ızgara, 6 tane ≈ 2–4 s) burada çalışır. İleti: { tur, N, nWeb } →
   { tur, web, P, A, Pt, wmax, N, d (Float32Array), m (Uint8Array) } (aktarılabilir tamponlar). */
import { gerileme } from './tane-model.mjs';

self.onmessage = (e) => {
  const { tur, N, nWeb } = e.data;
  try {
    const g = gerileme(tur, N, nWeb);
    const ileti = { tur, web: g.web, P: g.P, A: g.A, Pt: g.Pt ?? null, wmax: g.wmax, wDuvar: g.wDuvar ?? null, N: g.N ?? N, d: g.d ?? null, m: g.m ?? null, uc: !!g.uc };
    self.postMessage(ileti, [g.d?.buffer, g.m?.buffer].filter(Boolean));
  } catch (hata) {
    self.postMessage({ tur, hata: hata.message });
  }
};
