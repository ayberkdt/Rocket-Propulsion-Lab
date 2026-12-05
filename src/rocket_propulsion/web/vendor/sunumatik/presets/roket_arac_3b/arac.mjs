/* arac.mjs — GERÇEK ROKETLER 3B ana modülü: sahne, bölümler, sinematik diziler, kesit, ölçek, etiketler, panel (2026-12-04).
 *
 * Zaman sözleşmesi: dizi saati a (s) tek durum değişkenidir; kamera, araç durumu, plüm ve duman a'nın SAF fonksiyonudur.
 *   oynarken a += dt · hız · ?export=1&t=a durağan kare · azaltılmış hareket: a sabit (kahraman karesi), Oynat → sonraki olay.
 * Kamera: çekim listesi (zaman.mjs CEKIMLER) kamerayı sürer; kullanıcı sürüklerse kamera ona geçer ve yalnız odak noktasını izler.
 * URL: ?sahne=saturn|falcon|soyuz|kesit|olcek · ?arac= (kesit aracı) · ?export=1&t=. */
import { THREE, ortam as urlOrtam, kurSahne, kameraYonetmeni, dongu, zemin, derleEszamansiz } from '../roket_3b_ortak/sahne.mjs';
import { malzemeler } from '../roket_3b_ortak/malzeme.mjs';
import { ondalik } from '../roket_motor_ortak/renk.mjs';
import { insanKur, DURUSLAR } from '../core/insan-figur.mjs';
import { SATURN, FALCON, SOYUZ, KAYNAKLAR, ERISIM, INSAN_BOY } from './arac-veri.mjs';
import { SEKANS, OLAYLAR, DURUM, CEKIMLER, gorevSaati, saatYazi, sonOlay, cekim, disBasinc, yakitSeviyesi, olay } from './zaman.mjs';
import { motorMalzemeleri, ayrintiTak, plumBagla } from './motor.mjs';
import { saturnKur } from './saturn.mjs';
import { falconKur } from './falcon.mjs';
import { soyuzKur } from './soyuz.mjs';
import { gokKubbe, zeminKur, rampaKur, denizKur, dumanKur, kivilcimKur } from './ortam.mjs';
import { rampaIyilestir } from './rampa.mjs';
import { gemiHareket } from './gemi.mjs';
import { etiketDuzeni, siviMalzemeleri } from './parca.mjs';
import { yorungeKur, grafikKur, karsilastirmaHtml, T_MAX, KK, RENK as YOR_RENK } from './yorunge-sahne.mjs';
import { KAYNAK_YOR, ERISIM_YOR, ARAC_YOR } from './yorunge.mjs';
import { yakalamaDurum, YAKALAMA_CEKIM, YAKALAMA_SURE, SH, KULE, STARSHIP_KAYNAK, superHeavyKur, RAPTOR } from './starship.mjs';
import { RAPTOR_GEO } from '../roket_3b_ortak/parca/index.mjs';
import { raptorKume } from './raptor-kume.mjs';
import { yakalamaKulesiKur } from './kule.mjs';
import { RAMPA_KAYNAK } from './rampa.mjs';
import { tagLabel, labelOff } from '../core/label-layout.mjs';
const KAYN = { ...STARSHIP_KAYNAK, ...RAMPA_KAYNAK, ...KAYNAKLAR };

const O = urlOrtam();
const $ = (id) => document.getElementById(id);
const kap = $('r3-sahne');
const S = kurSahne(kap, { DISA: O.DISA, arkaPlan: 'uzay', bloom: { guc: 0.85 }, fov: 30 });
S.kamera.far = 4000; S.kamera.near = 0.1; S.kamera.updateProjectionMatrix();
S.kontrol.maxDistance = 900; S.kontrol.minDistance = 3;
const YON = kameraYonetmeni(S.kamera, S.kontrol, O.azHareket);
const M = malzemeler(THREE);
Object.assign(M, siviMalzemeleri(THREE));   // kesit sıvıları: bu sayfanın kendi malzeme örneği (ortak dosya değişmez)
const MM0 = motorMalzemeleri(THREE, M);
const mm = () => ({ ...MM0, ic: MM0.ic.clone() });

/* ── araçlar ── */
const A = {
  saturn: saturnKur(THREE, M, { sic: mm(), sii: mm(), sivb: mm(), kesit: mm() }),
  falcon: falconKur(THREE, M, { s1: mm(), s2: mm(), kesit: mm() }),
  soyuz: soyuzKur(THREE, M, { cek: mm(), itici: mm(), ucuncu: mm(), kesit: mm() }),
};
const VERI = { saturn: SATURN, falcon: FALCON, soyuz: SOYUZ };
for (const k in A) S.scene.add(A[k].grup);
/* yakın çekim LOD (roket_3b_ortak/parca, detay 'orta'): yalnız çekim alanı ayrinti olan çekimlerde görünür; uzakta basit motor.mjs */
/* Tembel kurulum: parçalar sayfa hazır olduktan sonra boşta, motor motor kurulur (açılış süresi); gerekirse o anda kurulur.
   Yalnız kameraya en yakın YAKIN_ADET kayıt ayrıntılı çizilir (ölçüm: 5 F-1'in hepsi ayrıntılıyken 54 fps; Merlin'ler tek örnekli kayıt). */
const AYRINTI = {}, YAKIN_ADET = { saturn: 3, falcon: 1, soyuz: 0 };
/* F-1: motor başına bir kayıt (en yakın YAKIN_ADET tanesi ayrıntılı). Merlin 1D: dokuz motor TEK kayıt (şablon bir kez kurulur, ornekle ile dokuz kopya). */
for (const k in A) {
  AYRINTI[k] = []; const merlin = [];
  A[k].grup.traverse(o => { if (o.name === 'motor:F-1') AYRINTI[k].push({ motor: o, a: null }); else if (o.name === 'motor:Merlin 1D') merlin.push(o); });
  if (merlin.length) AYRINTI[k].push({ motor: merlin[0], motorlar: merlin, a: null });
}
const ayrintiKur = (e) => (e.a ??= ayrintiTak(THREE, M, e.motor, e.motorlar ?? null));
const _wp = new THREE.Vector3();

/* ── ortam ── */
const gok = gokKubbe(THREE); S.scene.add(gok.mesh);
const yer = zeminKur(THREE); S.scene.add(yer);
const studyo = zemin(THREE, { r: 60 }); S.scene.add(studyo);
const RAMPA_P = {
  saturn: { s: 64, d: 17, yuk: 8, kuleBoy: 116, kuleX: 30, kuleEn: 12, kollar: [], tohum: 3, direk: { y: 2.4, r: 4.6, en: 1.1, aci0: 0 } },
  falcon: { s: 36, d: 8, yuk: 5, kuleBoy: 64, kuleX: 13, kuleEn: 8, kollar: [], tohum: 4, direk: { y: 1.1, r: 1.72, en: 0.4, aci0: Math.PI / 8 } },
  soyuz: { s: 44, d: 13, yuk: 14, kuleBoy: 46, kuleX: 24, kuleEn: 9, kollar: [], tohum: 5, kuleVar: false, cukurAgzi: true },   // Soyuz: servis kulesi yok, lale kafesleri taşır
};
/* rampalar tembel kurulur: yalnız o araç bölümüne girilince (ayrıntılı kafes kuleler açılış süresini artırmasın) */
const RAMPA = {};
function rampaAl(k) {
  if (RAMPA[k]) return RAMPA[k];
  const p = RAMPA_P[k], r = rampaIyilestir(THREE, M, rampaKur(THREE, M, p), k, p);
  r.grup.visible = false; S.scene.add(r.grup); RAMPA[k] = r;
  if (k === 'soyuz') { r.grup.add(A.soyuz.kollar); A.soyuz.kollar.position.y = TABAN_Y.soyuz; }
  return r;
}
/* yörünge ve yakalama sahneleri tembel kurulur (yalnız bölüme girilince) */
let YOR_ = null, YAK_ = null, GRAF_ = null;
function yorAl() {
  if (!YOR_) { YOR_ = yorungeKur(THREE); YOR_.grup.visible = false; S.scene.add(YOR_.grup); GRAF_ = grafikKur($('p-grafik'), YOR_.Y, YOR_.D); }
  return YOR_;
}
function yakAl() {
  if (YAK_) return YAK_;
  const kule = yakalamaKulesiKur(THREE, M), sh = superHeavyKur(THREE, M), rk = raptorKume(THREE, M, sh), g = new THREE.Group(); g.name = 'yakalama sahnesi';
  g.add(kule.grup, sh.grup);
  /* motor yanması: Falcon 9'daki gibi eş alanlı küme plümü (plum.mjs: Pack hücresi, Mach diski, pe/pa rejimi; metaloks şeffaf mavi + pembe şok).
     re_eş = √n · re (n motorun toplam çıkış alanı). 13 iç motor → 3 merkez motor. pc 30 MPa (roket_motor_3b/model.mjs, TT_300), ε RAPTOR_GEO
     (türetilmiş), re ölçekli (RAPTOR.olcek). Plüm boyu gösterim: kısılmış iniş yakışı, deniz seviyesi. */
  const reR = RAPTOR.re.v * RAPTOR.olcek.v, alevG = new THREE.Group();
  const kume = (n, L, parlak) => { const p = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { re: Math.sqrt(n) * reR, eps: RAPTOR_GEO.eps.v, pc: 30e6, yakit: 'metalox', uzunluk: L, parlak, adim: 44 }); alevG.add(p.mesh); return p; };
  const p13 = kume(13, 58, 0.42), p3 = kume(3, 34, 0.24);
  alevG.position.y = -1.3; sh.grup.add(alevG);   // alev, ayrıntılı Raptor çıkış düzleminde (tabanın 1,5 m altı) başlar
  const cap = {}; for (const k of ['kule', 'kol', 'olm', 'qd', 'sh', 'kanat', 'motor', 'plaka']) { cap[k] = new THREE.Object3D(); g.add(cap[k]); }
  g.visible = false; S.scene.add(g);
  /* ayrıntılı Raptor gölgelendiricileri boşta derlenir (yakın kamera çekimi ilk göründüğü karede donma yapmasın); dışa aktarımda ilk karede eşzamanlı derlenir */
  if (!O.DISA && rk.sablon) setTimeout(() => rk.isit(() => derleEszamansiz(S, rk.grup, S.scene)), 1200);
  YAK_ = { grup: g, kule, sh, rk, alevG, p13, p3, cap }; return YAK_;
}
/* araç tabanının tabla üstü yüksekliği (m, gösterim): Saturn ve Falcon tutma direklerinde, Soyuz destek kollarında asılı */
const TABAN_Y = { saturn: 2.4, falcon: 1.1, soyuz: 2.2 };
const TABLA_YUK = { saturn: 8, falcon: 5, soyuz: 14 };   // rampaKur yuk değerleriyle aynı
/* dron gemisi tembel kurulur (yalnız Falcon iniş çekimine yaklaşınca ya da boşta ön yüklemeyle) */
let DENIZ_ = null;
function denizAl() { if (!DENIZ_) { DENIZ_ = denizKur(THREE, M); DENIZ_.grup.visible = false; S.scene.add(DENIZ_.grup); } return DENIZ_; }
/* yer bulutu: alev çukurunun iki ağzından yanlara fışkıran su buharı (ses bastırma suyu) + araç çevresinde yükselen sütun.
   Işık alan küre sprite'lar; alttan alev ışığıyla turuncuya boyanır. Sayılar gösterim. */
