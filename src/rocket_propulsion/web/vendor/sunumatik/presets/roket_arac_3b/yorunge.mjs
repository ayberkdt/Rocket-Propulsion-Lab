/* yorunge.mjs — GERÇEK ROKETLER 3B: fiziksel kalkış yörüngesi (saf; THREE/DOM yok), 2026-12-05.
 *
 * Model: Dünya merkezli düzlemde nokta kütle (r, θ, vr, vt; eylemsiz çerçeve). Yerçekimi μ/r² (küresel), Dünya dönüşü yalnız
 * rampa hızı (ω·r·cosφ) ve atmosfere göre bağıl hız olarak girer (rüzgâr yok). İtki: kademe motorlarının F(p) = F_vac − (F_vac − F_sl)·p/p0,
 * kütle akışı sabit (ṁ = F_vac / (Isp_vac · g0)). Sürükleme ½ρv²·Cd(M)·A, ρ ve p üstel (H = 7,2 km, zaman.mjs ile aynı).
 * Güdüm: dikey yükseliş → pitch-over (sabit sapma açısı δ, tKick) → sıfır hücum açısı (itki bağıl hız yönünde: yerçekimi dönüşü)
 *        → üst kademede kapalı çevrim (hedef irtifaya düzenleyici; vakumda). Kademe ayrılması olay kuralıyla (tank ≤ rezerv, zaman, öncekinden sonra).
 * Entegrasyon: RK4, adım 0,05 s; olaylar adım ızgarasında yakalanır. Fonksiyonlar saftır: aynı girdi → aynı çıktı (önbellekli).
 * Sayılar { v, tur, k, not } taşır (tur: kaynak / türetilmiş / varsayım / gösterim). Kaynaklar: KAYNAK_YOR (erişim 2026-12-05).
 * SINIRLAR: 2B düzlem (azimut, eğim, Dünya basıklığı, rüzgâr, gerçek Cd(M, α) tabloları, kademe içi kütle dağılımı yok);
 * güdüm gerçek uçuş yazılımı değil, sonucu kaynak aralığına oturtmak için ayarlanmış basit bir yasadır; doğruluk büyüklük mertebesi ve olay sırasıdır. */

export const ERISIM_YOR = '2026-12-05';
export const KAYNAK_YOR = Object.freeze({
  W_SATV: { ad: 'Wikipedia, "Saturn V" (kütleler, itki, Isp, yanma süreleri)', url: 'https://en.wikipedia.org/wiki/Saturn_V' },
  SP4029: { ad: 'NASA SP-4029, "Apollo 11 Ascent Phase" (kesme anı irtifa ve Dünya-sabit hız tablosu)', url: 'https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_11d_Ascent_Phase.htm' },
  W_F9B5: { ad: 'Wikipedia, "Falcon 9 Block 5" (kuru/brüt kütle, itki)', url: 'https://en.wikipedia.org/wiki/Falcon_9_Block_5' },
  W_SOYUZ2: { ad: 'Wikipedia, "Soyuz-2" (kademe kütleleri, itki, Isp, yanma süreleri)', url: 'https://en.wikipedia.org/wiki/Soyuz-2' },
  SLS_F9: { ad: 'Space Launch Schedule, Falcon 9 Starlink Group 10-12 (olay saatleri)', url: 'https://www.spacelaunchschedule.com/launch/falcon-9-block-5-starlink-group-10-12/' },
  SLS_SOY: { ad: 'Space Launch Schedule, Soyuz 2.1a Progress MS-34 (olay saatleri)', url: 'https://www.spacelaunchschedule.com/launch/soyuz-2-1a-progress-ms-34-95p/' },
});
const K = (v, k, not = '') => Object.freeze({ v, tur: 'kaynak', k, not });
const T = (v, not) => Object.freeze({ v, tur: 'türetilmiş', not });
const V = (v, not) => Object.freeze({ v, tur: 'varsayım', not });

export const MU = 3.986004418e14, RE = 6378137, W_DUNYA = 7.2921159e-5, G0 = 9.80665, H_ATM = 7200, RHO0 = 1.225, P0 = 101325;
const ISA_SES = [[0, 340.3], [11e3, 295.1], [20e3, 295.1], [32e3, 303], [47e3, 329.8], [51e3, 329.8], [71e3, 282.5], [1e9, 282.5]];
export const yogunluk = (h) => RHO0 * Math.exp(-Math.max(0, h) / H_ATM);
export const basinc = (h) => P0 * Math.exp(-Math.max(0, h) / H_ATM);
export function sesHizi(h) { for (let i = 1; i < ISA_SES.length; i++) if (h <= ISA_SES[i][0]) { const [a, b] = ISA_SES[i - 1], [c, d] = ISA_SES[i]; return b + (d - b) * (h - a) / (c - a); } return 282.5; }
/** Sürükleme katsayısı: transonik tepe (M ≈ 1,05) + süpersonik taban (gösterim eğrisi). */
export const cd = (M, taban = 0.28, tepe = 0.36) => taban + tepe * Math.exp(-(((M - 1.05) / 0.38) ** 2)) + 0.12 / (1 + M * M);

