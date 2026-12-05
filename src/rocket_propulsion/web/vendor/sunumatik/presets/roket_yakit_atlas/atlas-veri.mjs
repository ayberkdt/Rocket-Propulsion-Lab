/* atlas-veri.mjs — yakıt atlasının saf veri ve hesap katmanı (DOM yok; scripts/validate-roket-yakit.mjs de içe aktarır).

   İki kaynak türü, görselde de ayrı işaretlenir:
     hesap  — veri/yakit-verisi.json: Rocket Propulsion Lab yerel denge çözücüsü (CEA 3.3.4 ile %1 içinde kapılı),
              uret_yakit_verisi.py üretir. Dolu nokta.
     yayın  — makale/rapor değeri (kaynak alanında). İçi boş nokta.
   `dogrulandi: true` → değer bu çalışmada kaynağından okundu (README "Kaynaklar"); false → el kitabı değeri,
   kaynağı yazılı ama bu oturumda açılıp okunmadı. */

export const G0 = 9.80665;

/** Yoğunluklar (kg/m³) ve depolama sıcaklıkları (K). */
export const SIVI = Object.freeze({
  LOX: { ad: 'LOX', rho: 1141, T: 90.2, dogrulandi: true, kaynak: 'NIST WebBook SRD 69, O₂ doyma 0,1 MPa: 90,1 K → 1 141,6 kg/m³' },
  LH2: { ad: 'LH₂', rho: 70.8, T: 20.3, dogrulandi: true, kaynak: 'NIST WebBook SRD 69, para-H₂ doyma 0,1 MPa: 20,25 K → 70,86 kg/m³' },
  LCH4: { ad: 'LCH₄', rho: 422.4, T: 111.7, dogrulandi: true, kaynak: 'NIST WebBook SRD 69, CH₄ doyma 0,1013 MPa: 111,67 K → 422,36 kg/m³' },
  RP1: { ad: 'RP-1', rho: 810, T: 288, dogrulandi: false, kaynak: 'MIL-DTL-25576 aralığı 799–815 kg/m³ (15,6 °C)' },
  NTO: { ad: 'NTO', rho: 1440, T: 293, dogrulandi: false, kaynak: 'el kitabı değeri ≈ 1,44 g/cm³ (20 °C)' },
  MMH: { ad: 'MMH', rho: 874, T: 293, dogrulandi: false, kaynak: 'el kitabı değeri ≈ 0,874 g/cm³ (25 °C)' },
  N2O: { ad: 'N₂O', rho: 785, T: 293.2, dogrulandi: true, kaynak: 'NIST WebBook SRD 69, N₂O doyma 293,13 K → 785,26 kg/m³, 5,05 MPa' },
  HTPB: { ad: 'HTPB', rho: 930, T: 293, dogrulandi: false, kaynak: 'el kitabı değeri ≈ 0,93 g/cm³' },
  N2H4: { ad: 'N₂H₄', rho: 1004, T: 298, dogrulandi: false, kaynak: 'el kitabı değeri ≈ 1,004 g/cm³ (25 °C)' },
  H2O2: { ad: 'H₂O₂ %98', rho: 1430, T: 298, dogrulandi: false, kaynak: 'el kitabı değeri ≈ 1,43 g/cm³' },
});

/** Hacim ortalamalı yığın yoğunluğu: ρ = (1 + r) / (r/ρo + 1/ρf). */
export const yiginYogunluk = (r, rhoO, rhoF) => (1 + r) / (r / rhoO + 1 / rhoF);

/** Tablodan doğrusal ara değer (O/F'e göre). */
export function araDeger(noktalar, of, alan) {
  if (of <= noktalar[0].OF) return noktalar[0][alan];
  for (let i = 1; i < noktalar.length; i++) if (of <= noktalar[i].OF) { const a = noktalar[i - 1], b = noktalar[i], u = (of - a.OF) / (b.OF - a.OF); return a[alan] + (b[alan] - a[alan]) * u; }
  return noktalar[noktalar.length - 1][alan];
}
/** Tablodaki en yüksek değerin yeri (parabol inceltmesiyle). */
export function tepe(noktalar, alan) {
  let i = 0; noktalar.forEach((p, k) => { if (p[alan] > noktalar[i][alan]) i = k; });
  if (i === 0 || i === noktalar.length - 1) return { OF: noktalar[i].OF, deger: noktalar[i][alan] };
  const [a, b, c] = [noktalar[i - 1], noktalar[i], noktalar[i + 1]];
  const d = (a[alan] - c[alan]) / (2 * (a[alan] - 2 * b[alan] + c[alan]));
  const h = (c.OF - a.OF) / 2;
  return { OF: b.OF + d * h, deger: b[alan] - 0.25 * (a[alan] - c[alan]) * d };
}

