/* lule-arayuz.mjs — bölüm metinleri, panel sayıları, CF–irtifa grafiği, liderli etiketler ve Mach lejantı (DOM; THREE yok).
 * Sayılar lule-model.mjs durum()'dan gelir; burada yalnız yazım (ondalık virgül: roket_motor_ortak/renk.mjs ondalik). */
import { ondalik } from '../roket_motor_ortak/renk.mjs';
import { tagLabel, labelOff } from '../core/label-layout.mjs';
import { REJIM_KISA } from './lule-model.mjs';
import { MACH_HARITASI, machHaritaT } from './lule-akis-gpu.mjs';

const SVGNS = 'http://www.w3.org/2000/svg';
const el = (ad, oz = {}, ic = '') => { const e = document.createElementNS(SVGNS, ad); for (const [k, v] of Object.entries(oz)) e.setAttribute(k, v); if (ic !== '') e.textContent = ic; return e; };
const DER = 180 / Math.PI;

/**
 * Bölümler. h: irtifa kuralı ('uyum' = pe = pa; {oran} = pe/pa hedefi; sayı = km). kamera: dünya koordinatı (motor yatık,
 * akış +X; boğaz başlangıçta). gor: akış katmanlarının ağırlıkları. etiket: [anahtar, ...] (main'deki çapa sözlüğünden).
 * metin(d, b): panel paragrafı — d model durumu, b bağlam (geo, ist özetleri).
 */
