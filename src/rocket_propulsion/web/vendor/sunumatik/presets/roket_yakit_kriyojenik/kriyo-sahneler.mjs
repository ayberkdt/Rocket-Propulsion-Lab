/* kriyo-sahneler.mjs — Kriyojenik itkiler sayfasının 2B tuval sahneleri. Hesap kriyo-model.mjs (saf; denetim.mjs sınar),
   akışkan verisi veri/nist-doyma.json (NIST WebBook SRD 69). Kabuk ve çizim yardımcıları ../roket_yakit_atlas/.

   Örnek tank (ORNEK) bir VARSAYIMDIR: sayfanın amacı gerçek bir aracı yeniden üretmek değil, bağıntıların büyüklük
   mertebesini göstermektir. Varsayılan her sayı panelde "varsayım" diye ilan edilir; akışkan özellikleri NIST'tendir.
   Çalkalanma bu sayfada yoktur (komşu: ../fluid_propellant_slosh). */

import * as M from './kriyo-model.mjs';
import { IKILI } from '../roket_yakit_atlas/atlas-veri.mjs';
import { R, clamp, lerp, smooth, sayi, binlik, link, tuval, alan, faz, yaz, olc, kutu, grafik, guzelTikler, egri, nokta, imlec, cubuk, etiketleriDiz, dugmeGrubu, secimKutusu, inferno, rgb, hexRgb, darMi, sahneBoy, ikiBlok, etiket } from '../roket_yakit_atlas/ry-cizim.mjs';

let A = null;
async function yukle() {
  if (A) return;
  const r = await fetch(new URL('./veri/nist-doyma.json', import.meta.url));
  if (!r.ok) throw new Error(`veri/nist-doyma.json okunamadı (${r.status})`);
  A = M.modelKur(await r.json());
}
/* ───────── örnek tank ve yalıtım: VARSAYIMLAR (panelde ilan edilir) ───────── */
const ORNEK = Object.freeze({
  m: 20000,          // kg toplam yakıt (örnek)
  R: 2.0,            // m tank yarıçapı (örnek)
  p: 150e3,          // Pa ullage basıncı (örnek)
  kKopuk: 0.02,      // W/m·K püskürtme köpük iletkenliği — tipik büyüklük, bu oturumda kaynaktan okunmadı
  tKopuk: 0.025,     // m köpük kalınlığı (örnek)
  eps: 0.03,         // MLI kalkan yayıcılığı — tipik büyüklük, doğrulanmadı
  N: 30,             // MLI kalkan sayısı (örnek)
  Ts: 300,           // K sıcak taraf (örnek)
  pTahliye: 300e3,   // Pa tahliye ayarı (örnek)
  mDuvar: 1500,      // kg tank duvarı kütlesi (örnek)
  cDuvar: 500,       // J/kg·K duvarın 20–300 K ortalama özgül ısısı — kaba varsayım, doğrulanmadı
});
const refOF = (id) => IKILI.find((k) => k.id === id).refOF;        // RPL başvuru O/F (atlas ile aynı)
const CIFT = { LH2: { yakit: 'parahidrojen', of: refOF('LOX_LH2'), ad: 'LOX / LH₂', renk: R.k1 }, CH4: { yakit: 'metan', of: refOF('LOX_CH4'), ad: 'LOX / CH₄', renk: R.k3 } };
const AKIS = [['parahidrojen', 'LH₂ (para)', R.k1], ['oksijen', 'LOX', R.k2], ['metan', 'LCH₄', R.k3], ['azot', 'LN₂', R.baglam]];
const akRenk = (id) => AKIS.find((a) => a[0] === id)[2];
const qYalitim = (yal, Tc, N = ORNEK.N) => (yal === 'kopuk' ? M.kopukAkisi(ORNEK.kKopuk, ORNEK.tKopuk, ORNEK.Ts, Tc) : M.mliAkisi(N, ORNEK.eps, ORNEK.Ts, Tc));
const sicakRenk = (T, alfa = 1) => rgb(inferno(0.16 + 0.78 * clamp(Math.log(T / 14) / Math.log(300 / 14), 0, 1)), alfa);
const NIST = `akışkan özellikleri NIST Chemistry WebBook SRD 69 (${link('https://webbook.nist.gov/chemistry/fluid/', 'webbook.nist.gov/chemistry/fluid')}): doyma satırları Rocket Propulsion Lab başvuru dosyasından (erişim 2026-10-25), normal kaynama noktası, kritik nokta, üçlü nokta ve Antoine katsayıları 2026-11-14'te okundu`;
const VARSAYIM = `Örnek tank ve yalıtım sayıları varsayımdır: ${binlik(ORNEK.m)} kg yakıt, çap ${sayi(2 * ORNEK.R, 0)} m, ullage ${sayi(ORNEK.p / 1000, 0)} kPa, köpük k = ${sayi(ORNEK.kKopuk, 2)} W/m·K × ${sayi(ORNEK.tKopuk * 1000, 0)} mm, MLI ε = ${sayi(ORNEK.eps, 2)} × ${ORNEK.N} kalkan, sıcak taraf ${ORNEK.Ts} K (k ve ε tipik büyüklüklerdir, bu çalışmada kaynaktan okunmadı).`;

/** Ortak perdeli tankın ısı dengesi. */
function tankDurumu(ciftId, yal) {
  const C = CIFT[ciftId], O = A.oksijen, F = A[C.yakit];
  const h = M.tankHacimleri(ORNEK.m, C.of, O.nbp.rho_s, F.nbp.rho_s);
  const gO = M.kapsul(h.VO, ORNEK.R), gF = M.kapsul(h.VF, ORNEK.R), Ap = 2 * Math.PI * ORNEK.R ** 2;      // perde: bir yarım küre
  const TO = O.TDoyma(ORNEK.p), TF = F.TDoyma(ORNEK.p);
  const QO = qYalitim(yal, TO) * Math.max(Ap, gO.A - Ap), QF = qYalitim(yal, TF) * Math.max(Ap, gF.A - Ap);
  const Qp = M.kopukAkisi(ORNEK.kKopuk, ORNEK.tKopuk, TO, TF) * Ap;                                          // LOX → yakıt (TO > TF ise +)
  const kF = M.kaynama(Math.max(0, QF + Qp), F.hfg(TF), F.rhoS(TF), h.VF), kO = M.kaynama(Math.max(0, QO - Qp), O.hfg(TO), O.rhoS(TO), h.VO);
  return { C, O, F, h, gO, gF, Ap, TO, TF, QO, QF, Qp, kF, kO };
}

export async function sahneYap(id, B) {
  await yukle();
  const s = SAHNELER[id](B);
  s.boyut ??= () => sahneBoy(B, s.darBoy ?? 820);
  return s;
}