/* ── araç tanımları ── */
const T_ = 1000;   // t → kg
export const ARAC_YOR = Object.freeze({
  saturn: {
    ad: 'Saturn V · Apollo 11', enlem: V(28.6, 'LC-39A, Cape Canaveral (yaklaşık enlem)'), hedefIrtifa: V(185e3, 'park yörüngesi ≈ 100 deniz mili (kaynakta okunmadı)'),
    A: V(79.4, 'π·(10,06/2)² m²'), tanklar: {
      s1: { kuru: K(137 * T_, 'W_SATV', 'S-IC boş kütle 137 t'), prop: T(2040 * T_, 'brüt 2 214 t − boş 137 t − ~37 t artık/tuzak (varsayım)') },
      s2: { kuru: K(43 * T_, 'W_SATV', 'S-II boş 43 t'), prop: T(427 * T_, 'brüt 470 t − boş 43 t') },
      s4: { kuru: K(15.2 * T_, 'W_SATV', 'S-IVB boş 15,2 t'), prop: T(105.3 * T_, 'brüt 120,5 t − boş 15,2 t') },
      yuk: { kuru: V(52 * T_, 'IU + SLA + CSM + LM + LES ≈ 52 t; toplam 2 857 t, W_SATV kalkış aralığında (2 822–2 965 t)'), prop: V(0) },
    },
    motorlar: [
      { id: 'merkez', tank: 's1', Fsl: K(6770e3, 'W_SATV', '1 × F-1'), Fvac: V(7770e3, 'F-1 vakum itkisi (kaynakta okunmadı, ≈ 7,77 MN)'), isp: V(304, 'F-1 vakum Isp'), basla: 0 },
      { id: 'dis', tank: 's1', Fsl: K(4 * 6770e3, 'W_SATV', '4 × F-1'), Fvac: V(4 * 7770e3, '4 × 7,77 MN'), isp: V(304, 'F-1 vakum Isp'), basla: 0 },
      { id: 's2', tank: 's2', Fsl: V(0), Fvac: K(4400e3, 'W_SATV', '5 × J-2, 4 400 kN'), isp: K(421, 'W_SATV', '424 s (427 s 5:1)'), basla: Infinity },
      { id: 's4', tank: 's4', Fsl: V(0), Fvac: K(1000e3, 'W_SATV', '1 × J-2, 1 000 kN'), isp: K(424, 'W_SATV', '424 s'), basla: Infinity },
    ],
    guduM: { tDikey: V(12, 'kule geçişi ≈ 10–13 s (kaynakta okunmadı)'), tKick: V(8, 'pitch-over süresi'), delta: V(0.7 * Math.PI / 180, 'sapma açısı; OECO irtifa/hız aralığına göre ayarlandı'), devre: 's2' },
    olaylar: [
      { id: 'ceco', ad: 'Merkez F-1 kesmesi', kosul: (s) => s.t >= 135.2, islem: (s) => { s.on.merkez = false; } },
      { id: 'oeco', ad: 'S-IC kesmesi (dış F-1)', kosul: (s) => s.tank.s1.prop <= 0.5, islem: (s) => { s.on.dis = s.on.merkez = false; } },
      { id: 'ayrilma', ad: 'S-IC / S-II ayrılması', sonra: ['oeco', 0.7], islem: (s) => { dusur(s, 's1'); } },
      { id: 's2ates', ad: 'S-II ateşleme', sonra: ['ayrilma', 3.7], islem: (s) => { s.on.s2 = true; } },
      { id: 'secoS2', ad: 'S-II kesmesi', kosul: (s) => s.tank.s2.prop <= 0.5, islem: (s) => { s.on.s2 = false; } },
      { id: 'ayrilma2', ad: 'S-II / S-IVB ayrılması', sonra: ['secoS2', 1.5], islem: (s) => { dusur(s, 's2'); } },
      { id: 's4ates', ad: 'S-IVB ateşleme', sonra: ['ayrilma2', 1.2], islem: (s) => { s.on.s4 = true; } },
      { id: 'seco', ad: 'SECO (park yörüngesi)', kosul: (s) => s.olay.s4ates != null && daireselHiz(s), islem: (s) => { s.on.s4 = false; s.bitti = true; } },
    ],
    meco: 'oeco', ayrilmaId: 'ayrilma', ustBaslangic: 'ayrilma',
  },
  falcon: {
    ad: 'Falcon 9 Block 5', enlem: V(28.6, 'LC-39A / SLC-40, Cape Canaveral (yaklaşık enlem)'), hedefIrtifa: V(200e3, 'Starlink ekleme irtifası ≈ 200 km (varsayım)'),
    A: V(21.2, 'kaporta Ø 5,2 m (π·2,6²); kaporta sonrası gövde 10,5 m²'), tanklar: {
      s1: { kuru: K(22.2 * T_, 'W_F9B5', '1. kademe boş 22 200 kg'), prop: T(410.9 * T_, 'brüt 433,1 t − boş 22,2 t') },
      s2: { kuru: K(4.0 * T_, 'W_F9B5', '2. kademe boş 4 000 kg'), prop: T(107.5 * T_, 'brüt 111,5 t − boş 4 t') },
      yuk: { kuru: V(14.9 * T_, 'yük ≈ 13 t (model uçuşunun ekleme irtifasına göre ayarlandı; gerçek Starlink grubu kaynakta okunmadı) + kaporta 1,9 t; kaporta ayrılırken 1,9 t düşer'), prop: V(0) },
    },
    motorlar: [
      { id: 's1', tank: 's1', Fsl: K(7607e3, 'W_F9B5', '9 × Merlin 1D, 7 607 kN (deniz seviyesi varsayıldı)'), Fvac: V(8250e3, '9 × ~917 kN (kaynakta okunmadı)'), isp: V(311, 'Merlin 1D vakum Isp (kaynakta okunmadı)'), basla: 0, gazKomut: 'maxq' },
      { id: 's2', tank: 's2', Fsl: V(0), Fvac: K(934e3, 'W_F9B5', 'MVac 934 kN'), isp: V(348, 'MVac vakum Isp (kaynakta okunmadı)'), basla: Infinity },
    ],
    guduM: { tDikey: V(10, 'kule geçişi ≈ 8–10 s (kaynakta okunmadı)'), tKick: V(6, 'pitch-over süresi'), delta: V(1.7 * Math.PI / 180, 'sapma açısı; MECO zamanı/irtifası ve dönüş saatine göre ayarlandı'), devre: 's2' },
    olaylar: [
      { id: 'meco', ad: 'MECO', kosul: (s, A) => s.tank.s1.prop <= A.rezerv, islem: (s) => { s.on.s1 = false; } },
      { id: 'ayrilma', ad: 'Kademe ayrılması', sonra: ['meco', 3], islem: (s) => { s.bagil = true; s.ayrilanKutle = s.tank.s1.kuru + s.tank.s1.prop; s.ayrilanTank = { kuru: s.tank.s1.kuru, prop: s.tank.s1.prop }; dusur(s, 's1', true); } },
      { id: 'ses1', ad: 'MVac ateşleme (SES-1)', sonra: ['ayrilma', 7], islem: (s) => { s.on.s2 = true; } },
      { id: 'kaporta', ad: 'Kaporta ayrılması', kosul: (s) => s.olay.ses1 != null && s.t - s.olay.ses1 >= 33, islem: (s) => { s.tank.yuk.kuru -= 1.9 * T_; s.kaportaAtildi = true; } },
      { id: 'seco', ad: 'SECO-1', kosul: (s) => s.olay.ses1 != null && daireselHiz(s), islem: (s) => { s.on.s2 = false; s.bitti = true; } },
    ],
    meco: 'meco', ayrilmaId: 'ayrilma', ustBaslangic: 'ses1',
  },
  soyuz: {
    ad: 'Soyuz-2.1a · Progress', enlem: V(45.9, 'Baykonur Site 31/6 (yaklaşık enlem)'), hedefIrtifa: V(200e3, 'ekleme irtifası ≈ 200 km (varsayım)'),
    A: V(22, 'çekirdek + 4 yan itici zarfı, etkin ön alan (varsayım)'), tanklar: {
      it: { kuru: K(4 * 3.784 * T_, 'W_SOYUZ2', '4 × 3 784 kg'), prop: T(4 * (27.9 + 11.26) * T_, '4 × (LOX 27,9 t + RP-1 11,26 t)') },
      cek: { kuru: K(6.545 * T_, 'W_SOYUZ2', 'çekirdek boş 6 545 kg'), prop: T((63.8 + 26.3) * T_, 'LOX 63,8 t + RP-1 26,3 t') },
      s3: { kuru: K(2.355 * T_, 'W_SOYUZ2', '3. kademe boş 2 355 kg'), prop: T((17.8 + 7.6) * T_, 'LOX 17,8 t + RP-1 7,6 t') },
      yuk: { kuru: T(312 * T_ - (4 * 44.413 + 99.765 + 27.755) * T_, 'toplam 312 t − brüt kademe toplamı (kaporta + yük, türetilmiş)'), prop: V(0) },
    },
    motorlar: [
      { id: 'it', tank: 'it', Fsl: K(4 * 838.5e3, 'W_SOYUZ2', '4 × RD-107A deniz 838,5 kN'), Fvac: K(4 * 1021.3e3, 'W_SOYUZ2', '4 × 1 021,3 kN'), isp: K(319, 'W_SOYUZ2', 'vakum 319 s'), basla: 0 },
      { id: 'cek', tank: 'cek', Fsl: K(792.5e3, 'W_SOYUZ2', 'RD-108A deniz'), Fvac: K(990.2e3, 'W_SOYUZ2', 'RD-108A vakum'), isp: K(319, 'W_SOYUZ2', 'vakum 319 s'), basla: 0 },
      { id: 's3', tank: 's3', Fsl: V(0), Fvac: K(298.03e3, 'W_SOYUZ2', 'RD-0110'), isp: K(325, 'W_SOYUZ2', '325 s'), basla: Infinity },
    ],
    guduM: { tDikey: V(8, 'kule geçişi (kaynakta okunmadı)'), tKick: V(8, 'pitch-over süresi'), delta: V(2.2 * Math.PI / 180, 'sapma açısı'), devre: 's3' },
    olaylar: [
      { id: 'itici', ad: 'Yan itici kesmesi ve ayrılması', kosul: (s) => s.tank.it.prop <= 0.5, islem: (s) => { s.on.it = false; dusur(s, 'it'); } },
      { id: 'kaporta', ad: 'Kaporta ayrılması', kosul: (s) => s.t >= 183, islem: (s) => { s.tank.yuk.kuru -= 1.5 * T_; } },
      { id: 'cekirdek', ad: 'Çekirdek kesmesi', kosul: (s) => s.tank.cek.prop <= 0.5, islem: (s) => { s.on.cek = false; } },
      { id: 'ayrilma', ad: 'Çekirdek ayrılması', sonra: ['cekirdek', 1.2], islem: (s) => { dusur(s, 'cek'); } },
      { id: 's3ates', ad: '3. kademe ateşleme', sonra: ['ayrilma', 1.0], islem: (s) => { s.on.s3 = true; } },
      { id: 'seco', ad: 'SECO (3. kademe)', kosul: (s) => s.olay.s3ates != null && (daireselHiz(s) || s.tank.s3.prop <= 0.5), islem: (s) => { s.on.s3 = false; s.bitti = true; } },
    ],
    meco: 'itici', ayrilmaId: 'itici', ustBaslangic: 'ayrilma',
  },
});

