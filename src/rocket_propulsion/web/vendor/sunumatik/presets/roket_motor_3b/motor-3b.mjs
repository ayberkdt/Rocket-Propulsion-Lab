/* motor-3b.mjs — roket_motor_3b ana modülü: sahne, bölüm yöneticisi, alt şerit denetimleri, panel ayarları, etiketler.
 * roket_parca_3b/parca-3b.mjs kabuğunun uyarlaması (2026-12-05). Bölüm modülleri (bolum-*.mjs) şu sözleşmeyi uygular:
 *   kur(ctx) → { grup, secenekler, secimAdi, varsayilan, kesitVar, sure, donukT, k1?, isik, kaynak,
 *               urlSecim?(q) → indis, secimDegisti(i), kesitAyarla(b), cekim(i), etiketler(i), guncelle(t, ui),
 *               ekKur?(el, { yenile, baslik }) — panelde bölüme özgü ayarlar (kaydırıcı, seçim, grafik, tablo) }
 * Geometri ilk ziyarette kurulur. Zaman: bölüm saati ts; ?export=1&t= → ts = t; azaltılmış hareket → ts = donukT. */
import { THREE, ortam, kurSahne, kameraYonetmeni, pivotKay, dongu, zemin } from '../roket_3b_ortak/sahne.mjs';
import { malzemeler } from '../roket_3b_ortak/malzeme.mjs';
import { studyoOrtami } from '../core/studyo-ortami.mjs';
import { etiketKatmani } from './etiket.mjs';
import { BOLUMLER } from './bolumler.mjs';   // bölüm modülleri ilk ziyarette yüklenir (dinamik import): ilk açılışta yalnız o bölümün parçaları iner

const O = ortam();
const kap = document.getElementById('r3-sahne');
const S = kurSahne(kap, { DISA: O.DISA, arkaPlan: 'studyo', pozlama: 1.05, ortamGuc: 2.4, bloom: { guc: 0.7 } });
S.ayar.bloom.esik.value = 1.5; S.ayar.bloom.diz.value = 0.4;   // metal parıltısı bloom'a girmesin: eşik alev ve akkorun üstünde
S.scene.environment = studyoOrtami(THREE, S.renderer, { yukari: 'y', guc: 1.0, oda: 0x343840 });
const Y = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
const M = malzemeler(THREE);
const zem = zemin(THREE, { r: 12, y: 0, renk: 0x07080a }); S.scene.add(zem);
/* aynasal yansımasız koyu zemin: sığ bakışta fon açık griye dönmesin (roket_parca_3b ile aynı gerekçe) */
{ const e = zem.material; zem.material = new THREE.MeshLambertMaterial({ color: 0x15171b, alphaMap: e.alphaMap, transparent: true, depthWrite: false }); e.dispose(); }
const $ = (id) => document.getElementById(id);
const E = etiketKatmani({ kap, ul: $('r3-etiketler'), svg: $('r3-liderler'), baslik: kap.querySelector('.r3-baslik-blok') });

const ui = { k1: null, k1Elle: false, secim: 0, kesit: true, oynuyor: !O.azHareket };
const kurulu = new Map();
let B = null, tanim = null, ts = 0, sonPanel = -1, D = null;
const yenile = () => { sonPanel = -1; D?.ciz(); };

