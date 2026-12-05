/* model.mjs — roket_parca_3b SAF modeli (THREE yok, DOM yok; denetim.mjs Node'da aynı dosyayı sınar).
 * Sayfadaki her canlı sayı buradan gelir. Etiketler: 'kaynak' (alıntı), 'türetim' (korunum / kapalı biçim),
 * 'varsayım' (model girdisi, gerçek donanım verisi değil), 'gösterim' (görsel anlatım zamanlaması).
 *   motor ve çevrim        roket_motor_ortak/cevrim.mjs (F-1 örnek GG motoru, Wikipedia, erişim 2026-11-13) — kaynak
 *   başlatma dizisi        roket_3b_ortak/parca/yasa.mjs BASLATMA — gösterim zamanları
 *   regülatör / COPV       yasa.mjs regulatorDenge, copvBasinci — türetim + varsayım boyutlar
 *   enjektör               roket_motor_enjektorler/enj-model.mjs (delikHizi, carpismaAcisi, girdap çözümü)
 *   turbopompa             roket_motor_turbopompa/tp-model.mjs (Euler, NPSH, SP-8109 aralıkları)
 * Erişim tarihi (bu sayfa için okunan/yeniden kullanılan kaynaklar): 2026-12-04. */
import { yumusak, kureselAlan, kelebekAlan, cekValfKalkma, CEK_VALF, siviDebi, regulatorDenge, regulatorSabitleri, REGULATOR, copvBasinci, copvSuresi, COPV, baslatmaDurumu, milAcisi, HELYUM, kritikOran } from '../roket_3b_ortak/parca/yasa.mjs';
import { cevrimCoz, MOTORLAR, YOGUNLUK } from '../roket_motor_ortak/cevrim.mjs';
import * as ENJ from '../roket_motor_enjektorler/enj-model.mjs';
import * as TP from '../roket_motor_turbopompa/tp-model.mjs';

export { baslatmaDurumu, milAcisi, regulatorDenge, REGULATOR, COPV, HELYUM };
const kel = (x, a, b) => Math.min(b, Math.max(a, x));

/* ── 1. sistem: GG çevrimi güç dengesi (F-1 örneği) ── */
export const SISTEM = Object.freeze({ bitis: 12, donukT: 4.2 });
export function sistemSayilari(t, cevrim = 'gg') {
  const anahtar = cevrim === 'kademeli' ? 'kademeli-oks' : cevrim === 'genlestirici' ? 'genlestirici' : 'gg';
  const C = cevrimCoz(anahtar), d = baslatmaDurumu(t, cevrim);
  return { C, d, pc: C.pc * d.oda, devirOran: d.devir, Ppompa: C.Ppompa * d.devir ** 3, Pturbin: C.Pturbin * d.devir ** 3, mOda: C.m * d.oda, ggKesri: C.ggKesri ?? 0 };
}

/* ── 2. vanalar: tek döngü (8 s) — gösterim zamanlaması; debi varsayım koşulda ── */
export const VANA_DONGU = 8;
export const vanaAcikligi = (t) => { const u = ((t % VANA_DONGU) + VANA_DONGU) % VANA_DONGU; return yumusak(1.0, 2.6, u) * (1 - yumusak(5.0, 6.6, u)); };
export const cekValfDp = (t) => { const u = ((t % VANA_DONGU) + VANA_DONGU) % VANA_DONGU; return CEK_VALF.pAcma * 3.4 * Math.sin(Math.PI * u / VANA_DONGU) ** 2; };
export const piroAtes = (t) => (((t % VANA_DONGU) + VANA_DONGU) % VANA_DONGU) - 1.5;
/* her vana için varsayım çalışma koşulu: anma çapı D, akışkan, Δp, Cd */
export const VANA_KOSUL = Object.freeze({
  kuresel: { D: 0.1, akiskan: 'LOX', rho: YOGUNLUK.LOX, dp: 0.3e6, Cd: 0.9 },
  kelebek: { D: 0.15, akiskan: 'RP-1', rho: YOGUNLUK['RP-1'], dp: 0.2e6, Cd: 0.7 },
  solenoid: { D: 0.02, akiskan: 'He', dYuva: 0.003, p1: 2.5e6, T: 250, Cd: 0.8 },
  cek: { D: 0.05, akiskan: 'He', p1: 2.5e6, T: 250, Cd: 0.75 },
  piro: { D: 0.012, akiskan: 'RP-1', rho: YOGUNLUK['RP-1'], dp: 1.0e6, Cd: 0.8 },
});
export function vanaSayilari(tur, { acik = 1, dp = 0, ates = -1 } = {}) {
  const K = VANA_KOSUL[tur];
  if (tur === 'kuresel' || tur === 'kelebek') {
    const oran = tur === 'kuresel' ? kureselAlan(acik) : kelebekAlan(acik), A = Math.PI * K.D ** 2 / 4 * oran;
    return { oran, debi: siviDebi(K.Cd, A, K.rho, K.dp), aciDer: (1 - acik) * 90 };
  }
  if (tur === 'solenoid') { const A = Math.PI * K.dYuva ** 2 / 4 * acik; return { oran: acik, debi: gazDebisiHe(K.Cd, A, K.p1, K.p1 * 0.4, K.T) }; }
  if (tur === 'cek') { const k = cekValfKalkma(dp); return { oran: k, kalkma: k, dp }; }
  const acil = ates < 0 ? 0 : yumusak(0.25, 0.4, ates), A = Math.PI * K.D ** 2 / 4 * acil;
  return { oran: acil, debi: siviDebi(K.Cd, A, K.rho, K.dp), ates };
}
function gazDebisiHe(Cd, A, p1, p2, T) {
  const g = HELYUM.gamma, oran = Math.max(p2 / p1, kritikOran(g)), psi = Math.sqrt((2 * g / (g - 1)) * (oran ** (2 / g) - oran ** ((g + 1) / g)));
  return Cd * A * p1 * psi / Math.sqrt(HELYUM.R * T);
}

