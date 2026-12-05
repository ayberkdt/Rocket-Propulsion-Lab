/* ROKET ANATOMİSİ — çalışma zamanı: sahne, stüdyo ortamı, ayrılma hareketi, kılavuzlu etiketler, gezinti.
 *
 * URL: ?gorunum=arac|yuk|ust|lox|rp1|motorlar|motor  &k=0…1 (ayrılma)  &export=1 (hareketsiz, son hâl)
 * Ayrılma: her parça p = smootherstep((k − gecikme) / 0,55); konum = taban + ofset·p, dönüş = taban + don·p.
 * k hedefe kritik sönümlü yaklaşır (ileri geri sürüklenebilir, oynatma değildir). */
import * as THREE from 'three';
import { OrbitControls } from '../moon_advanced/vendor/controls/OrbitControls.js';
import { kurucu, KESIT } from './parcalar.mjs';
import { GORUNUMLER, kurGorunum } from './gorunumler.mjs';
import { yerlestir } from './etiket.mjs';
import { RENK_DURAK } from './arac.mjs';

const kok = document.documentElement, q = new URLSearchParams(location.search), DISA = q.get('export') === '1';
const azHareket = matchMedia('(prefers-reduced-motion: reduce)').matches || DISA;
if (DISA) kok.dataset.export = 'true'; else kok.classList.add('js');
const $ = s => document.querySelector(s);
const sahneEl = $('#sahne'), etiketEl = $('#etiketler'), cizgiEl = $('#cizgiler');

/* ── renderer, kamera, ışık ── */
let renderer;
try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: DISA }); }
catch (hata) {   // hata durumu: WebGL yoksa boş ekran yerine ne olduğunu ve ne yapılacağını söyle
  sahneEl.removeAttribute('aria-busy');
  sahneEl.insertAdjacentHTML('beforeend', '<p class="ra-hata" role="alert"><b>3B sahne açılamadı.</b> Bu sayfa WebGL ister; tarayıcıda donanım hızlandırmayı açıp sayfayı yenileyin.</p>');
  throw hata;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = 1.0; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;   // Neutral: boya beyazı ve MLI altını renk kaydırmadan
sahneEl.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0x07090d);
const kamera = new THREE.PerspectiveCamera(32, 16 / 9, 0.05, 400);
const kontrol = new OrbitControls(kamera, renderer.domElement); kontrol.enableDamping = true; kontrol.dampingFactor = 0.08; kontrol.enablePan = false;