const duman = dumanKur(THREE, { n: 420, yayilma: 52, yatay: 1, omur: 16, boy0: 8, boy1: 52, dogum: 9, tohum: 11, renk: [0.93, 0.92, 0.9] }); S.scene.add(duman.mesh);
const sutun = dumanKur(THREE, { n: 160, yayilma: 18, yatay: 0.12, omur: 12, boy0: 6, boy1: 30, dogum: 9, tohum: 12, yukselme: 0.05, renk: [0.86, 0.84, 0.8] }); S.scene.add(sutun.mesh);
for (const b of [duman, sutun]) { b.u.uOrtam.value = 0.9; b.u.uOpak.value = 0.86; b.u.uKeskin.value = 0.75; }
duman.u.uKanal.value = 1;
/* kriyojenik tahliye: T− boyunca soğuk tank yüzeyinden ve tahliye ağızlarından çöken beyaz buhar + tabanda dönen sis (gösterim) */
const buhar = dumanKur(THREE, { n: 200, yayilma: 2.4, yatay: 0.85, omur: 5.5, boy0: 0.9, boy1: 7, dogum: 0, yukselme: -0.16, dongu: true, tohum: 21, renk: [0.96, 0.97, 0.99] }); S.scene.add(buhar.mesh);
const sis = dumanKur(THREE, { n: 90, yayilma: 9, yatay: 1, omur: 10, boy0: 4, boy1: 13, dogum: 0, yukselme: 0, dongu: true, tohum: 23, renk: [0.94, 0.95, 0.97] }); S.scene.add(sis.mesh);
buhar.u.uOrtam.value = sis.u.uOrtam.value = 1.0; buhar.u.uOpak.value = 0.55; sis.u.uOpak.value = 0.3;
buhar.u.uRuzgar.value.set(0.9, 0, -0.35); sis.u.uRuzgar.value.set(0.5, 0, -0.2);
buhar.u.uUzama.value = 1.4; buhar.u.uKeskin.value = 0.25;   // pamuk topu değil: akış yönünde uzayan ince buhar şeritleri
/* ateşleme ateş topu: yakıtça zengin ilk saniyelerde tabla çevresinden kabaran koyu turuncu alev/is bulutu, içten alevle aydınlanır */
const alev = dumanKur(THREE, { n: 110, yayilma: 11, yatay: 0.9, omur: 3.4, boy0: 2.2, boy1: 7, dogum: 5, yukselme: 0.45, tohum: 31, renk: [0.12, 0.07, 0.04] }); S.scene.add(alev.mesh);
alev.u.uOrtam.value = 0.35; alev.u.uOpak.value = 0.9; alev.u.uKeskin.value = 0.85;
/* su püskürtmesinden doğan, zeminde yuvarlanarak dışa açılan beyaz buhar halkası (ses bastırma suyu; gösterim) */
const yuvarlan = dumanKur(THREE, { n: 160, yayilma: 14, yatay: 1, omur: 12, boy0: 2, boy1: 9, dogum: 10, yukselme: 0, tohum: 37, renk: [0.86, 0.87, 0.88] }); S.scene.add(yuvarlan.mesh);
yuvarlan.u.uOrtam.value = 0.95; yuvarlan.u.uOpak.value = 0.6; yuvarlan.u.uKanal.value = 1;   // alev kanalının iki ağzından (±z) zeminde dışa yuvarlanır yuvarlan.u.uKeskin.value = 0.7;
/* kıvılcım ve akkor parçacık (ateşleme) */
const kivilcim = kivilcimKur(THREE, { n: 260, tohum: 43 }); S.scene.add(kivilcim.mesh);
const cukurIsik = new THREE.PointLight(0xff8a3a, 0, 0, 2); cukurIsik.userData.source = 'alev çukuru ve ateş topu ışıması (tabla altından araç tabanına)'; S.scene.add(cukurIsik);
/* tahliye noktaları (araç yerel, m): soğuk tank bölgeleri — Saturn S-IC LOX, S-II, S-IVB; Falcon LOX ve 2. kademe; Soyuz omuz ve itici konileri */
const TAHLIYE = {
  saturn: [[5.1, 34, 0], [-3.6, 31, 3.6], [3.6, 54, -3.6], [-5.1, 60, 0], [3.4, 70, 0], [-2.4, 77, 2.4], [0, 38, 5.1], [0, 64, -5.1]],
  falcon: [[1.85, 38, 0], [-1.3, 31, 1.3], [1.3, 46, -1.3], [-1.85, 51, 0], [0, 26, 1.85]],
  soyuz: [[1.5, 21, 0], [-1.05, 19, 1.05], [2.6, 16, 2.6], [-2.6, 16, -2.6], [0, 24, -1.5]],
};

/* ── ölçek stüdyosu: koyu fon, cilalı (yansıtan) zemin, keskin gölge. Yansıma: aynalanmış kopyalar zeminin altında,
      yarı saydam cilalı zemin onları %20 civarında gösterir (ekran uzayı yansıma yerine; ucuz ve kararlı). ── */
const olcekZemin = new THREE.Mesh(new THREE.CircleGeometry(170, 96), new THREE.MeshPhysicalMaterial({ color: 0x0b0c0f, roughness: 0.3, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.06, transparent: true, opacity: 0.8 }));
olcekZemin.rotation.x = -Math.PI / 2; olcekZemin.receiveShadow = true; olcekZemin.visible = false; olcekZemin.userData.source = 'ölçek stüdyosu: cilalı koyu zemin'; S.scene.add(olcekZemin);
const yansima = new THREE.Group(); yansima.name = 'zemin yansıması (aynalı kopyalar)'; yansima.scale.y = -1; yansima.visible = false; S.scene.add(yansima);
const FON = S.scene.background, STUDYO_FON = new THREE.Color(0x060709);
function yansimaKur() {
  if (yansima.children.length) return;
  /* paylaşımlı geometri/malzemeyle hafif kopya (Object3D.clone userData'yı JSON ile kopyalar; insan figüründe döngüsel) */
  const kopya = (o) => {
    let k;
    if (o.isInstancedMesh) { k = new THREE.InstancedMesh(o.geometry, o.material, o.count); k.instanceMatrix = o.instanceMatrix; }
    else if (o.isSkinnedMesh || o.isLight || o.isLine || o.isPoints || o.isSprite) return null;
    else if (o.isMesh) { if (o.material?.isShaderMaterial || o.material?.blending === THREE.AdditiveBlending) return null; k = new THREE.Mesh(o.geometry, o.material); }
    else k = new THREE.Group();
    k.position.copy(o.position); k.quaternion.copy(o.quaternion); k.scale.copy(o.scale); k.visible = o.visible;
    for (const c of o.children) { const kc = kopya(c); if (kc) k.add(kc); }
    return k;
  };
  for (const o of [A.saturn.grup, A.falcon.grup, A.soyuz.grup, insan]) { const k = kopya(o); if (k) yansima.add(k); }
}

