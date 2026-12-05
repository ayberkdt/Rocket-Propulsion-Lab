/* HAVA SOLUMALI BİRLEŞİK ÇEVRİM — yalnız şematik P&ID/kesit + canlı ideal çevrim hesabı.
 *
 * URL: ?motor=onsogutmali|turbojet|ramjet|scramjet|roket  &M=0…12  &h=0…45 (km; verilmezse uçuş koridoru)
 *      &fi=1|2|3 (ön soğutmalı çekirdek eşdeğerlik oranı)  &export=1
 * Bütün sayılar ./hava-model.mjs'ten (denetim.mjs aynı modülü sınar); burada yalnız çizim. Şema ÖLÇEKLİ DEĞİLDİR:
 * parçaların yeri ve boyu gösterimdir, şok açıları ve yazılan her sayı hesaptır. */
import { RENK, sicaklikRengi, sicaklikDegradesi, ondalik } from '../roket_motor_ortak/renk.mjs';
import * as H from './hava-model.mjs';

const kok = document.documentElement, q = new URLSearchParams(location.search), DISA = q.get('export') === '1';
const azHareket = DISA || matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = s => document.querySelector(s);
const SVGNS = 'http://www.w3.org/2000/svg';
const el = (ad, oz = {}, ic = '') => { const e = document.createElementNS(SVGNS, ad); for (const [k, v] of Object.entries(oz)) e.setAttribute(k, v); if (ic !== '') e.textContent = ic; return e; };
const svg = $('#sema'), S = H.KAYNAK.sabre;
const kelepce = (x, a, b) => Math.min(b, Math.max(a, x));
const sayi = v => Number.isFinite(Number(q.get(v))) && q.get(v) !== null && q.get(v) !== '' ? Number(q.get(v)) : null;

/* ── durum ── */
const durum = { motor: H.AILELER[q.get('motor')] ? q.get('motor') : 'onsogutmali', M: kelepce(sayi('M') ?? 3, 0, 12), h: 0, koridor: sayi('h') == null, fi: [1, 2, 3].includes(sayi('fi')) ? sayi('fi') : 1, oynuyor: false, faz: 0 };
durum.h = durum.koridor ? H.koridorIrtifa(durum.M) : kelepce(sayi('h'), 0, 45);

/* ── metin ── */
const OZET = {
  onsogutmali: 'SABRE benzeri çevrim: giriş konisi havayı şoklarla yavaşlatır, ön soğutucu sıcak havayı helyum döngüsüyle soğutur, kompresör roket odası basıncına sıkıştırır. Helyum, aldığı ısıyla kompresörün türbinini döndürür ve ısıyı sıvı hidrojene verir. Geçiş Mach sayısında giriş kapanır; aynı oda sıvı oksijenle roket olarak sürer.',
  turbojet: 'Kompresör havayı sıkıştırır, yanma odası ısıtır, türbin kompresörü döndürecek kadar iş alır, kalan genleşme itkidir. Uçuş hızlandıkça giriş havası zaten sıcaktır: sıkıştırma sonu türbin sınırına dayanınca yakıt eklenemez.',
  ramjet: 'Dönen parça yok: sıkıştırmayı uçuşun kendisi yapar (durma basıncı). Hava sesaltına yavaşlatılır, yakılır, lüleden genleşir. Durgunken itki üretmez; durma sıcaklığı yanma sınırına yaklaştıkça verimi düşer.',
  scramjet: 'Hava sesaltına indirilmez: yanma odasına sesüstü girer, böylece statik sıcaklık ve basınç yönetilebilir kalır. Yakıt milisaniyeler içinde karışıp yanmak zorundadır. Mach 4 altında çalışmaz.',
  roket: 'Oksitleyicisini de taşır: hava gerekmez, her irtifada ve boşlukta çalışır. Bedeli özgül itkidir: atılan kütlenin çoğu oksitleyicidir, yakıt başına itki hava solumalı motorların onda biri kadardır.',
};
const KAYNAK_METIN = {
  ortak: 'Atmosfer: ABD Standart Atmosferi 1976. Durma durumu: ideal T0 = T(1 + (γ−1)/2·M²), γ = 1,4; "titreşim uyarımlı" değer N₂ ve O₂ için harmonik osilatör cp(T) ile (ayrışma yok). Özgül itki: ideal Brayton çevrimi, V_ç² = V0² + 2·η·f·h_PR, Isp = (V_ç − V0)/(f·g0); kayıpsız, yakıt hidrojen (h_PR = 119,96 MJ/kg, mol kütlelerinden). Gerçek motorlar bu eğrilerin altındadır.',
  onsogutmali: 'SABRE değerleri: Wikipedia “SABRE (rocket engine)”, erişim 14.11.2026 (sayfa özeti üzerinden okundu): giriş konisi Mach 5,14 ve 28,5 km\'de kapanır; ön soğutucu havayı 0,01 s\'de −150 °C\'ye indirir; Mach 5,5\'te giriş havası yaklaşık 1000 °C; kompresör çıkışı 140 atmosfer; özgül itki bilgi kutusunda 3600 s (deniz) ve 460 s (vakum), metinde “yaklaşık 3500 s”; helyum döngüsü kendi kendine başlayan Brayton çevrimi, türbin ön soğutucu ısısı ve bir ön yakıcıyla sürülür; ön soğutucuyu baypas eden hava halka dizilmiş ramjet yakıcılarında fazla hidrojeni yakar. Program ArGe aşamasında iptal edildi (Reaction Engines 2024\'te iflas etti). Helyum sıcaklıkları, karışım oranı ve oda basıncı kaynakta YOK: şemadaki boru düzeni gösterimdir.',
  turbojet: 'Kapalı biçim: V9/a0 = √(2/(γ−1)·τλ/(τrτc)·(τrτcτt − 1)) (ideal turbojet; ders kitabı bağıntısı, denetim enerji biçimiyle karşılaştırır). Sıkıştırma oranı ve türbin giriş sıcaklığı varsayımdır.',
  ramjet: 'Kapalı biçim: F/ṁ = a0·M0·(√(τλ/τr) − 1) (ideal ramjet). Şok dizisi: θ–β–M (düzlemsel kama yaklaşımı; konik akış çözülmedi). Giriş geri kazanımı ölçünü MIL-E-5008B ders kitabı bağıntısıdır, kaynaktan okunmadı.',
  scramjet: 'Yanma odası girişi statik sıcaklığı T3 sınırlı ideal Brayton (ısıl verim 1 − T0/T3); stokiyometrik hidrojen. T3 üst sınırı ve "M ≥ 4" eşiği varsayımdır; karışma, sürtünme ve ısıl tıkanma yok.',
  roket: 'Isp(h) = Isp_vak − (Isp_vak − Isp_deniz)·pa/p_deniz (itki denklemi F = F_vak − pa·Ae). Uçlar RS-25: vakum 452,3 s, deniz seviyesi 366 s, pc 20,64 MPa, ε 78 (Wikipedia “RS-25”, erişim 13.11.2026; roket_motor_ortak/cevrim.mjs). Güç çevrimi ayrıntısı: roket_motor_3b, 4. bölüm (Çevrimler).',
};

