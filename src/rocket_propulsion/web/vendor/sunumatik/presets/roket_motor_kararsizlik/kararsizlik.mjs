/* YANMA KARARSIZLIĞI — silindirik yanma odasının akustik modları (boyuna, teğetsel, radyal, birleşik).
 *
 * URL: ?mod=1L|2L|1T|1Td|2T|3T|1R|2R|1T1L|1R1L  &L=0.2…0.8 (m, oda boyu)  &export=1
 * Alan: p'(r, θ, z, t) = J_m(s_mn r/rc)/J_m(s_mn) · cos(jπz/L) · { cos mθ cos ωt (duran) | cos(mθ − ωt) (dönen) }
 * Frekans: f = (a/2π)√((s_mn/rc)² + (jπ/L)²) — NASA SP-194 Denk. 3.5.1-19; s_mn Tablo 3.5.1 (fizik.mjs enineOzdeger).
 * Görsel zaman gerçek frekansın ~1/2000'i: renk deseni ve düğüm çizgileri gerçektir, hız değildir. */
import * as THREE from 'three';
import { OrbitControls } from '../moon_advanced/vendor/controls/OrbitControls.js';
import { latheGeoY } from '../core/geometry-axis.mjs';
import { studyoOrtami } from '../core/studyo-ortami.mjs';
import { besselJ, enineOzdeger, akustikFrekans } from '../roket_motor_ortak/fizik.mjs';
import { RENK, ondalik } from '../roket_motor_ortak/renk.mjs';
import { serbestAlan, kutuKoseleri, kameraSigdir, etiketKatmani, etiketYerlestir } from '../roket_motor_ortak/etiket.mjs';

const kok = document.documentElement, q = new URLSearchParams(location.search), DISA = q.get('export') === '1';
const azHareket = DISA || matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = s => document.querySelector(s);
const SVGNS = 'http://www.w3.org/2000/svg';
const el = (ad, oz = {}, ic = '') => { const e = document.createElementNS(SVGNS, ad); for (const [k, v] of Object.entries(oz)) e.setAttribute(k, v); if (ic !== '') e.textContent = ic; return e; };
const sahneEl = $('#sahne'), tuvalEl = $('#rm-tuval');   // tuval başlık bloğunun altında kendi kabında

/* ── oda: roket_motor_alt_sistemler'deki temsilî motorla aynı (rt = 12 cm, εc = 3 → rc = 20,8 cm) ──
 * ses hızı a = c*·Γ (Γ = γ√((2/(γ+1))^((γ+1)/(γ−1)))), c* = 1700 m/s, γ = 1,22 (RPL test gaz durumu) → a ≈ 1225 m/s */
const GAMA = 1.22, CY = 1700;
const GAM = GAMA * Math.sqrt((2 / (GAMA + 1)) ** ((GAMA + 1) / (GAMA - 1)));
const A_SES = CY * GAM, RC = 0.12 * Math.sqrt(3);
const MODLAR = {
  '1L': { m: 0, n: 1, j: 1, aile: 'boyuna', ad: '1. boyuna (1L)' }, '2L': { m: 0, n: 1, j: 2, aile: 'boyuna', ad: '2. boyuna (2L)' },
  '1T': { m: 1, n: 1, j: 0, aile: 'tegetsel', ad: '1. teğetsel, duran' }, '1Td': { m: 1, n: 1, j: 0, aile: 'tegetsel', ad: '1. teğetsel, dönen', donen: true },
  '2T': { m: 2, n: 1, j: 0, aile: 'tegetsel', ad: '2. teğetsel (2T)' }, '3T': { m: 3, n: 1, j: 0, aile: 'tegetsel', ad: '3. teğetsel (3T)' },
  '1R': { m: 0, n: 2, j: 0, aile: 'radyal', ad: '1. radyal (1R)' }, '2R': { m: 0, n: 3, j: 0, aile: 'radyal', ad: '2. radyal (2R)' },
  '1T1L': { m: 1, n: 1, j: 1, aile: 'birlesik', ad: '1T + 1L birleşik' }, '1R1L': { m: 0, n: 2, j: 1, aile: 'birlesik', ad: '1R + 1L birleşik' },
};
const AILELER = { boyuna: 'Boyuna', tegetsel: 'Teğetsel', radyal: 'Radyal', birlesik: 'Birleşik' };
/* dil.js İngilizce seçiliyse <html lang> 'en' olur: rakamlı ve Türkçe harfsiz mod adlarını çıkarıcı sözlüğe bağlayamadığı için
   İngilizceleri burada (yalnız görüntü için). */
