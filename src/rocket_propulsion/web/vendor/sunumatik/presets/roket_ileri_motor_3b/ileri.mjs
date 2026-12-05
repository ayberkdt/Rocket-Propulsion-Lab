/* ileri.mjs — İLERİ LÜLE VE MOTOR MİMARİLERİ: sahne yönetimi, panel, etiketler, denetimler.
 *
 * URL: ?sahne=halka|dogrusal|ciftcan|ed|uzayan|rde|karsilastirma  &h=0…80 (km)  &k=50…100 (kısma %)  &kesit=0|1
 *      &export=1&t=<s> belirleyici durağan kare (her animasyon t'nin saf fonksiyonu; roket_3b_ortak dongu).
 * Fizik model.mjs'te; motor geometrisi motor-*.mjs'te; burada yalnız bağlama. */
import { THREE, ortam, kurSahne, kameraYonetmeni, dongu } from '../roket_3b_ortak/sahne.mjs';
import { malzemeler } from '../roket_3b_ortak/malzeme.mjs';
import { kameraSigdir, kutuKoseleri } from '../roket_motor_ortak/etiket.mjs';
import { RENK } from '../roket_motor_ortak/renk.mjs';
import * as MD from './model.mjs';
import { kurHalka, kurDogrusal } from './motor-aerospike.mjs';
import { kurCiftcan, kurUzayan } from './motor-can.mjs';
import { kurED, kurRDE } from './motor-ed-rde.mjs';
import { METIN, KAYNAK_METNI, MODEL_METNI } from './metin.mjs';
import { olcekMetni, DETAY } from './besleme.mjs';
import { tagLabel, labelOff } from '../core/label-layout.mjs';

