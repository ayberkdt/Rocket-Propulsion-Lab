/* he-sahneler.mjs — Hibrit ve elektrikli itki sayfasının 2B tuval sahneleri. Hesap he-model.mjs (saf; validate-roket-yakit
   sınar). İtici verisi low_thrust_transfer/low-thrust-model.mjs THRUSTERS (kaynakları o sayfanın README'sinde). */

import { HIBRIT, hibritR, hibritRdot, hibritOF, hibritMf, hibritSure, childLangmuir, iyonHiz, itkiYogunlugu, exbHiz, larmor, HALL, M_XE, ME, QE, G0, guc, verim, itkiGucten } from './he-model.mjs';
import { THRUSTERS } from '../low_thrust_transfer/low-thrust-model.mjs';
import { araDeger } from '../roket_yakit_atlas/atlas-veri.mjs';
import { mulberry32 } from '../core/lab-three.mjs';
import { R, clamp, lerp, smooth, sayi, binlik, link, tuval, alan, faz, yaz, kutu, grafik, guzelTikler, egri, nokta, imlec, dugmeGrubu, secimKutusu, rgb, hexRgb, darMi, sahneBoy, ikiBlok, etiket, olc } from '../roket_yakit_atlas/ry-cizim.mjs';

let VERI = null;
async function veri() {
  if (VERI) return VERI;
  const r = await fetch(new URL('../roket_yakit_atlas/veri/yakit-verisi.json', import.meta.url));
  if (!r.ok) throw new Error(`yakit-verisi.json okunamadı (${r.status})`);
  return (VERI = await r.json());
}
const KAYNAK_E = `Child–Langmuir ve Hall itici ilkeleri: Goebel & Katz, Fundamentals of Electric Propulsion: Ion and Hall Thrusters, JPL/Wiley 2008 (kaynak okunmadı — bağıntılar standart, scripts/validate-roket-yakit.mjs bağımsız yeniden hesaplar). İtici sayıları: presets/low_thrust_transfer/low-thrust-model.mjs THRUSTERS (kaynakları o sayfanın README'sinde, ör. ${link('https://en.wikipedia.org/wiki/XIPS-25', 'XIPS-25')}). Güç dengesi P = T·g₀·Isp/(2η).`;
const KAYNAK_H = `Hibrit gerileme yasası ṙ = a·G_oxⁿ: Sutton & Biblarz, Rocket Propulsion Elements, hibrit bölümü (kaynak okunmadı). a, n, ρ_f ve boyutlar örnek değerdir (doğrulanmadı). N₂O/HTPB Isp(O/F): Rocket Propulsion Lab denge çözücüsü (roket_yakit_atlas/veri/yakit-verisi.json, pc 3 MPa, ε 40).`;
const rnd = mulberry32(7);
const PARC = Array.from({ length: 220 }, () => [rnd(), rnd(), rnd()]);

export async function sahneYap(id, B) {
  await veri();
  const s = SAHNELER[id](B);
  s.boyut ??= () => sahneBoy(B, s.darBoy ?? 780);      // telefon: bloklar alt alta, sahne satırı sabit yükseklik
  return s;
}

/** Hibrit motorun boyuna kesiti: enjektör → ön oda → kanal (HTPB duvarları, r kadar açılmış) → art oda → lüle.
    Eksenel oran gerçek (L), radyal ×2 büyütülmüş (ilan edilir). Model 0-B olduğundan kanal boyunca r tekdüzedir. */