const SAHNELER = {
  /* ═════════════ 1a · Tank kesiti ═════════════ */
  tank(B) {
    let cift = 'LH2', yal = 'kopuk';
    const d0 = tankDurumu('LH2', 'kopuk');
    return {
      anaFikir: `Ortak perdeli LOX/LH₂ tankında hidrojen tankı hacmin %${sayi(100 * d0.h.VF / (d0.h.VF + d0.h.VO), 0)}'ini kaplar; ${sayi(ORNEK.tKopuk * 1000, 0)} mm köpükle rampada saatte ${sayi(d0.kF.mdot * 3600, 0)} kg LH₂ kaynar (günde yükün %${sayi(d0.kF.gunlukYuzde, 0)}'i) — bu yüzden kalkışa dek sürekli tamamlanır.`,
      ozet: 'Ortak perdeli (common bulkhead) kriyojenik tankın boyuna kesiti: üstte yakıt, altta LOX; renk sıcaklıktır (logaritmik ölçek). Duvardan sızan ısı sıvıyı kaynatır (kabarcıklar), buhar ullage basıncını yükseltir, tahliye vanası fazlasını atar; basınçlandırma hattı helyum ya da otojen gazla ullage basıncını tutar.',
      buyukAd: 'Yakıt kaynama kaybı',
      olculer: [['qf', 'Yakıt tankına ısı', true], ['qo', 'LOX tankına ısı'], ['qp', 'Ortak perdeden (LOX → yakıt)'], ['mf', 'Yakıt kaynama debisi'], ['mo', 'LOX kaynama debisi'], ['ts', 'T_doyma (yakıt · LOX)'], ['v', 'Hacim (yakıt · LOX)']],
      isaretler: [
        { no: 1, baslik: 'Ortak perde', metin: 'İki tank tek bir kubbeyi paylaşır: ara gövde kalkar, araç kısalır ve hafifler. Bedeli: iki sıvı arasında ısı köprüsü. LOX (≈ 94 K) daha soğuk yakıta ısı verir; perde yalıtılmazsa LH₂ tarafı LOX\'u donma noktasının (54,33 K) altına çeker.' },
        { no: 2, baslik: 'Ullage ve tahliye', metin: 'Sıvının üstündeki buhar boşluğu (ullage) doyma basıncındadır. Kaynayan sıvı basıncı yükseltir; tahliye (vent) vanası ayar basıncında açılır. Motor çalışırken boşalan hacmi basınçlandırma gazı doldurur: helyum ya da motordan dönen sıcak yakıt/oksitleyici buharı (otojen).' },
        { no: 3, baslik: 'Yalıtım', metin: 'Yerde ve atmosferde püskürtme köpük (hava yoğuşmasını ve buzlanmayı da önler); vakumda çok katmanlı yalıtım (MLI) ışınımı kalkan sayısıyla böler. Karşılaştırma 2a ve 3a sahnelerinde.' },
      ],
      yontem: `Hacimler: m_O = m·r/(1+r), m_F = m/(1+r) (r = RPL başvuru O/F), ρ normal kaynama noktasında (NIST). Tanklar yarım küre başlıklı silindir; ortak perde bir yarım küre (2πR²). Duvar akısı q = k·ΔT/t (köpük) ya da σΔT⁴/((N+1)(2/ε−1)) (MLI); perde akısı aynı köpük varsayımıyla k·(T_LOX − T_yakıt)/t. Kaynama ṁ = Q̇/h_fg, T ve h_fg ullage basıncındaki doyma değerleri. Çizimde tank boyları hacim oranındadır; kubbeler, hatlar, kabarcık ve buhar şematiktir. ${VARSAYIM}`,
      kaynak: `${NIST}. Yalıtım bağıntıları: tek boyutlu iletim ve gri paralel plaka ışınımı (ders kitabı bağıntıları; denetim.mjs N = 0 sınırını ve sayısal kalkan çözümünü sınar).`,
      denetim(kap) {
        secimKutusu(kap, 'Yakıt', [['LH2', 'LOX / LH₂'], ['CH4', 'LOX / CH₄']], cift, (v) => { cift = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Yalıtım', [['kopuk', `Köpük ${sayi(ORNEK.tKopuk * 1000, 0)} mm (yer)`], ['mli', `MLI ${ORNEK.N} kalkan (vakum)`]], yal, (v) => { yal = v; B.yenidenCiz(); });
      },
      darBoy: 1180,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 20, sol: 16, sag: 16 } : { alt: 30, sol: 24, sag: 24 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.56, ara: 40, darOran: 0.62, darAra: 30 });
        const d = tankDurumu(cift, yal), tt = (B.azalt || B.disa) && !B.q.has('t') ? 1.3 : t;
        /* ── tank geometrisi (px) ── */
        const y0 = Lb.y + 46, y1 = Lb.y + Lb.h - 58, Hp = y1 - y0, rw = Math.min(Lb.w * (dar ? 0.19 : 0.17), Hp * 0.2), cx = Lb.x + (dar ? rw + 46 : Lb.w * 0.3), dh = rw * 0.62;
        const yb = y1 - dh - (Hp - 2 * dh) * d.h.VO / (d.h.VO + d.h.VF);                 // perdenin tabanı: boy oranı = hacim oranı
        const yF = y0 + dh + (yb - y0 - dh) * 0.07, yO = yb + (y1 - yb) * 0.16;            // sıvı düzeyleri (şematik ullage payı)
        const govde = new Path2D(); govde.ellipse(cx, y0 + dh, rw, dh, 0, Math.PI, 2 * Math.PI); govde.lineTo(cx + rw, y1 - dh); govde.ellipse(cx, y1 - dh, rw, dh, 0, 0, Math.PI); govde.closePath();
        const bolme = new Path2D(); bolme.ellipse(cx, yb, rw, dh * 0.8, 0, Math.PI, 2 * Math.PI); bolme.lineTo(cx + rw, y1 - dh); bolme.ellipse(cx, y1 - dh, rw, dh, 0, 0, Math.PI); bolme.closePath();
        /* yalıtım: gövdenin dışında bant */
        c.save(); c.lineWidth = yal === 'kopuk' ? 11 : 9; c.strokeStyle = yal === 'kopuk' ? 'rgba(214,170,110,.42)' : 'rgba(216,179,106,.20)'; c.stroke(govde);
        if (yal === 'mli') { c.lineWidth = 1; c.strokeStyle = 'rgba(236,214,150,.8)'; for (const k of [-3.5, -1.2, 1.2, 3.5]) { c.save(); c.translate(cx, (y0 + y1) / 2); c.scale(1 + k / rw, 1 + k / (Hp / 2)); c.translate(-cx, -(y0 + y1) / 2); c.stroke(govde); c.restore(); } }
        c.restore();
        /* iç dolgular */
        const TFb = d.F.nbp.T_K, TOb = d.O.nbp.T_K;                                        // yığın: 1 atm'de doymuş yüklenmiş sıvı
        c.save(); c.clip(govde);
        c.fillStyle = sicakRenk(d.TF, 0.5); c.fillRect(cx - rw, y0, 2 * rw, y1 - y0);        // yakıt ullage (doymuş buhar)
        let g = c.createLinearGradient(0, yF, 0, yF + (yb - yF) * 0.3); g.addColorStop(0, sicakRenk(d.TF + (d.TF - TFb) * 3)); g.addColorStop(1, sicakRenk(TFb));   // tabakalaşma (renk farkı görünür olsun diye ×4 büyütülmüş)
        c.fillStyle = g; c.fillRect(cx - rw, yF, 2 * rw, y1 - yF);
        c.save(); c.clip(bolme);
        c.fillStyle = sicakRenk(d.TO, 0.5); c.fillRect(cx - rw, yb - dh, 2 * rw, y1 - yb + dh);
        g = c.createLinearGradient(0, yO, 0, yO + (y1 - yO) * 0.3); g.addColorStop(0, sicakRenk(d.TO + (d.TO - TOb) * 3)); g.addColorStop(1, sicakRenk(TOb));
        c.fillStyle = g; c.fillRect(cx - rw, yO, 2 * rw, y1 - yO);
        c.restore();
        /* kaynama kabarcıkları: duvar boyunca çekirdeklenir, yükselir; sayı ∝ kaynama debisi */
        const kabar = (yUst, yAlt, mdot, tohum) => { const n = clamp(Math.round(6 + mdot * 3600 / 4), 5, 46); c.fillStyle = 'rgba(236,231,220,.75)';
          for (let i = 0; i < n; i++) { const a = ((i * 0.618 + tohum) % 1), yan = i % 2 ? 1 : -1, ph = (tt * (0.22 + 0.2 * a) + a * 7) % 1, yy = yAlt - (yAlt - yUst) * ph; if (yy < yUst + 3) continue;
            c.beginPath(); c.arc(cx + yan * (rw - 5 - 16 * ph * a) + Math.sin(tt * 3 + i) * 1.5, yy, 1.2 + 1.6 * ph, 0, 2 * Math.PI); c.fill(); } };
        kabar(yF, yb - dh * 0.4, d.kF.mdot, 0.13); kabar(yO, y1 - dh * 0.5, d.kO.mdot, 0.57);
        /* sıvı yüzeyleri */
        c.strokeStyle = 'rgba(236,231,220,.85)'; c.lineWidth = 1.2; for (const yy of [yF, yO]) { c.beginPath(); for (let x = cx - rw; x <= cx + rw; x += 4) c.lineTo(x, yy + Math.sin(x * 0.12 + tt * 2.2) * 1.2); c.stroke(); }
        c.restore();
        /* girdap önleyici (LOX çıkışı) + çıkış hattı */
        c.strokeStyle = '#8c919b'; c.lineWidth = 1.6; c.beginPath(); c.moveTo(cx - 12, y1 - 9); c.lineTo(cx + 12, y1 - 9); c.moveTo(cx, y1 - 17); c.lineTo(cx, y1 - 2); c.moveTo(cx - 8, y1 - 15); c.lineTo(cx + 8, y1 - 3); c.moveTo(cx + 8, y1 - 15); c.lineTo(cx - 8, y1 - 3); c.stroke();
        c.strokeStyle = '#5d6472'; c.lineWidth = 5; c.beginPath(); c.moveTo(cx, y1); c.lineTo(cx, y1 + 26); c.stroke();
        /* yakıt besleme hattı: perdenin kenarından dışarı, gövde boyunca aşağı */
        c.lineWidth = 4; c.beginPath(); c.moveTo(cx - rw + 2, yb - 6); c.lineTo(cx - rw - 16, yb - 6); c.lineTo(cx - rw - 16, y1 + 26); c.stroke();
        /* gövde ve perde çizgisi */
        c.strokeStyle = '#aeb4c0'; c.lineWidth = 2; c.stroke(govde);
        c.strokeStyle = R.vurgu; c.lineWidth = 3; c.beginPath(); c.ellipse(cx, yb, rw, dh * 0.8, 0, Math.PI, 2 * Math.PI); c.stroke();
        /* tahliye vanası (üstte) ve buhar; basınçlandırma hattı */
        c.strokeStyle = '#5d6472'; c.lineWidth = 4; c.beginPath(); c.moveTo(cx - rw * 0.35, y0 + dh * 0.12); c.lineTo(cx - rw * 0.35, y0 - 20); c.stroke();
        c.fillStyle = '#aeb4c0'; c.beginPath(); c.moveTo(cx - rw * 0.35 - 7, y0 - 26); c.lineTo(cx - rw * 0.35 + 7, y0 - 14); c.lineTo(cx - rw * 0.35 + 7, y0 - 26); c.lineTo(cx - rw * 0.35 - 7, y0 - 14); c.closePath(); c.fill();
        for (let i = 0; i < 9; i++) { const ph = (tt * 0.6 + i / 9) % 1; c.fillStyle = `rgba(236,231,220,${0.5 * (1 - ph)})`; c.beginPath(); c.arc(cx - rw * 0.35 + Math.sin(i * 2.1) * 6 * ph, y0 - 28 - ph * 16, 2 + 3 * ph, 0, 2 * Math.PI); c.fill(); }
        c.strokeStyle = R.k6; c.lineWidth = 3; c.beginPath(); c.moveTo(cx + rw * 0.4, y0 - 26); c.lineTo(cx + rw * 0.4, y0 + dh * 0.5); c.stroke();
        c.beginPath(); c.moveTo(cx + rw * 0.4 - 8, y0 + dh * 0.5); c.lineTo(cx + rw * 0.4 + 8, y0 + dh * 0.5); c.stroke();
        /* ── sağda hizalı ad etiketleri: kılavuz çizgileri yatay, birbirini kesmez ── */
        const ex = cx + rw + (dar ? 26 : 44);
        const adlar = [
          [y0 - 20, cx - rw * 0.35 + 8, 'tahliye (vent) vanası'], [y0 + dh * 0.5, cx + rw * 0.4 + 9, 'basınçlandırma: He / otojen'], [(y0 + dh + yF) / 2 + 4, cx + rw * 0.2, `ullage · ${sayi(ORNEK.p / 1000, 0)} kPa`],
          [yF + 10, cx + rw * 0.5, `tabakalaşma: yüzey ${sayi(d.TF, 1)} K`], [(yF + yb) / 2, cx, `${d.F.ad} yığın ${sayi(TFb, 1)} K`], [yb - dh * 0.75, cx + rw * 0.3, 'ortak perde (yalıtımlı)'],
          [(yb + yO) / 2 + 2, cx + rw * 0.7, 'LOX ullage'], [(yO + y1) / 2, cx, `LOX yığın ${sayi(TOb, 1)} K`], [y1 - 9, cx + 13, 'girdap önleyici'], [y1 + 20, cx + 4, 'LOX çıkışı'],
        ].map(([y, x, metin]) => ({ x: ex, y, ax: x, ay: y, metin, renk: R.murekkep }));
        const dizili = etiketleriDiz(c, adlar, { boy: 12, aralik: 17, ymin: Lb.y + 8, ymax: Lb.y + Lb.h - 6, kalin: 400 });
        c.save(); c.strokeStyle = 'rgba(236,231,220,.45)'; c.lineWidth = 1; for (const e of dizili) { c.beginPath(); c.moveTo(e.ax, e.ay); c.lineTo(ex - 12, e.ay); c.lineTo(ex - 4, e.y); c.stroke(); } c.restore();
        if (dar) yaz(c, `◄ ${d.F.ad} besleme hattı`, cx - rw - 8, y1 + 40, { boy: 12, renk: R.soluk, hale: false });
        else yaz(c, `${d.F.ad} besleme`, cx - rw - 24, (yb + y1) / 2, { boy: 12, renk: R.soluk, hiza: 'right', hale: false });
        yaz(c, `${d.C.ad} · ${yal === 'kopuk' ? 'köpük' : 'MLI'} · boy oranı = hacim oranı`, Lb.x, Lb.y + Lb.h - 2, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* ── sağ blok: ısı akışları (W) ve kaynama ── */
        const bx = Rb.x, bw = Rb.w - 86, satirlar = [[`${d.F.ad} tankı duvarı`, d.QF, d.C.renk], ['LOX tankı duvarı', d.QO, R.k2], ['ortak perde (LOX → yakıt)', d.Qp, R.vurgu]];
        const qmax = Math.max(...satirlar.map((s) => Math.abs(s[1]))) * 1.05;
        yaz(c, 'Isı akışı (W) · çubuklar sıfırdan', bx, Rb.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        satirlar.forEach(([ad, v, renk], i) => { const y = Rb.y + 30 + i * 48; yaz(c, ad, bx, y + 10, { boy: 13, kalin: 500, hale: false }); cubuk(c, bx, y + 18, bw, 14, smooth(tt / 1.2) * Math.abs(v) / qmax, renk); yaz(c, `${binlik(v)} W`, bx + bw + 8, y + 30, { boy: 12, mono: true, hale: false }); });
        const ky = Rb.y + 30 + 3 * 48 + 14;
        const kt = kutu(c, [[`${d.F.ad} kaynama`, `${sayi(d.kF.mdot * 3600, 1)} kg/sa`], ['günlük kayıp', `%${sayi(d.kF.gunlukYuzde, 2)}`], ['LOX kaynama', `${sayi(d.kO.mdot * 3600, 1)} kg/sa`], ['günlük kayıp', `%${sayi(d.kO.gunlukYuzde, 2)}`], ['T_doyma yakıt', `${sayi(d.TF, 2)} K`], ['T_doyma LOX', `${sayi(d.TO, 2)} K`], ['O₂ üçlü noktası', `${sayi(d.O.uclu.T_K, 2)} K`]], bx, ky, { gen: Math.min(Rb.w, 300), baslik: `ullage ${sayi(ORNEK.p / 1000, 0)} kPa · ṁ = Q̇/h_fg` });
        const donar = d.TF < d.O.uclu.T_K;
        const ny = kt.y + kt.h + 24, satir = donar ? [`${d.F.ad} (${sayi(d.TF, 1)} K) O₂ üçlü noktasının (${sayi(d.O.uclu.T_K, 2)} K) altında:`, 'yalıtımsız perdede LOX donar.'] : [`LOX (${sayi(TOb, 2)} K) metanın üçlü noktasının (${sayi(A.metan.uclu.T_K, 2)} K)`, 'hemen altında: alt soğutulmuş LOX metanı dondurabilir.'];
        if (ny + 34 < Rb.y + Rb.h - 60) satir.forEach((s, i) => yaz(c, s, bx, ny + i * 17, { boy: 13, renk: i ? R.vurgu : R.murekkep, kalin: i ? 600 : 400, hale: false }));
        /* renk ölçeği (sıcaklık, log): sağ bloğun dibinde yatay şerit */
        const sw = Math.min(280, Rb.w - 10), sx = bx, sy0 = Rb.y + Rb.h - 30;
        for (let i = 0; i < sw; i += 2) { c.fillStyle = sicakRenk(14 * (300 / 14) ** (i / sw)); c.fillRect(sx + i, sy0, 2.5, 10); }
        for (const T of [20, 54, 90, 300]) yaz(c, `${T}`, sx + sw * Math.log(T / 14) / Math.log(300 / 14), sy0 + 26, { boy: 12, mono: true, renk: R.soluk, hiza: T === 300 ? 'right' : 'center', hale: false });
        yaz(c, dar ? 'renk: sıcaklık (K, log)' : 'renk: sıcaklık (K, log) · tabakalaşma farkı ×4 büyütülmüş', sx, sy0 - 8, { boy: 12, mono: true, renk: R.soluk, hale: false });
        B.buyuk(`%${sayi(d.kF.gunlukYuzde, 2)} / gün`);
        B.olc('qf', `${binlik(d.QF)} W`); B.olc('qo', `${binlik(d.QO)} W`); B.olc('qp', `${binlik(d.Qp)} W`); B.olc('mf', `${sayi(d.kF.mdot * 3600, 1)} kg/sa`); B.olc('mo', `${sayi(d.kO.mdot * 3600, 1)} kg/sa`);
        B.olc('ts', `${sayi(d.TF, 2)} · ${sayi(d.TO, 2)} K`); B.olc('v', `${sayi(d.h.VF, 1)} · ${sayi(d.h.VO, 1)} m³`);
        B.isaret([
          { no: 1, metin: '', capa: [cx - rw * 0.55, yb - dh * 0.62], yer: [-rw * 0.45 - 40, -30] },
          { no: 2, metin: '', capa: [cx - rw * 0.2, y0 + dh * 0.55], yer: [-rw * 0.8 - 46, 0] },
          { no: 3, metin: '', capa: [cx - rw - 4, (yF + yb) / 2 - 20], yer: [-44, 0] },
        ]);
      },
    };
  },

  /* ═════════════ 1b · Ortak perde ve tank boyutu ═════════════ */
  perde(B) {
    const O = A.oksijen, H = A.parahidrojen, C = A.metan, N2 = A.azot;
    const hH = M.tankHacimleri(ORNEK.m, CIFT.LH2.of, O.nbp.rho_s, H.nbp.rho_s), hC = M.tankHacimleri(ORNEK.m, CIFT.CH4.of, O.nbp.rho_s, C.nbp.rho_s);
    return {
      anaFikir: `Sıvı hidrojen LOX'tan ${sayi(O.nbp.rho_s / H.nbp.rho_s, 1)} kat seyrektir: kütlece yakıtın %${sayi(100 / (1 + CIFT.LH2.of), 0)}'i olan LH₂, tank hacminin %${sayi(100 * hH.VF / (hH.VF + hH.VO), 0)}'ini ister; ${sayi(H.nbp.T_K, 1)} K'deki LH₂, ${sayi(O.uclu.T_K, 1)} K'de donan oksijeni ortak perdede dondurabilir.`,
      ozet: 'Solda aynı toplam yakıt kütlesi için iki aracın tank boyları (aynı çap, gerçek hacim oranı). Sağda sıcaklık merdiveni: her sıvının normal kaynama, üçlü (donma) ve kritik noktası. Bir sıvı, komşusunun üçlü noktasından soğuksa onu perdede dondurur.',
      buyukAd: 'V(LH₂) / V(LOX)',
      olculer: [['vh', 'LOX/LH₂ toplam hacim', true], ['vc', 'LOX/CH₄ toplam hacim'], ['dt', 'Perde ΔT (LH₂ · CH₄)'], ['rho', 'ρ (LH₂ · LCH₄ · LOX)']],
      isaretler: [
        { no: 1, baslik: 'Hacim hidrojenin', metin: `O/F ${sayi(CIFT.LH2.of, 2)} iken LH₂ ${sayi(hH.VF, 0)} m³, LOX ${sayi(hH.VO, 1)} m³. Büyük tank = büyük yüzey = daha çok ısı sızıntısı ve daha ağır yapı.` },
        { no: 2, baslik: 'LH₂ oksijeni dondurur', metin: `LH₂ ${sayi(H.nbp.T_K, 2)} K < O₂ üçlü noktası ${sayi(O.uclu.T_K, 2)} K. Tersi olmaz: LOX (${sayi(O.nbp.T_K, 2)} K) hidrojenin kritik sıcaklığının (${sayi(H.Tk, 2)} K) üstündedir, perdeye değen LH₂'yi kaynatır.` },
        { no: 3, baslik: 'LOX ve metan: 0,5 K', metin: `LOX 1 atm'de ${sayi(O.nbp.T_K, 2)} K'de kaynar; metan ${sayi(C.uclu.T_K, 2)} K'de donar. Sıcaklıklar bu kadar yakın olduğu için ortak perde kolaydır, ama alt soğutulmuş LOX metanı dondurabilir.` },
      ],
      yontem: `Hacimler V = m/ρ, ρ normal kaynama noktasında doymuş sıvı (NIST). O/F: RPL başvuru değerleri (LOX/LH₂ ${sayi(CIFT.LH2.of, 2)}, LOX/CH₄ ${sayi(CIFT.CH4.of, 1)}), toplam ${binlik(ORNEK.m)} kg, çap ${sayi(2 * ORNEK.R, 0)} m (örnek). Tank boyu yarım küre başlıklı silindirden. Üçlü nokta sıcaklıkları NIST faz değişimi tablosundan (O₂: Henning & Otto 1936; CH₄: NIST ortalaması; N₂: Jacobsen ve ark. 1986; hidrojen satırı normal H₂ içindir).`,
      kaynak: `${NIST}.`,
      darBoy: 1060,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 20, sol: 16, sag: 16 } : { alt: 30, sol: 24, sag: 24 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.5, ara: 50, darOran: 0.5, darAra: 30 });
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 1 : smooth(t / 1.6);
        /* sol: iki araç, aynı çap; boy = kapsül boyu (gerçek oran) */
        const araclar = [['LOX / LH₂', hH, H, R.k1], ['LOX / CH₄', hC, C, R.k3]];
        const boy = (h) => { const a = M.kapsul(h.VF, ORNEK.R), b = M.kapsul(h.VO, ORNEK.R); return { LF: a.L + ORNEK.R, LO: b.L + ORNEK.R }; };   // ortak perde: her tank bir kubbe + gövde
        const enUzun = Math.max(...araclar.map(([, h]) => { const q = boy(h); return q.LF + q.LO + 2 * ORNEK.R; }));
        const olcek = Math.min((Lb.h - 110) / enUzun, Lb.w * 0.19 / ORNEK.R), rw = ORNEK.R * olcek, yT = Lb.y + Lb.h - 56;
        const capa = {};
        araclar.forEach(([ad, h, F, renk], i) => {
          const cx = Lb.x + Lb.w * (0.27 + 0.46 * i), q = boy(h), LF = q.LF * olcek * u, LO = q.LO * olcek;
          const yO0 = yT - rw - LO, yF0 = yO0 - LF;
          /* LOX (altta) */
          c.fillStyle = rgb(hexRgb(R.k2), 0.5); c.beginPath(); c.ellipse(cx, yT - rw, rw, rw, 0, 0, Math.PI); c.lineTo(cx - rw, yO0); c.lineTo(cx + rw, yO0); c.closePath(); c.fill();
          /* yakıt (üstte) */
          c.fillStyle = rgb(hexRgb(renk), 0.5); c.beginPath(); c.ellipse(cx, yF0, rw, rw, 0, Math.PI, 2 * Math.PI); c.lineTo(cx + rw, yO0); c.lineTo(cx - rw, yO0); c.closePath(); c.fill();
          c.strokeStyle = '#aeb4c0'; c.lineWidth = 2; c.beginPath(); c.ellipse(cx, yF0, rw, rw, 0, Math.PI, 2 * Math.PI); c.lineTo(cx + rw, yT - rw); c.ellipse(cx, yT - rw, rw, rw, 0, 0, Math.PI); c.closePath(); c.stroke();
          c.strokeStyle = R.vurgu; c.lineWidth = 3; c.beginPath(); c.ellipse(cx, yO0, rw, rw * 0.5, 0, Math.PI, 2 * Math.PI); c.stroke();
          yaz(c, ad, cx, yT + 22, { boy: 13, kalin: 600, hiza: 'center', hale: false });
          yaz(c, `${sayi(h.VF + h.VO, 0)} m³ · ${sayi((q.LF + q.LO + 2 * ORNEK.R), 1)} m`, cx, yT + 40, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false });
          etiket(c, `${F.ad} ${sayi(h.VF, 0)} m³`, cx, (yF0 + yO0) / 2 - rw * 0.2, { mono: true, hiza: 'center' });
          etiket(c, `LOX ${sayi(h.VO, 1)} m³`, cx, yO0 + (yT - yO0) * 0.55, { mono: true, hiza: 'center' });
          capa[i] = [cx + rw, yO0 - rw * 0.25, cx, yF0 - rw];
        });
        yaz(c, `aynı ${binlik(ORNEK.m)} kg yakıt · aynı çap ${sayi(2 * ORNEK.R, 0)} m`, Lb.x, Lb.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* sağ: sıcaklık merdiveni (log T) */
        const gx = Rb.x + 54, gw = Rb.w - 64 - (dar ? 0 : 64), gy = Rb.y + 34, gh = Rb.h - 70;
        const Y = (T) => gy + gh * (1 - Math.log(T / 12) / Math.log(220 / 12));
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(gx + .5, gy); c.lineTo(gx + .5, gy + gh); c.stroke();
        for (const T of [15, 20, 30, 50, 80, 120, 200]) { c.fillStyle = R.cizgi; c.fillRect(gx - 4, Y(T), 4, 1); yaz(c, `${T}`, gx - 8, Y(T) + 4, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false }); }
        yaz(c, 'T (K, log)', gx - 44, gy - 14, { boy: 12, mono: true, renk: R.soluk, hale: false });
        const kol = [[H, 'LH₂', R.k1], [O, 'LOX', R.k2], [C, 'LCH₄', R.k3], [N2, 'LN₂', R.baglam]], kw = gw / kol.length;
        const notlar = [];
        kol.forEach(([F, ad, renk], i) => {
          const x = gx + kw * (i + 0.5);
          yaz(c, ad, x, gy - 14, { boy: 13, kalin: 600, renk, hiza: 'center', hale: false });
          /* sıvı aralığı: üçlü nokta → kritik nokta; kalın kısım: üçlü → normal kaynama */
          c.strokeStyle = rgb(hexRgb(renk), 0.35); c.lineWidth = 6; c.lineCap = 'round'; c.beginPath(); c.moveTo(x, Y(F.uclu.T_K)); c.lineTo(x, Y(F.Tk)); c.stroke();
          c.strokeStyle = renk; c.lineWidth = 6; c.beginPath(); c.moveTo(x, Y(F.uclu.T_K)); c.lineTo(x, Y(F.nbp.T_K)); c.stroke(); c.lineCap = 'butt';
          nokta(c, x, Y(F.nbp.T_K), 6, renk);
          for (const [T, tur] of [[F.Tk, 'kritik'], [F.nbp.T_K, 'kaynama'], [F.uclu.T_K, 'üçlü']]) notlar.push({ x: x + 12, y: Y(T), metin: dar ? sayi(T, 1) : `${tur} ${sayi(T, 2)}`, renk: tur === 'üçlü' ? R.murekkep : R.soluk, kol: i });
        });
        /* dondurma bağları: yatay kesik çizgi O₂ üçlü noktasından LH₂ sütununa, CH₄ üçlü noktasından LOX sütununa.
           Önce çizgiler, sonra ZEMİNLİ notlar: çizgi notun arkasında kalır, yazıyı kesmez. */
        const xk = (i) => gx + kw * (i + 0.5);
        c.save(); c.setLineDash([4, 4]); c.strokeStyle = R.vurgu; c.lineWidth = 1.2; c.beginPath(); c.moveTo(xk(0) + 8, Y(O.uclu.T_K)); c.lineTo(xk(1) - 8, Y(O.uclu.T_K)); c.moveTo(xk(1) + 8, Y(C.uclu.T_K)); c.lineTo(xk(2) - 8, Y(C.uclu.T_K)); c.stroke(); c.restore();
        for (let i = 0; i < kol.length; i++) { const L = notlar.filter((n) => n.kol === i).sort((a, b) => a.y - b.y); for (let j = 1; j < L.length; j++) if (L[j].y - L[j - 1].y < 20) L[j].y = L[j - 1].y + 20; for (const n of L) etiket(c, n.metin, n.x - 4, n.y, { renk: n.renk, kalin: 400, dolgu: 4 }); }
        yaz(c, dar ? 'kalın: üçlü → kaynama · ince: kritiğe dek' : 'kalın: 1 atm\'de sıvı aralığı (üçlü → kaynama) · ince: kritik noktaya kadar', Rb.x, Rb.y + Rb.h - 4, { boy: 12, mono: true, renk: R.soluk, hale: false });
        B.buyuk(sayi(hH.VF / hH.VO, 2));
        B.olc('vh', `${sayi(hH.VF + hH.VO, 1)} m³`); B.olc('vc', `${sayi(hC.VF + hC.VO, 1)} m³`); B.olc('dt', `${sayi(O.nbp.T_K - H.nbp.T_K, 1)} · ${sayi(C.nbp.T_K - O.nbp.T_K, 1)} K`);
        B.olc('rho', `${sayi(H.nbp.rho_s, 1)} · ${sayi(C.nbp.rho_s, 0)} · ${binlik(O.nbp.rho_s)} kg/m³`);
        B.isaret([
          { no: 1, metin: '', capa: [capa[0][2], capa[0][3] + 8], yer: [0, -26] },
          { no: 2, metin: '', capa: [(xk(0) + xk(1)) / 2, Y(O.uclu.T_K)], yer: [0, -22] },
          { no: 3, metin: '', capa: [(xk(1) + xk(2)) / 2, Y(C.uclu.T_K)], yer: [0, 24] },
        ]);
      },
    };
  },

  /* ═════════════ 2a · Doyma eğrileri ═════════════ */
  doyma(B) {
    let secili = 'oksijen';
    const O = A.oksijen, H = A.parahidrojen;
    const yog = (F) => 100 * (F.satirlar[0].rho_s / F.nbp.rho_s - 1);
    return {
      anaFikir: `Kriyojen, tank basıncının doyma sıcaklığında kaynar: 1 atm'de LH₂ ${sayi(H.nbp.T_K, 2)} K, LOX ${sayi(O.nbp.T_K, 2)} K. Basınç ${sayi(ORNEK.pTahliye / 1000, 0)} kPa'ya çıkınca LOX ${sayi(O.TDoyma(ORNEK.pTahliye), 1)} K'e dek sıvı kalır — aradaki ${sayi(O.TDoyma(ORNEK.pTahliye) - O.nbp.T_K, 1)} K alt soğutma payıdır.`,
      ozet: 'Dört kriyojenin doyma basıncı sıcaklığa göre (logaritmik basınç). Dolu çizgi NIST doyma tablosundan ara değer, noktalar tablo satırları, kesik çizgi NIST\'in verdiği Antoine uyumu (kendi geçerlilik aralığında). ● normal kaynama noktası, ▲ üçlü nokta, ◆ kritik nokta. İmleç tank basıncını tarar.',
      buyukAd: 'İmleçte doyma sıcaklığı',
      olculer: [['p', 'Tank basıncı', true], ['alt', 'Alt soğutma payı (1 atm\'de yüklenen sıvı)'], ['egim', 'dp/dT (Clapeyron)'], ['hfg', 'h_fg (imleçte)'], ['yog', 'Yoğunlaştırma kazancı'], ['ant', 'Antoine sapması (1 atm)']],
      isaretler: [
        { no: 1, baslik: 'Normal kaynama noktası', metin: 'Eğrinin 101,325 kPa çizgisini kestiği yer. Tank atmosfere açıkken sıvı bu sıcaklıkta kalır; giren her watt sıvıyı ısıtmaz, buharlaştırır.' },
        { no: 2, baslik: 'Alt soğutma payı', metin: 'Sıvı 1 atm\'de doymuş yüklenip tank basınçlandırılırsa, sıvı yeni doyma sıcaklığına ısınana dek kaynamaz. Pompa girişinde kavitasyon payı (NPSH) da bu farktan gelir.' },
        { no: 3, baslik: 'Yoğunlaştırma', metin: `Sıvı üçlü noktaya doğru soğutulursa yoğunluğu artar: tablodaki en soğuk satırda LOX %${sayi(yog(O), 1)}, LH₂ %${sayi(yog(H), 1)}, LCH₄ %${sayi(yog(A.metan), 1)} daha yoğun. Aynı tanka daha çok yakıt sığar, kaynama başlamadan önce de daha çok ısı soğurur.` },
      ],
      yontem: 'p_doyma(T): ln p, 1/T\'ye göre tekdüze kübik ara değer (düğümler: altı NIST doyma satırı + normal kaynama noktası + kritik nokta). İki düğüm arasında Clausius–Clapeyron\'un ln p = a − b/T biçimidir. Eğim dp/dT bu eğriden çözümsel; denetim onu h_fg/(T·Δv) ile karşılaştırır (≤ %4). Antoine: log₁₀(p/bar) = A − B/(T + C), katsayılar NIST faz değişimi sayfasından; tablodan sapması denetimde ölçülür (O₂, CH₄ ≤ %3; N₂ soğuk uçta %11).',
      kaynak: `${NIST}. Antoine katsayıları: O₂ Brower & Thodos 1968; H₂ van Itterbeek ve ark. 1964; CH₄ Prydz & Goodwin 1972; N₂ Edejer & Thodos 1967 (NIST WebBook'un aktardığı biçimde).`,
      denetim(kap) { secimKutusu(kap, 'İmleçteki akışkan', AKIS.map(([id, ad]) => [id, ad]), secili, (v) => { secili = v; B.yenidenCiz(); }); },
      darBoy: 760,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K0 = alan(B, dar ? { alt: 46, sol: 50, sag: 16 } : { alt: 46, sol: 70, sag: 40 });
        const K = { x: K0.x, y: K0.y + 16, w: K0.w, h: K0.h - 16 };
        const G = grafik(c, K, { x0: 10, x1: 200, y0: 0.5, y1: 6000, logY: true, xTik: [[20, '20'], [40, '40'], [60, '60'], [80, '80'], [100, '100'], [120, '120'], [140, '140'], [160, '160'], [180, '180']].filter((_, i) => !dar || i % 2 === 0), yTik: [[1, '1'], [10, '10'], [100, '100'], [1000, binlik(1000)]], xAd: 'sıcaklık T (K)', yAd: 'doyma basıncı (kPa, log)' });
        const iz = smooth(((B.azalt || B.disa) && !B.q.has('t') ? 99 : t) / 2);
        /* 1 atm çizgisi */
        c.save(); c.setLineDash([2, 4]); c.strokeStyle = R.soluk; c.beginPath(); c.moveTo(K.x, G.Y(101.325)); c.lineTo(K.x + K.w, G.Y(101.325)); c.stroke(); c.restore();
        etiket(c, '1 atm = 101,325 kPa', K.x + K.w - 4, G.Y(101.325) - 12, { mono: true, renk: R.soluk, hiza: 'right' });
        const F0 = A[secili], kirp = () => { c.save(); c.beginPath(); c.rect(K.x, K.y, K.w, K.h); c.clip(); };
        for (const [id, ad, renk] of AKIS) {
          const F = A[id], sec = id === secili, pts = [];
          for (let T = F.Tmin; T <= F.Tk + 1e-9; T += (F.Tk - F.Tmin) / 120) pts.push([G.X(T), G.Y(F.pDoyma(Math.min(T, F.Tk)) / 1000)]);
          kirp(); egri(c, pts.slice(0, Math.max(2, Math.round(pts.length * iz))), { renk, kalin: sec ? 3 : 2, alfa: sec ? 1 : 0.8 }); c.restore();
          if (iz < 0.98) continue;
          const kk = F.antoineKatsayi, ant = []; for (let T = kk.Tmin; T <= kk.Tmax; T += (kk.Tmax - kk.Tmin) / 60) ant.push([G.X(T), G.Y(F.antoine(T) / 1000)]);
          kirp(); egri(c, ant, { renk: R.murekkep, kalin: 1, kesik: [3, 4], alfa: 0.7 }); c.restore();
          for (const r of F.satirlar) if (r.p_MPa * 1000 >= 0.5) nokta(c, G.X(r.T_K), G.Y(r.p_MPa * 1000), 3, renk, { kenar: 1 });
          nokta(c, G.X(F.nbp.T_K), G.Y(101.325), 6, renk);
          const xk = G.X(F.Tk), yk = G.Y(F.pk / 1000); c.fillStyle = renk; c.beginPath(); c.moveTo(xk, yk - 7); c.lineTo(xk + 7, yk); c.lineTo(xk, yk + 7); c.lineTo(xk - 7, yk); c.closePath(); c.fill();
          if (F.uclu.p_MPa) { const xu = G.X(F.uclu.T_K), yu = G.Y(F.uclu.p_MPa * 1000); c.beginPath(); c.moveTo(xu, yu - 7); c.lineTo(xu + 6.5, yu + 5); c.lineTo(xu - 6.5, yu + 5); c.closePath(); c.fill(); }
          etiket(c, dar ? ad.split(' ')[0] : `${ad} · T_k ${sayi(F.Tk, 1)} K`, xk - 2, yk - 20, { boy: 13, renk, hiza: xk > K.x + K.w - 120 ? 'right' : 'center' });
        }
        /* imleç: tank basıncı 100 → 500 kPa */
        const u = faz(B, t, 10, 0.75), p = 101325 * (500 / 101.325) ** (0.5 - 0.5 * Math.cos(2 * Math.PI * u)), Td = F0.TDoyma(p);
        if (iz >= 0.98) {
          c.save(); c.strokeStyle = R.vurgu; c.lineWidth = 1.5; c.beginPath(); c.moveTo(K.x, G.Y(p / 1000)); c.lineTo(G.X(Td), G.Y(p / 1000)); c.lineTo(G.X(Td), K.y + K.h); c.stroke(); c.restore();
          /* alt soğutma payı: T_nk → T_doyma(p) aralığı eksende */
          c.fillStyle = 'rgba(216,179,106,.22)'; c.fillRect(G.X(F0.nbp.T_K), K.y + K.h - 10, Math.max(1, G.X(Td) - G.X(F0.nbp.T_K)), 10);
          nokta(c, G.X(Td), G.Y(p / 1000), 6, R.vurgu);
        }
        const yg = yog(F0), sap = (F0.antoine(F0.nbp.T_K) / 101325 - 1) * 100;
        B.buyuk(`${sayi(Td, 2)} K`);
        B.olc('p', `${sayi(p / 1000, 0)} kPa · ${F0.ad}`); B.olc('alt', `${sayi(Td - F0.nbp.T_K, 2)} K`); B.olc('egim', `${sayi(F0.dpdT(Td) / 1000, 2)} kPa/K`); B.olc('hfg', `${sayi(F0.hfg(Td) / 1000, 1)} kJ/kg`);
        B.olc('yog', `%${sayi(yg, 1)} (${sayi(F0.satirlar[0].T_K, 0)} K'de)`); B.olc('ant', `%${sayi(sap, 1)}`);
        if (iz >= 0.98) B.isaret([
          { no: 1, metin: dar ? '' : 'normal kaynama noktası', capa: [G.X(F0.nbp.T_K), G.Y(101.325) + 8], yer: dar ? [16, 30] : [70, 44] },
          { no: 2, metin: dar ? '' : 'alt soğutma payı', capa: [(G.X(F0.nbp.T_K) + G.X(Td)) / 2, K.y + K.h - 12], yer: dar ? [30, -26] : [90, -34] },
          { no: 3, metin: dar ? '' : 'yoğunlaştırma: soğuk uç', capa: [G.X(F0.satirlar[0].T_K), Math.min(K.y + K.h - 8, G.Y(Math.max(0.6, F0.satirlar[0].p_MPa * 1000)) - 6)], yer: dar ? [-6, -30] : [-20, -46] },
        ]);
      },
    };
  },

  /* ═════════════ 3a · Isı sızıntısı ve kare–küp ═════════════ */
  kaynama(B) {
    let akis = 'parahidrojen', yal = 'mli';
    const H = A.parahidrojen, qK = qYalitim('kopuk', H.nbp.T_K), qM = qYalitim('mli', H.nbp.T_K);
    return {
      anaFikir: `${ORNEK.N} kalkanlı MLI ışınımı ${ORNEK.N + 1}'e böler: LH₂ duvarına akı ${sayi(qM, 2)} W/m², ${sayi(ORNEK.tKopuk * 1000, 0)} mm köpükte ${sayi(qK, 0)} W/m². Günlük kayıp tank büyüdükçe 1/R ile düşer: alan R², hacim R³ ile büyür.`,
      ozet: 'Solda yalıtım kesiti ve içindeki sıcaklık dağılımı: köpükte doğrusal, MLI\'da T⁴ kalkanlar arasında eşit adımlarla düşer. Sağ üstte ısı akısı kalkan sayısına göre; sağ altta küresel tankta günlük kaynama kaybı yarıçapa göre (log–log, eğim −1).',
      buyukAd: 'Isı akısı q',
      olculer: [['q', 'Isı akısı', true], ['kayip', 'Günlük kayıp (R = 2 m küre)'], ['md', 'Kaynama debisi (R = 2 m)'], ['oran', 'Köpük / MLI akı oranı'], ['hfg', 'h_fg · ρ (1 atm)']],
      isaretler: [
        { no: 1, baslik: 'Işınım kalkanları', metin: 'Araya giren her kalkan iki yüzüyle bir ışınım direnci ekler. N kalkan → N + 1 aralık; her aralığın direnci 2/ε − 1. N = 0 iki plaka formülüdür (denetim sınar).' },
        { no: 2, baslik: 'Köpük neden yerde', metin: 'MLI yalnız vakumda çalışır: katmanlar arasında gaz kalırsa iletim baskın olur. Köpük atmosferde işe yarar ve havanın soğuk duvarda yoğuşmasını önler; akısı ise iki mertebe büyüktür.' },
        { no: 3, baslik: 'Kare–küp yasası', metin: 'Küre için A/V = 3/R. Aynı yalıtımla 5 m yarıçaplı tank, 0,5 m\'lik tankın onda biri oranında kaybeder — büyük depolar kriyojeni daha uzun tutar.' },
      ],
      yontem: `q_köpük = k·(T_s − T_c)/t; q_MLI = σ(T_s⁴ − T_c⁴)/((N + 1)(2/ε − 1)) — yalnız ışınım: gerçek MLI'da katman teması, dikişler ve destekler akıyı birkaç kat artırır (bu model alt sınırdır). Günlük kayıp = 3·q·86 400/(R·ρ·h_fg), ρ ve h_fg 1 atm doyma değerleri (NIST). ${VARSAYIM}`,
      kaynak: `${NIST}. Işınım kalkanı bağıntısı gri, paralel, eş yayıcılıklı yüzeyler için ders kitabı sonucudur; denetim.mjs kalkan sıcaklıklarını ayrı çözen sayısal modelle karşılaştırır (fark 10⁻¹⁴).`,
      denetim(kap) {
        secimKutusu(kap, 'Akışkan', AKIS.map(([id, ad]) => [id, ad]), akis, (v) => { akis = v; B.yenidenCiz(); });
        dugmeGrubu(kap, 'Yalıtım', [['mli', 'MLI'], ['kopuk', 'Köpük']], yal, (v) => { yal = v; B.yenidenCiz(); });
      },
      darBoy: 1120,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 16, sag: 16 } : { alt: 46, sol: 24, sag: 30 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.36, ara: 70, darOran: 0.3, darAra: 40 });
        const F = A[akis], Tc = F.nbp.T_K, Ts = ORNEK.Ts;
        const u = faz(B, t, 12, 0.5), N = yal === 'mli' ? Math.round(60 * (0.5 - 0.5 * Math.cos(2 * Math.PI * u))) : 0;
        /* ── sol: yalıtım kesiti + sıcaklık dağılımı ── */
        const kx = Lb.x + 10, kw = Lb.w - 20, ky = Lb.y + 40, kh = Lb.h - 100;
        c.fillStyle = sicakRenk(Tc); c.fillRect(kx, ky, 12, kh); c.fillStyle = sicakRenk(Ts); c.fillRect(kx + kw - 12, ky, 12, kh);
        const ix = kx + 12, iw = kw - 24, prof = [];
        if (yal === 'kopuk') {
          for (let i = 0; i < iw; i += 2) { c.fillStyle = sicakRenk(Tc + (Ts - Tc) * i / iw, 0.55); c.fillRect(ix + i, ky, 2.5, kh); }
          c.fillStyle = 'rgba(11,13,17,.35)'; for (let i = 0; i < 260; i++) c.fillRect(ix + ((i * 37) % 101) / 101 * iw, ky + ((i * 61) % 97) / 97 * kh, 2, 2);
          for (let i = 0; i <= 20; i++) prof.push([ix + iw * i / 20, Tc + (Ts - Tc) * i / 20]);
        } else {
          const s = N ? Array.from({ length: N }, (_, i) => (Tc ** 4 + (Ts ** 4 - Tc ** 4) * (i + 1) / (N + 1)) ** 0.25) : [];
          prof.push([ix, Tc]); s.forEach((T, i) => { const x = ix + iw * (i + 1) / (N + 1); c.strokeStyle = sicakRenk(T); c.lineWidth = N > 30 ? 1.2 : 2; c.beginPath(); c.moveTo(x, ky); c.lineTo(x, ky + kh); c.stroke(); prof.push([x, T]); }); prof.push([ix + iw, Ts]);
        }
        /* T(x) eğrisi kesitin üstüne */
        const Yt = (T) => ky + kh - 8 - (kh - 16) * (T - 0) / 320;
        egri(c, prof.map(([x, T]) => [x, Yt(T)]), { renk: R.murekkep, kalin: 2 });
        if (yal === 'mli') for (const [x, T] of prof.slice(1, -1)) if (N <= 24) nokta(c, x, Yt(T), 2.5, R.murekkep, { kenar: 1 });
        etiket(c, `soğuk duvar ${sayi(Tc, 1)} K`, kx, ky - 14, { mono: true, renk: R.soluk });
        etiket(c, `sıcak ${Ts} K`, kx + kw, ky - 14, { mono: true, renk: R.soluk, hiza: 'right' });
        etiket(c, 'T(x)', ix + iw * 0.5, Yt(prof[Math.floor(prof.length / 2)][1]) - 16, { mono: true, hiza: 'center' });
        yaz(c, yal === 'kopuk' ? `köpük ${sayi(ORNEK.tKopuk * 1000, 0)} mm · iletim: T doğrusal` : `MLI · ${N} kalkan · ışınım: T⁴ eşit adım`, kx, ky + kh + 20, { boy: 12, mono: true, renk: R.soluk, hale: false });
        yaz(c, yal === 'kopuk' ? `k = ${sayi(ORNEK.kKopuk, 2)} W/m·K (varsayım)` : `ε = ${sayi(ORNEK.eps, 2)} (varsayım) · vakum`, kx, ky + kh + 38, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* ── sağ üst: q – N ── */
        const gx = Rb.x + (dar ? 44 : 0), gw = Rb.w - (dar ? 106 : 96), gh = (Rb.h - 70) / 2;
        const P1 = { x: gx, y: Rb.y + 18, w: gw, h: gh - 24 }, qk = qYalitim('kopuk', Tc);
        const G1 = grafik(c, P1, { x0: 0, x1: 60, y0: 0.05, y1: 400, logY: true, xTik: [[0, '0'], [15, '15'], [30, '30'], [45, '45'], [60, '60']], yTik: [[0.1, '0,1'], [1, '1'], [10, '10'], [100, '100']], xAd: 'kalkan sayısı N', yAd: 'ısı akısı q (W/m², log)' });
        const mp = []; for (let n = 0; n <= 60; n++) mp.push([G1.X(n), G1.Y(M.mliAkisi(n, ORNEK.eps, Ts, Tc))]);
        egri(c, mp, { renk: akRenk(akis), kalin: 2.4 });
        c.save(); c.setLineDash([5, 4]); c.strokeStyle = R.soluk; c.beginPath(); c.moveTo(P1.x, G1.Y(qk)); c.lineTo(P1.x + P1.w, G1.Y(qk)); c.stroke(); c.restore();
        etiket(c, `köpük ${sayi(ORNEK.tKopuk * 1000, 0)} mm: ${sayi(qk, 0)} W/m²`, P1.x + P1.w - 4, G1.Y(qk) + 14, { mono: true, renk: R.soluk, hiza: 'right' });
        etiket(c, 'MLI: σΔT⁴/((N+1)(2/ε−1))', G1.X(20), G1.Y(M.mliAkisi(20, ORNEK.eps, Ts, Tc)) - 18, { mono: true, renk: akRenk(akis) });
        const q = yal === 'mli' ? M.mliAkisi(N, ORNEK.eps, Ts, Tc) : qk;
        if (yal === 'mli') { imlec(c, G1.X(N), G1.Y(q), P1.y + P1.h); nokta(c, G1.X(N), G1.Y(q), 6, R.vurgu); } else nokta(c, G1.X(0) + 8, G1.Y(q), 6, R.vurgu);
        /* ── sağ alt: günlük kayıp – R (log–log) ── */
        const P2 = { x: gx, y: Rb.y + gh + 44, w: gw, h: gh - 24 };
        const kay = (qq, Rr) => M.kureGunlukYuzde(qq, Rr, F.rhoS(Tc), F.hfg(Tc));
        const G2 = grafik(c, P2, { x0: 0.3, x1: 10, y0: 0.001, y1: 2000, logX: true, logY: true, xTik: [[0.5, '0,5'], [1, '1'], [2, '2'], [5, '5'], [10, '10']], yTik: [[0.01, '0,01'], [0.1, '0,1'], [1, '1'], [10, '10'], [100, '100'], [1000, binlik(1000)]], xAd: 'küre yarıçapı R (m)', yAd: 'günlük kaynama kaybı (% / gün)' });
        const uc = [];
        for (const [ad, qq, sec] of [['köpük', qk, yal === 'kopuk'], [`MLI ${ORNEK.N}`, M.mliAkisi(ORNEK.N, ORNEK.eps, Ts, Tc), yal === 'mli']]) {
          const pts = []; for (let Rr = 0.3; Rr <= 10.01; Rr *= 1.08) pts.push([G2.X(Rr), clamp(G2.Y(kay(qq, Rr)), P2.y, P2.y + P2.h)]);
          egri(c, pts, { renk: sec ? R.vurgu : R.silik, kalin: sec ? 2.6 : 1.6 });
          uc.push({ x: P2.x + P2.w + 8, y: pts[pts.length - 1][1], metin: ad, renk: sec ? R.vurgu : R.soluk });
        }
        etiketleriDiz(c, uc, { boy: 12, aralik: 15, ymin: P2.y + 6, ymax: P2.y + P2.h - 4 });
        const q30 = yal === 'mli' ? M.mliAkisi(ORNEK.N, ORNEK.eps, Ts, Tc) : qk;
        for (const Rr of [0.5, 2, 5]) nokta(c, G2.X(Rr), G2.Y(kay(q30, Rr)), 5, R.vurgu);
        etiket(c, 'eğim −1: kayıp ∝ 1/R', G2.X(1.2), G2.Y(kay(q30, 1.2)) - 20, { mono: true });
        const kr = M.kure(2), kn = M.kaynama(q30 * kr.A, F.hfg(Tc), F.rhoS(Tc), kr.V);
        B.buyuk(`${sayi(q, q < 10 ? 2 : 0)} W/m²`);
        B.olc('q', `${sayi(q, q < 10 ? 3 : 1)} W/m²${yal === 'mli' ? ` · N = ${N}` : ''}`); B.olc('kayip', `%${sayi(kn.gunlukYuzde, kn.gunlukYuzde < 1 ? 3 : 1)}`); B.olc('md', `${sayi(kn.mdot * 3600, 2)} kg/sa`);
        B.olc('oran', `${binlik(qk / M.mliAkisi(ORNEK.N, ORNEK.eps, Ts, Tc))} kat`); B.olc('hfg', `${sayi(F.hfg(Tc) / 1000, 1)} kJ/kg · ${sayi(F.rhoS(Tc), 1)} kg/m³`);
        B.isaret([
          { no: 1, metin: '', capa: [ix + iw * 0.3, ky + 16], yer: [0, 0] },
          { no: 2, metin: '', capa: [P1.x + P1.w * 0.42, G1.Y(qk) + 20], yer: [0, 0] },
          { no: 3, metin: '', capa: [G2.X(5), G2.Y(kay(q30, 5)) + 22], yer: [0, 0] },
        ]);
      },
    };
  },

  /* ═════════════ 3b · Kendi kendine basınçlanma ═════════════ */
  basinc(B) {
    let akis = 'parahidrojen', dol = 0.9;
    const V = 50, Rk = M.kureYaricapi(V);
    const Qf = (F) => M.mliAkisi(ORNEK.N, ORNEK.eps, ORNEK.Ts, F.nbp.T_K) * M.kure(Rk).A * 5;                 // ×5: gerçek MLI + destek/boru sızıntısı payı (varsayım)
    const onbellek = new Map();                                     // çözüm akışkan × doluluk başına bir kez
    const coz = (F, d) => { const k = `${F.id}|${d}`; if (!onbellek.has(k)) onbellek.set(k, M.basinclanma(F, { V, doluluk: d, p0: 101325, Q: Qf(F), tSon: 400 * M.GUN, adim: 500, pSon: ORNEK.pTahliye * 1.15 })); return onbellek.get(k); };
    const sure = (s) => { const i = s.p.findIndex((p) => p >= ORNEK.pTahliye); return i < 0 ? null : lerp(s.t[i - 1], s.t[i], (ORNEK.pTahliye - s.p[i - 1]) / (s.p[i] - s.p[i - 1])); };
    const H = A.parahidrojen, tH = sure(coz(H, 0.9)), tO = sure(coz(A.oksijen, 0.9));
    return {
      anaFikir: `Tahliyesi kapalı tankta giren her joule sıvıda kalır ve doyma basıncını yükseltir: ${sayi(V, 0)} m³'lük, %90 dolu LH₂ tankı ${sayi(Qf(H), 0)} W ısıyla 1 atm'den ${sayi(ORNEK.pTahliye / 1000, 0)} kPa'ya ${sayi(tH / M.GUN, 1)} günde, aynı yalıtımlı LOX tankı ${tO ? `${sayi(tO / M.GUN, 0)} günde` : '400 günden uzun sürede'} çıkar.`,
      ozet: 'Kilitli (tahliyesiz) küresel tankta basıncın zamanla artışı, homojen model: sıvı ve buhar aynı sıcaklıkta, doymuş. Üç doluluk oranı; kesik çizgi doğrusal yaklaşıklık (dp/dT)·Q̇/(m_s·c_p). Yatay çizgi tahliye ayarı.',
      buyukAd: 'Tahliye ayarına süre',
      olculer: [['t', 'Süre (seçili doluluk)', true], ['hiz', 'Başlangıç dp/dt'], ['q', 'Isı girişi Q̇'], ['m', 'Sıvı kütlesi'], ['dT', 'Sıcaklık artışı (tahliyeye dek)']],
      isaretler: [
        { no: 1, baslik: 'Enerji sıvıda birikir', metin: 'm ve V sabit: dU/dt = Q̇. Sıcaklık yükselir, basınç doyma eğrisini izler. Denetim ΔU = Q̇·t eşitliğini RK4 tümleviyle sınar.' },
        { no: 2, baslik: 'Az dolu tank daha hızlı', metin: 'Isıl kütle sıvıdadır; doluluk düştükçe aynı ısı sıcaklığı daha çok yükseltir. Görev ilerledikçe tank boşalır ve basınç daha hızlı artar.' },
        { no: 3, baslik: 'Bu model alt sınırdır', metin: 'Gerçek tankta sıvı tabakalaşır: yüzey sıcak, yığın soğuk kalır ve basıncı yüzey sıcaklığı belirler. Karıştırma (ya da ullage\'a soğuk sıvı püskürtme) basıncı homojen değere geri indirir.' },
      ],
      yontem: `Homojen model: U(T) = m[(1 − x)u_s + x·u_b], V/m = (1 − x)/ρ_s + x/ρ_b, dT/dt = Q̇/(dU/dT), p = p_doyma(T); u ve ρ NIST doyma tablosundan (tekdüze kübik ara değer). Başlangıç 1 atm'de doymuş. Q̇ = 5 × q_MLI(${ORNEK.N} kalkan, ε ${sayi(ORNEK.eps, 2)}) × küre alanı — 5 çarpanı gerçek MLI ve destek/boru sızıntısı için kaba bir varsayımdır. V = ${V} m³, tahliye ayarı ${sayi(ORNEK.pTahliye / 1000, 0)} kPa (örnek).`,
      kaynak: `${NIST}.`,
      denetim(kap) {
        secimKutusu(kap, 'Akışkan', AKIS.map(([id, ad]) => [id, ad]), akis, (v) => { akis = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Doluluk', [[0.9, '%90 dolu'], [0.6, '%60 dolu'], [0.3, '%30 dolu']], dol, (v) => { dol = Number(v); B.yenidenCiz(); });
      },
      darBoy: 740,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K0 = alan(B, dar ? { alt: 46, sol: 50, sag: 60 } : { alt: 46, sol: 70, sag: 110 });
        const K = { x: K0.x, y: K0.y + 16, w: K0.w, h: K0.h - 16 };
        const F = A[akis], cozumler = [0.9, 0.6, 0.3].map((d) => [d, coz(F, d)]);
        const tMaks = Math.max(...cozumler.map(([, s]) => s.t[s.t.length - 1])) / M.GUN, gtx = guzelTikler(0, tMaks, 5);
        const G = grafik(c, K, { x0: 0, x1: gtx.hi, y0: 100, y1: 350, xTik: gtx.tik, yTik: [[100, '100'], [150, '150'], [200, '200'], [250, '250'], [300, '300'], [350, '350']], xAd: 'süre (gün)', yAd: 'tank basıncı (kPa)' });
        c.save(); c.setLineDash([5, 4]); c.strokeStyle = R.k2; c.beginPath(); c.moveTo(K.x, G.Y(ORNEK.pTahliye / 1000)); c.lineTo(K.x + K.w, G.Y(ORNEK.pTahliye / 1000)); c.stroke(); c.restore();
        etiket(c, `tahliye ayarı ${sayi(ORNEK.pTahliye / 1000, 0)} kPa`, K.x + 8, G.Y(ORNEK.pTahliye / 1000) - 13, { mono: true, renk: R.k2 });
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 1 : smooth(clamp(((t % 11) - 0.4) / 7, 0, 1));
        const uc = []; let sec = null;
        for (const [d, s] of cozumler) {
          const secili = d === dol, n = Math.max(2, Math.round(s.t.length * u));
          const pts = s.t.slice(0, n).map((tt, i) => [G.X(tt / M.GUN), clamp(G.Y(s.p[i] / 1000), K.y, K.y + K.h)]);
          egri(c, pts, { renk: secili ? R.vurgu : R.silik, kalin: secili ? 2.8 : 1.6 });
          if (u > 0.98) uc.push({ x: pts[pts.length - 1][0] + 8, y: pts[pts.length - 1][1], metin: `%${sayi(d * 100, 0)} dolu`, renk: secili ? R.vurgu : R.soluk });
          if (secili) sec = s;
        }
        etiketleriDiz(c, uc, { boy: 12, aralik: 15, ymin: K.y + 6, ymax: K.y + K.h - 4 });
        /* doğrusal yaklaşıklık (seçili doluluk) */
        const hiz = M.basincHiziYaklasik(F, sec.tank.T0, sec.tank.mS, Qf(F)), ts = sure(sec);
        const tL = (ORNEK.pTahliye - 101325) / hiz / M.GUN;
        c.save(); c.beginPath(); c.rect(K.x, K.y, K.w, K.h); c.clip(); egri(c, [[G.X(0), G.Y(101.325)], [G.X(tL * 1.1), G.Y((101325 + hiz * tL * 1.1 * M.GUN) / 1000)]], { renk: R.murekkep, kalin: 1.2, kesik: [5, 4], alfa: 0.8 }); c.restore();
        if (u > 0.98) etiket(c, 'kesik: doğrusal yaklaşıklık', G.X(tL * 0.5), G.Y((101325 + hiz * tL * 0.5 * M.GUN) / 1000) - 26, { mono: true, hiza: 'right' });
        if (ts && u > 0.98) { imlec(c, G.X(ts / M.GUN), G.Y(ORNEK.pTahliye / 1000), K.y + K.h); nokta(c, G.X(ts / M.GUN), G.Y(ORNEK.pTahliye / 1000), 6, R.vurgu); }
        const Tson = sec.T[sec.T.length - 1];
        B.buyuk(ts ? `${sayi(ts / M.GUN, ts > 20 * M.GUN ? 0 : 1)} gün` : '> 400 gün');
        B.olc('t', ts ? `${sayi(ts / M.GUN, 1)} gün · %${sayi(dol * 100, 0)}` : '> 400 gün'); B.olc('hiz', `${sayi(hiz * M.GUN / 1000, 2)} kPa/gün`); B.olc('q', `${sayi(Qf(F), 1)} W`); B.olc('m', `${binlik(sec.tank.mS)} kg`); B.olc('dT', `${sayi(Tson - sec.tank.T0, 2)} K`);
        if (u > 0.98) B.isaret([
          { no: 1, metin: dar ? '' : 'ΔU = Q̇·t', capa: [G.X((ts ?? tMaks * M.GUN) / M.GUN * 0.5), G.Y(sec.p[Math.floor(sec.p.length * 0.5)] / 1000) + 8], yer: dar ? [20, 30] : [70, 46] },
          { no: 2, metin: dar ? '' : 'az dolu: daha hızlı', capa: [G.X(cozumler[2][1].t[Math.floor(cozumler[2][1].t.length * 0.5)] / M.GUN), G.Y(cozumler[2][1].p[Math.floor(cozumler[2][1].p.length * 0.5)] / 1000) - 6], yer: dar ? [-10, -30] : [-70, -40] },
          { no: 3, metin: '', capa: [K.x + K.w - 20, K.y + K.h - 22], yer: [0, 0] },
        ]);
      },
    };
  },

  /* ═════════════ 3c · Sıfır kaynama ═════════════ */
  sifir(B) {
    let kesir = 0.1;
    const H = A.parahidrojen, O = A.oksijen;
    return {
      anaFikir: `Kaynamayı sıfırlamak, sızan ısıyı ${ORNEK.Ts} K'e geri pompalamaktır. Carnot bedeli (T_s − T_c)/T_c: LH₂ sıcaklığında watt başına ${sayi(M.carnotBedeli(H.nbp.T_K, ORNEK.Ts), 1)} W, LOX'ta ${sayi(M.carnotBedeli(O.nbp.T_K, ORNEK.Ts), 2)} W — gerçek soğutucu bunun katlarını ister.`,
      ozet: 'Soğuk uçtan 1 W çekmek için gereken elektrik gücü, soğuk uç sıcaklığına göre (log). Alt eğri Carnot sınırı, üst eğri seçili Carnot kesriyle gerçek soğutucu. Noktalar dört kriyojenin normal kaynama sıcaklığı. Altta 50 m³ tankın ısı sızıntısını karşılayan soğutucu gücü.',
      buyukAd: 'LH₂ için W/Q̇',
      olculer: [['h', 'LH₂ (20,3 K)', true], ['o', 'LOX (90,2 K)'], ['c', 'LCH₄ (111,7 K)'], ['oran', 'LH₂ / LOX bedel oranı'], ['guc', 'LH₂ tankı soğutucu gücü']],
      isaretler: [
        { no: 1, baslik: 'Carnot sınırı', metin: 'Tersinir soğutucu için W/Q̇ = (T_s − T_c)/T_c. Soğuk uç mutlak sıfıra yaklaştıkça bedel sınırsız büyür; hiçbir makine bu eğrinin altına inemez.' },
        { no: 2, baslik: 'Gerçek soğutucu', metin: 'Kriyosoğutucular Carnot veriminin bir kesrinde çalışır. Buradaki kesir (0,05–0,2) seçilebilir bir varsayımdır; küçük ve çok soğuk makinelerde kesir düşer.' },
        { no: 3, baslik: 'Hidrojen neden zor', metin: 'Aynı ısı sızıntısı için LH₂ soğutması LOX\'un yaklaşık altı katı güç ister; üstelik hidrojen tankı daha büyük olduğu için sızıntı da fazladır. Bu yüzden sıfır kaynama önce LOX ve metanda uygulanır.' },
      ],
      yontem: `W = Q̇·(T_s − T_c)/T_c / η_C, T_s = ${ORNEK.Ts} K. Tank gücü: Q̇ = 5 × q_MLI × alan (3b sahnesindeki varsayım), V = 50 m³ küre. Carnot kesri η_C varsayımdır (kaynaktan okunmadı).`,
      kaynak: `Carnot bağıntısı termodinamiğin ikinci yasasından; sıcaklıklar ${NIST}.`,
      denetim(kap) { dugmeGrubu(kap, 'Carnot kesri η_C', [[0.05, '0,05'], [0.1, '0,10'], [0.2, '0,20']], kesir, (v) => { kesir = Number(v); B.yenidenCiz(); }); },
      darBoy: 900,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 30, sol: 50, sag: 16 } : { alt: 30, sol: 70, sag: 40 });
        const ust = { x: K.x, y: K.y + 16, w: K.w, h: K.h * 0.56 };
        const G = grafik(c, ust, { x0: 10, x1: 150, y0: 0.5, y1: 1000, logY: true, xTik: [[20, '20'], [40, '40'], [60, '60'], [80, '80'], [100, '100'], [120, '120'], [140, '140']], yTik: [[1, '1'], [10, '10'], [100, '100'], [1000, binlik(1000)]], xAd: 'soğuk uç sıcaklığı T_c (K)', yAd: 'W / Q̇ (elektrik watt / soğutma watt, log)' });
        const iz = smooth(((B.azalt || B.disa) && !B.q.has('t') ? 99 : t) / 1.6);
        const car = [], ger = []; for (let T = 10; T <= 150; T += 1) { car.push([G.X(T), G.Y(M.carnotBedeli(T, ORNEK.Ts))]); ger.push([G.X(T), G.Y(M.carnotBedeli(T, ORNEK.Ts) / kesir)]); }
        const n = Math.max(2, Math.round(car.length * iz));
        egri(c, car.slice(0, n), { renk: R.soluk, kalin: 2 }); egri(c, ger.slice(0, n), { renk: R.vurgu, kalin: 2.6 });
        if (iz > 0.98) {
          etiket(c, 'Carnot sınırı (η_C = 1)', car[car.length - 1][0] - 4, car[car.length - 1][1] + 16, { mono: true, renk: R.soluk, hiza: 'right' });
          etiket(c, `gerçek: η_C = ${sayi(kesir, 2)}`, ger[ger.length - 1][0] - 4, ger[ger.length - 1][1] - 16, { mono: true, renk: R.vurgu, hiza: 'right' });
          for (const [id, ad, renk] of AKIS) { const F = A[id], T = F.nbp.T_K, w = M.carnotBedeli(T, ORNEK.Ts) / kesir; nokta(c, G.X(T), G.Y(w), 6, renk); etiket(c, `${ad.split(' ')[0]} ${sayi(w, w < 100 ? 1 : 0)}`, G.X(T) + 10, G.Y(w) - (id === 'azot' ? 18 : -16), { boy: 13, renk }); }
        }
        /* alt: 50 m³ tankın soğutucu gücü (çubuk, sıfırdan) */
        const V = 50, Rk = M.kureYaricapi(V), ay = ust.y + ust.h + 62, bw = K.w - 130, bh = Math.min(26, (K.y + K.h - ay - 20) / 4 - 8);
        const sat = AKIS.map(([id, ad, renk]) => { const F = A[id], Q = M.mliAkisi(ORNEK.N, ORNEK.eps, ORNEK.Ts, F.nbp.T_K) * M.kure(Rk).A * 5; return { ad, renk, Q, W: M.sogutucuGucu(Q, F.nbp.T_K, ORNEK.Ts, kesir) }; });
        const wmax = Math.max(...sat.map((s) => s.W)) * 1.05;
        yaz(c, `50 m³ tank, MLI: soğutucu elektrik gücü (W) · η_C = ${sayi(kesir, 2)}`, K.x, ay - 10, { boy: 12, mono: true, renk: R.soluk, hale: false });
        sat.forEach((s, i) => { const y = ay + i * (bh + 8); cubuk(c, K.x + 70, y, bw, bh, iz * s.W / wmax, s.renk); yaz(c, s.ad.split(' ')[0], K.x + 62, y + bh / 2 + 4, { boy: 13, kalin: 500, hiza: 'right', hale: false }); yaz(c, `${binlik(s.W)} W · Q̇ ${sayi(s.Q, 1)} W`, K.x + 70 + bw * iz * s.W / wmax + 8, y + bh / 2 + 4, { boy: 12, mono: true }); });
        const wH = M.carnotBedeli(H.nbp.T_K, ORNEK.Ts) / kesir, wO = M.carnotBedeli(O.nbp.T_K, ORNEK.Ts) / kesir;
        B.buyuk(`${sayi(wH, 0)} W/W`);
        B.olc('h', `${sayi(wH, 1)} W/W`); B.olc('o', `${sayi(wO, 1)} W/W`); B.olc('c', `${sayi(M.carnotBedeli(A.metan.nbp.T_K, ORNEK.Ts) / kesir, 1)} W/W`); B.olc('oran', `${sayi(wH / wO, 1)} kat`); B.olc('guc', `${binlik(sat[0].W)} W`);
        if (iz > 0.98) B.isaret([
          { no: 1, metin: '', capa: [G.X(60), G.Y(M.carnotBedeli(60, ORNEK.Ts)) + 20], yer: [0, 0] },
          { no: 2, metin: '', capa: [G.X(60), G.Y(M.carnotBedeli(60, ORNEK.Ts) / kesir) - 20], yer: [0, 0] },
          { no: 3, metin: '', capa: [G.X(H.nbp.T_K) + 4, G.Y(wH) - 26], yer: [0, 0] },
        ]);
      },
    };
  },

  /* ═════════════ 4a · Ön soğutma ve tamamlama ═════════════ */
  yukleme(B) {
    const sat = AKIS.map(([id, ad, renk]) => { const F = A[id], T = F.nbp.T_K; return { id, ad, renk, F, T, onS: M.onSogutmaKutlesi(ORNEK.mDuvar, ORNEK.cDuvar, ORNEK.Ts, T, F.hfg(T)) }; });
    const V = 50, Rk = M.kureYaricapi(V), gk = M.kure(Rk);
    for (const s of sat) { s.Q = qYalitim('kopuk', s.T) * gk.A; s.kn = M.kaynama(s.Q, s.F.hfg(s.T), s.F.rhoS(s.T), V); s.yuk = s.F.rhoS(s.T) * V; }
    const h = sat[0], o = sat[1];
    return {
      anaFikir: `Oda sıcaklığındaki tank kriyojeni önce kaynatır: ${binlik(ORNEK.mDuvar)} kg'lık duvarı soğutmak en çok ${binlik(o.onS)} kg LOX ya da ${binlik(h.onS)} kg LH₂ buharlaştırır. Dolduktan sonra köpüklü tank rampada sürekli kaynar; LH₂ için saatte ${sayi(h.kn.mdot * 3600, 0)} kg tamamlama gerekir.`,
      ozet: 'Üstte yükleme sırası: ön soğutma (chill-down) → hızlı dolum → tamamlama (topping). Tank duvarının rengi sıcaklığı, düzey çizgisi doluluğu gösterir. Altta dört kriyojen için ön soğutmada buharlaşan kütlenin üst sınırı ve rampadaki tamamlama debisi.',
      buyukAd: 'Yükleme aşaması',
      olculer: [['asama', 'Aşama', true], ['duvar', 'Duvar sıcaklığı'], ['dol', 'Doluluk'], ['ons', 'Ön soğutma LH₂ · LOX (üst sınır)'], ['tam', 'Tamamlama LH₂ · LOX']],
      isaretler: [
        { no: 1, baslik: 'Ön soğutma', metin: 'İlk giren sıvı sıcak duvara değince buharlaşır (film kaynaması); hatlar ve tank doyma sıcaklığına inene dek dolum yavaş tutulur. Üst sınır yalnız gizli ısıyı sayar; soğuk buharın duvardan aldığı duyulur ısı gerçek tüketimi düşürür.' },
        { no: 2, baslik: 'Hızlı dolum', metin: 'Duvar soğuyunca debi artırılır. Doluluk %95–98\'e gelince debi yeniden düşer: ullage payı bırakılmalıdır.' },
        { no: 3, baslik: 'Tamamlama (topping)', metin: 'Köpüklü tank rampada sürekli ısı alır ve kaynar; kalkışa saniyeler kalana dek kaynayan miktar kadar sıvı eklenir (replenish). Geri sayım beklerse bu tüketim sürer.' },
      ],
      yontem: `Ön soğutma üst sınırı m = m_d·c_d·(T_i − T_doyma)/h_fg; m_d = ${binlik(ORNEK.mDuvar)} kg, c_d = ${ORNEK.cDuvar} J/kg·K (20–300 K ortalaması için kaba varsayım — metallerin özgül ısısı kriyojenik sıcaklıkta hızla düşer), T_i = ${ORNEK.Ts} K. Tamamlama debisi = köpüklü (${sayi(ORNEK.tKopuk * 1000, 0)} mm, k ${sayi(ORNEK.kKopuk, 2)}) 50 m³ kürenin kaynama debisi ṁ = q·A/h_fg. Üstteki zaman çizelgesi şematiktir (süreler temsilî).`,
      kaynak: `${NIST}. Yükleme sırası genel fırlatma uygulamasıdır; süreler ve duvar özgül ısısı bu çalışmada kaynaktan okunmadı.`,
      darBoy: 980,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 30, sol: 16, sag: 16 } : { alt: 30, sol: 24, sag: 30 });
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 0.93 : ((t % 14) / 14);
        const asama = u < 0.3 ? 0 : u < 0.7 ? 1 : 2;
        const Td = h.T, Tw = asama === 0 ? Td + (ORNEK.Ts - Td) * Math.exp(-5 * u / 0.3) : Td, dol = asama === 0 ? 0.04 * u / 0.3 : asama === 1 ? 0.04 + 0.93 * smooth((u - 0.3) / 0.4) : 0.97 - 0.012 * (0.5 + 0.5 * Math.sin(u * 90));
        /* üst: zaman şeridi + tank */
        const ustH = K.h * (dar ? 0.42 : 0.5), sx = K.x + (dar ? 0 : 20), sw = K.w - (dar ? 0 : 40), sy = K.y + 30;
        const adlar = ['ön soğutma', 'hızlı dolum', 'tamamlama'], sinir = [0, 0.3, 0.7, 1];
        adlar.forEach((ad, i) => { const x0 = sx + sw * sinir[i], w = sw * (sinir[i + 1] - sinir[i]) - 4; c.fillStyle = i === asama ? 'rgba(216,179,106,.22)' : 'rgba(255,255,255,.05)'; c.beginPath(); c.roundRect(x0, sy, w, 26, 4); c.fill(); yaz(c, ad, x0 + w / 2, sy + 17, { boy: 13, kalin: i === asama ? 600 : 400, renk: i === asama ? R.vurgu : R.soluk, hiza: 'center', hale: false }); });
        nokta(c, sx + sw * u, sy + 34, 5, R.vurgu);
        const tw = Math.min(170, K.w * 0.3), th = ustH - 128, tx = K.x + K.w * (dar ? 0.3 : 0.24) - tw / 2, ty = sy + 84;
        const yol = new Path2D(); yol.roundRect(tx, ty, tw, th, tw * 0.38);
        c.save(); c.clip(yol); c.fillStyle = '#121418'; c.fillRect(tx, ty, tw, th);
        const yl = ty + th * (1 - dol); c.fillStyle = sicakRenk(Td); c.fillRect(tx, yl, tw, th);
        const nb = asama === 0 ? 34 : asama === 2 ? 14 : 5; c.fillStyle = 'rgba(236,231,220,.8)';
        for (let i = 0; i < nb; i++) { const a = (i * 0.618) % 1, ph = (t * (0.5 + a) + a * 5) % 1; const yy = ty + th - (ty + th - yl + (asama === 0 ? 30 : 0)) * ph; c.beginPath(); c.arc(tx + 8 + a * (tw - 16), yy, 1.4 + 1.8 * ph, 0, 2 * Math.PI); c.fill(); }
        c.restore();
        c.save(); c.lineWidth = 6; c.strokeStyle = sicakRenk(Tw); c.stroke(yol); c.restore();
        if (asama !== 1) for (let i = 0; i < 8; i++) { const ph = (t * 0.7 + i / 8) % 1; c.fillStyle = `rgba(236,231,220,${0.45 * (1 - ph)})`; c.beginPath(); c.arc(tx + tw / 2 + Math.sin(i * 2.3) * 8 * ph, ty - 8 - ph * 22, 2 + 3 * ph, 0, 2 * Math.PI); c.fill(); }
        const ix = tx + tw + (dar ? 16 : 40);
        [[`duvar ${sayi(Tw, 0)} K`, sicakRenk(Math.max(Tw, 60))], [`doluluk %${sayi(dol * 100, 0)}`, R.murekkep], [asama === 0 ? 'sıvı duvarda buharlaşıyor' : asama === 1 ? 'debi yüksek, kaynama az' : 'kaynayan kadar ekleniyor', R.soluk], ['örnek: LH₂ · renk = sıcaklık', R.soluk]].forEach(([s, renk], i) => yaz(c, s, ix, ty + 26 + i * 22, { boy: i < 2 ? 15 : 12, kalin: i < 2 ? 600 : 400, renk, mono: i >= 2, hale: false }));
        /* alt: iki çubuk grubu */
        const [G1, G2] = ikiBlok({ x: K.x, y: K.y + ustH + 16, w: K.w, h: K.h - ustH - 16 }, B, { oran: 0.5, ara: 50, darOran: 0.5, darAra: 26 });
        const grup = (P, baslik, f, bic) => { const mx = Math.max(...sat.map(f)) * 1.05, bh = Math.min(36, (P.h - 30) / sat.length - 10), bw = P.w - 150; yaz(c, baslik, P.x, P.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
          sat.forEach((s, i) => { const y = P.y + 26 + i * (bh + 10); yaz(c, s.ad.split(' ')[0], P.x + 44, y + bh / 2 + 4, { boy: 13, kalin: 500, hiza: 'right', hale: false }); cubuk(c, P.x + 52, y, bw, bh, f(s) / mx, s.renk); yaz(c, bic(s), P.x + 52 + bw * f(s) / mx + 8, y + bh / 2 + 4, { boy: 12, mono: true }); }); return P.y + 26; };
        const y1 = grup(G1, dar ? 'ön soğutmada buharlaşan (kg, üst sınır)' : `ön soğutmada buharlaşan (kg, üst sınır) · duvar ${binlik(ORNEK.mDuvar)} kg`, (s) => s.onS, (s) => `${binlik(s.onS)} kg`);
        const y2 = grup(G2, 'tamamlama debisi (kg/sa) · 50 m³, köpük', (s) => s.kn.mdot * 3600, (s) => `${sayi(s.kn.mdot * 3600, 0)} kg/sa`);
        B.buyuk(adlar[asama]);
        B.olc('asama', `${asama + 1} / 3 · ${adlar[asama]}`); B.olc('duvar', `${sayi(Tw, 0)} K`); B.olc('dol', `%${sayi(dol * 100, 0)}`); B.olc('ons', `${binlik(h.onS)} · ${binlik(o.onS)} kg`); B.olc('tam', `${sayi(h.kn.mdot * 3600, 0)} · ${sayi(o.kn.mdot * 3600, 0)} kg/sa`);
        B.isaret([
          { no: 1, metin: '', capa: [sx + sw * 0.15, sy - 4], yer: [0, -12] },
          { no: 2, metin: '', capa: [sx + sw * 0.5, sy - 4], yer: [0, -12] },
          { no: 3, metin: '', capa: [sx + sw * 0.85, sy - 4], yer: [0, -12] },
        ]);
        void y1; void y2; void olc;
      },
    };
  },
};