const EN = document.documentElement.lang === 'en';
const MOD_EN = { '1L': '1st longitudinal (1L)', '2L': '2nd longitudinal (2L)', '1T': '1st tangential, standing', '1Td': '1st tangential, spinning', '2T': '2nd tangential (2T)', '3T': '3rd tangential (3T)', '1R': '1st radial (1R)', '2R': '2nd radial (2R)', '1T1L': '1T + 1L combined', '1R1L': '1R + 1L combined' };
const modAdi = k => EN ? MOD_EN[k] : MODLAR[k].ad;
const durum = { mod: MODLAR[q.get('mod')] ? q.get('mod') : '1T', L: Math.min(0.8, Math.max(0.2, Number(q.get('L')) || 0.4)), t: 0, oynuyor: !azHareket };

/* ── renderer ── */
let renderer;
try { renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: DISA }); }
catch (hata) { sahneEl.removeAttribute('aria-busy'); sahneEl.insertAdjacentHTML('beforeend', '<p class="rm-hata" role="alert"><b>3B sahne açılamadı.</b> Bu sayfa WebGL ister; tarayıcıda donanım hızlandırmayı açıp sayfayı yenileyin.</p>'); throw hata; }
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NeutralToneMapping;
renderer.domElement.classList.add('rm-3b'); tuvalEl.prepend(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(RENK.zemin);
scene.environment = studyoOrtami(THREE, renderer, { yukari: 'y' }); scene.environmentIntensity = 0.8;
const kamera = new THREE.PerspectiveCamera(30, 16 / 9, 0.01, 50);
const kontrol = new OrbitControls(kamera, renderer.domElement); kontrol.enableDamping = true; kontrol.enablePan = false;
scene.add(new THREE.HemisphereLight(0xc8d2e6, 0x0b0c0f, 0.9));

/* ıraksak renk ölçeği (datawiz gece koyu "iraksak"): −1 mavi · 0 koyu gri (düğüm) · +1 turuncu */
const IRAKSAK = ['#badbff', '#67b7ff', '#3991d3', '#226d9e', '#1f4a65', '#292b2e', '#633927', '#995035', '#cc6c4e', '#f79077', '#fdcabf'].map(h => new THREE.Color(h));
function renk(v, c) { const u = (Math.max(-1, Math.min(1, v)) + 1) * 5, i = Math.min(9, Math.floor(u)); return c.copy(IRAKSAK[i]).lerp(IRAKSAK[i + 1], u - i); }

const MAT = { alan: new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }),
  kabuk: new THREE.MeshStandardMaterial({ color: 0xa9aeb8, metalness: 0.8, roughness: 0.35, transparent: true, opacity: 0.14, depthWrite: false, side: THREE.DoubleSide }),
  lule: new THREE.MeshStandardMaterial({ color: 0x8d939e, metalness: 0.8, roughness: 0.4 }) };