export const BOLUMLER = [
  { id: 'sikisma', ad: 'Sıkışma', h: 'uyum', ust: '1 · Yakınsak bölüm', baslik: 'Sıkışma: oda gazı boğaza doğru hızlanır',
    alt: 'Sesaltı akışta kesit daraldıkça hız artar, basınç ve sıcaklık düşer.',
    kamera: { konum: [-0.45, 0.72, 2.35], hedef: [-0.05, 0.17, 0.0] }, gor: { iz: 1, harita: 0.85, ses: 0.35, ayrilma: 0 },
    etiket: ['enjektor', 'odaGaz', 'yakinsak', 'gomlek'],
    metin: (d, b) => `Odada gaz neredeyse durgundur (εc = 3, M ≈ ${ondalik(b.Moda, 2)}): izler kısa ve sıktır. Süreklilik ve momentum birlikte dA/A = (M² − 1)·du/u verir; M < 1 iken kesit daralınca (dA < 0) hız artar. Gazın iç enerjisi kinetik enerjiye döner: boğaza varınca p = ${ondalik(b.pYildiz, 3)}·pc, T = ${ondalik(b.TYildiz, 3)}·T0 (γ = ${ondalik(b.g, 3)}, yakıtın denge değeri). Renk yerel Mach sayısıdır; izantropik akışta aynı renk p/p0 ve T/T0'ı da belirler.` },
  { id: 'bogaz', ad: 'Boğaz', h: 'uyum', ust: '2 · Boğaz', baslik: 'Boğaz: akış tıkanır, M = 1',
    alt: 'Ses hızına yalnız en dar kesitte ulaşılır; debiyi pc, At ve c* belirler.',
    kamera: { konum: [0.42, 0.6, 1.8], hedef: [0.1, 0.16, 0.0] }, gor: { iz: 0.9, harita: 0.9, ses: 1, ayrilma: 0 },
    etiket: ['sesYuzeyi', 'bogazDuvar', 'sesEksen'],
    metin: (d, b) => `dA/A = (M² − 1)·du/u, M = 1'de dA = 0 ister: ses hızı yalnız boğazda olur. Boğaz ses hızındayken aşağı akıştaki basınç değişimi (irtifa) yukarı akışa ulaşamaz; debi tıkanmıştır: ṁ = pc·At / c* = ${ondalik(d.mdot, 1)} kg/s (c* = ${Math.round(d.cYildiz)} m/s, At = ${ondalik(b.At * 1e4, 1)} cm²). Beyaz yüzey M = 1'dir: duvarda boğazdan biraz önce, eksende biraz sonra (eğrilik gösterim; biçim Sauer 1947).` },
  { id: 'genlesme', ad: 'Genleşme', h: 'uyum', ust: '3 · Iraksak çan', baslik: 'Genleşme: süpersonik akış çanda hızlanır',
    alt: 'M > 1 iken kesit genişledikçe hız artar; basınç çıkışa doğru pe’ye düşer.',
    kamera: { konum: [0.05, 1.45, 3.75], hedef: [0.12, 0.2, 0.0] }, gor: { iz: 1, harita: 0.8, ses: 0.5, ayrilma: 0 },
    etiket: ['iraksak', 'tup', 'manifold', 'ggEgzoz'],
    metin: (d, b) => `Süpersonik dalda işaret döner: dA > 0 iken du > 0. Duvar boğazdan hemen sonra θN = ${ondalik(b.thetaN, 1)}° açılır; akış Prandtl–Meyer genleşmesiyle döner. Rao %80 çanı duvarı çıkışta θe = ${ondalik(b.thetaE, 1)}°'ye geri çevirir, akış eksene yakın çıkar. ε = ${b.eps}'te Me = ${ondalik(d.Me, 2)}, pe = ${ondalik(d.pe / 1e3, 1)} kPa, çıkış hızı ≈ ${Math.round(d.ue)} m/s: izler uzar ve seyrelir (yoğunluk odanın ${ondalik(b.rhoCikis * 100, 1)} %'si).` },
  { id: 'eksik', ad: 'Eksik genleşme', h: { oran: 3 }, ust: '4 · Eksik genleşme (pe > pa)', baslik: 'Eksik genleşme: plüm şişer',
    alt: 'Yüksek irtifada çıkış basıncı ortamdan büyüktür; jet dudakta dışa açılır.',
    kamera: { konum: [7.0, 3.4, 25.5], hedef: [9.4, -0.3, 0.0] }, gor: { iz: 0.85, harita: 0, ses: 0.3, ayrilma: 0 },
    etiket: ['yelpaze', 'fici', 'machDiski', 'hucre'],
    metin: (d) => `pe/pa = ${ondalik(d.peOran, 1)}: jet dudakta Prandtl–Meyer yelpazesiyle ortam basıncına genleşir, sınır δ = ν(Mj) − ν(Me) = ${ondalik(d.sinirAci * DER, 1)}° dışa döner. Yelpazenin dalgaları jet sınırından basınç dalgası olarak yansır, birleşip fıçı şokunu kurar. Fıçının içinde gaz disk önüne dek genleşip soğur (koyu çekirdek): ${d.machDiski?.M1 ? `M1 ≈ ${ondalik(d.machDiski.M1, 1)}, ` : ''}eksende dik Mach diski xM = 0,67·D*·√(p0/pa) = ${d.machDiski ? ondalik(d.machDiski.x, 1) : '–'} m, çapı ${d.machDiski ? ondalik(2 * d.machDiski.r, 1) : '–'} m (Ashkenas & Sherman; Addy — ses hızlı lüle bağıntıları, burada yaklaşık). Disk arkasında gaz neredeyse oda sıcaklığına döner ve parlar. Bu irtifada daha büyük ε daha çok itki verirdi.` },
  { id: 'uyumlu', ad: 'Uyumlu', h: 'uyum', ust: '5 · Uyumlu genleşme (pe = pa)', baslik: 'Uyumlu genleşme: jet sınırı paralel',
    alt: 'Bu lülenin tasarım irtifasında pe = pa; basınç terimi sıfır, şok hücreleri en zayıf.',
    kamera: { konum: [-1.9, 1.4, 5.3], hedef: [2.0, 0.05, 0.0] }, gor: { iz: 0.85, harita: 0, ses: 0.3, ayrilma: 0 },
    etiket: ['paralel', 'hucre'],
    metin: (d, b) => `h ≈ ${ondalik(b.hUyum, 1)} km'de pe = pa: CF = CFmomentum + (pe − pa)·ε/pc ifadesinde ikinci terim sıfırdır ve bu ε için CF en büyüktür (dCF/dε = 0). Jet sınırında basınç sıçraması olmadığından dalga sistemi zayıftır; ilk hücre Pack boyunda (L1 = 1,306·Dj·√(Mj² − 1) = ${ondalik(d.yapi?.L1 ?? d.Ls, 1)} m), ölçülen ortalama 1,1·Dj·√(Mj² − 1) = ${ondalik(d.yapi?.Lort ?? d.Ls, 1)} m (Norum & Seiner); hücreler yalnız iz düzeyinde kalır.` },
  { id: 'asiri', ad: 'Aşırı genleşme', h: { oran: 0.5 }, ust: '6 · Aşırı genleşme (pe < pa)', baslik: 'Aşırı genleşme: plüm büzülür, elmaslar dizilir',
    alt: 'Ortam basıncı çıkış basıncından büyük; dudaktan çıkan eğik şoklar jeti içe döndürür.',
    kamera: { konum: [-0.6, 1.7, 8.6], hedef: [3.6, 0.05, 0.0] }, gor: { iz: 0.85, harita: 0, ses: 0.3, ayrilma: 0 },
    etiket: ['dudakSoku', 'elmas', 'machYansima'],
    metin: (d) => `pe/pa = ${ondalik(d.peOran, 2)}: sınırdaki basınç farkını dudaktan çıkan eğik şok karşılar. p2/p1 = pa/pe için θ–β–M bağıntısı β = ${d.yapi?.beta ? ondalik(d.yapi.beta * DER, 1) : '–'}° verir; jet θ = ${d.yapi?.theta ? ondalik(d.yapi.theta * DER, 1) : ondalik(-d.sinirAci * DER, 1)}° içe döner ve düz şok eksene ${d.yapi?.xEksen ? ondalik(d.yapi.xEksen, 2) : '–'} m'de varır. Eksenel simetride düzgün yansıma olamaz: küçük bir Mach diski oluşur (konum türetilmiş, çap gösterim). Şok arkasında gaz sıkışıp ısınır, elmaslar parlar; ilk hücre L1 = ${ondalik(d.yapi?.L1 ?? d.Ls, 2)} m (Pack), hücreler akış aşağı kısalır (ortalama ${ondalik(d.yapi?.Lort ?? d.Ls, 2)} m, Norum & Seiner). pe/pa > 0,4 kaldıkça akış duvara bağlıdır (Summerfield).` },
  { id: 'ayrilma', ad: 'Ayrılma', h: 0, ust: '7 · Akış ayrılması', baslik: 'Ayrılma: aşırı genleşmiş çan duvardan kopar',
    alt: 'Deniz seviyesinde duvar basıncı 0,4·pa’nın altına iner; sınır tabaka ayrılır, dudaktan hava içeri çekilir.',
    kamera: { konum: [1.0, 1.1, 2.95], hedef: [0.6, 0.2, 0.0] }, gor: { iz: 0.9, harita: 0.75, ses: 0.25, ayrilma: 1 },
    etiket: ['ayrilmaHalka', 'schmucker', 'geriAkis'],
    metin: (d) => d.ayrilma
      ? `Duvar basıncı ortamın ~%40'ına düşünce ters basınç gradyanı sınır tabakayı koparır (Summerfield, NASA SP-8120). Parlak halka ayrılma kesitidir (ε = ${ondalik(d.ayrilma.eps, 1)}); çekirdek jet ayrılma şokuyla ${ondalik(Math.abs(d.ayrilma.sokDonme ?? 0) * DER, 0)}° döner ve duvardan uzaklaşır. Arada ortam basıncında bir geri akış bölgesi kalır: dudaktan çekilen hava duvar boyunca ayrılma noktasına akar (gri izler). ${d.schmucker ? `Kesik halka Schmucker ölçütü (ε = ${ondalik(d.schmucker.eps, 1)}).` : "Daha az tutucu Schmucker ölçütüne göre akış bu γ'da çıkışa kadar bağlı kalır; iki ölçüt arasındaki fark ayrılma konumunun belirsizliğidir."} Ayrılma çizgisi çevre boyunca salınır: yan yük kaynağı (salınım gösterim).`
      : 'Bu ε ve irtifada duvar basıncı 0,4·pa’nın üstünde kalıyor: akış bağlı. Ayrılmayı görmek için irtifayı düşürün ya da ε’u büyütün.' },
];