/* kaynaklı karşılaştırma değerleri (denetim ve panel): { alan: [alt, üst], tur } */
export const KAYNAK_ARALIK = Object.freeze({
  saturn: {
    meco: { irtifaKm: K([62, 70], 'SP4029', 'OECO 35,701 n mi = 66,1 km; ayrılma 36,03 n mi = 66,7 km'), hizKmS: K([2.25, 2.55], 'SP4029', 'Dünya-sabit hız 7 851,9 ft/s = 2,393 km/s'), t: K([158, 166], 'SP4029', 'OECO T+161,63 s') },
    ceco: { irtifaKm: K([41, 47], 'SP4029', 'CECO 23,761 n mi = 44,0 km'), hizKmS: K([1.5, 1.75], 'SP4029', '5 320,8 ft/s = 1,622 km/s'), t: K([133, 137], 'SP4029', 'T+135,2 s') },
    seco: { t: V([620, 780], 'Apollo 11 S-IVB ilk kesme ≈ T+11:42 (hatırlanan; bu oturumda okunmadı)'), irtifaKm: V([170, 210], 'park yörüngesi'), hizKmS: V([7.7, 7.9], 'dairesel yörünge hızı') },
  },
  falcon: {
    meco: { irtifaKm: V([55, 90], 'tipik MECO irtifası (kaynakta okunmadı)'), hizKmS: V([1.9, 2.8], 'tipik Dünya-sabit MECO hızı (kaynakta okunmadı)'), t: K([140, 150], 'SLS_F9', 'T+02:25 (olay saatleri zaman.mjs)') },
    maxq: { t: K([60, 78], 'SLS_F9', 'T+01:09'), irtifaKm: V([8, 16], 'tipik Max-Q irtifası (kaynakta okunmadı)') },
    seco: { t: V([480, 620], 'Starlink SECO-1 ≈ T+8:40 (tipik; kaynakta okunmadı)'), irtifaKm: V([170, 260], 'ekleme irtifası'), hizKmS: V([7.7, 7.9], 'dairesel yörünge hızı') },
  },
  soyuz: {
    meco: { irtifaKm: V([40, 60], 'yan itici ayrılma irtifası (kaynakta okunmadı)'), hizKmS: V([1.5, 2.1], 'ayrılma hızı (kaynakta okunmadı)'), t: K([116, 120], 'W_SOYUZ2', 'yanma 118 s') },
    seco: { t: V([480, 580], 'Progress ekleme ≈ T+8:48 (hatırlanan; okunmadı)'), irtifaKm: V([170, 260], 'ekleme irtifası'), hizKmS: V([7.7, 7.9], 'dairesel yörünge hızı') },
  },
});

