/* bolum-turbopompa.mjs — 5. bölüm: kesitli turbopompa (indüktör, örtülü çark, difüzör, volüt, rulman, labirent / IPS, darbe türbini).
 * Eski roket_motor_turbopompa sayfasının beş odağı bölüm içi seçimdir: butun · induktor (indüktör ve kavitasyon) · cark (çark ve hız üçgeni)
 * · turbin · denge (eksenel denge ve yataklar). URL: ?odak=<anahtar> (eski anahtarlar), &itki=LH2|LOX|LCH4|RP-1 (TASARIM tablosu; 3B oranlar
 * seçilen noktanın boyutlandir() çıktısından). Canlı sayılar tp-model.mjs hesapla'dan: NPSH / kavitasyon payı, özgül hız Ns, pompa
 * yüksekliği H, türbin gücü = pompa gücü. */
import { kurTurbopompa } from '../roket_3b_ortak/parca/turbopompa.mjs';
import * as TP from '../roket_motor_turbopompa/tp-model.mjs';
import { turbopompaAcisi, kavitasyonOrani } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, mpa, kgs, zemineOtur } from './ortak.mjs';
/* kaynak metnindeki ${…} değerleri kendi <span>ına girer: metin düğümleri ceviri-cikar parçalarıyla örtüşür (core/dil.js) */
const ayri = (parca, ...deger) => parca.reduce((a, p, i) => a + p + (i < deger.length ? `<span>${deger[i]}</span>` : ''), '');

const ANAHTAR = ['butun', 'induktor', 'cark', 'turbin', 'denge'];
const GORUNUM = ['Bütün', 'İndüktör ve kavitasyon', 'Çark ve hız üçgeni', 'Türbin', 'Eksenel denge ve yataklar'];
const OZET = {
  butun: 'Türbin, sıcak gazı lüle halkasında hızlandırır; jetler disk kenarındaki kanatlara çarpar ve mili döndürür. Mil, diğer uçtaki pompayı sürer: indüktör sıvıyı düşük giriş basıncında kaynatmadan çarka besler, örtülü çark merkezkaç etkisiyle basıncı yükseltir, kanatlı difüzör ve volüt (artan kesitli salyangoz) hızı basınca çevirip çıkışa toplar. İki uç arasında rulmanlar ve itici-arası conta (IPS) durur; conta, sıcak gazla yakıtın buluşmasını helyum arındırmasıyla engeller.',
  induktor: 'İndüktör (üç helisel kanat) çarkın önünde, düşük hücum açılı ve ince kanatlarla basıncı bir miktar yükseltir; böylece çarkın girişi buhar basıncının üstünde kalır. Pay (NPSH mevcut / gerekli) 1 civarına inince kanat emme yüzünde levha kavitasyonu başlar, ucunda girdap kabarcıkları oluşur; kabarcıklar yüksek basınç bölgesinde çöker. Bu sayfada pay düşünce kabarcık miktarı artar.',
  cark: 'Çark çıkışında hız üçgeni: çevre hızı u₂, kanat boyunca bağıl hız w₂ ve mutlak hızın dönme bileşeni cu₂ (Euler işi u₂·cu₂). Örtülü çarkın arkasındaki kanatçıklar arka boşlukta basıncı dengeler. Çıkıştaki kinetik enerjiyi kanatlı difüzör (kanat sayısı çarkınkine asal) ve artan kesitli volüt basınca çevirir.',
  turbin: 'Darbe (impulse) türbini: lüle halkası gazı kanat sırasına yönelten sabit kanatlardan geçirir, jet disk kenarındaki hilal kesitli kanatlara çarpar, kanat gücü mile aktarır. Etkin hız oranı u/c₁ ≈ cos α₁ / 2 civarında en iyidir. Egzoz toplayıcı gazı eksenel olarak dışarı atar.',
  denge: 'Çarkın iki yüzündeki basınç farkı ve giriş momentumu mili eksenel itkiyle zorlar; arka kanatçıklar, labirent conta ve denge pistonu bu yükü rulmana (DN sınırı) aktarmadan azaltır. Pompa ile türbin arasında itici-arası conta (IPS) sıvı ile gazı helyum arındırmasıyla ayırır.',
};
const BASLIK = { butun: 'Turbopompa: türbin gücü milden pompaya', induktor: 'İndüktör ve kavitasyon', cark: 'Çark, difüzör ve volüt', turbin: 'Darbe türbini', denge: 'Eksenel denge ve yataklar' };