function boyunaKesit(c, X0, ya, W, pp, r, tt, G, dar) {
  const on = 0.10, art = 0.12, lule = 0.09, sx = W / (pp.L + on + art + lule), sr = 2 * sx;
  const xa = X0 + on * sx, xb = xa + pp.L * sx, xc = xb + art * sx, xd = X0 + W;
  const Rp = pp.R * sr, rp = Math.min(r, pp.R) * sr, r0p = pp.r0 * sr;
  /* gövde */
  c.save();
  c.fillStyle = '#121418'; c.fillRect(X0, ya - Rp, xc - X0, 2 * Rp);
  /* yakıt: üst ve alt duvar (kalan web) */
  c.fillStyle = 'rgba(254,200,41,.35)'; c.fillRect(xa, ya - Rp, xb - xa, Rp - rp); c.fillRect(xa, ya + rp, xb - xa, Rp - rp);
  /* ilk kanal izi */
  c.strokeStyle = 'rgba(255,255,255,.18)'; c.setLineDash([3, 4]); c.lineWidth = 1;
  for (const s of [-1, 1]) { c.beginPath(); c.moveTo(xa, ya + s * r0p); c.lineTo(xb, ya + s * r0p); c.stroke(); }
  c.setLineDash([]);
  /* gerileyen yüzey ve sınır tabakası alevi (şematik: yüzeyden kanalın %22'si içeride, akış yönünde kalınlaşır) */
  for (const s of [-1, 1]) {
    c.strokeStyle = 'rgba(255,170,90,.95)'; c.lineWidth = 2.5; c.beginPath(); c.moveTo(xa, ya + s * rp); c.lineTo(xb, ya + s * rp); c.stroke();
    const g = c.createLinearGradient(0, ya + s * rp, 0, ya + s * rp * 0.55); g.addColorStop(0, 'rgba(255,150,70,.0)'); g.addColorStop(0.45, 'rgba(255,150,70,.42)'); g.addColorStop(1, 'rgba(255,150,70,0)');
    c.fillStyle = g; c.beginPath(); c.moveTo(xa, ya + s * rp); c.lineTo(xb, ya + s * rp); c.lineTo(xb, ya + s * rp * 0.5); c.lineTo(xa, ya + s * rp * 0.86); c.closePath(); c.fill();
  }
  /* N₂O akışı: noktalar sağa akar, sıklık ∝ G_ox */
  const dens = Math.round(clamp(G / 600, 0.1, 1) * 70);
  for (let i = 0; i < dens; i++) { const [a, b, cc] = PARC[i]; const u = (a + tt * (0.25 + 0.15 * cc)) % 1; c.fillStyle = 'rgba(155,211,255,.75)'; c.fillRect(X0 + 6 + u * (xc - X0 - 10), ya + (b - 0.5) * 2 * rp * (u * (xc - X0) < on * sx ? 0.5 : 0.82) - 1, 2, 2); }
  /* enjektör plakası */
  c.fillStyle = '#5d6472'; c.fillRect(X0, ya - Rp, 5, 2 * Rp);
  c.fillStyle = '#121418'; for (let k = -2; k <= 2; k++) c.fillRect(X0, ya + k * Rp * 0.3 - 1.5, 5, 3);
  /* gövde çizgisi + lüle (yakınsak–ıraksak, şematik) */
  const rt = Rp * 0.3, xt = xc + (xd - xc) * 0.4;
  c.strokeStyle = '#5d6472'; c.lineWidth = 2.5; c.lineJoin = 'round';
  for (const s of [-1, 1]) { c.beginPath(); c.moveTo(X0, ya + s * (Rp + 1)); c.lineTo(xc, ya + s * (Rp + 1)); c.lineTo(xt, ya + s * rt); c.lineTo(xd, ya + s * Rp * 0.8); c.stroke(); }
  /* egzoz */
  const ge = c.createLinearGradient(xt, 0, xd + 26, 0); ge.addColorStop(0, 'rgba(255,190,110,.5)'); ge.addColorStop(1, 'rgba(255,190,110,0)');
  c.fillStyle = ge; c.beginPath(); c.moveTo(xt, ya - rt); c.lineTo(xd + 26, ya - Rp * 0.95); c.lineTo(xd + 26, ya + Rp * 0.95); c.lineTo(xt, ya + rt); c.closePath(); c.fill();
  c.restore();
  /* adlar: alt satırda üç etiket (sol · orta · sağ), üstte yakıt */
  const yl = ya + Rp + 20;
  yaz(c, 'enjektör', X0, yl, { boy: 12, mono: true, renk: R.soluk, hale: false });
  yaz(c, W < 560 ? 'N₂O akısı → · alev tabakası' : 'kanal: N₂O akısı → · sınır tabakası alevi', (xa + xb) / 2, yl, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false });
  yaz(c, 'lüle', xd, yl, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
  yaz(c, `boyuna kesit · L = ${sayi(pp.L, 1)} m · radyal ×2 büyütülmüş`, X0 + W / 2, yl + 20, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false });
  return { xa, xb, Rp, rp };
}