/* ── alan yüzeyleri: duvar (θ, z), enjektör yüzü (r, θ), eksenel kesit düzlemi (x, z) ── */
let yuzeyler = [], grup = null;
function izgara(nu, nv, konum) {          // konum(u, v) → [x, y, z, r, θ, zAkis]
  const poz = [], meta = [], idx = [];
  for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) { const k = konum(i / nu, j / nv); poz.push(k[0], k[1], k[2]); meta.push(k[3], k[4], k[5]); }
  for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) { const a = i * (nv + 1) + j, b = a + 1, c = a + nv + 1, d = c + 1; idx.push(a, c, b, b, c, d); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(poz, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(poz.length), 3)); g.setIndex(idx);
  g.userData.meta = new Float32Array(meta); return g;
}
function kur() {
  if (grup) { scene.remove(grup); grup.traverse(n => n.geometry?.dispose()); }
  grup = new THREE.Group(); scene.add(grup); yuzeyler = [];
  const L = durum.L;
  /* duvar: üçte ikisi (kamera tarafı açık); y = −z, enjektör yüzü y = 0 */
  const t0 = Math.PI / 4, tl = Math.PI * 1.5;
  const duvar = izgara(160, 48, (u, v) => { const th = t0 + tl * u, z = v * L; return [RC * Math.sin(th), -z, RC * Math.cos(th), RC, th, z]; });
  const enj = izgara(160, 28, (u, v) => { const th = u * Math.PI * 2, r = v * RC; return [r * Math.sin(th), 0.0005, r * Math.cos(th), r, th, 0]; });
  const kesit = izgara(64, 48, (u, v) => { const x = (u * 2 - 1) * RC, z = v * L; return [x, -z, 0, Math.abs(x), x >= 0 ? Math.PI / 2 : -Math.PI / 2, z]; });
  for (const g of [duvar, enj, kesit]) { const m = new THREE.Mesh(g, MAT.alan); grup.add(m); yuzeyler.push(g); }
  /* saydam dış kabuk + yakınsak lüle başlangıcı */
  const prof = [[0, RC + 0.012], [L, RC + 0.012]]; for (let i = 0; i <= 16; i++) { const u = i / 16; prof.push([L + u * 0.22, (RC + 0.012) - (RC - 0.12) * (1 - Math.cos(u * Math.PI)) / 2]); }
  grup.add(new THREE.Mesh(latheGeoY(prof.map(([z, r]) => new THREE.Vector2(r, -z)), 96), MAT.kabuk));
  const lule = latheGeoY(Array.from({ length: 17 }, (_, i) => { const u = i / 16; return new THREE.Vector2(RC - (RC - 0.12) * (1 - Math.cos(u * Math.PI)) / 2 + 0.004, -(L + u * 0.22)); }), 96, Math.PI / 4, Math.PI * 1.5);
  grup.add(new THREE.Mesh(lule, MAT.lule));
  /* şekil okunurluğu: enjektör yüzü ve oda sonunda ince halka */
  for (const y of [0, -L]) { const h = new THREE.Mesh(new THREE.TorusGeometry(RC + 0.012, 0.004, 8, 128), MAT.lule); h.geometry.rotateX(Math.PI / 2); h.position.y = y; grup.add(h); }
  etiketler = etiketListesi();
  kameraOturt(); alanBoya(0);
}
/** mod alanı: p'/p'max */
const besselCache = {};
function alanBoya(t) {
  const M = MODLAR[durum.mod], s = enineOzdeger(M.m, M.n), L = durum.L, c = new THREE.Color();
  const jNorm = s > 0 ? Math.max(...Array.from({ length: 200 }, (_, i) => Math.abs(besselJ(M.m, s * i / 199)))) : 1;
  const radyal = r => s > 0 ? besselJ(M.m, s * r / RC) / jNorm : 1;
  const w = 2 * Math.PI * t;
  for (const g of yuzeyler) {
    const meta = g.userData.meta, col = g.attributes.color.array, n = meta.length / 3;
    const anahtar = g.uuid + durum.mod;
    let R = besselCache[anahtar];
    if (!R) { R = new Float32Array(n); for (let i = 0; i < n; i++) R[i] = radyal(meta[i * 3]); besselCache[anahtar] = R; }
    for (let i = 0; i < n; i++) {
      const th = meta[i * 3 + 1], z = meta[i * 3 + 2];
      const ac = M.donen ? Math.cos(M.m * th - w) : Math.cos(M.m * th) * Math.cos(w);
      const v = R[i] * ac * Math.cos(M.j * Math.PI * z / L);
      renk(v, c); col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
    }
    g.attributes.color.needsUpdate = true;
  }
}
let alan = null;
function kameraOturt() {
  /* oda + yakınsak lüle başlangıcının sınır kutusu, etiket sütunu ve lejant bandı dışındaki dikdörtgene sığdırılır */
  const w = tuvalEl.clientWidth, hh = tuvalEl.clientHeight; if (!w || !hh) return;
  const L = durum.L, R = RC + 0.016, b = new THREE.Box3(new THREE.Vector3(-R, -(L + 0.22), -R), new THREE.Vector3(R, 0.01, R));
  alan = serbestAlan(w, hh, { lejant: true });
  const h = b.getCenter(new THREE.Vector3());
  kontrol.target.copy(h); kameraSigdir(kamera, h, new THREE.Vector3(0.62, 0.55, 1), kutuKoseleri(b), alan); kontrol.update();
}

