/* kati-3b.mjs — roket_kati_3b ana modülü: sahne, bölüm yöneticisi, denetimler, etiketler, panel.
 * Bölüm modülleri (bolum-*.mjs) aynı sözleşmeyi uygular: kur(ctx) → { grup, cekim(i), etiketler(i), guncelle(t, ui),
 * secimDegisti(i), kesitAyarla(b), patlatAyarla(b), kaynak, ozet, donukT, sure, dizi? }. Geometri ilk ziyarette kurulur.
 * Zaman: bölüm saati ts; ?export=1&t= → ts = t (belirleyici kare); azaltılmış hareket → ts = donukT (sabit, etkileşimli). */
import { THREE, ortam, kurSahne, kameraYonetmeni, pivotKay, dongu, zemin } from '../roket_3b_ortak/sahne.mjs';
import { malzemeler } from '../roket_3b_ortak/malzeme.mjs';
import { studyoOrtami } from '../core/studyo-ortami.mjs';
import { etiketKatmani } from '../roket_parca_3b/etiket.mjs';
import { BOLUMLER } from './bolumler.mjs';

const O = ortam();
const kap = document.getElementById('r3-sahne');
const S = kurSahne(kap, { DISA: O.DISA, arkaPlan: 'studyo', pozlama: 1.05, ortamGuc: 2.4, bloom: { guc: 0.7 } });
/* metal parıltısı (ortam yansıması) bloom'a girmesin: eşik yalnız alev, plüm ve akkor yüzeyin (≫ 1) üstünde */
S.ayar.bloom.esik.value = 1.5; S.ayar.bloom.diz.value = 0.4;
/* yakın çekim parça sahnesi: oda duvarı daha açık (koyu oda metal yüzeyleri siyaha düşürüyordu; softbox'lar aynı) */
S.scene.environment = studyoOrtami(THREE, S.renderer, { yukari: 'y', guc: 1.0, oda: 0x343840 });
const Y = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
const M = malzemeler(THREE);
const zem = zemin(THREE, { r: 6, y: 0, renk: 0x07080a }); S.scene.add(zem);
/* zemin yalnız gölge ve temas için: sığ bakışta arka kenar ışığının ve ortamın aynasal yansıması (Fresnel) fonu açık griye
 * çeviriyor, başlık bloğu ve sol etiketler okunmuyordu. Aynasal yansıması olmayan (Lambert) koyu zemin fonu koyu tutar,
 * temas gölgesi yine düşer (perde ya da gradyan değil, malzeme). */
{ const e = zem.material; zem.material = new THREE.MeshLambertMaterial({ color: 0x15171b, alphaMap: e.alphaMap, transparent: true, depthWrite: false }); e.dispose(); }
const $ = (id) => document.getElementById(id);
S.scene.add(S.kamera);   // kamera çocuğu olan grafik paneli (bölüm HUD'ı) çizilsin
const E = etiketKatmani({ kap, ul: $('r3-etiketler'), svg: $('r3-liderler'), baslik: kap.querySelector('.r3-baslik-blok') });

const ui = { k1: null, k2: null, k1Elle: false, k2Elle: false, secim: 0, kesit: true, patlat: false, oynuyor: !O.azHareket };
const kurulu = new Map();
let B = null, tanim = null, ts = 0, sonPanel = -1, D = null;