const SAHNELER = {
  /* ═════════════ 1 · Hibrit gerileme ve O/F kayması ═════════════ */
  hibrit(B) {
    let n = HIBRIT.n;
    const p = () => ({ ...HIBRIT, n });
    const tab = VERI.taramalar.N2O_HTPB.noktalar;
    const of0 = hibritOF(HIBRIT.r0, HIBRIT), of1 = hibritOF(HIBRIT.R, HIBRIT);
    return {
      anaFikir: `Hibritte yakıt, kanaldan geçen oksitleyici akısıyla geriler (ṙ = a·G_oxⁿ); kanal açıldıkça G_ox düşer ve n = ${sayi(HIBRIT.n, 2)} iken O/F ${sayi(of0, 1)}'den ${sayi(of1, 1)}'e kayar — Isp tepe noktasından uzaklaşır.`,
      ozet: 'Solda yakıt tanesinin kesiti: N₂O kanaldan akar, HTPB yüzeyi geriler (yarıçap gerçek ölçekte). Sağda O/F(t) ve bu O/F\'lerin N₂O/HTPB vakum Isp eğrisindeki yeri. Kayma yönü n ile ½\'nin karşılaştırmasına bağlıdır.',
      buyukAd: 'Anlık O/F',
      olculer: [['t', 'Zaman / yanma süresi', true], ['r', 'Kanal yarıçapı'], ['g', 'G_ox'], ['rd', 'Gerileme hızı ṙ'], ['isp', 'Vakum Isp (O/F\'te)']],
      isaretler: [
        { no: 1, baslik: 'Akı yoğunluğu düşer', metin: 'Sabit ṁ_ox\'ta G_ox = ṁ_ox/(πr²): kanal genişledikçe akı ve dolayısıyla gerileme hızı azalır.' },
        { no: 2, baslik: 'O/F kayması', metin: 'ṁ_f = ρ·2πrL·ṙ ∝ r^(1−2n). n > ½ ise yakıt debisi azalır, O/F artar; n < ½ ise tersi. n = ½ tek sabit O/F durumudur.' },
        { no: 3, baslik: 'Isp bedeli', metin: 'Tasarım O/F\'i yanmanın başında ya da ortasında Isp tepesine konsa da kayma yüzünden ortalama Isp tepe değerinin altında kalır.' },
      ],
      yontem: `r(t) = [r₀^(2n+1) + (2n+1)·a·(ṁ_ox/π)ⁿ·t]^(1/(2n+1)) (sabit ṁ_ox, kapalı biçim; validator RK4 ile karşılaştırır). ṁ_ox = ${HIBRIT.mox} kg/s, r₀ = ${HIBRIT.r0 * 1000} mm, R = ${HIBRIT.R * 1000} mm, L = ${HIBRIT.L} m, a = ${HIBRIT.a}, ρ_f = ${HIBRIT.rho} kg/m³ (örnek).`,
      kaynak: KAYNAK_H,
      denetim(kap) { secimKutusu(kap, 'Gerileme üssü n', [[0.4, 'n = 0,40'], [0.5, 'n = 0,50 (O/F sabit)'], [0.62, 'n = 0,62 (varsayılan)'], [0.8, 'n = 0,80']], n, (v) => { n = Number(v); B.yenidenCiz(); }); },
      darBoy: 1060,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 16, sag: 16 } : { alt: 46, sol: 24, sag: 30 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.4, ara: 60, darOran: 0.5, darAra: 30 });
        const pp = p(), tb = hibritSure(pp);
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 0.55 : clamp(((t % 11) - 0.5) / 9.5, 0, 1);
        const tt = u * tb, r = hibritR(tt, pp), of = hibritOF(r, pp);
        /* kesit */
        const Wb = Math.min(Lb.w - 20, 460), RpB = pp.R * 2 * Wb / (pp.L + 0.31);          // boyuna kesitin yarı yüksekliği
        const Rpx = Math.max(50, Math.min(Lb.w * 0.36, (Lb.h - 2 * RpB - 150) / 2)), sc = Rpx / pp.R, cx = Lb.x + Lb.w * 0.5, cy = Lb.y + 44 + Rpx;
        c.fillStyle = 'rgba(254,200,41,.35)'; c.beginPath(); c.arc(cx, cy, pp.R * sc, 0, 2 * Math.PI); c.fill();
        c.fillStyle = '#121418'; c.beginPath(); c.arc(cx, cy, r * sc, 0, 2 * Math.PI); c.fill();
        c.strokeStyle = 'rgba(255,170,90,.95)'; c.lineWidth = 3; c.beginPath(); c.arc(cx, cy, r * sc, 0, 2 * Math.PI); c.stroke();
        c.strokeStyle = '#5d6472'; c.lineWidth = 3; c.beginPath(); c.arc(cx, cy, pp.R * sc + 2, 0, 2 * Math.PI); c.stroke();
        c.strokeStyle = 'rgba(255,255,255,.18)'; c.setLineDash([3, 4]); c.lineWidth = 1; c.beginPath(); c.arc(cx, cy, pp.r0 * sc, 0, 2 * Math.PI); c.stroke(); c.setLineDash([]);
        /* N2O akısı: noktalar, yoğunluk ∝ G_ox */
        const G = pp.mox / (Math.PI * r * r), dens = Math.round(clamp(G / 600, 0.1, 1) * 120);
        for (let i = 0; i < dens; i++) { const [a, b] = PARC[i]; const rr = Math.sqrt(a) * r * sc * 0.92, th = b * 2 * Math.PI + t * 0.6; c.fillStyle = 'rgba(155,211,255,.7)'; c.fillRect(cx + rr * Math.cos(th) - 1, cy + rr * Math.sin(th) - 1, 2, 2); }
        yaz(c, 'HTPB', cx + pp.R * sc * 0.72, cy - pp.R * sc * 0.72, { boy: 13, kalin: 600, renk: R.k5 });
        yaz(c, 'N₂O akısı', cx, cy + 4, { boy: 13, kalin: 600, hiza: 'center' });
        yaz(c, `enine kesit · gerçek oran, R = ${pp.R * 1000} mm`, cx, cy + pp.R * sc + 24, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
        boyunaKesit(c, Lb.x + (Lb.w - Wb) / 2, cy + Rpx + 56 + RpB, Wb, pp, r, (B.azalt || B.disa) && !B.q.has('t') ? 0.3 : t, pp.mox / (Math.PI * r * r), dar);
        /* sağ üst: O/F(t) */
        const gx = Rb.x + (dar ? 46 : 0), gw = Rb.w - (dar ? 52 : 10), gh = (Rb.h - 60) / 2;
        const ofs = []; for (let i = 0; i <= 100; i++) { const ti = tb * i / 100; ofs.push([ti, hibritOF(hibritR(ti, pp), pp)]); }
        const omin = Math.min(...ofs.map((q) => q[1])), omax = Math.max(...ofs.map((q) => q[1]));
        const gt = guzelTikler(Math.min(3, omin), Math.max(11, omax), 4);
        const P1 = { x: gx, y: Rb.y + 14, w: gw, h: gh - 24 };
        const G1 = grafik(c, P1, { x0: 0, x1: tb, y0: gt.lo, y1: gt.hi, xTik: guzelTikler(0, tb, 5).tik.filter(([v]) => v <= tb), yTik: gt.tik, xAd: 'zaman (s)', yAd: 'O/F (N₂O / HTPB)' });
        egri(c, ofs.map(([a, b]) => [G1.X(a), G1.Y(b)]), { renk: R.k5, kalin: 2.4 });
        imlec(c, G1.X(tt), P1.y, P1.y + P1.h); nokta(c, G1.X(tt), G1.Y(of), 5, R.vurgu);
        /* sağ alt: Isp(O/F) */
        const P2 = { x: gx, y: Rb.y + gh + 40, w: gw, h: gh - 30 };
        /* tikler eksen aralığına süzülür: guzelTikler(3, 11) 2'den başlıyordu, "2" çizim alanının solunda boşlukta duruyordu */
        const G2 = grafik(c, P2, { x0: 3, x1: 11, y0: 260, y1: 320, xTik: guzelTikler(3, 11, 4).tik.filter(([v]) => v >= 3 && v <= 11), yTik: guzelTikler(260, 320, 3).tik, xAd: 'O/F', yAd: 'Vakum Isp (s), ε 40' });
        egri(c, tab.map((q) => [G2.X(q.OF), G2.Y(q.Isp_vak_s)]), { renk: R.k5, kalin: 2, alfa: 0.8 });
        /* bu yanmanın taradığı aralık */
        const a0 = Math.max(3, Math.min(of0Of(pp), of1Of(pp))), a1 = Math.min(11, Math.max(of0Of(pp), of1Of(pp)));
        c.fillStyle = 'rgba(216,179,106,.12)'; c.fillRect(G2.X(a0), P2.y, Math.max(2, G2.X(a1) - G2.X(a0)), P2.h);
        const ofc = clamp(of, 3, 11), isp = araDeger(tab, ofc, 'Isp_vak_s');
        nokta(c, G2.X(ofc), G2.Y(isp), 6, R.vurgu);
        B.buyuk(sayi(of, 2));
        B.olc('t', `${sayi(tt, 1)} / ${sayi(tb, 1)} s`); B.olc('r', `${sayi(r * 1000, 1)} mm`); B.olc('g', `${binlik(G)} kg/m²s`); B.olc('rd', `${sayi(hibritRdot(r, pp) * 1000, 2)} mm/s`); B.olc('isp', `${sayi(isp, 1)} s`);
        B.isaret([
          { no: 1, metin: 'G_ox = ṁ/(πr²)', capa: [cx + r * sc * 0.4, cy - r * sc * 0.4], yer: [-40, -(cy - r * sc * 0.4 - Lb.y - 14)] },
          { no: 2, metin: n > 0.5 ? 'O/F artar' : n < 0.5 ? 'O/F azalır' : 'O/F sabit', capa: [G1.X(tb * 0.7), G1.Y(ofs[70][1])], yer: [-30, -40] },
          { no: 3, metin: dar ? '' : 'taranan O/F aralığı', capa: [G2.X((a0 + a1) / 2), P2.y + P2.h - 14], yer: dar ? [0, 0] : [110, -6] },
        ]);
        void hibritMf;
      },
    };
  },

  /* ═════════════ 2 · Izgaralı iyon itici ═════════════ */
  iyon(B) {
    let V = 1100;
    const d = 0.6e-3;
    return {
      anaFikir: `İyon iticide akım uzay yüküyle sınırlanır (Child–Langmuir): itki yoğunluğu T/A = (8/9)·ε₀·(V/d)² iyon kütlesinden bağımsızdır; ${V} V ve ${sayi(d * 1000, 1)} mm aralıkta ${sayi(itkiYogunlugu(V, d), 1)} N/m².`,
      ozet: 'Ekran ve hızlandırıcı ızgara arasında Xe⁺ iyonları hızlanır (parçacıklar), potansiyel çizgisi aralıkta V^(4/3) biçiminde düşer (uzay yükü). Panel: akım yoğunluğu, iyon hızı, ideal Isp ve itki yoğunluğu.',
      buyukAd: 'İdeal Isp (√(2qV/M)/g₀)',
      olculer: [['j', 'Akım yoğunluğu J', true], ['v', 'İyon çıkış hızı'], ['ta', 'İtki yoğunluğu T/A'], ['d', 'Izgara aralığı d']],
      isaretler: [
        { no: 1, baslik: 'Uzay yükü sınırı', metin: 'Aralıktaki iyonların kendi yükü alanı zayıflatır; çıkarılabilecek en büyük akım J = (4ε₀/9)·√(2q/M)·V^(3/2)/d².' },
        { no: 2, baslik: 'Kütleden bağımsız itki', metin: 'J·(M/q)·v çarpımında M sadeleşir: T/A = (8/9)·ε₀·E². İtki yoğunluğunu yalnız alan şiddeti belirler — bu yüzden iyon iticileri düşük itkilidir.' },
        { no: 3, baslik: 'Gerçek Isp daha düşük', metin: 'İdeal değer tam iyonlaşma ve tek yüklü iyon varsayar; NSTAR gibi iticiler yakıt kullanım verimi ve ızgara kayıplarıyla ≈ 3 100 s verir (low_thrust_transfer THRUSTERS).' },
      ],
      yontem: 'Bir boyutlu düzlemsel diyot, iyonlar sıfır hızla ekran ızgarasından çıkar; potansiyel φ(x) = V·(1 − (x/d)^(4/3)) (Child–Langmuir çözümü). Parçacıklar bu alanda x(t)\'yi izler (temsilî hız ölçeği). d = 0,6 mm sunum değeri.',
      kaynak: KAYNAK_E,
      denetim(kap) { dugmeGrubu(kap, 'Hızlandırma gerilimi', [[500, '500 V'], [1100, '1 100 V'], [2000, '2 000 V']], V, (v) => { V = Number(v); B.yenidenCiz(); }); },
      darBoy: 1040,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 16, sag: 16 } : { alt: 46, sol: 40, sag: 40 });
        const gx0 = K.x + K.w * (dar ? 0.26 : 0.18), gx1 = K.x + K.w * (dar ? 0.62 : 0.42), yy0 = K.y + 30, yy1 = K.y + K.h * (dar ? 0.3 : 0.56);
        /* ızgaralar */
        for (const [x, ad] of [[gx0, dar ? `ekran +${binlik(V)} V` : `ekran ızgarası (+${binlik(V)} V)`], [gx1, dar ? 'hızlandırıcı 0 V' : 'hızlandırıcı (0 V)']]) {
          for (let y = yy0; y < yy1; y += 26) { c.fillStyle = '#5d6472'; c.fillRect(x - 3, y, 6, 16); }
          yaz(c, ad, x, yy1 + 22, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
        }
        /* plazma ve iyonlar */
        c.fillStyle = 'rgba(180,154,230,.10)'; c.fillRect(K.x, yy0, gx0 - K.x - 4, yy1 - yy0);
        yaz(c, dar ? 'plazma (Xe⁺ + e⁻)' : 'boşalma plazması (Xe⁺ + e⁻)', K.x + 6, yy0 - 8, { boy: 12, mono: true, renk: R.soluk });
        const vEx = iyonHiz(V), vis = (B.azalt || B.disa) && !B.q.has('t') ? 0.4 : t;
        const xs = (s) => { /* x/d — sabit ivme yerine CL potansiyelinde: v ∝ √(1 − φ/V) = (x/d)^(2/3); temsilî */ return Math.min(1, s ** 1.5); };
        for (let i = 0; i < 160; i++) {
          const [a, b, cc] = PARC[i]; const ph = (vis * (0.35 + 0.15 * cc) + a) % 1;
          const yk = yy0 + 10 + b * (yy1 - yy0 - 20);
          let x;
          if (ph < 0.3) x = K.x + (gx0 - K.x) * (ph / 0.3) * 0.95;
          else if (ph < 0.6) x = gx0 + (gx1 - gx0) * xs((ph - 0.3) / 0.3);
          else x = gx1 + (K.x + K.w - gx1) * (ph - 0.6) / 0.4;
          const hiz = ph < 0.3 ? 0.2 : ph < 0.6 ? 0.3 + 0.7 * xs((ph - 0.3) / 0.3) : 1;
          c.fillStyle = rgb(hexRgb(R.k4), 0.35 + 0.6 * hiz); c.beginPath(); c.arc(x, yk, 2.2, 0, 2 * Math.PI); c.fill();
          if (ph > 0.6) { c.strokeStyle = rgb(hexRgb(R.k4), 0.25); c.beginPath(); c.moveTo(x, yk); c.lineTo(x - 14, yk); c.stroke(); }
        }
        /* potansiyel grafiği */
        const alt = K.y + K.h - yy1;                                   // ızgaraların altındaki alan
        const P = dar ? { x: K.x + 34, y: yy1 + 62, w: K.w - 44, h: alt * 0.26 } : { x: K.x + 44, y: yy1 + 62, w: K.w * 0.36, h: alt - 104 };
        const Gp = grafik(c, P, { x0: 0, x1: 1, y0: 0, y1: 1, xTik: [[0, '0'], [0.5, '0,5'], [1, '1']], yTik: [[0, '0'], [0.5, '0,5'], [1, '1']], xAd: 'x / d', yAd: 'φ / V' });
        const pts = []; for (let x = 0; x <= 1.0001; x += 0.02) pts.push([Gp.X(x), Gp.Y(1 - x ** (4 / 3))]);
        egri(c, pts, { renk: R.k4, kalin: 2.4 });
        egri(c, [[Gp.X(0), Gp.Y(1)], [Gp.X(1), Gp.Y(0)]], { renk: R.silik, kalin: 1, kesik: [4, 4] });
        etiket(c, 'kesik: uzay yükü yok (doğrusal)', Gp.X(0.04), Gp.Y(0.16), { mono: true, renk: R.soluk });   // iki eğrinin de altındaki boş köşe
        /* orta: itki yoğunluğu T/A(V) = (8/9)·ε₀·(V/d)² — gerilimin karesi; seçili V işaretli */
        const J = childLangmuir(V, d), TA = itkiYogunlugu(V, d);
        const P2 = dar ? { x: K.x + 34, y: P.y + P.h + 76, w: K.w - 44, h: alt * 0.26 } : { x: P.x + P.w + 90, y: P.y, w: K.w * 0.26, h: P.h };
        const gt2 = guzelTikler(0, itkiYogunlugu(2200, d), 4);
        const Gt = grafik(c, P2, { x0: 0, x1: 2200, y0: 0, y1: gt2.hi, xTik: [[0, '0'], [1000, binlik(1000)], [2000, binlik(2000)]], yTik: gt2.tik, xAd: 'hızlandırma gerilimi V (V)', yAd: 'T/A (N/m²)' });
        const tp = []; for (let v = 0; v <= 2200; v += 40) tp.push([Gt.X(v), Gt.Y(itkiYogunlugu(v, d))]);
        egri(c, tp, { renk: R.k4, kalin: 2.4 });
        etiket(c, 'T/A ∝ V² (kütle yok)', Gt.X(120), Gt.Y(gt2.hi * 0.82), { mono: true, renk: R.k4 });
        imlec(c, Gt.X(V), Gt.Y(TA), P2.y + P2.h); nokta(c, Gt.X(V), Gt.Y(TA), 6, R.vurgu);
        /* sağ: sayılar */
        const kt = kutu(c, [['J', `${sayi(J, 1)} A/m²`], ['v', `${sayi(vEx / 1000, 1)} km/s`], ['Isp ideal', `${binlik(vEx / G0)} s`], ['T/A', `${sayi(TA, 2)} N/m²`]], K.x + K.w, dar ? P2.y + P2.h + 56 : P.y, { sag: true, baslik: 'Child–Langmuir · Xe⁺' });
        B.buyuk(`${binlik(vEx / G0)} s`);
        B.olc('j', `${sayi(J, 1)} A/m²`); B.olc('v', `${sayi(vEx / 1000, 1)} km/s`); B.olc('ta', `${sayi(TA, 2)} N/m²`); B.olc('d', `${sayi(d * 1000, 1)} mm`);
        B.isaret([
          { no: 1, metin: dar ? 'φ ∝ x^(4/3)' : 'uzay yükü: φ ∝ x^(4/3)', capa: [Gp.X(0.5), Gp.Y(1 - 0.5 ** (4 / 3))], yer: [dar ? 70 : 110, -34] },
          { no: 2, metin: 'iyonlar hızlanır', capa: [(gx0 + gx1) / 2, yy0 + 40], yer: [dar ? 70 : 0, -50] },
          /* ③ kutunun "Isp ideal" satırını gösterir (eskiden ok boşlukta bitiyordu) */
          { no: 3, metin: 'ideal değer', capa: [kt.x + 4, kt.y + 36 + 2 * 18], yer: dar ? [-90, 0] : [-30, 74] },
        ]);
      },
    };
  },

  /* ═════════════ 3 · Hall itici ═════════════ */
  hall(B) {
    const { V, L, B: Bm, kanal } = HALL, E = V / L, vd = exbHiz(E, Bm);
    const vi = iyonHiz(V), rLi = larmor(M_XE, vi, Bm), ve = vd, rLe = larmor(ME, ve, Bm);
    return {
      anaFikir: `Hall iticide radyal manyetik alan elektronları yakalar: E × B sürüklenmesiyle ${sayi(vd / 1000, 0)} km/s hızla döner (Larmor ${sayi(rLe * 1000, 2)} mm), Xe⁺ iyonunun Larmor yarıçapı ise ${sayi(rLi, 1)} m — iyon kanaldan dümdüz hızlanır.`,
      ozet: 'Sol: halka kanalın önden görünüşü — elektronlar (açık mavi) açısal yönde döner, iyonlar (eflatun) dışarı doğru çıkar. Sağ: yarım kesit — B radyal, E eksenel; iyonlaşma bölgesi anotun önünde, hızlanma çıkışa yakın.',
      buyukAd: 'E × B sürüklenme hızı',
      olculer: [['vd', 'v_d = E/B', true], ['re', 'Elektron Larmor yarıçapı'], ['ri', 'İyon Larmor yarıçapı'], ['vi', 'İyon çıkış hızı (ideal)']],
      isaretler: [
        { no: 1, baslik: 'E × B sürüklenmesi', metin: 'Eksenel E ve radyal B\'ye dik yönde elektronlar halka boyunca döner (Hall akımı); eksenel hareketleri çarpışmalarla yavaşlar, böylece alan kanalda tutulur.' },
        { no: 2, baslik: 'Mıknatıslanmamış iyon', metin: `r_L,i = M·v/(qB) ≈ ${sayi(rLi, 1)} m ≫ kanal (${kanal * 1000} mm): iyon manyetik alanı neredeyse görmez, ${V} V\'luk potansiyel farkıyla eksenel hızlanır.` },
        { no: 3, baslik: 'İyonlaşma bölgesi', metin: 'Dönen elektronlar anottan gelen nötr ksenonla çarpışarak onu iyonlaştırır; iyonlaşma ve hızlanma bölgeleri kısmen örtüşür.' },
      ],
      yontem: `E = V/L = ${binlik(E)} V/m (V = ${V} V, L = ${L * 100} cm), B = ${Bm * 1e4} G (örnek değerler). v_d = E/B; r_L = m·v⊥/(qB), elektron için v⊥ = v_d, iyon için v = √(2qV/M). Parçacık hareketi temsilî hız ölçeğinde.`,
      kaynak: KAYNAK_E,
      darBoy: 940,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 16, sag: 16 } : { alt: 46, sol: 30, sag: 30 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.46, ara: 40, darOran: 0.46, darAra: 30 });
        const tt = (B.azalt || B.disa) && !B.q.has('t') ? 1.2 : t;
        /* sol: önden halka */
        const rO = dar ? Math.min(Lb.w * 0.34, (Lb.h - 100) / 2) : Math.min(Lb.w * 0.46, K.h * 0.4), rI = rO * 0.55, cx = dar ? Lb.x + Lb.w / 2 : Lb.x + rO + 20, cy = dar ? Lb.y + 44 + rO : K.y + K.h * 0.5;
        c.fillStyle = '#2a2f38'; c.beginPath(); c.arc(cx, cy, rO + 14, 0, 2 * Math.PI); c.fill();
        c.fillStyle = 'rgba(180,154,230,.14)'; c.beginPath(); c.arc(cx, cy, rO, 0, 2 * Math.PI); c.arc(cx, cy, rI, 0, 2 * Math.PI, true); c.fill();
        c.fillStyle = '#2a2f38'; c.beginPath(); c.arc(cx, cy, rI, 0, 2 * Math.PI); c.fill();
        for (let i = 0; i < 140; i++) { const [a, b, cc] = PARC[i]; const rr = rI + (rO - rI) * (0.15 + 0.7 * b); const th = a * 2 * Math.PI + tt * (1.6 + cc); c.fillStyle = 'rgba(155,211,255,.85)'; c.fillRect(cx + rr * Math.cos(th) - 1, cy + rr * Math.sin(th) - 1, 2.2, 2.2); }
        for (let i = 0; i < 40; i++) { const [a, b] = PARC[150 + i]; const rr = rI + (rO - rI) * (0.2 + 0.6 * b); const th = a * 2 * Math.PI; const pul = 0.5 + 0.5 * Math.sin(tt * 6 + i); c.fillStyle = rgb(hexRgb(R.k4), 0.4 + 0.5 * pul); c.beginPath(); c.arc(cx + rr * Math.cos(th), cy + rr * Math.sin(th), 2.6 * (0.6 + pul), 0, 2 * Math.PI); c.fill(); }
        yaz(c, 'önden: elektronlar dönüyor', cx, cy + rO + 36, { boy: 12, mono: true, renk: R.soluk, hiza: 'center' });
        /* sağ: yarım kesit (eksenel z sağa, radyal r yukarı) */
        const x0 = Rb.x + 46, x1 = Rb.x + Rb.w - 20, y0 = Rb.y + (dar ? 70 : Rb.h * 0.2), y1 = Rb.y + Rb.h * (dar ? 0.52 : 0.62);
        c.fillStyle = '#2a2f38'; c.fillRect(x0, y0 - 18, (x1 - x0) * 0.55, 18); c.fillRect(x0, y1, (x1 - x0) * 0.55, 18);
        c.fillStyle = '#5d6472'; c.fillRect(x0 - 8, y0, 8, y1 - y0);
        yaz(c, 'anot', x0 - 12, (y0 + y1) / 2, { boy: 12, mono: true, renk: R.soluk, hiza: 'right' });
        const xc = x0 + (x1 - x0) * 0.55;
        /* B oklar (radyal), E (eksenel) */
        for (let k = 0; k < 4; k++) { const x = x0 + (xc - x0) * (0.55 + 0.12 * k); egri(c, [[x, y1 - 6], [x, y0 + 6]], { renk: '#9bd3ff', kalin: 1.2, alfa: 0.6 }); }
        yaz(c, 'B (radyal)', xc - 10, y0 - 26, { boy: 12, mono: true, renk: '#9bd3ff', hiza: 'right' });
        egri(c, [[x0 + 20, y1 + 40], [xc + 40, y1 + 40]], { renk: R.vurgu, kalin: 2 });
        yaz(c, 'E (eksenel) →', x0 + 20, y1 + 60, { boy: 12, mono: true, renk: R.vurgu });
        c.fillStyle = 'rgba(253,158,111,.14)'; c.fillRect(x0 + (xc - x0) * 0.25, y0, (xc - x0) * 0.3, y1 - y0);
        for (let i = 0; i < 70; i++) { const [a, b, cc] = PARC[i]; const ph = (tt * (0.4 + 0.2 * cc) + a) % 1; const zz = x0 + (xc - x0) * 0.3 + (x1 - x0 - (xc - x0) * 0.3) * ph ** 1.7; const y = y0 + 8 + b * (y1 - y0 - 16) + (ph > 0.6 ? (b - 0.5) * (ph - 0.6) * 60 : 0); c.fillStyle = rgb(hexRgb(R.k4), 0.4 + 0.6 * ph); c.beginPath(); c.arc(zz, y, 2.2, 0, 2 * Math.PI); c.fill(); }
        kutu(c, [['E/B', `${sayi(vd / 1000, 0)} km/s`], ['r_L,e', `${sayi(rLe * 1000, 2)} mm`], ['r_L,i', `${sayi(rLi, 2)} m`], ['kanal', `${kanal * 1000} mm`]], x1, y1 + 80, { sag: true, baslik: `${V} V · ${Bm * 1e4} G` });
        B.buyuk(`${sayi(vd / 1000, 0)} km/s`);
        B.olc('vd', `${binlik(vd)} m/s`); B.olc('re', `${sayi(rLe * 1000, 3)} mm`); B.olc('ri', `${sayi(rLi, 2)} m`); B.olc('vi', `${sayi(vi / 1000, 1)} km/s`);
        B.isaret([
          { no: 1, metin: dar ? 'E × B dönüşü' : 'E × B: elektron dönüşü', capa: [cx + (rI + rO) / 2 * 0.7, cy - (rI + rO) / 2 * 0.7], yer: dar ? [10, -(rO * 0.45 + 30)] : [60, -(rO * 0.5 + 40)] },
          { no: 2, metin: 'iyon: düz çıkış', capa: [x1 - 40, (y0 + y1) / 2], yer: dar ? [-50, -(y1 - y0) / 2 - 46] : [-40, -(y1 - y0) / 2 - 60] },
          /* ③ kanalın üstünde (eskiden E okunun üstüne oturuyor, "E (eksenel)" yazısını kesiyordu) */
          { no: 3, metin: dar ? '' : 'iyonlaşma bölgesi', capa: [x0 + (xc - x0) * 0.4, y0 + 34], yer: dar ? [0, 26] : [-70, -(34 + 18 + 30)] },
        ]);
      },
    };
  },

  /* ═════════════ 4 · Güç, itki ve Isp ═════════════ */
  guc(B) {
    let P = 4500;
    const ts = THRUSTERS.filter((x) => x.isp && x.power).map((x) => ({ ...x, eta: verim(x.thrust, x.isp, x.power) }));
    return {
      anaFikir: `Sabit güçte itki Isp ile ters orantılıdır: T = 2ηP/(g₀·Isp). ${binlik(P)} W ve η = 0,6 ile 1 500 s'de ${sayi(itkiGucten(P, 1500, 0.6) * 1000, 0)} mN, 3 000 s'de ${sayi(itkiGucten(P, 3000, 0.6) * 1000, 0)} mN.`,
      ozet: 'Eğriler sabit güçte T(Isp), η = 0,5 ve 0,6 için (log–log). Noktalar gerçek iticiler; her birinin verimi η = T·g₀·Isp/(2P) bu sayfada hesaplanır. İmleç gücü 1–10 kW arasında tarar.',
      buyukAd: 'Güç P',
      olculer: [['p', 'Güç', true], ...ts.map((x) => [x.id, `${x.ad} η`])],
      isaretler: [
        { no: 1, baslik: 'Güç sınırı', metin: 'Jet gücü ½ṁv² = ½·T·g₀·Isp; elektrik gücünün yalnız η kadarı jete gider. Aynı panelle yüksek Isp, düşük itki demektir.' },
        { no: 2, baslik: 'Hall ve ızgaralı', metin: 'Hall iticileri ≈ 1 600–1 800 s\'de daha çok itki, ızgaralı iyon iticileri ≈ 3 000–3 500 s\'de daha az yakıt verir.' },
        { no: 3, baslik: 'Kimyasal karşılaştırma', metin: 'Kimyasal motorların Isp\'si ≤ 460 s ama itki gücü megavat düzeyindedir: enerji yakıtın kendisindedir, güneş panelinde değil.' },
      ],
      yontem: 'T = 2ηP/(g₀·Isp). İtici verileri low_thrust_transfer/low-thrust-model.mjs THRUSTERS kaydından (itki, Isp, güç; kaynakları o sayfanın README\'sinde); η bu üç sayıdan hesaplanır.',
      kaynak: KAYNAK_E,
      darBoy: 660,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 50, sag: 16 } : { alt: 46, sol: 70, sag: 40 });
        P = (B.azalt || B.disa) && !B.q.has('t') ? 4500 : 1000 + 9000 * (0.5 - 0.5 * Math.cos(2 * Math.PI * t / 14));
        const G = grafik(c, K, { x0: 800, x1: 5000, y0: 0.04, y1: 1.2, logX: true, logY: true, xTik: [[1000, binlik(1000)], [2000, binlik(2000)], [3000, binlik(3000)], [5000, binlik(5000)]], yTik: [[0.05, '50'], [0.1, '100'], [0.2, '200'], [0.5, '500'], [1, binlik(1000)]], xAd: 'Isp (s)', yAd: 'itki (mN)' });
        for (const eta of [0.5, 0.6]) {
          const pts = []; for (let isp = 800; isp <= 5000; isp *= 1.03) pts.push([G.X(isp), G.Y(itkiGucten(P, isp, eta))]);
          /* eğri çizim alanına kırpılır (yüksek güçte eksen başlığının üstüne çıkıyordu) */
          c.save(); c.beginPath(); c.rect(K.x, K.y, K.w, K.h); c.clip();
          egri(c, pts, { renk: eta === 0.6 ? R.vurgu : R.silik, kalin: eta === 0.6 ? 2.6 : 1.6 }); c.restore();
          /* doğrudan etiket: üst eğrinin (η 0,6) ÜSTÜNDE sağ uçta, alt eğrinin (η 0,5) ALTINDA sol tarafta — çizgi yazıyı kesmez */
          if (eta === 0.6) {       // sağ uçta, sağa yaslı, çizginin ÜSTÜNDE: yükseklik yazının SOL ucundaki çizgi değerinden ölçülür
            const son = pts[pts.length - 1], ad = `η = 0,6 · ${binlik(P)} W`, tw = olc(c, ad, { boy: 12, mono: true, kalin: 500 }) + 14;
            const solY = (pts.find((pt) => pt[0] >= son[0] - tw) ?? son)[1];
            etiket(c, ad, son[0], Math.max(K.y + 12, solY - 20), { mono: true, renk: R.vurgu, hiza: 'right' });
          } else {                 // alt eğri: sağa yaslı, çizginin ALTINDA (çizgi sola doğru yükselir, yazıdan uzaklaşır)
            const q = pts[Math.floor(pts.length * 0.42)];
            etiket(c, 'η = 0,5', q[0] - 4, Math.min(K.y + K.h - 40, q[1] + 22), { mono: true, renk: R.soluk, hiza: 'right' });
          }
        }
        /* kimyasal motorlar bu eksenin solunda kalır */
        const kim = etiket(c, '◄ kimyasal motorlar: Isp ≤ 460 s (eksen dışı)', K.x + 10, K.y + K.h - 16, { renk: R.soluk });
        for (const x of ts) {
          const X = G.X(x.isp), Y = G.Y(x.thrust);
          nokta(c, X, Y, 6, R.k4);
          const ad = dar ? `${x.ad.split(' (')[0]} · η ${sayi(x.eta, 2)}` : `${x.ad} · ${binlik(x.power)} W · η ${sayi(x.eta, 2)}`;
          const sola = X + 14 + olc(c, ad, { boy: 13, kalin: 500 }) + 8 > K.x + K.w;       // sağa sığmıyorsa noktanın soluna
          etiket(c, ad, X + (sola ? -12 : 12), Y, { boy: 13, hiza: sola ? 'right' : 'left', dolgu: 4 });
        }
        B.buyuk(`${binlik(P)} W`); B.olc('p', `${binlik(P)} W`); for (const x of ts) B.olc(x.id, sayi(x.eta, 3));
        const xs = ts.find((x) => x.isp > 3000);
        B.isaret([
          { no: 1, metin: 'sabit güç eğrisi', capa: [G.X(1500), Math.max(K.y + 6, G.Y(itkiGucten(P, 1500, 0.6)))], yer: [90, -50] },
          ...(xs ? [{ no: 2, metin: 'ızgaralı iyon', capa: [G.X(xs.isp), G.Y(xs.thrust) + 8], yer: [-40, 70] }] : []),
          { no: 3, metin: '', capa: [kim.x + kim.w + 22, kim.y + kim.h / 2], yer: [0, 0] },
        ]);
        void guc; void lerp; void smooth; void faz;
      },
    };
  },
};
function of0Of(p) { return hibritOF(p.r0, p); }
function of1Of(p) { return hibritOF(p.R, p); }
