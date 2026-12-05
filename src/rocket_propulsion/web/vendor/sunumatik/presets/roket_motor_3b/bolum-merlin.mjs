/* bolum-merlin.mjs — 1. bölüm: Merlin 1D (deniz seviyesi) ve MVac. Başlatma dizisi: TEA-TEB → GG → ana oda → gimbal salınımı
 * → kapatma (zamanlar GÖSTERİM). Montaj roket_3b_ortak/parca/merlin.mjs kurMerlin1D; sayılar model.mjs (kaynaklı / türetilmiş). */
import { kurMerlin1D } from '../roket_3b_ortak/parca/merlin.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { YAKIT_GAZ } from '../roket_3b_ortak/plum-fizik.mjs';
import { MERLIN, MVAC, merlinCevrim, tutarlilik, PA_DENIZ } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik, REJIM, plumVekili } from './ortak.mjs';

const SURE = 10, D2R = Math.PI / 180;
/* Plüm: γ = LOX/RP-1 etkin denge γ'sı (YAKIT_GAZ, CEA tablosu); deniz seviyesi motoru zeminden 3,9 m yukarıda: ilk şok hücresi
 * (tam itkide L1 ≈ 3,8 m) zemine girmeden görünsün. Çekim çıkışın 1,5 m altına dek uzar (ilk sıkışma odağı ≈ 0,38·L1). */
const G_KEROLOX = YAKIT_GAZ.kerolox.gDenge, Y_DENIZ = 3.9, PLUM_CEKIM = 1.5;
/* plüm zarfı (plum.mjs zarf kipi): dış zarf yarı açısı 6° ve kurum soğuma ölçeği 14·re GÖSTERİM / VARSAYIM */
const ZARF = { aci: 6, soguma: 14 };
/* kesitte gimbal salınımı kesit düzleminde (rotation.z): kesit düzlemi motor köküne bağlı; düzlem dışı salınım (rotation.x)
 * lüleyi düzlemin dışına iter, boğaz çevresi (yarıçapı ≈ 0,12 m) tümüyle kırpılır ve çan odadan kopuk görünürdü */
