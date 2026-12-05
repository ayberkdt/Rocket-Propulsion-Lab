/* lule-akis.mjs — LÜLE AKIŞI 3B: sıkışma, boğaz, genleşme ve ayrılma (ana modül).
 *
 * URL: ?sahne=sikisma|bogaz|genlesme|eksik|uyumlu|asiri|ayrilma  &h=0…80 (km)  &eps=8…50  &yakit=kerolox|metalox|hidrolox
 *      &kesit=0 (kapalı motor)  &tirmanis=1 (irtifa taraması açık)  &export=1&t=<s> (belirleyici durağan kare)
 * Motor yatık durur: motor grubunun yerel +Y'si (enjektör) dünya −X'e bakar; akış ve plüm +X yönünde (soldan sağa okunur).
 * Sayılar lule-model.mjs'ten (o da roket_motor_ortak/{fizik,lule}.mjs ve roket_3b_ortak/plum.mjs'ten). */
import { THREE, ortam, kurSahne, kameraYonetmeni, dongu } from '../roket_3b_ortak/sahne.mjs';
import { malzemeler } from '../roket_3b_ortak/malzeme.mjs';
import { plumKur } from '../roket_3b_ortak/plum.mjs';
import { ortamBasinci } from '../roket_motor_ortak/lule.mjs';
import { ondalik } from '../roket_motor_ortak/renk.mjs';
import * as L from './lule-model.mjs';
import { motorKur } from './lule-motor.mjs';
import { akisKur } from './lule-akis-gpu.mjs';
import { BOLUMLER, panelKur, grafikKur, lejantKur, etiketKatmani } from './lule-arayuz.mjs';

const $ = (s) => document.getElementById(s);
const O = ortam();
const q = O.q;
const sahneEl = $('r3-sahne');
const S = kurSahne(sahneEl, { DISA: O.DISA, arkaPlan: 'uzay', pozlama: 1.05, bloom: { guc: 0.85, esik: 1.0, diz: 0.55 } });
const Y = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
const M = malzemeler(THREE);
S.kontrol.minDistance = 0.35; S.kontrol.maxDistance = 22;

/* ── durum ── */
const kel = (v, a, b, d) => (Number.isFinite(v) ? Math.min(b, Math.max(a, v)) : d);
const D = {
  bolum: BOLUMLER.find((b) => b.id === O.sahne) ?? BOLUMLER[0],
  eps: q.has('eps') ? Math.round(kel(Number(q.get('eps')), L.TASARIM.epsMin, L.TASARIM.epsMax, L.TASARIM.eps)) : L.TASARIM.eps,
  h: null, yakit: L.YAKITLAR[q.get('yakit')] ? q.get('yakit') : 'kerolox',
  kesit: q.get('kesit') !== '0', tirmanis: q.get('tirmanis') === '1', tirT: 0, duraklat: false,
};
const PHI_C = 0.3;                                    // açık dilimin ortası (kamera tarafı, hafif yukarı)

/* ── sahne kökü: yatık motor + gökyüzü ── */
const kok = new THREE.Group(); kok.rotation.z = Math.PI / 2; S.scene.add(kok);
S.scene.background = null;
const gokU = { uUst: { value: new THREE.Color() }, uUfuk: { value: new THREE.Color() } };
const gok = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), new THREE.ShaderMaterial({
  uniforms: gokU, side: THREE.BackSide, depthWrite: false, toneMapped: false,
  vertexShader: 'varying vec3 vY; void main(){ vY = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: 'uniform vec3 uUst, uUfuk; varying vec3 vY; void main(){ gl_FragColor = vec4(mix(uUfuk, uUst, smoothstep(-0.25, 0.7, vY.y)), 1.0); }',
}));
gok.renderOrder = -10; gok.userData.source = 'gökyüzü: irtifayla kararan atmosfer (gösterim renkleri)';
S.scene.add(gok);
const yildiz = S.yildizEkle({ n: 2600, r: 800, tohum: 11 }); yildiz.material.transparent = true;
S.golgeKutusu([0.3, 0, 0], 1.6);
S.isiklar.kenar.intensity = 1.9;

