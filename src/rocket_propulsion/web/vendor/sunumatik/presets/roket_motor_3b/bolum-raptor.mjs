/* bolum-raptor.mjs — 2. bölüm: Raptor 2 tam akışlı kademeli yanma (FFSC); seçimle Raptor 1 farkları (gösterim).
 * Montaj roket_3b_ortak/parca/raptor.mjs kurRaptor; türbin güçleri model.mjs raptorCevrim (cevrimCoz 'tam-akis', pc 30 MPa). */
import { kurRaptor } from '../roket_3b_ortak/parca/raptor.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { YAKIT_GAZ } from '../roket_3b_ortak/plum-fizik.mjs';
import { RAPTOR, raptorCevrim, tutarlilik, PA_DENIZ } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, REJIM, plumVekili } from './ortak.mjs';

const SURE = 10, D2R = Math.PI / 180;
/* Plüm: γ = LOX/CH₄ etkin denge γ'sı (YAKIT_GAZ, CEA tablosu). Motor zeminden 6,5 m yukarıda: tam itkide L1 ≈ 6,5 m olan ilk
 * şok hücresi zemine girmesin; çekim çıkışın 1,8 m altına dek uzar (%40 kısmada Mach yansıması ≈ 1,4 m). Kısma aralığı VARSAYIM. */
const G_METALOX = YAKIT_GAZ.metalox.gDenge, Y_TABAN = 6.5, PLUM_CEKIM = 1.8;
/* plüm zarfı (plum.mjs zarf kipi): dış zarf yarı açısı 5°, çekirdek soğuma ölçeği 30·re (kurumsuz metan: yavaş) GÖSTERİM / VARSAYIM */
const ZARF = { aci: 5, soguma: 30 };
/* kesitte gimbal salınımı kesit düzleminde (rotation.z): kesit düzlemi motor köküne bağlı; düzlem dışı salınım (rotation.x)
 * lüleyi düzlemin dışına iter, boğaz çevresi (yarıçapı ≈ 0,117 m) tümüyle kırpılır ve çan odadan kopuk görünürdü */