/* ── etiketler: düğüm ve karın yerleri mod biçiminden HESAPLANIR (p′ = J_m(s r/rc)·cos(jπz/L)·cos mθ) ──
 * boyuna düğüm düzlemleri z = L(2k−1)/(2j); teğetsel düğüm çapları θ = (2k−1)π/(2m); radyal düğüm çemberleri
 * J_m(s r/rc) = 0 → r/rc = j_mk/s (j_0k: J0'ın sıfırları 2,4048 · 5,5201). Konum: x = r sin θ, y = −z, z = r cos θ. */
const J0_SIFIR = [2.404825557695773, 5.520078110286311];
function etiketListesi() {
  const M = MODLAR[durum.mod], L = durum.L, s = enineOzdeger(M.m, M.n), out = [], cm = v => ondalik(v * 100, 1);
  const yuz = (r, th) => [r * Math.sin(th), 0.001, r * Math.cos(th)], duvar = (th, z) => [RC * Math.sin(th), -z, RC * Math.cos(th)];
  out.push({ ad: 'enjektör yüzü', alt: M.j > 0 ? 'z = 0 · boyuna basınç karnı (sert duvar)' : 'z = 0 · desen eksen boyunca değişmez', p: duvar(Math.PI / 2, 0) });
  if (M.j > 0) {
    const zd = L / (2 * M.j);
    out.push({ ad: M.j > 1 ? `${M.j} düğüm düzlemi` : 'düğüm düzlemi', alt: M.j > 1 ? `z = ${cm(zd)} ve ${cm(3 * zd)} cm · p′ = 0` : `z = L/2 = ${cm(zd)} cm · p′ = 0, hız en büyük`, p: duvar(Math.PI / 2, zd) });
  }
  if (M.m > 0 && !M.donen) {
    const th = Math.PI / (2 * M.m);
    out.push({ ad: M.m > 1 ? `${M.m} düğüm çapı` : 'düğüm çapı', alt: `θ = ${ondalik(th * 180 / Math.PI, 0)}°${M.m > 1 ? ` + k·${ondalik(180 / M.m, 0)}°` : ' doğrultusu'} · p′ = 0`, p: yuz(RC * 0.62, th) });
    out.push({ ad: 'basınç karnı', alt: 'duvarda, düğüm çaplarının arasında', p: yuz(RC * 0.96, Math.PI / M.m >= Math.PI ? Math.PI : Math.PI / M.m) });
  }
  if (M.donen) out.push({ ad: 'dönen desen', alt: 'düğüm çapı yerinde durmaz; duvarın her noktası tam genliği görür', p: yuz(RC * 0.96, Math.PI) });
  if (M.m === 0 && s > 0) {
    const kok = J0_SIFIR.filter(j => j < s).map(j => j / s);
    out.push({ ad: kok.length > 1 ? `${kok.length} düğüm çemberi` : 'düğüm çemberi', alt: `r/rc = ${kok.map(k => ondalik(k, 3)).join(' ve ')} · J₀ sıfırları`, p: yuz(RC * kok[0], Math.PI * 0.75) });
    out.push({ ad: 'eksende basınç karnı', alt: 'r = 0 · |p′| en büyük', p: yuz(0, 0) });
  }
  out.push({ ad: 'oda sonu', alt: `z = L = ${cm(L)} cm · model: sert duvar`, p: duvar(Math.PI / 2, L) });
  out.push({ ad: 'yakınsak lüle', alt: 'akustik yansıması modelde yok', p: [0.12 + 0.02, -(L + 0.2), 0] });
  return out;
}
const etiketKat = etiketKatmani($('#rm-etiketler'));
let etiketler = [];
const _p = new THREE.Vector3();
function etiketCiz() {
  if (!alan) return;
  const { w, h } = alan, maddeler = [];
  etiketler.forEach((e, i) => { _p.set(...e.p).project(kamera); if (_p.z > 1) return; maddeler.push({ k: `${durum.mod}-${i}`, ad: e.ad, alt: e.alt, x: (_p.x * 0.5 + 0.5) * w, y: (-_p.y * 0.5 + 0.5) * h }); });
  etiketYerlestir(etiketKat, maddeler, alan);
}