/* ── ölçek: insan + ölçü çizgileri ── */
const insan = new THREE.Group(); insan.name = 'ölçek insanı';
{ const f = insanKur(THREE, { boy: INSAN_BOY.v, yukariY: true, sacTip: 'yok' }); f.uygula(DURUSLAR.ayakta); insan.add(f.kok); insan.traverse(o => { if (o.isMesh) { o.castShadow = true; } }); }
S.scene.add(insan);
const OLCEK_X = { soyuz: -26, falcon: -2, saturn: 26 };   // soldan sağa artan boy: başlık bloğu kısa aracın üstünde kalır
const olcuCizgi = new THREE.Group(); S.scene.add(olcuCizgi);
{
  const m = new THREE.LineBasicMaterial({ color: 0x9aa1ad });
  for (const k of ['saturn', 'falcon', 'soyuz']) {
    const x = OLCEK_X[k] + (k === 'saturn' ? 12 : k === 'falcon' ? 5 : -8), h = VERI[k].toplamBoy.v;
    const p = [[x, 0, 0], [x, h, 0], [x - 1.2, 0, 0], [x + 1.2, 0, 0], [x - 1.2, h, 0], [x + 1.2, h, 0]].map(v => new THREE.Vector3(...v));
    const g = new THREE.BufferGeometry().setFromPoints([p[0], p[1], p[2], p[3], p[4], p[5]]);
    olcuCizgi.add(new THREE.LineSegments(g, m));
  }
}

/* ── ışık ayarı (ortam başına; kaynaklar adlandırılmış) ──
 * Fırlatma fotoğrafçılığı düzeni: TEK güçlü güneş (sıcak, alçak, uzun gölge) + gökyüzü dolgusu (yarıküre, mavi üst / toprak alt);
 * stüdyo ortam haritası kısık (düz, plastik görünümün kaynağıydı). Güneş yönü gölge kamerasına da uygulanır. */
const { anahtar, kenar, dolgu } = S.isiklar;
const GUNES = new THREE.Vector3(-0.62, 0.34, 0.71).normalize();
{ const gk0 = S.golgeKutusu; S.golgeKutusu = (m = [0, 0, 0], r = 5) => { gk0(m, r); anahtar.position.set(m[0], m[1], m[2]).addScaledVector(GUNES, r * 2.5); }; }
function isikAyarla(tur) {
  if (tur === 'ucus') {
    GUNES.set(-0.55, 0.42, 0.72).normalize();
    anahtar.intensity = 5.2; anahtar.color.set(0xfff8f0); anahtar.userData.source = 'Güneş (atmosfer üstü: beyaz, sert; tek kaynak)';
    kenar.intensity = 0.0; dolgu.intensity = 0.22; dolgu.color.set(0x6d8fc4); dolgu.groundColor.set(0x1d3a66); dolgu.userData.source = 'Dünya yansıması (alttan mavi)';
    S.scene.environmentIntensity = 0.14;
  } else if (tur === 'rampa' || tur === 'deniz') {
    GUNES.set(-0.62, 0.34, 0.71).normalize();
    anahtar.intensity = 5.6; anahtar.color.set(0xffdcb6); anahtar.userData.source = 'Güneş (sabah, ≈ 20° yükseklik: sıcak, uzun gölge)';
    kenar.intensity = 0.0; dolgu.intensity = 0.38; dolgu.color.set(0x8fb2e6); dolgu.groundColor.set(0x5b4c3c); dolgu.userData.source = 'gökyüzü dolgusu (mavi üst) + toprak sıçraması';
    S.scene.environmentIntensity = 0.12;
  } else {
    GUNES.set(-0.5, 0.62, 0.6).normalize();
    anahtar.intensity = tur === 'olcek' ? 4.2 : 2.6; anahtar.color.set(0xfff1e0); anahtar.userData.source = 'anahtar ışık: stüdyo spotu (keskin gölge)';
    kenar.intensity = tur === 'olcek' ? 2.4 : 1.4; kenar.userData.source = 'kenar ışığı: soğuk karşı spot (silueti fondan ayırır)';
    dolgu.intensity = 0.14; dolgu.color.set(0x8090a8); dolgu.groundColor.set(0x0a0b0e);
    S.scene.environmentIntensity = tur === 'olcek' ? 0.28 : 0.85;
  }
  gok.u.uGunes.value.copy(GUNES);
}

/* ── bölümler ── */
const BOLUMLER = [
  { id: 'saturn', ad: 'Saturn V' }, { id: 'falcon', ad: 'Falcon 9' }, { id: 'soyuz', ad: 'Soyuz' }, { id: 'kesit', ad: 'Kesit' }, { id: 'olcek', ad: 'Ölçek' },
  { id: 'yorunge', ad: 'Yörünge' }, { id: 'yakalama', ad: 'Yakalama' },
];
const nav = $('r3-nav');
BOLUMLER.forEach((b, i) => { const e = document.createElement('button'); e.type = 'button'; e.dataset.id = b.id; e.innerHTML = `<i>0${i + 1}</i>${b.ad}`; e.addEventListener('click', () => bolumAc(b.id)); nav.append(e); });

const durum = { bolum: null, a: 0, oynuyor: !O.azHareket, hiz: 1, kesitArac: ['saturn', 'falcon', 'soyuz'].includes(O.q.get('arac')) ? O.q.get('arac') : 'saturn', yorArac: ['saturn', 'falcon', 'soyuz'].includes(O.q.get('arac')) ? O.q.get('arac') : 'falcon', kesitAcik: true, serbest: false, sonOdak: new THREE.Vector3(), sonCekim: -1 };
const ARACLAR = ['saturn', 'falcon', 'soyuz'];
const POSTER = { saturn: 1.5, falcon: 1.5, soyuz: 1.5, kesit: 0, olcek: 0, yorunge: 22, yakalama: 9 };
S.kontrol.addEventListener('start', () => { durum.serbest = true; });

/* ── panel metinleri ── */
const f2 = (n) => ondalik(n, 2), f1 = (n) => ondalik(n, 1);
const PANEL = {
  saturn: { ad: 'Saturn V · Apollo 11', ac: 'Üç kademeli Ay roketi. S-IC’nin beş F-1 motoru kerosen ve sıvı oksijen yakar; S-II ve S-IVB sıvı hidrojenli J-2 kullanır. Dizi Apollo 11’in kaynaklı görev saatleriyle oynar: kalkış, merkez motor kesmesi, ullage ve retro roketlerle ayrılma, S-II ateşlemesi, ara kademe ve kaçış kulesinin atılması.',
    sayi: [['Toplam boy', `${f2(SATURN.toplamBoy.v)} m`], ['Çap', `${f2(SATURN.cap.v)} m`], ['S-IC · S-II · S-IVB', `${f2(SATURN.yigin[0].boy.v)} · ${f2(SATURN.yigin[1].boy.v)} · ${f2(SATURN.yigin[2].boy.v)} m`], ['Kalkış itkisi', `5 × ${ondalik(6770, 0)} kN`], ['F-1 alan oranı', '16 : 1'], ['J-2 alan oranı', '27,5 : 1'], ['LES boyu', `${f2(SATURN.yigin[6].boy.v)} m`]],
    kaynak: ['NASA_KF', 'W_SATV', 'W_SIC', 'W_F1', 'W_J2', 'W_CSM', 'AFJ11'],
    sinir: `SLA boyu (${f2(SATURN.yigin[4].boy.v)} m) toplamdan türetildi: LES boyunun CM tabanından ölçüldüğü varsayıldı; yaygın 8,5 m değeri bu oturumda doğrulanmadı. Bölüm oranları, kanat ve kaporta biçimi, dış motor yarıçapı (3,9 m) gösterimdir. Ayrılma ivmeleri ve dönüşler görsel; görev saatleri kaynaklı. Dış kesme (T+163,2 s) ayrılmadan 1 s önce varsayıldı.` },
  falcon: { ad: 'Falcon 9 Block 5', ac: 'İki kademeli, birinci kademesi geri dönen araç. Dokuz Merlin 1D oktaweb düzenindedir; TEA-TEB ateşleyicisi ilk alevi yeşile boyar. Dizi bir Starlink uçuşunun görev saatlerini izler: MECO, ayrılma, MVac ateşlemesi, kaporta ayrılması, sonra birinci kademenin giriş ve iniş yakışları; ızgara kanatlar ve bacaklar açılır.',
    sayi: [['Toplam boy', '70 m'], ['Çap', `${f2(FALCON.cap.v)} m`], ['Kaporta', `Ø ${f1(5.2)} m × 13 m`], ['1. kademe', `${f1(41.2)} m (ara kademeyle ${f1(47.7)})`], ['Kalkış itkisi', '9 × 845 kN'], ['MVac alan oranı', '165 : 1'], ['MVac lüle çapı', `${f1(3.3)} m`]],
    kaynak: ['W_F9', 'W_F9B5', 'W_MERLIN', 'SLS_F9', 'IGN'],
    sinir: `2. kademenin ara kademeye giren boyu (${f1(FALCON.s2Ortusme.v)} m) yığın toplamından türetildi. Merlin 1D boyu, deniz seviyesi alan oranı (16), bacak boyu ve açısı, ızgara kanat ölçüsü kaynakta yok (gösterim). Dönüş manevrası ve bacak açılma anı varsayım; Starlink uçuşu dron gemisine indiği için geri dönüş yakışı yoktur.` },
  soyuz: { ad: 'Soyuz-2.1a', ac: 'R-7 ailesinin bugünkü üyesi. Dört konik yan itici ve çekirdek yerde birlikte ateşlenir. 118. saniyede iticiler üst bağlantılarından kurtulup dışa açılır ve yerden bakana bir haç çizer (Korolev haçı). 3. kademe, çekirdek ayrılmadan önce kafes ara kademenin içinden ateşlenir (sıcak ayrılma).',
    sayi: [['Toplam boy', `${f1(46.3)} m`], ['Açıklık', `${f1(10.3)} m`], ['Çekirdek', `${f1(27.1)} m · Ø ${f2(2.95)} m`], ['Yan itici', `${f1(19.6)} m · Ø ${f2(2.68)} m`], ['Kalkış itkisi', `${ondalik(4149, 0)} kN`], ['RD-107A', '4 oda + 2 vernier'], ['RD-108A', '4 oda + 4 vernier']],
    kaynak: ['W_SOYUZ2', 'W_RD107', 'W_RD0110', 'SLS_SOY', 'RSW_R7'],
    sinir: 'Kaporta çapı (3,0 m) varsayım, kaporta + yük boyu (12,5 m) türetildi. Çekirdek bel çapı, itici koni başlangıcı ve kanat ölçüsü gösterim. Ateşleme anı ve sıcak ayrılma süresi (2 s) varsayım; Korolev haçındaki dönüş ivmesi ve sönen itici alevi görsel. Lale destek kafeslerinin aracı belinden tutup kalkışta geriye düştüğü RSW_R7’den; kafes kesiti ve ölçüleri gösterim.' },
  kesit: { ad: 'Kesit: tanklar ve yakıt', ac: 'Çeyreği açılmış gövde tankları, ortak perdeleri, besleme hatlarını ve motorları gösterir. Oynat, kademeleri sırayla yakar: sıvı seviyesi her kademenin yanma süresi boyunca düşer. Renkler: LOX mavi, RP-1/kerosen sarı, LH₂ soluk mavi.',
    sayi: [], kaynak: ['W_SATV', 'W_F9', 'W_SOYUZ2'], sinir: 'Tank sınırları, kubbe derinlikleri ve iç hatların yeri gösterimdir; seviye hacimle değil yükseklikle doğrusal düşer. Falcon 9 2. kademe ve Soyuz 3. kademe tank sırası varsayımdır.' },
  olcek: { ad: 'Ölçek: üç araç yan yana', ac: 'Üç araç aynı zeminde, aynı ölçekte; aralarında 1,83 m’lik bir insan duruyor. Saturn V, Soyuz’un neredeyse iki buçuk katıdır. Oynat, kamerayı insandan Saturn V’in kaçış kulesine kaldırır.',
    sayi: [['Saturn V', `${f2(SATURN.toplamBoy.v)} m`], ['Falcon 9', '70 m'], ['Soyuz-2', `${f1(46.3)} m`], ['İnsan (Modulor)', `${f2(INSAN_BOY.v)} m`], ['Saturn V / insan', `${ondalik(SATURN.toplamBoy.v / INSAN_BOY.v, 0)} kat`]],
    kaynak: ['NASA_KF', 'W_F9', 'W_SOYUZ2', 'MODULOR'], sinir: 'Araçlar kalkış yapılandırmasında, rampa ekipmanı olmadan; zemin ortaktır.' },
};
PANEL.yorunge = { ad: 'Yörünge: fiziksel çıkış yolu', ac: 'Üç aracın kalkıştan park yörüngesine yolu, tek bir model ile hesaplanır: itki, kütle akışı, üstel atmosferde sürükleme, yerçekimi dönüşü ve kademe atımı. Yol Dünya’ya göre, eğri bir yer kesiti üstünde çizilir; irtifa ×' + KK + ' abartılıdır. Falcon 9’da kesikli çizgi birinci kademenin dron gemisine dönüşüdür. Seçili araç vurgulanır; değerler kaynak aralığıyla karşılaştırılır.',
  sayi: [], kaynak: ['SP4029', 'W_SATV', 'W_F9B5', 'W_SOYUZ2', 'SLS_F9', 'SLS_SOY'],
  sinir: '2B nokta kütle modeli: azimut, eğim, basıklık, rüzgâr ve gerçek Cd(M, α) tabloları yok; güdüm gerçek uçuş yazılımı değil, sonucu kaynak aralığına oturtmak için ayarlanmış basit bir yasadır (doğruluk: büyüklük mertebesi ve olay sırası). Falcon 9 MECO ve Soyuz ayrılma irtifa/hız aralıkları kaynakta bulunamadı: ‘varsayım’. Birinci kademe dönüşü yalnız dron gemisi yolu (kısmî boostback) çözüldü; fırlatma yerine dönüş (RTLS) çözülemedi. Dönüş olay saatleri zaman.mjs görev saatlerinden birkaç on saniye farklıdır (giriş yakışı ≈ T+393 s modelde, T+365 s dizide; iniş ≈ T+526 s, T+495 s).' };