/* ── kurulum (ε değişince yeniden) ── */
let geo, ist, tab, motor, akis, plum, kurulu = null, ozet;
function kur() {
  if (motor) { kok.remove(motor.grup); motor.dispose(); }
  if (akis) { kok.remove(akis.grup); akis.dispose(); }
  if (plum) { kok.remove(plum.mesh); plum.mesh.geometry.dispose(); plum.mesh.material.dispose(); }
  const g = L.gYakit(D.yakit);                         // yakıtın etkin denge γ'sı (plum-fizik YAKIT_GAZ)
  geo = L.geometri(D.eps); ist = L.istasyonlar(geo, { g }); tab = L.akisTablolari(geo, { g });
  motor = motorKur(THREE, M, geo, { kesit: D.kesit, phiMerkez: PHI_C });
  akis = akisKur(THREE, { tab, geo, g, ses: L.sesCizgisi(geo, { g }), kappa: L.sesKappa(g), bas: motor.bas, aci: motor.aci });
  plum = plumKur(THREE, { re: geo.re, uzunluk: geo.re * 24, uzunlukMaks: geo.re * 64, yakit: L.YAKITLAR[D.yakit].plum, parlak: 0.17, adim: 64 });
  plum.mesh.position.y = -geo.L;
  kok.add(motor.grup, akis.grup, plum.mesh);
  akis.grup.visible = D.kesit;
  const yildizOran = (2 / (g + 1));
  ozet = { g, Moda: ist[0].M, pYildiz: yildizOran ** (g / (g - 1)), TYildiz: yildizOran, At: geo.At, thetaN: geo.thetaN, thetaE: geo.thetaE,
    eps: D.eps, rhoCikis: ist.at(-1).rhoOran / ist[0].rhoOran, hUyum: L.uyumIrtifasi(geo, { g }) };
  grafik.ciz(L.cfEgrisi(geo, { g }), ozet.hUyum);
  kurulu = `${D.eps}|${D.yakit}`;
}

/* ── arayüz ── */
const panel = panelKur();
const grafik = grafikKur($('la-grafik'));
lejantKur(document.querySelector('.la-lejant'));
const etiket = etiketKatmani($('r3-etiketler'), $('r3-liderler'));
const navA = [...document.querySelectorAll('#r3-nav a')];
const hGir = $('la-h'), hCik = $('la-h-cikti'), eGir = $('la-eps'), eCik = $('la-eps-cikti'), tirBtn = $('la-tirmanis'), kesBtn = $('la-kesit');