const $ = (s) => document.querySelector(s);
const O = ortam();
const sahneEl = $('#r3-sahne');
const S = kurSahne(sahneEl, { DISA: O.DISA, arkaPlan: 'uzay', bloom: { guc: 0.85 }, pozlama: 1.12, ortamGuc: 1.6 });
const Y = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
const M = malzemeler(THREE);
const yildiz = S.yildizEkle({ n: 2600 }); yildiz.material.transparent = true;
/* gök: irtifayla kararan degrade küre (deniz seviyesinde koyu arduvaz mavisi, 60 km üstünde neredeyse siyah — gösterim) */
const gokU = { uH: { value: 0 } };
const gok = new THREE.Mesh(new THREE.SphereGeometry(900, 48, 24), new THREE.ShaderMaterial({ uniforms: gokU, side: THREE.BackSide, depthWrite: false, fog: false,
  vertexShader: 'varying vec3 vY; void main(){ vY = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `varying vec3 vY; uniform float uH;
    void main(){ float y = vY.y, k = smoothstep(0.0, 60.0, uH);
      vec3 ufuk = mix(vec3(0.075, 0.095, 0.13), vec3(0.018, 0.022, 0.032), k), tepe = mix(vec3(0.030, 0.040, 0.062), vec3(0.006, 0.008, 0.012), k);
      vec3 c = mix(ufuk, tepe, smoothstep(-0.35, 0.75, y)); c *= mix(1.0, 0.6, smoothstep(-0.2, -0.9, y));
      gl_FragColor = vec4(c, 1.0); }` }));
gok.renderOrder = -20; gok.userData.source = 'gök degradesi (irtifayla kararır; ışık kaynağı değil)'; S.scene.add(gok);
S.kontrol.minDistance = 0.15; S.kontrol.maxDistance = 40;

const KURUCU = { halka: kurHalka, dogrusal: kurDogrusal, ciftcan: kurCiftcan, ed: kurED, uzayan: kurUzayan, rde: kurRDE };
const ONERILEN_H = { uzayan: 32 };   // bölüme ilk girişte (irtifaya dokunulmadıysa): etek açık kahraman karesi
const VARSAYILAN_KESIT = { halka: false, dogrusal: false, ciftcan: true, ed: true, uzayan: false, rde: true, karsilastirma: false };
const sayiAl = (ad, v, a, b) => { const x = Number(O.q.get(ad)); return Number.isFinite(x) && O.q.has(ad) ? Math.min(b, Math.max(a, x)) : v; };
const durum = {
  bolum: MD.BOLUMLER.some(b => b.id === O.sahne) ? O.sahne : 'halka',
  h: sayiAl('h', 0, 0, 80), k: sayiAl('k', 100, 50, 100) / 100,
  kesit: null, tirman: null, hDokunuldu: O.q.has('h'),
};
durum.kesit = O.q.has('kesit') ? O.q.get('kesit') === '1' : VARSAYILAN_KESIT[durum.bolum];

/* ── gezinti ── */
const nav = $('#r3-nav');
MD.BOLUMLER.forEach((b, i) => {
  const a = document.createElement('button'); a.type = 'button'; a.dataset.bolum = b.id;
  a.innerHTML = `<i>${i + 1}</i>${b.kisa}`; a.addEventListener('click', () => bolumAc(b.id, true)); nav.appendChild(a);
});

/* ── denetimler ── */
const oynat = $('#r3-oynat'), irtifa = $('#r3-irtifa'), irtifaD = $('#r3-irtifa-deger'), kisma = $('#r3-kisma'), kismaD = $('#r3-kisma-deger'), kesitB = $('#r3-kesit');
irtifa.value = String(durum.h); kisma.value = String(Math.round(durum.k * 100));
irtifa.addEventListener('input', () => { durum.tirman = null; durum.hDokunuldu = true; durum.h = Number(irtifa.value); oynatYaz(); degisti(); });
kisma.addEventListener('input', () => { durum.k = Number(kisma.value) / 100; grafikOnbellek = null; degisti(); });
kesitB.addEventListener('click', () => { durum.kesit = !durum.kesit; kur('yok'); degisti(); });
oynat.addEventListener('click', () => {
  if (durum.tirman) durum.tirman = null;
  else { const h0 = durum.h >= 79.5 ? 0 : durum.h; durum.tirman = { t0: D.t, h0 }; durum.hDokunuldu = true; }
  oynatYaz(); degisti();
});
const oynatYaz = () => { oynat.textContent = durum.tirman ? 'Duraklat' : 'Tırmanış'; oynat.setAttribute('aria-pressed', durum.tirman ? 'true' : 'false'); };
const TIRMAN_SURE = 26;   // s: 0 → 80 km (gösterim hızı)

/* ── sahne içeriği ── */
let aktif = null;          // { motorlar: [{ id, m, olcek }], ... }
const kok = new THREE.Group(); S.scene.add(kok);
function temizle() {
  for (const c of [...kok.children]) { kok.remove(c); c.traverse(o => { o.geometry?.dispose(); if (o.material && !Object.values(M).includes(o.material)) (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => m.dispose()); }); }
}
function kur(kameraMod = 'ani') {
  temizle();
  const id = durum.bolum;
  if (id === 'karsilastirma') {
    const sira = ['halka', 'dogrusal', 'ciftcan', 'ed', 'uzayan', 'rde'], motorlar = [];
    const aralik = 2.0;
    sira.forEach((mid, i) => {
      const m = KURUCU[mid](THREE, M, { kesit: false, adim: 22, parca: false });   // altı motor birlikte: parça ayrıntısı kapalı (yer tutucu güç başı)
      const kutu = new THREE.Box3().setFromObject(m.donanim), boy = kutu.max.y - kutu.min.y;
      const olcek = 1.7 / Math.max(boy, kutu.max.x - kutu.min.x, kutu.max.z - kutu.min.z);
      m.grup.scale.setScalar(olcek); m.grup.position.set((i - 2.5) * aralik, -kutu.max.y * olcek + 0.9, 0);
      kok.add(m.grup); motorlar.push({ id: mid, m, olcek });
    });
    aktif = { motorlar, karsi: true };
  } else {
    const m = KURUCU[id](THREE, M, { kesit: durum.kesit, adim: 48 });
    kok.add(m.grup); aktif = { motorlar: [{ id, m, olcek: 1 }], karsi: false };
  }
  kok.updateMatrixWorld(true);
  ucgenOlc();
  etiketSifirla();
  if (kameraMod !== 'yok') kameraKur(kameraMod === 'yumusak');
}
/** Yalnız denetim (?denetim=1&kam=x,y,z&hedef=x,y,z): yakın çekim karesi için kamerayı sabitler. */
function denetimKamerasi() {
  if (O.q.get('denetim') !== '1' || !O.q.has('kam')) return;
  const v = (k) => O.q.get(k).split(',').map(Number);
  S.kontrol.target.set(...v('hedef')); S.kamera.position.set(...v('kam')); S.kontrol.update();
}

/* ── üçgen ölçümü: sahnedeki görünür ağların geometrik üçgen sayısı (örnekli ağlarda × örnek) ve renderer.info
 *    (bir karedeki bütün çizimler: gölge haritası ve son işlem geçişleri dahil). data-r3-ucgen-* özniteliklerine yazılır. ── */
S.renderer.info.autoReset = false;
if (O.q.get('denetim') === '1') window.__r3 = { S, kok, THREE, durum, aktif: () => aktif };   // yalnız denetim: kamera ve sayım için konsol erişimi
function ucgenOlc() {
  let n = 0;
  kok.traverse(o => { if (!o.isMesh || !o.visible) return; const g = o.geometry; const k = g.index ? g.index.count : g.attributes.position?.count ?? 0; n += (k / 3) * (o.isInstancedMesh ? o.count : 1); });
  document.documentElement.dataset.r3UcgenSahne = String(Math.round(n));
  const pb = aktif.motorlar.reduce((a, { m }) => a + (m.besleme?.userData.ucgen ?? 0) + (m.tvc?.userData.ucgen ?? 0), 0);
  document.documentElement.dataset.r3UcgenParca = String(pb);
}

/** Donanım ağlarından dünya koordinatında örnek köşeler (sıkı çerçeve için; kutu köşeleri çapraz bakışta şişirir). */
function donanimNoktalari(gruplar) {
  const out = [], v = new THREE.Vector3(), m4 = new THREE.Matrix4();
  for (const g of gruplar) { g.updateMatrixWorld(true); g.traverse(o => {
    if (!o.isMesh || !o.visible) return;
    const p = o.geometry.attributes.position; if (!p) return;
    const adim = Math.max(1, Math.floor(p.count / (o.isInstancedMesh ? 12 : 160)));
    const n = o.isInstancedMesh ? o.count : 1;
    for (let k = 0; k < n; k++) {
      if (o.isInstancedMesh) { o.getMatrixAt(k, m4); m4.premultiply(o.matrixWorld); } else m4.copy(o.matrixWorld);
      for (let i = 0; i < p.count; i += adim) out.push(v.fromBufferAttribute(p, i).applyMatrix4(m4).clone());
    }
  }); }
  return out;
}
/* ── kamera: donanım kutusunu başlık altındaki ve etiket sütununun solundaki serbest dikdörtgene sığdır ── */
const SUTUN = () => Math.round(Math.min(280, Math.max(200, sahneEl.clientWidth * 0.21)));
function serbestler() {
  const w = sahneEl.clientWidth, h = sahneEl.clientHeight, bb = $('.r3-baslik-blok');
  const karsi = !!aktif?.karsi;   /* karşılaştırmada sağ etiket sütunu yok; etiket satırı motorların altında */
  const ust = Math.min(h * 0.4, bb.offsetTop + bb.offsetHeight + 14), sag = karsi ? 24 : SUTUN() + 16;
  const sol2 = Math.min(w - sag - 160, bb.offsetLeft + bb.offsetWidth + 16);
  const ekUst = karsi ? 84 : 0;   /* karşılaştırma: motorların üstünde etiket satırı */
  return [{ w, h, sol: 24, sag, ust: ust + ekUst, alt: 18 }, { w, h, sol: Math.max(24, sol2), sag, ust: 16 + ekUst, alt: 18 }];
}
function kameraKur(yumusak = true) {
  if (!aktif) return;
  const kutu = new THREE.Box3(), nok = donanimNoktalari(aktif.motorlar.flatMap(x => x.m.cerceve ?? [x.m.donanim]));
  for (const p of nok) kutu.expandByPoint(p);
  const id = durum.bolum, m0 = aktif.motorlar[0].m;
  /* plümün bir parçası da kareye girsin (çıkışın altında donanım boyunun %18'i) */
  const boy = kutu.max.y - kutu.min.y; kutu.min.y -= boy * (aktif.karsi ? 0.35 : 0.18);
  const yon = new THREE.Vector3(...(aktif.karsi ? [0, 0.12, 1] : m0.kamera.yon));
  const hedef = kutu.getCenter(new THREE.Vector3());
  const alt = kutu.min.y; const pts = nok.concat([new THREE.Vector3(hedef.x, alt, hedef.z)]);
  /* iki yerleşim dene: (a) başlığın altında tam genişlik, (b) başlığın sağında tam boy; daha yakın çekimi seç */
  let en = null;
  for (const A of serbestler()) {
    const k = kameraSigdir(S.kamera, hedef, yon, pts, A, { uygula: false, pay: 0.96 });
    if (!en || k.d < en.k.d) en = { k, A };
  }
  const k = kameraSigdir(S.kamera, hedef, yon, pts, en.A, { uygula: !yumusak || O.azHareket, pay: 0.96 });
  S.kamera.far = 3000; S.kamera.updateProjectionMatrix();
  const r = Math.max(boy, kutu.max.x - kutu.min.x) * 0.9;
  S.golgeKutusu([hedef.x, hedef.y, hedef.z], r);
  if (yumusak && !O.azHareket) Y.git({ konum: k.konum.toArray(), hedef: hedef.toArray(), sure: 1.6 });
  else { S.kontrol.target.copy(hedef); S.kamera.position.copy(k.konum); S.kontrol.update(); }
  denetimKamerasi();
}
new ResizeObserver(() => { if (aktif) { kameraKur(false); D?.ciz(); } }).observe(sahneEl);

/* ── etiketler: sağda sütun, çapaya tek lider (sıra korunur → kesişme yok) ── */
const ul = $('#r3-etiketler'), svgL = $('#r3-liderler');
const dugum = new Map();
function etiketSifirla() { ul.replaceChildren(); svgL.replaceChildren(); dugum.clear(); }
const v3 = new THREE.Vector3();
function etiketCiz() {
  if (!aktif) return;
  const w = sahneEl.clientWidth, h = sahneEl.clientHeight, sut = SUTUN(), x0 = w - sut;
  const liste = []; let sira = 0;
  const ekle = (key, ad, alt, pDunya) => {
    const si = sira++;
    v3.copy(pDunya).project(S.kamera); if (v3.z > 1) return;
    liste.push({ key, ad, alt, si, x: (v3.x * 0.5 + 0.5) * w, y: (-v3.y * 0.5 + 0.5) * h });
  };
  if (aktif.karsi) {
    for (const { id, m } of aktif.motorlar) {
      const b = new THREE.Box3().setFromObject(m.donanim), p = new THREE.Vector3((b.min.x + b.max.x) / 2, b.max.y, b.max.z * 0.2);
      const oz = MD.cfOzet(id, durum.h, durum.k);
      ekle(id, METIN[id].kisa, `CF ${MD.ondalik(oz.CF, 3)} · zarf oranı %${MD.ondalik(oz.CF / oz.ideal * 100, 1)}`, p);
    }
  } else {
    const m = aktif.motorlar[0].m;
    for (const e of m.etiketler) { const p = e.p(); m.grup.localToWorld(p); ekle(e.k, e.ad, typeof e.alt === 'function' ? e.alt() : e.alt, p); }
  }
  liste.sort((a, b) => a.y - b.y);
  const seen = new Set(), ara = 8, ust = 12, altS = h - 10;
  for (const e of liste) {
    let d = dugum.get(e.key);
    if (!d) {
      d = { li: document.createElement('li'), cz: document.createElementNS('http://www.w3.org/2000/svg', 'polyline'), nk: document.createElementNS('http://www.w3.org/2000/svg', 'circle'), metin: '' };
      d.li.className = 'r3-etiket'; tagLabel(d.li, e.si < 3 ? 1 : 2); d.nk.setAttribute('r', '3'); ul.appendChild(d.li); svgL.append(d.cz, d.nk); dugum.set(e.key, d);
    }
    const mt = e.ad + '|' + e.alt;
    if (d.metin !== mt) { d.li.innerHTML = ''; const b = document.createElement('b'); b.textContent = e.ad; d.li.appendChild(b); if (e.alt) { const s = document.createElement('span'); s.textContent = e.alt; d.li.appendChild(s); } d.metin = mt; d.li.style.maxWidth = `${sut - 20}px`; d.li.style.whiteSpace = 'normal'; }
    e.d = d; e.hh = d.li.offsetHeight || 38; seen.add(e.key);
  }
  for (const [k, d] of dugum) if (!seen.has(k)) { d.li.remove(); d.cz.remove(); d.nk.remove(); dugum.delete(k); }
  /* Labels control (core/label-control.mjs): a label it hides takes no slot and no leader */
  for (const e of liste) { e.off = labelOff(e.d.li); e.d.cz.style.display = e.d.nk.style.display = e.off ? 'none' : ''; }
  liste.splice(0, liste.length, ...liste.filter(e => !e.off));
  /* karşılaştırmada etiketler motorların altında, sütun değil */
  if (aktif.karsi) {
    /* tek satır, motorların ÜSTÜNDE (altta plüm var, yazı plümün üstünde okunmaz); genişlik komşu motor aralığıyla sınırlı → üst üste binmez */
    const xs = liste.map(e => e.x).sort((a, b) => a - b), adim = xs.length > 1 ? (xs.at(-1) - xs[0]) / (xs.length - 1) : 200;
    for (const e of liste) { e.d.li.style.maxWidth = `${Math.max(90, Math.floor(adim - 12))}px`; e.d.li.style.textAlign = 'center'; }
    const hMax = Math.max(...liste.map(e => e.d.li.offsetHeight || 40));
    const satirY = Math.max(ust, Math.min(...liste.map(e => e.y)) - 16 - hMax);
    for (const e of liste) {
      const d = e.d, lw = d.li.offsetWidth; d.li.style.transform = `translate(${Math.round(e.x - lw / 2)}px, ${Math.round(satirY)}px)`;
      d.cz.setAttribute('points', `${e.x.toFixed(1)},${(e.y - 3).toFixed(1)} ${e.x.toFixed(1)},${(satirY + hMax + 3).toFixed(1)}`);
      d.nk.setAttribute('cx', e.x.toFixed(1)); d.nk.setAttribute('cy', e.y.toFixed(1));
    }
    return;
  }
  let y = ust; for (const e of liste) { e.yy = Math.max(y, e.y - e.hh / 2); y = e.yy + e.hh + ara; }
  let tavan = altS; for (let i = liste.length - 1; i >= 0; i--) { const e = liste[i]; if (e.yy + e.hh > tavan) e.yy = tavan - e.hh; tavan = e.yy - ara; }
  for (const e of liste) {
    const d = e.d, yy = Math.round(Math.max(ust, e.yy)), bx = x0 + 4, by = yy + 10;
    d.li.style.transform = `translate(${x0 + 12}px, ${yy}px)`; d.li.style.textAlign = 'left';
    d.cz.setAttribute('points', `${e.x.toFixed(1)},${e.y.toFixed(1)} ${(bx - 18).toFixed(1)},${by.toFixed(1)} ${bx.toFixed(1)},${by.toFixed(1)}`);
    d.nk.setAttribute('cx', e.x.toFixed(1)); d.nk.setAttribute('cy', e.y.toFixed(1));
  }
}

/* ── panel ── */
const pAd = $('#r3-p-ad'), pOzet = $('#r3-p-ozet'), pSayi = $('#r3-p-sayi'), pKaynak = $('#r3-p-kaynak'), pGrafik = $('#r3-grafik'), pGrafikBaslik = $('#r3-grafik-baslik'), pGrafikNot = $('#r3-grafik-not');
const bas = (v, d) => MD.ondalik(v, d);
const paYaz = (pa) => pa >= 1000 ? `${bas(pa / 1000, pa >= 1e4 ? 1 : 2)} kPa` : pa >= 1 ? `${bas(pa, 0)} Pa` : `${bas(pa, 2)} Pa`;
let sonPanel = '';
function panelYaz(oz) {
  const id = durum.bolum, satir = [];
  satir.push(['İrtifa', `${bas(durum.h, 1)} km`], ['Ortam basıncı pa', paYaz(oz.pa)]);
  if (id === 'karsilastirma') {
    satir.push(['Oda basıncı pc', `${bas(MD.PC0 * durum.k / 1e6, 1)} MPa (doğrusal: ${bas(MD.XRS.pc * durum.k / 1e6, 2)})`], ['İdeal zarf CF', bas(oz.ideal, 3)]);
  } else {
    satir.push(['Oda basıncı pc', `${bas(oz.pc / 1e6, 2)} MPa`], ['CF · bu motor', bas(oz.CF, 3)], ['CF · ideal zarf', bas(oz.ideal, 3)], [id === 'uzayan' ? 'CF · etek kapalı (ε₁)' : `CF · sabit çan ε = ${oz.eps}`, bas(oz.can, 3)],
      ['Sabit çana göre', `${oz.CF >= oz.can ? '+' : '−'}%${bas(Math.abs(oz.CF / oz.can - 1) * 100, 1)}`], ['Kip', oz.mod]);
    if (oz.sinir) satir.push(['Dış sınır ilk açısı', `${oz.sinir.aci >= 0 ? '+' : '−'}${bas(Math.abs(oz.sinir.aci) * 180 / Math.PI, 1)}°`], ['Etkin alan oranı', bas(oz.epsEtkin, 1)]);
    if (id === 'dogrusal') { const ks = aktif.motorlar[0].m.kisma(); satir.push(['Kısma sol · sağ', `${Math.round(ks.sol * 100)}% · ${Math.round(ks.sag * 100)}%`], ['Yunuslama momenti', `${bas(ks.moment / 1000, 1)} kN·m (gösterim)`]); }
    if (id === 'ciftcan') satir.push(['Kip geçişi irtifası', `${bas(oz.gecis, 1)} km`]);
    if (id === 'ed') satir.push(['İz', oz.iz.tur === 'acik' ? `açık · ε etkin ${bas(oz.iz.epsEtkin, 1)}` : 'kapalı · sabit ε']);
    if (id === 'uzayan') satir.push(['Açılma irtifası', oz.hAc == null ? '—' : `${bas(oz.hAc, 1)} km`], ['Etek', `%${Math.round(oz.acik * 100)} açık`]);
    if (id === 'rde') { const W = oz.dalga; satir.push(['Dalga sayısı n', String(W.n)], ['Dalga hızı D', `${W.D} m/s (varsayım)`], ['Patlama frekansı', `${bas(W.f / 1000, 2)} kHz`], ['Ağır çekim', `× ${Math.round(W.agirCekim).toLocaleString('tr-TR')}`]); }
  }
  const html = satir.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('');
  if (html !== sonPanel) { pSayi.innerHTML = html; sonPanel = html; }
}

/* ── CF–irtifa grafiği (satır içi SVG; datawiz: doğrudan etiket, eksen adları birimli, vurgu + gri) ── */
const NS = 'http://www.w3.org/2000/svg';
const el = (ad, oz = {}, ic = '') => { const e = document.createElementNS(NS, ad); for (const [k, v] of Object.entries(oz)) e.setAttribute(k, v); if (ic !== '') e.textContent = ic; return e; };
let grafikOnbellek = null, grafikImlec = null;
const GW = 312, GH = 200, gx0 = 40, gx1 = 226, gy0 = 26, gy1 = 168, CF0 = 1.3, CF1 = 2.1;
const gX = (h) => gx0 + (gx1 - gx0) * h / 80, gY = (c) => gy1 - (gy1 - gy0) * (c - CF0) / (CF1 - CF0);
function grafikKur() {
  const id = durum.bolum; pGrafik.replaceChildren(); pGrafik.setAttribute('viewBox', `0 0 ${GW} ${GH}`);
  const g = (o) => pGrafik.appendChild(o);
  for (const c of [1.4, 1.6, 1.8, 2.0]) { g(el('line', { x1: gx0, x2: gx1, y1: gY(c), y2: gY(c), stroke: RENK.cizgi, 'stroke-width': 1 })); g(el('text', { x: gx0 - 6, y: gY(c) + 4, 'text-anchor': 'end', fill: RENK.soluk, 'font-size': 12 }, bas(c, 1))); }
  for (const h of [0, 20, 40, 60, 80]) g(el('text', { x: gX(h), y: gy1 + 16, 'text-anchor': 'middle', fill: RENK.soluk, 'font-size': 12 }, String(h)));
  g(el('line', { x1: gx0, x2: gx1, y1: gy1, y2: gy1, stroke: RENK.soluk, 'stroke-width': 1 }));
  g(el('text', { x: (gx0 + gx1) / 2, y: GH - 2, 'text-anchor': 'middle', fill: RENK.soluk, 'font-size': 12 }, 'irtifa (km)'));
  g(el('text', { x: 4, y: 14, fill: RENK.soluk, 'font-size': 12 }, 'itki katsayısı CF (–)'));
  if (id === 'karsilastirma') { pGrafikBaslik.textContent = 'İtki katsayısı · bu irtifada'; grafikOnbellek = { karsi: true }; return; }
  pGrafikBaslik.textContent = 'İtki katsayısı · irtifa';
  const e = MD.cfEgrisiBolum(id, durum.k);
  const yol = (f) => e.map((p, i) => `${i ? 'L' : 'M'}${gX(p.h).toFixed(1)},${gY(Math.max(CF0, Math.min(CF1, p[f]))).toFixed(1)}`).join(' ');
  g(el('path', { d: yol('ideal'), fill: 'none', stroke: RENK.soluk, 'stroke-width': 1.5, 'stroke-dasharray': '4 3' }));
  g(el('path', { d: yol('can'), fill: 'none', stroke: RENK.soluk, 'stroke-width': 1.5 }));
  g(el('path', { d: yol('CF'), fill: 'none', stroke: RENK.yak, 'stroke-width': 2.5 }));
  /* doğrudan etiketler: sağ uçta, dikeyde en az 14 px ayrık */
  const son = e.at(-1), et = [['ideal zarf', son.ideal, RENK.soluk], [id === 'uzayan' ? 'etek kapalı' : 'sabit çan', son.can, RENK.soluk], ['bu motor', son.CF, RENK.yak]].map(([a, c, r]) => ({ a, y: gY(c), r })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < et.length; i++) if (et[i].y - et[i - 1].y < 14) et[i].y = et[i - 1].y + 14;
  for (const t of et) g(el('text', { x: gx1 + 6, y: t.y + 4, fill: t.r, 'font-size': 12, 'font-weight': t.r === RENK.yak ? 700 : 400 }, t.a));
  grafikImlec = el('g'); g(grafikImlec);
  grafikOnbellek = { id, k: durum.k, e };
}
function grafikGuncelle(oz) {
  if (!grafikOnbellek || grafikOnbellek.id !== durum.bolum && !grafikOnbellek.karsi || (grafikOnbellek.karsi && durum.bolum !== 'karsilastirma') || (!grafikOnbellek.karsi && grafikOnbellek.k !== durum.k)) grafikKur();
  if (grafikOnbellek.karsi) { karsiGrafik(); return; }
  grafikImlec.replaceChildren();
  const x = gX(durum.h);
  grafikImlec.appendChild(el('line', { x1: x, x2: x, y1: gy0, y2: gy1, stroke: RENK.murekkep, 'stroke-width': 1 }));
  for (const [c, r] of [[oz.ideal, RENK.soluk], [oz.can, RENK.soluk], [oz.CF, RENK.yak]]) grafikImlec.appendChild(el('circle', { cx: x, cy: gY(Math.max(CF0, Math.min(CF1, c))), r: 3.5, fill: r }));
}
/** Karşılaştırma: bu irtifada CF nokta grafiği (sıralı), ideal zarf dikey kesikli çizgi. */
function karsiGrafik() {
  const sira = ['halka', 'dogrusal', 'ciftcan', 'ed', 'uzayan', 'rde'].map(id => ({ id, oz: MD.cfOzet(id, durum.h, durum.k) })).sort((a, b) => b.oz.CF - a.oz.CF);
  const anahtar = sira.map(s => s.id + s.oz.CF.toFixed(4)).join() + durum.h;
  if (grafikOnbellek.anahtar === anahtar) return; grafikOnbellek.anahtar = anahtar;
  pGrafik.replaceChildren();
  const L = 132, x0 = L, x1 = 300, c0 = 1.4, c1 = 2.1, X = (c) => x0 + (x1 - x0) * (c - c0) / (c1 - c0), rowH = 24, y0 = 30;
  const g = (o) => pGrafik.appendChild(o);
  pGrafik.setAttribute('viewBox', `0 0 ${GW} ${y0 + rowH * 6 + 34}`);
  for (const c of [1.4, 1.6, 1.8, 2.0]) { g(el('line', { x1: X(c), x2: X(c), y1: y0 - 8, y2: y0 + rowH * 6 - 8, stroke: RENK.cizgi })); g(el('text', { x: X(c), y: y0 + rowH * 6 + 8, 'text-anchor': 'middle', fill: RENK.soluk, 'font-size': 12 }, bas(c, 1))); }
  g(el('text', { x: (x0 + x1) / 2, y: y0 + rowH * 6 + 26, 'text-anchor': 'middle', fill: RENK.soluk, 'font-size': 12 }, 'itki katsayısı CF (–)'));
  const ideal = MD.cfOzet('halka', durum.h, durum.k).ideal;
  g(el('line', { x1: X(ideal), x2: X(ideal), y1: y0 - 14, y2: y0 + rowH * 6 - 8, stroke: RENK.soluk, 'stroke-dasharray': '4 3' }));
  g(el('text', { x: Math.min(X(ideal), x1), y: y0 - 18, 'text-anchor': 'end', fill: RENK.soluk, 'font-size': 12 }, `ideal zarf ${bas(ideal, 2)}`));
  sira.forEach((s, i) => {
    const y = y0 + i * rowH;
    g(el('text', { x: x0 - 8, y: y + 4, 'text-anchor': 'end', fill: RENK.murekkep, 'font-size': 12 }, METIN[s.id].kisa));
    g(el('line', { x1: X(c0), x2: X(s.oz.CF), y1: y, y2: y, stroke: RENK.cizgi, 'stroke-width': 1 }));
    g(el('circle', { cx: X(s.oz.CF), cy: y, r: 4.5, fill: RENK.yak }));
  });
  pGrafikNot.textContent = 'Doğrusal aerospike XRS-2200 basıncıyla (5,8 MPa), ötekiler 7 MPa ile; boyutlar ölçeksiz.';
}

/* ── bölüm açma ── */
function bolumAc(id, kullanici = false) {
  durum.bolum = id;
  if (kullanici) durum.kesit = VARSAYILAN_KESIT[id];
  if (!durum.hDokunuldu && !durum.tirman) { durum.h = ONERILEN_H[id] ?? 0; irtifa.value = String(durum.h); }
  for (const b of nav.children) b.setAttribute('aria-current', b.dataset.bolum === id ? 'page' : 'false');
  const T = METIN[id];
  $('#r3-ust-yazi').textContent = T.ust; $('#r3-baslik').textContent = T.baslik; $('#r3-alt-baslik').textContent = T.alt;
  pAd.textContent = T.baslik; pOzet.textContent = T.ozet;
  pGrafikNot.textContent = id === 'karsilastirma' ? '' : (T.grafikNot ?? 'Sabit çan: aynı ε\'lu Rao %80 çanı, Summerfield ayrılmasıyla. İdeal zarf: her irtifada pe = pa.');
  kesitB.disabled = id === 'karsilastirma';
  grafikOnbellek = null;
  kur(kullanici ? 'yumusak' : 'ani'); kaynakYaz(); degisti();
}
/** Kaynak paneli: bölüm kaynakları + parça ölçekleri (gösterim; kütüphane olcek, motor boyuna orantılı) + model. */
function kaynakYaz() {
  const id = durum.bolum, m = aktif.motorlar[0].m;
  const liste = id === 'karsilastirma' ? '' : olcekMetni(m.besleme?.userData.olcekler, m.tvc?.userData.olcekler);
  const parca = id === 'karsilastirma'
    ? 'Parçalar: altı motor birlikte çizildiği için güç başları basit yer tutucudur; ayrıntılı parçalar her motorun kendi bölümünde.'
    : `Parçalar (roket_3b_ortak/parca kütüphanesi, ayrıntı ‘${DETAY}’): yapılar gösterimdir, boyutlar motor boyuna orantılı ölçeklendi. Karakteristik boylar (kütüphane olcek): ${liste}. Mil dönüşü yavaşlatıldı; tırmanışta gimbal yalpası ±2° gösterimdir.`;
  pKaynak.innerHTML = `${KAYNAK_METNI[id]} ${parca} ${MODEL_METNI}`;
}

/* ── her karede ── */
let sonAdres = '';
function degisti() { kesitB.setAttribute('aria-pressed', durum.kesit ? 'true' : 'false'); D?.ciz(); adresYaz(); }
function adresYaz() {
  if (O.DISA) return;
  const q = new URLSearchParams(location.search);
  q.set('sahne', durum.bolum); q.set('h', String(Math.round(durum.h * 10) / 10)); q.set('k', String(Math.round(durum.k * 100)));
  if (durum.kesit !== VARSAYILAN_KESIT[durum.bolum]) q.set('kesit', durum.kesit ? '1' : '0'); else q.delete('kesit');
  const s = `${location.pathname}?${q}`; if (s !== sonAdres) { history.replaceState(null, '', s); sonAdres = s; }
}

let D = null;
bolumAc(durum.bolum);
oynatYaz();
let sonH = -1;
D = dongu(S, O, (t, dt) => {
  Y.adim(dt);
  if (durum.tirman) {
    const u = ((t - durum.tirman.t0) / TIRMAN_SURE + durum.tirman.h0 / 80);
    durum.h = 80 * Math.min(1, u); if (u >= 1) { durum.tirman = null; oynatYaz(); }
  }
  if (Math.abs(durum.h - sonH) > 1e-6) { irtifa.value = String(durum.h); sonH = durum.h; adresYaz(); }
  irtifaD.textContent = `${bas(durum.h, 1)} km`; kismaD.textContent = `${Math.round(durum.k * 100)}%`;
  const oz = MD.cfOzet(durum.bolum === 'karsilastirma' ? 'halka' : durum.bolum, durum.h, durum.k);
  const inf = S.renderer.info.render; if (inf.frame) document.documentElement.dataset.r3Ucgen = String(inf.triangles); S.renderer.info.reset();   // önceki karenin toplamı
  for (const { id, m } of aktif.motorlar) m.guncelle({ oz: aktif.karsi ? MD.cfOzet(id, durum.h, durum.k) : oz, t, h: durum.h, k: durum.k, azHareket: O.azHareket, tirman: !!durum.tirman });
  yildiz.material.opacity = Math.min(1, Math.max(0.0, (durum.h - 12) / 35)); gokU.uH.value = durum.h;
  panelYaz(oz); grafikGuncelle(oz); etiketCiz();
});
