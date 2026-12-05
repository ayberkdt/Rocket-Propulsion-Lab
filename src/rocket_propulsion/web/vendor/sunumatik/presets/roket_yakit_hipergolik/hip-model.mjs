/* hip-model.mjs — Hipergolik itkiler: ısıl patlama (Semenov) gecikmesi, basınç beslemeli sistem, depolanabilirlik.
   SAF modül (DOM yok): sayfa (hip-sahneler.mjs) ve denetim.mjs aynı fonksiyonları kullanır.

   1) Temasla tutuşma — adyabatik ısıl patlama:  dT/dt = B·exp(−Ea/(R·T))
      Frank-Kamenetskii üs doğrusallaştırması  exp(−Ea/RT) ≈ exp(−Ea/RT₀)·exp(Ea·(T − T₀)/(R·T₀²))  ile kapalı biçim:
        t_tut = (R·T₀²/(Ea·B))·exp(Ea/(R·T₀))            (sıcaklık bu anda sonsuza gider)
      Ea ve B TEMSİLÎdir: B, 298 K'de gecikme 3 ms olacak biçimde ayarlanır ("mertebe: birkaç ms"); yalnız üstel
      sıcaklık bağlılığının BİÇİMİ gerçektir. Gerçek gecikme sıvı faz karışması, buharlaşma ve çok adımlı kimya içerir.
   2) Basınç beslemeli sistem:
        basınç merdiveni   p_tank = pc + Δp_enjektör + Δp_hat   (Δp'ler pc'nin oranı; temsilî)
        tank hacimleri     V_ox = m·r/((1+r)·ρ_ox),  V_yak = m/((1+r)·ρ_yak);  eş hacim O/F = ρ_ox/ρ_yak
        helyum             şişe izentropik boşalır: T_son = T₀·(p_son/p₀)^((γ−1)/γ); ullage gazı T_u'da (tank duvarıyla dengede)
                           kütle korunumu  p₀·V_ş/(R·T₀) = p_son·V_ş/(R·T_son) + p_tank·V_itici/(R·T_u)
   3) Depolanabilirlik: donma ve kaynama noktaları kaynaklıdır (aşağıda, okunma tarihi 2026-11-14). */

export const G0 = 9.80665;
export const RU = 8.314462618;
export const R_HE = RU / 0.004002602;      // J/(kg·K), helyum
export const GAMMA_HE = 5 / 3;

/* ───────── 1 · ısıl patlama ───────── */
export const TUTUSMA = Object.freeze({ Ea: 40e3, T_ref: 298.15, t_ref: 3e-3 });       // TEMSİLÎ: Ea 40 kJ/mol, 298 K'de 3 ms
/** Kapalı biçim gecikme (s). B verilmezse TUTUSMA.t_ref'e ayarlanır. */
export function gecikme(T0, p = TUTUSMA) { return (RU * T0 * T0 / (p.Ea * onCarpan(p))) * Math.exp(p.Ea / (RU * T0)); }
/** B (K/s): gecikme(T_ref) = t_ref olacak biçimde. */
export function onCarpan(p = TUTUSMA) { return (RU * p.T_ref * p.T_ref / (p.Ea * p.t_ref)) * Math.exp(p.Ea / (RU * p.T_ref)); }
const hiz = (T, T0, p, B, dogrusal) => B * (dogrusal ? Math.exp(-p.Ea / (RU * T0)) * Math.exp(p.Ea * (T - T0) / (RU * T0 * T0)) : Math.exp(-p.Ea / (RU * T)));
/** RK4 ile T(t): sıcaklık T₀ + dTson'a ulaşana dek (uyarlanır adım). Dönen: { t, iz: [[t, T]] }. dogrusal: FK üs yaklaşımı. */
export function tutusmaRK4(T0, { p = TUTUSMA, dTson = 600, dogrusal = false, izAdim = 0 } = {}) {
  const B = onCarpan(p), f = (T) => hiz(T, T0, p, B, dogrusal); let T = T0, t = 0; const iz = [[0, T0]]; let say = 0;
  while (T < T0 + dTson && say < 2e6) {
    const h = Math.min(0.2 / f(T), 1e-3 * gecikme(T0, p));            // adım başına en çok 0,2 K ve gecikmenin binde biri
    const k1 = f(T), k2 = f(T + h * k1 / 2), k3 = f(T + h * k2 / 2), k4 = f(T + h * k3);
    T += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6; t += h; say++;
    if (izAdim && say % izAdim === 0) iz.push([t, T]);
  }
  iz.push([t, T]); return { t, iz, adim: say };
}
/** Doğrusallaştırılmış modelin kapalı T(t)'si: T = T₀ − (R·T₀²/Ea)·ln(1 − t/t_tut). */
export const sicaklikKapali = (t, T0, p = TUTUSMA) => T0 - (RU * T0 * T0 / p.Ea) * Math.log(1 - t / gecikme(T0, p));