/** Odak noktaları P'yi (dünya) serbest dikdörtgene sığdıran kamera; kenar örnekleri başlık bloğuna girmesin. Piksel uzayında yineleme. */
function sigdirSerbest(THREE, { P, kenar, yon, merkez, fov = 32 }) {
  const kap = document.getElementById('r3-sahne'), blok = kap?.querySelector('.r3-baslik-blok');
  const W = kap?.clientWidth || 1200, H = kap?.clientHeight || 700, kr = kap?.getBoundingClientRect(), br = blok?.getBoundingClientRect();
  const bas = br && kr ? { sag: br.right - kr.left + 10, alt: br.bottom - kr.top + 10 } : { sag: 0, alt: 0 };
  const F = { x0: 12, x1: W - 12, y0: bas.alt + 6, y1: H - 14 };
  const cam = new THREE.PerspectiveCamera(fov, W / H, 0.01, 100), v = new THREE.Vector3(...yon).normalize();
  const hedef = merkez.clone(); let d = 1;
  { const k = new THREE.Box3().setFromPoints(P); d = k.getSize(new THREE.Vector3()).length() / 2 / Math.sin(fov / 2 * Math.PI / 180) * 1.1; }
  const koy = () => { cam.position.copy(hedef).addScaledVector(v, d); cam.up.set(0, 1, 0); cam.lookAt(hedef); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); };
  const px = (p) => { const q = p.clone().project(cam); return { x: (q.x + 1) / 2 * W, y: (1 - q.y) / 2 * H }; };
  const kutu = (N) => { let a = 1e9, b = -1e9, c2 = 1e9, e = -1e9; for (const p of N) { const q = px(p); a = Math.min(a, q.x); b = Math.max(b, q.x); c2 = Math.min(c2, q.y); e = Math.max(e, q.y); } return { x0: a, x1: b, y0: c2, y1: e }; };
  const kaydir = (dx, dy) => { koy(); const r = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0), u = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1), k = 2 * d * Math.tan(fov / 2 * Math.PI / 180) / H; hedef.addScaledVector(r, -dx * k).addScaledVector(u, dy * k); };
  for (let it = 0; it < 14; it++) {
    koy(); const b = kutu(P), s = Math.min((F.x1 - F.x0) / (b.x1 - b.x0), (F.y1 - F.y0) / (b.y1 - b.y0)) * 0.95;
    d /= s; koy(); const b2 = kutu(P);
    kaydir((F.x0 + F.x1) / 2 - (b2.x0 + b2.x1) / 2, (F.y0 + F.y1) / 2 - (b2.y0 + b2.y1) / 2);
  }
  const carpar = () => kenar.some(p => { const q = px(p); return q.x < bas.sag && q.y < bas.alt; });
  for (let n = 0; n < 80 && (koy(), carpar()); n++) {
    const b = kutu(P);
    if (b.x1 + 14 < F.x1 && b.y1 + 8 < F.y1) kaydir(14, 8); else { d *= 1.03; }
  }
  koy();
  return { hedef: hedef.clone(), konum: cam.position.clone() };
}

