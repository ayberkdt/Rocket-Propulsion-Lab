/* hip-sahneler.mjs — Hipergolik itkiler sayfasının 2B tuval sahneleri. Hesap hip-model.mjs (saf; denetim.mjs sınar).
   Kabuk: ../roket_yakit_atlas/ry-sayfa.mjs (salt okunur). Yoğunluk ve Isp atlastan (atlas-veri.mjs, yakit-verisi.json). */

import { TUTUSMA, gecikme, tutusmaRK4, sicaklikKapali, merdiven, esHacimOF, tankHacimleri, helyum, SIVILAR, durumu, BESLEME } from './hip-model.mjs';
import { darbeItki, gammaFn } from '../roket_yakit_tek_yakit/tek-model.mjs';
import { urlSayi, urlSecim, urlYaz, kaydirici, etiketSirasi, taraliDolgu, dikdortgen, cokgen } from '../roket_yakit_tek_yakit/ek-cizim.mjs';
import { IKILI, SIVI, araDeger, tepe } from '../roket_yakit_atlas/atlas-veri.mjs';
import { sicaklikRengi, RENK } from '../roket_motor_ortak/renk.mjs';
import { mulberry32 } from '../core/lab-three.mjs';
import { R, clamp, sayi, binlik, link, tuval, alan, faz, yaz, kutu, grafik, egri, nokta, imlec, secimKutusu, guzelTikler, rgb, hexRgb } from '../roket_yakit_atlas/ry-cizim.mjs';

let VERI = null;
async function veri() {
  if (VERI) return VERI;
  const r = await fetch(new URL('../roket_yakit_atlas/veri/yakit-verisi.json', import.meta.url));
  if (!r.ok) throw new Error(`yakit-verisi.json okunamadı (${r.status})`);
  return (VERI = await r.json());
}
const rnd = mulberry32(31);
const PARC = Array.from({ length: 240 }, () => [rnd(), rnd(), rnd()]);
const durgun = (B) => (B.azalt || B.disa) && !B.q.has('t');
const W = (ad, sayfa) => link(`https://en.wikipedia.org/wiki/${sayfa}`, `Wikipedia "${ad}"`);
const K_HIP = W('Hypergolic propellant', 'Hypergolic_propellant');
const OKS = RENK.oks, YAK = RENK.yak, HE = RENK.he;
/* çiftler ve kullanıldıkları yerler: Wikipedia "Hypergolic propellant" (14.11.2026'da okundu) */
const CIFTLER = {
  MMH: { yak: 'MMH', oks: 'NTO', yer: 'Apollo CSM RCS, Space Shuttle OMS/RCS, Ariane 5 EPS, Draco' },
  A50: { yak: 'Aerozine 50', oks: 'NTO', yer: 'Titan II, Apollo Ay Modülü motorları' },
  UDMH: { yak: 'UDMH', oks: 'NTO', yer: 'Proton, Vikas' },
  RFNA: { yak: 'UDMH', oks: 'kırmızı dumanlı nitrik asit', yer: 'MGM-52 Lance, Agena ve Able üst kademeleri' },
};

export async function sahneYap(id, B) { await veri(); return SAHNELER[id](B); }