/* ── panel ── */
const nav = $('#rm-nav');
for (const [k, ad] of Object.entries(AILELER)) {
  const a = document.createElement('a'); a.href = `?mod=${Object.keys(MODLAR).find(m => MODLAR[m].aile === k)}`; a.textContent = ad; a.dataset.k = k;
  a.addEventListener('click', e => { e.preventDefault(); durum.mod = Object.keys(MODLAR).find(m => MODLAR[m].aile === k); adresYaz(); kur(); panelKur(); });
  nav.appendChild(a);
}
const ACIKLAMA = {
  boyuna: 'Boyuna modlar enjektör yüzü ile lüle arasında gidip gelir; düğüm düzlemleri eksene diktir. Frekans oda boyuyla ters orantılıdır; ortalama akış Mach sayısı (1 − M²) çarpanıyla düşürür.',
  tegetsel: 'Teğetsel modlarda basınç çevre boyunca değişir; düğüm çizgileri çaptır. Duran mod yerinde salınır, dönen mod çevre boyunca döner. Büyük çaplı odalarda en tehlikeli ailedir: enjektör yüzü ve duvara en yüksek genliği verir.',
  radyal: 'Radyal modlar eksen simetriktir; düğümler eş merkezli çemberlerdir. Frekansları aynı mertebedeki teğetsel modlardan yüksektir.',
  birlesik: 'Enine ve boyuna desenin çarpımı: hem çevrede hem eksende düğüm vardır. Frekans iki dalga sayısının karelerinin toplamından gelir.',
};
function frekans(k) { const M = MODLAR[k]; return akustikFrekans({ a: A_SES, rc: RC, L: durum.L, m: M.m, n: M.n, j: M.j }); }
function panelKur() {
  const M = MODLAR[durum.mod];
  for (const a of nav.children) a.setAttribute('aria-current', a.dataset.k === M.aile ? 'page' : 'false');
  const f = frekans(durum.mod), s = enineOzdeger(M.m, M.n);
  $('#rm-ust-yazi').textContent = `rc = ${ondalik(RC * 100, 1)} cm · L = ${ondalik(durum.L * 100, 0)} cm · a = ${Math.round(A_SES)} m/s`;
  $('#rm-baslik').textContent = modAdi(durum.mod);
  $('#rm-alt-baslik').textContent = '';   // özet panelde (#rm-p-ozet) bir kez; görselin üstünde yinelenmez
  $('#rm-p-ad').textContent = `${modAdi(durum.mod)} · ${ondalik(f / 1000, 2)} kHz`;
  $('#rm-p-ozet').textContent = ACIKLAMA[M.aile];
  const vy = $('#rm-varyant'); vy.replaceChildren(Object.assign(document.createElement('legend'), { textContent: 'Mod' }));
  for (const k of Object.keys(MODLAR).filter(k => MODLAR[k].aile === M.aile)) {
    const lab = document.createElement('label'), inp = Object.assign(document.createElement('input'), { type: 'radio', name: 'mod', value: k, checked: k === durum.mod });
    inp.addEventListener('change', () => { durum.mod = k; adresYaz(); kur(); panelKur(); });
    lab.append(inp, document.createTextNode(modAdi(k))); vy.appendChild(lab);
  }
  const dl = $('#rm-p-sayi'); dl.replaceChildren();
  const satir = (a, b, etk = '') => { const dt = document.createElement('dt'); dt.innerHTML = a + (etk ? ` <span class="rm-etk" data-tur="${etk}">${etk === 'kaynak' ? 'kaynaklı' : 'varsayım'}</span>` : ''); dl.append(dt, Object.assign(document.createElement('dd'), { textContent: b })); };
  satir('Mod indisleri (m, n, j)', `${M.m}, ${M.n}, ${M.j}`);
  satir('Özdeğer s_mn (J′_m(s) = 0)', ondalik(s, 4), s > 0 ? 'kaynak' : '');
  satir('Frekans f', `${ondalik(f, 0)} Hz`);
  satir('Ses hızı a = c*·Γ', `${Math.round(A_SES)} m/s`, 'varsayim');
  satir('Oda yarıçapı rc', `${ondalik(RC * 100, 1)} cm`, 'varsayim');
  /* Helmholtz rezonatörü: bu frekansa ayarlı akustik boşluk hacmi (SP-194 Denk. 8.3.1-2, uç düzeltmesi 8.3.2-1) */
  const d = 0.008, l = 0.012, Ao = Math.PI * d * d / 4, leff = l + 0.85 * d;
  const V = Ao * A_SES ** 2 / ((2 * Math.PI * f) ** 2 * leff);
  satir('Ayarlı boşluk hacmi (d 8 mm, l 12 mm)', `${ondalik(V * 1e6, 1)} cm³`);
  frekansGrafik();
  $('#rm-L').value = durum.L; $('#rm-L-deger').textContent = `${ondalik(durum.L * 100, 0)} cm`;
  sahneEl.setAttribute('aria-label', `${modAdi(durum.mod)}: ${ondalik(f, 0)} Hz. Renk basınç dalgalanması; koyu çizgiler düğüm.`);
}
function frekansGrafik() {
  /* bütün modların frekansı, küçükten büyüğe: nokta grafiği, seçili mod vurgulu, öteki gri (bağlam) */
  const svg = $('#rm-grafik'); svg.replaceChildren();
  const liste = Object.keys(MODLAR).filter(k => k !== '1Td').map(k => ({ k, f: frekans(k) })).sort((a, b) => a.f - b.f);
  const W = 392, sol = 120, sag = 64, satirH = 22, ust = 6, H = ust + liste.length * satirH + 48;   // alt 48: tik satırı + eksen başlığı ayrı satırlarda
  const fmax = Math.ceil(Math.max(...liste.map(x => x.f)) / 1000);
  const X = f => sol + f / (fmax * 1000) * (W - sol - sag);
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  for (let k = 0; k <= fmax; k++) { svg.append(el('line', { x1: X(k * 1000), y1: ust, x2: X(k * 1000), y2: H - 44, class: 'izgara' })); svg.append(el('text', { x: X(k * 1000), y: H - 28, 'text-anchor': 'middle' }, String(k))); }
  const secili = durum.mod === '1Td' ? '1T' : durum.mod;
  liste.forEach(({ k, f }, i) => {
    const y = ust + i * satirH + satirH / 2, on = k === secili;
    svg.append(el('text', { x: 0, y: y + 4, class: on ? 'vurgu' : '' }, modAdi(k).replace(/\s\(.*\)/, '').replace(', duran', '').replace(', standing', '')));
    svg.append(el('line', { x1: sol, y1: y, x2: X(f), y2: y, stroke: on ? RENK.sicak : '#3a404c', 'stroke-width': on ? 2 : 1 }));
    svg.append(el('circle', { cx: X(f), cy: y, r: on ? 5 : 3.5, fill: on ? RENK.sicak : '#8c919b' }));
    svg.append(el('text', { x: X(f) + 8, y: y + 4, class: on ? 'deger' : '' }, `${ondalik(f, 0)} Hz`));
  });
  svg.append(el('text', { x: (sol + W - sag) / 2, y: H - 6, 'text-anchor': 'middle' }, 'Mod frekansı (kHz)'));
}