PANEL.yakalama = { ad: 'Starship Super Heavy: kuleyle yakalama', ac: 'Super Heavy güçlendirici ayrılmadan sonra geri döner, son yanmada 13 motordan 3 motora düşer ve kuleye dikey iner. Kule kolları (chopsticks) kapanıp ızgara kanatların altındaki iki pimi tutar; motorlar kesilir, kollar güçlendiriciyi fırlatma tablasına (OLM) indirir, kelepçeler kapanır ve tablanın hızlı ayrılma birimi güçlendiriciye bağlanır.',
  sayi: [['Super Heavy boyu', `${SH.boy.v} m`], ['Çap', `${SH.cap.v} m`], ['Raptor', `${SH.motor.v}`], ['Izgara kanat', `${SH.kanat.v}`], ['Yakalama pimi', `${SH.pimAdet.v}`], ['Kule (varsayım)', `≈ ${KULE.boy.v} m`]],
  kaynak: ['W_SS', 'SPACE', 'TWEAK'], sinir: 'Super Heavy boyu, çap ve motor sayısı kaynaklı. Kule yüksekliği (146 m) kaynakta doğrulanamadı: bir haber kaynağı 134 m diyor (varsayım). OLM yüksekliği, kol uzunluğu, pim yüksekliği, kafes kesiti, ızgara kanat ölçüsü ve inişin zaman çizgisi gösterimdir. Son yanma sabit yavaşlamayla (100 m/s, 7,2 s) çizildi; gerçek profil değil. Raptor çanları basit modeldir; yazı ve logo yok.' };
const KESIT_SAYI = {
  saturn: [['S-IC', 'LOX üstte · RP-1 altta'], ['S-II', 'LH₂ üstte · ortak perde · LOX'], ['S-IVB', 'LH₂ üstte · ortak perde · LOX'], ['S-IC yanması', '150 s'], ['S-II yanması', '395 s']],
  falcon: [['1. kademe', 'LOX üstte · RP-1 altta'], ['LOX besleme', 'yakıt tankının içinden'], ['1. kademe yanması', '162 s'], ['2. kademe yanması', '397 s']],
  soyuz: [['Çekirdek', 'LOX omuzda · kerosen belde'], ['Yan itici', 'LOX konide · kerosen silindirde'], ['İtici yanması', '118 s'], ['Çekirdek yanması', '286 s']],
};
function panelYaz(id) {
  const P = PANEL[id];
  $('p-baslik').textContent = P.ad; $('p-aciklama').textContent = P.ac;
  const sayi = id === 'kesit' ? KESIT_SAYI[durum.kesitArac] : P.sayi;
  $('p-sayilar').innerHTML = id === 'yorunge' ? karsilastirmaHtml(durum.yorArac, yorAl().Y) : sayi.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('');
  $('p-grafik-bolum').hidden = id !== 'yorunge';
  const olayVar = ARACLAR.includes(id);
  $('p-olay-bolum').hidden = !olayVar;
  if (olayVar) $('p-olaylar').innerHTML = OLAYLAR[id].map(o => `<li data-olay="${o.id}"><b>${saatYazi(o.t.v)}</b><span>${o.ad}${o.t.tur === 'kaynak' ? '' : ` <small>(${o.t.tur})</small>`}</span></li>`).join('');
  $('p-kaynak').innerHTML = P.kaynak.map(k => { const y = id === 'yorunge', K = y ? KAYNAK_YOR[k] : KAYN[k]; return `<li><a href="${K.url}" rel="noopener">${K.ad}</a> — erişim ${(y || !KAYNAKLAR[k] ? ERISIM_YOR : ERISIM).split('-').reverse().join('.')}</li>`; }).join('');
  $('p-sinir').textContent = P.sinir;
}

/* ── etiketler ── */
const ul = $('r3-etiketler'), svg = $('r3-liderler');
let etiketSet = [], etiketDom = [];
function etiketKur(liste) {
  etiketSet = liste; ul.innerHTML = ''; svg.innerHTML = '';
  etiketDom = liste.map((e, i) => { const li = document.createElement('li'); li.className = 'r3-etiket'; tagLabel(li, e.oncelik ?? (i < 3 ? 1 : 2)); li.innerHTML = `<b>${e.ad}</b><span>${e.alt}</span>`; ul.append(li); const pl = document.createElementNS('http://www.w3.org/2000/svg', 'polyline'); const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); c.setAttribute('r', '3'); svg.append(pl, c); return { li, pl, c, w: 0, h: 0 }; });
}
let etiketGoster = null;   // yakalama çekimlerinde: yalnız bu kimlikli etiketler (çekim.etiket); null = hepsi
const v3 = new THREE.Vector3();
function etiketCiz(goster) {
  ul.hidden = svg.style.display = '';
  if (!goster || !etiketSet.length) { ul.hidden = true; svg.style.display = 'none'; return; }
  const W = kap.clientWidth, H = kap.clientHeight, bb = $('r3-baslik-blok').getBoundingClientRect(), kb = kap.getBoundingClientRect();
  const solUst = bb.bottom - kb.top + 24;
  const capalar = [];
  etiketSet.forEach((e, i) => {
    const d = etiketDom[i]; const mt = d.li.textContent; if (!d.w || d.metin !== mt) { const r = d.li.getBoundingClientRect(); if (r.width) { d.w = Math.ceil(r.width); d.h = Math.ceil(r.height); d.metin = mt; } }   // metin çevrilince (dil.js) genişlik yeniden ölçülür: sağdaki etiket taşıp kırpılmasın
    (e.nesne ?? e.kok).localToWorld(v3.set(...e.yerel)); v3.project(S.kamera);
    const vis = v3.z < 1 && Math.abs(v3.x) < 1.05 && Math.abs(v3.y) < 1.05 && (!etiketGoster || etiketGoster.includes(e.id)) && !labelOff(d.li);   // hidden by the Labels control: no slot, no leader
    d.li.hidden = !vis; d.pl.style.display = d.c.style.display = vis ? '' : 'none';
    if (vis) capalar.push({ id: i, x: (v3.x + 1) / 2 * W, y: (1 - v3.y) / 2 * H, w: d.w || 0, h: d.h || 0, taraf: e.taraf });   // e.taraf: sahne sütunu zorlayabilir (yer seviyesi çapası: çizgi Dünya kesitini kesmesin)
  });
  const mx = capalar.length ? capalar.reduce((s, c) => s + c.x, 0) / capalar.length : W / 2;
  for (const y of etiketDuzeni(capalar, { W, H, solUst, pay: 24, merkezX: mx })) {
    const d = etiketDom[y.id]; d.li.style.left = y.x + 'px'; d.li.style.top = y.y + 'px';
    d.pl.setAttribute('points', y.cizgi.map(p => p.join(',')).join(' ')); d.c.setAttribute('cx', y.cizgi[0][0]); d.c.setAttribute('cy', y.cizgi[0][1]);
  }
}