/* ── hesap (tek yerde; çizim ve panel aynı nesneyi okur) ── */
function hesapla() {
  const d = H.durma(durum.M, durum.h), sok = H.sokSistemi(durum.M), mil = H.milGeriKazanim(durum.M);
  const o = { d, sok, mil, motor: durum.motor };
  if (durum.motor === 'onsogutmali') { o.kip = durum.M > S.gecisMach ? 'roket' : 'hava'; o.os = H.onSogutmali(Math.min(durum.M, S.gecisMach), durum.M > S.gecisMach ? H.koridorIrtifa(S.gecisMach) : durum.h, { fi: durum.fi }); o.Isp = o.kip === 'roket' ? null : H.onSogutmali(durum.M, durum.h, { fi: durum.fi }).Isp; if (o.kip === 'hava') o.os = H.onSogutmali(durum.M, durum.h, { fi: durum.fi }); }
  if (durum.motor === 'turbojet') { o.tj = H.turbojet(durum.M, durum.h); o.Isp = o.tj?.Isp ?? null; }
  if (durum.motor === 'ramjet') { o.rj = H.ramjet(durum.M, durum.h); o.Isp = o.rj && o.rj.Isp > 0 ? o.rj.Isp : null; }
  if (durum.motor === 'scramjet') { o.sj = durum.M >= 4 ? H.scramjet(durum.M, durum.h) : null; o.Isp = o.sj?.Isp ?? null; }
  if (durum.motor === 'roket') { o.rk = H.roket(durum.h); o.Isp = o.rk.Isp; }
  return o;
}

/* ── çizim yardımcıları ── */
let K = svg, gradNo = 0;
const noktalar = pts => pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
const cizgi = (pts, sinif) => K.appendChild(el('polyline', { points: noktalar(pts), class: sinif }));
const cokgen = (pts, sinif) => K.appendChild(el('polygon', { points: noktalar(pts), class: sinif }));
const kutu = (x, y, w, h, sinif = 'parca') => K.appendChild(el('rect', { x, y, width: w, height: h, rx: 3, class: sinif }));
const yazi = (x, y, t, sinif = '') => K.appendChild(el('text', { x, y, class: sinif }, t));
const blok = (x, y, ad, ...satir) => { yazi(x, y, ad); satir.filter(Boolean).forEach((s, i) => yazi(x, y + 18 + 18 * i, s, 'deger')); };
const K_ = v => `${Math.round(v)} K`, kPa = p => p >= 1e6 ? `${ondalik(p / 1e6, 1)} MPa` : p >= 1e4 ? `${Math.round(p / 1e3)} kPa` : `${ondalik(p / 1e3, 1)} kPa`;
/** boru hattı: zemin hâlesi + sıcaklık renkli kesikli çizgi (kapalı hat soluk, düz) */
function hat(pts, T, { tur = null, kapali = false } = {}) {
  cizgi(pts, 'hat-hale');
  const e = cizgi(pts, 'hat'); e.setAttribute('stroke', tur === 'he' ? RENK.he : tur === 'oks' ? RENK.oks : tur === 'yak' ? RENK.yak : sicaklikRengi(T));
  if (kapali) e.dataset.kapali = '1';
  return e;
}
/** akım çizgileri: iki sınır (aynı x'lerde üst ve alt y) arasında kesirlerde; renk x boyunca sıcaklık duraklarından */
function akim(xs, yUst, yAlt, kesirler, duraklar, { kapali = false } = {}) {
  const id = `hs-g${gradNo++}`, x0 = duraklar[0][0], x1 = duraklar.at(-1)[0];
  const g = el('linearGradient', { id, gradientUnits: 'userSpaceOnUse', x1: x0, y1: 0, x2: x1, y2: 0 });
  for (const [x, T] of duraklar) g.appendChild(el('stop', { offset: ((x - x0) / (x1 - x0)).toFixed(4), 'stop-color': sicaklikRengi(T) }));
  K.appendChild(g);
  for (const f of kesirler) { const e = cizgi(xs.map((x, i) => [x, yUst[i] + (yAlt[i] - yUst[i]) * f]), 'akim'); e.setAttribute('stroke', `url(#${id})`); if (kapali) e.dataset.kapali = '1'; }
}
const ayna = (CY, ys) => ys.map(y => 2 * CY - y);
/** dudaktan/uçtan çıkan eğik şok: (x0, y0)'dan β açısıyla, |y − CY| = R olana ya da xMax'a dek; iki yana simetrik */
function sokCiz(x0, r0, beta, CY, R, xMax) {
  const dx = Math.min(xMax - x0, (R - r0) / Math.tan(beta));
  for (const s of [-1, 1]) cizgi([[x0, CY + s * r0], [x0 + dx, CY + s * (r0 + dx * Math.tan(beta))]], 'sok');
}
const eksen = CY => K.appendChild(el('line', { x1: 24, y1: CY, x2: 976, y2: CY, class: 'eksen' }));
/** istasyon sıcaklık profili (motorun altında, aynı x hizasında): düğümler [x, T, yer]; yer = etiketin düğüme göre yanı */
function profil(baslik, dugumler, y0 = 392, y1 = 470) {
  const Tmax = Math.max(...dugumler.map(d => d[1])), Y = T => y1 - T / Tmax * (y1 - y0 - 14);
  yazi(30, y0 - 14, baslik, 'kucuk');
  K.appendChild(el('line', { x1: 30, y1, x2: 970, y2: y1, class: 'ince' }));
  cizgi(dugumler.map(d => [d[0], Y(d[1])]), 'profil');
  for (const [x, T, yer] of dugumler) { if (!yer) continue; K.appendChild(el('circle', { cx: x, cy: Y(T), r: 3.5, fill: sicaklikRengi(T) })); yazi(x + (yer === 'sol' ? -7 : yer === 'sag' ? 7 : 0), Y(T) - 9, K_(T), `deger ${yer === 'sol' ? 'son' : yer === 'orta' ? 'orta' : ''}`); }
}
const serbestBlok = d => blok(30, 30, 'serbest akım', `M ${ondalik(d.M, 2)} · ${ondalik(d.hKm, 1)} km`, `T ${K_(d.T)} · p ${kPa(d.p)}`);