/* ── 3. regülatör: COPV boşalması 12 s'lik döngüye sıkıştırılır (gösterim) ── */
export const REG_DONGU = 12;
export const REG_P_SON = 2.4e6;                      // döngü sonu COPV basıncı: regülatörün düştüğü bölgeyi de göstermek için (varsayım)
export const REG_SURE = copvSuresi({ ...COPV, pSon: REG_P_SON });   // p0 → REG_P_SON gerçek süre, s (türetim)
export function regulatorZamani(t) { const u = ((t % REG_DONGU) + REG_DONGU) % REG_DONGU; return yumusak(0.6, REG_DONGU - 1.2, u) * REG_SURE; }
export function regulatorSayilari({ tGercek = null, p1 = null } = {}) {
  const S = regulatorSabitleri(), pg = p1 ?? copvBasinci(tGercek ?? 0).p, d = regulatorDenge(pg, REGULATOR, S);
  return { p1: pg, ...d, sapma: d.p2 / REGULATOR.pAyar - 1, S, tGercek };
}

/* ── 4. enjektörler (enj-model.mjs) ── */
export const ENJ_GIRDI = Object.freeze({
  girdap: { tip: 'girdap', cift: 'LOX-RP1', s: 0.2, d: 0.004, yariAci: 0, mom: 1.6 },
  ikili: { tip: 'karsit', cift: 'LOX-RP1', s: 0.2, d: 0.0018, yariAci: 30 * Math.PI / 180, mom: 1.4 },
  uclu: { tip: 'uclu', cift: 'LOX-RP1', s: 0.2, d: 0.0016, yariAci: 30 * Math.PI / 180, mom: 1.6 },
  pintle: { tip: 'pintle', cift: 'LOX-RP1', s: 0.2, d: 0.0025, yariAci: 0, mom: 1.0 },
});
export function enjektorSayilari(tur, sertlik = null) {
  const g = { ...ENJ_GIRDI[tur === 'kafa' ? 'girdap' : tur] }; if (sertlik != null) g.s = sertlik;
  return ENJ.hesapla(g);
}
export const ENJ_DONGU = 6;

/* ── 5. turbopompa (tp-model.mjs, temsilî kerosen pompası 'RP-1' — bütün tasarım noktası varsayım) ── */
export const TP_GEO = TP.boyutlandir('RP-1');
export function turbopompaSayilari(devirOran = 1, pGir = null) {
  const T = TP.TASARIM['RP-1'], N = T.N * devirOran, pg = pGir ?? T.pGir;
  const s = TP.hesapla(TP_GEO, { N, mdot: T.mdot * devirOran, pGir: pg, Tgir: 293 });
  return { N, pGir: pg, ...s, T, kavitasyon: kavitasyonOrani(s.pay) };
}
/** NPSH payından (NPSHa / NPSHr) görsel kabarcık oranı: pay ≥ 1,10 → 0; pay ≤ 0,85 → 1 (gösterim eşlemesi). */
export const kavitasyonOrani = (pay) => kel((1.1 - pay) / 0.25, 0, 1);
export const turbopompaAcisi = (t, omegaGorsel = 14) => omegaGorsel * t;      // görsel devir (gösterim): gerçek 30 000 dev/dk görünmez

/* ── 6. ateşleme ── TEA-TEB yeşili ve flaş ignition-model'den (yasa.mjs üzerinden) */
export const ATES_DONGU = 6;
export const atesZamani = (t) => (((t % ATES_DONGU) + ATES_DONGU) % ATES_DONGU) - 1.0;

/* ── 7. gimbal: daire süpürme (gösterim), açı sınırı varsayım ── */
export const GIMBAL = Object.freeze({ sinirDer: 6, dongu: 8 });
export function gimbalAcilari(t, genlikDer = GIMBAL.sinirDer) {
  const f = 2 * Math.PI * t / GIMBAL.dongu, a = genlikDer * Math.PI / 180;
  return { yunus: a * Math.sin(f), sapma: a * Math.sin(2 * f) * 0.6 };
}

export { MOTORLAR, kel };