/* ── denetimler ── */
const btn = $('r3-oynat'), zaman = $('r3-zaman'), zamanO = $('r3-zaman-o'), hiz = $('r3-hiz'), hizO = $('r3-hiz-o'), secim = $('r3-arac-secim'), kesitBtn = $('r3-kesit');
function dugmeYaz() { btn.textContent = O.azHareket ? 'Sonraki olay' : durum.oynuyor ? 'Duraklat' : 'Oynat'; }
btn.addEventListener('click', () => {
  if (O.azHareket) {   // hareketsiz kipte: bir sonraki çekime / olaya atla (zaman akmaz)
    const id = durum.bolum, sure = SEKANS[id].sure;
    if (ARACLAR.includes(id)) { const L = CEKIMLER[id], i = (cekim(id, durum.a).i + 1) % L.length; durum.a = L[i].a + (i === 0 ? POSTER[id] : 1.2); }
    else durum.a = durum.a + sure / 4 > sure ? 0 : durum.a + sure / 4;
    D.ciz(); return;
  }
  const id = durum.bolum;
  if (!durum.oynuyor && durum.a >= SEKANS[id].sure - 0.05) durum.a = 0;
  durum.oynuyor = !durum.oynuyor; dugmeYaz(); D.ciz();
});
zaman.addEventListener('input', () => { durum.a = Number(zaman.value); D.ciz(); });
hiz.addEventListener('input', () => { durum.hiz = Number(hiz.value); hizO.textContent = `${ondalik(durum.hiz, 2)}×`; });
for (const r of secim.querySelectorAll('input')) r.checked = r.value === durum.kesitArac;   // ?arac= ile gelen seçim radyoya yansısın
secim.addEventListener('change', (e) => { if (durum.bolum === 'yorunge') { durum.yorArac = e.target.value; etiketKur(yorAl().etiketler(durum.yorArac)); panelYaz('yorunge'); D.ciz(); } else { durum.kesitArac = e.target.value; kesitDegis(); } });
kesitBtn.addEventListener('click', () => { durum.kesitAcik = !durum.kesitAcik; kesitBtn.setAttribute('aria-pressed', String(durum.kesitAcik)); kesitBtn.textContent = durum.kesitAcik ? 'Kesit açık' : 'Kesit kapalı'; kesitDegis(); });

/* ── bölüm açma ── */
const KESIT_KAMERA = { saturn: { konum: [138, 66, 174], hedef: [0, 54, 0] }, falcon: { konum: [84, 40, 106], hedef: [0, 35, 0] }, soyuz: { konum: [60, 26, 76], hedef: [0, 22, 0] } };
const OLCEK_KAMERA = { konum: [60, 52, 215], hedef: [2, 56, 0] };
function gorunurluk(id) {
  const arac = ARACLAR.includes(id);
  for (const k of ARACLAR) {
    A[k].grup.visible = (arac && k === id) || id === 'olcek' || (id === 'kesit' && k === durum.kesitArac && !durum.kesitAcik);
    A[k].grup.position.set(id === 'olcek' ? OLCEK_X[k] : 0, 0, 0);
    if (A[k]._kesit) A[k]._kesit.visible = id === 'kesit' && k === durum.kesitArac && durum.kesitAcik;
    if (RAMPA[k]) RAMPA[k].grup.visible = arac && k === id;
  }
  insan.visible = olcuCizgi.visible = id === 'olcek';
  if (!arac) for (const b of [duman, sutun, buhar, sis, alev, yuvarlan, kivilcim]) b.mesh.visible = false;
  if (!arac) cukurIsik.intensity = 0;   // görünürlük değiştirilmez: ışık sayısı değişirse bütün gölgelendiriciler yeniden derlenir (saniyelerce donma)
  insan.position.set(-14, 0, 9);
  if (DENIZ_) DENIZ_.grup.visible = false;   // araç bölümlerinde aracKare her karede yeniden ayarlar
  const yak = id === 'yakalama', yor = id === 'yorunge';
  if (YOR_) YOR_.grup.visible = yor; if (YAK_) YAK_.grup.visible = yak;
  if (yak) { yer.position.y = -0.02; yer.scale.setScalar(1); }
  yer.visible = arac || yak; studyo.visible = id === 'kesit';
  olcekZemin.visible = yansima.visible = id === 'olcek';
  gok.mesh.visible = arac || yak; S.scene.background = id === 'olcek' ? STUDYO_FON : FON;
  /* yörünge: 10⁴ km ölçeği için kamera derinliği geniş; öteki bölümlerde eski değerler */
  S.kamera.near = yor ? 3 : 0.1; S.kamera.far = yor ? 24000 : 4000; S.kontrol.maxDistance = yor ? 12000 : 900; S.kamera.updateProjectionMatrix();
  /* yörünge: ince Dünya dilimi yandan bakışta okunmaz (kesit tek çizgiye iner): yatay dönüş ±60° ile sınırlı */
  S.kontrol.minAzimuthAngle = yor ? -1.05 : -Infinity; S.kontrol.maxAzimuthAngle = yor ? 1.05 : Infinity;
  if (LEJ) LEJ.hidden = !yor;   // yörünge renk açıklaması yalnız o bölümde (yorungeKare dışında güncellenmiyordu: yakalamada asılı kalıyordu)
  S.ayar.cikis.uAOAcik.value = id === 'kesit' ? 0 : 1;   // SAO bu stüdyo kesitinde bütün kareyi karartıyor (temel katmanda incelenecek): kesitte kapalı
  secim.hidden = !(id === 'kesit' || id === 'yorunge'); kesitBtn.hidden = id !== 'kesit';
  $('r3-secim-yaz').textContent = yor ? 'Vurgulanan araç' : 'Kesiti gösterilen araç';
  for (const r of secim.querySelectorAll('input')) r.checked = r.value === (yor ? durum.yorArac : durum.kesitArac);
}
function kesitDegis() {
  const k = durum.kesitArac;
  if (!A[k]._kesit) { A[k]._kesit = A[k].kesit(); S.scene.add(A[k]._kesit); }
  for (const j of ARACLAR) if (A[j]._kesit) A[j]._kesit.visible = false;
  gorunurluk('kesit');
  etiketKur(durum.kesitAcik ? A[k]._kesit.userData.etiketler.map(e => ({ ...e, nesne: A[k]._kesit })) : A[k].etiketler);
  const kam = KESIT_KAMERA[k]; YON.git({ ...kam, sure: O.azHareket || O.DISA ? 0 : 1.6 }); durum.serbest = false;
  S.golgeKutusu(kam.hedef, VERI[k].toplamBoy.v * 0.75);
  panelYaz('kesit');
}
function bolumAc(id) {
  if (!BOLUMLER.some(b => b.id === id)) id = 'saturn';
  durum.bolum = id; durum.serbest = false; durum.sonCekim = -1; etiketGoster = null;
  for (const b of nav.children) b.setAttribute('aria-current', b.dataset.id === id ? 'page' : 'false');
  durum.a = O.DISA ? (O.t ?? POSTER[id]) : O.azHareket ? POSTER[id] : 0;
  durum.oynuyor = !O.azHareket && ARACLAR.includes(id);
  zaman.max = SEKANS[id].sure; dugmeYaz();
  durum.oynuyor = durum.oynuyor || (!O.azHareket && (id === 'yorunge' || id === 'yakalama'));
  if (ARACLAR.includes(id)) rampaAl(id);
  if (id === 'yorunge') yorAl(); if (id === 'yakalama') yakAl();
  gorunurluk(id); panelYaz(id);
  if (ARACLAR.includes(id)) { etiketKur(A[id].etiketler); }
  else if (id === 'kesit') { kesitDegis(); }
  else if (id === 'yorunge') { etiketKur(yorAl().etiketler(durum.yorArac)); isikAyarla('ucus'); gok.u.uH.value = 0; S.golgeKutusu([0, 0, 0], 50); }
  else if (id === 'yakalama') {
    isikAyarla('rampa'); gok.u.uH.value = 0; S.golgeKutusu([-5, 70, 0], 110);
    const y = yakAl(), p = (ad, alt, k, yerel) => ({ id: 'y-' + k, ad, alt, nesne: y.cap[k], yerel });
    /* OLM işaretçisi kaidenin sağında (6, olmY−1, 8): sağ sütun etiketi tablanın halkasını örtüyordu. Çapa tablanın ön-sol kenarına, etiket boş olan sol sütuna. */
    etiketKur([p('Kule', `≈ ${KULE.boy.v} m (varsayım) · kafes çelik`, 'kule', [0, 0, 0]), p('Kollar (chopsticks)', 'kapanıp iki pimi tutar', 'kol', [0, 0, 0]), { ...p('Fırlatma tablası (OLM)', 'su soğutmalı çelik plaka · kelepçeler', 'olm', [-14, 1.5, 3]), taraf: 'sol' },
      p('Güçlendirici hızlı ayrılma (OLM)', 'yakıt, elektrik ve veri bağlantısı', 'qd', [0, 0, 0]), p('Super Heavy', `${SH.boy.v} m · Ø ${SH.cap.v} m`, 'sh', [0, 0, 0]), p('Izgara kanat', `${SH.kanat.v} adet`, 'kanat', [0, 0, 0]), p('33 Raptor', 'iniş yakışında 13 → 3 motor', 'motor', [0, 0, 0])]);
  } else {
    etiketKur([
      { id: 'o-sat', ad: 'Saturn V', alt: `${f2(SATURN.toplamBoy.v)} m`, nesne: A.saturn.grup, yerel: [0, SATURN.toplamBoy.v, 0] },
      { id: 'o-f9', ad: 'Falcon 9', alt: '70 m', nesne: A.falcon.grup, yerel: [0, 70, 0] },
      { id: 'o-soy', ad: 'Soyuz-2', alt: `${f1(46.3)} m`, nesne: A.soyuz.grup, yerel: [0, 46.3, 0] },
      { id: 'o-ins', ad: 'İnsan', alt: `${f2(INSAN_BOY.v)} m`, nesne: insan, yerel: [0, 1.83, 0] },
    ]);
    isikAyarla('olcek');
    for (const k of ARACLAR) A[k].uygula(DURUM[k](-30), { zaman: 0, pa: 101325, ortam: 'olcek' });
    for (const k of ARACLAR) A[k].uygula({ ...DURUM[k](-30), buz: 0 }, { zaman: 0, pa: 101325, ortam: 'olcek' });
    S.scene.updateMatrixWorld(true); yansimaKur();
    gok.u.uH.value = 0; S.golgeKutusu([0, 40, 0], 72);
  }
  const u = new URL(location.href); u.searchParams.set('sahne', id); history.replaceState(null, '', u);
}