/* ── yardımcılar ── */
function dusur(s, tankId, sakla = false) { s.tank[tankId] = { kuru: 0, prop: 0, atildi: true }; }
function daireselHiz(s) { return s.vt >= Math.sqrt(MU / s.r) * 0.9999 && s.r - RE > 150e3; }
const kutle = (s) => { let m = 0; for (const k in s.tank) m += s.tank[k].kuru + s.tank[k].prop; return m; };
const smooth = (a, b, x) => { const u = Math.min(1, Math.max(0, (x - a) / (b - a))); return u * u * (3 - 2 * u); };

/** Anlık itki (N) ve kütle akışı (kg/s), motor başına. gaz: id → 0..1 */
function motorlar(s, A, gaz, h) {
  let F = 0, md = 0; const mdTank = {}; const p = basinc(h) / P0;
  for (const e of A.motorlar) {
    if (!s.on[e.id]) continue; const tk = s.tank[e.tank]; if (!tk || tk.prop <= 0) continue;
    const g = gaz[e.id] ?? 1, Fvac = e.Fvac.v, Fsl = e.Fsl.v, mdot = Fvac / (e.isp.v * G0);
    F += g * (Fvac - (Fvac - Fsl) * p); md += g * mdot; mdTank[e.tank] = (mdTank[e.tank] ?? 0) + g * mdot;
  }
  return { F, md, mdTank };
}
/** Güdüm: yerel çerçevede itki yönü (ur yukarı, ut ilerisi). */
function yon(s, A, aktifUst, F, m) {
  const g = A.guduM, tD = g.tDikey.v, tK = g.tKick.v, wl = s.wl, dl = s.delta ?? g.delta.v;
  if (s.t < tD) return [1, 0];
  if (s.t < tD + tK) return [Math.cos(dl), Math.sin(dl)];
  const vrel = s.vt - wl * s.r;
  if (!aktifUst) { const v = Math.hypot(s.vr, vrel) || 1; return [s.vr / v, vrel / v]; }
  /* kapalı çevrim (vakum): vr_des = k·(h* − h); gereken dikey ivme → ur */
  const hh = s.r - RE, vrDes = 0.012 * (A.hedefIrtifa.v - hh), aRc = (vrDes - s.vr) / 15;
  const ur = Math.max(-0.35, Math.min(1, (aRc - s.vt * s.vt / s.r + MU / (s.r * s.r)) * m / Math.max(F, 1)));
  return [ur, Math.sqrt(1 - ur * ur)];
}