/** Stokiyometrik O/F (kütlece): tam yanma CO₂ + H₂O + N₂ için gereken oksitleyici / yakıt. */
export const STOKIYOMETRI = Object.freeze({
  LOX_LH2: 15.9994 / 2.01588,                                         // H₂ + ½O₂  → 7,94
  LOX_CH4: 2 * 31.9988 / 16.04246,                                    // CH₄ + 2O₂ → 3,99
  LOX_RP1: (1 + 1.95 / 4) * 31.9988 / 13.976183,                      // CH1,95 + 1,4875 O₂ → 3,41
  NTO_MMH: 1.25 * 92.011 / 46.07174,                                  // CH₆N₂ + 1,25 N₂O₄ (5 O) → 2,50
  N2O_HTPB: (2 * 213.8 + 323.0 / 2 - 4.6) * 44.0128 / (213.8 * 12.0107 + 323.0 * 1.00794 + 4.6 * 15.9994 + 2.3 * 14.0067),   // → 8,58
});

/** İkili (çift yakıtlı) sistemler: hesap tablosu + depolama. refOF: RPL PropellantPair.reference_oxidizer_fuel_ratio. */
export const IKILI = Object.freeze([
  { id: 'LOX_LH2', ad: 'LOX / LH₂', kisa: 'LOX/LH₂', renk: '#48a7fe', ox: 'LOX', fu: 'LH2', refOF: 5.55157, tur: 'kriyojenik', atesleme: 'ateşleyici gerekir',
    zehir: 'düşük (boğulma, soğuk yanığı)', depolama: 'derin kriyojenik; kaynama kaybı (boil-off) sürekli', ornek: 'RS-25, RL10, Vulcain' },
  { id: 'LOX_CH4', ad: 'LOX / CH₄', kisa: 'LOX/CH₄', renk: '#40dbaa', ox: 'LOX', fu: 'LCH4', refOF: 3.4, tur: 'kriyojenik', atesleme: 'ateşleyici gerekir',
    zehir: 'düşük (yanıcı gaz)', depolama: 'iki sıvı da ≈ 90–112 K; ortak bölmeli tank kolay', ornek: 'Raptor, BE-4' },
  { id: 'LOX_RP1', ad: 'LOX / RP-1', kisa: 'LOX/RP-1', renk: '#fd9e6f', ox: 'LOX', fu: 'RP1', refOF: 2.7, tur: 'yarı kriyojenik', atesleme: 'ateşleyici (TEA-TEB) gerekir',
    zehir: 'düşük–orta (kerosen buharı)', depolama: 'yakıt oda sıcaklığında; is (kok) birikimi', ornek: 'Merlin, RD-180, F-1' },
  { id: 'NTO_MMH', ad: 'NTO / MMH', kisa: 'NTO/MMH', renk: '#e371b5', ox: 'NTO', fu: 'MMH', refOF: 1.65, tur: 'depolanabilir, hipergolik', atesleme: 'temasla tutuşur (hipergolik)',
    zehir: 'çok yüksek — SCAPE giysisiyle elleçlenir', depolama: 'yıllarca oda sıcaklığında', ornek: 'Apollo SPS, Draco, uydu motorları' },
  { id: 'N2O_HTPB', ad: 'N₂O / HTPB', kisa: 'N₂O/HTPB', renk: '#fec829', ox: 'N2O', fu: 'HTPB', refOF: 7.5, tur: 'hibrit', atesleme: 'ateşleyici gerekir',
    zehir: 'düşük (N₂O ayrışması ekzotermik — tank güvenliği)', depolama: 'N₂O kendi buhar basıncında (5 MPa, 20 °C); yakıt katı', ornek: 'SpaceShipOne, öğrenci motorları' },
]);