/* ── kare güncelle ── */
const odak = new THREE.Vector3(), lerp3 = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
let sonMetin = '';
function baslikYaz(ust, baslik, alt) { const m = ust + '|' + baslik + '|' + alt; if (m === sonMetin) return; sonMetin = m; $('r3-ust-yazi').textContent = ust; $('r3-baslik').textContent = baslik; $('r3-alt-baslik').textContent = alt; }
/** Objektif: dikey görüş açısı (°) ve yatay kadraj kayması (ekran genişliği oranı; +1/6 → hedef sağ üçte bir çizgisinde). */
let sonObj = '';
function objektif(fov = 30, kay = 0) {
  const k = fov + '|' + kay + '|' + kap.clientWidth + 'x' + kap.clientHeight; if (k === sonObj) return; sonObj = k;
  S.kamera.fov = fov;
  if (kay) { const W = Math.max(1, kap.clientWidth), H = Math.max(1, kap.clientHeight); S.kamera.setViewOffset(W, H, -kay * W, 0, W, H); } else S.kamera.clearViewOffset();
  S.kamera.updateProjectionMatrix();
}
function ortamAyarla(tur, id) {
  for (const k of ARACLAR) if (RAMPA[k]) RAMPA[k].grup.visible = tur === 'rampa' && k === id;
  yer.visible = tur === 'rampa'; if (tur === 'deniz') denizAl(); if (DENIZ_) DENIZ_.grup.visible = tur === 'deniz';
  yer.position.y = tur === 'rampa' ? -TABLA_YUK[id] - 0.02 : -0.02;   // rampa tablası yükseltilmiş platform: zemin tabla tabanında
  isikAyarla(tur);
}
function aracKare(id, dt) {
  const ar = A[id], sek = SEKANS[id];
  const g = gorevSaati(id, durum.a), d = DURUM[id](g), C = cekim(id, durum.a), c = C.c;
  ortamAyarla(c.ortam, id);
  const pa = c.ortam === 'ucus' ? (d.irtifa > 90e3 ? 0 : disBasinc(d.irtifa)) : disBasinc(c.ortam === 'deniz' ? d.inisH : d.h);
  ar.grup.position.y = c.ortam === 'rampa' ? d.h + TABAN_Y[id] : 0;
  ar.uygula(d, { zaman: g, pa, ortam: c.ortam });
  gok.u.uH.value = c.ortam === 'ucus' ? d.irtifa : c.ortam === 'deniz' ? Math.max(0, d.inisH) : d.h; gok.u.uZaman.value = g;
  /* rampa kolları geri salınır */
  for (const k of RAMPA[id].kollar) k.rotation.y = -(d.kollar ?? 0) * 1.1 * (k.userData.isaret ?? 1);
  if (DENIZ_ && c.ortam === 'deniz') {
    DENIZ_.u.uZaman.value = g * 0.6;
    /* gemi sallanır; güverteye oturan kademe aynı hareketi paylaşır; octagrabber inişten sonra altına kayar */
    const h = gemiHareket(g), ts = Math.max(0, 1 - Math.min(1, Math.max(0, (d.inisH - 0.2) / 2.8))) * (d.bacak > 0.95 ? 1 : 0);
    DENIZ_.gemi.grup.position.y = h.y; DENIZ_.gemi.grup.rotation.set(h.vurma, 0, h.yalpa);
    ar.grup.position.y = h.y * ts; ar.grup.rotation.set(h.vurma * ts, 0, h.yalpa * ts);
    DENIZ_.gemi.ayarla(g, olay('falcon', 'inis'));
  } else if (id === 'falcon') { ar.grup.rotation.set(0, 0, 0); }
  /* yer bulutu: alev çukurundan yayılan duman + araç çevresinde yükselen sütun */
  const t0 = olay(id, 'atesleme'), yan = c.ortam === 'rampa' && g > t0;
  const gaz = id === 'saturn' ? Math.max(d.gaz.merkez, ...d.gaz.dis) : id === 'falcon' ? d.gaz.s1 : d.gaz.itici;
  duman.mesh.visible = sutun.mesh.visible = yan;
  /* T− tahliye buharı ve taban sisi: kalkıştan sonra 6 s içinde dağılır */
  const tah = c.ortam === 'rampa' ? 1 - Math.min(1, Math.max(0, g / 6)) : 0;
  buhar.mesh.visible = tah > 0.01; sis.mesh.visible = false;   // taban sisi kapalı: aracın ve kafeslerin önüne pus perdesi düşmesin
  if (tah > 0.01) {
    const bk = durum.serbest ? 1 : (c.buhar ?? 1);   // yakın motor çekimlerinde buhar perdesi inceltilir (kamera perdenin içinde kalmasın)
    const T = TAHLIYE[id]; buhar.u.uKaynakN.value = T.length;
    T.forEach((p, i) => buhar.u.uKaynaklar.value[i].set(p[0], p[1] + ar.grup.position.y, p[2]));
    buhar.u.uZaman.value = g + 20; buhar.u.uOpak.value = 0.26 * tah * bk * (id === 'soyuz' ? 0.55 : 1);   // Soyuz tahliye bulutu kafesin önüne perde olmasın buhar.u.uGunes.value.copy(GUNES);
    sis.u.uZaman.value = g + 20; sis.u.uKaynak.value.set(0, ar.grup.position.y * 0.3 + 0.5, 0); sis.u.uOpak.value = 0.3 * tah * bk; sis.u.uGunes.value.copy(GUNES);
    const sk = id === 'saturn' ? 1 : 0.55; sis.u.uYayilma.value = 9 * sk; buhar.u.uBoy1.value = 7 * sk;
  }
  duman.u.uGunes.value.copy(GUNES); sutun.u.uGunes.value.copy(GUNES);
  const ta = g - t0, ates = c.ortam === 'rampa' && ta > 0 && ta < 14;
  alev.mesh.visible = ates;
  cukurIsik.position.set(0, 1.5, 0); cukurIsik.intensity = c.ortam === 'rampa' ? (id === 'saturn' ? 140 : 70) * gaz * (1 - Math.min(1, Math.max(0, d.h - 30) / 120)) : 0;
  kivilcim.mesh.visible = ates && ta < 9; yuvarlan.mesh.visible = ates || (c.ortam === 'rampa' && ta > 0 && ta < 22);
  if (yuvarlan.mesh.visible) {
    const sk = id === 'saturn' ? 1 : id === 'falcon' ? 0.55 : 0.6;
    yuvarlan.u.uKanal.value = id === 'soyuz' ? 2 : 1; yuvarlan.u.uKanalAci.value = Math.PI / 2; yuvarlan.u.uZaman.value = ta; yuvarlan.u.uKaynak.value.set(0, 0.4, 0); yuvarlan.u.uYayilma.value = 14 * sk; yuvarlan.u.uBoy1.value = 9 * sk; yuvarlan.u.uBoy0.value = 2 * sk;
    yuvarlan.u.uGunes.value.copy(GUNES); yuvarlan.u.uIsik.value.set(1.0, 0.5, 0.18).multiplyScalar(0.35 * gaz); yuvarlan.u.uIsikKonum.value.set(0, ar.grup.position.y - 1, 0);
  }
  if (kivilcim.mesh.visible) {
    const sk = id === 'saturn' ? 1 : 0.55;
    kivilcim.u.uZaman.value = ta; kivilcim.u.uKaynak.value.set(0, ar.grup.position.y - TABAN_Y[id] + 0.6, 0); kivilcim.u.uYaricap.value = 6 * sk; kivilcim.u.uHiz.value = 24 * Math.sqrt(sk);
    kivilcim.u.uParlak.value = gaz * (1 - Math.min(1, Math.max(0, ta - 5) / 4));
  }
  if (ates) {
    const sk = id === 'saturn' ? 1 : 0.55;
    alev.u.uZaman.value = ta; alev.u.uKaynak.value.set(0, -1.2, 0); alev.u.uYuk.value = 0.25; alev.u.uYayilma.value = 11 * sk; alev.u.uBoy1.value = 7 * sk; alev.u.uBoy0.value = 2.2 * sk;
    alev.u.uOpak.value = 0.7 * (1 - Math.min(1, Math.max(0, ta - 6) / 6)); alev.u.uGunes.value.copy(GUNES);
    alev.u.uIsik.value.set(0.45, 0.17, 0.04).multiplyScalar(gaz); alev.u.uAtes.value = gaz * (1 - Math.min(1, Math.max(0, ta - 4) / 6)); alev.u.uIsikKonum.value.set(0, ar.grup.position.y - 1, 0);
  }
  if (yan) {
    const yuk = id === 'saturn' ? 8 : 5;
    duman.u.uZaman.value = g - t0; duman.u.uKaynak.value.set(0, -yuk + 2, 0); duman.u.uIsik.value.set(1.0, 0.55, 0.22).multiplyScalar(0.55 * gaz); duman.u.uIsikKonum.value.set(0, ar.grup.position.y - 6, 0);
    sutun.u.uZaman.value = g - 0.5; sutun.u.uKaynak.value.set(0, 1, 0); sutun.u.uIsik.value.copy(duman.u.uIsik.value); sutun.u.uIsikKonum.value.copy(duman.u.uIsikKonum.value);
    duman.u.uKanal.value = id === 'soyuz' ? 2 : 1; duman.u.uKanalAci.value = Math.PI / 2;   // Soyuz kanalı +Z yönünde açılır
    const sk = id === 'saturn' ? 1 : id === 'falcon' ? 0.55 : 0.6; duman.mesh.scale.setScalar(1); duman.u.uYayilma.value = 46 * sk; duman.u.uBoy1.value = 46 * sk; sutun.u.uBoy1.value = 30 * sk;
  }
  /* kamera */
  if (c.odak === 'inis') odak.set(0, d.inisH, 0);
  else if (c.odak === 's2') ar.parcalar.s2.getWorldPosition(odak);   // ayrılan 2. kademeyi izle (kaporta çekimi)
  else odak.copy(ar.grup.position);
  if (!durum.serbest) {
    /* 'yer' çekimi: kamera yerde sabit (k mutlak), bakış aracı izler */
    S.kamera.position.set(...lerp3(c.k0, c.k1, C.u)); if (c.odak !== 'yer') S.kamera.position.add(odak);
    S.kontrol.target.set(...lerp3(c.h0, c.h1, C.u)).add(odak);
  } else { const fark = odak.clone().sub(durum.sonOdak); S.kamera.position.add(fark); S.kontrol.target.add(fark); }
  if (!durum.serbest) objektif(c.fov ?? 30, c.kay ?? 0);   // serbest kamerada objektif donar: sürükleme başlarken kadraj sıçramaz
  /* alev ışığı: tabla üstünde 0,5 m, kameraya doğru kaydırılmış; alttan vurur, kanat ve kaportaları patlatmayacak güçte (ACES altında) */
  if (c.ortam === 'rampa') { const dx = S.kamera.position.x - odak.x, dz = S.kamera.position.z - odak.z, L = Math.hypot(dx, dz) || 1, sk = id === 'saturn' ? 9 : 4.5;
    cukurIsik.position.set(odak.x + dx / L * sk, ar.grup.position.y - TABAN_Y[id] + 0.5, odak.z + dz / L * sk); }
  /* yakın çekim LOD */
  const yakin = !durum.serbest && !!c.ayrinti;
  const sec = yakin ? AYRINTI[id].map(e => { e.motor.getWorldPosition(_wp); return [e, _wp.distanceToSquared(S.kamera.position)]; }).sort((x, y) => x[1] - y[1]).slice(0, YAKIN_ADET[id]).map(x => x[0]) : [];
  for (const k in AYRINTI) for (const e of AYRINTI[k]) { const ac = sec.includes(e); if (ac) ayrintiKur(e); e.a?.goster(ac); }
  for (const e of sec) e.a.ayarla(gaz, Math.max(0, g - t0));
  durum.sonOdak.copy(odak); durum.sonCekim = C.i;
  S.golgeKutusu([odak.x, odak.y + (c.ortam === 'rampa' ? ar.boy * 0.5 : c.h1[1]), odak.z], c.ortam === 'rampa' ? Math.max(ar.boy * 0.8, 64) : 50);   // alçak güneşin uzun gölgeleri zeminde görünsün
  /* başlık, olay, saat */
  const so = sonOlay(id, g);
  baslikYaz(`${saatYazi(g)} · ${c.ad}`, PANEL[id].ad, so ? so.ad : 'Geri sayım');
  zamanO.textContent = saatYazi(g);
  for (const li of $('p-olaylar').children) li.setAttribute('aria-current', so && li.dataset.olay === so.id ? 'step' : 'false');
  etiketCiz(C.i === 0 && !durum.serbest);
}
function kesitKare() {
  const k = durum.kesitArac, g = A[k]._kesit; if (!g) return;
  objektif(30, 0);
  isikAyarla('kesit');
  const u = durum.a / SEKANS.kesit.sure, n = g.userData.kademeSayisi;
  for (const s of g.userData.sivilar) { const sev = yakitSeviyesi(u, s.sira, n); const y0 = s.P[0][0], y1 = s.P[s.P.length - 1][0]; s.s.seviye(y0 + (y1 - y0) * (0.03 + 0.92 * sev)); }
  const tc = performance.now() / 1000; if (!O.DISA && !O.azHareket) for (const s of g.userData.sivilar) s.s.calkala(tc + s.P[0][0], durum.oynuyor ? 0.035 : 0.018);
  /* ayrılma anı: alt kademe kesiti yalnız kademe değişiminde aşağı düşüp söner (öncesinde kademeler bitişik) */
  for (const a of g.userData.ayrilan ?? []) {
    const b = (a.sira + 1) / n, x = Math.max(0, (u - b + 0.004) / 0.05);
    for (const o of a.parcalar) { o.userData.y0 ??= o.position.y; o.position.y = o.userData.y0 - a.mesafe * x * x; o.visible = x < 1; }
  }
  const sira = Math.min(n - 1, Math.floor(u * n)), kad = { saturn: ['S-IC', 'S-II', 'S-IVB'], falcon: ['1. kademe', '2. kademe'], soyuz: ['iticiler + çekirdek', '3. kademe'] }[k];
  baslikYaz(`KESİT · ${VERI[k].ad}`, durum.kesitAcik ? 'Tanklar ve yakıt' : 'Dış görünüş', u <= 0.001 ? 'Tanklar dolu: kalkış öncesi' : u >= 0.999 ? 'Bütün kademeler yandı' : `${kad[sira]} yanıyor · yakıt %${Math.round(yakitSeviyesi(u, sira, n) * 100)}`);
  zamanO.textContent = `${Math.round(u * 100)}%`;
  etiketCiz(true);
}
/* lejant: eğri renkleri ↔ araç adı; seçili araç koyu, ötekiler soluk (sağ üst köşe: başlık bloğundan uzak) */
let LEJ = null;
function lejantYaz() {
  if (!LEJ) { LEJ = document.createElement('ul'); LEJ.className = 'ry-lejant'; LEJ.setAttribute('aria-label', 'Eğri renkleri'); kap.append(LEJ);
    LEJ.innerHTML = ['saturn', 'falcon', 'soyuz'].map(k => `<li data-k="${k}"><i style="background:${YOR_RENK[k]}"></i>${{ saturn: 'Saturn V', falcon: 'Falcon 9', soyuz: 'Soyuz' }[k]}</li>`).join('') + '<li data-k="d"><i class="ry-kesik"></i>Falcon 1. kademe dönüşü</li><li data-k="t"><i class="ry-bant"></i>Bantlar: 60 s arayla</li>'; }
  LEJ.hidden = durum.bolum !== 'yorunge';
  for (const li of LEJ.children) li.style.opacity = li.dataset.k === 't' || li.dataset.k === durum.yorArac || (li.dataset.k === 'd' && durum.yorArac === 'falcon') ? 1 : 0.4;
}
function yorungeKare() {
  const Y = yorAl(), T = Math.min(T_MAX, durum.a / SEKANS.yorunge.sure * T_MAX);
  objektif(30, 0.1); isikAyarla('ucus');
  Y.ayarla(T, durum.yorArac); GRAF_.guncelle(T, durum.yorArac); lejantYaz();
  if (!durum.serbest) {
    const u = durum.a / SEKANS.yorunge.sure, az = -0.5 + 0.55 * u, el = 0.16;
    const D = 5300, cx = 1350, cy = 430;
    S.kamera.position.set(cx + D * Math.sin(az) * Math.cos(el), cy + D * Math.sin(el), D * Math.cos(az) * Math.cos(el)); S.kontrol.target.set(cx, cy, 0);
  }
  const o = Y.Y[durum.yorArac].ornekler, ob = o[o.length - 1];
  baslikYaz(`YÖRÜNGE · T+ ${ondalik(T, 0)} s`, `${ARAC_YOR[durum.yorArac].ad}`, `irtifa ×${KK} abartılı çizilir · menzil ve hız gerçek ölçekte`);
  zamanO.textContent = `T+ ${ondalik(T, 0)} s`;
  etiketCiz(true);
}
const _yp = new THREE.Vector3();
function yakalamaKare() {
  const Yk = yakAl(), a = Math.min(YAKALAMA_SURE, durum.a), d = yakalamaDurum(a);
  isikAyarla('rampa'); S.scene.environmentIntensity = 1.0; yer.position.y = -0.02;   // paslanmaz çelik yansıma için ortam haritası daha güçlü
  Yk.kule.ayarla(d);
  Yk.sh.grup.position.set(d.x, d.y, d.z); Yk.sh.grup.rotation.set(d.egimZ, 0, d.egimX); Yk.sh.ayarla(d);
  const gaz = d.gaz, y13 = d.gaz13 > 0.01, yan = gaz > 0.01;
  Yk.alevG.visible = yan; if (yan) { const pa = disBasinc(d.y); Yk.p13.guncelle(pa, a, y13 ? d.gaz13 : 0); Yk.p3.guncelle(pa, a, y13 ? 0 : d.gaz3); }
  /* buhar ve su: OLM çevresinde */
  const buhVar = d.su > 0.02 || a > 4 && a < 22;
  duman.mesh.visible = buhVar; sutun.mesh.visible = false; buhar.mesh.visible = false;
  if (buhVar) { duman.u.uZaman.value = a; duman.u.uKaynak.value.set(0, 1, 0); duman.u.uIsik.value.set(1.0, 0.55, 0.22).multiplyScalar(0.3 * gaz); duman.u.uIsikKonum.value.set(0, 4, 0); duman.u.uGunes.value.copy(GUNES); duman.u.uKanal.value = 0; duman.u.uYayilma.value = 30; duman.u.uBoy1.value = 28; duman.u.uOpak.value = 0.5 * Math.max(d.su, 0.35); }
  cukurIsik.intensity = 0;
  /* çapalar */
  const cp = Yk.cap, ko = new THREE.Vector3();
  cp.kule.position.set(KULE.x.v, KULE.boy.v, 0); cp.kol.position.set(-12, d.tasiyiciY, KULE.kolZ.v); cp.olm.position.set(6, KULE.olmY.v - 1, 8); cp.qd.position.set(-7.0, KULE.olmY.v + 4.25, -1.1);   // BQD birimi OLM tablasında (r ≈ 7 m, −x’ten 9°): lider koruyucu başlığın tepesine değer
  cp.sh.position.set(d.x, d.y + SH.boy.v * 0.7, d.z); cp.kanat.position.set(d.x + 4.2, d.y + SH.kanatY.v, d.z + 4.2); cp.motor.position.set(d.x, d.y + 1, d.z);
  /* kamera: çekim listesi */
  const L = YAKALAMA_CEKIM; let i = 0; while (i + 1 < L.length && a >= L[i + 1].a) i++;
  const c = L[i], u = Math.min(1, (a - c.a) / ((i + 1 < L.length ? L[i + 1].a : YAKALAMA_SURE) - c.a));
  if (!durum.serbest) objektif(c.fov, c.kay);
  const mrk = _yp.set(d.x, d.y + SH.boy.v * 0.5, d.z);
  if (!durum.serbest) {
    S.kamera.position.set(...lerp3(c.k0, c.k1, u)); const h = lerp3(c.h0, c.h1, u); S.kontrol.target.set(h[0], h[1], h[2]); if (c.izle) S.kontrol.target.add(mrk);
  } else { const f = mrk.clone().sub(durum.sonOdak); S.kamera.position.add(f); S.kontrol.target.add(f); }
  durum.sonOdak.copy(mrk);
  /* güçlendirici OLM'ye oturduktan sonra (a ≥ 19 s) motorlar kapalı ve tablanın içinde: "33 Raptor" kutusu sütunun dibine sıkışıp OLM halkasını ve BQD başlığını örtüyordu */
  etiketGoster = c.etiket ?? (a >= 19 ? ['y-kule', 'y-kol', 'y-olm', 'y-qd', 'y-sh', 'y-kanat'] : null);
  Yk.rk.ayarla(d, S.kamera);   // 33 Raptor: kameraya göre ayrıntı / basit seçimi, iç 13 motorun gimbali
  S.golgeKutusu([-5, 70, 0], 110);
  baslikYaz(`T+ ${ondalik(a, 1)} s · ${c.ad}`, PANEL.yakalama.ad, a < 9.0 ? 'Son yanma ve kolların kapanışı' : a < 14 ? 'Pimler raya oturdu: motorlar kapalı' : a < 19 ? 'Kollar güçlendiriciyi OLM’ye indiriyor' : a < 21 ? 'Kelepçeler kapanıyor' : 'Hızlı ayrılma bağlanıyor');
  zamanO.textContent = `${ondalik(a, 1)} s`;
  etiketCiz(!durum.serbest);
}
function olcekKare() {
  const u = durum.a / SEKANS.olcek.sure;
  objektif(30, 0);
  if (!durum.serbest) {
    const s = u * u * (3 - 2 * u);
    if (durum.a <= 0) { S.kamera.position.set(...OLCEK_KAMERA.konum); S.kontrol.target.set(...OLCEK_KAMERA.hedef); }
    else { S.kamera.position.set(...lerp3([-8, 1.6, 26], [96, 106, 150], s)); S.kontrol.target.set(...lerp3([-14, 1.2, 9], [24, 76, 0], s)); }
  }
  baslikYaz('ÖLÇEK · aynı zemin, aynı ölçek', 'Üç araç yan yana', u > 0 ? `Kamera yükseliyor · ${ondalik(Math.max(1.6, 1.6 + 103.4 * u * u * (3 - 2 * u)), 0)} m` : `Saturn V ${f2(SATURN.toplamBoy.v)} m · Falcon 9 70 m · Soyuz ${f1(46.3)} m`);
  zamanO.textContent = `${ondalik(durum.a, 1)} s`;
  etiketCiz(true);
}