/** Bir adım: RK4 (kütle adım içinde doğrusal azalır). */
function adim(s, A, dt, aktifUst, gaz) {
  const m0 = kutle(s), h0 = s.r - RE, th = motorlar(s, A, gaz, h0), d = yon(s, A, aktifUst, th.F, m0), wl = s.wl;
  const alan = s.kaportaAtildi && A.tanklar.yuk && A === ARAC_YOR.falcon ? 10.5 : A.A.v;
  const f = (r, vr, vt, tau) => {
    const m = Math.max(1, m0 - th.md * tau), h = r - RE, vrel = vt - wl * r, v = Math.hypot(vr, vrel), M = v / sesHizi(h);
    const D = 0.5 * yogunluk(h) * v * v * cd(M) * alan, ar = (D > 0 && v > 0) ? -D * vr / v / m : 0, at = (D > 0 && v > 0) ? -D * vrel / v / m : 0;
    const F = motorlar(s, A, gaz, h).F;
    return [vr, vt / r, vt * vt / r - MU / (r * r) + (F * d[0]) / m + ar, -vr * vt / r + (F * d[1]) / m + at];
  };
  const y = [s.r, s.th, s.vr, s.vt];
  const k1 = f(y[0], y[2], y[3], 0), q = (k, c) => [y[0] + k[0] * c, y[1] + k[1] * c, y[2] + k[2] * c, y[3] + k[3] * c];
  const y2 = q(k1, dt / 2), k2 = f(y2[0], y2[2], y2[3], dt / 2), y3 = q(k2, dt / 2), k3 = f(y3[0], y3[2], y3[3], dt / 2), y4 = q(k3, dt), k4 = f(y4[0], y4[2], y4[3], dt);
  s.r += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]); s.th += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]);
  s.vr += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]); s.vt += dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3]);
  for (const id in th.mdTank) { const tk = s.tank[id]; tk.prop = Math.max(0, tk.prop - th.mdTank[id] * dt); }
  s.t += dt; return { F: th.F, d, m: m0 };
}

function yeniDurum(A, secenek = {}) {
  const wl = W_DUNYA * Math.cos(A.enlem.v * Math.PI / 180), tank = {};
  for (const k in A.tanklar) tank[k] = { kuru: A.tanklar[k].kuru.v, prop: A.tanklar[k].prop.v };
  if (secenek.rezerv && tank.s1) tank.s1.prop = A.tanklar.s1.prop.v;   // rezerv kural içinde
  const on = {}; for (const e of A.motorlar) on[e.id] = e.basla === 0;
  return { delta: secenek.delta, t: 0, r: RE, th: 0, vr: 0, vt: wl * RE, wl, tank, on, olay: {}, bitti: false, bagil: false, kaportaAtildi: false };
}

const ONBELLEK = new Map();
/**
 * Yükseliş yörüngesi. secenek: { dt = 0.05, ornek = 0.5, donus: 'ASDS' | 'RTLS' (Falcon: MECO rezerv propu), tMax = 1200, bos: true (testler: μ=0, atmosfer yok) }.
 * Döner: { ornekler[], olaylar{id: {t, ad, ...durum}}, ozet }.
 */