let istek = 0, yukleniyor = false;   // yukleniyor: durum satırını panel güncellemesi ezmesin
async function bolumAc(id, { gecis = true } = {}) {
  const giris = BOLUMLER.find(b => b.id === id) ?? BOLUMLER[0], benim = ++istek;
  if (!kurulu.has(giris.id)) { yukleniyor = true; $('r3-faz').textContent = 'Bölüm yükleniyor…'; }   // ilk ziyaret: modül + geometri birkaç saniye sürebilir (Doherty)
  let t2;
  try { t2 = (await giris.yukle()).default; }
  catch (e) { if (benim === istek) { yukleniyor = false; $('r3-faz').textContent = 'Bölüm yüklenemedi: bağlantıyı denetleyip sayfayı yenileyin.'; } console.warn('bölüm yüklenemedi', giris.id, e); return; }
  if (benim !== istek) return;                                   // bu arada başka bölüm istendi
  yukleniyor = false;
  tanim = t2;
  for (const b of kurulu.values()) b.grup.visible = false;
  if (!kurulu.has(tanim.id)) { const yeni = tanim.kur({ THREE, M, S, O }); S.scene.add(yeni.grup); kurulu.set(tanim.id, yeni); }
  B = kurulu.get(tanim.id); B.grup.visible = true;
  ui.secim = B.urlSecim?.(O.q) ?? (Number(O.q.get('tur') ?? B.varsayilan ?? 0) || 0); ui.k1Elle = false;
  ui.kesit = B.kesitVar !== false && O.q.get('kesit') !== '0';
  ts = O.DISA ? (O.t ?? 0) : O.azHareket ? B.donukT ?? 0 : 0;   // ortam().t, t yokken 0 döner: export dışında yok sayılır
  ui.oynuyor = !O.azHareket;
  $('r3-ust-yazi').textContent = tanim.ustYazi; $('r3-baslik').textContent = tanim.baslik; $('r3-alt-baslik').textContent = tanim.altBaslik;
  document.title = `${tanim.baslik} · Gerçek Roket Motorları 3B`;
  for (const a of document.querySelectorAll('#r3-nav a')) { const on = a.getAttribute('href') === `?sahne=${tanim.id}`; if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
  B.secimDegisti?.(ui.secim); B.kesitAyarla?.(ui.kesit);
  denetimKur(); ekKur();
  cekim(gecis);
  if (B.isik) S.golgeKutusu(B.isik.merkez, B.isik.r);
  $('m3-kaynak').innerHTML = B.kaynak;
  sonPanel = -1;
  D?.ciz();
}
/* döndürme ekseni model merkezinde: sığdırmanın hedef kaydırması görüntü kaydırmasına aktarılır (sahne.mjs pivotKay) */
function cekim(gecis) {
  const c0 = B.cekim(ui.secim), c = c0.kutu?.isBox3 ? pivotKay(THREE, S.kamera, c0, c0.kutu.getCenter(new THREE.Vector3())) : { ...c0, kay: [0, 0] };
  Y.git({ hedef: c.hedef, konum: c.konum, kay: c.kay, sure: gecis ? 1.6 : 0 }); E.kur(B.etiketler(ui.secim), c.kutu ?? null);
}
function ekKur() {
  const kapEl = $('m3-ek-kap'), el = $('m3-ek'); el.textContent = '';
  kapEl.hidden = !B.ekKur; if (!B.ekKur) return;
  B.ekKur(el, { yenile, baslik: (t) => { $('m3-ek-baslik').textContent = t; }, cekimYenile: () => cekim(true) });
}

/* ── alt şerit: bir kaydırıcı, bir seçim kümesi (≤ 6, varsayılan işaretli), kesit ── */
function denetimKur() {
  const d = B.k1, kapEl = $('m3-k1-kap'), inp = $('m3-k1'), cik = $('m3-k1-cik');
  kapEl.hidden = !d; ui.k1 = null;
  if (d) { $('m3-k1-ad').textContent = d.ad; inp.min = d.min; inp.max = d.max; inp.step = d.adim; inp.value = d.deger; inp.setAttribute('aria-label', d.ad); const qk = Number(O.q.get('k1')), v0 = O.q.has('k1') && Number.isFinite(qk) ? Math.min(d.max, Math.max(d.min, qk)) : Number(d.deger);
    inp.value = v0; ui.k1 = v0; cik.textContent = d.bicim(v0); }   /* ?k1= kaydırıcının başlangıç değeri (kare ve paylaşım bağlantısı) */
  const fs = $('m3-secim'), etiketler = fs.querySelectorAll('label');
  fs.hidden = !B.secenekler?.length;
  etiketler.forEach((l, i) => { const ad = B.secenekler?.[i]; l.hidden = !ad; if (ad) { l.querySelector('span').textContent = ad; l.querySelector('input').checked = i === ui.secim; } });
  fs.querySelector('legend').textContent = B.secimAdi ?? 'Seçim';
  $('m3-kesit').hidden = B.kesitVar === false; $('m3-kesit').setAttribute('aria-pressed', String(ui.kesit));
  dugmeYaz();
}
function dugmeYaz() { $('r3-oynat').textContent = ui.oynuyor ? 'Duraklat' : 'Oynat'; }
$('r3-oynat').addEventListener('click', () => {
  ui.oynuyor = !ui.oynuyor; if (ui.oynuyor) ui.k1Elle = false;
  if (O.azHareket && ui.oynuyor) { ui.oynuyor = false; ts = B.donukT ?? ts; }
  dugmeYaz(); D.ciz();
});
$('m3-k1').addEventListener('input', (e) => {
  const v = Number(e.target.value); ui.k1 = v; ui.k1Elle = true; $('m3-k1-cik').textContent = B.k1.bicim(v);
  if (B.k1.duraklatir === true) { ui.oynuyor = false; dugmeYaz(); }
  yenile();
});
$('m3-secim').addEventListener('change', (e) => { ui.secim = Number(e.target.value); ui.k1Elle = false; B.secimDegisti?.(ui.secim); denetimKur(); ekKur(); cekim(true); yenile(); });
$('m3-kesit').addEventListener('click', () => { ui.kesit = !ui.kesit; $('m3-kesit').setAttribute('aria-pressed', String(ui.kesit)); B.kesitAyarla?.(ui.kesit); D.ciz(); });
for (const a of document.querySelectorAll('#r3-nav a')) a.addEventListener('click', (e) => {
  e.preventDefault(); const id = new URLSearchParams(a.getAttribute('href').slice(1)).get('sahne');
  const q = new URLSearchParams(location.search); q.set('sahne', id);
  for (const k of ['tur', 'yontem', 'odak', 'cevrim', 'ornek']) { q.delete(k); O.q.delete(k); }
  history.pushState(null, '', `?${q}`);
  bolumAc(id);
});
addEventListener('popstate', () => bolumAc(new URLSearchParams(location.search).get('sahne') ?? 'merlin'));

/* ── panel ── */
function panelYaz(p) {
  if (p.k1 != null && B.k1 && !ui.k1Elle) { $('m3-k1').value = p.k1; $('m3-k1-cik').textContent = B.k1.bicim(p.k1); }
  $('m3-ad').textContent = p.ad ?? tanim.baslik; $('m3-ozet').textContent = p.ozet ?? '';
  const dl = $('m3-sayi'); dl.textContent = '';
  for (const [k, v] of p.sayilar ?? []) { const dt = document.createElement('dt'), dd = document.createElement('dd'); dt.textContent = k; dd.textContent = v; dl.append(dt, dd); }
  $('r3-faz').innerHTML = p.faz ?? '';
}

await bolumAc(O.sahne ?? 'merlin', { gecis: false });
new ResizeObserver(() => D?.ciz()).observe(kap);   // boyut değişimi tuvali temizler: export karesinde de yeniden çiz
D = dongu(S, O, (_t, dt) => {
  Y.adim(dt);
  if (!B) return;                                                // ilk bölüm yüklenemediyse yalnız durum satırı kalır
  if (!O.DISA && !O.azHareket && ui.oynuyor) { ts += Math.max(0, dt); if (B.sure) ts %= B.sure; }
  const p = B.guncelle(ts, ui);
  E.guncelle(S.kamera, THREE);
  const simdi = performance.now();
  if (p && !yukleniyor && (O.DISA || simdi - sonPanel > 200)) { panelYaz(p); sonPanel = simdi; }
});