export const gimbalUygula = (d, kesit) => (kesit ? { yunus: 0, sapma: d.yunus } : { yunus: d.yunus, sapma: d.sapma });
/** Merlin 1D deniz seviyesi plüm durumu (saf): pc = 9,7 MPa × kısma × başlatma rampası. */
export const merlinPlum = (mt, pc) => plumDurumu({ g: G_KEROLOX, eps: mt.eps, pc: Math.max(0.3e6, pc), pa: PA_DENIZ, re: mt.re });
/** Dizi durumu (saf): t → { ates, gg, yanma, akis, yunus, sapma, faz }. kisma: 0,4..1 (ana oda ve GG debisi). */
export function merlinDizi(t, kisma = 1, gimbalDer = MERLIN.gimbalDer.v) {
  const r = (a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
  const kapat = 1 - r(9.0, 9.6);
  const akis = r(0.6, 1.6) * kapat * (0.35 + 0.65 * kisma), gg = r(0.55, 1.1) * kapat, yanma = r(1.2, 2.0) * kapat * kisma;
  const sal = r(2.4, 3.0) * (1 - r(8.4, 9.0)), w = 2 * Math.PI / 3;
  const yunus = gimbalDer * D2R * sal * Math.sin(w * (t - 2.4)), sapma = gimbalDer * D2R * 0.6 * sal * Math.sin(2 * w * (t - 2.4));
  const faz = t < 0.5 ? 'Hazır: arındırma tamam' : t < 1.2 ? '<b>TEA-TEB</b> → GG ateşlemesi, turbopompa dönmeye başlıyor' : t < 2.0 ? 'Ana oda ateşlemesi: itki yükseliyor'
    : t < 9.0 ? `Kararlı yanma · <b>gimbal ±${gimbalDer}°</b>` : 'Kapatma: MOV / MFV kapanıyor';
  return { ates: t >= 0.5 ? t - 0.5 : -1, gg, yanma, akis, yunus, sapma, faz };
}

const OZET = {
  0: 'Falcon 9 birinci kademesinde dokuz tane bulunan deniz seviyesi motoru. Gaz jeneratörlü açık çevrim: GG\'nin yakıtça zengin gazı tek milli turbopompanın türbinini döndürür, sonra kara egzoz borusundan atılır. LOX kubbeden pintle enjektöre, RP-1 önce lüle çıkışındaki manifolddan girip oda ve lüle duvarındaki kanallarda yukarı akar (rejeneratif soğutma), sonra enjektöre gelir. TVC eyleyicileri RP-1 basıncıyla çalışır.',
  1: 'İkinci kademe motoru: aynı güç kafası ve oda, ε ≈ 165\'e kadar uzayan, ışınımla soğutulan niyobyum uzantı. Uzantı yanarken kızıl-turuncu akkor ışır; deniz seviyesinde ateşlenmez (akış ayrılır). Türbin egzozu uzantı başındaki halka manifolda verilir (gösterim).',
};

export default {
  id: 'merlin', ad: 'Merlin 1D',
  ustYazi: 'Bölüm 1 · Merlin 1D',
  baslik: 'Merlin 1D: pintle, tek mil, açık çevrim',
  altBaslik: 'Gaz jeneratörü türbini döndürür, egzozu dışarı atılır; RP-1 hem yakıt hem soğutucu hem hidrolik sıvısıdır.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {}, plum = {};
    const ig = new THREE.Group(); grup.add(ig); isiklar(THREE, ig, { merkez: [0, 2.2, 0], r: 1.4, guc: 0.6 });   // ig: seçili motorun yüksekliğine kayar
    let secim = 0, kesit = true, son = merlinDizi(0);
    const cevrim = merlinCevrim(), tut = tutarlilik();
    const al = (i) => {
      if (yap[i]) return yap[i];
      const m = kurMerlin1D(THREE, M, { detay: 'orta', vakum: i === 1, birlestir: true });
      const mt = m.userData.motor, yTaban = i === 1 ? 0.06 : Y_DENIZ;
      m.position.y = yTaban - mt.cikisY; grup.add(m); m.userData.kesit(kesit); m.userData.ayarla({ t: 0 }); m.visible = false;
      if (i === 0) {
        const pl = plumKur(THREE, { re: mt.re, uzunluk: Y_DENIZ, uzunlukMaks: 6, yakit: 'kerolox', parlak: 0.16, adim: 56, zarf: ZARF }); pl.mesh.userData.akis = true;
        m.getObjectByName('cikis').add(pl.mesh); plumVekili(THREE, m.getObjectByName('cikis'), PLUM_CEKIM, mt.re);
        const pI = new THREE.PointLight(0xffb070, 0, 3, 2); pI.position.y = 0.3; pI.userData.source = 'plüm ışıması (lüle iç yüzü; gösterim)'; m.getObjectByName('cikis').add(pI);
        plum[i] = { pl, pI };
      }
      return (yap[i] = m);
    };
    const B = {
      grup, secenekler: ['Merlin 1D', 'MVac'], secimAdi: 'Motor', varsayilan: 0, kesitVar: true, sure: SURE, donukT: 4.2,
      k1: { ad: 'Kısma', min: 0.4, max: 1, adim: 0.01, deger: 1, bicim: (v) => `${ondalik(v * 100, 0)}%` },
      isik: { merkez: [0, 3.6, 0], r: 4.4 },
      kaynak: 'Wikipedia "Merlin (rocket engine family)" (https://en.wikipedia.org/wiki/Merlin_(rocket_engine_family), erişim 2026-12-05): 845 / 981 kN, 9,7 MPa, Isp 282 / 311 s (MVac 348 s), 470 kg, T/W 184, çıkış çapı 0,92 m (MVac 3,3 m, ε 165, niyobyum uzantı), pintle enjektör, tek mil çift çark turbopompa, TEA-TEB, kerosenle rejeneratif soğutma, kısma ≈ %40. Everyday Astronaut (14.07.2022): Merlin gimbal ±5°. <b>Türetilmiş:</b> rt = (3,3/2)/√165 = 128,5 mm (MVac ile aynı oda), deniz seviyesi ε = (0,46/rt)² = 12,8. Kaynaktaki "ε 16" 2011 hedefidir: 0,92 m çıkış ve 9,7 MPa ile 16 alınırsa ideal itki 657 kN çıkar; 12,8 ile 824 kN (845 kN\'un %2,5 altı). <b>Varsayım:</b> ec 3, turbopompa / GG ölçüleri, hat yolları, eyleyici konumları, O/F 2,36 (çevrim modeli), başlatma zamanları. Turbopompa gücü ve GG payı roket_motor_ortak/cevrim.mjs GG bağıntısıyla (model.mjs ggCoz).<br><b>Plüm</b> (roket_3b_ortak/plum.mjs, plum-fizik.mjs): γ = LOX/RP-1 kayan denge γ\'sı 1,131 (Rocket Propulsion Lab / CEA tablosu, pc 6,9 MPa); pe = pc·(p/p0)(Me) izantropik (türetilmiş); ilk şok hücresi L1 = 1,306·Dj·√(Mj² − 1) (Pack 1950), basınç alanı Pack Fourier–Bessel çözümü; Mach diski yalnız pe/pa > 2 iken (Ashkenas & Sherman 1966, Addy 1981); aşırı genleşmede Mach yansıması: konum dudak şokundan türetilmiş, yarıçap GÖSTERİM. Renk tabloları GÖSTERİM (fotoğraf gözlemi ve tayf bilgisi; ölçülmüş tayf değil). Yakın çekim zarfı (plum.mjs zarf kipi): dış zarf yarı açısı 6° VARSAYIM; yumuşak radyal profil, akış yönünde soğuma ve t ile akan türbülans dokusu GÖSTERİM. Kısma pc\'yi düşürür: %100\'de pe/pa ≈ 1,06 (hafif az genleşmiş, zayıf elmas), %70\'te 0,74, %40\'ta 0,43 (aşırı genleşmiş, Mach yansıması; ilk hücre 3,8 → 2,3 m). Kurum (kerolox) elmasları örter.',
      secimDegisti(i) { secim = i; ig.position.y = i === 1 ? 0 : Y_DENIZ - 1.3; for (const [k, m] of Object.entries(yap)) m.visible = Number(k) === i; al(i).visible = true; },
      kesitAyarla(b) { kesit = b; for (const m of Object.values(yap)) m.userData.kesit(b); },
      cekim(i) { const m = al(i); m.userData.ayarla({ t: 0 }); return cerceve(THREE, m, { yon: [0.55, 0.22, 1], pay: i === 1 ? 1.0 : 1.12, sagPay: 0.16, kaydir: [0, 0.03, 0] }); },
      etiketler(i) {
        const m = al(i), P = m.userData.parcalar, op = P.oda.userData.parcalar, d = op.disKontur[Math.round(op.disKontur.length * 0.72)], u = P.tp.userData.baglanti.egzoz;
        const ortak = [
          etiket('Pintle enjektör', P.pin, [0, -0.02, 0], () => 'LOX radyal · RP-1 eksenel'),
          { ...etiket('Turbopompa', P.tp, [0, 0, 0], () => `tek mil · ${ondalik(cevrim.Ppompa / 1e6 * (0.35 + 0.65 * (son.kisma ?? 1)), 1)} MW (model)`), ...(i === 1 ? { nokta: (v) => { v.set(0, 0, 0); P.tp.localToWorld(v); v.y -= 0.1; return v; } } : {}) }   /* MVac kadrajında kök nokta pintle liderinin tam üstündeydi (T kesişme): dünya ekseninde 0,1 m aşağı, pompa gövdesine */,
          etiket('Gaz jeneratörü', P.gg, [0, -0.06, 0], () => son.gg > 0.05 ? (son.ates < 0.4 ? 'yeşil TEA-TEB flaşı' : 'yakıtça zengin') : 'sönük'),
          etiket('Rejeneratif oda', P.oda, [op.rC + 0.03, -0.25 * op.L * 0.3, 0], () => 'bakır gömlek · RP-1 kanalları'),
          etiket('TVC eyleyicisi', P.eyleyiciler[0], [0, 0.12, 0], () => `RP-1 hidroliği · ${ondalik((kesit ? son.g?.sapma : son.g?.yunus) / D2R || 0, 1)}°`),
        ];
        if (i === 0) return [...ortak, etiket('Türbin egzozu', P.tp, [u[0], u[1] - 0.25, u[2]], () => 'açık çevrim: dışarı atılır'), etiket('Lüle (ε 12,8)', P.oda, [d[0] + 0.02, d[1], 0], () => 'temper renkleri')];
        const uz = op.icKontur[op.icKontur.length - 8];
        return [...ortak, etiket('Niyobyum uzantı', P.oda, [uz[0] + 0.02, uz[1], 0], () => son.yanma > 0.1 ? 'akkor (ışınımla soğuma)' : 'ε 12,9 → 165')];
      },
      guncelle(t, ui) {
        const k = ui.k1 ?? 1, d = merlinDizi(t, k), m = al(secim);
        const g = gimbalUygula(d, kesit);
        son = { ...d, kisma: k, g };
        m.userData.ayarla({ t, yanma: d.yanma, akis: d.akis, yunus: g.yunus, sapma: g.sapma, ates: d.ates });
        const p = plum[secim], pc = MERLIN.pc.v * d.yanma, vak = secim === 1;
        /* plüm: pc kısmayla düşer → pe = pc·(p/p0)(Me) düşer → pe/pa ve hücre boyu L1 değişir (ε sabit). gaz yalnız başlatma
         * rampası: boy ölçeği fiziksel hücre aralığını bozmasın; kısmanın parlaklık etkisi debiyle (≈ pc) orantılı GÖSTERİM. */
        let pd = null;
        if (p) {
          if (d.yanma > 0.02) {
            const mt = m.userData.motor; pd = merlinPlum(mt, pc);
            p.pl.guncelle(pd, { zaman: t, gaz: Math.min(1, d.yanma / k) }); p.pl.uniforms.uParlak.value *= 0.55 + 0.45 * k; p.pl.mesh.visible = true;
          } else p.pl.mesh.visible = false;
          p.pI.intensity = 6 * d.yanma;
        }
        const L1 = pd?.fizik?.hucre?.L1 ?? pd?.Ls;
        return {
          ad: vak ? MVAC.ad : MERLIN.ad, ozet: OZET[secim],
          sayilar: [
            [vak ? 'Vakum itkisi' : 'Deniz seviyesi itkisi', vak ? '981 kN (kaynaklı)' : '845 kN (kaynaklı)'],
            ['Oda basıncı (şu an)', `${ondalik(pc / 1e6, 1)} / 9,7 MPa`],
            ['Alan oranı ε · boğaz', `${vak ? '165 (kaynaklı)' : ondalik(MERLIN.eps.v, 1)} · ${ondalik(2 * MERLIN.rt.v * 1e3, 0)} mm (türetilmiş)`],
            ['Isp', vak ? '348 s vakum (kaynaklı)' : '282 s deniz / 311 s vakum'],
            [vak ? 'İtki / ağırlık (1D, deniz seviyesi)' : 'İtki / ağırlık', `${ondalik(tut.twM, 0)} (845 kN, 470 kg)`],   // sabit değer deniz seviyesi Merlin 1D'nin; MVac görünümünde bunu söyler
            ['Turbopompa · GG payı', `${ondalik(cevrim.Ppompa / 1e6, 2)} MW · %${ondalik(cevrim.ggKesri * 100, 1)} (model, tam itki)`],
            ...(vak ? [] : [
              ['Çıkış basıncı pe / pa', pd ? `${ondalik(pd.pe / 1e3, 0)} / 101 kPa = ${ondalik(pd.peOran, 2)} · ${REJIM[pd.tur]} (türetilmiş)` : 'yanma yok'],
              ['İlk şok hücresi L1', L1 ? `${ondalik(L1, 1)} m (türetilmiş, Pack)` : 'yanma yok'],
            ]),
            ['Gimbal (şu an)', `${ondalik(g.yunus / D2R, 1)}° / ${ondalik(g.sapma / D2R, 1)}° · sınır ±5°`],
          ],
          faz: d.faz,
        };
      },
    };
    return B;
  },
};