/** Bölüm irtifa kuralı → km */
function bolumIrtifasi(b) {
  if (typeof b.h === 'number') return b.h;
  if (b.h === 'uyum') return ozet.hUyum;
  const pe = L.durum(geo, { h: 0, yakit: D.yakit }).pe, hedef = pe / b.h.oran;          // pa = pe / oran
  if (hedef >= ortamBasinci(0)) return 0;
  let a = 0, c = 86; for (let i = 0; i < 50; i++) { const m = 0.5 * (a + c); if (ortamBasinci(m) > hedef) a = m; else c = m; }
  return Math.round(0.5 * (a + c) * 2) / 2;
}
function urlYaz() {
  if (O.DISA) return;
  const p = new URLSearchParams(location.search);
  p.set('sahne', D.bolum.id); p.set('h', String(Math.round(D.h * 10) / 10)); p.set('eps', String(D.eps)); p.set('yakit', D.yakit);
  if (D.kesit) p.delete('kesit'); else p.set('kesit', '0');
  if (D.tirmanis) p.set('tirmanis', '1'); else p.delete('tirmanis');
  history.replaceState(null, '', `${location.pathname}?${p}`);
}
function bolumAc(b, { kamera = true, irtifa = true, sure = 2.0 } = {}) {
  D.bolum = b;
  if (b.id === 'ayrilma' && !L.durum(L.geometri(D.eps), { h: 0, yakit: D.yakit }).ayrik) { D.eps = L.TASARIM.eps; }
  if (kurulu !== `${D.eps}|${D.yakit}`) kur();
  if (irtifa) { D.h = bolumIrtifasi(b); D.tirmanis = false; }
  for (const a of navA) { if (a.dataset.sahne === b.id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
  $('r3-ust-yazi').textContent = b.ust; $('r3-baslik').textContent = b.baslik; $('r3-alt-baslik').textContent = b.alt;
  akis.gorunum(b.gor);
  if (kamera) Y.git({ ...b.kamera, sure });
  arayuzEsle(); urlYaz();
}
function arayuzEsle() {
  hGir.value = String(D.h); hCik.textContent = `${ondalik(D.h, 1)} km`;
  eGir.value = String(D.eps); eCik.textContent = String(D.eps);
  tirBtn.textContent = D.tirmanis ? 'Tırmanışı durdur' : 'Tırmanış'; tirBtn.setAttribute('aria-pressed', String(D.tirmanis));
  kesBtn.setAttribute('aria-pressed', String(D.kesit));
  for (const r of document.querySelectorAll('input[name="yakit"]')) r.checked = r.value === D.yakit;
}

for (const a of navA) a.addEventListener('click', (e) => { e.preventDefault(); bolumAc(BOLUMLER.find((b) => b.id === a.dataset.sahne)); });
hGir.addEventListener('input', () => { D.h = Number(hGir.value); D.tirmanis = false; arayuzEsle(); urlYaz(); });
let epsBekle = 0;
eGir.addEventListener('input', () => {
  D.eps = Number(eGir.value); eCik.textContent = String(D.eps);
  clearTimeout(epsBekle); epsBekle = setTimeout(() => { if (kurulu !== `${D.eps}|${D.yakit}`) { kur(); akis.gorunum(D.bolum.gor); } urlYaz(); }, 90);
});
for (const r of document.querySelectorAll('input[name="yakit"]')) r.addEventListener('change', () => { D.yakit = r.value; kur(); akis.gorunum(D.bolum.gor); urlYaz(); });   // γ yakıta bağlı: M(x) tabloları yeniden
kesBtn.addEventListener('click', () => { D.kesit = !D.kesit; kur(); akis.gorunum(D.bolum.gor); arayuzEsle(); urlYaz(); });
/* Tırmanış: 0 → 80 km, 32 s, h = 80·u^1,8 (alçakta yavaş: rejimler orada değişir). Azaltılmış harekette rejim rejim atlar. */
const TIR_SURE = 32, tirH = (u) => 80 * Math.pow(u, 1.8), tirU = (h) => Math.pow(Math.max(0, h) / 80, 1 / 1.8);
const RM_ADIM = [0, 5, 10, 20, 40, 80];
tirBtn.addEventListener('click', () => {
  if (O.azHareket) { D.tirmanis = false; D.h = RM_ADIM.find((h) => h > D.h + 0.01) ?? 0; arayuzEsle(); urlYaz(); cizici.ciz(); return; }
  D.tirmanis = !D.tirmanis;
  if (D.tirmanis) { if (D.h >= 79.5) D.h = 0; D.tirT = tirU(D.h) * TIR_SURE; Y.git({ konum: [-0.9, 2.1, 7.4], hedef: [2.9, -0.1, 0], sure: 2.4 }); }
  arayuzEsle(); urlYaz();
});

/* ── etiket çapaları (yerel motor uzayı → dünya) ── */
const v3 = new THREE.Vector3();
const icNokta = (x, eta, phi = PHI_C) => { const r = eta * geo.R(Math.min(x, geo.L)); return new THREE.Vector3(r * Math.sin(phi), -x, r * Math.cos(phi)); };
const plumNokta = (s, r, phi = Math.PI / 2) => new THREE.Vector3(r * Math.sin(phi), -geo.L - s, r * Math.cos(phi));
function etiketler(d) {
  const k = L.sesKappa(ozet.g) * geo.rt, cap = motor.capa;
  const md = d.machDiski, my = d.plum.machYansimasi, yp = d.yapi ?? {}, Ls = yp.L1 ?? d.Ls ?? geo.re * 4;
  const odak = yp.xEksen && yp.L1 ? Math.min(0.6, Math.max(0.2, yp.xEksen / yp.L1)) : 0.383;
  const T = {
    enjektor: { p: cap.enjektor, ad: 'Enjektör yüzü', alt: 'delik halkaları (doku gösterim)', dx: -40, dy: -70 },
    odaGaz: { p: icNokta(geo.xEnj + 0.14, 0.35), ad: 'Oda gazı', alt: `M ≈ ${ondalik(ist[0].M, 2)} · T ≈ T0`, dx: -30, dy: 80 },
    yakinsak: { p: icNokta(-0.09, 0.4), ad: 'Yakınsak bölüm', alt: 'M 0,3 → 1 · p ve T düşer', dx: 40, dy: 90 },
    gomlek: { p: new THREE.Vector3(Math.sin(motor.bas) * (geo.rc + 0.016), -geo.xEnj - 0.24, Math.cos(motor.bas) * (geo.rc + 0.016)), ad: 'Kesit: bakır gömlek · kanal · ceket', alt: 'rejeneratif soğutma', dx: 30, dy: -80 },
    sesYuzeyi: { p: icNokta(k * 0.5, 0.5), ad: 'Ses yüzeyi (M = 1)', alt: `p* = ${ondalik(ozet.pYildiz, 3)}·p0 · T* = ${ondalik(ozet.TYildiz, 3)}·T0 (eğrilik gösterim)`, dx: 60, dy: -90 },
    bogazDuvar: { p: new THREE.Vector3(Math.sin(motor.bas) * geo.rt, 0, Math.cos(motor.bas) * geo.rt), ad: 'Boğaz duvarı', alt: `rt = ${ondalik(geo.rt * 100, 0)} cm · M = 1 biraz önce`, dx: -60, dy: 80 },
    sesEksen: { p: icNokta(k, 0), ad: 'Eksende M = 1', alt: `boğazın ${ondalik(k * 1000, 0)} mm ardında`, dx: 50, dy: 90 },
    iraksak: { p: icNokta(geo.L * 0.55, 0.4), ad: 'Iraksak çan', alt: `M 1 → ${ondalik(d.Me, 2)} · Te ≈ ${Math.round(d.yapi?.Te ?? 0)} K`, dx: 30, dy: 90 },
    tup: { p: cap.tup, ad: 'Boru cidarı', alt: `${132} tüp · yakıt odaya akar`, dx: 20, dy: -80 },
    manifold: { p: cap.manifold, ad: 'Yakıt giriş manifoldu', alt: 'çıkış dudağında', dx: 40, dy: 50 },
    ggEgzoz: { p: cap.ggEgzoz, ad: 'Türbin egzozu', alt: 'gaz jeneratörü çevrimi', dx: 30, dy: 70 },
    yelpaze: { p: plumNokta(0.25 * geo.re, geo.re * 1.12), ad: 'Prandtl–Meyer yelpazesi', alt: `δ = ν(Mj) − ν(Me) = ${ondalik(d.sinirAci * 180 / Math.PI, 1)}°`, dx: -20, dy: -80 },
    fici: { p: md ? plumNokta(md.x * 0.55, Math.max(md.r, geo.re) * 1.05) : plumNokta(geo.re * 3, geo.re), ad: 'Fıçı şoku', alt: 'yansıyan dalgaların zarfı · içi genleşip soğur', dx: 30, dy: -80 },
    machDiski: { p: md ? plumNokta(md.x, 0) : plumNokta(geo.re * 6, 0), ad: 'Mach diski', alt: md ? `xM = ${ondalik(md.x, 1)} m · Ø ${ondalik(2 * md.r, 1)} m (Ashkenas–Sherman, Addy)` : '', dx: 20, dy: 110 },
    paralel: { p: plumNokta(geo.re * 2.2, geo.re * 1.02), ad: 'Jet sınırı ≈ paralel', alt: 'pe = pa: basınç sıçraması yok', dx: -10, dy: -80 },
    hucre: { p: plumNokta(Ls, 0), ad: 'Hücre sonu', alt: `L1 = ${ondalik(Ls, 2)} m (Pack) · ort. ${ondalik(yp.Lort ?? Ls, 2)} m`, dx: 20, dy: 100 },
    dudakSoku: { p: plumNokta(0.12 * Ls, geo.re * 0.9), ad: 'Dudak şoku (eğik)', alt: yp.beta ? `β = ${ondalik(yp.beta * 180 / Math.PI, 1)}° · jet ${ondalik(yp.theta * 180 / Math.PI, 1)}° içe (θ–β–M)` : `jet ${ondalik(-d.sinirAci * 180 / Math.PI, 0)}° içe döner`, dx: -30, dy: -80 },
    elmas: { p: plumNokta(Ls * (1 + odak * (yp.q ?? 1)), 0), ad: 'Şok elması', alt: `L1 = ${ondalik(Ls, 2)} m (Pack) · ort. ${ondalik(yp.Lort ?? Ls, 2)} m`, dx: 10, dy: 100 },
    machYansima: { p: plumNokta(my ? my.x : 0.4 * Ls, 0), ad: 'Mach yansıması', alt: my?.xEksen ? `x ≈ ${ondalik(my.x, 2)} m (düz şok) · çap gösterim` : 'küçük disk (konum ve çap gösterim)', dx: 20, dy: -100 },
    ayrilmaHalka: { p: d.ayrilma ? icNokta(d.ayrilma.x, 0.97, PHI_C + 0.55) : null, ad: 'Ayrılma (Summerfield)', alt: d.ayrilma ? `ε = ${ondalik(d.ayrilma.eps, 1)} · pw = 0,4·pa${d.ayrilma.bant?.[0] ? ` (0,25·pa: ε ${ondalik(d.ayrilma.bant[0], 1)})` : ''}` : '', dx: -40, dy: -90 },
    schmucker: { p: d.schmucker && d.schmucker.x < geo.L ? icNokta(d.schmucker.x, 0.97, PHI_C - 0.5) : null, ad: 'Schmucker ölçütü', alt: d.schmucker ? `ε = ${ondalik(d.schmucker.eps, 1)}` : '', dx: 40, dy: 90 },
    geriAkis: { p: d.ayrilma ? icNokta(0.5 * (d.ayrilma.x + geo.L), 0.9, PHI_C) : null, ad: 'Geri akış: ortam havası', alt: 'dudaktan içeri çekilir', dx: 40, dy: 80 },
  };
  const W = sahneEl.clientWidth, H = sahneEl.clientHeight, kutu = sahneEl.getBoundingClientRect();
  const engel = (s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r && r.width ? { x: r.left - kutu.left, y: r.top - kutu.top, w: r.width, h: r.height } : null; };
  const maddeler = [];
  if (D.kesit || !['enjektor', 'odaGaz', 'yakinsak', 'sesYuzeyi', 'sesEksen', 'iraksak', 'geriAkis', 'ayrilmaHalka', 'schmucker'].some((x) => D.bolum.etiket.includes(x))) {
    for (const ad of D.bolum.etiket) {
      const t = T[ad]; if (!t?.p) continue;
      v3.copy(t.p); kok.localToWorld(v3); v3.project(S.kamera);
      if (v3.z > 1) continue;
      maddeler.push({ k: ad, ad: t.ad, alt: t.alt, x: (v3.x * 0.5 + 0.5) * W, y: (-v3.y * 0.5 + 0.5) * H, dx: t.dx, dy: t.dy });
    }
  }
  etiket(maddeler, W, H, [engel('.r3-baslik-blok'), engel('.la-lejant')].filter(Boolean));
}

/* ── kare güncellemesi ── */
let sonPanel = -1, sonDurum = null;
const gokRenk = (h) => {
  const k = Math.min(1, Math.max(0, h / 45)), s = 1 - Math.pow(k, 0.7);
  gokU.uUfuk.value.setRGB(0.004 + 0.022 * s, 0.006 + 0.032 * s, 0.011 + 0.05 * s);
  gokU.uUst.value.setRGB(0.002 + 0.006 * s, 0.003 + 0.011 * s, 0.006 + 0.024 * s);
  yildiz.material.opacity = Math.min(1, Math.max(0, (h - 12) / 30));
};
/* akış zamanı: döngü saatinden ayrı tutulur ki Boşluk tuşu izleri ve plüm dokusunu duraklatabilsin (dışa aktarımda t'nin kendisi) */
let akisT = O.t ?? 0;
function adim(t, dt) {
  Y.adim(dt);
  akisT = O.DISA ? t : akisT + (D.duraklat ? 0 : dt);
  if (D.tirmanis) {
    if (O.DISA) D.h = tirH(((t % TIR_SURE) + TIR_SURE) % TIR_SURE / TIR_SURE);
    else { D.tirT = (D.tirT + dt) % TIR_SURE; D.h = Math.round(tirH(D.tirT / TIR_SURE) * 10) / 10; }
  }
  const d = L.durum(geo, { h: D.h, yakit: D.yakit });
  sonDurum = d;
  akis.durumAyarla(d); akis.zaman(akisT);
  plum.guncelle(d.plum, { zaman: akisT });
  gokRenk(D.h);
  const simdi = performance.now();
  if (simdi - sonPanel > 120 || dt === 0) {
    sonPanel = simdi;
    panel(d, ozet, D.bolum);
    grafik.isaretle(D.h, d.CF);
    if (D.tirmanis) { hGir.value = String(D.h); hCik.textContent = `${ondalik(D.h, 1)} km`; }
  }
  etiketler(d);
}

kur();
bolumAc(D.bolum, { kamera: true, irtifa: true, sure: 0 });
if (q.has('h')) { D.h = kel(Number(q.get('h')), 0, 80, D.h); arayuzEsle(); urlYaz(); }
if (q.get('tirmanis') === '1' && !O.azHareket) { D.tirmanis = true; D.tirT = tirU(D.h) * TIR_SURE; arayuzEsle(); urlYaz(); }
const cizici = dongu(S, O, adim);
/* Boşluk: akış izlerini ve plüm dokusunu duraklat / sürdür (WCAG 2.2.2; görünür düğme eylem bütçesini aşardı).
   Odak bir girdi, düğme ya da bağlantıdayken tuşun kendi işi bozulmaz. */
const ipucu = $('la-ipucu');
const ipucuYaz = () => { ipucu.textContent = O.azHareket ? 'Hareket azaltıldı: akış durağan' : D.duraklat ? 'Akış duraklatıldı · Boşluk: sürdür' : 'Boşluk: akışı duraklat'; };
ipucuYaz();
document.addEventListener('keydown', (e) => {
  if (e.key !== ' ' || e.repeat || O.azHareket || e.target.closest?.('input, button, a, select, textarea, summary, [contenteditable]')) return;
  D.duraklat = !D.duraklat; ipucuYaz(); e.preventDefault();
});
/* ok tuşları bölümler arasında gezer (odak gezinti çubuğundayken) */
$('r3-nav').addEventListener('keydown', (e) => {
  if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
  const i = BOLUMLER.indexOf(D.bolum), j = (i + (e.key === 'ArrowRight' ? 1 : BOLUMLER.length - 1)) % BOLUMLER.length;
  bolumAc(BOLUMLER[j]); navA[j].focus(); e.preventDefault();
});
window.__luleAkis = { D, S, kok, durum: () => sonDurum };   // denetim/hata ayıklama için salt okunur bakış