/* stüdyo ortamı (ürün çekimi düzeni): koyu degrade kubbe; tepede büyük softbox, iki yanda dikey kenar şeritleri (silindirlerde
   uzun parlak çizgi verir), önde alçak dolgu, birkaç küçük sert nokta (MLI ve metalde parıltı), zeminden zayıf sıçrama → PMREM */
{
  const s = new THREE.Scene();
  const kubbe = new THREE.Mesh(new THREE.SphereGeometry(50, 48, 24), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 p; void main(){ p = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'varying vec3 p; void main(){ float y = p.y; vec3 c = mix(vec3(0.035,0.04,0.05), vec3(0.13,0.145,0.17), smoothstep(-0.3, 0.9, y)); gl_FragColor = vec4(c, 1.0); }' }));
  s.add(kubbe);
  const panel = (w, h, renk, x, y, z, guc = 1) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(renk).multiplyScalar(guc), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  panel(36, 22, 0xffffff, 4, 34, 10, 1.6);                         // tepe softbox
  panel(4, 34, 0xe8eeff, -40, 4, -10, 2.2); panel(4, 34, 0xfff2e2, 40, 4, -8, 2.0);   // kenar şeritleri
  panel(30, 8, 0xc8d2e6, 0, 4, 44, 0.55);                          // ön dolgu
  for (const [x, y, z] of [[22, 26, 30], [-26, 18, 28], [10, 40, -20]]) panel(2.2, 2.2, 0xffffff, x, y, z, 6);   // parıltı noktaları
  panel(80, 80, 0x2a2f38, 0, -26, 0, 0.6);                         // zemin sıçraması
  const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(s, 0.015).texture; scene.environmentIntensity = 0.9;
}
const anahtar = new THREE.DirectionalLight(0xfff6ec, 2.6); anahtar.castShadow = true; anahtar.shadow.mapSize.set(4096, 4096); anahtar.shadow.bias = -0.0002; anahtar.shadow.normalBias = 0.02; anahtar.shadow.radius = 4; scene.add(anahtar, anahtar.target);   // PCF + yarıçap: PCFSoft kadar yumuşak, gölgelendiricisi kısa (soğuk açılış 5,2 → 2,5 s)
const dolgu = new THREE.DirectionalLight(0xa9bcff, 0.45); scene.add(dolgu);
const arka = new THREE.DirectionalLight(0xdfe8ff, 1.7); scene.add(arka);    // kenar (rim) ışığı: siluet kenarını koyu zeminden ayırır
scene.add(new THREE.HemisphereLight(0x8a98b0, 0x0b0c0f, 0.28));
/* zemin: ince ızgara + gölge alıcı */
const zemin = new THREE.Group(); scene.add(zemin);
{ const g = new THREE.GridHelper(400, 200, 0x1c2230, 0x121621); g.material.transparent = true; g.material.opacity = 0.6; zemin.add(g);
  /* stüdyo zemini: modelin altında yumuşak, ortası açık bir ışık havuzu (radyal alfa) — model boşlukta yüzmez */
  const havuz = new THREE.Mesh(new THREE.CircleGeometry(1, 64), new THREE.ShaderMaterial({ transparent: true, depthWrite: false,
    vertexShader: 'varying vec2 q; void main(){ q = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'varying vec2 q; void main(){ float r = length(q); gl_FragColor = vec4(vec3(0.16,0.18,0.22), 0.55 * (1.0 - smoothstep(0.0, 1.0, r))); }' }));
  havuz.rotation.x = -Math.PI / 2; havuz.position.y = 0.002; havuz.name = 'havuz'; zemin.add(havuz);
  const gm = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.ShadowMaterial({ opacity: 0.42 })); gm.rotation.x = -Math.PI / 2; gm.position.y = 0.004; gm.receiveShadow = true; zemin.add(gm); }

/* önce bir boyama: 'hazırlanıyor' yazısı ve başlıklar görünür; dokular ve gölgelendiriciler ondan sonra */
await new Promise(r => requestAnimationFrame(() => r()));
const K = kurucu(THREE);

/* ── durum ── */
/* hoşgörülü girdi: ?gorunum= büyük/küçük harf ve boşluk fark etmez, 1–7 sıra numarası da olur; k virgüllü yazılabilir, [0, 1]'e kırpılır,
   sayı değilse yok sayılır (sayfa kendi açılışını yapar) */
const gIstek = (q.get('gorunum') ?? '').trim().toLowerCase(), gNo = Number(gIstek);
const gSecim = GORUNUMLER.find(g => g.id === gIstek)?.id ?? (Number.isInteger(gNo) && gNo >= 1 && gNo <= GORUNUMLER.length ? GORUNUMLER[gNo - 1].id : 'arac');
const durum = { gorunum: gSecim, k: 0, hedef: 0, v: null, pivot: null, isaret: [] };
const kSayi = parseFloat((q.get('k') ?? '').replace(',', '.')), kParam = Number.isFinite(kSayi) ? kSayi : null;
if (kParam != null) durum.hedef = durum.k = Math.max(0, Math.min(1, kParam));
else if (DISA) durum.hedef = durum.k = 1;

const ss = t => t * t * t * (t * (t * 6 - 15) + 10);
function uygula(k) {
  for (const p of durum.v.parcalar) {
    const u = ss(Math.max(0, Math.min(1, (k - p.gecikme) / 0.55)));
    p.obj.position.set(p.taban.x + p.ofset[0] * u, p.taban.y + p.ofset[1] * u, p.taban.z + p.ofset[2] * u);
    /* euler-ok: don görünüm yazarının verdiği açıdır ve hiçbir görünümde X ile Z birlikte sıfırdan farklı değil
       (validate-roket-anatomi sınar); X ile Y birlikte olduğunda (Detay A) Rx·Ry istenen sıradır: önce Y'de çevir, sonra X'te eğ */
    p.obj.rotation.set(p.tabanDon.x + p.don[0] * u, p.tabanDon.y + p.don[1] * u, p.tabanDon.z + p.don[2] * u);
    p.obj.scale.setScalar(1 + (p.olcek - 1) * u);                       // büyütmeli detay: birleşikte gerçek boy
  }
}
function temizle(o) { o.traverse(n => { if (n.geometry) n.geometry.dispose(); }); }

/* kamerayı ayrılmış ve birleşik hâlin birleşik kürelerine oturt (görünüm boyunca sabit kalır) */
function oturt() {
  const kutu = new THREE.Box3();
  for (const kk of [0, 1]) { uygula(kk); durum.pivot.updateMatrixWorld(true); kutu.union(new THREE.Box3().setFromObject(durum.pivot)); }
  uygula(durum.k);
  const kure = kutu.getBoundingSphere(new THREE.Sphere()), b = new THREE.Vector3(...durum.v.bakis).normalize();
  /* güvenli alan: üstte başlık bloğu, altta yol/denetim çubuğu; model ikisinin arasına sığar, izdüşüm merkezi o alanın ortasına kayar */
  const W = sahneEl.clientWidth, H = sahneEl.clientHeight, UST = Math.min(180, H * 0.2), ALT = Math.min(110, H * 0.12), hEt = H - UST - ALT;
  kamera.setViewOffset(W, H, 0, -(UST - ALT) / 2, W, H);
  const fovY = 2 * Math.atan(Math.tan(kamera.fov * Math.PI / 360) * hEt / H), fovX = 2 * Math.atan(Math.tan(kamera.fov * Math.PI / 360) * kamera.aspect);
  let d = kure.radius / Math.sin(Math.min(fovY, fovX) / 2) * (durum.v.mesafeCarpani ?? 1);
  /* odaklı kamera: hedef araç koordinatında, uzaklık metre (ince katmanlar ancak yakından okunur) */
  if (durum.v.kamera) { kure.center.copy(durum.v.kok.localToWorld(new THREE.Vector3(...durum.v.kamera.hedef))); d = durum.v.kamera.uzaklik; }
  kontrol.target.copy(kure.center); kamera.position.copy(kure.center).addScaledVector(b, d); kamera.near = d / 50; kamera.far = d * 6; kamera.updateProjectionMatrix();
  anahtar.position.copy(kure.center).add(new THREE.Vector3(d * 0.5, d * 0.9, d * 0.6)); anahtar.target.position.copy(kure.center);
  const sc = anahtar.shadow.camera, r = kure.radius * 1.3; Object.assign(sc, { left: -r, right: r, top: r, bottom: -r, near: 0.1, far: d * 3 }); sc.updateProjectionMatrix();
  dolgu.position.copy(kure.center).add(new THREE.Vector3(-d, d * 0.2, d * 0.3)); arka.position.copy(kure.center).add(new THREE.Vector3(-d * 0.3, d * 0.5, -d));
  zemin.position.y = kutu.min.y - 0.6; zemin.position.x = kure.center.x; zemin.position.z = kure.center.z; zemin.getObjectByName('havuz').scale.setScalar(kure.radius * 1.6);
  kontrol.update(); durum.olcek = { d, kure };
}

function gorunumKur(id) {
  if (durum.pivot) { scene.remove(durum.pivot); temizle(durum.pivot); }
  durum.gorunum = id; const v = kurGorunum(THREE, K, id); durum.v = v;
  const pivot = new THREE.Group(); v.kok.position.set(...(v.merkez ?? [0, 0, 0]).map(x => -x)); pivot.add(v.kok); if (v.kokDon) pivot.rotation.set(...v.kokDon);
  scene.add(pivot); durum.pivot = pivot;
  oturt(); arayuzGuncelle(); etiketKur();
}

/* ── etiketler: HTML kartlar + SVG kılavuzlar; çapa dünyadan ekrana her karede ── */
/* etiket kutuları ölçülür ve yazı tipi geç yüklenirse (genişlik değişir) yeniden ölçülür; gizli (0 px) etiket son ölçüsünü korur */
const etiketGozcu = new ResizeObserver(girdiler => {
  let degisti = false;
  for (const g of girdiler) {
    const i = +g.target.dataset.i, w = g.target.offsetWidth, h = g.target.offsetHeight, k = durum.etiketKutu?.[i];
    if (w > 0 && k && (k.w !== w || k.h !== h)) { durum.etiketKutu[i] = { w, h }; degisti = true; }
  }
  if (degisti && DISA) kare(performance.now());
});
function etiketKur() {
  etiketGozcu.disconnect();
  etiketEl.innerHTML = durum.v.etiketler.map((e, i) => `<li class="ra-etiket" data-label data-label-priority="${i < 3 ? 1 : 2}" data-i="${i}"><b>${e.ad}</b><span>${e.alt}</span></li>`).join('');
  durum.etiketKutu = [...etiketEl.children].map(li => ({ w: li.offsetWidth, h: li.offsetHeight }));
  $('#ra-liste').innerHTML = durum.v.etiketler.map(e => `<li><b>${e.ad}</b> <span>${e.alt}</span></li>`).join('');   // dar ekran: kılavuzlu etiketler yerine sahnenin altında liste
  for (const li of etiketEl.children) etiketGozcu.observe(li);
}
const gecici = new THREE.Vector3();
function etiketCiz() {
  const W = sahneEl.clientWidth, H = sahneEl.clientHeight, gor = durum.k > 0.12 || durum.gorunum !== 'arac';
  etiketEl.style.opacity = gor ? 1 : 0; cizgiEl.style.opacity = gor ? 1 : 0;
  const capa = durum.v.etiketler.map((e, i) => { gecici.set(...e.nokta); e.obj.localToWorld(gecici); gecici.project(kamera); return { id: i, x: (gecici.x + 1) / 2 * W, y: (1 - gecici.y) / 2 * H, z: gecici.z, w: durum.etiketKutu[i].w, h: durum.etiketKutu[i].h, taraf: e.taraf }; });
  const gorunen = capa.filter(c => c.z < 1 && c.x > 0 && c.x < W && c.y > 0 && c.y < H && !etiketEl.children[c.id].hasAttribute('data-label-off'));   // the Labels control's hidden labels take no slot
  const mod = durum.v.mod, yer = yerlestir(gorunen, { mod, W, H, pay: 56, satirUst: 180, satirAlt: H - 210, sutunSol: 56, sutunSag: W - 56, sutunUst: durum.v.lejant ? 240 : 190, sutunAlt: H - 150 });
  let svg = '';
  for (const li of etiketEl.children) li.hidden = true;                 // çapası kadraj dışındaki parçanın etiketi gizli kalır
  for (const y of yer) {
    const li = etiketEl.children[y.id]; li.hidden = false;
    li.style.transform = `translate(${Math.round(y.x)}px, ${Math.round(y.y)}px)`;
    svg += `<polyline points="${y.cizgi.map(p => p.map(Math.round).join(',')).join(' ')}"/><circle cx="${Math.round(y.cizgi[0][0])}" cy="${Math.round(y.cizgi[0][1])}" r="3.5"/>`;
  }
  cizgiEl.innerHTML = svg;
}

/* ── arayüz ── */
const nav = $('#ra-nav');
nav.innerHTML = GORUNUMLER.map((g, i) => `<a href="?gorunum=${g.id}" data-id="${g.id}"><span class="ra-no">${String(i + 1).padStart(2, '0')}</span> ${g.ad}</a>`).join('');
nav.addEventListener('click', e => { const a = e.target.closest('a'); if (!a) return; e.preventDefault(); history.replaceState(null, '', `?gorunum=${a.dataset.id}`); durum.hedef = durum.k = azHareket ? durum.hedef : 0; gorunumKur(a.dataset.id); if (!azHareket) setTimeout(() => { durum.hedef = 1; arayuzGuncelle(); }, 450); });
const kaydir = $('#ra-ayir'), dugme = $('#ra-oynat');
kaydir.addEventListener('input', () => { durum.hedef = +kaydir.value / 100; if (azHareket) durum.k = durum.hedef; arayuzGuncelle(); });
dugme.addEventListener('click', () => { durum.hedef = durum.hedef > 0.5 ? 0 : 1; if (azHareket) durum.k = durum.hedef; arayuzGuncelle(); });
addEventListener('keydown', e => { const i = GORUNUMLER.findIndex(g => g.id === durum.gorunum); if (e.key === 'ArrowRight' && i < GORUNUMLER.length - 1) nav.children[i + 1].click(); if (e.key === 'ArrowLeft' && i > 0) nav.children[i - 1].click(); });
function arayuzGuncelle() {
  const g = GORUNUMLER.find(x => x.id === durum.gorunum), i = GORUNUMLER.indexOf(g);
  [...nav.children].forEach(a => a.setAttribute('aria-current', a.dataset.id === g.id ? 'page' : 'false'));
  $('#ra-ust').textContent = g.ust; $('#ra-baslik').textContent = g.baslik;
  $('#ra-yol').innerHTML = g.yol.map((y, j) => `<span${j === g.yol.length - 1 ? ' class="ra-son"' : ''}>${y}</span>`).join('<i>›</i>');
  $('#ra-faz').textContent = g.faz; $('#ra-sayfa').textContent = `${String(i + 1).padStart(2, '0')} / ${String(GORUNUMLER.length).padStart(2, '0')}`;
  $('#ra-lejant').hidden = !durum.v.lejant;
  kaydir.value = Math.round(durum.hedef * 100); dugme.textContent = durum.hedef > 0.5 ? 'Birleştir' : 'Ayır';
  renderer.domElement.setAttribute('aria-label', `${g.ad}: ${durum.v.etiketler.map(e => e.ad).join(', ')}`);
}
$('#ra-lejant-serit').style.background = `linear-gradient(90deg, ${RENK_DURAK.map(([T, c], i) => `rgb(${c.map(v => Math.round(v * 255)).join(',')}) ${Math.round(i / (RENK_DURAK.length - 1) * 100)}%`).join(', ')})`;
$('#ra-lejant-olcek').innerHTML = RENK_DURAK.map(([T]) => `<span>${T} K</span>`).join('');

/* ölçek çubuğu: hedef uzaklığında 1 m kaç piksel; çubuk 1–2–5 dizisinden */
function olcekCiz() {
  const H = sahneEl.clientHeight, d = kamera.position.distanceTo(kontrol.target), pxM = H / (2 * d * Math.tan(kamera.fov * Math.PI / 360));
  const aday = [0.5, 1, 2, 5, 10, 20], m = aday.find(a => a * pxM >= 70) ?? 20;
  $('#ra-olcek-cubuk').style.width = `${Math.round(m * pxM)}px`; $('#ra-olcek-yazi').textContent = `${String(m).replace('.', ',')} m`;
}

function boyut() { const w = sahneEl.clientWidth, h = sahneEl.clientHeight; renderer.setSize(w, h, false); kamera.aspect = w / h; kamera.updateProjectionMatrix(); cizgiEl.setAttribute('viewBox', `0 0 ${w} ${h}`); }
addEventListener('resize', () => { boyut(); oturt(); if (DISA) kare(performance.now()); });   // boyut değişimi tuvali siler; dışa aktarımda döngü yok, bir kez yeniden çizilir

boyut(); gorunumKur(durum.gorunum);
if (!DISA && kParam == null) setTimeout(() => { durum.hedef = 1; arayuzGuncelle(); }, 600);
let onceki = performance.now();
function kare(t) {
  const dt = Math.min(0.05, (t - onceki) / 1000); onceki = t;
  if (Math.abs(durum.hedef - durum.k) > 1e-4) { durum.k = azHareket ? durum.hedef : durum.k + (durum.hedef - durum.k) * (1 - Math.exp(-dt * 2.4)); uygula(durum.k); }
  kontrol.update(); renderer.render(scene, kamera); etiketCiz(); olcekCiz();
  if (!DISA) requestAnimationFrame(kare);
}
uygula(durum.k);
/* eşzamansız derleme; 1,5 s'de çözülmezse (paralel derleme uzantısı yok, başsız sanal zaman) ilk kare derler */
try { await Promise.race([renderer.compileAsync(scene, kamera), new Promise(r => setTimeout(r, 1500))]); } catch { /* compileAsync yok */ }
kare(performance.now());
document.fonts?.ready.then(() => { etiketKur(); kare(performance.now()); });
sahneEl.removeAttribute('aria-busy');
export { KESIT };
