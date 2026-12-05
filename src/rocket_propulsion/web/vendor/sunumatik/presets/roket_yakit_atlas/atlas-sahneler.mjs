/* atlas-sahneler.mjs — Roket yakıtı atlasının 2B tuval sahneleri. Veri ve hesap atlas-veri.mjs'te (saf;
   scripts/validate-roket-yakit.mjs sınar); termokimya tablosu veri/yakit-verisi.json (Rocket Propulsion Lab).

   Her sahne bir iddiadır (anaFikir, sayıları veriden), sahnede ①②③ işaretleri, panelde kilit ölçüler.
   Görsel dil: koyu zemin; yakıt renkleri ry-cizim.mjs sözleşmesinden (her sayfada aynı); dolu nokta = denge hesabı,
   içi boş nokta = yayın değeri; her eğri doğrudan etiketli. */

import { atlasKur, IKILI, SIVI, G0, araDeger, tepe, tankDv } from './atlas-veri.mjs';
import { R, clamp, lerp, smooth, sayi, binlik, link, tuval, alan, faz, yaz, olc, grafik, tikler, guzelTikler, egri, bant, nokta, imlec, cubuk, etiketleriDiz, dugmeGrubu, secimKutusu, hexRgb, rgb, darMi, sahneBoy, ikiBlok, etiket } from './ry-cizim.mjs';

let VERI = null, ATLAS = null;
async function yukle() {
  if (VERI) return;
  const r = await fetch(new URL('./veri/yakit-verisi.json', import.meta.url));
  if (!r.ok) throw new Error(`veri/yakit-verisi.json okunamadı (${r.status})`);
  VERI = await r.json();
  ATLAS = atlasKur(VERI);
}
const kayit = (id) => ATLAS.find((k) => k.id === id);
const RPL = 'Rocket Propulsion Lab (yerel kütüphane) <code>thermochemistry/rocket_performance.py</code> — sonsuz alanlı oda, kayan denge; NASA CEA 3.3.4 ile %1 içinde kapılı (<code>tests/reference_data/cea_gate_points.json</code>)';
const KAYNAK_GENEL = `${RPL}; NIST WebBook SRD 69 (${link('https://webbook.nist.gov/chemistry/fluid/', 'yoğunluklar')}); Cardiff, Mulkey & Bacha 2014 (${link('https://ntrs.nasa.gov/citations/20140008870', 'NTRS 20140008870')}); Kibbey (${link('https://ntrs.nasa.gov/citations/20240015535', 'NTRS 20240015535')}); Thomas & Petersen, ${link('https://doi.org/10.2514/6.2021-1971', 'AIAA 2021-1971')}.`;
const isi = (k) => (k.kaynakTur === 'hesap' ? 'dolu' : 'bos');
/** Yakıt imi: dolu (hesap) ya da içi boş (yayın) daire. */
function yakitImi(c, x, y, k, r = 6) {
  if (k.kaynakTur === 'hesap') nokta(c, x, y, r, k.renk);
  else { c.save(); c.strokeStyle = k.renk; c.lineWidth = 2.2; c.fillStyle = R.zemin; c.beginPath(); c.arc(x, y, r - 1, 0, 2 * Math.PI); c.fill(); c.stroke(); c.restore(); }
}

export async function sahneYap(id, B) {
  await yukle();
  const yap = SAHNELER[id];
  if (!yap) throw new Error(`bilinmeyen sahne: ${id}`);
  const s = yap(B);
  s.boyut ??= () => sahneBoy(B, s.darBoy ?? 780);      // telefon: bloklar alt alta, sahne satırı sabit yükseklik
  return s;
}