/** Raptor 2 plüm durumu (saf): pc = 30 MPa × başlatma rampası. */
export const raptorPlum = (mt, pc) => plumDurumu({ g: G_METALOX, eps: mt.eps, pc: Math.max(0.3e6, pc), pa: PA_DENIZ, re: mt.re });
/** kisma: 0,4..1 (VARSAYIM aralık; kaynakta yok) — ana oda pc ve debi onunla ölçeklenir. */
export function raptorDizi(t, gimbalDer = RAPTOR.gimbalDer.v, kisma = 1) {
  const r = (a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
  const kapat = 1 - r(9.0, 9.6), akis = r(0.5, 1.5) * kapat * (0.35 + 0.65 * kisma), yanma = r(1.0, 1.9) * kapat * kisma;
  const sal = r(2.4, 3.0) * (1 - r(8.4, 9.0)), w = 2 * Math.PI / 3;
  const yunus = gimbalDer * D2R * 0.8 * sal * Math.sin(w * (t - 2.4)), sapma = gimbalDer * D2R * 0.5 * sal * Math.sin(2 * w * (t - 2.4));
  const faz = t < 0.5 ? 'Hazır: soğutma (chill-down) tamam' : t < 1.0 ? 'Kıvılcımlı torçlar → <b>iki ön yakıcı</b> tutuşuyor' : t < 1.9 ? 'Ana oda: iki sıcak GAZ buluşuyor'
    : t < 9.0 ? `Kararlı yanma · <b>gimbal ±${gimbalDer}°</b>` : 'Kapatma';
  return { ates: t >= 0.5 ? t - 0.5 : -1, yanma, akis, yunus, sapma, faz };
}

const OZET = {
  0: 'Tam akışlı kademeli yanma: bütün oksijen oksijence zengin ön yakıcıdan, bütün metan yakıtça zengin ön yakıcıdan geçer. Her ön yakıcı kendi turbopompasının türbinini döndürür; türbin egzozları atılmaz, sıcak gaz manifoldlarıyla ana enjektöre girer ve odada gaz–gaz olarak yanar. Kesitte iki ön yakıcı, iki türbin ve merkezdeki (oksijence zengin) ile çevredeki (yakıtça zengin) gaz yolları görünür.',
  1: 'Raptor 1 → 2 farkları (Everyday Astronaut, 2022): flanşlı bağlantılar kaynağa çevrildi, ana odadaki torç ateşleyiciler kaldırıldı, vanalar ve algılayıcılar sadeleşti, oda basıncı 300 bara çıktı. Bu görünümde flanş çiftleri, ana oda torcu ve ek algılayıcılar gösterim olarak eklendi; ölçüler Raptor 2 ile aynı bırakıldı.',
};

export default {
  id: 'raptor', ad: 'Raptor 2',
  ustYazi: 'Bölüm 2 · Raptor 2',
  baslik: 'Raptor 2: iki ön yakıcı, iki sıcak gaz',
  altBaslik: 'Oksijen ve metanın hepsi önce ön yakıcılardan geçer; türbin egzozu atılmaz, ana odada yanar.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {};
    isiklar(THREE, grup, { merkez: [0, Y_TABAN + 1.1, 0], r: 1.6, guc: 0.6 });
    let secim = 0, kesit = true, son = raptorDizi(0), pl = null, pI = null;
    const cevrim = raptorCevrim(), tut = tutarlilik(), tF = cevrim.turbinler.find(x => /Yakıt/.test(x.ad)), tO = cevrim.turbinler.find(x => /Oksit/.test(x.ad));
    const al = (i) => {
      if (yap[i]) return yap[i];
      const m = kurRaptor(THREE, M, { detay: 'orta', surum: i === 1 ? 1 : 2, birlestir: true }), mt = m.userData.motor;
      m.position.y = Y_TABAN - mt.cikisY; grup.add(m); m.userData.kesit(kesit); m.userData.ayarla({ t: 0 }); m.visible = false;
      const p = plumKur(THREE, { re: mt.re, uzunluk: Y_TABAN, uzunlukMaks: 9, yakit: 'metalox', parlak: 0.16, adim: 56, zarf: ZARF }); p.mesh.userData.akis = true; m.getObjectByName('cikis').add(p.mesh);
      plumVekili(THREE, m.getObjectByName('cikis'), PLUM_CEKIM, mt.re);
      const li = new THREE.PointLight(0xc8c0ff, 0, 3.5, 2); li.position.y = 0.7; li.userData.source = 'lüle içi alev ışıması (gösterim): kesitte lüle iç yüzü okunsun'; m.getObjectByName('cikis').add(li);
      m.userData.plum = { p, li };
      return (yap[i] = m);
    };
    const B = {
      grup, secenekler: ['Raptor 2', 'Raptor 1 farkları'], secimAdi: 'Sürüm', varsayilan: 0, kesitVar: true, sure: SURE, donukT: 4.2,
      k1: { ad: 'Kısma (varsayım)', min: 0.4, max: 1, adim: 0.01, deger: 1, bicim: (v) => `${ondalik(v * 100, 0)}%` },
      isik: { merkez: [0, Y_TABAN + 0.6, 0], r: 4.6 },
      kaynak: 'Wikipedia "SpaceX Raptor" (https://en.wikipedia.org/wiki/SpaceX_Raptor, erişim 2026-12-05): Raptor 2 deniz seviyesi 230 tf (2 256 kN), vakum 258 tf, Isp 347 s (sürüm tablosu; sütun deniz / vakum belirtmiyor), 1 630 kg, T/W 141, çap 1,3 m, boy 3,1 m (aile), O/F 3,6, kıvılcımlı ateşleme, 2019 booster ε 34,34. Everyday Astronaut, "Raptor 1 vs Raptor 2" (14.07.2022): 300 bar; Isp 327 s (Wikipedia tablosuyla çelişir); R2\'de boğaz büyütüldü (ε düştü), flanşlar kaynağa çevrildi, vanalar plakalarda birleşti, ana odadaki torç ateşleyiciler kaldırıldı; gimbal ±15°. TechTimes (03.01.2022): Musk, 300 bar. <b>Varsayım:</b> çıkış çapı 1,26 m (1,3 m zarf). <b>Türetilmiş:</b> ε = 29,2 (30 MPa, 2 256 kN, ideal CF, γ 1,2), rt = re/√ε = 117 mm. Ön yakıcı ve turbopompa yerleşimi, ölçüleri, hat yolları GÖSTERİMDİR. Türbin güçleri roket_motor_ortak/cevrim.mjs tam akışlı çözüm (ön yakıcı sıcaklıkları ve verimler o dosyada varsayım etiketli).<br><b>Plüm</b> (roket_3b_ortak/plum.mjs, plum-fizik.mjs): γ = LOX/CH₄ kayan denge γ\'sı 1,127 (Rocket Propulsion Lab / CEA tablosu, pc 6,9 MPa); pe = pc·(p/p0)(Me) izantropik (türetilmiş); ilk şok hücresi L1 = 1,306·Dj·√(Mj² − 1) (Pack 1950), basınç alanı Pack Fourier–Bessel çözümü; Mach diski yalnız pe/pa > 2 iken (Ashkenas & Sherman 1966, Addy 1981); aşırı genleşmede Mach yansıması: konum dudak şokundan türetilmiş, yarıçap GÖSTERİM. Renk tabloları GÖSTERİM (fotoğraf gözlemi ve tayf bilgisi; ölçülmüş tayf değil). Yakın çekim zarfı (plum.mjs zarf kipi): dış zarf yarı açısı 5° VARSAYIM; yumuşak radyal profil, akış yönünde soğuma ve t ile akan türbülans dokusu GÖSTERİM. Tam itkide pe/pa ≈ 1,21 (az genleşmiş), L1 ≈ 6,5 m (re 0,63 m varsayımıyla). Metan kurumu az olduğu için elmaslar kurumla örtülmez; tam itkide pe/pa 1,21 (uyuma yakın) olduğundan zayıftır, kısıldıkça belirginleşir. Raptor kısma aralığı kaynakta yok (Wikipedia bilgi kutusunda alan boş): kaydırıcının %40–100 aralığı VARSAYIM. %70 kısmada pe/pa ≈ 0,85, %40 kısmada 0,48 (aşırı genleşmiş, Mach yansıması ≈ 1,4 m; L1 6,5 → 3,9 m).',
      secimDegisti(i) { secim = i; for (const [k, m] of Object.entries(yap)) m.visible = Number(k) === i; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const m of Object.values(yap)) m.userData.kesit(b); },
      cekim(i) { const m = al(i); m.userData.ayarla({ t: 0 }); return cerceve(THREE, m, { yon: [0.5, 0.2, 1], pay: 1.08, sagPay: 0.15, kaydir: [0, 0.02, 0] }); },
      etiketler(i) {
        const m = al(i), P = m.userData.parcalar, op = P.oda.userData.parcalar, d = op.disKontur[Math.round(op.disKontur.length * 0.7)];
        const L = [
          etiket('Oksijence zengin ön yakıcı', P.pbO, [0, -0.06, 0], () => `türbin ${ondalik(tO.P / 1e6, 0)} MW (model)`),
          etiket('Yakıtça zengin ön yakıcı', P.pbF, [0, -0.06, 0], () => `türbin ${ondalik(tF.P / 1e6, 0)} MW (model)`),
          etiket('LOX turbopompası', P.tpO, [0.05, 0, 0]),
          etiket('CH₄ turbopompası', P.tpF, [0.05, 0, 0]),
          etiket('Sıcak gaz → enjektör', P.sal, [0, P.yUst + 0.1, 0], () => 'merkez: O-zengin · halka: F-zengin'),
          etiket('Rejeneratif lüle', P.oda, [d[0] + 0.02, d[1], 0], () => `ε ${ondalik(RAPTOR.eps.v, 1)} (türetilmiş)`),
        ];
        if (i === 1) L.push(etiket('R1: flanşlı bağlantılar', P.sal, [-0.3, P.yUst + 0.2, -0.02], () => 'R2\'de kaynak'));
        else L.push(etiket('Ana yanma odası', P.oda, [op.rC + 0.03, -0.05, 0], () => '300 bar'));
        return L;
      },
      guncelle(t, ui) {
        const k = ui?.k1 ?? 1, d = raptorDizi(t, RAPTOR.gimbalDer.v, k), m = al(secim); son = d;
        const g = kesit ? { yunus: 0, sapma: d.yunus } : { yunus: d.yunus, sapma: d.sapma };
        m.userData.ayarla({ t, yanma: d.yanma, akis: d.akis, yunus: g.yunus, sapma: g.sapma, ates: d.ates });
        const { p, li } = m.userData.plum;
        let pd = null;
        if (d.yanma > 0.02) { pd = raptorPlum(m.userData.motor, RAPTOR.pc.v * d.yanma); p.guncelle(pd, { zaman: t, gaz: Math.min(1, d.yanma / k) }); p.uniforms.uParlak.value *= 0.55 + 0.45 * k; p.mesh.visible = true; }
        else p.mesh.visible = false;
        const L1 = pd?.fizik?.hucre?.L1 ?? pd?.Ls;
        li.intensity = (kesit ? 16 : 6) * d.yanma;
        return {
          ad: secim === 1 ? 'Raptor 1 → Raptor 2' : RAPTOR.ad, ozet: OZET[secim],
          sayilar: [
            ['Deniz seviyesi itkisi', '2 256 kN (kaynaklı)'],
            ['Oda basıncı (şu an)', `${ondalik(RAPTOR.pc.v * d.yanma / 1e6, 1)} / 30 MPa`],
            ['Alan oranı ε · boğaz', `${ondalik(RAPTOR.eps.v, 1)} · ${ondalik(2 * RAPTOR.rt.v * 1e3, 0)} mm (türetilmiş; 2019 ε 34,3)`],
            ['İtki / ağırlık', `${ondalik(tut.twR, 0)} (2 256 kN, 1 630 kg)`],
            ['Türbin O / F-zengin', `${ondalik(tO.P / 1e6, 1)} / ${ondalik(tF.P / 1e6, 1)} MW · PR ${ondalik(tO.PR, 2)} / ${ondalik(tF.PR, 2)} (model)`],
            ['Güç dengesi artığı', `${ondalik(cevrim.artik * 100, 4)} %`],
            ['Çıkış basıncı pe / pa', pd ? `${ondalik(pd.pe / 1e3, 0)} / 101 kPa = ${ondalik(pd.peOran, 2)} · ${REJIM[pd.tur]} (türetilmiş)` : 'yanma yok'],
            ['İlk şok hücresi L1', L1 ? `${ondalik(L1, 1)} m (türetilmiş, Pack)` : 'yanma yok'],
            ['Gimbal (şu an)', `${ondalik((kesit ? g.sapma : g.yunus) / D2R, 1)}° · sınır ±15°`],
          ],
          faz: d.faz,
        };
      },
    };
    return B;
  },
};