export function yukselis(arac, secenek = {}) {
  const anahtar = arac + JSON.stringify(secenek); if (ONBELLEK.has(anahtar)) return ONBELLEK.get(anahtar);
  const A = ARAC_YOR[arac], dt = secenek.dt ?? 0.05, ornek = secenek.ornek ?? 0.5, tMax = secenek.tMax ?? 1200;
  const Ar = arac === 'falcon' ? { ...A, rezerv: (secenek.donus === 'RTLS' ? 80e3 : 38e3) } : A;
  const s = yeniDurum(Ar, secenek), O = [], olaylar = {}; let sonOrnek = -1, sayac = 0;
  const gaz = {};
  const kaydet = (ad) => ({ t: s.t, ad, h: s.r - RE, th: s.th, vr: s.vr, vt: s.vt });
  while (!s.bitti && s.t < tMax) {
    gaz.s1 = A.motorlar[0].gazKomut === 'maxq' ? 1 - 0.30 * smooth(66, 76, s.t) * (1 - smooth(88, 100, s.t)) : 1;
    const ustAktif = s.olay[Ar.ustBaslangic] != null;
    /* olaylar */
    for (const o of Ar.olaylar) {
      if (s.olay[o.id] != null) continue;
      const tetik = o.sonra ? (s.olay[o.sonra[0]] != null && s.t - s.olay[o.sonra[0]] >= o.sonra[1]) : o.kosul(s, Ar);
      if (tetik) { s.olay[o.id] = s.t; olaylar[o.id] = { ...kaydet(o.ad), id: o.id, vef: Math.hypot(s.vr, s.vt - s.wl * s.r), m: kutle(s) }; o.islem(s); }
    }
    if (s.bitti) break;
    if (secenek.bos) { /* test kipi: yerçekimsiz ve atmosfersiz — yalnız roket denklemi */ }
    const hh = s.r - RE, ust = ustAktif;
    const q = 0.5 * yogunluk(hh) * ((s.vt - s.wl * s.r) ** 2 + s.vr ** 2);
    const r = adim(s, Ar, dt, ust, gaz);
    if (s.t - sonOrnek >= ornek - 1e-9) {
      sonOrnek = s.t; const vrel = s.vt - s.wl * s.r;
      O.push({ t: s.t, h: s.r - RE, th: s.th, x: RE * s.th, vr: s.vr, vt: s.vt, vef: Math.hypot(s.vr, vrel), vin: Math.hypot(s.vr, s.vt), q, m: r.m, F: r.F, ivme: r.F / r.m / G0, aktif: { ...s.on }, aci: Math.atan2(s.vr, vrel) });
    }
    sayac++;
  }
  /* özet: Max-Q, tepe ivme, yörünge elemanları */
  let mq = O[0]; for (const p of O) if (p.q > mq.q) mq = p;
  const son = O[O.length - 1], e = 0.5 * (son.vr ** 2 + son.vt ** 2) - MU / s.r, a = -MU / (2 * e), hh = s.r * s.vt, ecc = Math.sqrt(Math.max(0, 1 + 2 * e * hh * hh / (MU * MU)));
  const ozet = { maxQ: { t: mq.t, h: mq.h, q: mq.q, vef: mq.vef }, perigeKm: (a * (1 - ecc) - RE) / 1e3, apojeKm: (a * (1 + ecc) - RE) / 1e3, son, sure: s.t, tepeIvmeG: Math.max(...O.map(p => p.ivme)) };
  const sonuc = { arac, ornekler: O, olaylar, ozet, ayrilanTank: s.ayrilanTank ?? null, wl: s.wl, durumSon: { r: s.r, th: s.th, vr: s.vr, vt: s.vt } };
  ONBELLEK.set(anahtar, sonuc); return sonuc;
}

/** Kaynaklı aralıkla karşılaştırma tablosu (panel + denetim): [{ ad, deger, aralik, tur, tamam }] */
export function karsilastir(arac, yor = yukselis(arac)) {
  const R = KAYNAK_ARALIK[arac], o = yor.olaylar, L = [];
  const ekle = (ad, d, a) => L.push({ ad, deger: d, aralik: a.v, tur: a.tur, k: a.k, not: a.not, tamam: d >= a.v[0] && d <= a.v[1] });
  const m = o[ARAC_YOR[arac].meco];
  if (m && R.meco) { ekle('MECO / kesme irtifası (km)', m.h / 1e3, R.meco.irtifaKm); ekle('MECO Dünya-sabit hızı (km/s)', m.vef / 1e3, R.meco.hizKmS); ekle('MECO zamanı (s)', m.t, R.meco.t); }
  if (R.maxq) { ekle('Max-Q zamanı (s)', yor.ozet.maxQ.t, R.maxq.t); ekle('Max-Q irtifası (km)', yor.ozet.maxQ.h / 1e3, R.maxq.irtifaKm); }
  if (o.ceco && R.ceco) { ekle('CECO irtifası (km)', o.ceco.h / 1e3, R.ceco.irtifaKm); ekle('CECO hızı (km/s)', o.ceco.vef / 1e3, R.ceco.hizKmS); }
  const sc = o.seco; if (sc && R.seco) { ekle('SECO zamanı (s)', sc.t, R.seco.t); ekle('SECO irtifası (km)', sc.h / 1e3, R.seco.irtifaKm); ekle('SECO eylemsiz hızı (km/s)', Math.hypot(sc.vr, sc.vt) / 1e3, R.seco.hizKmS); }
  return L;
}

/* ───────────── Falcon 9 birinci kademe dönüşü ───────────── */
const F9_S1 = Object.freeze({ A: 30, cdYanal: 1.1, Fsl1: 845e3, Fvac1: 914e3, isp: 311, mdot1: 914e3 / (311 * G0), gazMin: 0.4 });
/**
 * Birinci kademe dönüş yolu (ayrılmadan sonra), ASDS (dron gemisi aşağı menzilde): 12 s kısmi boostback. RTLS (rampaya tam dönüş) bu sürümde ÇÖZÜLMEDİ:
 * ayarlanan güdümle yeterli yakıt kalmadığı için iniş yakışı başarısız oluyor; mod 'RTLS' yalnız deney içindir ve arayüzde kullanılmaz.
 * Fazlar: koast → boostback (3 motor, bağıl yatay hızın tersi) → koast → giriş yakışı (3 motor, hız tersi, hedef irtifa penceresi) → serbest düşüş → iniş yakışı (1 motor, ½ gaz altı yok; tepede 'intihar' güdümü).
 * RTLS'te boostback süresi, inişin rampadan sapmasını sıfırlayana kadar ikiye bölme (bisection) ile bulunur.
 */