/** Panel: başlık, metin, sayı listeleri. Döner: guncelle(d, b, bolum). */
export function panelKur() {
  const $ = (s) => document.getElementById(s);
  const sat = (dl, ad, id) => { const dt = document.createElement('dt'); dt.textContent = ad; const dd = document.createElement('dd'); dd.id = id; dl.append(dt, dd); return dd; };
  const o = $('la-sayi-ortam'), j = $('la-sayi-jet'), it = $('la-sayi-itki');
  const D = {
    h: sat(o, 'İrtifa h', 'la-d-h'), pa: sat(o, 'Ortam basıncı pa', 'la-d-pa'), pe: sat(o, 'Çıkış basıncı pe', 'la-d-pe'), oran: sat(o, 'pe / pa', 'la-d-oran'), rejim: sat(o, 'Rejim', 'la-d-rejim'),
    Me: sat(j, 'Çıkış Mach sayısı Me', 'la-d-me'), Te: sat(j, 'Çıkış sıcaklığı Te', 'la-d-te'), Mj: sat(j, 'Tam genleşmiş jet Mj', 'la-d-mj'),
    dudak: sat(j, 'Dudak: şok β / sınır δ', 'la-d-dudak'), Ls: sat(j, 'Hücre L1 · ortalama', 'la-d-ls'), md: sat(j, 'Mach diski x · çap', 'la-d-md'),
    mdot: sat(it, 'Debi ṁ = pc·At/c*', 'la-d-mdot'), CF: sat(it, 'İtki katsayısı CF', 'la-d-cf'), F: sat(it, 'İtki F = CF·pc·At', 'la-d-f'), ayr: sat(it, 'Ayrılma kesiti ε', 'la-d-ayr'),
  };
  let son = '';
  return function guncelle(d, b, bolum) {
    const baslik = $('la-p-baslik'), metin = $('la-p-metin');
    if (baslik.textContent !== bolum.ad) baslik.textContent = bolum.ad;
    const m = bolum.metin(d, b); if (m !== son) { metin.textContent = m; son = m; }
    D.h.textContent = `${ondalik(d.h, 1)} km`;
    D.pa.textContent = d.pa >= 1000 ? `${ondalik(d.pa / 1e3, 1)} kPa` : `${Math.round(d.pa)} Pa`;
    D.pe.textContent = `${ondalik(d.pe / 1e3, 1)} kPa`;
    D.oran.textContent = Number.isFinite(d.peOran) ? ondalik(d.peOran, d.peOran < 10 ? 2 : 0) : '∞';
    D.rejim.textContent = REJIM_KISA[d.tur] ?? d.rejim;
    D.Me.textContent = ondalik(d.Me, 2);
    D.Mj.textContent = d.Mj ? ondalik(d.Mj, 2) : '–';
    const y = d.yapi ?? {}, L1 = y.L1 ?? d.Ls;
    D.Te.textContent = y.Te ? `${Math.round(y.Te)} K (γ ${ondalik(d.g, 3)})` : '–';
    D.dudak.textContent = y.beta ? `β ${ondalik(y.beta * DER, 1)}°` : y.delta != null && d.tur !== 'vakum' ? `δ ${ondalik(y.delta * DER, 1)}°` : d.tur === 'vakum' ? `δ ${ondalik(d.sinirAci * DER, 0)}°` : '–';
    D.Ls.textContent = L1 ? `${ondalik(L1, L1 < 10 ? 2 : 0)} · ${ondalik(y.Lort ?? L1, L1 < 10 ? 2 : 0)} m` : '–';
    D.md.textContent = d.machDiski ? `${ondalik(d.machDiski.x, 1)} · ${ondalik(2 * d.machDiski.r, 1)} m` : y.xY ? `${ondalik(y.xY, 2)} m · gösterim` : 'yok';
    D.mdot.textContent = `${ondalik(d.mdot, 1)} kg/s`;
    D.CF.textContent = d.ayrik ? `${ondalik(d.CF, 3)} (bağlı ${ondalik(d.CFbagli, 3)})` : ondalik(d.CF, 3);
    D.F.textContent = `${ondalik(d.F / 1e3, 0)} kN`;
    D.ayr.textContent = d.ayrilma ? `${ondalik(d.ayrilma.eps, 1)} (Summerfield)` : 'yok (bağlı akış)';
  };
}