/* ── 1. ön soğutmalı birleşik çevrim (SABRE benzeri) ── */
function cizOnSogutmali(o) {
  const CY = 185, R = 95, s = o.os, roketKipi = o.kip === 'roket', d = o.d;
  eksen(CY);
  for (const k of [-1, 1]) { cizgi([[190, CY + k * R], [640, CY + k * R]], 'govde'); cizgi([[300, CY + k * 78], [600, CY + k * 78]], 'ince'); }
  /* hava akımı (hava kipinde): serbest akım → koni çevresi → ön soğutucu → kompresör → oda */
  const xs1 = [30, 62, 230, 300], u1 = [CY - R + 6, CY - R + 6, CY - R + 6, CY - 70], a1 = [CY - 5, CY - 5, CY - 67, CY - 52];
  const dur1 = [[30, d.T], [190, d.T], [300, d.T0g]];
  akim(xs1, u1, a1, [0.15, 0.5, 0.85], dur1, { kapali: roketKipi }); akim(xs1, ayna(CY, u1), ayna(CY, a1), [0.15, 0.5, 0.85], dur1, { kapali: roketKipi });
  const xs2 = [390, 420, 500, 660], u2 = [CY - 60, CY - 56, CY - 36, CY - 30], a2 = [CY + 60, CY + 56, CY + 36, CY + 30];
  akim(xs2, u2, a2, [0.08, 0.3, 0.7, 0.92], [[390, s.T2], [420, s.T2], [500, s.T3], [660, s.T3]], { kapali: roketKipi });
  /* baypas kanalı: ön soğutucuyu atlayan hava → halka ramjet yakıcıları */
  for (const k of [-1, 1]) { const e = cizgi([[196, CY + k * 87], [600, CY + k * 87]], 'akim'); e.setAttribute('stroke', sicaklikRengi(d.T0g)); if (roketKipi) e.dataset.kapali = '1'; if (!roketKipi) cokgen([[600, CY + k * 80], [650, CY + k * 87], [600, CY + k * 94]], 'alev'); }
  /* giriş konisi: roket kipinde dudağa oturup girişi kapatır */
  if (roketKipi) cokgen([[70, CY], [192, CY - R], [300, CY - 50], [300, CY + 50], [192, CY + R]], 'govde-dolu');
  else {
    cokgen([[60, CY], [230, CY - 62], [300, CY - 50], [300, CY + 50], [230, CY + 62]], 'govde-dolu');
    const e1 = o.sok.adimlar[0], e2 = o.sok.adimlar[1];
    if (e1?.tur === 'egik') sokCiz(60, 0, e1.beta, CY, R, 188);
    if (e2?.tur === 'egik') sokCiz(145, 31, e2.beta + 10 * Math.PI / 180, CY, R, 188);
    if (d.M > 1) for (const k of [-1, 1]) cizgi([[196, CY + k * 52], [196, CY + k * (R - 2)]], 'sok');   // dudakta normal şok
  }
  /* ön soğutucu (ince borulu matris: tarama), kompresör, helyum türbini, mil */
  kutu(300, CY - 70, 90, 140); for (let i = 0; i < 9; i++) cizgi([[304 + i * 10, CY - 68], [304 + i * 10, CY + 68]], 'tarama');
  cokgen([[420, CY - 62], [500, CY - 40], [500, CY + 40], [420, CY + 62]], 'parca'); for (let i = 1; i < 5; i++) cizgi([[420 + i * 16, CY - 62 + i * 4.4], [420 + i * 16, CY + 62 - i * 4.4]], 'tarama');
  K.appendChild(el('line', { x1: 500, y1: CY, x2: 530, y2: CY, class: 'mil' }));
  kutu(530, CY - 22, 50, 44); yazi(555, CY + 5, 'He', 'kucuk orta');
  /* itki odası + lüle */
  kutu(660, CY - 42, 70, 84); cizgi([[730, CY - 42], [745, CY - 24], [900, CY - 88]], 'govde'); cizgi([[730, CY + 42], [745, CY + 24], [900, CY + 88]], 'govde');
  const Toda = roketKipi ? 3500 : s.Toda;
  akim([730, 745, 900, 965], [CY - 36, CY - 20, CY - 82, CY - 100], [CY + 36, CY + 20, CY + 82, CY + 100], [0.1, 0.3, 0.5, 0.7, 0.9], [[730, Toda], [965, Toda * 0.42]]);
  /* helyum döngüsü: ön soğutucu → (sıcak) ön yakıcı ısıtıcısı → türbin → He/H₂ ısı değiştirici → sirkülatör → ön soğutucu */
  hat([[375, 255], [375, 305], [540, 305], [540, 207]], 0, { tur: 'he', kapali: roketKipi });
  hat([[570, 207], [570, 485], [345, 485], [345, 255]], 0, { tur: 'he', kapali: roketKipi });
  /* hidrojen: tank → pompa → ısı değiştirici → ön yakıcı; ön yakıcı gazı → oda */
  hat([[870, 465], [640, 465], [640, 420], [595, 420]], H.VARSAYIM.TH2giris, {});
  hat([[545, 420], [485, 420], [485, 320]], s.TH2c, {});
  hat([[510, 320], [510, 345], [690, 345], [690, 227]], 1100, {});
  /* sıvı oksijen: yalnız roket kipinde açık */
  hat([[870, 330], [712, 330], [712, 227]], 90, { kapali: !roketKipi });
  kutu(450, 290, 70, 30); kutu(545, 395, 50, 50);
  K.appendChild(el('circle', { cx: 450, cy: 485, r: 14, class: 'parca' })); K.appendChild(el('circle', { cx: 800, cy: 330, r: 14, class: 'parca' })); K.appendChild(el('circle', { cx: 800, cy: 465, r: 14, class: 'parca' }));
  cokgen([[702, 276], [722, 276], [702, 296], [722, 296]], 'parca');   // LOX vanası (papyon)
  kutu(870, 290, 70, 80); kutu(870, 420, 70, 90);
  yazi(905, 335, 'LOX', 'orta'); yazi(905, 470, 'LH₂', 'orta');
  /* etiketler: üst sıra (parça + canlı değer), alt bölge (boru hattı parçaları) */
  if (roketKipi) blok(30, 30, 'hava girişi kapalı', 'roket kipi', `M > ${ondalik(S.gecisMach, 2)}`);
  else blok(30, 30, 'hava girişi', `T0 ${K_(d.T0g)} · ${Math.round(d.T0g - 273.15)} °C`, `p0·η ${kPa(s.p02)}`);
  blok(290, 30, 'ön soğutucu', roketKipi ? 'devre dışı' : `${K_(d.T0g)} → ${K_(s.T2)}`, roketKipi ? '' : `q ${Math.round(s.q / 1e3)} kJ/kg`);
  blok(420, 30, 'kompresör', roketKipi ? 'devre dışı' : `π ${s.pi >= 100 ? Math.round(s.pi) : ondalik(s.pi, 1)}`, roketKipi ? '' : `w ${Math.round(s.w / 1e3)} kJ/kg`);
  blok(545, 30, 'He türbini', roketKipi ? 'devre dışı' : 'mili döndürür');
  blok(655, 30, 'itki odası', roketKipi ? 'LOX + LH₂' : `pc ${kPa(s.pc)}`, roketKipi ? `Isp ${S.IspVak} s vakum` : `T ${K_(s.Toda)}`);
  blok(830, 30, 'lüle', roketKipi ? 'kaynak: SABRE' : `V ${Math.round(s.Vc)} m/s`);
  yazi(332, 300, 'baypas kanalı ↑', 'kucuk son'); yazi(332, 316, 'fazla H₂ halka yakıcılarda', 'kucuk son');
  yazi(442, 338, 'ön yakıcı', 'kucuk son'); yazi(537, 462, 'He / H₂ ısı değiştirici', 'kucuk son');
  yazi(450, 518, 'He sirkülatörü', 'kucuk orta'); yazi(800, 364, 'LOX pompası', 'kucuk orta'); yazi(800, 499, 'LH₂ pompası', 'kucuk orta');
  yazi(730, 292, roketKipi ? 'LOX vanası açık' : 'LOX vanası kapalı', 'kucuk');
}