export function donus(mod = 'ASDS', yukOpt = {}, tBoostSabit = null) {
  const anahtar = 'donus' + mod + JSON.stringify(yukOpt) + tBoostSabit; if (ONBELLEK.has(anahtar)) return ONBELLEK.get(anahtar);
  const yuk = yukselis('falcon', { donus: mod, ...yukOpt }), A = ARAC_YOR.falcon;
  const ay = yuk.olaylar.ayrilma, tk = yuk.ayrilanTank, wl = yuk.wl;
  /* ayrılma anındaki durumu yukselis içindeki en yakın örnekten al (0,5 s ızgara) */
  const baslangic = (() => { let b = yuk.ornekler[0]; for (const p of yuk.ornekler) if (p.t <= ay.t) b = p; return b; })();
  const sim = (tBoost) => {
    const s = { t: ay.t, r: RE + ay.h, th: ay.th, vr: ay.vr, vt: ay.vt, m: tk.kuru + tk.prop };
    const O = [], ev = {}, dt = 0.05; let faz = 'koast', fazT = s.t, son = -1, girisBitti = false, bBas = null;
    const prop = { v: tk.prop }, kaydet = (id, ad) => { ev[id] = { id, ad, t: s.t, h: s.r - RE, th: s.th, x: RE * s.th, vef: Math.hypot(s.vr, s.vt - wl * s.r) }; };
    const gecis = (y, id, ad) => { faz = y; fazT = s.t; if (id) kaydet(id, ad); };
    for (let i = 0; i < 400000 && s.t < 1500; i++) {
      const h = s.r - RE, vrel = s.vt - wl * s.r, v = Math.hypot(s.vr, vrel) || 1;
      let gazN = 0, n = 0, yonu = [0, 1];
      /* faz geçişleri */
      if (faz === 'koast' && tBoost > 0 && s.t - ay.t > 22 && !ev.boostBas) gecis('boostback', 'boostBas', 'Boostback ateşleme');
      if (faz === 'boostback' && (s.t - fazT >= tBoost || prop.v < 14e3)) gecis('koast', 'boostSon', 'Boostback kesme');
      if (faz === 'koast' && s.vr < 0 && h < 68e3 && !ev.girisBas && (tBoost <= 0 || ev.boostSon)) gecis('giris', 'girisBas', 'Giriş yakışı başlar');
      if (faz === 'giris' && (v <= 750 || s.t - fazT >= 45)) gecis('dusus', 'girisSon', 'Giriş yakışı biter');
      if (faz === 'dusus' || faz === 'giris') { /* iniş yakışı ateşleme koşulu */ }
      const mevcut = prop.v > 0;
      let Fmax = 0;
      if (faz === 'boostback' && mevcut) { n = 3; gazN = 1; yonu = [0.12, -0.9928]; Fmax = n * (F9_S1.Fvac1 - (F9_S1.Fvac1 - F9_S1.Fsl1) * basinc(h) / P0); }
      else if (faz === 'giris' && mevcut) { n = 3; gazN = 1; yonu = [-s.vr / v, -vrel / v]; Fmax = n * (F9_S1.Fvac1 - (F9_S1.Fvac1 - F9_S1.Fsl1) * basinc(h) / P0); }
      else if ((faz === 'dusus' || faz === 'inis') && mevcut && h < 40e3) {
        const Fm = F9_S1.Fvac1 - (F9_S1.Fvac1 - F9_S1.Fsl1) * basinc(h) / P0, aMax = Fm / s.m, aSur = faz === 'dusus' ? 0.5 * (0.5 * yogunluk(h) * v * v * F9_S1.cdYanal * F9_S1.A / s.m) : 0, aGer = Math.max(0, v * v - 4) / (2 * Math.max(h, 0.5)) - aSur + G0;   // intihar yakışı: v² / (2h) + g (2 m/s temas hızı hedefi)
        if (faz === 'dusus' && aGer >= 0.9 * aMax && s.vr < 0) gecis('inis', 'inisBas', 'İniş yakışı başlar');
        if (faz === 'inis') { n = 1; gazN = Math.min(1, Math.max(F9_S1.gazMin, aGer * s.m / Fm)); { const k = Math.min(1, v / 40), ux = (1 - k) + k * (-s.vr / v), uy = k * (-vrel / v), nn = Math.hypot(ux, uy) || 1; yonu = [ux / nn, uy / nn]; } Fmax = Fm; }
      }
      const F = gazN * Fmax, md = n > 0 ? gazN * n * F9_S1.mdot1 : 0;
      if (F > 0 && n > 0) { /* itki yönü zaten birim */ }
      const f = (r, vr, vt, tau) => {
        const mm = Math.max(1, s.m - md * tau), hh = r - RE, vl = vt - wl * r, vv = Math.hypot(vr, vl) || 1, M = vv / sesHizi(hh);
        const Cd = faz === 'koast' || faz === 'dusus' ? F9_S1.cdYanal * (M > 1 ? 0.9 : 1) : 0.9, D = 0.5 * yogunluk(hh) * vv * vv * Cd * F9_S1.A;
        return [vr, vt / r, vt * vt / r - MU / (r * r) + (F * yonu[0]) / mm - D * vr / vv / mm, -vr * vt / r + (F * yonu[1]) / mm - D * vl / vv / mm];
      };
      const y = [s.r, s.th, s.vr, s.vt], q = (k, c) => [y[0] + k[0] * c, y[1] + k[1] * c, y[2] + k[2] * c, y[3] + k[3] * c];
      const k1 = f(y[0], y[2], y[3], 0), y2 = q(k1, dt / 2), k2 = f(y2[0], y2[2], y2[3], dt / 2), y3 = q(k2, dt / 2), k3 = f(y3[0], y3[2], y3[3], dt / 2), y4 = q(k3, dt), k4 = f(y4[0], y4[2], y4[3], dt);
      s.r += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]); s.th += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]);
      s.vr += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]); s.vt += dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3]);
      prop.v = Math.max(0, prop.v - md * dt); s.m = tk.kuru + prop.v; s.t += dt;
      if (s.t - son >= 0.5 - 1e-9) { son = s.t; const hh = s.r - RE; O.push({ t: s.t, h: hh, th: s.th, x: RE * s.th, vr: s.vr, vef: Math.hypot(s.vr, s.vt - wl * s.r), faz, gaz: gazN * n / 3, m: s.m, hatay: 0 }); }
      if (((s.r - RE <= 0 && s.vr < 0) || (faz === 'inis' && s.r - RE < 2.5 && Math.abs(s.vr) < 6)) && s.t - ay.t > 60) { kaydet('inis', 'İniş'); ev.inis.vTemas = Math.hypot(s.vr, s.vt - wl * s.r); ev.inis.propKalan = prop.v; break; }
      if (faz === 'inis' && s.vr > 5) { kaydet('inisBasarisiz', 'İniş yakışı yukarı döndü'); break; }
    }
    return { O, ev, s, prop: prop.v, ay: ay };
  };
  const tB = tBoostSabit ?? 12, sonuc = sim(tB);   // ASDS: 12 s kısmi boostback (menzil kısalır, iniş yakışı için yakıt kalır)
  const e = sonuc.ev; const th0 = 0;
  const cikti = { mod, ornekler: sonuc.O, olaylar: e, boostSure: tB, ayrilma: ay, sapmaKm: e.inis ? RE * (sonuc.s.th - wl * e.inis.t - th0) / 1e3 : null, wl, yukselis: yuk, baslangic, propKalan: sonuc.prop };
  ONBELLEK.set(anahtar, cikti); return cikti;
}

