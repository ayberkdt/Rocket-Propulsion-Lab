/* ry-sayfa.mjs — roket_yakit_* sayfalarının ortak düzenleyicisi (low_thrust_transfer/lt-sayfa.mjs düzeninden
   genelleştirildi): iki düzeyli gezinti (bölüm ≤ 7, sahne ≤ 5; birleşik sayfada üstte bir kısım satırı daha, KISIMLAR),
   panel (Denetim / Görselde / Ölçüler / Ayrıntı ve
   kaynak), sahne içi lejant ve ①②③ işaretleri (core/isaretci.mjs okCanvas), tek zaman kaynağı
   (core/ml-studyo.mjs zamanlayici). Sahne modülü tembel yüklenir.

   kur({ BOLUMLER, sahneModulu: () => import('./x-sahneler.mjs'), kas: 'Yakıt atlası', anahtar: 'ry' })
   Birleşik sayfa (2026-11-16: sekiz roket yakıtı sayfası ikiye indi): her bölüm kendi modülünü ve kimlik önekini
   taşıyabilir — { id, ad, modul: () => import('../roket_yakit_tek_yakit/tek-sahneler.mjs'), onek: 'tek', sahneler }.
   URL kimliği `${onek}-${id}` olur (iki modülde aynı ad, ör. "tank", çakışmaz); modüle önceki yerel kimlik gider.
   Bölüm (modül) değişince bağlantı yalnız dil'i taşır: bir modülün ?x= / ?of= ayarı ötekine sızmaz.
   Sahne sözleşmesi: sahneYap(id, B) → { anaFikir, ozet, buyukAd, olculer, olcuGorunur, isaretler, yontem, kaynak,
   denetim(el), denetimBaslik, sec(), ciz(t, {sabit, durdu}), sifirla(), birak() }.

   URL: ?sahne=<id> · ?t=<sn> sabit kare (deterministik) · ?export=1 yalnız başlık + sahne
   Klavye: ←/→ sahne, Boşluk oynat/duraklat. */

import { zamanlayici } from '../core/ml-studyo.mjs';
import { okCanvas } from '../core/isaretci.mjs';

/** Görüntülenen sayı: Türkçe ondalık virgül, gerçek eksi. */
export const sayi = (v, b = 2) => (Number.isFinite(v) ? v.toFixed(b).replace('-', '−').replace('.', ',') : '—');
export const binlik = (v) => (Number.isFinite(v) ? Math.round(v).toLocaleString('tr-TR').replace(/\./g, '\u00a0') : '—');