/* ── 2. turbojet ── */
function cizTurbojet(o) {
  const CY = 215, R = 85, t = o.tj, d = o.d, kapali = !t;
  eksen(CY);
  for (const k of [-1, 1]) cizgi([[120, CY + k * R], [660, CY + k * R], [860, CY + k * 52]], 'govde');
  const i = t?.ist, T3 = i?.Tt3 ?? d.T0 * H.VARSAYIM.turbojetPi ** (2 / 7), T4 = i?.Tt4 ?? T3, T5 = i?.Tt5 ?? T3;
  const xs = [30, 150, 230, 420, 570, 650, 720, 860, 965], u = [CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 12, CY - 46, CY - 46], a = [CY - 6, CY - 6, CY - 36, CY - 36, CY - 36, CY - 36, CY - 6, CY - 6, CY - 6];
  const dur = [[30, d.T], [230, d.T0], [420, T3], [570, T4], [650, T5], [965, i?.T9 ?? T5]];
  akim(xs, u, a, [0.2, 0.5, 0.8], dur, { kapali }); akim(xs, ayna(CY, u), ayna(CY, a), [0.2, 0.5, 0.8], dur, { kapali });
  cokgen([[150, CY], [230, CY - 30], [650, CY - 30], [720, CY], [650, CY + 30], [230, CY + 30]], 'govde-dolu');
  K.appendChild(el('line', { x1: 240, y1: CY, x2: 640, y2: CY, class: 'mil' }));
  for (const k of [-1, 1]) {
    for (let x = 245; x <= 405; x += 20) cizgi([[x, CY + k * 32], [x + (x % 40 ? 6 : -6), CY + k * (R - 4)]], 'ince');     // kompresör kademeleri
    kutu(440, k < 0 ? CY - 74 : CY + 42, 110, 32); if (!kapali) cokgen([[452, CY + k * 58], [540, CY + k * 50], [540, CY + k * 66]], 'alev');   // yanma odası
    for (let x = 585; x <= 639; x += 18) cizgi([[x, CY + k * 32], [x + 7, CY + k * (R - 4)]], 'ince');                    // türbin
  }
  serbestBlok(d);
  blok(230, 30, '2–3 kompresör', `π ${H.VARSAYIM.turbojetPi} · Tt3 ${K_(T3)}`, i ? `pt3 ${kPa(i.pt3)}` : '');
  blok(430, 30, '4 yanma odası', kapali ? 'yakıt eklenemez' : `Tt4 ${K_(T4)}`, kapali ? `Tt3 ≥ ${H.VARSAYIM.turbojetTt4} K` : `f ${ondalik(t.f, 4)}`);
  blok(580, 30, '5 türbin', kapali ? '' : `Tt5 ${K_(T5)}`, kapali ? '' : `pt5 ${kPa(i.pt5)}`);
  blok(760, 30, '9 lüle', kapali ? 'itki yok' : `V9 ${Math.round(t.Vc)} m/s`, kapali ? '' : `T9 ${K_(i.T9)}`);
  if (!kapali) profil('Durma sıcaklığı Tt · istasyon boyunca (K)', [[30, d.T0, 'sag'], [230, d.T0], [420, T3, 'sol'], [440, T3], [560, T4, 'orta'], [585, T4], [650, T5, 'sag'], [965, T5]]);
  yazi(325, CY + R + 26, 'kompresör kademeleri', 'kucuk orta'); yazi(495, CY + R + 26, 'yanma odası', 'kucuk orta'); yazi(612, CY + R + 26, 'türbin', 'kucuk orta'); yazi(770, CY + R + 26, 'yakınsak lüle', 'kucuk orta');
}

/* ── 3. ramjet ── */
function cizRamjet(o) {
  const CY = 215, R = 85, r = o.rj, d = o.d, kapali = !r || !(r.Isp > 0);
  eksen(CY);
  for (const k of [-1, 1]) cizgi([[200, CY + k * R], [700, CY + k * R], [760, CY + k * 50], [900, CY + k * 80]], 'govde');
  const T4 = r?.ist.Tt4 ?? d.T0, T9 = r?.ist.T9 ?? d.T;
  const xs = [30, 62, 240, 360, 700, 760, 900, 965], u = [CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 8, CY - R + 8, CY - 44, CY - 74, CY - 84], a = [CY - 5, CY - 5, CY - 60, CY - 6, CY - 6, CY - 6, CY - 6, CY - 6];
  const dur = [[30, d.T], [200, d.T], [360, d.T0], [470, d.T0], [560, T4], [760, T4], [965, T9]];
  akim(xs, u, a, [0.2, 0.5, 0.8], dur, { kapali }); akim(xs, ayna(CY, u), ayna(CY, a), [0.2, 0.5, 0.8], dur, { kapali });
  cokgen([[60, CY], [240, CY - 55], [360, CY], [240, CY + 55]], 'govde-dolu');
  const e1 = o.sok.adimlar[0], e2 = o.sok.adimlar[1];
  if (e1?.tur === 'egik') sokCiz(60, 0, e1.beta, CY, R, 198);
  if (e2?.tur === 'egik') sokCiz(150, 27, e2.beta + 10 * Math.PI / 180, CY, R, 198);
  if (d.M > 1) for (const k of [-1, 1]) cizgi([[206, CY + k * 46], [206, CY + k * (R - 2)]], 'sok');
  for (const y of [-52, 0, 52]) { cizgi([[470, CY + y], [450, CY + y - 12]], 'govde'); cizgi([[470, CY + y], [450, CY + y + 12]], 'govde'); if (!kapali) cokgen([[474, CY + y - 9], [560, CY + y], [474, CY + y + 9]], 'alev'); }   // alev tutucular (V oluklar)
  serbestBlok(d);
  blok(215, 30, 'giriş · şoklar', `geri kazanım ${ondalik(o.mil, 2)}`, d.M > 1 ? `şok dizisi ${ondalik(o.sok.geri, 2)}` : 'şok yok (sesaltı)');
  blok(430, 30, '2 yayıcı sonu', `Tt ${K_(d.T0)}`, `pt ${kPa(d.p0 * o.mil)}`);
  blok(590, 30, '4 yanma', kapali ? 'ısı eklenemez' : `Tt4 ${K_(T4)}`, kapali ? (d.M > 0 ? `Tt ≥ ${H.VARSAYIM.ramjetTt4} K` : 'durgun: sıkıştırma yok') : `φ ${ondalik(r.fi, 2)}`);
  blok(790, 30, '9 lüle', kapali ? 'itki yok' : `V9 ${Math.round(r.Vc)} m/s`, kapali ? '' : `T9 ${K_(T9)}`);
  if (!kapali) profil('Durma sıcaklığı Tt · istasyon boyunca (K)', [[30, d.T0, 'sag'], [470, d.T0], [560, T4, 'sol'], [965, T4]]);
  yazi(150, CY + R + 26, 'giriş konisi', 'kucuk orta'); yazi(300, CY + R + 26, 'sesaltı yayıcı', 'kucuk orta'); yazi(500, CY + R + 26, 'alev tutucular', 'kucuk orta'); yazi(800, CY + R + 26, 'yakınsak–ıraksak lüle', 'kucuk orta');
}