/** Yayın değerleri (hesap tablosunda olmayanlar). İçi boş nokta olarak çizilir. */
export const YAYIN = Object.freeze([
  { id: 'APCP', ad: 'APCP (katı)', kisa: 'APCP', renk: '#55dcfe', rho: 1813, IspVak: 322, Tc: null, tur: 'katı kompozit', atesleme: 'piroteknik ateşleyici',
    zehir: 'orta (HCl egzozu); AP sınıf 1.3 patlayıcı', depolama: 'motor içinde döküm; yıllarca', ornek: 'STAR-48BV, SRB',
    not: 'AP/Al/HTPB, %18 Al, %22 polimer hacmi; CEA kuramsal vakum Isp ε = 54,8 (şekil 3\'ten ≈ 322 s okundu); STAR-48BV teslim edilen 292,1 s; yığın yoğunluk 1,813 g/cm³',
    kaynak: 'Kibbey, "New Solid Propellant Additives: Evaluation for NASA Mission Use Cases", NASA MSFC, NTRS 20240015535, Tablo 1 ve Şekil 3', dogrulandi: true, temel: 'kuramsal (CEA)' },
  { id: 'N2H4', ad: 'Hidrazin (tek)', kisa: 'N₂H₄', renk: '#55dcfe', rho: 1004, IspVak: 220, Tc: null, tur: 'tek yakıtlı', atesleme: 'katalizör (Ir/Al₂O₃)',
    zehir: 'çok yüksek — SCAPE', depolama: 'oda sıcaklığı; donma 2 °C', ornek: 'uydu ve RCS iticileri',
    not: 'GSFC görev analizlerinde kullanılan sistem Isp\'si 220 s', kaynak: 'Cardiff, Mulkey & Bacha, "An Analysis of Green Propulsion Applied to NASA Missions", Space Propulsion 2014, Tablo 1', dogrulandi: true, temel: 'sistem (teslim)' },
  { id: 'AFM315E', ad: 'AF-M315E (ASCENT)', kisa: 'AF-M315E', renk: '#55dcfe', rhoOran: 1.5, IspVak: 250, Tc: null, tur: 'yeşil tek yakıtlı (HAN)', atesleme: 'ısıtılmış katalizör',
    zehir: 'düşük — SCAPE gerekmez', depolama: 'oda sıcaklığı; donmaz, camsılaşır', ornek: 'GPIM (2019)',
    not: 'Isp 250 s; hidrazinden %50 yoğun', kaynak: 'Cardiff, Mulkey & Bacha 2014, s. 2', dogrulandi: true, temel: 'modellenmiş' },
  { id: 'LMP103S', ad: 'LMP-103S', kisa: 'LMP-103S', renk: '#55dcfe', rhoOran: 1.3, IspVak: 246, Tc: null, tur: 'yeşil tek yakıtlı (ADN)', atesleme: 'ısıtılmış katalizör',
    zehir: 'düşük — SCAPE gerekmez', depolama: 'oda sıcaklığı', ornek: 'PRISMA (2010), SkySat',
    not: 'Isp 246 s; hidrazinden %30 yoğun', kaynak: 'Cardiff, Mulkey & Bacha 2014, s. 2', dogrulandi: true, temel: 'modellenmiş' },
]);

/** Veri tablosunu yükler ve atlas kayıtlarını kurar (tarayıcı: fetch; node: verilen JSON). */
export function atlasKur(veri) {
  const kayit = [];
  for (const s of IKILI) {
    const T = veri.taramalar[s.id];
    const n = T.noktalar;
    const o = SIVI[s.ox], f = SIVI[s.fu];
    const g = (alan) => araDeger(n, s.refOF, alan);
    kayit.push({
      ...s, kaynakTur: 'hesap', pc: T.pc_Pa, noktalar: n,
      rhoOx: o.rho, rhoFu: f.rho, Tox: o.T, Tfu: f.T,
      rho: yiginYogunluk(s.refOF, o.rho, f.rho),
      IspVak: g('Isp_vak_s'), IspSl: g('Isp_sl_s'), Tc: g('Tc_K'), M: g('M_g_mol'), gamma: g('gamma_donmus'), cstar: g('cstar_m_s'),
      tepeVak: tepe(n, 'Isp_vak_s'), tepeSl: tepe(n, 'Isp_sl_s'), stok: STOKIYOMETRI[s.id],
    });
  }
  const tek = veri.tek_yakit;
  const h98 = tek.H2O2.H2O2_98;
  kayit.push({ id: 'H2O2', ad: 'H₂O₂ %98 (tek)', kisa: 'H₂O₂ %98', renk: '#55dcfe', kaynakTur: 'hesap', rho: SIVI.H2O2.rho, IspVak: h98.Isp_vak_s, Tc: h98.Tc_K, M: h98.M_g_mol, gamma: h98.gamma_donmus, cstar: h98.cstar_m_s,
    tur: 'tek yakıtlı', atesleme: 'gümüş/platin katalizör', zehir: 'orta — yakıcı, kendiliğinden ayrışma', depolama: 'oda sıcaklığı; pasifleştirilmiş tank', ornek: 'Black Arrow, Soyuz türbin gazı',
    not: `tam ayrışma, donmuş, ε = ${h98.eps}, pc = ${h98.pc_Pa / 1e6} MPa` });
  for (const y of YAYIN) {
    const rho = y.rho ?? y.rhoOran * SIVI.N2H4.rho;
    kayit.push({ ...y, kaynakTur: 'yayın', rho });
  }
  for (const k of kayit) { k.rhoIsp = k.rho * k.IspVak / 1000; }   // g/cm³ · s
  return kayit;
}

/** Aynı tank hacmi → Δv (Tsiolkovsky): m_p = ρ V, Δv = g₀ Isp ln((m_kuru + m_p) / m_kuru). */
export const tankDv = (rho, isp, V, mKuru) => G0 * isp * Math.log((mKuru + rho * V) / mKuru);
/** Kibbey (NTRS 20240015535) Denk. 3: kuru kütle hacimle orantılı → f_i = f_ref ρ_ref/ρ. */
export const kibbeyDv = (isp, rho, { rhoRef, fRef, yukOrani }) => -G0 * isp * Math.log(1 - (1 - yukOrani) / (1 + fRef * rhoRef / rho));