const SAHNELER = {
  /* ═════════════ A · Temasla tutuşma ═════════════ */
  tutusma(B) {
    let Tc = urlSayi(B, 'T0', 25, -20, 50), cift = urlSecim(B, 'cift', 'MMH', Object.keys(CIFTLER));
    const NOK = [-20, 0, 25, 50].map((T) => [T, tutusmaRK4(T + 273.15).t]);
    let onb = null;
    const hesap = () => { if (onb?.T === Tc) return onb; const T0 = Tc + 273.15, n = tutusmaRK4(T0, { izAdim: 12, dTson: 900 }); return (onb = { T: Tc, T0, tk: gecikme(T0), n }); };
    const g25 = gecikme(298.15), n25 = NOK[2][1];
    return {
      anaFikir: `Hipergolik çift ateşleyici istemez: yakıt ve oksitleyici sıvı fazda değdiği anda ısı açığa çıkar, bu ısı tepkimeyi üstel hızlandırır ve birkaç milisaniyede tutuşur — ısıl patlama modelinde gecikme 25 °C'de ${sayi(n25 * 1000, 1)} ms, 0 °C'de ${sayi(NOK[1][1] * 1000, 0)} ms (temsilî parametreler).`,
      ozet: 'Solda çarpışan iki jet: temas bölgesinde sıvı faz tepkimesi ısı biriktirir (renk sıcaklık), gecikme dolunca buhar fazı tutuşur. Sağ üstte temas bölgesinin sıcaklığı zamana karşı; sağ altta gecikmenin başlangıç sıcaklığına üstel bağlılığı (logaritmik eksen).',
      buyukAd: 'Tutuşma gecikmesi (model, temsilî)',
      olculer: [['tk', 'Kapalı biçim gecikme', true], ['tn', 'Tam Arrhenius (RK4)'], ['or', '25 °C\'ye göre gecikme'], ['ea', 'Ea / (R·T₀)'], ['cift', 'Çift'], ['yer', 'Kullanıldığı yer (kaynaklı)']],
      isaretler: [
        { no: 1, baslik: 'Sıvı faz teması', metin: 'İki jet çarpışınca ince bir karışım tabakası oluşur; hidrazin türevi yakıt ile azot tetroksit daha sıvı fazdayken tepkimeye girer ("spontaneously ignite upon contact with one another" — kaynaklı). Ayrı bir ateşleyici ya da kıvılcım yoktur.' },
        { no: 2, baslik: 'Isıl birikim', metin: 'Tepkime ısısı sıcaklığı yükseltir, sıcaklık tepkime hızını üstel artırır (Arrhenius): önce yavaş bir ısınma, sonra ani kaçış. Adyabatik ısıl patlama (Semenov) modeli bu davranışın biçimini verir.' },
        { no: 3, baslik: 'Soğukta gecikme uzar', metin: 'Gecikme e^(Ea/RT₀) ile ölçeklenir: başlangıç sıcaklığı düştükçe hızla uzar. Uzun gecikmede odada tutuşmamış itici birikir ve tutuşma anında basınç sıçraması ("sert başlatma") olur. Buradaki Ea ve ön çarpan temsilîdir; gerçek gecikme sayıları bu çalışmada bir kaynaktan okunmadı (mertebe: birkaç ms).' },
      ],
      yontem: `dT/dt = B·exp(−Ea/(R·T)); Ea = ${TUTUSMA.Ea / 1000} kJ/mol ve B temsilî (B, kapalı biçim gecikme 25 °C'de ${TUTUSMA.t_ref * 1000} ms olacak biçimde ayarlı). Kapalı biçim (Frank-Kamenetskii üs yaklaşımı): t = (R·T₀²/(Ea·B))·e^(Ea/(R·T₀)). Dolu eğri tam Arrhenius'un RK4 çözümü, kesik eğri kapalı biçim; aralarındaki fark ≈ 2·R·T₀/Ea mertebesindedir (25 °C'de tam çözüm ${sayi(n25 * 1000, 2)} ms). Çiftler arasındaki gecikme farkı modellenmez; seçim yalnız adları ve kullanım örneklerini değiştirir.`,
      kaynak: `${K_HIP} (tanım, çiftler ve kullanım yerleri; 14.11.2026'da okundu — sayfada gecikme süresi verilmiyor). Isıl patlama kuramı: Semenov / Frank-Kamenetskii (ders kitabı bağıntısı; bu çalışmada kaynaktan okunmadı).`,
      denetim(kap) {
        kaydirici(kap, 'Başlangıç sıcaklığı T₀', { anahtar: 'T0', min: -20, max: 50, adim: 1, deger: Tc, bicim: (v) => `${sayi(v, 0)} °C` }, (v) => { Tc = v; B.yenidenCiz(); });
        secimKutusu(kap, 'Yakıt / oksitleyici', Object.entries(CIFTLER).map(([k, v]) => [k, `${v.yak} / ${v.oks === 'NTO' ? 'NTO' : 'RFNA'}`]), cift, (v) => { cift = v; urlYaz('cift', v); B.yenidenCiz(); });
      },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const H = hesap(), C = CIFTLER[cift], pencere = 1.5 * H.n.t, u = faz(B, t, 9, 0.62), ts = u * pencere;
        let Ts = H.T0; for (const [a, b] of H.n.iz) { if (a > ts) break; Ts = b; }
        const yandi = ts >= H.n.t, tt = durgun(B) ? 0.4 : t;
        /* sol: çarpışan jetler */
        const sw = dar ? K.w : K.w * 0.5, sh = dar ? K.h * 0.4 : K.h, ix = K.x + sw * 0.5, iy = K.y + sh * 0.5, L = Math.min(sw * 0.36, sh * 0.42), aci = 32 * Math.PI / 180;
        const a1 = [ix - L * Math.cos(aci), iy - L * Math.sin(aci)], a2 = [ix - L * Math.cos(aci), iy + L * Math.sin(aci)];
        for (const [p, s] of [[a1, -1], [a2, 1]]) taraliDolgu(c, cokgen([[p[0] - 26, p[1] - 12 + s * 8], [p[0] + 4, p[1] - 12 - s * 10], [p[0] + 4, p[1] + 12 - s * 10], [p[0] - 26, p[1] + 12 + s * 8]]));
        c.lineCap = 'round';
        for (const [p, renk] of [[a1, YAK], [a2, OKS]]) { c.strokeStyle = rgb(hexRgb(renk), 0.5); c.lineWidth = dar ? 5 : 8; c.beginPath(); c.moveTo(p[0] + 4, p[1]); c.lineTo(ix, iy); c.stroke(); }
        for (let i = 0; i < 60; i++) { const [a, b2] = PARC[i]; const ph = (tt * 0.9 + a) % 1, p = i % 2 ? a1 : a2; c.fillStyle = i % 2 ? YAK : OKS; c.beginPath(); c.arc(p[0] + 4 + (ix - p[0] - 4) * ph, p[1] + (iy - p[1]) * ph + (b2 - 0.5) * 5, 1.8, 0, 2 * Math.PI); c.fill(); }
        /* temas bölgesi ve yelpaze */
        const isi = clamp((Ts - H.T0) / 600, 0, 1), rr = (dar ? 12 : 18) + 16 * isi;
        const gr = c.createRadialGradient(ix + 6, iy, 2, ix + 6, iy, rr * 1.8); gr.addColorStop(0, sicaklikRengi(Ts)); gr.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = gr; c.globalAlpha = 0.85; c.beginPath(); c.arc(ix + 6, iy, rr * 1.8, 0, 2 * Math.PI); c.fill(); c.globalAlpha = 1;
        const Lf = Math.min(sw * 0.36, 260);
        for (let i = 0; i < 90; i++) {
          const [a, b2, cc] = PARC[60 + i]; const ph = (tt * (0.5 + 0.3 * cc) + a) % 1, th = (b2 - 0.5) * (yandi ? 1.5 : 0.9), d = ph * Lf;
          const px = ix + 6 + d * Math.cos(th), py = iy + d * Math.sin(th);
          if (yandi) { c.fillStyle = `rgba(253,${170 + 60 * (1 - ph) | 0},${110 * (1 - ph) | 0},${0.85 * (1 - ph)})`; c.beginPath(); c.arc(px, py, 2 + 4 * ph, 0, 2 * Math.PI); c.fill(); } else { c.fillStyle = rgb(hexRgb(i % 2 ? YAK : OKS), 0.7 * (1 - ph)); c.beginPath(); c.arc(px, py, 1.6, 0, 2 * Math.PI); c.fill(); }
        }
        yaz(c, `yakıt · ${C.yak}`, a1[0] - 26, a1[1] - 26, { boy: 13, kalin: 500, renk: YAK });
        yaz(c, `oksitleyici · ${C.oks === 'NTO' ? 'NTO' : 'RFNA'}`, a2[0] - 26, a2[1] + 40, { boy: 13, kalin: 500, renk: OKS });
        const dx = dar ? K.x + K.w - 4 : ix + 6, dh = dar ? 'right' : 'center';
        yaz(c, yandi ? 'buhar fazı tutuştu' : `temas bölgesi · ${binlik(Ts)} K`, dx, dar ? K.y + sh + 2 : iy + rr * 1.8 + 24, { boy: 12, mono: true, renk: yandi ? R.k2 : R.murekkep, hiza: dh });
        yaz(c, `t = ${sayi(ts * 1000, 2)} ms`, dx, dar ? K.y + 12 : iy - rr * 1.8 - 12, { boy: 12, mono: true, renk: R.vurgu, hiza: dh });
        /* sağ: T(t) ve gecikme(T₀) */
        const gx = dar ? K.x + 56 : K.x + sw + 70, gw = K.x + K.w - gx - (dar ? 12 : 30), y0 = dar ? K.y + sh + 34 : K.y + 26, kal = K.y + K.h - y0 - 40, ph1 = (kal - 62) / 2;
        const P1 = { x: gx, y: y0, w: gw, h: ph1 }, P2 = { x: gx, y: y0 + ph1 + 62, w: gw, h: ph1 };
        const tm = pencere * 1000, gt = guzelTikler(0, tm, 4);
        const G1 = grafik(c, P1, { x0: 0, x1: tm, y0: 200, y1: 1200, xTik: gt.tik.filter(([v]) => v <= tm), yTik: [[200, '200'], [700, '700'], [1200, binlik(1200)]], xAd: 'temastan sonra zaman (ms)', yAd: 'temas bölgesi sıcaklığı (K)' });
        const kp = []; for (let i = 0; i <= 200; i++) { const s = H.tk * i / 200 * 0.9999, T = sicaklikKapali(s, H.T0); if (T < 1200) kp.push([G1.X(s * 1000), G1.Y(T)]); }
        egri(c, kp, { renk: R.soluk, kalin: 1.4, kesik: [5, 4] });
        egri(c, H.n.iz.filter(([, T]) => T <= 1200).map(([a, b]) => [G1.X(a * 1000), G1.Y(b)]), { renk: R.k2, kalin: 2.4 });
        imlec(c, G1.X(ts * 1000), P1.y, P1.y + P1.h); if (!yandi) nokta(c, G1.X(ts * 1000), G1.Y(Math.min(1200, Ts)), 4.5, R.vurgu);
        yaz(c, `${sayi(H.n.t * 1000, 2)} ms`, P1.x + P1.w, P1.y - 10, { boy: 12, mono: true, renk: R.vurgu, hiza: 'right', hale: false });
        const G2 = grafik(c, P2, { x0: -20, x1: 50, y0: 0.5, y1: 100, logY: true, xTik: [[-20, '−20'], [0, '0'], [25, '25'], [50, '50']], yTik: [[1, '1'], [10, '10'], [100, '100']], xAd: 'başlangıç sıcaklığı T₀ (°C)', yAd: 'tutuşma gecikmesi (ms, log)' });
        const gp = []; for (let T = -20; T <= 50; T += 2) gp.push([G2.X(T), G2.Y(gecikme(T + 273.15) * 1000)]);
        egri(c, gp, { renk: R.soluk, kalin: 1.6, kesik: [5, 4] });
        for (const [T, tn] of NOK) nokta(c, G2.X(T), G2.Y(tn * 1000), 3.6, R.k2);
        imlec(c, G2.X(Tc), P2.y, P2.y + P2.h); nokta(c, G2.X(Tc), G2.Y(H.n.t * 1000), 5, R.vurgu);
        B.buyuk(`${sayi(H.n.t * 1000, 2)} ms`);
        B.olc('tk', `${sayi(H.tk * 1000, 2)} ms`); B.olc('tn', `${sayi(H.n.t * 1000, 2)} ms`); B.olc('or', `${sayi(H.tk / g25, 2)} ×`); B.olc('ea', sayi(TUTUSMA.Ea / (8.314462618 * H.T0), 1)); B.olc('cift', `${C.yak} / ${C.oks}`); B.olc('yer', C.yer);
        B.isaret(dar ? [{ no: 1, metin: '', capa: [ix - 20, iy], yer: [-24, 0] }] : [
          { no: 1, metin: 'sıvı faz teması', capa: [ix - 4, iy], yer: [-110, 0] },
          { no: 2, metin: 'yavaş ısınma, sonra kaçış', capa: [G1.X(H.n.t * 0.8 * 1000), G1.Y(sicaklikKapali(H.tk * 0.7, H.T0))], yer: [-90, -50] },
          { no: 3, metin: 'e^(Ea/RT₀): soğukta uzar', capa: [G2.X(-8), G2.Y(gecikme(265.15) * 1000)], yer: [130, -14] },
        ]);
      },
    };
  },

  /* ═════════════ B · Basınç beslemeli sistem ═════════════ */
  besleme(B) {
    let of = urlSayi(B, 'of', 1.65, 1, 3), pc = urlSayi(B, 'pc', 1.0, 0.5, 2), mp = urlSayi(B, 'mp', 500, 100, 2000);
    const tab = VERI.taramalar.NTO_MMH.noktalar, rO = SIVI.NTO.rho, rF = SIVI.MMH.rho, es = esHacimOF(rO, rF), tp = tepe(tab, 'Isp_vak_s');
    const P0 = 25e6;           // helyum şişesi başlangıç basıncı: temsilî
    const hes = () => { const L = merdiven(pc * 1e6), T = tankHacimleri(mp, of, rO, rF), He = helyum({ Vp: T.V, pTank: L.pTank, p0: P0, pSon: L.pSiseMin }); return { L, T, He, isp: araDeger(tab, of, 'Isp_vak_s'), cs: araDeger(tab, of, 'cstar_m_s'), gs: araDeger(tab, of, 'gamma_s') }; };
    return {
      anaFikir: `Basınç beslemeli hipergolik sistemde pompa da ateşleyici de yoktur: helyum tankları iter, vanalar açılınca çift kendiliğinden tutuşur. NTO/MMH'de yoğunlukların oranı ${sayi(es, 2)} olduğu için O/F ≈ ${sayi(es, 2)}'te iki tank eş hacimlidir — Isp tepesi (O/F ${sayi(tp.OF, 2)}) yakınında.`,
      ozet: 'Soldan sağa: helyum şişesi, regülatör, çek valfler, oksitleyici tankı (yüzey gerilimli PMD kanatları) ve yakıt tankı (diyaframlı), ikili vana, enjektör, oda ve lüle. Tank boyları hacimle orantılıdır. Altta basınç merdiveni ve darbe modunda itki izi.',
      buyukAd: 'Vakum Isp (atlas, ε 40)',
      olculer: [['v', 'Tank hacmi oks. / yakıt', true], ['es', 'Eş hacim O/F = ρ_oks/ρ_yak'], ['pt', 'Tank basıncı'], ['he', 'Helyum kütlesi / şişe hacmi'], ['ths', 'Şişe son sıcaklığı (izentropik)'], ['rho', 'Yığın yoğunluğu'], ['tau', 'Oda zaman sabiti τ (L* 0,8 m)']],
      isaretler: [
        { no: 1, baslik: 'Helyum iter', metin: `Yüksek basınçlı helyum (burada ${P0 / 1e6} MPa, temsilî) regülatörle tank basıncına düşürülür; çek valfler yakıt ve oksitleyici buharlarının geri gelip karışmasını önler. Şişe boşalırken gaz izentropik genleşip soğur; gereken helyum kütlesi kütle korunumundan hesaplanır.` },
        { no: 2, baslik: 'Sıfır g\'de itici alma', metin: 'Yörüngede sıvı tank çıkışında durmaz: diyafram gaz ile sıvıyı ayırır, yüzey gerilimli düzenek (PMD) ise kanat ve süngerlerle sıvıyı çıkışa taşır. Çizim şematiktir.' },
        { no: 3, baslik: 'Ateşleyici yok', metin: 'Vanalar açıldığında çift temasla tutuşur; motor yalnız vana açıp kapatarak defalarca çalıştırılır ("fired repeatedly by cycling the propellant valves" — kaynaklı). Küçük itkilerde oda ablatif ya da ışınımla soğutulur (ders kitabı bilgisi; bu çalışmada kaynaktan okunmadı).' },
      ],
      yontem: `Yoğunluklar atlastan (NTO ${binlik(rO)}, MMH ${rF} kg/m³; el kitabı değerleri). Tank hacimleri V = m/ρ; eş hacim O/F = ρ_oks/ρ_yak. Basınç merdiveni: enjektör kaybı %${BESLEME.dpEnj * 100}·pc, hat ve vana %${BESLEME.dpHat * 100}·pc, regülatör payı ${BESLEME.regPay / 1e6} MPa (temsilî). Helyum: ideal gaz, şişe izentropik (γ = 5/3), ullage gazı 293 K. Isp ve c*: atlasın NTO/MMH tablosu (Rocket Propulsion Lab, pc 6,9 MPa, ε 40 — buradaki pc kaydırıcısı Isp'yi değiştirmez). İtki izi: birinci derece oda dolumu, τ = L*/(Γ²·c*).`,
      kaynak: `${K_HIP} (14.11.2026'da okundu). Yoğunluk ve Isp: roket_yakit_atlas/atlas-veri.mjs ve veri/yakit-verisi.json. Besleme sistemi bağıntıları standart (Sutton & Biblarz; bu çalışmada açılmadı).`,
      denetim(kap) {
        kaydirici(kap, 'Karışım oranı O/F', { anahtar: 'of', min: 1, max: 3, adim: 0.05, deger: of, bicim: (v) => sayi(v, 2) }, (v) => { of = v; B.yenidenCiz(); });
        kaydirici(kap, 'Oda basıncı pc', { anahtar: 'pc', min: 0.5, max: 2, adim: 0.05, deger: pc, bicim: (v) => `${sayi(v, 2)} MPa` }, (v) => { pc = v; B.yenidenCiz(); });
        kaydirici(kap, 'İtici kütlesi', { anahtar: 'mp', min: 100, max: 2000, adim: 50, deger: mp, bicim: (v) => `${binlik(v)} kg` }, (v) => { mp = v; B.yenidenCiz(); });
      },
      ciz(t) {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const H = hes(), tt = durgun(B) ? 0.3 : t, X = (f) => K.x + f * K.w;
        const ust = dar ? 86 : 70, sh = dar ? K.h * 0.34 : K.h * 0.42, yO = K.y + ust + sh * 0.22, yF = K.y + ust + sh * 0.78, ym = (yO + yF) / 2, tr = dar ? 16 : Math.min(34, sh * 0.19);
        const xH = X(0.06), xR = X(0.16), xC = X(0.24), xT0 = X(0.30), LT = X(0.62) - xT0, vMax = Math.max(H.T.Vox, H.T.Vyak);
        const xV = X(0.70), xI = X(0.755), xN = X(0.84), xE = X(0.95);
        const darbe = durgun(B) ? 1 : (tt % 1.6) < 0.7 ? 1 : 0;
        /* hatlar */
        c.lineWidth = 2.4; c.lineJoin = 'round';
        c.strokeStyle = HE; c.beginPath(); c.moveTo(xH, ym); c.lineTo(xC - 12, ym); c.moveTo(xC - 12, yO); c.lineTo(xC - 12, yF); c.moveTo(xC - 12, yO); c.lineTo(xT0, yO); c.moveTo(xC - 12, yF); c.lineTo(xT0, yF); c.stroke();
        const lo = LT * H.T.Vox / vMax, lf = LT * H.T.Vyak / vMax;
        c.strokeStyle = OKS; c.beginPath(); c.moveTo(xT0 + lo, yO); c.lineTo(xV, yO); c.lineTo(xI, ym - 8); c.stroke();
        c.strokeStyle = YAK; c.beginPath(); c.moveTo(xT0 + lf, yF); c.lineTo(xV, yF); c.lineTo(xI, ym + 8); c.stroke();
        /* helyum şişesi, regülatör, çek valfler */
        c.fillStyle = rgb(hexRgb(HE), 0.3); c.strokeStyle = HE; c.lineWidth = 2; c.beginPath(); c.arc(xH, ym, dar ? 13 : 22, 0, 2 * Math.PI); c.fill(); c.stroke();
        taraliDolgu(c, cokgen([[xR - 10, ym - 9], [xR + 10, ym], [xR - 10, ym + 9]]));
        for (const yy of [yO, yF]) { taraliDolgu(c, cokgen([[xC - 7, yy - 7], [xC + 7, yy], [xC - 7, yy + 7]])); c.strokeStyle = '#8c919b'; c.lineWidth = 2; c.beginPath(); c.moveTo(xC + 7, yy - 7); c.lineTo(xC + 7, yy + 7); c.stroke(); }
        /* tanklar */
        const tank = (x, y, len, renk, pmd) => {
          const gaz = 0.38;
          c.save(); c.beginPath(); c.roundRect(x, y - tr, len, 2 * tr, tr); c.clip();
          c.fillStyle = rgb(hexRgb(HE), 0.22); c.fillRect(x, y - tr, len, 2 * tr); c.fillStyle = rgb(hexRgb(renk), 0.5); c.fillRect(x + len * gaz, y - tr, len, 2 * tr);
          if (pmd) { c.strokeStyle = 'rgba(236,231,220,.55)'; c.lineWidth = 1.2; for (const k of [-0.6, 0, 0.6]) { c.beginPath(); c.moveTo(x + len * 0.45, y + k * tr); c.lineTo(x + len - 3, y + k * tr * 0.25); c.stroke(); } }
          else { c.strokeStyle = '#ECE7DC'; c.lineWidth = 2; c.beginPath(); c.moveTo(x + len * gaz, y - tr); c.quadraticCurveTo(x + len * gaz + tr * 0.7, y, x + len * gaz, y + tr); c.stroke(); }
          c.restore(); c.strokeStyle = '#8c919b'; c.lineWidth = 2; c.beginPath(); c.roundRect(x, y - tr, len, 2 * tr, tr); c.stroke();
        };
        tank(xT0, yO, lo, OKS, true); tank(xT0, yF, lf, YAK, false);
        /* ikili vana, enjektör, oda, lüle */
        for (const yy of [yO, yF]) { taraliDolgu(c, cokgen([[xV - 9, yy - 8], [xV + 9, yy + 8], [xV + 9, yy - 8], [xV - 9, yy + 8]])); }
        c.strokeStyle = '#8c919b'; c.lineWidth = 2; c.beginPath(); c.moveTo(xV, yO + 8); c.lineTo(xV, yF - 8); c.stroke();
        const Hc = dar ? 14 : 24, rt = Hc * 0.34, re = Hc * 1.5;
        taraliDolgu(c, dikdortgen(xI, ym - Hc - 4, 8, 2 * Hc + 8));
        c.fillStyle = darbe ? rgb([253, 190, 110], 0.55) : 'rgba(255,255,255,.05)'; c.beginPath(); c.moveTo(xI + 8, ym - Hc); c.lineTo(xN - 14, ym - Hc); c.lineTo(xN, ym - rt); c.lineTo(xE, ym - re); c.lineTo(xE, ym + re); c.lineTo(xN, ym + rt); c.lineTo(xN - 14, ym + Hc); c.lineTo(xI + 8, ym + Hc); c.closePath(); c.fill();
        for (const s of [-1, 1]) taraliDolgu(c, cokgen([[xI + 8, ym + s * Hc], [xN - 14, ym + s * Hc], [xN, ym + s * rt], [xE, ym + s * re], [xE, ym + s * (re + 4)], [xN, ym + s * (rt + 5)], [xN - 14, ym + s * (Hc + 4)], [xI + 8, ym + s * (Hc + 4)]]), { zemin: '#4a3f36', kenar: '#a8896a' });
        /* parçacıklar */
        const yolP = (pts, renk, n, ofs, hizK = 0.25) => { const uz = [0]; for (let i = 1; i < pts.length; i++) uz.push(uz[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); for (let i = 0; i < n; i++) { const s = ((tt * hizK + PARC[ofs + i][0]) % 1) * uz[uz.length - 1]; let k = 1; while (k < uz.length - 1 && uz[k] < s) k++; const f = (s - uz[k - 1]) / Math.max(1e-6, uz[k] - uz[k - 1]); c.fillStyle = renk; c.beginPath(); c.arc(pts[k - 1][0] + (pts[k][0] - pts[k - 1][0]) * f, pts[k - 1][1] + (pts[k][1] - pts[k - 1][1]) * f, 1.9, 0, 2 * Math.PI); c.fill(); } };
        yolP([[xH, ym], [xC - 12, ym], [xC - 12, yO], [xT0 + lo * 0.3, yO]], HE, 9, 0, 0.2); yolP([[xC - 12, ym], [xC - 12, yF], [xT0 + lf * 0.3, yF]], HE, 6, 12, 0.2);
        if (darbe) { yolP([[xT0 + lo, yO], [xV, yO], [xI, ym - 8]], OKS, 7, 24); yolP([[xT0 + lf, yF], [xV, yF], [xI, ym + 8]], YAK, 7, 36);
          for (let i = 0; i < 26; i++) { const [a, b2] = PARC[50 + i]; const ph = (tt * 1.4 + a) % 1; c.fillStyle = `rgba(255,220,170,${0.8 * (1 - ph)})`; c.beginPath(); c.arc(xN + (xE + 30 - xN) * ph, ym + (b2 - 0.5) * 2 * (rt + (re - rt) * Math.min(1.2, ph * 1.3)), 1.6, 0, 2 * Math.PI); c.fill(); } }
        const eU = etiketSirasi(c, [
          { metin: dar ? 'He' : 'helyum şişesi', capa: [xH, ym - (dar ? 13 : 22)], renk: HE }, ...(dar ? [] : [{ metin: 'regülatör', capa: [xR, ym - 8] }]), { metin: dar ? 'çek valf' : 'çek valfler', capa: [xC, yO - 7] },
          { metin: dar ? 'NTO · PMD' : 'oksitleyici tankı · PMD kanatları', capa: [xT0 + lo * 0.6, yO - tr], renk: OKS }, { metin: 'ikili vana', capa: [xV, yO - 8] }, ...(dar ? [] : [{ metin: 'enjektör', capa: [xI + 4, ym - Hc - 4] }]), { metin: dar ? 'oda' : 'oda (ablatif / ışınım soğutmalı)', capa: [xN - 20, ym - Hc - 4] },
        ], { y: K.y + ust - 6, yon: -1, x0: K.x, x1: K.x + K.w, maxSatir: dar ? 4 : 3 });
        const eA = etiketSirasi(c, [{ metin: dar ? 'MMH · diyafram' : 'yakıt tankı · diyafram', capa: [xT0 + lf * 0.5, yF + tr], renk: YAK }, { metin: 'lüle', capa: [(xN + xE) / 2, ym + (rt + re) / 2 + 4] }], { y: yF + tr + 16, yon: 1, x0: K.x, x1: K.x + K.w, maxSatir: 2 });
        /* alt: basınç merdiveni (sıfırdan çubuk) ve itki izi */
        const y1 = yF + tr + (dar ? 56 : 70), kal = K.y + K.h - y1, bw = dar ? K.w : K.w * 0.44;
        const sat = [['oda pc', H.L.pc, R.k2], ['enjektör önü', H.L.pc + H.L.enj, R.baglam], ['tank', H.L.pTank, HE], [dar ? 'regülatör önü' : 'regülatör girişi (en az)', H.L.pSiseMin, R.baglam]];
        const bh = Math.min(26, (dar ? kal * 0.5 : kal - 10) / sat.length), ad = dar ? 150 : 176, bx = K.x + ad, bl = bw - ad - 74;
        yaz(c, 'basınç merdiveni (MPa)', K.x, y1 - 10, { boy: 12, mono: true, renk: R.soluk, hale: false });
        sat.forEach(([a2, v, renk], i) => { const yy = y1 + i * bh, hh = Math.max(8, bh - 7); yaz(c, a2, K.x, yy + hh / 2 + 4, { boy: 12, mono: true, hale: false }); c.fillStyle = rgb(hexRgb(renk), 0.85); c.fillRect(bx, yy, bl * v / 4e6, hh); yaz(c, sayi(v / 1e6, 2), bx + bl * v / 4e6 + 6, yy + hh / 2 + 4, { boy: 12, mono: true, hale: false }); });
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(bx - 0.5, y1 - 3); c.lineTo(bx - 0.5, y1 + sat.length * bh - 4); c.stroke();
        const tau = 0.8 / (gammaFn(H.gs) ** 2 * H.cs);
        const gx = dar ? K.x + 46 : K.x + bw + 80, gy = dar ? y1 + sat.length * bh + 30 : y1 + 6, P = { x: gx, y: gy, w: K.x + K.w - gx - 16, h: K.y + K.h - gy - 36 };
        if (P.h > 30) {
          const G = grafik(c, P, { x0: 0, x1: 0.3, y0: 0, y1: 1.2, xTik: [[0, '0'], [0.1, '100'], [0.2, '200'], [0.3, '300']], yTik: [[0, '0'], [1, '1']], xAd: 'zaman (ms)', yAd: 'itki / kararlı itki · darbe modu' });
          const pts = []; for (let i = 0; i <= 300; i++) { const s = 0.3 * i / 300, f = darbeItki(s % 0.1, 0.04, tau, 1) + (s >= 0.1 ? darbeItki((s % 0.1) + 0.1, 0.04, tau, 1) : 0); pts.push([G.X(s), G.Y(f)]); }
          egri(c, pts, { renk: R.k6, kalin: 2 });
        }
        B.buyuk(`${sayi(H.isp, 1)} s`);
        B.olc('v', `${binlik(H.T.Vox * 1000)} / ${binlik(H.T.Vyak * 1000)} L`); B.olc('es', sayi(es, 3)); B.olc('pt', `${sayi(H.L.pTank / 1e6, 2)} MPa`); B.olc('he', `${sayi(H.He.m0, 2)} kg / ${sayi(H.He.Vs * 1000, 1)} L`); B.olc('ths', `${binlik(H.He.Tson)} K`); B.olc('rho', `${binlik(H.T.yigin)} kg/m³`); B.olc('tau', `${sayi(tau * 1000, 2)} ms`);
        B.isaret(dar ? [{ no: 1, metin: '', capa: [xR + 20, ym], yer: [0, 0] }, { no: 2, metin: '', capa: [xT0 + lo * 0.75, yO], yer: [0, 0] }, { no: 3, metin: '', capa: [xN - 30, ym], yer: [0, 0] }] : [
          { no: 1, metin: 'helyum iter', capa: [(xR + xC) / 2 - 6, ym], yer: [0, 34] },
          { no: 2, metin: `V_oks / V_yak = ${sayi(H.T.Vox / H.T.Vyak, 2)}`, capa: [xT0 + Math.min(lo, lf) * 0.5, ym], yer: [0, 0] },
          { no: 3, metin: 'ateşleyici yok', capa: [xI + 30, ym], yer: [30, re + 40] },
        ], [...eU, ...eA]);
      },
    };
  },

  /* ═════════════ C · Depolanabilirlik ve bedeli ═════════════ */
  depolama(B) {
    let Ta = urlSayi(B, 'Ta', 20, -60, 60);
    const isp = IKILI.filter((s) => ['LOX_LH2', 'LOX_CH4', 'LOX_RP1', 'NTO_MMH'].includes(s.id)).map((s) => ({ ...s, isp: araDeger(VERI.taramalar[s.id].noktalar, s.refOF, 'Isp_vak_s'), Tox: SIVI[s.ox].T, Tfu: SIVI[s.fu].T }));
    const nm = isp.find((s) => s.id === 'NTO_MMH'), lh = isp.find((s) => s.id === 'LOX_LH2');
    const S = Object.fromEntries(SIVILAR.map((s) => [s.id, s]));
    return {
      anaFikir: `Hipergolikler oda sıcaklığında sıvıdır ve yıllarca tankta bekler: MMH ${sayi(S.MMH.don, 0)} ile ${sayi(S.MMH.kay, 1)} °C, NTO ${sayi(S.NTO.don, 1)} ile ${sayi(S.NTO.kay, 1)} °C arasında sıvı. Bedeli başarım ve zehirlilik: NTO/MMH ${sayi(nm.isp, 0)} s verir, LOX/LH₂ ${sayi(lh.isp, 0)} s.`,
      ozet: 'Solda sıvı aralıkları (donma–kaynama, 1 atm): dolu çubuk kaynaklı iki uçlu aralık; MON karışımlarında yalnız donma noktası kaynaklıdır, kaynama ucu açık bırakılmıştır. Dikey çizgi seçili ortam sıcaklığı. Sağda atlasın vakum Isp değerleri (sıfırdan çubuk) ve depolama sıcaklıkları.',
      buyukAd: 'Ortam sıcaklığı',
      olculer: [['dur', 'Sıvı kalanlar', true], ['don', 'Donmuş olanlar (ısıtıcı gerekir)'], ['kay', 'Kaynama noktası üstünde'], ['isp', 'NTO/MMH ↔ LOX/LH₂ vakum Isp'], ['pel', 'PEL: N₂H₄ · MMH · UDMH (ppm)'], ['idlh', 'IDLH: N₂H₄ · MMH · UDMH (ppm)']],
      isaretler: [
        { no: 1, baslik: 'Dar sıvı aralığı: NTO', metin: `Azot tetroksit ${sayi(S.NTO.don, 1)} °C'de donar, ${sayi(S.NTO.kay, 1)} °C'de kaynar (kaynaklı; başka bir sayfa saf NTO donmasını −9 °C verir): tank basınçlı tutulur ve ısıl denetim gerekir. Azot monoksit eklemek donma noktasını düşürür: MON-3 ${S.MON3.don} °C, MON-25 ${S.MON25.don} °C (kaynaklı); bedeli daha düşük oksitleme gücüdür.` },
        { no: 2, baslik: 'Hidrazin donar', metin: `Hidrazin ${S.N2H4.don} °C'de donar; uzay aracında hatlar ve tanklar ısıtıcıyla korunur. MMH (${S.MMH.don} °C) ve UDMH (${S.UDMH.don} °C) çok daha soğuğa dayanır — iki bileşenli sistemlerde hidrazin yerine türevlerinin seçilmesinin bir nedeni budur.` },
        { no: 3, baslik: 'Bedel: Isp ve zehirlilik', metin: `Depolanabilirlik karşılığında Isp kriyojeniklerin altındadır ("lower calorific value than cryogenic combinations" — kaynaklı). Hidrazin türevleri zehirli ve kanserojendir: izin verilen maruziyet sınırı (PEL) N₂H₄ ${String(S.N2H4.pel).replace('.', ',')}, MMH ${String(S.MMH.pel).replace('.', ',')}, UDMH ${String(S.UDMH.pel).replace('.', ',')} ppm (kaynaklı).` },
      ],
      yontem: 'Sıvı aralıkları bilgi kutusu değerleridir (1 atm); basınçlı tankta kaynama noktası yükselir — modellenmedi. Isp: atlasın Rocket Propulsion Lab tablosu, her çiftin referans O/F\'inde, pc 6,9 MPa, ε 40, kayan denge. Depolama sıcaklıkları atlas SIVI kaydından.',
      kaynak: `Sıvı aralıkları ve maruziyet sınırları (14.11.2026'da okundu): ${W('Dinitrogen tetroxide', 'Dinitrogen_tetroxide')}, ${W('Mixed oxides of nitrogen', 'Mixed_oxides_of_nitrogen')}, ${W('Hydrazine', 'Hydrazine')}, ${W('Monomethylhydrazine', 'Monomethylhydrazine')}, ${W('Unsymmetrical dimethylhydrazine', 'Unsymmetrical_dimethylhydrazine')}. Aerozine 50 ve IRFNA için sayısal aralık kaynakta bulunamadı; çizilmedi. Isp: roket_yakit_atlas/veri/yakit-verisi.json.`,
      denetim(kap) { kaydirici(kap, 'Ortam sıcaklığı', { anahtar: 'Ta', min: -60, max: 60, adim: 1, deger: Ta, bicim: (v) => `${sayi(v, 0)} °C` }, (v) => { Ta = v; B.yenidenCiz(); }); },
      ciz() {
        const { c } = tuval(B), K = alan(B, { alt: 46, sol: 16, sag: 16 }), dar = K.w < 620;
        const sw = dar ? K.w : K.w * 0.56, ad = dar ? 118 : 150, dw = dar ? 0 : 74, P = { x: K.x + ad, y: K.y + 30, w: sw - ad - dw - 10, h: dar ? K.h * 0.46 : K.h - 30 - 44 };
        const G = grafik(c, P, { x0: -70, x1: 130, y0: 0, y1: 1, xTik: (dar ? [-50, 0, 50, 100] : [-50, -25, 0, 25, 50, 75, 100, 125]).map((v) => [v, String(v).replace('-', '−')]), yTik: [], xAd: 'sıcaklık (°C), 1 atm', xIzgara: true });
        const rh = P.h / SIVILAR.length;
        SIVILAR.forEach((s, i) => {
          const yy = P.y + i * rh + rh * 0.24, hh = rh * 0.52, renk = s.tur === 'oks' ? OKS : YAK, d = durumu(s, Ta);
          yaz(c, s.ad, K.x, yy + hh / 2 + 4, { boy: 12, mono: true, renk, hale: false });
          if (s.kay != null) { c.fillStyle = rgb(hexRgb(renk), 0.78); c.fillRect(G.X(s.don), yy, G.X(s.kay) - G.X(s.don), hh); }
          else { const x1 = G.X(S.NTO.kay); c.fillStyle = rgb(hexRgb(renk), 0.3); c.fillRect(G.X(s.don), yy, x1 - G.X(s.don), hh); c.strokeStyle = renk; c.lineWidth = 1.4; c.setLineDash([4, 3]); c.strokeRect(G.X(s.don) + 0.7, yy + 0.7, x1 - G.X(s.don) - 1.4, hh - 1.4); c.setLineDash([]); c.fillStyle = renk; c.fillRect(G.X(s.don), yy, 3, hh); }
          if (!dar) yaz(c, d === 'kati' ? 'donmuş' : d === 'gaz' ? 'kaynar' : d === 'sivi?' ? 'sıvı*' : 'sıvı', P.x + P.w + 12, yy + hh / 2 + 4, { boy: 12, mono: true, renk: d === 'kati' || d === 'gaz' ? R.k2 : R.k3, hale: false });
        });
        imlec(c, G.X(Ta), P.y, P.y + P.h);
        if (!dar) yaz(c, '* kaynama noktası kaynakta yok: üst uç açık', K.x, P.y + P.h + 32, { boy: 12, mono: true, renk: R.soluk, hale: false });
        yaz(c, `${sayi(Ta, 0)} °C`, G.X(Ta), P.y - 8, { boy: 12, mono: true, renk: R.vurgu, hiza: 'center', hale: false });
        /* sağ: Isp çubukları */
        const gx = dar ? K.x : K.x + sw + 30, gy = dar ? P.y + P.h + 62 : K.y + 44, gw = K.x + K.w - gx, ad2 = dar ? 96 : 104, bx = gx + ad2, bl = gw - ad2 - 52, bh = Math.min(dar ? 26 : 74, (K.y + K.h - gy - 4) / isp.length);
        yaz(c, 'vakum Isp (s) · atlas, ε 40', gx, gy - 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        isp.forEach((s, i) => { const yy = gy + i * bh, hh = dar ? Math.max(8, bh - 8) : 20;
          yaz(c, s.kisa, gx, yy + hh / 2 + 4, { boy: 12, mono: true, renk: s.id === 'NTO_MMH' ? R.vurgu : R.murekkep, hale: false });
          c.fillStyle = rgb(hexRgb(s.renk), 0.85); c.fillRect(bx, yy, bl * s.isp / 500, hh); yaz(c, sayi(s.isp, 0), bx + bl * s.isp / 500 + 6, yy + hh / 2 + 4, { boy: 12, mono: true, hale: false });
          if (!dar) yaz(c, `depolama: ${binlik(s.Tox)} K / ${binlik(s.Tfu)} K · ${s.tur}`, bx, yy + hh + 18, { boy: 12, mono: true, renk: R.soluk, hale: false }); });
        c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(bx - 0.5, gy - 3); c.lineTo(bx - 0.5, gy + isp.length * bh - (dar ? 4 : 30)); c.stroke();
        const grup = (d) => SIVILAR.filter((s) => durumu(s, Ta).startsWith(d)).map((s) => s.id.replace('N2H4', 'N₂H₄').replace('MON3', 'MON-3').replace('MON25', 'MON-25')).join(', ') || '—';
        B.buyuk(`${sayi(Ta, 0)} °C`);
        B.olc('dur', grup('sivi')); B.olc('don', grup('kati')); B.olc('kay', grup('gaz')); B.olc('isp', `${sayi(nm.isp, 0)} s ↔ ${sayi(lh.isp, 0)} s`);
        B.olc('pel', `${String(S.N2H4.pel).replace('.', ',')} · ${String(S.MMH.pel).replace('.', ',')} · ${String(S.UDMH.pel).replace('.', ',')}`); B.olc('idlh', `${S.N2H4.idlh} · ${S.MMH.idlh} · ${S.UDMH.idlh}`);
        const yR = (i) => P.y + i * rh + rh * 0.5;
        B.isaret(dar ? [] : [
          { no: 1, metin: `dar aralık: ${sayi(S.NTO.kay - S.NTO.don, 0)} °C`, capa: [G.X(S.NTO.kay), yR(0)], yer: [110, 0] },
          { no: 2, metin: `donma +${sayi(S.N2H4.don, 0)} °C`, capa: [G.X(S.N2H4.don), yR(3)], yer: [-100, 0] },
          { no: 3, metin: 'bedel: Isp', capa: [bx + bl * nm.isp / 500 + 34, gy + 3 * bh + 10], yer: [90, 0] },
        ]);
        void faz; void kutu; void clamp;
      },
    };
  },
};