/* ── denetimler ── */
$('#rm-oynat').addEventListener('click', e => { durum.oynuyor = !durum.oynuyor; e.currentTarget.textContent = durum.oynuyor ? 'Duraklat' : 'Oynat'; });
$('#rm-L').addEventListener('input', e => { durum.L = Number(e.target.value); adresYaz(); kur(); panelKur(); });
addEventListener('keydown', e => {
  if (e.target.closest('input')) return;
  const s = Object.keys(MODLAR), i = s.indexOf(durum.mod);
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { durum.mod = s[(i + (e.key === 'ArrowRight' ? 1 : s.length - 1)) % s.length]; adresYaz(); kur(); panelKur(); }
});
function adresYaz() {
  const u = new URL(location); u.search = ''; u.searchParams.set('mod', durum.mod); u.searchParams.set('L', String(durum.L));
  if (!DISA) history.replaceState(null, '', u);
  $('#rm-yol').textContent = `sunumatik:roket_motor_kararsizlik${u.search}`;
}
function boyut() { const w = tuvalEl.clientWidth, h = tuvalEl.clientHeight; renderer.setSize(w, h, false); kamera.aspect = w / h; kamera.updateProjectionMatrix(); }
/* tuval kabı başlık metni dolunca/sarınca da boy değiştirir: pencereyi değil kabı gözle */
let sonBoyut = '', kurulu = false;
function yenidenBoyut() {
  const anahtar = `${tuvalEl.clientWidth}x${tuvalEl.clientHeight}`; if (anahtar === sonBoyut || !tuvalEl.clientWidth) return;
  sonBoyut = anahtar; boyut(); if (kurulu) { kameraOturt(); if (DISA) kare(performance.now()); }
}
new ResizeObserver(yenidenBoyut).observe(tuvalEl);
addEventListener('resize', yenidenBoyut);
$('#rm-lejant-serit').style.background = `linear-gradient(90deg, ${IRAKSAK.map((c, i) => `#${c.getHexString()} ${i * 10}%`).join(', ')})`;

boyut(); kur(); panelKur(); adresYaz(); kurulu = true;
if (DISA) $('#rm-yol').hidden = false;   // dışa aktarımda çip yok: kod düz yazı
let onceki = performance.now();
function kare(now) {
  const dt = Math.min(0.05, (now - onceki) / 1000); onceki = now;
  if (durum.oynuyor) durum.t += dt * 0.6;           // görsel periyot ≈ 1,7 s (gerçek periyot panelde)
  alanBoya(DISA ? 0.06 : durum.t);
  kontrol.update(); renderer.render(scene, kamera); etiketCiz();
  if (!DISA) requestAnimationFrame(kare);
}
kare(performance.now());
sahneEl.removeAttribute('aria-busy');
document.fonts?.ready.then(() => { kare(performance.now()); if (DISA) kok.dataset.export = 'true'; });
if (DISA) setTimeout(() => { kare(performance.now()); kok.dataset.export = 'true'; }, 1500);