/* ── 4. scramjet (düzlemsel; gövde üstte, kaporta altta) ── */
function cizScramjet(o) {
  const s = o.sj, d = o.d, kapali = !s;
  cokgen([[60, 150], [260, 205], [400, 235], [540, 235], [700, 225], [940, 150], [940, 112], [60, 112]], 'govde-dolu');
  cizgi([[390, 287], [540, 277], [700, 282], [770, 290]], 'govde');
  /* ideal çevrim (sabit cp, ayrışmasız): sabit basınçta ısı eklenir T4 = T3 + f·h_PR/cp; p0'a izantropik genleşme T10 = T4/ψ */
  const T3 = s?.T3 ?? d.T, T4 = s ? T3 + s.f * H.SABIT.hPR / H.SABIT.cp : T3, T10 = s ? T4 / s.psi : T3;
  const xs = [30, 60, 260, 400, 540, 700, 940, 970], u = [150, 150, 205, 235, 235, 225, 150, 142], a = [292, 292, 290, 285, 275, 280, 305, 308];
  akim(xs, u, a, [0.2, 0.5, 0.8], [[30, d.T], [260, d.T], [400, T3], [540, T3], [700, T4], [970, T10]], { kapali });
  if (d.M > 1) { cizgi([[60, 150], [390, 287]], 'sok'); cizgi([[260, 205], [390, 287]], 'sok'); cizgi([[390, 287], [440, 235], [490, 279], [540, 235]], 'sok'); }   // ön gövde şokları kaporta dudağında, yalıtıcıda şok treni
  for (const x of [556, 596]) cokgen([[x - 6, 235], [x + 6, 235], [x, 247]], 'parca');
  if (!kapali) cokgen([[560, 246], [700, 236], [700, 272], [600, 262]], 'alev');
  serbestBlok(d);
  blok(215, 30, 'ön gövde şokları', d.M > 1 && o.sok.adimlar[0]?.tur === 'egik' ? `β₁ ${ondalik(o.sok.adimlar[0].beta * 180 / Math.PI, 1)}°` : 'şok yok', '10° + 12° rampa');
  blok(395, 30, '3 yalıtıcı', kapali ? 'çalışmaz' : `T3 ${K_(T3)}`, kapali ? 'M < 4' : `M3 ${ondalik(s.M3, 2)}`);
  blok(560, 30, 'sesüstü yanma', kapali ? '' : 'φ 1,00 (H₂)', kapali ? '' : `η ${ondalik(s.etaIs, 3)}`);
  blok(790, 30, '10 genleşme', kapali ? 'itki yok' : `V ${Math.round(s.Vc)} m/s`, kapali ? '' : `ΔV ${Math.round(s.ozgul)} m/s`);
  if (!kapali) profil('Statik sıcaklık T · ideal çevrim, sabit cp, ayrışmasız (K)', [[30, d.T, 'sag'], [60, d.T], [400, T3, 'sol'], [556, T3], [700, T4, 'orta'], [970, T10, 'sol']], 402, 478);
  yazi(500, 98, 'araç gövdesi (alt yüzey lüle rampası)', 'kucuk orta');
  yazi(160, 322, 'ön gövde: dış sıkıştırma', 'kucuk orta'); yazi(465, 322, 'yalıtıcı', 'kucuk orta'); yazi(620, 322, 'yakıt enjektörleri', 'kucuk orta'); yazi(850, 338, 'tek yanlı genleşme', 'kucuk orta');
}

/* ── 5. roket ── */
function cizRoket(o) {
  const CY = 215, r = o.rk, R5 = H.KAYNAK.rs25;
  eksen(CY);
  kutu(110, 100, 120, 90); kutu(110, 240, 120, 90); yazi(170, 150, 'LOX', 'orta'); yazi(170, 290, 'LH₂', 'orta');
  hat([[230, 145], [320, 145], [420, 145], [420, 190], [520, 190]], 90, { tur: 'oks' }); hat([[230, 285], [320, 285], [420, 285], [420, 240], [520, 240]], 20, { tur: 'yak' });
  K.appendChild(el('circle', { cx: 320, cy: 145, r: 16, class: 'parca' })); K.appendChild(el('circle', { cx: 320, cy: 285, r: 16, class: 'parca' }));
  kutu(520, CY - 46, 90, 92); cizgi([[610, CY - 46], [630, CY - 22], [870, CY - 112]], 'govde'); cizgi([[610, CY + 46], [630, CY + 22], [870, CY + 112]], 'govde');
  akim([610, 630, 870, 965], [CY - 40, CY - 18, CY - 104, CY - 128], [CY + 40, CY + 18, CY + 104, CY + 128], [0.08, 0.29, 0.5, 0.71, 0.92], [[610, 3500], [965, 1300]]);
  serbestBlok(o.d);
  blok(250, 30, 'pompalar', 'oksitleyici de', 'araçta taşınır');
  blok(500, 30, 'itki odası', `pc ${kPa(R5.pc)}`, 'RS-25 · kaynak');
  blok(700, 30, 'lüle', `ε ${R5.eps}`, `Isp ${ondalik(r.Isp, 1)} s`);
  yazi(320, 180, 'LOX pompası', 'kucuk orta'); yazi(320, 320, 'LH₂ pompası', 'kucuk orta'); yazi(565, CY + 72, 'enjektör + oda', 'kucuk orta');
  yazi(740, CY + 150, `ortam basıncı ${kPa(r.pa)} · vakum ${ondalik(r.IspVak, 1)} s, deniz ${r.IspDeniz} s`, 'kucuk orta');
}

const CIZ = { onsogutmali: cizOnSogutmali, turbojet: cizTurbojet, ramjet: cizRamjet, scramjet: cizScramjet, roket: cizRoket };
function semaCiz(o) { svg.replaceChildren(); K = svg; gradNo = 0; CIZ[durum.motor](o); fazUygula(); }
function fazUygula() { for (const e of svg.querySelectorAll('.hat:not([data-kapali]), .akim:not([data-kapali])')) e.setAttribute('stroke-dashoffset', (-durum.faz * (e.classList.contains('akim') ? 60 : 34)).toFixed(1)); }