/** Test yardımcısı: serbest (itkisiz) balistik iz; enerji ve açısal momentum korunumu. */
export function balistik({ h0 = 200e3, v0 = 7000, aci = 0.2, sure = 1500, dt = 0.5 } = {}) {
  let r = RE + h0, th = 0, vr = v0 * Math.sin(aci), vt = v0 * Math.cos(aci);
  const E0 = 0.5 * (vr * vr + vt * vt) - MU / r, L0 = r * vt; let sapE = 0, sapL = 0;
  const f = (r, vr, vt) => [vr, vt / r, vt * vt / r - MU / (r * r), -vr * vt / r];
  for (let t = 0; t < sure; t += dt) {
    const y = [r, th, vr, vt], q = (k, c) => [y[0] + k[0] * c, y[1] + k[1] * c, y[2] + k[2] * c, y[3] + k[3] * c];
    const k1 = f(y[0], y[2], y[3]), y2 = q(k1, dt / 2), k2 = f(y2[0], y2[2], y2[3]), y3 = q(k2, dt / 2), k3 = f(y3[0], y3[2], y3[3]), y4 = q(k3, dt), k4 = f(y4[0], y4[2], y4[3]);
    r += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]); th += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]); vr += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]); vt += dt / 6 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3]);
    sapE = Math.max(sapE, Math.abs((0.5 * (vr * vr + vt * vt) - MU / r - E0) / Math.abs(E0))); sapL = Math.max(sapL, Math.abs((r * vt - L0) / L0));
  }
  return { sapE, sapL };
}
/** Roket denklemi sınaması: yerçekimsiz, atmosfersiz, sabit yönlü itki → Δv = Isp·g0·ln(m0/m1). */
export function roketDenklemi({ m0 = 1000, prop = 600, F = 20e3, isp = 300, dt = 0.01 } = {}) {
  const md = F / (isp * G0); let m = m0, v = 0, t = 0;
  while (m > m0 - prop + 1e-9) { const d = Math.min(dt, (m - (m0 - prop)) / md); v += F / (m - md * d / 2) * d; m -= md * d; t += d; }
  return { v, beklenen: isp * G0 * Math.log(m0 / (m0 - prop)), t };
}

/** Zaman (s) → örnek (doğrusal ara değer). */
export function ornekAl(ornekler, t) {
  if (t <= ornekler[0].t) return ornekler[0]; const n = ornekler.length; if (t >= ornekler[n - 1].t) return ornekler[n - 1];
  let a = 0, b = n - 1; while (b - a > 1) { const c = (a + b) >> 1; if (ornekler[c].t <= t) a = c; else b = c; }
  const u = (t - ornekler[a].t) / (ornekler[b].t - ornekler[a].t), A = ornekler[a], B = ornekler[b], o = {};
  for (const k in A) o[k] = typeof A[k] === 'number' ? A[k] + (B[k] - A[k]) * u : A[k]; return o;
}