/** CF – irtifa grafiği (satır içi SVG; datawiz: doğrudan etiket, ≥ 12 px, eksen adı birimli, gökkuşağı yok). */
export function grafikKur(svg) {
  const W = 312, H = 196, m = { l: 44, r: 14, t: 22, b: 36 };
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  let egri = null, ox = null, oy = null, isaret = null, yazi = null;
  const sx = (h) => m.l + (W - m.l - m.r) * h / 80;
  return {
    ciz(veri, hUyum) {
      svg.replaceChildren();
      const lo = Math.floor(Math.min(...veri.map((v) => Math.min(v.CF, v.CFbagli))) * 10) / 10, hi = Math.ceil(Math.max(...veri.map((v) => v.CF)) * 10) / 10;
      const sy = (c) => H - m.b - (H - m.t - m.b) * (c - lo) / (hi - lo); ox = sx; oy = sy;
      const g = el('g', { 'font-size': '12', fill: 'var(--r3-soluk)', 'font-family': 'var(--r3-mono)' });
      const adim = hi - lo > 0.6 ? 0.2 : 0.1;
      for (let c = lo; c <= hi + 1e-9; c += adim) {
        g.append(el('line', { x1: m.l, x2: W - m.r, y1: sy(c), y2: sy(c), stroke: 'var(--r3-cizgi)' }));
        g.append(el('text', { x: m.l - 6, y: sy(c) + 4, 'text-anchor': 'end' }, ondalik(c, 1)));
      }
      for (const h of [0, 20, 40, 60, 80]) g.append(el('text', { x: sx(h), y: H - m.b + 16, 'text-anchor': 'middle' }, String(h)));
      g.append(el('text', { x: (m.l + W - m.r) / 2, y: H - 4, 'text-anchor': 'middle' }, 'İrtifa (km)'));
      g.append(el('text', { x: 4, y: 12 }, 'CF (–)'));
      /* uyum irtifası */
      g.append(el('line', { x1: sx(hUyum), x2: sx(hUyum), y1: m.t, y2: H - m.b, stroke: 'var(--r3-soluk)', 'stroke-dasharray': '2 3' }));
      // pe = pa yazısı çizginin sağında, alttan ikinci bantta: eğri platosu üstte kaldığından yazıdan çizgi geçmez.
      g.append(el('text', { x: sx(hUyum) + 6, y: sy(lo + adim * (veri.filter((v) => v.ayrik).length > 2 ? 1.5 : 0.5)) + 4 }, 'pe = pa'));
      const yol = (k) => veri.map((v, i) => `${i ? 'L' : 'M'}${sx(v.h).toFixed(1)},${sy(v[k]).toFixed(1)}`).join('');
      g.append(el('path', { d: yol('CFbagli'), fill: 'none', stroke: 'var(--r3-soluk)', 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }));
      egri = el('path', { d: yol('CF'), fill: 'none', stroke: 'var(--r3-murekkep)', 'stroke-width': 2 });
      g.append(egri);
      const sag = veri.at(-1);
      g.append(el('text', { x: W - m.r, y: sy(sag.CF) + 16, 'text-anchor': 'end', fill: 'var(--r3-murekkep)' }, 'ayrılmalı'));
      const ayr = veri.filter((v) => v.ayrik);
      if (ayr.length > 2) {
        // Etiket pe = pa çizgisinin sağında, alt satırda: çizgi ya da eğri yazının içinden geçmez (göz kontrolü 2026-12-04).
        g.append(el('text', { x: sx(hUyum) + 6, y: sy(lo + adim / 2) + 4, fill: 'var(--r3-soluk)' }, '← ayrılma yok sayılsa'));
      }
      /* seçili irtifa: eğri üstünde nokta; değer sabit yerde (sağ üst), eğri etiketleriyle çakışmaz */
      isaret = el('circle', { r: 4.5, fill: 'var(--r3-murekkep)' });
      yazi = el('text', { x: W - m.r, y: 12, 'text-anchor': 'end', fill: 'var(--r3-murekkep)' });
      g.append(isaret, yazi);
      svg.append(g);
    },
    isaretle(h, CF) {
      if (!isaret) return;
      const x = ox(Math.min(80, h)), y = oy(CF);
      isaret.setAttribute('cx', x.toFixed(1)); isaret.setAttribute('cy', y.toFixed(1));
      yazi.textContent = `● ${ondalik(h, 1)} km · CF ${ondalik(CF, 3)}`;
    },
  };
}