/* ── panel ── */
const nav = $('#rm-nav');
for (const [k, a] of Object.entries(H.AILELER)) {
  const e = document.createElement('a'); e.href = `?motor=${k}`; e.textContent = a.ad; e.dataset.k = k;
  e.addEventListener('click', ev => { ev.preventDefault(); durum.motor = k; panelKur(); guncelle(); });
  nav.appendChild(e);
}
const dlYaz = (dl, satirlar) => { dl.replaceChildren(); for (const [a, b, etk] of satirlar) { const dt = document.createElement('dt'); dt.innerHTML = a + (etk ? ` <span class="rm-etk" data-tur="${etk}">${etk === 'kaynak' ? 'kaynaklı' : 'varsayım'}</span>` : ''); dl.append(dt, Object.assign(document.createElement('dd'), { textContent: b })); } };
function panelKur() {
  for (const a of nav.children) a.setAttribute('aria-current', a.dataset.k === durum.motor ? 'page' : 'false');
  $('#rm-ust-yazi').textContent = 'yalnız şematik · ideal çevrim · ölçekli değil';
  $('#rm-baslik').textContent = durum.motor === 'onsogutmali' ? 'Ön soğutmalı birleşik çevrim' : H.AILELER[durum.motor].ad;
  $('#rm-alt-baslik').textContent = '';   // özet panelde (#rm-p-ozet) bir kez; görselin üstünde yinelenmez $('#rm-p-ad').textContent = H.AILELER[durum.motor].ad; $('#rm-p-ozet').textContent = OZET[durum.motor];
  const vy = $('#rm-varyant'); vy.hidden = durum.motor !== 'onsogutmali'; vy.replaceChildren(Object.assign(document.createElement('legend'), { textContent: 'Çekirdek karışımı' }));
  if (!vy.hidden) for (const [v, ad] of [[1, 'Stokiyometrik φ = 1'], [2, 'Zengin φ = 2'], [3, 'Zengin φ = 3']]) {
    const lab = document.createElement('label'), inp = Object.assign(document.createElement('input'), { type: 'radio', name: 'fi', value: v, checked: durum.fi === v });
    inp.addEventListener('change', () => { durum.fi = v; harita = null; guncelle(); }); lab.append(inp, document.createTextNode(ad)); vy.appendChild(lab);
  }
  $('#rm-p-kaynak').innerHTML = `${KAYNAK_METIN[durum.motor]} ${KAYNAK_METIN.ortak}`;
  const V = H.VARSAYIM, vars = { onsogutmali: [['Kompresör izantropik verimi', ondalik(V.etaK, 2), 'varsayim'], ['H₂ özgül ısısı (sabit)', `${ondalik(V.cpH2 / 1e3, 1)} kJ/kgK`, 'varsayim'], ['H₂ ısı değiştirici çıkışı (üst sınır)', `${V.TH2cikisMax} K`, 'varsayim'], ['Ön soğutucu çıkışı', `${S.onSogutucuCikisC} °C`, 'kaynak'], ['Kompresör çıkış basıncı', `${S.kompresorAtm} atm`, 'kaynak'], ['Kip geçişi', `Mach ${ondalik(S.gecisMach, 2)} · ${ondalik(S.gecisIrtifaKm, 1)} km`, 'kaynak']],
    turbojet: [['Kompresör basınç oranı', String(V.turbojetPi), 'varsayim'], ['Türbin giriş sıcaklığı Tt4', `${V.turbojetTt4} K`, 'varsayim']], ramjet: [['Yanma sonu sınırı Tt4', `${V.ramjetTt4} K`, 'varsayim'], ['Rampa açıları', `${V.rampaAcilari.join('° + ')}°`, 'varsayim']],
    scramjet: [['Yanma odası girişi T3 üst sınırı', `${V.scramT3max} K`, 'varsayim'], ['Çalışma eşiği', 'Mach ≥ 4', 'varsayim'], ['Eşdeğerlik oranı', '1,00', 'varsayim']], roket: [['Vakum Isp (RS-25)', `${ondalik(H.KAYNAK.rs25.IspVak, 1)} s`, 'kaynak'], ['Deniz seviyesi Isp (RS-25)', `${H.KAYNAK.rs25.IspDeniz} s`, 'kaynak']] }[durum.motor];
  dlYaz($('#rm-p-vars'), [...vars, ['Özgül ısılar oranı γ (hava)', '1,4', 'varsayim'], ['Uçuş koridoru dinamik basıncı', `${ondalik(H.KORIDOR_Q / 1e3, 1)} kPa`]]);
}

/* Mach–Isp haritası: koridor boyunca beş ailenin ideal Isp eğrisi; seçili aile tek vurgu, ötekiler gri bağlam;
   doğrudan etiket (lejant kutusu yok). */
let harita = null, haritaOlcek = null;
const ETIKET_YERI = { turbojet: [1.0, -9, 'start'], ramjet: [6.5, -8, 'start'], scramjet: [9.6, -9, 'middle'], onsogutmali: [5.14, 4, 'start', 7], roket: [10.4, -8, 'middle'] };
function haritaCiz() {
  const sv = $('#rm-harita'); sv.replaceChildren();
  harita ??= H.ispHaritasi({ n: 241, fi: durum.fi });
  const W = 392, Hh = 290, sol = 46, sag = 14, ust = 30, alt = 46, ymax = 13000;
  sv.setAttribute('viewBox', `0 0 ${W} ${Hh}`);
  const X = M => sol + M / 12 * (W - sol - sag), Y = v => Hh - alt - v / ymax * (Hh - alt - ust);
  for (let v = 0; v <= ymax; v += 2000) { sv.append(el('line', { x1: sol, y1: Y(v), x2: W - sag, y2: Y(v), class: 'izgara' })); sv.append(el('text', { x: sol - 6, y: Y(v) + 4, 'text-anchor': 'end' }, String(v))); }
  for (let m = 0; m <= 12; m += 2) sv.append(el('text', { x: X(m), y: Hh - alt + 16, 'text-anchor': 'middle' }, String(m)));
  sv.append(el('line', { x1: sol, y1: Hh - alt, x2: W - sag, y2: Hh - alt, class: 'eksen' }));
  sv.append(el('text', { x: 4, y: 12 }, 'İdeal özgül itki Isp (s)')); sv.append(el('text', { x: (sol + W - sag) / 2, y: Hh - 6, 'text-anchor': 'middle' }, 'Uçuş Mach sayısı (koridor boyunca)'));
  /* kaynaklı işaretler: SABRE kip geçişi ve yayımlanmış hava kipi Isp'si */
  sv.append(el('line', { x1: X(S.gecisMach), y1: ust, x2: X(S.gecisMach), y2: Hh - alt, class: 'kaynak-cizgi' }));
  sv.append(el('line', { x1: X(0), y1: Y(S.IspHava), x2: X(0.9), y2: Y(S.IspHava), class: 'kaynak-cizgi' }));
  const yol = dizi => { const segs = []; let c = []; for (const p of dizi) { if (p.Isp != null && p.Isp <= ymax * 1.05) c.push(`${X(p.M).toFixed(1)},${Y(Math.min(ymax, p.Isp)).toFixed(1)}`); else if (c.length) { segs.push(c); c = []; } } if (c.length) segs.push(c); return segs; };
  const sira = [...Object.keys(H.AILELER).filter(k => k !== durum.motor), durum.motor];
  for (const k of sira) for (const sgm of yol(harita[k])) if (sgm.length > 1) sv.append(el('polyline', { points: sgm.join(' '), class: k === durum.motor ? 'veri' : 'baglam' }));
  for (const k of sira) {
    const [M, dy, anc, dx = 0] = ETIKET_YERI[k], p = harita[k].reduce((b, c) => c.Isp != null && Math.abs(c.M - M) < Math.abs(b.M - M) ? c : b, harita[k].find(c => c.Isp != null));
    if (p) sv.append(el('text', { x: X(p.M) + dx, y: Y(Math.min(ymax, p.Isp)) + dy, 'text-anchor': anc, class: k === durum.motor ? 'vurgu' : '', fill: k === durum.motor ? RENK.oks : '' }, H.AILELER[k].kisa));
  }
  sv.append(el('g', { id: 'harita-imlec' }));
  haritaOlcek = { X, Y, y0: ust, y1: Hh - alt, ymax };
  $('#rm-harita-not').textContent = `Mavi: seçili aile; gri: öteki aileler. Sarı kesik çizgiler kaynaklı SABRE değerleri: kip geçişi Mach ${ondalik(S.gecisMach, 2)} ve yayımlanmış hava kipi Isp'si ${S.IspHava} s (deniz seviyesi). Eğriler kayıpsız ideal çevrimdir; hava solumalı motorlarda Isp binlerce saniyedir çünkü oksitleyici taşınmaz: yakılan her kilogram hidrojen için ${Math.round(1 / H.SABIT.fSt)} kg hava dışarıdan gelir.`;
}
function haritaImlec(o) {
  const g = document.getElementById('harita-imlec'); if (!g || !haritaOlcek) return; g.replaceChildren();
  const { X, Y, y0, y1, ymax } = haritaOlcek;
  g.append(el('line', { x1: X(durum.M), y1: y0, x2: X(durum.M), y2: y1, class: 'imlec' }));
  const v = o.Isp ?? (o.kip === 'roket' ? H.roket(durum.h).Isp : null);
  if (v != null) g.append(el('circle', { cx: X(durum.M), cy: Y(Math.min(ymax, v)), r: 4, fill: RENK.murekkep }));
}