/* ───────── 2 · basınç beslemeli sistem ───────── */
export const BESLEME = Object.freeze({ dpEnj: 0.20, dpHat: 0.10, regPay: 0.3e6 });   // TEMSİLÎ: enjektör %20·pc, hat/vana %10·pc; regülatör payı 0,3 MPa
export function merdiven(pc, o = BESLEME) { const enj = o.dpEnj * pc, hat = o.dpHat * pc; return { pc, enj, hat, pTank: pc + enj + hat, pSiseMin: pc + enj + hat + o.regPay }; }
export const esHacimOF = (rhoOx, rhoYak) => rhoOx / rhoYak;
export function tankHacimleri(m, r, rhoOx, rhoYak) { const mOx = m * r / (1 + r), mYak = m / (1 + r); return { mOx, mYak, Vox: mOx / rhoOx, Vyak: mYak / rhoYak, V: mOx / rhoOx + mYak / rhoYak, yigin: m / (mOx / rhoOx + mYak / rhoYak) }; }
/** Helyum şişesi: itici hacmi Vp'yi p_tank'ta boşaltmak için gereken şişe hacmi ve helyum kütlesi (kapalı biçim). */
export function helyum({ Vp, pTank, p0, pSon, T0 = 293.15, Tu = 293.15, g = GAMMA_HE }) {
  const Tson = T0 * (pSon / p0) ** ((g - 1) / g);
  const mUll = pTank * Vp / (R_HE * Tu);
  const Vs = mUll / (p0 / (R_HE * T0) - pSon / (R_HE * Tson));
  const m0 = p0 * Vs / (R_HE * T0), mSon = pSon * Vs / (R_HE * Tson);
  return { Vs, m0, mSon, mUll, Tson, artik: (m0 - mSon - mUll) / m0, izotermalVs: mUll * R_HE * T0 / (p0 - pSon) };
}
/** Aynı boşalma sayısal: şişeden küçük kütle paketleri alınır, şişe gazı izentropik genleşir (dp/p = γ·dm/m). */
export function helyumSayisal({ Vs, p0, pSon, T0 = 293.15, g = GAMMA_HE }, adim = 20000) {
  let m = p0 * Vs / (R_HE * T0), p = p0; const m0 = m;
  const dm = m * 1e-5; let say = 0;
  while (p > pSon && say < 1e7) { const dp = g * p * (-dm) / m; if (p + dp < pSon) { const f = (p - pSon) / (-dp); m -= dm * f; p = pSon; break; } p += dp; m -= dm; say++; }
  void adim; return { m0, mSon: m, cikan: m0 - m, Tson: p * Vs / (m * R_HE) };
}

/* ───────── 3 · depolanabilirlik: kaynaklı sıvı aralıkları (°C) ─────────
   Wikipedia bilgi kutuları, 2026-11-14'te bu çalışmada okundu. PEL: NIOSH/OSHA izin verilen maruziyet sınırı (ppm). */
export const SIVILAR = Object.freeze([
  { id: 'NTO', ad: 'NTO (N₂O₄)', tur: 'oks', don: -11.2, kay: 21.69, rho: 1442.46, rhoT: 21, kaynak: 'Wikipedia "Dinitrogen tetroxide" (ayrıca "Mixed oxides of nitrogen" sayfası saf NTO donmasını −9 °C verir)' },
  { id: 'MON3', ad: 'MON-3 (% 3 NO)', tur: 'oks', don: -15, kay: null, kaynak: 'Wikipedia "Mixed oxides of nitrogen" (kaynama noktası verilmemiş)' },
  { id: 'MON25', ad: 'MON-25 (% 25 NO)', tur: 'oks', don: -55, kay: null, kaynak: 'Wikipedia "Mixed oxides of nitrogen" (kaynama noktası verilmemiş)' },
  { id: 'N2H4', ad: 'Hidrazin N₂H₄', tur: 'yak', don: 2, kay: 114, rho: 1021, pel: 1, idlh: 50, kaynak: 'Wikipedia "Hydrazine"' },
  { id: 'MMH', ad: 'MMH', tur: 'yak', don: -52, kay: 87.5, rho: 875, rhoT: 20, pel: 0.2, idlh: 20, kaynak: 'Wikipedia "Monomethylhydrazine"' },
  { id: 'UDMH', ad: 'UDMH', tur: 'yak', don: -57, kay: 64.0, rho: 791, rhoT: 22, pel: 0.5, idlh: 15, kaynak: 'Wikipedia "Unsymmetrical dimethylhydrazine"' },
]);
/** Verilen sıcaklıkta durum: 'kati' | 'sivi' | 'gaz' | 'sivi?' (kaynama bilinmiyorsa). */
export function durumu(s, Tc) { if (Tc < s.don) return 'kati'; if (s.kay == null) return 'sivi?'; return Tc < s.kay ? 'sivi' : 'gaz'; }