export default {
  id: 'turbopompa', ad: 'Turbopompa',
  ustYazi: 'Bölüm 5 · Pompalı besleme',
  baslik: 'Turbopompa: türbin gücü milden pompaya',
  altBaslik: 'Pompa gücü = türbin gücü. Giriş basıncı düşerse indüktör ucunda kabarcık oluşur.',
  kur({ THREE, M, O }) {
    const q = O?.q ?? new URLSearchParams(typeof location !== 'undefined' ? location.search : '');
    const odak0 = Math.max(0, ANAHTAR.indexOf(q.get('odak') ?? 'butun')), itki = TP.TASARIM[q.get('itki')] ? q.get('itki') : 'RP-1';
    const geo = TP.boyutlandir(itki), T = geo.T, A = geo.A, R = geo.r2, kel = (x, a, b) => Math.min(b, Math.max(a, x));
    const grup = new THREE.Group();
    const oran = { rUc: geo.rUc / R, rGobek: geo.rGobek / R, b2: geo.b2 / R, Z: geo.V.Z, dMil: geo.dMil / R, rT: kel(geo.rT / R, 1.9, 3.4) };
    const tp = kurTurbopompa(THREE, M, { cap: 2 * R, oran }); grup.add(tp);
    tp.position.y = 0; zemineOtur(THREE, tp, 0.03 * R / 0.064);
    isiklar(THREE, grup, { merkez: [0, 3.9 * R, 0], r: 7 * R });
    /* türbin diski kenar ışığı: kesit çeyreğinin önünde, disk kenarına yandan vurur (kanat sırtları ve disk yüzü okunsun) */
    for (const [x, y, z, g] of [[-2.6, 3.4, 2.4, 0.025], [-4.4, 2.6, 1.6, 0.02]]) {
      const kenar = new THREE.PointLight(0xfff1e2, g * (R / 0.064) ** 2, 18.75 * R, 2); kenar.position.set(x * R, y * R, z * R); tp.localToWorld(kenar.position); grup.worldToLocal(kenar.position);
      kenar.userData.source = 'türbin kenar ışığı (stüdyo dolgu, gösterim)'; grup.add(kenar);
    }
    const giris = (d, pg) => ({ N: T.N * d, mdot: T.mdot * d, pGir: pg, Tgir: A.T0 });
    let son = TP.hesapla(geo, giris(1, T.pGir)), kavN = NaN;
    const B = {
      grup, secenekler: GORUNUM, secimAdi: 'Odak', get varsayilan() { return odak0; }, kesitVar: true, patlatVar: false, sure: 0, donukT: 1.7,
      k1: { ad: 'Devir', min: 0.4, max: 1.1, adim: 0.01, deger: 1, bicim: v => `${ondalik(T.N * v / 1000, 1)} bin dev/dk`, duraklatir: false },
      k2: { ad: 'Giriş basıncı', min: 0.4 * T.pGir, max: 1.67 * T.pGir, adim: T.pGir * 0.0167, deger: T.pGir, bicim: v => mpa(v, 2), duraklatir: false },
      isik: { merkez: [0, 3.9 * R, 0], r: 7.8 * R },
      kaynak: ayri`Bağıntılar ve tasarım noktası roket_motor_turbopompa/tp-model.mjs: Euler denklemi, Wiesner kayma katsayısı (varsayım etiketli), NASA SP-8109 özgül hız ve emme özgül hızı tanımları, NPSH<sub>gerekli</sub> = (N√Q / Nss)<sup>4/3</sup>, pompa gücü P = ṁΔp/(ρη) (fizik.mjs pompaIsi), darbe türbini özgül işi (fizik.mjs turbinIsi). Seçili tasarım noktası: ${T.ad} (${T.etiket === 'kaynak' ? 'devir, güç ve basınçlar kaynaklı, debi tahmin' : 'bütün nokta VARSAYIM'}); ${T.not} Geometri oranları boyutlandir('${itki}') çıktısından (r<sub>2</sub> = ${ondalik(R * 1000, 0)} mm). Benzerlik: Q ∝ N, H ∝ N², P ∝ N³. Kabarcık miktarı NPSH payının görsel eşlemesidir (pay ≥ 1,10 → yok, ≤ 0,85 → tam; gösterim); NPSH<sub>gerekli</sub> genellikle %3 basma yüksekliği düşüşüyle tanımlandığından pay 1’in biraz üstünde de indüktör ucunda başlangıç kabarcığı bulunur (genel tanım; birincil kaynaktan okunmadı). Mil dönüşü görsel olarak yavaşlatıldı. Yapı: Merlin 1D tek milli, çift çarklı turbopompa (Wikipedia "SpaceX Merlin": "single-shaft, dual-impeller", erişim 2026-12-05); RS-25 HPFTP üç kademeli santrifüj pompa, iki kademeli türbin, ≈ 35 360 dev/dk (Wikipedia "RS-25", erişim 2026-12-05). Üç boyutlu model tek çarklı, tek kademeli GÖSTERİMDİR (difüzör kanat sayısı 11, çark 12, indüktör 3: gösterim varsayımı); gerçek bir motorun parçası değildir.`,
      secimDegisti() {},
      kesitAyarla(b) { tp.userData.kesit(b); },
      cekim(i) {
        /* Serbest dikdörtgene sığdırma (astronaut_blocks panoSigdir deseni): serbest bölge = tuval, başlık bloğunun altı (üst), sağ panel
         * ve alt çubuk zaten ızgara dışında. Odak kutusu (yerel R biriminde) bu dikdörtgene sığar; türbin diski kenar örnekleri başlık
         * bloğuna girerse model sağa/aşağı kayar ya da uzaklaşır. Odağın dışında kalan parça tuval kenarında kırpılabilir (yakın plan). */
        const c = cerceve(THREE, tp, { yon: [0.25, 0.55, 1], pay: 0.78, sagPay: 0.26, kaydir: [0, 0.2, 0] });
        const yer = (x, y, z) => tp.localToWorld(new THREE.Vector3(x * R, y * R, z * R));
        const kutuNok = (x0, x1, y0, y1, z0, z1) => { const n = []; for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) n.push(yer(x, y, z)); return n; };
        const rT = oran.rT, odakKutu = [
          null,
          kutuNok(0.3, 2.4, 0, 1.6, -1.2, 0.1),
          kutuNok(-0.7, 1.0, 0, 1.9, -1.4, 0.1),
          kutuNok(-4.6, -2.2, -rT * 1.02, rT * 1.02, -rT * 1.02, rT * 1.02),
          kutuNok(-2.8, 2.4, 0, 1.7, -1.2, 0.1),
        ][i] ?? null;
        const diskKenar = []; for (const rr of [0.2, 0.45, 0.7, 0.95, 1.15, 1.3]) for (let k = 0; k < 40; k++) { const a = k / 40 * 2 * Math.PI; for (const xx of [-3.0, -3.6]) diskKenar.push(yer(xx, Math.sin(a) * rT * rr, Math.cos(a) * rT * rr)); }   // türbin diski ve manifoldu: yüzey örnekleri (yalnız kenar değil, iç de başlığı örtmesin)
        const yonlar = [[0.25, 0.55, 1], [0.6, 0.5, 1], [0.35, 0.5, 1], [-0.5, 0.5, 1], [0.45, 0.5, 1]];
        const P = odakKutu ?? c.kutu_nok ?? (() => { const k = c.kutu, n = []; for (const x of [k.min.x, k.max.x]) for (const y of [k.min.y, k.max.y]) for (const z of [k.min.z, k.max.z]) n.push(new THREE.Vector3(x, y, z)); return n; })();
        const g = sigdirSerbest(THREE, { P, kenar: diskKenar, yon: yonlar[i], merkez: new THREE.Vector3(...c.hedef) });
        return { hedef: g.hedef.toArray(), konum: g.konum.toArray(), kutu: c.kutu };
      },
      etiketler(i) {
        /* çapalar kök (parça) koordinatında: mil ekseni +X; kesit çeyreğinin dikey yüzü z = 0, y > 0. Her odakta ≤ 7 etiket. */
        const e = (ad, x, y, z, alt) => etiket(ad, tp, [x * R, y * R, (z ?? -0.05) * R], alt);
        const L = [
          [e('İndüktör', 1.15, 0.5, -0.05, () => `NPSH payı ${ondalik(son.pay, 2)}`), e('Örtülü çark', 0.3, 0.85, -0.05, () => `uç hızı ${ondalik(son.u2, 0)} m/s`), e('Kanatlı difüzör', 0.06, 1.22, -0.05), e('Volüt (salyangoz)', 0.06, 1.55, -0.25, () => `Δp ${mpa(son.dp, 1)}`),
            e('Rulmanlar', -0.62, 0.5, -0.02), e('IPS conta (He arındırma)', -1.65, 0.4, -0.02), e('Darbe türbini', -3.3, 2.45, -0.05, () => `${ondalik(son.turbin.P / 1e6, 2)} MW`)],
          [e('İndüktör kanatları', 1.15, 0.5, -0.05, () => `NPSH payı ${ondalik(son.pay, 2)}`), e('Levha kavitasyonu', 1.0, 0.82, -0.05, () => son.pay < 1.1 ? 'kabarcık' : 'yok'), e('Göz aşınma halkası', 0.7, 0.82, -0.05), e('Pompa giriş flanşı', 2.15, 1.2, -0.05), e('Çark örtüsü', 0.35, 0.98, -0.05), e('Çark göbeği', 0.1, 0.35, -0.05)],
          [e('Örtülü çark', 0.35, 0.85, -0.05, () => `u₂ ${ondalik(son.u2, 0)} m/s`), e('Çark arka kanatçıkları', -0.2, 0.7, -0.05), e('Kanatlı difüzör', 0.06, 1.22, -0.05), e('Volüt (salyangoz)', 0.06, 1.55, -0.25, () => `H ${ondalik(son.H, 0)} m`), e('Labirent conta', -0.35, 0.3, -0.02), e('Gövde ek yeri flanşı', -0.26, 1.44, -0.02)],
          [e('Türbin diski ve kanatları', -3.3, 2.45, -0.05, () => `${ondalik(son.turbin.P / 1e6, 2)} MW`), e('Lüle halkası', -3.0, 2.2, -0.05), e('Sıcak gaz manifoldu', -2.6, 2.6, -0.3), e('Egzoz toplayıcı', -4.4, 1.0, -0.05), e('Türbin rulmanı', -2.55, 0.5, -0.02), e('Mil somunu', -3.7, 0.2, -0.05)],
          [e('Pompa rulmanı', -0.62, 0.5, -0.02), e('Türbin rulmanı', -2.55, 0.5, -0.02), e('IPS conta (He arındırma)', -1.65, 0.4, -0.02), e('Labirent conta', -0.35, 0.3, -0.02), e('Çark arka kanatçıkları', -0.2, 0.7, -0.05), e('Mil', -1.2, 0.18, -0.02)],
        ];
        return L[i];
      },
      guncelle(t, ui) {
        const d = ui.k1 ?? 1, pg = ui.k2 ?? T.pGir, g = giris(d, pg);
        son = TP.hesapla(geo, g); const kav = kavitasyonOrani(son.pay);
        tp.userData.ayarla({ aci: turbopompaAcisi(t) * d, t, akis: d, sicak: d, kavitasyon: kav });
        const k = ANAHTAR[ui.secim ?? 0], Tb = son.turbin;
        const gen = [['Devir', `${ondalik(son.N ?? g.N, 0)} dev/dk`], ['Debi', kgs(g.mdot, 0)], ['Basınç artışı', mpa(son.dp, 1)], ['Pompa yüksekliği H', `${ondalik(son.H, 0)} m`], ['Pompa gücü', `${ondalik(son.P / 1e6, 2)} MW`], ['Türbin gücü', `${ondalik(Tb.P / 1e6, 2)} MW`]];
        let sayi;
        if (k === 'induktor') { kavN = TP.kavitasyonDevri(geo, giris(d, pg)); sayi = [['NPSH mevcut', `${ondalik(son.npshA, 1)} m`], ['NPSH gerekli', `${ondalik(son.npshR, 1)} m`], ['Kavitasyon payı', son.pay >= 1 ? `${ondalik(son.pay, 2)} (yeterli)` : `${ondalik(son.pay, 2)} (kabarcık)`], ['Thoma σ = NPSH/H', ondalik(son.thoma, 3)], ['Emme özgül hızı', ondalik(son.NssCalisma, 0)], ['İndüktör uç hızı', `${ondalik(son.uUc, 0)} m/s`], ['Giriş akış açısı β₁', `${ondalik(son.beta1, 1)}°`], ['Kabarcığın başladığı devir', Number.isFinite(kavN) ? `${ondalik(kavN, 0)} dev/dk` : 'bu basınçta yok']]; }
        else if (k === 'cark') sayi = [['Çevre hızı u₂', `${ondalik(son.u2, 0)} m/s`], ['Dönme bileşeni cu₂', `${ondalik(son.cu2, 0)} m/s`], ['Meridyen hızı cm₂', `${ondalik(son.cm2, 1)} m/s`], ['Bağıl hız w₂', `${ondalik(son.w2, 0)} m/s`], ['Basma yüksekliği H', `${ondalik(son.H, 0)} m`], ['Özgül hız Ns (ABD)', ondalik(son.Ns, 0)], ['Özgül hız ωs (SI)', ondalik(son.omS, 3)], ['Kayma katsayısı σ', `${ondalik(son.kaymaKat, 3)} (varsayım)`]];
        else if (k === 'turbin') sayi = [['Türbin gücü', `${ondalik(Tb.P / 1e6, 2)} MW`], ['Gaz debisi', kgs(Tb.mdot, 2)], ['Püskürtme hızı c₁', `${ondalik(Tb.c1, 0)} m/s`], ['Çevre hızı uT', `${ondalik(Tb.uT, 0)} m/s`], ['Hız oranı u/c₁', ondalik(Tb.nu, 3)], ['En iyi u/c₁ = cos α₁/2', ondalik(Tb.nuEniyi, 3)], ['Türbin verimi η', ondalik(Tb.eta, 3)], ['Pompa gücü', `${ondalik(son.P / 1e6, 2)} MW (denge)`]];
        else if (k === 'denge') sayi = [['Net eksenel itki', `${ondalik(son.eksen.F / 1e3, 1)} kN`], ['Denge pistonu Δp', mpa(son.eksen.dpPiston, 2)], ['Rulman DN', ondalik(son.DN, 0)], ['Mil çapı', `${ondalik(geo.dMil * 1000, 1)} mm`], ['Mil torku', `${ondalik(son.tork, 0)} N·m`], ['Pompa gücü', `${ondalik(son.P / 1e6, 2)} MW`], ['Türbin gücü', `${ondalik(Tb.P / 1e6, 2)} MW`]];
        else sayi = [...gen, ['Özgül hız Ns (ABD)', ondalik(son.Ns, 0)], ['NPSH mevcut / gerekli', `${ondalik(son.npshA, 1)} / ${ondalik(son.npshR, 1)} m`], ['Kavitasyon payı', son.pay >= 1 ? `${ondalik(son.pay, 2)} (yeterli)` : `${ondalik(son.pay, 2)} (kabarcık)`]];
        return { ad: `Turbopompa — ${T.ad}`, ozet: OZET[k], sayilar: sayi, faz: son.pay < 1 ? 'Kavitasyon: indüktör ucunda statik basınç buhar basıncının altına iniyor' : '' };
      },
    };
    return B;
  },
};