function sayilarYaz(o) {
  const d = o.d;
  dlYaz($('#rm-p-ucus'), [
    ['Uçuş Mach sayısı', ondalik(d.M, 2)], ['İrtifa', `${ondalik(d.hKm, 1)} km${durum.koridor ? ' (koridor)' : ''}`], ['Hız', `${Math.round(d.V)} m/s`],
    ['Ortam sıcaklığı · basıncı', `${K_(d.T)} · ${kPa(d.p)}`], ['Dinamik basınç', kPa(d.q)],
    ['Durma sıcaklığı T0 (ideal γ)', K_(d.T0)], ['Durma sıcaklığı (titreşim uyarımlı)', `${K_(d.T0g)} · ${Math.round(d.T0g - 273.15)} °C`],
    ['Durma basıncı p0 (ideal γ)', kPa(d.p0)], ['Giriş geri kazanımı (MIL-E-5008B)', ondalik(o.mil, 3)],
    ['İki eğik + normal şok geri kazanımı', d.M > 1 ? ondalik(o.sok.geri, 3) : '1 (şok yok)'],
  ]);
  const m = [], uy = $('#rm-p-uyari'); let uyari = '';
  if (o.motor === 'onsogutmali') {
    const s = o.os, Mg = H.gecisMachIdeal({ fi: durum.fi });
    m.push(['Kip', o.kip === 'roket' ? 'roket (LOX + LH₂)' : 'hava solumalı']);
    if (o.kip === 'hava') m.push(['Ön soğutucu ısı yükü q', `${Math.round(s.q / 1e3)} kJ/kg hava`], ['Kompresör basınç oranı π', s.pi >= 100 ? String(Math.round(s.pi)) : ondalik(s.pi, 1)], ['Kompresör işi w', `${Math.round(s.w / 1e3)} kJ/kg hava`],
      ['Ön soğutma ısısından en çok iş (tersinir)', `${Math.round(s.wTers / 1e3)} kJ/kg`], ['Ön yakıcı gerekli mi', s.onYakiciGerekli ? `evet · eksik ${Math.round(s.eksikIs / 1e3)} kJ/kg` : 'hayır'],
      ['Soğutmanın istediği H₂ (φ_soğ)', ondalik(s.fiSog, 2)], ['Çalışma eşdeğerlik oranı φ', ondalik(s.fi, 2)], ['Oda sıcaklığı (sabit cp, ayrışmasız)', K_(s.Toda)],
      ['Çıkış hızı', `${Math.round(s.Vc)} m/s`], ['Özgül itki F/ṁ_hava', `${Math.round(s.ozgul)} N·s/kg`], ['İdeal Isp', `${Math.round(s.Isp)} s`]);
    else m.push(['Roket kipi Isp (vakum)', `${S.IspVak} s`, 'kaynak'], ['Geçişteki durma sıcaklığı', K_(H.durma(S.gecisMach, S.gecisIrtifaKm).T0g)]);
    m.push(['Yayımlanmış hava kipi Isp', `${S.IspHava} s`, 'kaynak'], ['İdeal Isp eşitliği (hava = roket)', Mg ? `Mach ${ondalik(Mg, 1)}` : 'yok'], ['Yayımlanmış kip geçişi', `Mach ${ondalik(S.gecisMach, 2)}`, 'kaynak']);
    if (o.kip === 'hava' && s.sogutmaBelirler) uyari = `Bu koşulda soğutma, stokiyometriden ${ondalik(s.fiSog, 1)} kat fazla hidrojen istiyor: fazlası yanmadan odadan geçer ve Isp düşer.`;
  } else if (o.motor === 'turbojet') {
    const t = o.tj;
    if (t) m.push(['Çarpma sıcaklık oranı τr', ondalik(t.tr, 3)], ['Kompresör sıcaklık oranı τc', ondalik(t.tc, 3)], ['Yakıt/hava oranı f', ondalik(t.f, 4)], ['Isıl verim 1 − 1/(τrτc)', ondalik(t.etaIs, 3)], ['Çıkış hızı V9', `${Math.round(t.Vc)} m/s`], ['Özgül itki F/ṁ_hava', `${Math.round(t.ozgul)} N·s/kg`], ['İdeal Isp', `${Math.round(t.Isp)} s`]);
    else { m.push(['Durum', 'çevrim kapanmıyor'], ['Sıkıştırma sonu Tt3', K_(o.d.T0 * H.VARSAYIM.turbojetPi ** (2 / 7))]); uyari = `Sıkıştırma sonu sıcaklığı türbin sınırını (${H.VARSAYIM.turbojetTt4} K) aşıyor: yakıt eklenemez. Bu hızda ramjet ya da ön soğutma gerekir.`; }
  } else if (o.motor === 'ramjet') {
    const r = o.rj;
    if (r && r.Isp > 0) m.push(['Çarpma sıcaklık oranı τr', ondalik(r.tr, 3)], ['Yakıt/hava oranı f', ondalik(r.f, 4)], ['Eşdeğerlik oranı φ', ondalik(r.fi, 2)], ['Isıl verim 1 − 1/τr', ondalik(r.etaIs, 3)], ['Çıkış hızı V9', `${Math.round(r.Vc)} m/s`], ['Özgül itki F/ṁ_hava', `${Math.round(r.ozgul)} N·s/kg`], ['İdeal Isp', `${Math.round(r.Isp)} s`]);
    else { m.push(['Durum', 'itki yok']); uyari = o.d.M > 0.05 ? `Durma sıcaklığı yanma sınırını (${H.VARSAYIM.ramjetTt4} K) aşıyor: ısı eklenemez. Bu hızda yanma sesüstü yapılmalı (scramjet).` : 'Durgun havada çarpma sıkıştırması yok: ramjet itki üretmez, başka bir motorla hızlandırılmalıdır.'; }
  } else if (o.motor === 'scramjet') {
    const s = o.sj;
    if (s) m.push(['Yanma odası girişi T3', K_(s.T3)], ['Yanma odası girişi Mach M3', ondalik(s.M3, 2)], ['Sınırlayan', s.sinir === 'T3max' ? 'T3 üst sınırı' : 'M3 = 1 (sesüstü kalma)'], ['Isıl verim 1 − T0/T3', ondalik(s.etaIs, 3)], ['Çıkış hızı', `${Math.round(s.Vc)} m/s`], ['Özgül itki F/ṁ_hava', `${Math.round(s.ozgul)} N·s/kg`], ['İdeal Isp', `${Math.round(s.Isp)} s`]);
    else { m.push(['Durum', 'çalışmaz (Mach < 4)']); uyari = 'Mach 4 altında giriş, sesüstü yanma için yeterli sıkıştırmayı vermez; eğri Mach ≥ 4 için çizildi.'; }
  } else m.push(['Isp (bu irtifada)', `${ondalik(o.rk.Isp, 1)} s`], ['Ortam basıncı', kPa(o.rk.pa)], ['Oda basıncı (RS-25)', kPa(H.KAYNAK.rs25.pc), 'kaynak'], ['Alan oranı ε (RS-25)', String(H.KAYNAK.rs25.eps), 'kaynak'], ['Taşınan oksitleyici / yakıt (RS-25)', '6,03', 'kaynak']);
  dlYaz($('#rm-p-motor'), m);
  uy.hidden = !uyari; uy.textContent = uyari;
  $('#sahne').setAttribute('aria-label', `${H.AILELER[o.motor].ad}, Mach ${ondalik(d.M, 2)}, ${ondalik(d.hKm, 1)} km. Durma sıcaklığı ${Math.round(d.T0g)} K. ${o.Isp != null ? `İdeal özgül itki ${Math.round(o.Isp)} saniye.` : 'Bu koşulda itki yok.'}`);
}