bolumAc(['saturn', 'falcon', 'soyuz', 'kesit', 'olcek', 'yorunge', 'yakalama'].includes(O.sahne) ? O.sahne : 'saturn');
const D = dongu(S, O, (t, dt) => {
  const id = durum.bolum, sure = SEKANS[id].sure;
  if (!O.DISA && durum.oynuyor && !O.azHareket) {
    durum.a += dt * durum.hiz;
    if (durum.a > sure) { if (ARACLAR.includes(id)) durum.a = 0; else { durum.a = sure; durum.oynuyor = false; dugmeYaz(); } }
  }
  if (document.activeElement !== zaman) zaman.value = String(durum.a);
  YON.adim(dt);
  if (ARACLAR.includes(id)) aracKare(id, dt);
  else if (id === 'kesit') kesitKare();
  else if (id === 'yorunge') yorungeKare();
  else if (id === 'yakalama') yakalamaKare();
  else olcekKare();
});
/* gölgelendiricileri önden derle: yakın çekim parçaları, kıvılcım ve buhar ilk göründükleri karede donma yapmasın */
for (const b of [yuvarlan, kivilcim, alev]) b.mesh.visible = true;
derleEszamansiz(S);   // gizli efektler (yuvarlanan buhar, kıvılcım, alev) görünürken, HDR hedefiyle
/* ayrıntılı parçaları boşta kur ve gölgelendiricilerini derle (her adımda bir motor) */
{ const kuyruk = Object.values(AYRINTI).flat();
  const adim = () => { const e = kuyruk.shift(); if (!e) return; if (!e.a) { ayrintiKur(e); e.a.grup.visible = true; derleEszamansiz(S, e.a.grup, S.scene); e.a.grup.visible = false; } setTimeout(adim, 30); };
  if (!O.DISA) setTimeout(adim, 1500); }
for (const b of [yuvarlan, kivilcim, alev]) b.mesh.visible = false;
/* dron gemisi: Falcon bölümündeyken boşta kur ve derle (iniş çekimine gelince donma olmasın) */
if (!O.DISA && durum.bolum === 'falcon') setTimeout(() => { const d = denizAl(); d.grup.visible = true; derleEszamansiz(S, d.grup, S.scene); d.grup.visible = false; }, 5000);
/* dışa aktarım ve azaltılmış hareket: dongu yalnız ilk iki kareyi çizer; yeni derlenen gölgelendiriciler o karelerde hazır olmayabiliyor
   (kare kara çıkıyordu). Aynı t ile birkaç kare daha çiz: görüntü yine t'nin saf fonksiyonu, zaman akmaz. */
if (O.DISA || O.azHareket) { let n = 0; const tekrar = () => { D.ciz(); if (++n < 4) setTimeout(tekrar, 300); };   // derleme bitmeden çizmek eşzamanlı beklemeye düşer: hazır işaretinden sonra başla
  const bas = () => (document.documentElement.dataset.r3Hazir ? setTimeout(tekrar, 300) : setTimeout(bas, 100)); bas(); }