function bolumAc(id, { gecis = true } = {}) {
  tanim = BOLUMLER.find(b => b.id === id) ?? BOLUMLER[0];
  for (const b of kurulu.values()) b.grup.visible = false;
  if (!kurulu.has(tanim.id)) { const yeni = tanim.kur({ THREE, M, S, O }); S.scene.add(yeni.grup); kurulu.set(tanim.id, yeni); }
  B = kurulu.get(tanim.id); B.grup.visible = true;
  ui.secim = Number(O.q.get('tur') ?? B.varsayilan ?? 0) || 0; ui.k1Elle = ui.k2Elle = false;
  ui.kesit = B.kesitVar !== false && O.q.get('kesit') !== '0'; ui.patlat = (O.q.get('patlat') ?? (B.patlatVarsayilan ? '1' : '0')) === '1' && !!B.patlatVar;
  /* ortam().t, t parametresi yokken de 0 döner (Number(null) = 0): export dışında yok sayılır */
  ts = O.DISA ? (O.t ?? 0) : O.azHareket ? B.donukT ?? 0 : 0;
  ui.oynuyor = !O.azHareket;
  $('r3-ust-yazi').textContent = tanim.ustYazi; $('r3-baslik').textContent = tanim.baslik; $('r3-alt-baslik').textContent = tanim.altBaslik;
  document.title = `${tanim.baslik} · Katı Yakıtlı Roket Motoru 3B`;
  for (const a of document.querySelectorAll('#r3-nav a')) { const on = a.getAttribute('href') === `?sahne=${tanim.id}`; if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
  B.secimDegisti?.(ui.secim); B.kesitAyarla?.(ui.kesit); B.patlatAyarla?.(ui.patlat);
  denetimKur();
  cekim(gecis);
  if (B.isik) S.golgeKutusu(B.isik.merkez, B.isik.r);
  $('k3-kaynak').innerHTML = B.kaynak;
  sonPanel = -1;
  D?.ciz();
}
/* döndürme ekseni model merkezinde: sığdırmanın hedef kaydırması görüntü kaydırmasına aktarılır (sahne.mjs pivotKay) */
function cekim(gecis) {
  const c0 = B.cekim(ui.secim), c = c0.kutu?.isBox3 ? pivotKay(THREE, S.kamera, c0, c0.kutu.getCenter(new THREE.Vector3())) : { ...c0, kay: [0, 0] };
  Y.git({ hedef: c.hedef, konum: c.konum, kay: c.kay, sure: gecis ? 1.6 : 0 }); E.kur(B.etiketler(ui.secim), c.kutu ?? null);
}

/* ── denetimler: bölüm tanımından (en çok 2 kaydırıcı, 1 seçim kümesi ≤ 5, kesit/patlat) ── */
function kaydiriciKur(n, d) {
  const kapEl = $(`k3-k${n}-kap`), inp = $(`k3-k${n}`), cik = $(`k3-k${n}-cik`);
  kapEl.hidden = !d; ui[`k${n}`] = null; if (!d) return;
  $(`k3-k${n}-ad`).textContent = d.ad; inp.min = d.min; inp.max = d.max; inp.step = d.adim; inp.value = d.deger;
  inp.setAttribute('aria-label', d.ad);
  ui[`k${n}`] = Number(d.deger); cik.textContent = d.bicim(Number(d.deger));
}
function denetimKur() {
  kaydiriciKur(1, B.k1); kaydiriciKur(2, B.k2);
  const fs = $('k3-secim'), etiketler = fs.querySelectorAll('label');
  fs.hidden = !B.secenekler?.length;
  etiketler.forEach((l, i) => { const ad = B.secenekler?.[i]; l.hidden = !ad; if (ad) { l.querySelector('span').textContent = ad; l.querySelector('input').checked = i === ui.secim; } });
  fs.querySelector('legend').textContent = B.secimAdi ?? 'Tür';
  $('k3-kesit').hidden = B.kesitVar === false; $('k3-kesit').setAttribute('aria-pressed', String(ui.kesit));
  $('k3-patlat').hidden = !B.patlatVar; $('k3-patlat').textContent = B.patlatAd ?? 'Seçenek'; $('k3-patlat').setAttribute('aria-pressed', String(ui.patlat));
  dugmeYaz();
}
function dugmeYaz() {
  const d = $('r3-oynat');
  if (ui.oynuyor) d.textContent = 'Duraklat';
  else if (B?.dizi) d.textContent = ts >= B.dizi.bitis ? 'Yeniden çalıştır' : ts > 0.05 ? 'Sürdür' : 'Çalıştır';
  else d.textContent = 'Oynat';
}
$('r3-oynat').addEventListener('click', () => {
  if (B?.dizi && !ui.oynuyor && ts >= B.dizi.bitis) ts = 0;
  ui.oynuyor = !ui.oynuyor; if (ui.oynuyor) ui.k1Elle = ui.k2Elle = false;
  if (O.azHareket && ui.oynuyor) { ui.oynuyor = false; ts = B.donukT ?? ts; }
  dugmeYaz(); D.ciz();
});
for (const n of [1, 2]) {
  $(`k3-k${n}`).addEventListener('input', (e) => {
    const v = Number(e.target.value), d = B[`k${n}`]; ui[`k${n}`] = v; ui[`k${n}Elle`] = true; $(`k3-k${n}-cik`).textContent = d.bicim(v);
    if (d.duraklatir !== false) { ui.oynuyor = false; dugmeYaz(); }
    D.ciz();
  });
}
$('k3-secim').addEventListener('change', (e) => { ui.secim = Number(e.target.value); ui.k1Elle = ui.k2Elle = false; B.secimDegisti?.(ui.secim); denetimKur(); cekim(true); sonPanel = -1; D.ciz(); });
$('k3-kesit').addEventListener('click', () => { ui.kesit = !ui.kesit; $('k3-kesit').setAttribute('aria-pressed', String(ui.kesit)); B.kesitAyarla?.(ui.kesit); D.ciz(); });
$('k3-patlat').addEventListener('click', () => { ui.patlat = !ui.patlat; $('k3-patlat').setAttribute('aria-pressed', String(ui.patlat)); B.patlatAyarla?.(ui.patlat); D.ciz(); });
for (const a of document.querySelectorAll('#r3-nav a')) a.addEventListener('click', (e) => {
  e.preventDefault(); const id = new URLSearchParams(a.getAttribute('href').slice(1)).get('sahne');
  const q = new URLSearchParams(location.search); q.set('sahne', id); q.delete('tur'); history.pushState(null, '', `?${q}`); O.q.delete('tur');
  bolumAc(id);
});
addEventListener('popstate', () => bolumAc(new URLSearchParams(location.search).get('sahne') ?? 'taneler'));

/* ── panel ── */
/* zamanla sürülen kaydırıcı: elle tutulmuyorsa o anın değerini gösterir (bölüm guncelle → k1 / k2) */
function kaydiriciEsitle(p) {
  for (const n of [1, 2]) {
    const v = p[`k${n}`], d = B[`k${n}`];
    if (v == null || !d || ui[`k${n}Elle`]) continue;
    $(`k3-k${n}`).value = v; $(`k3-k${n}-cik`).textContent = d.bicim(v);
  }
}
function panelYaz(p) {
  kaydiriciEsitle(p);
  $('k3-ad').textContent = p.ad ?? tanim.baslik; $('k3-ozet').textContent = p.ozet ?? '';
  const dl = $('k3-sayi'); dl.textContent = '';
  for (const [k, v] of p.sayilar ?? []) { const dt = document.createElement('dt'), dd = document.createElement('dd'); dt.textContent = k; dd.textContent = v; dl.append(dt, dd); }
  $('r3-faz').innerHTML = p.faz ?? '';
}

bolumAc(O.sahne ?? 'taneler', { gecis: false });
/* boyut değişimi tuvali temizler (setSize): export karesinde de yeniden çiz (kurSahne gözlemcisinden SONRA kaydolur) */
new ResizeObserver(() => D?.ciz()).observe(kap);
D = dongu(S, O, (_t, dt) => {
  Y.adim(dt);
  if (!O.DISA && !O.azHareket && ui.oynuyor) {
    ts += Math.max(0, dt);   // ilk rAF zaman damgası kurulum anından önce olabilir (negatif dt)
    if (B.dizi && ts >= B.dizi.bitis) { ts = B.dizi.bitis; ui.oynuyor = false; dugmeYaz(); }
    else if (B.sure && !B.dizi) ts %= B.sure;
  }
  const p = B.guncelle(ts, ui);
  E.guncelle(S.kamera, THREE);
  const simdi = performance.now();
  if (p && (O.DISA || simdi - sonPanel > 200)) { panelYaz(p); sonPanel = simdi; }
});