const SAHNELER = {
  /* ═════════════ 1a · On yakıt ═════════════ */
  kart(B) {
    const satir = [...ATLAS].sort((a, b) => b.IspVak - a.IspVak);
    const lh2 = kayit('LOX_LH2'), apcp = kayit('APCP'), rp1 = kayit('LOX_RP1');
    const enYogun = [...ATLAS].sort((a, b) => b.rho - a.rho)[0];
    const kolon = [
      { ad: 'Depolama sıcaklığı (K, log)', w: 0.26 },
      { ad: 'Yığın yoğunluk (kg/m³)', w: 0.2, max: 1900, al: 'rho', bic: (v) => binlik(v) },
      { ad: 'Vakum Isp (s)', w: 0.2, max: 470, al: 'IspVak', bic: (v) => sayi(v, 0) },
      { ad: 'ρ·Isp (g/cm³·s)', w: 0.2, max: 600, al: 'rhoIsp', bic: (v) => sayi(v, 0) },
    ];
    let vurguIdx = 0;
    return {
      anaFikir: `En yüksek Isp LOX/LH₂'de (${sayi(lh2.IspVak, 0)} s), ama yığın yoğunluğu yalnız ${binlik(lh2.rho)} kg/m³; ${enYogun.kisa} ${binlik(enYogun.rho)} kg/m³ ile en yoğun yakıttır.`,
      ozet: 'On yakıt dört ölçüyle yan yana: depolama sıcaklığı, oksitleyici + yakıt karışımının yığın yoğunluğu, vakum özgül itkisi ve ikisinin çarpımı ρ·Isp. Satırlar vakum Isp\'ye göre sıralı.',
      buyukAd: 'Vurgulanan satır',
      olculer: [['isp', 'Vakum Isp', true], ['rho', 'Yığın yoğunluk'], ['rhoisp', 'ρ·Isp'], ['tc', 'Oda sıcaklığı Tc'], ['kaynak', 'Değerin kaynağı']],
      isaretler: [
        { no: 1, baslik: 'En yüksek Isp, en düşük yoğunluk', metin: `LOX/LH₂: ${sayi(lh2.IspVak, 0)} s ama ${binlik(lh2.rho)} kg/m³ — aynı kütle için RP-1'in ${sayi(rp1.rho / lh2.rho, 1)} katı hacim ister.` },
        { no: 2, baslik: 'En yoğun: katı yakıt', metin: `APCP yığın yoğunluğu ${binlik(apcp.rho)} kg/m³ (Kibbey, STAR-48BV); kuramsal vakum Isp ≈ ${sayi(apcp.IspVak, 0)} s.` },
        { no: 3, baslik: 'Dolu ve boş daire', metin: 'Dolu daire: bu çalışmada RPL denge çözücüsüyle hesaplandı (pc = 6,89 MPa, ε = 40). İçi boş daire: yayın değeri (temeli satırda yazar: kuramsal / modellenmiş / teslim).' },
      ],
      yontem: `Yığın yoğunluk ρ = (1 + r)/(r/ρₒ + 1/ρ_f), r = referans O/F (RPL PropellantPair.reference_oxidizer_fuel_ratio: LH₂ 5,55; CH₄ 3,4; RP-1 2,7; MMH 1,65; hibrit 7,5). İkili sistemlerde Isp, Tc ve ρ bu O/F'te tablodan doğrusal ara değerdir. H₂O₂ %98: tam ayrışma, donmuş genleşme, pc 1 MPa, ε 50. Hidrazin ve yeşil yakıtlar Cardiff 2014'ün görev analizi değerleri (sistem/model Isp'si — kuramsal değil); yeşillerin yoğunluğu "hidrazinden %50 / %30 yoğun" oranından.`,
      kaynak: KAYNAK_GENEL,
      sec() { vurguIdx = 0; },
      darBoy: 700,
      ciz(t) {
        if (darMi(B)) return this.cizDar(t);
        const { c } = tuval(B), K = alan(B, { alt: 64, sol: 24, sag: 24 });
        const satH = Math.min(76, (K.h - 60) / satir.length), adW = Math.min(230, K.w * 0.2);
        const solAlan = Math.min(220, K.w * 0.16);              // sağda işaret etiketleri için boş sütun
        const x0 = K.x + adW, kw = K.w - adW - solAlan;
        let x = x0;
        const kx = kolon.map((k) => { const a = x; x += k.w * kw / 0.86; return a; });
        const kgen = kolon.map((k) => k.w * kw / 0.86 - 18);
        kolon.forEach((k, i) => yaz(c, k.ad, kx[i], K.y + 14, { boy: 12, mono: true, renk: R.soluk, hale: false }));
        const sure = (B.azalt || B.disa) && !B.q.has('t') ? 99 : t;
        const tur = 2.6, dongu = (sure - 3.2) / tur;
        vurguIdx = dongu < 0 ? -1 : Math.floor(dongu) % satir.length;
        const logT = (T) => (Math.log10(T) - Math.log10(15)) / (Math.log10(400) - Math.log10(15));
        satir.forEach((k, i) => {
          const y = K.y + 34 + i * satH, yc = y + satH / 2;
          const giris = smooth((sure - i * 0.12) / 0.5), buyu = smooth((sure - 0.6 - i * 0.12) / 1.6);
          if (giris <= 0) return;
          const vur = i === vurguIdx;
          c.save(); c.globalAlpha = giris;
          if (vur) { c.fillStyle = 'rgba(216,179,106,.08)'; c.fillRect(K.x - 8, y + 2, K.w + 16, satH - 4); }
          yakitImi(c, K.x + 8, yc, k, 6);
          yaz(c, k.kisa, K.x + 22, yc - 2, { boy: 13, kalin: 500, hale: false });
          yaz(c, k.tur, K.x + 22, yc + 13, { boy: 12, renk: R.soluk, hale: false, mono: true });
          /* sıcaklık: log eksende oksitleyici (▲) ve yakıt (●) */
          const tw = kgen[0], tx = kx[0];
          c.strokeStyle = R.cizgi; c.lineWidth = 1; c.beginPath(); c.moveTo(tx, yc + .5); c.lineTo(tx + tw, yc + .5); c.stroke();
          const Tl = [];
          if (k.Tox) Tl.push([k.Tox, 'o'], [k.Tfu, 'f']); else Tl.push([k.id === 'APCP' ? 293 : 298, 'f']);
          const ust = Tl.length === 2 && Math.abs(Tl[0][0] - Tl[1][0]) < 25;   // iki işaret üst üste: dikey ayır
          for (const [T, tip] of Tl) {
            const px = tx + logT(T) * tw, yo = ust ? (tip === 'o' ? -6 : 6) : 0;
            const kr = T < 150 ? '#9bd3ff' : R.murekkep;
            c.fillStyle = kr;
            if (tip === 'o') { c.beginPath(); c.moveTo(px, yc + yo - 6); c.lineTo(px + 5.5, yc + yo + 4); c.lineTo(px - 5.5, yc + yo + 4); c.closePath(); c.fill(); }
            else { c.beginPath(); c.arc(px, yc + yo, 4.5, 0, 2 * Math.PI); c.fill(); }
          }
          for (let j = 1; j < kolon.length; j++) {
            const kk = kolon[j], v = k[kk.al];
            cubuk(c, kx[j], yc - 5, kgen[j] - 46, 10, buyu * v / kk.max, vur ? R.vurgu : k.renk);
            yaz(c, kk.bic(v), kx[j] + kgen[j] - 40, yc + 4, { boy: 12, mono: true, renk: vur ? R.vurgu : R.murekkep, hale: false });
          }
          c.restore();
        });
        /* sıcaklık ekseni ölçeği (en alt) */
        const tx = kx[0], tw = kgen[0], yAlt = K.y + 34 + satir.length * satH + 12;
        for (const T of [20, 90, 300]) { const px = tx + logT(T) * tw; yaz(c, `${T}`, px, yAlt, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false }); }
        yaz(c, '▲ oksitleyici · ● yakıt', tx + tw, yAlt + 16, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
        const v = satir[Math.max(0, vurguIdx)];
        B.buyuk(vurguIdx < 0 ? '—' : v.kisa);
        B.olc('isp', `${sayi(v.IspVak, 0)} s`); B.olc('rho', `${binlik(v.rho)} kg/m³`); B.olc('rhoisp', `${sayi(v.rhoIsp, 0)} g/cm³·s`);
        B.olc('tc', v.Tc ? `${binlik(v.Tc)} K` : '— (yayında yok)'); B.olc('kaynak', v.kaynakTur === 'hesap' ? 'RPL denge hesabı' : `yayın · ${v.temel}`);
        B.altyazi(vurguIdx < 0 ? '' : `${v.ad}: ateşleme ${v.atesleme}; örnek ${v.ornek}.`);
        const iy = (id) => { const i = satir.findIndex((k) => k.id === id); return K.y + 34 + i * satH + satH / 2; };
        /* işaret etiketleri sağdaki boş sütunda; ok satırın son değerine */
        const sagX = K.x + K.w - solAlan / 2, ucX = kx[3] + kgen[3] + 4;
        if (sure > 2.2) B.isaret([
          { no: 1, metin: 'en yüksek Isp', capa: [ucX, iy('LOX_LH2')], yer: [sagX - ucX, 0] },
          { no: 2, metin: 'en yoğun', capa: [ucX, iy('APCP')], yer: [sagX - ucX, 0] },
          { no: 3, metin: 'içi boş: yayın', capa: [ucX, iy('LMP103S')], yer: [sagX - ucX, 0] },
        ]);
      },
      /* telefon: satır = ad (üst) + üç çubuk (alt); sıcaklık sütunu 1b sahnesinde */
      cizDar(t) {
        const { c } = tuval(B), K = alan(B, { alt: 92, sol: 16, sag: 16 });
        const sure = (B.azalt || B.disa) && !B.q.has('t') ? 99 : t;
        const dongu = (sure - 3.2) / 2.6;
        vurguIdx = dongu < 0 ? -1 : Math.floor(dongu) % satir.length;
        const kol3 = kolon.slice(1), kw3 = K.w / 3, satH = Math.min(60, (K.h - 26) / satir.length);
        ['ρ (kg/m³)', 'Isp (s)', 'ρ·Isp (g/cm³·s)'].forEach((ad, j) => yaz(c, ad, K.x + j * kw3, K.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false }));
        const capa = {};
        satir.forEach((k, i) => {
          const y = K.y + 24 + i * satH, vur = i === vurguIdx;
          const giris = smooth((sure - i * 0.12) / 0.5), buyu = smooth((sure - 0.6 - i * 0.12) / 1.6);
          if (giris <= 0) return;
          c.save(); c.globalAlpha = giris;
          if (vur) { c.fillStyle = 'rgba(216,179,106,.08)'; c.fillRect(K.x - 8, y + 1, K.w + 16, satH - 2); }
          yakitImi(c, K.x + 7, y + 15, k, 5);
          const nw = yaz(c, k.kisa, K.x + 19, y + 19, { boy: 13, kalin: 500, hale: false });
          capa[k.id] = [K.x + 19 + nw + 8, y + 15];
          kol3.forEach((kk, j) => {
            const x = K.x + j * kw3, v = k[kk.al];
            cubuk(c, x, y + 30, kw3 - 56, 8, buyu * v / kk.max, vur ? R.vurgu : k.renk);
            yaz(c, kk.bic(v), x + kw3 - 50, y + 39, { boy: 12, mono: true, renk: vur ? R.vurgu : R.murekkep, hale: false });
          });
          c.restore();
        });
        const v = satir[Math.max(0, vurguIdx)];
        B.buyuk(vurguIdx < 0 ? '—' : v.kisa);
        B.olc('isp', `${sayi(v.IspVak, 0)} s`); B.olc('rho', `${binlik(v.rho)} kg/m³`); B.olc('rhoisp', `${sayi(v.rhoIsp, 0)} g/cm³·s`);
        B.olc('tc', v.Tc ? `${binlik(v.Tc)} K` : '— (yayında yok)'); B.olc('kaynak', v.kaynakTur === 'hesap' ? 'RPL denge hesabı' : `yayın · ${v.temel}`);
        B.altyazi(vurguIdx < 0 ? '' : `${v.ad}: ateşleme ${v.atesleme}; örnek ${v.ornek}.`);
        if (sure > 2.2) B.isaret([
          { no: 1, metin: 'en yüksek Isp', capa: capa.LOX_LH2, yer: [100, 0] },
          { no: 2, metin: 'en yoğun', capa: capa.APCP, yer: [90, 0] },
          { no: 3, metin: 'içi boş: yayın', capa: capa.LMP103S, yer: [100, 0] },
        ].filter((m) => m.capa));
      },
    };
  },

  /* ═════════════ 1b · Depolama ve güvenlik ═════════════ */
  elleclik(B) {
    const sivilar = ['LH2', 'LOX', 'LCH4', 'N2O', 'RP1', 'NTO', 'MMH', 'N2H4', 'H2O2'].map((k) => ({ k, ...SIVI[k] }));
    const ates = [
      ['Temasla tutuşur (hipergolik)', ['NTO_MMH']],
      ['Ateşleyici gerekir', ['LOX_LH2', 'LOX_CH4', 'LOX_RP1', 'N2O_HTPB', 'APCP']],
      ['Katalizör yatağı', ['N2H4', 'H2O2', 'AFM315E', 'LMP103S']],
    ];
    const zehir = [
      ['Çok yüksek — SCAPE giysisi', ['NTO_MMH', 'N2H4']],
      ['Orta', ['APCP', 'H2O2']],
      ['Düşük', ['LOX_LH2', 'LOX_CH4', 'LOX_RP1', 'N2O_HTPB', 'AFM315E', 'LMP103S']],
    ];
    return {
      anaFikir: 'LH₂ 20 K\'de, LOX 90 K\'de durur; NTO/MMH yıllarca oda sıcaklığında bekler ve temasla tutuşur — bedeli SCAPE giysisi gerektiren zehirliliktir.',
      ozet: 'Üstte depolama sıcaklığı (logaritmik eksen) ve her sıvının o sıcaklıktaki yoğunluğu; altta ateşleme türü ve elleçleme zehirliliği grupları. Grup çerçevesi = aynı sınıf.',
      buyukAd: 'İmleç sıcaklığı',
      olculer: [['sivi', 'İmleçteki sıvı', true], ['rho', 'O sıcaklıkta yoğunluk'], ['kaynak', 'Yoğunluk kaynağı']],
      isaretler: [
        { no: 1, baslik: 'Derin kriyojenik', metin: 'LH₂ 1 atm\'de 20,3 K\'de kaynar (NIST); yoğunluğu 70,8 kg/m³ — LOX\'un on altıda biri. Kaynama kaybı uzun görevlerde depolamayı sınırlar.' },
        { no: 2, baslik: 'Kendi basıncında oksitleyici', metin: 'N₂O 20 °C\'de 5,05 MPa buhar basıncıyla sıvıdır (NIST): hibrit motorlarda pompasız besleme sağlar, ama ayrışması ekzotermiktir.' },
        { no: 3, baslik: 'Hipergolik = zehirli', metin: 'NTO/MMH ve hidrazin SCAPE (kendi solunum havalı koruyucu giysi) ile elleçlenir; yeşil yakıtlar bu yükü kaldırmak için geliştirildi (Cardiff 2014).' },
      ],
      yontem: 'Sıcaklıklar 1 atm kaynama noktası (kriyojenler) ya da oda sıcaklığı (depolanabilirler). Yoğunluklar atlas-veri.mjs SIVI tablosu: LOX, LH₂, LCH₄, N₂O NIST WebBook SRD 69 doyma tablosundan bu çalışmada okundu; RP-1, NTO, MMH, N₂H₄, H₂O₂ el kitabı değerleri (doğrulanmadı). Zehirlilik ve ateşleme sınıfları niteldir.',
      kaynak: `NIST WebBook SRD 69 (${link('https://webbook.nist.gov/chemistry/fluid/', 'webbook.nist.gov/chemistry/fluid')}); SCAPE ve yeşil yakıt gerekçesi: Cardiff, Mulkey & Bacha 2014 (${link('https://ntrs.nasa.gov/citations/20140008870', 'NTRS 20140008870')}).`,
      darBoy: 900,
      ciz(t) {
        if (darMi(B)) return this.cizDar(t);
        const { c } = tuval(B), K = alan(B, { alt: 30 });
        const ustH = K.h * 0.6;
        const T0 = 15, T1 = 400, lx = (T) => K.x + 40 + (Math.log10(T) - Math.log10(T0)) / (Math.log10(T1) - Math.log10(T0)) * (K.w - 80);
        const ay = K.y + ustH - 26;
        /* sıcaklık şeridi: soğuk mavi → oda */
        const g = c.createLinearGradient(lx(T0), 0, lx(T1), 0); g.addColorStop(0, 'rgba(155,211,255,.35)'); g.addColorStop(0.6, 'rgba(155,211,255,.05)'); g.addColorStop(1, 'rgba(253,158,111,.12)');
        c.fillStyle = g; c.fillRect(lx(T0), ay - 3, lx(T1) - lx(T0), 6);
        for (const T of [20, 50, 100, 200, 300]) { yaz(c, `${T} K`, lx(T), ay + 22, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false }); c.fillStyle = R.cizgi; c.fillRect(lx(T), ay + 4, 1, 6); }
        const u = faz(B, t, 10, 0.5), Timl = T0 * (T1 / T0) ** (0.08 + 0.84 * (0.5 - 0.5 * Math.cos(2 * Math.PI * u)));
        /* sıvılar: sütun yüksekliği yoğunlukla orantılı */
        const hmax = ustH - 90, sirali = [...sivilar].sort((a, b) => a.T - b.T);
        /* aynı sıcaklıktaki sıvılar (≈ 290–298 K) üst üste binmesin: ileri geçişte en az 64 px, geri geçişte eksen sonu sınırı */
        const xs = sirali.map((s) => lx(s.T)), xmax = lx(T1) - 10;
        for (let i = 1; i < xs.length; i++) xs[i] = Math.max(xs[i], xs[i - 1] + 64);
        if (xs[xs.length - 1] > xmax) { xs[xs.length - 1] = xmax; for (let i = xs.length - 2; i >= 0; i--) xs[i] = Math.min(xs[i], xs[i + 1] - 64); }
        const yer = sirali.map((s, i) => [s, xs[i]]);
        let enYakin = null, dmin = 1e9;
        for (const [s, x] of yer) {
          const h = hmax * s.rho / 1500, xt = lx(s.T);
          const yakin = Math.abs(Math.log(s.T / Timl)); if (yakin < dmin) { dmin = yakin; enYakin = s; }
          const parla = Math.exp(-((yakin * 6) ** 2));
          c.fillStyle = s.T < 150 ? `rgba(155,211,255,${0.35 + 0.5 * parla})` : `rgba(236,231,220,${0.25 + 0.5 * parla})`;
          c.beginPath(); c.roundRect(x - 14, ay - 8 - h, 28, h, 3); c.fill();
          c.strokeStyle = R.cizgi; c.beginPath(); c.moveTo(x, ay - 8); c.lineTo(xt, ay - 2); c.stroke();
          yaz(c, s.ad, x, ay - 16 - h, { boy: 13, kalin: 500, hiza: 'center' });
          yaz(c, `${binlik(s.rho)}`, x, ay - 32 - h, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
        }
        /* imleç yalnız eksen şeridinde: sütun etiketlerinin üstünden çizgi geçmez (en yakın sütun parlayarak gösterir) */
        imlec(c, lx(Timl), ay - 7, ay + 9); nokta(c, lx(Timl), ay, 5, R.vurgu);
        yaz(c, 'sütun yüksekliği ∝ yoğunluk (kg/m³) · eksen: depolama sıcaklığı (log)', K.x, K.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* alt: iki grup kümesi */
        const altY = K.y + ustH + 24, altH = K.h - ustH - 24, kw = (K.w - 24) / 2;
        const grupCiz = (baslik, gruplar, x) => {
          yaz(c, baslik, x, altY + 4, { boy: 12, mono: true, renk: R.soluk, hale: false });
          const gh = (altH - 20) / gruplar.length;
          gruplar.forEach(([ad, ids], i) => {
            const y = altY + 16 + i * gh;
            c.fillStyle = 'rgba(255,255,255,.035)'; c.strokeStyle = R.cizgi; c.beginPath(); c.roundRect(x, y, kw, gh - 8, 6); c.fill(); c.stroke();
            yaz(c, ad, x + 12, y + 20, { boy: 13, kalin: 500, hale: false });
            let cx = x + 12, cy = y + 34;
            ids.forEach((id, j) => {
              const k = kayit(id); const tw = olc(c, k.kisa, { boy: 12, mono: true }) + 30;
              if (cx + tw > x + kw - 8) { cx = x + 12; cy += 24; }
              const gir = smooth((((B.azalt || B.disa) && !B.q.has('t')) ? 99 : t) * 1.5 - i * 0.5 - j * 0.12);
              c.save(); c.globalAlpha = gir; c.fillStyle = 'rgba(10,12,15,.9)'; c.beginPath(); c.roundRect(cx, cy, tw - 6, 20, 10); c.fill();
              yakitImi(c, cx + 11, cy + 10, k, 5); yaz(c, k.kisa, cx + 21, cy + 14, { boy: 12, mono: true, hale: false }); c.restore();
              cx += tw;
            });
          });
        };
        grupCiz('Ateşleme', ates, K.x);
        grupCiz('Elleçleme zehirliliği', zehir, K.x + kw + 24);
        B.buyuk(`${binlik(Timl)} K`);
        B.olc('sivi', `${enYakin.ad} · ${sayi(enYakin.T, 1)} K`); B.olc('rho', `${binlik(enYakin.rho)} kg/m³`); B.olc('kaynak', enYakin.dogrulandi ? 'NIST SRD 69 (okundu)' : 'el kitabı (doğrulanmadı)');
        const xLH2 = yer.find(([s]) => s.k === 'LH2')[1], xN2O = yer.find(([s]) => s.k === 'N2O')[1];
        const gh0 = (altH - 20) / 3;
        B.isaret([
          { no: 1, metin: 'derin kriyojenik', capa: [xLH2 + 16, ay - 10 - hmax * 70.8 / 1500], yer: [120, -70] },
          /* ② sütunun tam üstünde, ok dikey: komşu sütun etiketlerinin (MMH, N₂H₄) arasından geçer, hiçbirini kesmez */
          { no: 2, metin: 'kendi basıncında sıvı', capa: [xN2O, ay - 50 - hmax * 785 / 1500], yer: [0, -(ay - 50 - hmax * 785 / 1500 - (K.y + 44))] },
          /* ③ grup kutusunun başlık satırının sağ ucunda: yakıt çiplerinin üstünden ok geçmez */
          { no: 3, metin: 'hipergolik = zehirli', capa: [K.x + kw + 24 + kw - 14, altY + 16 + 17], yer: [-96, 0] },
        ]);
      },
      /* telefon: sıcaklığa göre sıralı yatay çubuklar + iki grup kümesi alt alta */
      cizDar(t) {
        const { c } = tuval(B), K = alan(B, { alt: 24, sol: 16, sag: 16 });
        const sirali = [...sivilar].sort((a, b) => a.T - b.T);
        const u = faz(B, t, 10, 0.5), Timl = 15 * (400 / 15) ** (0.08 + 0.84 * (0.5 - 0.5 * Math.cos(2 * Math.PI * u)));
        yaz(c, 'sıvı · depolama T (K) · yoğunluk (kg/m³)', K.x, K.y + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
        let enYakin = null, dmin = 1e9; const satY = {};
        for (const s of sirali) { const d = Math.abs(Math.log(s.T / Timl)); if (d < dmin) { dmin = d; enYakin = s; } }
        const sh = 28, bx = K.x + 138, bw = K.w - 138 - 48;
        sirali.forEach((s, i) => {
          const y = K.y + 24 + i * sh, vur = s === enYakin; satY[s.k] = y + sh / 2;
          if (vur) { c.fillStyle = 'rgba(216,179,106,.08)'; c.fillRect(K.x - 8, y, K.w + 16, sh); }
          yaz(c, s.ad, K.x, y + 18, { boy: 13, kalin: 500, hale: false });
          yaz(c, sayi(s.T, 1), K.x + 128, y + 18, { boy: 12, mono: true, renk: s.T < 150 ? '#9bd3ff' : R.soluk, hiza: 'right', hale: false });
          cubuk(c, bx, y + 9, bw, 10, s.rho / 1500, s.T < 150 ? '#9bd3ff' : (vur ? R.vurgu : R.baglam));
          yaz(c, binlik(s.rho), K.x + K.w, y + 18, { boy: 12, mono: true, hiza: 'right', hale: false });
        });
        let y0 = K.y + 24 + sirali.length * sh + 22; const kutuY = {};
        const grupCiz = (baslik, gruplar, anahtar) => {
          yaz(c, baslik, K.x, y0 + 4, { boy: 12, mono: true, renk: R.soluk, hale: false }); y0 += 14;
          gruplar.forEach(([ad, ids], gi) => {
            /* önce çip satırlarını say (kutu yüksekliği içerikten) */
            let cx = K.x + 10, sat = 1; const yer = [];
            for (const id of ids) { const k = kayit(id), tw = olc(c, k.kisa, { boy: 12, mono: true }) + 30; if (cx + tw > K.x + K.w - 6) { cx = K.x + 10; sat++; } yer.push([k, cx, sat - 1, tw]); cx += tw; }
            const gh = 34 + sat * 24 + 6;
            c.fillStyle = 'rgba(255,255,255,.035)'; c.strokeStyle = R.cizgi; c.beginPath(); c.roundRect(K.x, y0, K.w, gh, 6); c.fill(); c.stroke();
            yaz(c, ad, K.x + 10, y0 + 20, { boy: 13, kalin: 500, hale: false });
            if (gi === 0) kutuY[anahtar] = y0 + 16;
            for (const [k, x, r, tw] of yer) { const cy = y0 + 32 + r * 24; c.fillStyle = 'rgba(10,12,15,.9)'; c.beginPath(); c.roundRect(x, cy, tw - 6, 20, 10); c.fill(); yakitImi(c, x + 11, cy + 10, k, 5); yaz(c, k.kisa, x + 21, cy + 14, { boy: 12, mono: true, hale: false }); }
            y0 += gh + 8;
          });
          y0 += 12;
        };
        grupCiz('Ateşleme', ates, 'ates');
        grupCiz('Elleçleme zehirliliği', zehir, 'zehir');
        B.buyuk(`${binlik(Timl)} K`);
        B.olc('sivi', `${enYakin.ad} · ${sayi(enYakin.T, 1)} K`); B.olc('rho', `${binlik(enYakin.rho)} kg/m³`); B.olc('kaynak', enYakin.dogrulandi ? 'NIST SRD 69 (okundu)' : 'el kitabı (doğrulanmadı)');
        /* dar ekranda işaretler yalnız numara (açıklaması paneldeki "Görselde" listesinde) */
        B.isaret([
          { no: 1, metin: '', capa: [bx + bw * 70.8 / 1500 + 6, satY.LH2], yer: [34, 0] },
          { no: 2, metin: '', capa: [bx + bw * 785 / 1500 + 6, satY.N2O], yer: [34, 0] },
          { no: 3, metin: '', capa: [K.x + K.w - 30, kutuY.zehir], yer: [0, 0] },
        ]);
      },
    };
  },

  /* ═════════════ 2a · Isp ve O/F ═════════════ */
  'isp-of'(B) {
    const ikili = IKILI.map((s) => kayit(s.id));
    let mod = 'vak', secili = 'LOX_RP1';
    const al = () => (mod === 'vak' ? 'Isp_vak_s' : 'Isp_sl_s');
    const tp = (k) => (mod === 'vak' ? k.tepeVak : k.tepeSl);
    const lh2 = kayit('LOX_LH2'), rp1 = kayit('LOX_RP1');
    return {
      anaFikir: `Isp tepesi stokiyometrinin yakıtça zengin tarafında: LOX/LH₂ O/F ${sayi(lh2.tepeVak.OF, 1)}'te tepe yapar (stokiyometri ${sayi(lh2.stok, 2)}), LOX/RP-1 ${sayi(rp1.tepeVak.OF, 1)}'de (stokiyometri ${sayi(rp1.stok, 2)}).`,
      ozet: 'Beş çift yakıtlı sistemin vakum (ε = 40) ya da deniz seviyesi (en iyi ε) özgül itkisi, oksitleyici/yakıt kütle oranına göre. Kesik dikey çizgi stokiyometrik oran; nokta tepe. Hibrit eğrinin bandı HTPB oluşum entalpisi belirsizliği.',
      buyukAd: 'İmleçte Isp',
      olculer: [['of', 'O/F (imleç)', true], ['tepe', 'Tepe Isp · O/F'], ['stok', 'Stokiyometrik O/F'], ['tc', 'Tc (imleç)'], ['m', 'M (imleç)'], ['pc', 'pc · ε']],
      isaretler: [
        { no: 1, baslik: 'Tepe yakıtça zengin', metin: 'Fazla yakıt ürünlere hafif H₂ ve CO katar: molekül kütlesi M, sıcaklık Tc\'den hızlı düşer ve c* ∝ √(Tc/M) yükselir.' },
        { no: 2, baslik: 'Stokiyometri', metin: 'Tam yanma oranı (CO₂ + H₂O + N₂). Tc buraya yakın tepe yapar; Isp tepesi solunda kalır.' },
        { no: 3, baslik: 'Hibrit bandı', metin: 'HTPB oluşum entalpisi literatürde −593 … +821 kJ/kg yayılır (Thomas & Petersen 2021). Bant ΔHf = −500 ve +500 kJ/kg ile hesaplandı; orta çizgi +114 kJ/kg (R-45M/IPDI).' },
      ],
      yontem: `Her nokta RPL solve_rocket_performance ile çözüldü: pc = 6,894 MPa (hibrit 3 MPa), sonsuz alanlı oda, kayan denge, vakum ε = 40. Deniz seviyesi Isp: pe = 101 325 Pa olan en iyi ε (ε ızgarası 3–30 + log ε parabolü). Reaktan sıcaklıkları CEA thermo.inp atamaları (O₂(L) 90,17 K, H₂(L) 20,27 K, CH₄(L) 111,64 K, RP-1/MMH/NTO 298,15 K); N₂O doymuş sıvı 293 K (NIST entalpi farkı). Tepe yeri komşu üç noktadan parabolle.`,
      kaynak: KAYNAK_GENEL,
      denetim(kap) {
        dugmeGrubu(kap, 'Genleşme', [['vak', 'Vakum ε 40'], ['sl', 'Deniz seviyesi']], mod, (v) => { mod = v; B.yenidenCiz(); });
        secimKutusu(kap, 'İmleçteki sistem', ikili.map((k) => [k.id, k.ad]), secili, (v) => { secili = v; B.yenidenCiz(); });
      },
      darBoy: 640,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K0 = alan(B, dar ? { alt: 46, sol: 44, sag: 86 } : { alt: 46, sol: 64, sag: 120 });
        const K = { x: K0.x, y: K0.y + 20, w: K0.w, h: K0.h - 20 };
        const y0 = mod === 'vak' ? 240 : 200, y1 = mod === 'vak' ? 470 : 410;
        const G = grafik(c, K, { x0: 0.5, x1: 11.5, y0, y1, xTik: tikler(dar ? 2 : 1, 11, dar ? 2 : 1), yTik: tikler(y0, y1, 50), xAd: dar ? 'O/F (kütlece)' : 'O/F (oksitleyici / yakıt, kütlece)', yAd: mod === 'vak' ? 'Vakum Isp (s), ε = 40' : 'Deniz seviyesi Isp (s), pe = pa' });
        const iz = smooth(((B.azalt || B.disa) && !B.q.has('t') ? 99 : t) / 2.4);
        const etik = [];
        for (const k of ikili) {
          const n = k.noktalar, m = Math.max(2, Math.round(n.length * iz));
          const pts = n.slice(0, m).map((p) => [G.X(p.OF), G.Y(p[al()])]);
          if (k.id === 'N2O_HTPB' && mod === 'vak') {
            const b = VERI.taramalar.N2O_HTPB.dHf_bandi;
            bant(c, b['500'].map((p) => [G.X(p.OF), G.Y(p.Isp_vak_s)]), b['-500'].map((p) => [G.X(p.OF), G.Y(p.Isp_vak_s)]), k.renk, 0.2 * iz);
          }
          egri(c, pts, { renk: k.renk, kalin: k.id === secili ? 3 : 2, alfa: k.id === secili ? 1 : 0.75 });
          /* stokiyometri */
          const xs = G.X(k.stok);
          if (xs < K.x + K.w) { c.save(); c.setLineDash([3, 4]); c.strokeStyle = k.renk; c.globalAlpha = 0.55 * iz; c.beginPath(); c.moveTo(xs, G.Y(araDeger(n, Math.min(k.stok, n[n.length - 1].OF), al())) - 8); c.lineTo(xs, K.y + K.h); c.stroke(); c.restore(); }
          if (iz > 0.95) { const T = tp(k); nokta(c, G.X(T.OF), G.Y(T.deger), 4.5, k.renk); }
          const son = n[n.length - 1];
          etik.push({ x: K.x + K.w + 8, y: G.Y(son[al()]), metin: k.kisa, renk: k.renk });
          c.save(); c.strokeStyle = k.renk; c.globalAlpha = 0.35; c.setLineDash([2, 3]); c.beginPath(); c.moveTo(G.X(son.OF) + 4, G.Y(son[al()])); c.lineTo(K.x + K.w + 4, G.Y(son[al()])); c.stroke(); c.restore();
        }
        etiketleriDiz(c, etik, { ymin: K.y + 6, ymax: K.y + K.h - 4 });
        /* imleç seçili sistemde O/F taraması */
        const k = kayit(secili), n = k.noktalar, ofa = n[0].OF, ofb = n[n.length - 1].OF;
        const u = faz(B, t, 9, 0.55), of = lerp(ofa, ofb, 0.5 - 0.5 * Math.cos(2 * Math.PI * u));
        if (iz > 0.95) {
          const v = araDeger(n, of, al());
          imlec(c, G.X(of), K.y, K.y + K.h);
          nokta(c, G.X(of), G.Y(v), 6, R.vurgu);
          /* seçili sistemin stokiyometrisine göre yön: solu yakıtça zengin, sağı oksitleyicice zengin (fakir) */
          const xs = G.X(k.stok), ye = K.y + K.h - 14;
          if (xs > K.x + 120 && xs < K.x + K.w - 60) { etiket(c, '◄ yakıtça zengin', xs - 6, ye, { renk: k.renk, hiza: 'right' }); etiket(c, 'fakir ►', xs + 6, ye, { renk: k.renk }); }
          B.buyuk(`${sayi(v, 1)} s`);
          B.olc('of', `${sayi(of, 2)} · ${k.kisa}`); B.olc('tepe', `${sayi(tp(k).deger, 1)} s · ${sayi(tp(k).OF, 2)}`); B.olc('stok', sayi(k.stok, 2));
          B.olc('tc', `${binlik(araDeger(n, of, 'Tc_K'))} K`); B.olc('m', `${sayi(araDeger(n, of, 'M_g_mol'), 2)} g/mol`);
          B.olc('pc', `${sayi(k.pc / 1e6, 2)} MPa · ${mod === 'vak' ? 'ε 40' : `ε ${sayi(araDeger(n, of, 'eps_sl'), 1)}`}`);
        }
        const h2 = lh2.tepeVak, hb = kayit('N2O_HTPB');
        if (iz > 0.95) B.isaret([
          { no: 1, metin: 'tepe: yakıtça zengin', capa: [G.X(tp(lh2).OF), G.Y(tp(lh2).deger) - 6], yer: [40, -34] },
          { no: 2, metin: dar ? '' : 'stokiyometri', capa: [G.X(lh2.stok), G.Y(y0 + 0.42 * (y1 - y0))], yer: dar ? [22, 0] : [70, 0] },
          ...(mod === 'vak' ? [{ no: 3, metin: dar ? '' : 'ΔHf belirsizlik bandı', capa: [G.X(9.5), G.Y(araDeger(hb.noktalar, 9.5, 'Isp_vak_s'))], yer: [-60, 50] }] : []),
        ]);
      },
    };
  },

  /* ═════════════ 2b · Tc, M ve c* ═════════════ */
  'tc-m'(B) {
    let secili = 'LOX_CH4';
    const k0 = kayit('LOX_CH4'), tcT = tepe(k0.noktalar, 'Tc_K'), csT = tepe(k0.noktalar, 'cstar_m_s');
    const URUN_RENK = { H2O: '#48a7fe', CO2: '#e371b5', CO: '#fd9e6f', H2: '#40dbaa', OH: '#fec829', N2: '#8c919b', O2: '#55dcfe', H: '#c8ffe8', O: '#9bd3ff', NO: '#ffd2a6' };
    return {
      anaFikir: `LOX/CH₄'te Tc tepesi O/F ${sayi(tcT.OF, 2)}'te (${binlik(tcT.deger)} K), c* tepesi O/F ${sayi(csT.OF, 2)}'te: zengin karışımda M, Tc'den hızlı düşer ve c* ∝ √(Tc/M) yükselir.`,
      ozet: 'Seçili sistemde O/F boyunca oda sıcaklığı Tc, molekül kütlesi M ve karakteristik hız c*; altta imlecin bulunduğu O/F\'te odadaki ürünlerin mol kesirleri. Üç panel aynı O/F ekseninde.',
      buyukAd: 'İmleçte c*',
      olculer: [['of', 'O/F (imleç)', true], ['tc', 'Tc'], ['m', 'M'], ['g', 'γ (donmuş, oda)'], ['tepeler', 'Tc tepesi · c* tepesi']],
      isaretler: [
        { no: 1, baslik: 'Tc tepesi', metin: 'Sıcaklık en yüksek değerine stokiyometriye yakın ulaşır; çok yüksek Tc\'de ayrışma (OH, H, O) tepeyi biraz zengin tarafa çeker.' },
        { no: 2, baslik: 'c* tepesi daha zengin', metin: 'c* = √(γRTc)/(γ·√((2/(γ+1))^((γ+1)/(γ−1)))) — R = Rᵤ/M. M düştükçe c* artar. Kesik eğri yalnız k·√(Tc/M) ölçeklemesidir (stokiyometride c* değerine oturtulmuş): tepesi de zengin taraftadır; c* ile arasındaki fark γ değişiminden gelir (kapalı biçim γ_s ile tabloyu %0,3 içinde verir — doğrulayıcı A16).' },
        { no: 3, baslik: 'Ürün karışımı', metin: 'Zengin tarafta H₂ ve CO payı artar (hafif), fakir tarafta O₂ ve OH görünür.' },
      ],
      yontem: 'Tc ve M: RPL kayan denge oda istasyonu (r.chamber). γ: aynı bileşimin HP dengesinde cp/cv (donmuş, LocalEquilibriumProvider). c* = pc/(ṁ/A_t), boğazda kütle akısı en büyük olan basınç (RPL altın oran araması). Ürünler: oda istasyonunun en büyük altı mol kesri.',
      kaynak: KAYNAK_GENEL,
      denetim(kap) { secimKutusu(kap, 'Sistem', IKILI.map((s) => [s.id, s.ad]), secili, (v) => { secili = v; B.yenidenCiz(); }); },
      darBoy: 800,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 40, sol: 54, sag: 14 } : { alt: 40, sol: 70, sag: 40 });
        const k = kayit(secili), n = k.noktalar, ofa = n[0].OF, ofb = n[n.length - 1].OF;
        const barH = 50, ara = 40, ph = (K.h - barH - 60 - 2 * ara) / 3;
        const paneller = [['Tc_K', 'Tc (K)', 50], ['M_g_mol', 'M (g/mol)', 1], ['cstar_m_s', 'c* (m/s)', 10]];
        const u = faz(B, t, 9, 0.5), of = lerp(ofa, ofb, 0.5 - 0.5 * Math.cos(2 * Math.PI * u));
        const capalar = {}; let kokEtiket = null;
        paneller.forEach(([al, ad, yuv], i) => {
          const vs = n.map((p) => p[al]); const gt = guzelTikler(Math.min(...vs), Math.max(...vs), 3);
          const P = { x: K.x, y: K.y + i * (ph + ara), w: K.w, h: ph };
          const G = grafik(c, P, { x0: ofa, x1: ofb, y0: gt.lo, y1: gt.hi, xTik: i === 2 ? tikler(ofa, ofb, (ofb - ofa > 4 ? 1 : 0.5) * (dar ? 2 : 1)) : [], yTik: gt.tik, yAd: ad, xAd: i === 2 ? 'O/F (oksitleyici / yakıt)' : '' });
          void yuv;
          /* c* panelinde açıklayıcı eğri: k·√(Tc/M), stokiyometriye en yakın noktada c* değerine ölçekli — tepe kaymasını M taşır */
          if (al === 'cstar_m_s') {
            const kok = (p) => Math.sqrt(p.Tc_K / p.M_g_mol); let j0 = 0; n.forEach((p, q) => { if (Math.abs(p.OF - k.stok) < Math.abs(n[j0].OF - k.stok)) j0 = q; });
            const olcek = n[j0].cstar_m_s / kok(n[j0]);
            const pts = n.map((p) => [G.X(p.OF), clamp(G.Y(olcek * kok(p)), P.y, P.y + P.h)]);
            egri(c, pts, { renk: R.murekkep, kalin: 1.4, kesik: [5, 4], alfa: 0.8 });
            kokEtiket = [pts[0][0] + 8, Math.max(P.y + 11, pts[0][1] - 16)];
          }
          egri(c, n.map((p) => [G.X(p.OF), G.Y(p[al])]), { renk: k.renk, kalin: 2.4 });
          const T = tepe(n, al);
          if (al !== 'M_g_mol') { nokta(c, G.X(T.OF), G.Y(T.deger), 4.5, k.renk); capalar[al] = [G.X(T.OF), G.Y(T.deger)]; }
          imlec(c, G.X(of), P.y, P.y + P.h);
          nokta(c, G.X(of), G.Y(araDeger(n, of, al)), 5, R.vurgu);
          if (al === 'cstar_m_s' && kokEtiket) etiket(c, 'kesik: k·√(Tc/M)', kokEtiket[0], kokEtiket[1], { mono: true, renk: R.murekkep });
          const xs = G.X(k.stok);
          c.save(); c.setLineDash([3, 4]); c.strokeStyle = R.silik; if (xs > P.x && xs < P.x + P.w) { c.beginPath(); c.moveTo(xs, P.y); c.lineTo(xs, P.y + P.h); c.stroke(); } c.restore();
          /* zeminli etiket: imleç çizgisi etiketin altında kalır, yazıyı kesmez */
          if (i === 0 && xs > P.x && xs < P.x + P.w) { const sol = xs < P.x + P.w - 100; etiket(c, 'stokiyometri', xs + (sol ? 5 : -5), P.y + 12, { mono: true, renk: R.soluk, hiza: sol ? 'left' : 'right' }); }
          if (i === 1 && xs > P.x + 120 && xs < P.x + P.w - 60) { etiket(c, '◄ yakıtça zengin', xs - 6, P.y + P.h - 14, { renk: R.soluk, hiza: 'right' }); etiket(c, 'fakir ►', xs + 6, P.y + P.h - 14, { renk: R.soluk }); }
        });
        /* ürün çubuğu: imlece en yakın tablo noktası */
        let j = 0; n.forEach((p, i) => { if (Math.abs(p.OF - of) < Math.abs(n[j].OF - of)) j = i; });
        const ur = n[j].oda_urunleri, by = K.y + K.h - barH + 18;
        yaz(c, `Oda ürünleri (mol kesri) · O/F ${sayi(n[j].OF, 2)}`, K.x, by - 6, { boy: 12, mono: true, renk: R.soluk, hale: false });
        let x = K.x; const top = ur.reduce((s, [, v]) => s + v, 0);
        for (const [ad, v] of ur) {
          const w = K.w * v / Math.max(top, 1e-9); const kr = URUN_RENK[ad] ?? '#8c919b';
          c.fillStyle = rgb(hexRgb(kr), 0.75); c.fillRect(x, by + 2, Math.max(0, w - 2), 20);
          const et = `${ad.replace('2', '₂')} ${sayi(v * 100, 0)}%`;
          if (w > olc(c, et, { boy: 12, mono: true }) + 8) yaz(c, et, x + 5, by + 16, { boy: 12, mono: true, renk: '#0B0D11', hale: false, kalin: 600 });
          x += w;
        }
        const tcp = tepe(n, 'Tc_K'), csp = tepe(n, 'cstar_m_s');
        B.buyuk(`${binlik(araDeger(n, of, 'cstar_m_s'))} m/s`);
        B.olc('of', `${sayi(of, 2)} · ${k.kisa}`); B.olc('tc', `${binlik(araDeger(n, of, 'Tc_K'))} K`); B.olc('m', `${sayi(araDeger(n, of, 'M_g_mol'), 2)} g/mol`);
        B.olc('g', sayi(araDeger(n, of, 'gamma_donmus'), 3)); B.olc('tepeler', `${sayi(tcp.OF, 2)} · ${sayi(csp.OF, 2)}`);
        B.isaret([
          { no: 1, metin: 'Tc tepesi', capa: capalar.Tc_K, yer: [dar ? -70 : 60, 26] },
          { no: 2, metin: dar ? 'c* tepesi' : 'c* tepesi: daha zengin', capa: capalar.cstar_m_s, yer: dar ? [10, -30] : [-90, 30] },
          { no: 3, metin: dar ? '' : 'ürün karışımı', capa: [K.x + K.w * (dar ? 0.9 : 0.45), by + 4], yer: [0, -40] },
        ]);
      },
    };
  },

  /* ═════════════ 3a · Yoğunluk–Isp ═════════════ */
  'yogunluk-isp'(B) {
    let olcut = 'rho1';
    const lh2 = kayit('LOX_LH2'), rp1 = kayit('LOX_RP1'), apcp = kayit('APCP');
    const m = (s) => (s === 'rho1' ? 1 : 0.3);
    const perf = (k, s) => (k.rho / 1000) ** m(s) * k.IspVak;
    const sira = (s) => [...ATLAS].sort((a, b) => perf(b, s) - perf(a, s)).findIndex((k) => k.id === 'LOX_LH2') + 1;
    return {
      anaFikir: `ρ·Isp ölçütüyle LOX/LH₂ on yakıtın ${sira('rho1')}.'si (LOX/RP-1 ondan ${sayi(perf(rp1, 'rho1') / perf(lh2, 'rho1'), 1)} kat iyi); kütle sınırlı aşamanın ölçütü ρ^0,3·Isp ile ${sira('rho03')}. sıraya çıkar.`,
      ozet: 'Yatay eksen karışımın yığın yoğunluğu, düşey eksen vakum Isp. Kesik eğriler eşit başarım çizgileri: ρ·Isp (hacim sınırlı aşama) ya da Kibbey\'in ρ^0,3·Isp yaklaşımı (kütle sınırlı aşama). Sağ üste doğru daha iyi.',
      buyukAd: 'Seçili ölçütte birinci',
      olculer: [['bir', 'Birinci', true], ['iki', 'İkinci'], ['lh2', 'LOX/LH₂ sırası'], ['olcut', 'Ölçüt']],
      isaretler: [
        { no: 1, baslik: 'Eşit başarım çizgisi', metin: 'Aynı eğri üstündeki iki yakıt, seçili ölçüte göre aynı başarımı verir. ρ·Isp eğrileri hiperbol; ρ^0,3·Isp eğrileri çok daha yatık.' },
        { no: 2, baslik: 'Üs neden 1/3\'ten küçük', metin: 'Kibbey (NTRS 20240015535) Denk. 3: kuru kütle motor hacmiyle orantılıysa f_i = f_ref·ρ_ref/ρ. Δv\'yi yoğunluğa bağlayan üs görev ve yapı payına göre 0,05–0,25 arası; "ρ·Isp" yoğunluğun etkisini abartır.' },
        { no: 3, baslik: 'Katı yakıt', metin: `APCP ${binlik(apcp.rho)} kg/m³ yoğunlukla ρ·Isp ölçütünde öndedir; Isp'si sıvı çiftlerin altındadır.` },
      ],
      yontem: 'Noktalar atlas kayıtları (atlas-veri.mjs atlasKur): ikili sistemlerde referans O/F\'teki RPL vakum Isp\'si (ε 40) ve yığın yoğunluk; H₂O₂ hesap (ε 50, 1 MPa); APCP kuramsal CEA ε 54,8; tek yakıtlılar Cardiff 2014 sistem/model değerleri. Eşit başarım: ρ^m·Isp = sabit, m = 1 ya da 0,3.',
      kaynak: KAYNAK_GENEL,
      denetim(kap) { dugmeGrubu(kap, 'Başarım ölçütü', [['rho1', 'ρ·Isp'], ['rho03', 'ρ^0,3·Isp']], olcut, (v) => { olcut = v; B.yenidenCiz(); }); },
      darBoy: 640,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 44, sag: 30 } : { alt: 46, sol: 64, sag: 30 });
        const G = grafik(c, K, { x0: 0, x1: 2000, y0: 150, y1: 470, xTik: tikler(0, 2000, dar ? 500 : 250).map(([v]) => [v, binlik(v)]), yTik: tikler(150, 450, 50), xAd: 'Yığın yoğunluk (kg/m³)', yAd: 'Vakum Isp (s)', xIzgara: false });
        const sirali = [...ATLAS].sort((a, b) => perf(b, olcut) - perf(a, olcut));
        const lo = perf(sirali[sirali.length - 1], olcut), hi = perf(sirali[0], olcut);
        const u = faz(B, t, 8, 0.75), sev = lerp(lo * 0.95, hi * 1.02, smooth(u * 1.25));
        /* eşit başarım eğrileri */
        const seviyeler = olcut === 'rho1' ? [100, 200, 300, 400, 500, 600] : [150, 200, 250, 300, 350, 400];
        const egriPts = (P) => { const out = []; for (let rho = 40; rho <= 2000; rho += 10) { const isp = P / (rho / 1000) ** m(olcut); if (isp >= 150 && isp <= 470) out.push([G.X(rho), G.Y(isp)]); } return out; };
        for (const P of seviyeler) { const p = egriPts(P); egri(c, p, { renk: R.silik, kalin: 1, kesik: [4, 5] }); if (p.length) yaz(c, sayi(P, 0), p[p.length - 1][0] + 4, p[p.length - 1][1] - 4, { boy: 12, mono: true, renk: R.soluk }); }
        egri(c, egriPts(sev), { renk: R.vurgu, kalin: 2 });
        /* noktalar */
        const etik = [];
        for (const k of ATLAS) {
          const gecti = perf(k, olcut) <= sev;
          const x = G.X(k.rho), y = G.Y(k.IspVak);
          c.save(); c.globalAlpha = gecti ? 1 : 0.55; yakitImi(c, x, y, k, 7); c.restore();
          etik.push({ x: x + 11, y, metin: k.kisa, renk: gecti ? R.murekkep : R.soluk });
        }
        /* etiket çakışma: yakın noktalar için sol/sağ */
        for (const e of etik) { const sag = e.x + olc(c, e.metin, { boy: 13, kalin: 500 }) > K.x + K.w; if (sag) { e.hiza = 'right'; e.x -= 22; } }
        const solE = etik.filter((e) => e.hiza === 'right'), sagE = etik.filter((e) => e.hiza !== 'right');
        const grupla = (L) => { const sorted = [...L].sort((a, b) => a.x - b.x); const kume = []; for (const e of sorted) { const kk = kume.find((g) => Math.abs(g[0].x - e.x) < 90); if (kk) kk.push(e); else kume.push([e]); } return kume; };
        for (const e of etik) if (e.metin === sirali[0].kisa) e.y += e.hiza === 'right' ? 20 : -13;      // birincinin etiketi vurgulu eğrinin üstünde kalsın
        for (const g of [...grupla(sagE), ...grupla(solE)]) etiketleriDiz(c, g, { aralik: 19, ymin: K.y + 8, ymax: K.y + K.h - 6 });
        for (const e of etik) etiket(c, e.metin, e.x - 4, e.y, { boy: 13, renk: e.renk, hiza: e.hiza ?? 'left', dolgu: 4 });
        B.buyuk(sirali[0].kisa);
        B.olc('bir', `${sirali[0].kisa} · ${sayi(perf(sirali[0], olcut), 0)}`); B.olc('iki', `${sirali[1].kisa} · ${sayi(perf(sirali[1], olcut), 0)}`);
        B.olc('lh2', `${sirali.findIndex((k) => k.id === 'LOX_LH2') + 1}. / ${sirali.length}`); B.olc('olcut', olcut === 'rho1' ? 'ρ·Isp (g/cm³·s)' : 'ρ^0,3·Isp (Kibbey)');
        const p3 = egriPts(seviyeler[2]);
        B.isaret([
          { no: 1, metin: dar ? '' : 'eşit başarım', capa: p3[Math.floor(p3.length * 0.55)] ?? [K.x + 100, K.y + 100], yer: dar ? [0, 0] : [50, -40] },
          { no: 2, metin: dar ? '' : (olcut === 'rho1' ? 'hacim sınırlı aşama' : 'kütle sınırlı: üs 0,3'), capa: [G.X(lh2.rho) + 4, G.Y(lh2.IspVak) + 6], yer: dar ? [10, 34] : [140, 60] },
          { no: 3, metin: dar ? '' : 'en yoğun', capa: [G.X(apcp.rho), G.Y(apcp.IspVak)], yer: dar ? [-6, 56] : [-40, 50] },
        ]);
      },
    };
  },

  /* ═════════════ 3b · Aynı tank, farklı Δv ═════════════ */
  tank(B) {
    const V = 10;                       // m³
    let mKuru = 5000;                   // kg
    const secim = ['LOX_LH2', 'LOX_CH4', 'LOX_RP1', 'NTO_MMH', 'N2O_HTPB', 'APCP'].map(kayit);
    const sonuc = (mk) => secim.map((k) => ({ k, mp: k.rho * V, dv: tankDv(k.rho, k.IspVak, V, mk) }));
    const s0 = sonuc(5000), enIyi = [...s0].sort((a, b) => b.dv - a.dv)[0], h2 = s0.find((s) => s.k.id === 'LOX_LH2');
    return {
      anaFikir: `Aynı 10 m³ tank ve 5 t kuru kütleyle ${enIyi.k.kisa} ${binlik(enIyi.dv)} m/s Δv verir, LOX/LH₂ yalnız ${binlik(h2.dv)} m/s: en yüksek Isp, hacim sınırında kazanmaz.`,
      ozet: 'Altı yakıt aynı tank hacmini doldurur; kuru kütle ortak. Animasyonda tanklar sabit kütle debisiyle boşalır, sağdaki çubuklar Δv(t) = g₀·Isp·ln(m₀/m(t)) ile büyür.',
      buyukAd: 'Lider Δv',
      olculer: [['lider', 'Lider', true], ['lh2', 'LOX/LH₂ Δv'], ['mp', 'Yakıt kütlesi aralığı'], ['kosul', 'Koşul']],
      isaretler: [
        { no: 1, baslik: 'Aynı hacim, farklı kütle', metin: 'Tank hacmi sabit; içine giren yakıt kütlesi m_p = ρ·V. LOX/LH₂ karışımı (O/F 5,55) 10 m³\'e yalnız ≈ 3,6 t sığar.' },
        { no: 2, baslik: 'Logaritma yoğunluğu ödüllendirir', metin: 'Δv = g₀·Isp·ln((m_kuru + m_p)/m_kuru): kütle oranı Isp\'den daha hızlı değişir.' },
        { no: 3, baslik: 'Kuru kütle büyüdükçe', metin: 'Kuru kütle artınca yoğun yakıtın üstünlüğü büyür; çok hafif kuru kütlede (büyük tank, ince yapı) yüksek Isp öne geçer.' },
      ],
      yontem: 'Tsiolkovsky, vakum Isp (atlas kayıtları), kuru kütle tüm yakıtlarda aynı varsayılır (yapı ve tank kütlesinin yoğunlukla değişimi yok sayılır — bu bilerek basit bir karşılaştırmadır; Kibbey Denk. 3 bu etkiyi katar, 3a sahnesi). Animasyonda ṁ sabit, yanma süresi her yakıtta aynı ekran süresine ölçeklenir.',
      kaynak: KAYNAK_GENEL,
      denetim(kap) { dugmeGrubu(kap, 'Kuru kütle', [[2000, '2 t'], [5000, '5 t'], [10000, '10 t']], mKuru, (v) => { mKuru = Number(v); B.yenidenCiz(); }); },
      darBoy: 900,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 24, sol: 16, sag: 16 } : { alt: 30, sol: 24, sag: 24 });
        const [T, Bb] = ikiBlok(K, B, { oran: 0.52, ara: 40, darOran: 0.5, darAra: 30 });
        const S = sonuc(mKuru), dvMax = Math.max(...S.map((s) => s.dv)) * 1.2;      // 1,08 idi: en uzun çubuğun değeri sağdaki Isp etiketine değiyordu
        const n = S.length, kw = T.w / n;
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 1 : clamp(((t % 9) - 0.6) / 6, 0, 1);
        const tankH = dar ? T.h - 170 : K.h * 0.58, ty = T.y + (dar ? 46 : 30);
        S.forEach((s, i) => {
          const cx = T.x + kw * (i + 0.5), tw = Math.min(56, kw * 0.55);
          const doluluk = 1 - u;
          c.strokeStyle = R.cizgi; c.lineWidth = 1.5; c.beginPath(); c.roundRect(cx - tw / 2, ty, tw, tankH, tw / 2.4); c.stroke();
          /* başlangıç dolumu soluk kalır: tank boşaldığında da "aynı hacim, farklı yoğunluk" okunur (durağan son kare dahil) */
          c.save(); c.beginPath(); c.roundRect(cx - tw / 2 + 3, ty + 3, tw - 6, tankH - 6, tw / 2.6); c.clip();
          c.fillStyle = rgb(hexRgb(s.k.renk), 0.14); c.fillRect(cx - tw / 2, ty, tw, tankH);
          c.fillStyle = rgb(hexRgb(s.k.renk), 0.5); const adG = Math.round(4 + s.k.rho / 70); for (let q = 0; q < adG * 6; q++) { const px = cx - tw / 2 + 5 + ((q * 37) % 100) / 100 * (tw - 10), py = ty + 6 + ((q * 61) % 100) / 100 * (tankH - 12); c.fillRect(px, py, 1.5, 1.5); } c.restore();
          /* sıvı: renk = yakıt; yükseklik = kalan yakıt (hacim aynı) */
          const lh = (tankH - 6) * doluluk;
          c.save(); c.beginPath(); c.roundRect(cx - tw / 2 + 3, ty + 3, tw - 6, tankH - 6, tw / 2.6); c.clip();
          c.fillStyle = rgb(hexRgb(s.k.renk), 0.55); c.fillRect(cx - tw / 2, ty + 3 + (tankH - 6 - lh), tw, lh + 3); c.restore();
          /* yoğunluk dokusu: nokta sıklığı ∝ ρ */
          c.save(); c.beginPath(); c.rect(cx - tw / 2 + 3, ty + 3 + (tankH - 6 - lh), tw - 6, lh); c.clip(); c.fillStyle = 'rgba(11,13,17,.35)';
          const ad = Math.round(4 + s.k.rho / 70); for (let q = 0; q < ad * 6; q++) { const px = cx - tw / 2 + 5 + ((q * 37) % 100) / 100 * (tw - 10), py = ty + 6 + ((q * 61) % 100) / 100 * (tankH - 12); c.fillRect(px, py, 1.5, 1.5); } c.restore();
          /* oda + lüle + alev */
          const oy = ty + tankH + 8;
          c.fillStyle = '#2a2f38'; c.fillRect(cx - 7, oy, 14, 14); c.beginPath(); c.moveTo(cx - 6, oy + 14); c.lineTo(cx - 14, oy + 32); c.lineTo(cx + 14, oy + 32); c.lineTo(cx + 6, oy + 14); c.closePath(); c.fill();
          if (u > 0 && u < 1) { const al = 0.7 + 0.3 * Math.sin(t * 40 + i); const g = c.createLinearGradient(0, oy + 32, 0, oy + 70); g.addColorStop(0, rgb(hexRgb(s.k.renk), al)); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.beginPath(); c.moveTo(cx - 13, oy + 32); c.lineTo(cx, oy + 76); c.lineTo(cx + 13, oy + 32); c.fill(); }
          yaz(c, s.k.kisa, cx, ty - 10 - (dar && i % 2 ? 16 : 0), { boy: 13, kalin: 500, hiza: 'center' });   // dar: adlar iki sıraya şaşırtmalı
          yaz(c, `${sayi(s.mp / 1000, 1)} t`, cx, oy + 92, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
        });
        yaz(c, dar ? `her tank ${V} m³ · soluk: ilk dolum` : `her tank ${V} m³ · yakıt kütlesi altında · soluk: ilk dolum`, T.x, T.y + T.h - 2, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* Δv çubukları */
        const bx = Bb.x, bw = Bb.w - (dar ? 124 : 84), bh = Math.min(54, (Bb.h - 60) / n - 16), by0 = Bb.y + 34;
        yaz(c, 'Δv (m/s)', bx, Bb.y + 14, { boy: 12, mono: true, renk: R.soluk, hale: false });
        const sira = [...S].sort((a, b) => b.dv - a.dv);
        sira.forEach((s, i) => {
          const y = by0 + i * (bh + 16);
          const mNow = mKuru + s.mp * (1 - u), dvNow = G0 * s.k.IspVak * Math.log((mKuru + s.mp) / mNow);
          cubuk(c, bx, y, bw, bh, dvNow / dvMax, s.k.renk);
          /* çubuk kısayken ad çubuktan taşar: ad açık renkle yazılır, değer adın sağından başlar (üst üste binmez) */
          const adW = olc(c, s.k.kisa, { boy: 13, kalin: 600 }), sigar = bw * dvNow / dvMax > adW + 16;
          yaz(c, s.k.kisa, bx + 8, y + bh / 2 + 4, { boy: 13, kalin: 600, renk: sigar ? '#0B0D11' : R.murekkep, hale: false });
          yaz(c, binlik(dvNow), Math.max(bx + bw * dvNow / dvMax + 8, bx + adW + 20), y + bh / 2 + 4, { boy: 13, mono: true });
          yaz(c, `Isp ${sayi(s.k.IspVak, 0)} s`, dar ? Bb.x + Bb.w : bx + bw + 72, y + bh / 2 + 4, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
        });
        const lider = sira[0], h = S.find((s) => s.k.id === 'LOX_LH2');
        B.buyuk(`${binlik(lider.dv)} m/s`);
        B.olc('lider', lider.k.kisa); B.olc('lh2', `${binlik(h.dv)} m/s`); B.olc('mp', `${sayi(Math.min(...S.map((s) => s.mp)) / 1000, 1)}–${sayi(Math.max(...S.map((s) => s.mp)) / 1000, 1)} t`);
        B.olc('kosul', `V ${V} m³ · kuru ${binlik(mKuru)} kg · vakum`);
        const iH = S.findIndex((s) => s.k.id === 'LOX_LH2'), yH = by0 + sira.findIndex((s) => s.k.id === 'LOX_LH2') * (bh + 16);
        B.isaret(dar ? [
          { no: 1, metin: '', capa: [T.x + kw * (iH + 0.5), ty + tankH * 0.35], yer: [0, 0] },
          { no: 2, metin: '', capa: [bx + bw - 20, Bb.y + 10], yer: [0, 0] },
          { no: 3, metin: '', capa: [bx + bw * h.dv / dvMax + 76, yH + bh / 2], yer: [0, 0] },
        ] : [
          { no: 1, metin: 'aynı hacim, az kütle', capa: [T.x + kw * (iH + 0.5), ty + tankH + 108], yer: [70, 34] },
          /* ② başlık satırının sağ ucunda (eksen başlığı solda kısa): başlığın üstüne binmez */
          { no: 2, metin: 'yoğun yakıt öne geçer', capa: [bx + bw - 6, by0 - 4], yer: [-96, -18] },
          { no: 3, metin: 'en yüksek Isp, düşük Δv', capa: [bx + bw * h.dv / dvMax - 12, yH + bh + 2], yer: [50, 26] },
        ]);
      },
    };
  },

  /* ═════════════ 3c · Aynı tank: yeşil tek yakıtlılar ═════════════ */
  yesil(B) {
    /* Cardiff 2014 Tablo 1 GPM: kuru 3 305 kg, hidrazin yükü 545 kg; "aynı hacim" senaryosu: yeşil yakıt kütlesi = yük × yoğunluk oranı */
    const mKuru = 3305, mN2H4 = 545;
    const sistem = [
      { k: kayit('N2H4'), oran: 1.0 }, { k: kayit('AFM315E'), oran: 1.5 }, { k: kayit('LMP103S'), oran: 1.3 },
    ].map((s) => ({ ...s, mp: mN2H4 * s.oran, dv: G0 * s.k.IspVak * Math.log((mKuru + mN2H4 * s.oran) / mKuru) }));
    const [hz, af, lm] = sistem;
    return {
      anaFikir: `Aynı tanka hidrazin yerine AF-M315E konunca (%50 yoğun, Isp 250 s) GPM uydusunun Δv'si ${binlik(hz.dv)} m/s'den ${binlik(af.dv)} m/s'ye çıkar: +%${sayi((af.dv / hz.dv - 1) * 100, 0)}.`,
      ozet: 'NASA GSFC\'nin GPM görev verisiyle (kuru 3 305 kg, 545 kg hidrazin) aynı tank hacmine yeşil yakıt konursa: yakıt kütlesi yoğunluk oranıyla artar, Isp de yükselir. Tanklar boşalırken Δv çubukları büyür.',
      buyukAd: 'AF-M315E Δv kazancı',
      olculer: [['hz', 'Hidrazin Δv', false], ['af', 'AF-M315E Δv', true], ['lm', 'LMP-103S Δv'], ['kosul', 'Koşul']],
      isaretler: [
        { no: 1, baslik: 'Daha yoğun = aynı tankta daha çok yakıt', metin: 'AF-M315E hidrazinden %50, LMP-103S %30 yoğun (Cardiff 2014, s. 2). Aynı hacimde 818 ve 709 kg.' },
        { no: 2, baslik: 'Daha yüksek Isp', metin: 'Analizde kullanılan Isp: hidrazin 220 s (sistem), AF-M315E 250 s, LMP-103S 246 s.' },
        { no: 3, baslik: 'Zehirlilik', metin: 'Yeşil yakıtlar SCAPE gerektirmez; dolum ve fırlatma alanı işlemleri sadeleşir. Bedel: ısıtılmış katalizör yatağı ve daha yüksek yanma sıcaklığı.' },
      ],
      yontem: 'Δv = g₀·Isp·ln((m_kuru + m_p)/m_kuru); m_kuru = 3 305 kg, m_p = 545 kg × yoğunluk oranı (Cardiff 2014 Tablo 1, GPM satırı; "aynı yakıt hacmi" senaryosu, tank kütlesi değişimi yok sayılır — makaledeki varsayımla aynı). Isp\'ler makaledeki analiz değerleri.',
      kaynak: `Cardiff, Mulkey & Bacha, "An Analysis of Green Propulsion Applied to NASA Missions", Space Propulsion 2014, Köln (${link('https://ntrs.nasa.gov/citations/20140008870', 'NTRS 20140008870')}) — Tablo 1 ve s. 2. Hidrazinin katalizör yatağı ve amonyak ayrışması: bu sayfanın Tek yakıtlı bölümü, ${link('?sahne=tek-ayrisma', 'Ayrışma kesri x')}.`,
      darBoy: 900,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 30, sol: 16, sag: 16 } : { alt: 40, sol: 24, sag: 24 });
        const [L, Rr] = ikiBlok(K, B, { oran: 0.45, ara: 40, darOran: 0.44, darAra: 30 });
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 1 : clamp(((t % 8) - 0.6) / 5, 0, 1);
        const tw = Math.min(110, L.w * 0.25), solW = L.w, tankH = dar ? L.h - 120 : K.h * 0.6, ty = L.y + 50;
        sistem.forEach((s, i) => {
          const cx = L.x + solW * (i + 0.5) / 3;
          c.strokeStyle = R.cizgi; c.lineWidth = 1.5; c.beginPath(); c.arc(cx, ty + tw / 2, tw / 2, Math.PI, 0); c.lineTo(cx + tw / 2, ty + tankH - tw / 2); c.arc(cx, ty + tankH - tw / 2, tw / 2, 0, Math.PI); c.closePath(); c.stroke();
          const lh = (tankH - 8) * (1 - u);
          c.save(); c.beginPath(); c.arc(cx, ty + tw / 2, tw / 2 - 3, Math.PI, 0); c.lineTo(cx + tw / 2 - 3, ty + tankH - tw / 2); c.arc(cx, ty + tankH - tw / 2, tw / 2 - 3, 0, Math.PI); c.closePath(); c.clip();
          /* ilk dolum soluk kalır (nokta sıklığı ∝ yoğunluk): boşalmış son karede de karşılaştırma okunur */
          c.fillStyle = i === 0 ? 'rgba(140,145,155,.13)' : 'rgba(85,220,254,.11)'; c.fillRect(cx - tw, ty, tw * 2, tankH);
          c.fillStyle = i === 0 ? 'rgba(170,175,185,.6)' : 'rgba(85,220,254,.6)'; const dens = Math.round(30 * s.oran); for (let q = 0; q < dens * 4; q++) { const px = cx - tw / 2 + 6 + ((q * 37) % 100) / 100 * (tw - 12), py = ty + 6 + ((q * 61) % 100) / 100 * (tankH - 12); c.fillRect(px, py, 1.6, 1.6); }
          c.fillStyle = i === 0 ? 'rgba(140,145,155,.5)' : 'rgba(85,220,254,.4)'; c.fillRect(cx - tw, ty + 4 + tankH - 8 - lh, tw * 2, lh + 4);
          c.restore();
          yaz(c, s.k.kisa, cx, ty - 14, { boy: 13, kalin: 500, hiza: 'center' });
          yaz(c, `${binlik(s.mp)} kg · ${s.k.IspVak} s`, cx, ty + tankH + 20, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
          yaz(c, `${dar ? 'zehir' : 'zehirlilik'}: ${s.k.zehir.split('—')[0].split(',')[0].trim()}`, cx, ty + tankH + 38, { boy: 12, renk: i === 0 ? R.murekkep : R.soluk, kalin: i === 0 ? 600 : 400, hiza: 'center' });
        });
        yaz(c, 'aynı tank hacmi · nokta sıklığı ∝ yoğunluk', L.x, L.y + L.h - 4, { boy: 12, mono: true, renk: R.soluk, hale: false });
        /* üç küçük çubuk grubu: yoğunluk oranı ve Isp çarpanları → Δv (ikisi birden büyür) */
        const bx = Rr.x, bw = Rr.w - (dar ? 60 : 100), bh = dar ? 22 : clamp((Rr.h - 3 * 52 - 20) / 9 - 10, 24, 38), gH = 3 * (bh + 10) + 34;
        const gruplar = [
          ['Yoğunluk (hidrazin = 1)', (s) => s.oran, 1.7, (v) => sayi(v, 1)],
          ['Isp (s)', (s) => s.k.IspVak, 280, (v) => sayi(v, 0)],
          ['GPM uydusu Δv kapasitesi (m/s)', (s) => G0 * s.k.IspVak * Math.log((mKuru + s.mp) / (mKuru + s.mp * (1 - u))), af.dv * 1.1, (v) => binlik(v)],
        ];
        gruplar.forEach(([ad, f, mx, bic], gi) => {
          const gy = Rr.y + 10 + gi * (gH + 18);
          yaz(c, ad, bx, gy + 12, { boy: 12, mono: true, renk: R.soluk, hale: false });
          sistem.forEach((s, i) => {
            const y = gy + 26 + i * (bh + 10), v = f(s), p = gi === 2 ? v / mx : smooth(u * 3) * v / mx;
            cubuk(c, bx, y, bw, bh, p, i === 0 ? R.baglam : R.k6);
            const adW = olc(c, s.k.kisa, { boy: 13, kalin: 600 }), sigar = bw * p > adW + 18;
            yaz(c, s.k.kisa, bx + 10, y + bh / 2 + 5, { boy: 13, kalin: 600, renk: sigar ? '#0B0D11' : R.murekkep, hale: false });
            yaz(c, bic(v), Math.max(bx + bw * p + 8, bx + adW + 22), y + bh / 2 + 5, { boy: 13, mono: true });
          });
        });
        const dvY = Rr.y + 10 + 2 * (gH + 18) + 26 + (bh + 10) + bh / 2;
        B.buyuk(`+%${sayi((af.dv / hz.dv - 1) * 100, 0)}`);
        B.olc('hz', `${binlik(hz.dv)} m/s`); B.olc('af', `${binlik(af.dv)} m/s`); B.olc('lm', `${binlik(lm.dv)} m/s`); B.olc('kosul', 'kuru 3 305 kg · aynı hacim');
        const cx2 = L.x + solW * 1.5 / 3;
        B.isaret(dar ? [
          { no: 1, metin: '', capa: [cx2, ty + tankH * 0.5], yer: [0, 0] },
          { no: 2, metin: '', capa: [bx + bw + 34, dvY], yer: [0, 0] },
          { no: 3, metin: '', capa: [L.x + solW * 0.5 / 3, ty - 36], yer: [0, 0] },
        ] : [
          { no: 1, metin: '%50 daha yoğun', capa: [cx2, ty - 30], yer: [0, -22] },   // tank adının üstünde: komşu tankı örtmez
          { no: 2, metin: 'iki çarpan birden', capa: [bx + bw / 1.1 + 50, dvY], yer: [40, 46] },
          { no: 3, metin: 'SCAPE gerekmez', capa: [cx2, ty + tankH + 44], yer: [80, 36] },
        ]);
      },
    };
  },
};