export async function kur({ BOLUMLER: duz, KISIMLAR, sahneModulu, kas, anahtar = 'ry', takma = {} }) {   // takma: eski ?sahne= → yeni kimlik
  /* KISIMLAR (birleşik sayfa): [{ id, ad, onek, modul, bolumler: [{ id, ad, sahneler }] }] — üç düzey. Kısım satırı
     #kisimNav'da, kısmın bölüm/sahne şeridi eski sayfadaki gibi #bolumNav/#sahneNav'da. İçeride bölümler düzleşir. */
  const BOLUMLER = KISIMLAR
    ? KISIMLAR.flatMap((k) => k.bolumler.map((b, i) => ({ ...b, id: `${k.id}.${b.id}`, kisim: k, kNo: i + 1, onek: k.onek, modul: k.modul })))
    : duz.map((b, i) => ({ ...b, kNo: i + 1 }));
  const tamId = (b, id) => (b.onek ? `${b.onek}-${id}` : id);
  const SIRA = BOLUMLER.flatMap((b) => b.sahneler.map((s) => tamId(b, s[0])));
  const BILGI = Object.fromEntries(BOLUMLER.flatMap((b) => b.sahneler.map(([yerel, ad], j) => { const id = tamId(b, yerel); return [id, { id, yerel, ad, bolum: b, kisim: b.kisim ?? null, bNo: b.kNo, sNo: j + 1, modul: b.modul ?? sahneModulu }]; })));
  if (SIRA.length !== new Set(SIRA).size) throw new Error(`Sahne kimlikleri çakışıyor: ${SIRA.filter((s, i) => SIRA.indexOf(s) !== i).join(', ')} (bölüme onek verin)`);
  const q = new URLSearchParams(location.search);
  const disa = q.get('export') === '1';                 // yerleşim <head>'de data-disa ile kurulur; data-export ilk kare çizilince
  const azalt = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (id) => document.getElementById(id);
  const el = { sahne: $('sahne'), duzlem: $('duzlem'), gl: $('gl'), isaret: $('isaret'), lejant: $('lejant'), altyazi: $('altyazi'), hazirlik: $('hazirlik'), denetim: $('denetim'), denetimKutu: $('denetimKutu'), denetimBaslik: $('denetimBaslik') };

  /* ───────────── panel yardımcıları ───────────── */
  const yazilan = new Map();
  const yaz = (e, s) => { if (e && yazilan.get(e) !== s) { e.textContent = s; yazilan.set(e, s); } };
  let olcuDd = {};
  /* kademeli açıklama: ilk 3 ölçü (sahnenin kilit sayıları) açıkta, kalanı "Diğer ölçüler" altında katlı */
  function olculer(liste, gorunur = 3) {
    const olcuEl = $('olcu'), ekEl = $('olcuEk'); olcuEl.innerHTML = ''; ekEl.innerHTML = ''; olcuDd = {};
    liste.forEach(([k, ad, vurgu], i) => {
      const d = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = ad; if (vurgu) dd.className = 'vurgu'; dd.textContent = '—'; d.append(dt, dd); (i < gorunur ? olcuEl : ekEl).append(d); olcuDd[k] = dd;
    });
    $('olcuEkKutu').hidden = liste.length <= gorunur;
  }
  const lejantIc = $('lejantIc');
  el.lejant.addEventListener('toggle', () => kareCiz());
  function lejantKur(baslik, satirlar) {
    el.lejant.hidden = !satirlar.length;
    if (satirlar.length) $('lejantBaslik').textContent = baslik || 'Nasıl okunur';
    lejantIc.innerHTML = satirlar.map(([sinif, metin, stil]) => `<div class="ry-lejant-satir"><i class="ry-ornek ${sinif}"${stil ? ` style="${stil}"` : ''}></i><span>${metin}</span></div>`).join('');
  }
  function isaretListesi(liste) {
    $('isaretler').innerHTML = liste.map((m) => `<li><details><summary><span aria-hidden="true">${m.no}</span><b>${m.baslik}</b></summary><p>${m.metin}</p></details></li>`).join('');
  }
  /* denetim bütçesi: üst banttaki düğmelerle birlikte açıkta en çok 5 eylem (Hick); sığmayanlar "Daha fazla ayar" */
  const EYLEM = 'button, input, select';
  function denetimKatla(baslik) {
    const ek = $('denetimEk'), kutu = $('dahaKutu');
    let butce = 5 - [...document.querySelectorAll('.mls-eylemler button')].filter((b) => !b.hidden).length;
    for (const c of [...el.denetim.children]) {
      const n = c.querySelectorAll(EYLEM).length + (c.matches(EYLEM) ? 1 : 0);
      if (ek.childElementCount || n > butce || c.dataset.katla === '1') ek.append(c); else butce -= n;
    }
    const bos = !el.denetim.childElementCount;
    kutu.hidden = !ek.childElementCount; kutu.open = false;
    el.denetimBaslik.hidden = bos;
    kutu.querySelector('summary').textContent = bos ? baslik : 'Daha fazla ayar';
  }

  /* ───────────── işaret katmanı ───────────── */
  const ic = el.isaret.getContext('2d');
  let W = 2, Hh = 2, dpr = 1;
  function boyut() {
    const r = el.sahne.getBoundingClientRect();
    W = Math.max(2, r.width); Hh = Math.max(2, r.height); dpr = Math.min(devicePixelRatio || 1, 2);
    for (const c of [el.isaret, el.duzlem, el.gl]) if (c) { c.width = Math.round(W * dpr); c.height = Math.round(Hh * dpr); }
  }
  new ResizeObserver(() => { boyut(); etkin?.boyut?.(); kareCiz(); }).observe(el.sahne);
  const engeller = () => {
    const r0 = el.sahne.getBoundingClientRect(), out = [];
    for (const e of [el.lejant, el.altyazi]) { if (!e.childElementCount && !e.textContent) continue; if (e.hidden) continue; const r = e.getBoundingClientRect(); if (r.width) out.push({ x: r.left - r0.left - 6, y: r.top - r0.top - 6, w: r.width + 12, h: r.height + 12 }); }
    return out;
  };
  /** liste: [{ no, metin, capa: [x, y] (px), yer: [dx, dy] }]. Etiket engelle çakışmayan en yakın yere oturur. */
  function isaretCiz(liste, ekEngel = []) {
    ic.setTransform(dpr, 0, 0, dpr, 0, 0);
    const eng = [...engeller(), ...ekEngel], yerlesen = [];
    for (const m of liste) {
      if (!m || !m.capa || !Number.isFinite(m.capa[0]) || !Number.isFinite(m.capa[1])) continue;
      if (m.capa[0] < 4 || m.capa[1] < 4 || m.capa[0] > W - 4 || m.capa[1] > Hh - 4) continue;
      ic.font = '500 13px Inter, "Segoe UI", system-ui, sans-serif';
      const tw = ic.measureText(m.metin).width, bh = 28;
      const cx = m.capa[0] + m.yer[0], cy = m.capa[1] + m.yer[1];
      const kes = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
      const yerBul = (bw) => {
        const aday = [];
        for (let i = -10; i <= 10; i++) for (let j = -4; j <= 4; j++) aday.push([j * 40, i * 18]);
        aday.sort((a, b) => Math.hypot(a[0], a[1] * 1.6) - Math.hypot(b[0], b[1] * 1.6));
        for (const [dx, dy] of aday) {
          const x = Math.max(8, Math.min(W - bw - 8, cx - bw / 2 + dx)), y = Math.max(8, Math.min(Hh - bh - 8, cy - bh / 2 + dy));
          const kutu = { x, y, w: bw, h: bh };
          if (![...eng, ...yerlesen].some((e) => kes(kutu, e))) return kutu;
        }
        return null;
      };
      let rozet = false, kutu = yerBul(22 + 8 + tw + 12);
      if (!kutu) { rozet = true; kutu = yerBul(28); }
      if (!kutu) { rozet = false; const bw = 22 + 8 + tw + 12; kutu = { x: Math.max(8, Math.min(W - bw - 8, cx - bw / 2)), y: Math.max(8, Math.min(Hh - bh - 8, cy - bh / 2)), w: bw, h: bh }; }
      const { x, y, w: bw } = kutu;
      yerlesen.push(kutu);
      const px = Math.max(x, Math.min(m.capa[0], x + bw)), py = Math.max(y, Math.min(m.capa[1], y + bh));
      if (Math.hypot(m.capa[0] - px, m.capa[1] - py) > 14) okCanvas(ic, { x1: px, y1: py, x2: m.capa[0], y2: m.capa[1], kalinlik: 1.6, renk: '#ECE7DC', bosluk: [3, m.bosluk ?? 5], bukum: m.bukum ?? 0, hale: true, haleRenk: 'rgba(10,12,15,.85)' });
      ic.fillStyle = 'rgba(10,12,15,.86)';
      ic.beginPath(); ic.roundRect(x, y, bw, bh, 6); ic.fill();
      ic.fillStyle = '#D8B36A'; ic.beginPath(); ic.arc(x + 14, y + bh / 2, 10, 0, 2 * Math.PI); ic.fill();
      ic.fillStyle = '#1B1406'; ic.font = '600 12px "JetBrains Mono", Consolas, monospace'; ic.textAlign = 'center'; ic.textBaseline = 'middle';
      ic.fillText(m.no, x + 14, y + bh / 2 + 0.5);
      ic.fillStyle = '#ECE7DC'; ic.font = '500 13px Inter, "Segoe UI", system-ui, sans-serif'; ic.textAlign = 'left';
      if (!rozet) ic.fillText(m.metin, x + 30, y + bh / 2 + 0.5);
    }
  }

  /* ───────────── bağlam ───────────── */
  const B = {
    q, disa, azalt, el,
    olc: (k, s) => yaz(olcuDd[k], s),
    buyuk: (s) => yaz($('buyukDeger'), s),
    altyazi: (s) => yaz(el.altyazi, s),
    durum: (s) => yaz($('durum'), s),
    hazirlik(s) { el.hazirlik.hidden = !s; if (s) yaz(el.hazirlik, s); },
    isaret: isaretCiz,
    lejant: lejantKur,
    get boyutlar() { return { w: W, h: Hh, dpr }; },
    yenidenCiz: () => kareCiz(),
    durdur: () => { saat?.durdur(); dugmeYaz(); },
    sayi, binlik,
  };

  /* ───────────── sahneler ───────────── */
  const moduller = new Map();                           // yükleyici → modül sözü (her modül bir kez)
  const modulAl = (yukle) => { if (!moduller.has(yukle)) moduller.set(yukle, yukle()); return moduller.get(yukle); };
  const sahneler = {};
  let etkin = null, etkinId = null, t0 = 0, secimNo = 0;

  async function sec(id) {
    const no = ++secimNo;
    const bilgi = BILGI[id];
    history.replaceState(null, '', adres(id, etkinId, true));   // adres(): modül değişirse yalnız dil kalır
    navYaz(id);
    if (etkin) etkin.birak?.();
    etkin = null; etkinId = id;
    lejantKur('', []); B.altyazi(''); B.durum(''); ic.setTransform(1, 0, 0, 1, 0, 0); ic.clearRect(0, 0, el.isaret.width, el.isaret.height);
    if (!sahneler[id]) B.hazirlik('Sahne hazırlanıyor…');
    try {
      const modul = await modulAl(bilgi.modul);
      sahneler[id] ??= await modul.sahneYap(bilgi.yerel, B);
    } catch (hata) {
      B.hazirlik(`Sahne kurulamadı: ${hata.message}`);
      throw hata;
    }
    const s = sahneler[id];
    if (no !== secimNo) return;
    B.hazirlik(null);
    etkin = s;
    $('kas').innerHTML = `${kas}<span class="mls-kas-yer">${bilgi.kisim ? ` · ${bilgi.kisim.ad}` : ''} · ${String(bilgi.bNo).padStart(2, '0')} · ${bilgi.bolum.ad} · <b>${bilgi.ad}</b></span>`;
    yaz($('baslik'), s.anaFikir); yaz($('ozet'), s.ozet ?? '');
    el.sahne.setAttribute('aria-label', s.anaFikir);
    $('buyukAd').textContent = s.buyukAd ?? ''; B.buyuk('—');
    olculer(s.olculer ?? [], s.olcuGorunur);
    isaretListesi(s.isaretler ?? []);
    $('yontem').textContent = s.yontem ?? '';
    $('kaynak').innerHTML = s.kaynak ? `<b>Kaynak:</b> ${s.kaynak}` : '';
    el.denetim.innerHTML = ''; $('denetimEk').innerHTML = '';
    el.denetimKutu.hidden = !s.denetim;
    el.denetimBaslik.textContent = s.denetimBaslik ?? 'Denetim';
    s.denetim?.(el.denetim);
    denetimKatla(s.denetimBaslik ?? 'Denetim');
    if (el.gl) el.gl.hidden = !s.gl;
    s.sec?.();
    t0 = saat && !saat.sabitMi ? saat.t : 0;
    boyut();
    s.boyut?.();
    kareCiz();
    document.documentElement.dataset[`${anahtar}Sahne`] = id;
  }

  /* ───────────── gezinti (bağlantı: her sahnenin paylaşılabilir ?sahne= adresi var) ───────────── */
  const bolumNav = $('bolumNav'), sahneNav = $('sahneNav');
  /* kaynak: adresin türetildiği sahne. Hedef başka modüldeyse önceki modülün ayarları (?x=, ?of=) atılır, dil kalır. */
  function adres(id, kaynak, tKoru = false) {   // tKoru: sahne seçimi adres çubuğunu yazarken ?t= sabit karesi kalır
    const u = new URL(location.href);
    if (kaynak && BILGI[kaynak] && BILGI[id].modul !== BILGI[kaynak].modul) { const dil = u.searchParams.get('dil'); u.search = ''; if (dil) u.searchParams.set('dil', dil); }
    u.searchParams.set('sahne', id); if (!tKoru) u.searchParams.delete('t'); return u.pathname + u.search;
  }
  const tikla = (e, id) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); sec(id); };
  const ilkSahne = (b) => tamId(b, b.sahneler[0][0]);
  const bolumBul = (bid) => BOLUMLER.find((x) => x.id === bid);
  const kisimNav = $('kisimNav');
  if (KISIMLAR && !kisimNav) throw new Error('KISIMLAR verildi ama sayfada #kisimNav yok');
  const kisimIlk = (k) => ilkSahne(BOLUMLER.find((b) => b.kisim === k));
  if (kisimNav) {
    kisimNav.innerHTML = KISIMLAR.map((k) => `<a href="${adres(kisimIlk(k))}" data-kisim="${k.id}">${k.ad}</a>`).join('');
    for (const a of kisimNav.querySelectorAll('a')) a.addEventListener('click', (e) => tikla(e, kisimIlk(KISIMLAR.find((k) => k.id === a.dataset.kisim))));
  }
  let cizilenKisim = {};   // bölüm şeridi kısım değişince yeniden kurulur (kısmın bölümleri); {} = henüz çizilmedi
  function navYaz(id) {
    const bilgi = BILGI[id];
    if (kisimNav) for (const a of kisimNav.querySelectorAll('a')) { const k = KISIMLAR.find((x) => x.id === a.dataset.kisim); a.setAttribute('aria-current', String(k === bilgi.kisim)); a.setAttribute('href', adres(kisimIlk(k), id)); }
    if (cizilenKisim !== bilgi.kisim) {
      cizilenKisim = bilgi.kisim;   // düz sayfada null: bütün bölümler
      bolumNav.innerHTML = BOLUMLER.filter((b) => (b.kisim ?? null) === bilgi.kisim).map((b) => `<a href="" data-bolum="${b.id}"><i>${b.kNo}</i>${b.ad}</a>`).join('');
      for (const a of bolumNav.querySelectorAll('a')) a.addEventListener('click', (e) => tikla(e, ilkSahne(bolumBul(a.dataset.bolum))));
    }
    for (const a of bolumNav.querySelectorAll('a')) { a.setAttribute('aria-current', String(a.dataset.bolum === bilgi.bolum.id)); a.setAttribute('href', adres(ilkSahne(bolumBul(a.dataset.bolum)), id)); }
    /* Tek sahneli bölümde alt şerit bölüm sekmesini tekrarlardı ("1 Tutuşma" + "a Temasla tutuşma"):
       çizilmez; sahnenin adı üst satırda (kas) zaten yazılı. */
    const tek = bilgi.bolum.sahneler.length < 2;
    sahneNav.hidden = tek;
    sahneNav.innerHTML = tek ? '' : bilgi.bolum.sahneler.map(([yerel, ad], j) => { const sid = tamId(bilgi.bolum, yerel); return `<a href="${adres(sid, id)}" data-sahne="${sid}" aria-current="${sid === id}"><i>${String.fromCharCode(97 + j)}</i>${ad}</a>`; }).join('');
    for (const a of sahneNav.querySelectorAll('a')) a.addEventListener('click', (e) => tikla(e, a.dataset.sahne));
  }
  const komsu = (d) => SIRA[(SIRA.indexOf(etkinId) + d + SIRA.length) % SIRA.length];
  const etkinSekme = () => sahneNav.querySelector('[aria-current="true"]') ?? bolumNav.querySelector('[aria-current="true"]');
  for (const nav of [kisimNav, bolumNav, sahneNav].filter(Boolean)) nav.addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    e.preventDefault(); e.stopPropagation();
    sec(komsu(e.key === 'ArrowRight' ? 1 : -1)).then(() => etkinSekme()?.focus());
  });
  addEventListener('keydown', (e) => {
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName || '')) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { if (e.target.closest?.('.ry-serit')) return; e.preventDefault(); sec(komsu(e.key === 'ArrowRight' ? 1 : -1)); }
    else if (e.key === ' ' && !/^BUTTON$/.test(e.target.tagName || '')) { e.preventDefault(); oynat.click(); }
  });

  /* ───────────── saat ───────────── */
  let saat = null;
  function kareCiz() {
    if (!etkin || !saat) return;
    const t = saat.sabitMi ? saat.t : saat.t - t0;
    ic.setTransform(1, 0, 0, 1, 0, 0); ic.clearRect(0, 0, el.isaret.width, el.isaret.height);
    etkin.ciz(Math.max(0, t), { sabit: saat.sabitMi, durdu: saat.durdu });
  }
  saat = zamanlayici(() => kareCiz(), { q });
  if (disa && !saat.sabitMi) saat.durdur();
  const oynat = $('oynat');
  function dugmeYaz() { oynat.textContent = saat.durdu ? 'Oynat' : 'Duraklat'; oynat.setAttribute('aria-pressed', String(saat.durdu)); }
  oynat.addEventListener('click', () => { saat.degistir(); dugmeYaz(); kareCiz(); });
  $('bastan').addEventListener('click', () => { etkin?.sifirla?.(); if (!saat.sabitMi) { t0 = saat.t; saat.devam(); dugmeYaz(); } kareCiz(); });
  dugmeYaz();
  if (saat.sabitMi) oynat.disabled = true;

  const istenen = q.get('sahne'), ilk = SIRA.includes(istenen) ? istenen : SIRA.includes(takma[istenen]) ? takma[istenen] : SIRA[0];
  await sec(ilk);
  window[`__${anahtar}`] = { B, sahneler, get etkin() { return etkin; }, sec, SIRA, saat };
  document.documentElement.dataset[`${anahtar}Hazir`] = 'true';
  /* ?export=1: işaret yalnız ilk sahne kurulup çizildikten sonra (uret-vitrin.mjs bu işareti bekler) */
  if (disa) requestAnimationFrame(() => requestAnimationFrame(() => { document.documentElement.dataset.export = 'true'; }));
}