/* ── denetimler ── */
const machEl = $('#rm-mach'), irtEl = $('#rm-irtifa'), oynat = $('#rm-oynat');
function adresYaz() {
  const u = new URL(location); u.search = ''; u.searchParams.set('motor', durum.motor); u.searchParams.set('M', String(+durum.M.toFixed(2)));
  if (!durum.koridor) u.searchParams.set('h', String(+durum.h.toFixed(1))); if (durum.motor === 'onsogutmali' && durum.fi !== 1) u.searchParams.set('fi', String(durum.fi));
  if (!DISA) history.replaceState(null, '', u);
  $('#rm-yol').textContent = `sunumatik:roket_motor_hava_solumali${u.search}`;
}
function guncelle({ adres = true } = {}) {
  if (durum.koridor) durum.h = H.koridorIrtifa(durum.M);
  machEl.value = durum.M; irtEl.value = durum.h;
  $('#rm-mach-deger').textContent = ondalik(durum.M, 2); $('#rm-irtifa-deger').textContent = `${ondalik(durum.h, 1)} km`;
  const o = hesapla();
  semaCiz(o); if (!harita || haritaCiz.motor !== durum.motor) { haritaCiz(); haritaCiz.motor = durum.motor; }
  haritaImlec(o); sayilarYaz(o);
  if (adres) adresYaz();
}
machEl.addEventListener('input', e => { durum.oynuyor = false; oynatYazi(); durum.M = Number(e.target.value); durum.koridor = true; guncelle(); });
irtEl.addEventListener('input', e => { durum.oynuyor = false; oynatYazi(); durum.h = Number(e.target.value); durum.koridor = false; guncelle(); });
function oynatYazi() { oynat.textContent = durum.oynuyor ? 'Duraklat' : 'Tırmanış'; }
oynat.addEventListener('click', () => {
  /* azaltılmış harekette tırmanış oynatılmaz: doğrudan kip geçiş noktasına (son anlamlı kare) gidilir */
  if (azHareket) { durum.koridor = true; durum.M = durum.M < S.gecisMach ? S.gecisMach : 0; guncelle(); return; }
  durum.oynuyor = !durum.oynuyor; if (durum.oynuyor) { durum.koridor = true; if (durum.M >= 7.95) durum.M = 0; } oynatYazi(); guncelle();
});
$('#rm-dur').addEventListener('click', e => { durum.duraklat = !durum.duraklat; if (durum.duraklat) { durum.oynuyor = false; oynatYazi(); } e.currentTarget.setAttribute('aria-pressed', String(durum.duraklat)); e.currentTarget.textContent = durum.duraklat ? 'Sürdür' : 'Duraklat'; });
addEventListener('keydown', e => {
  if (e.target.closest('input')) return;
  const s = Object.keys(H.AILELER), i = s.indexOf(durum.motor);
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { durum.motor = s[(i + (e.key === 'ArrowRight' ? 1 : s.length - 1)) % s.length]; panelKur(); guncelle(); }
});

/* ── döngü ── */
$('#rm-lejant-serit').style.background = sicaklikDegradesi();
panelKur(); guncelle();
if (DISA) { $('#rm-yol').hidden = false; durum.faz = 0.5; fazUygula(); }
let onceki = performance.now();
function kare(now) {
  const dt = Math.min(0.05, (now - onceki) / 1000); onceki = now;
  if (durum.oynuyor) { durum.M = Math.min(8, durum.M + dt * 8 / 18); if (durum.M >= 8) { durum.oynuyor = false; oynatYazi(); } guncelle({ adres: !durum.oynuyor }); }   // 0 → Mach 8, 18 s
  if (!durum.duraklat) { durum.faz += dt; fazUygula(); }
  requestAnimationFrame(kare);
}
if (!azHareket) requestAnimationFrame(kare);
$('#sahne').removeAttribute('aria-busy');
document.fonts?.ready.then(() => { if (DISA) kok.dataset.export = 'true'; });
if (DISA) setTimeout(() => { kok.dataset.export = 'true'; }, 1200);