/** Mach lejantı: coolwarm (ters) degrade, log M, merkez M = 1. */
export function lejantKur(kap) {
  const bar = kap.querySelector('.la-lejant-bar'), tik = kap.querySelector('.la-lejant-tik');
  bar.style.background = `linear-gradient(90deg, ${MACH_HARITASI.map((h, i) => `${h} ${(i * 10).toFixed(0)}%`).join(', ')})`;
  tik.replaceChildren();
  for (const M of [0.25, 0.5, 1, 2, 4]) {
    const li = document.createElement('li'); li.textContent = M === 1 ? '1 (ses)' : ondalik(M, M < 1 ? 2 : 0);
    li.style.left = `${(machHaritaT(M) * 100).toFixed(1)}%`; tik.append(li);
  }
}

/**
 * Liderli etiketler: çapanın ekran konumuna göre tercih edilen öteleme (dx, dy) ile yerleşir; çakışmalar ve başlık / lejant
 * dikdörtgenleriyle kesişme dikey itmeyle çözülür. Lider: SVG çizgisi (viewBox tuval boyutuyla eşlenir → mobile.css
 * 'svg height:auto' kuralında da oran korunur).
 */
export function etiketKatmani(ul, svg) {
  const dugum = new Map();
  return function yerlestir(maddeler, W, H, engeller = []) {
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const var_ = new Set(), liste = [];
    let sira = 0;
    for (const m of maddeler) {
      const si = sira++;
      if (!(m.x > 8 && m.x < W - 8 && m.y > 8 && m.y < H - 8)) continue;
      let d = dugum.get(m.k);
      if (!d) {
        d = { li: document.createElement('li'), cizgi: el('polyline'), nokta: el('circle', { r: 2.5 }), metin: '' };
        d.li.className = 'r3-etiket'; tagLabel(d.li, m.oncelik ?? (si < 3 ? 1 : 2)); ul.append(d.li); svg.append(d.cizgi, d.nokta); dugum.set(m.k, d);
      }
      if (labelOff(d.li)) { d.cizgi.style.display = d.nokta.style.display = 'none'; var_.add(m.k); continue; }   // hidden by the Labels control: no slot
      d.cizgi.style.display = d.nokta.style.display = '';
      const metin = `${m.ad}\u0001${m.alt ?? ''}`;
      if (d.metin !== metin) {
        d.li.replaceChildren(Object.assign(document.createElement('b'), { textContent: m.ad }));
        if (m.alt) d.li.append(Object.assign(document.createElement('span'), { textContent: m.alt }));
        d.metin = metin;
      }
      var_.add(m.k);
      const w = d.li.offsetWidth || 160, h = d.li.offsetHeight || 36;
      let x = m.x + m.dx - (m.dx < 0 ? w : m.dx === 0 ? w / 2 : 0), y = m.y + m.dy - (m.dy < 0 ? h : 0);
      x = Math.max(12, Math.min(W - w - 12, x)); y = Math.max(12, Math.min(H - h - 12, y));
      liste.push({ m, d, x, y, w, h, yon: m.dy < 0 ? -1 : 1 });
    }
    for (const [k, d] of dugum) if (!var_.has(k)) { d.li.remove(); d.cizgi.remove(); d.nokta.remove(); dugum.delete(k); }
    const kesis = (a, b) => a.x < b.x + b.w + 10 && b.x < a.x + a.w + 10 && a.y < b.y + b.h + 8 && b.y < a.y + a.h + 8;
    for (let tur = 0; tur < 24; tur++) {
      let degisti = false;
      for (let i = 0; i < liste.length; i++) {
        const a = liste[i];
        for (const e of engeller) if (kesis(a, e)) {
          // Engelden kaçış: önce dikey (etiketin yönüne göre), sığmazsa öbür dikey, o da sığmazsa engelin sağına.
          const ust = e.y - a.h - 10, alt = e.y + e.h + 10, sigar = (y) => y >= 12 && y <= H - a.h - 12;
          const sira = a.yon < 0 && e.y > a.y ? [ust, alt] : [alt, ust];
          const y = sira.find(sigar);
          if (y !== undefined) a.y = y; else a.x = Math.min(W - a.w - 12, e.x + e.w + 12);
          degisti = true;
        }
        for (let j = 0; j < i; j++) if (kesis(a, liste[j])) { const b = liste[j]; a.y = a.yon < 0 ? b.y - a.h - 10 : b.y + b.h + 10; degisti = true; }
        a.y = Math.max(12, Math.min(H - a.h - 12, a.y));
      }
      if (!degisti) break;
    }
    for (const e of liste) {
      const { d, m } = e;
      d.li.style.transform = `translate(${Math.round(e.x)}px, ${Math.round(e.y)}px)`;
      const bx = Math.max(e.x, Math.min(e.x + e.w, m.x)), by = m.y < e.y ? e.y - 4 : m.y > e.y + e.h ? e.y + e.h + 4 : e.y + e.h / 2;
      d.cizgi.setAttribute('points', `${m.x.toFixed(1)},${m.y.toFixed(1)} ${bx.toFixed(1)},${by.toFixed(1)}`);
      d.nokta.setAttribute('cx', m.x.toFixed(1)); d.nokta.setAttribute('cy', m.y.toFixed(1));
    }
  };
}
