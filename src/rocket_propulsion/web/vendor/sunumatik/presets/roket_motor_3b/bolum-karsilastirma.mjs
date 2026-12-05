/* bolum-karsilastirma.mjs — 5. bölüm: Merlin 1D, Raptor 2 ve RS-25 aynı ölçekte (1 birim = 1 m), çıkış düzlemleri zeminde.
 * Merlin ve Raptor tam montaj (uzak görünüm ayrıntısı); RS-25 sadeleştirilmiş gövde: kaynaklı boğaz / çıkış çapı ve boy,
 * güç kafası blokları GÖSTERİM. Tablo model.mjs karsilastirmaSatirlari (her hücre kaynaklı / türetilmiş / varsayım). */
import { kurMerlin1D } from '../roket_3b_ortak/parca/merlin.mjs';
import { kurRaptor } from '../roket_3b_ortak/parca/raptor.mjs';
import { kurItkiOdasi } from '../roket_3b_ortak/parca/yanma.mjs';
import { kurTurbopompa } from '../roket_3b_ortak/parca/turbopompa.mjs';
import { kurGimbal } from '../roket_3b_ortak/parca/yapi.mjs';
import { kurucu, donelGeo } from '../roket_3b_ortak/parca/temel.mjs';
import { RS25, karsilastirmaSatirlari } from './model.mjs';
import { cerceve, isiklar, etiket, ondalik } from './ortak.mjs';

/** RS-25 sadeleştirilmiş: oda + tüplü lüle (kurItkiOdasi), sıcak gaz manifoldu silindiri, iki yüksek basınç turbopompası, gimbal.
 *  Boğaz 0,26 m ve çıkış 2,30 m çapı kaynaklı (Wikipedia "RS-25"); rejeneratif bakır oda ε 5'e kadar, kalan tüp duvar (gösterim). */
export function kurRS25(THREE, M, { detay = 'dusuk' } = {}) {
  const K = kurucu(THREE, M, { detay, olcek: 4.3, birlestir: true }), g = K.kok, rt = RS25.Dt.v / 2, eps = RS25.eps.v;
  const ortak = { detay, duzlemler: K.duzlemler, birlestir: true };
  const gim = K.alt(kurGimbal(THREE, M, { ...ortak, cap: 0.42 })); gim.position.y = -0.21;
  const yE = -1.05;
  const oda = K.alt(kurItkiOdasi(THREE, M, { ...ortak, rt, eps, ec: 2.96, epsReg: 5, boy: 0.76, uzanti: 'inconel', disMalz: 'fircaInconel' })); oda.position.y = yE;
  const hgm = K.mesh(donelGeo(THREE, [[0, -0.55], [0.26, -0.55, 0.04], [0.28, -0.4, 0.03], [0.28, 0.4, 0.03], [0.26, 0.55, 0.04], [0, 0.55]], { seg: K.s(48), eksen: 'x' }), 'inconel', { isim: 'sıcak gaz manifoldu' });
  hgm.position.y = yE + 0.42; g.add(hgm);
  const enj = K.mesh(donelGeo(THREE, [[0, -0.22], [0.3, -0.22, 0.02], [0.34, -0.05, -1], [0.3, 0.08, 0.02], [0.18, 0.12], [0, 0.12]], { seg: K.s(48) }), 'paslanmaz', { isim: 'ana enjektör' }); enj.position.y = yE + 0.15; g.add(enj);
  for (const s of [-1, 1]) {
    const tp = K.alt(kurTurbopompa(THREE, M, { ...ortak, cap: 0.2 })); tp.rotation.z = Math.PI / 2; tp.position.set(s * 0.5, yE + 0.05, 0.05); tp.scale.setScalar(1.15);
    const pb = K.mesh(donelGeo(THREE, [[0, 0.22], [0.1, 0.2, 0.02], [0.13, 0.05, -1], [0.13, -0.12], [0, -0.12]], { seg: K.s(32) }), 'inconel', { isim: s < 0 ? 'oksitleyici ön yakıcısı' : 'yakıt ön yakıcısı' });
    pb.position.set(s * 0.5, yE + 0.55, 0.0); g.add(pb);
  }
  const L = oda.userData.parcalar.L, cikisY = yE - L;
  const cik = new THREE.Object3D(); cik.name = 'cikis'; cik.position.y = cikisY; g.add(cik);
  return K.bitir({ ad: 'motor:RS-25', kaynak: 'Wikipedia "RS-25" (erişim 2026-12-05): boğaz 10,3 in, çıkış 90,7 in, boy 4,3 m, çap 2,4 m; güç kafası blokları gösterim', olcek: 1,
    baglanti: { yapi: [0, 0, 0], cikis: [0, cikisY, 0] }, ayarla: () => ({}), parcalar: { oda, L, gim },
    ek: { motor: { tip: 'RS-25', baglanti: [0, 0, 0], olcek: 1, cikisY, re: rt * Math.sqrt(eps), eps } } });
}

export default {
  id: 'karsilastirma', ad: 'Karşılaştırma',
  ustYazi: 'Bölüm 5 · Karşılaştırma',
  baslik: 'Aynı ölçekte: Merlin, Raptor, RS-25',
  altBaslik: 'Çıkış düzlemleri zeminde, ölçek 1:1 metre. Raptor, RS-25\'ten kısa ama itkisi daha yüksek.',
  kur({ THREE, M }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 2, 0], r: 2.6, guc: 0.6 });
    const ml = kurMerlin1D(THREE, M, { detay: 'dusuk' }), rp = kurRaptor(THREE, M, { detay: 'dusuk' }), rs = kurRS25(THREE, M, { detay: 'dusuk' });
    const dizi = [[ml, -2.1], [rp, -0.35], [rs, 1.75]];
    for (const [m, x] of dizi) { m.position.set(x, 0.02 - m.userData.motor.cikisY, 0); m.userData.ayarla({ t: 0 }); m.userData.kesit(false); grup.add(m); }
    /* ölçek cetveli: 0–4 m, 0,5 m'de kısa, 1 m'de uzun çentik (gösterim; temel malzeme, ışıksız). RS-25'in sağında ve
     * RS-25 tepesinden (4,7 m) kısa: Merlin / Raptor etiketleri solda, RS-25 etiketi cetvelin üstünden geçer, hiçbir lider cetveli kesmez */
    const cet = new THREE.Group(), mz = new THREE.MeshBasicMaterial({ color: 0x9aa1ad }); cet.position.set(3.3, 0, 0); grup.add(cet);
    const dik = new THREE.Mesh(new THREE.BoxGeometry(0.02, 4.0, 0.02), mz); dik.position.y = 2.0; cet.add(dik);
    for (let i = 0; i <= 8; i++) { const u = new THREE.Mesh(new THREE.BoxGeometry(i % 2 ? 0.1 : 0.2, 0.015, 0.015), mz); u.position.set(i % 2 ? 0.05 : 0.1, i * 0.5, 0); cet.add(u); }
    const satirlar = karsilastirmaSatirlari();
    const boy = (m) => { const b = new THREE.Box3().setFromObject(m); return b.max.y - b.min.y; };
    const B = {
      grup, secenekler: null, kesitVar: false, sure: 6, donukT: 0, k1: null,
      isik: { merkez: [0, 2, 0], r: 4.5 },
      kaynak: 'Merlin 1D ve Raptor 2: bölüm 1 ve 2 kaynakları. RS-25: Wikipedia "RS-25" (https://en.wikipedia.org/wiki/RS-25, erişim 2026-12-05): 1 860 / 2 279 kN, 20,64 MPa, Isp 366 / 452,3 s, 3 177 kg, boy 4,3 m, çap 2,4 m, boğaz 10,3 in (0,26 m), çıkış 90,7 in (2,30 m); ε bilgi kutusunda 78, lüle bölümünde ≈ 69 yazar (çelişki; tabloda (De/Dt)² = 78,3); gimbal ±12,5° (Everyday Astronaut 2022). T/W vakum itkisiyle (73,1). RS-25 gövdesi sadeleştirilmiştir: güç kafası bloklarının ölçüleri GÖSTERİM. Tabloda (t) türetilmiş, (v) varsayım; işaretsizler kaynaklı.',
      secimDegisti() {},
      cekim() { return cerceve(THREE, grup, { yon: [0.12, 0.16, 1], pay: 0.9, sagPay: 0.04, kaydir: [0, -0.04, 0] }); },
      etiketler() {
        return [
          /* sol sütun: çapalar modelin sol yüzünde; Raptor çapası Merlin tepesinin (2,5 m) üstünde → lider Merlin'in üstünden geçer */
          etiket('Merlin 1D', ml, [-0.28, -0.35, 0], () => `${ondalik(boy(ml), 1)} m · 845 kN`, { taraf: 'sol' }),
          etiket('Raptor 2', rp, [-0.4, -0.15, 0], () => `${ondalik(boy(rp), 1)} m · 2 256 kN`, { taraf: 'sol' }),
          etiket('RS-25', rs, [0.45, -0.12, 0], () => `${ondalik(boy(rs), 1)} m · 1 860 kN`, { taraf: 'sag' }),
          etiket('Ölçek', cet, [0.12, 2.0, 0], () => '0,5 m çentik', { taraf: 'sag' }),
        ];
      },
      ekKur(el, { baslik }) {
        baslik('Karşılaştırma tablosu');
        const im = (h) => (h.tur === 'türetilmiş' ? ' (t)' : h.tur === 'varsayım' ? ' (v)' : '') + (h.not?.includes('belirtilmemiş') ? ' *' : '');
        let s = '<thead><tr><th></th><th>Merlin 1D</th><th>Raptor 2</th><th>RS-25</th></tr></thead><tbody>';
        for (const r of satirlar.slice(2)) s += `<tr><td>${r.ad}</td>${r.d.map(h => `<td>${r.f(h.v)}${im(h)}</td>`).join('')}</tr>`;
        const t = document.createElement('table'); t.className = 'm3-tablo'; t.innerHTML = s + '</tbody>'; el.append(t);
        const n = document.createElement('p'); n.className = 'm3-not'; n.textContent = 'Çevrim: Merlin gaz jeneratörlü açık, Raptor tam akışlı kademeli, RS-25 yakıtça zengin kademeli. İtki çifti: LOX ile RP-1, CH₄, LH₂. * Raptor Isp 347 s: Wikipedia sürüm tablosunun sütunu deniz seviyesi mi vakum mu belirtmiyor; Everyday Astronaut deniz seviyesi için 327 s verir (çelişki, kaynaklı değer gösterildi).'; el.append(n);
      },
      guncelle() {
        return { ad: 'Üç motor, tek ölçek', ozet: 'Merlin 1D gaz jeneratörlü açık çevrimle basit ve hafiftir: itki/ağırlıkta en yüksek. Raptor 2 tam akışlı kademeli yanmayla 30 MPa oda basıncına çıkar; RS-25\'ten kısa ve hafif olduğu hâlde deniz seviyesi itkisi daha yüksektir. RS-25 hidrojenle en yüksek Isp\'yi verir ama büyük, ağır ve pahalıdır.',
          sayilar: [['Merlin boyu (model)', `${ondalik(boy(ml), 2)} m · Merlin 1C (kaynaklı) 2,92 m`], ['Raptor boyu (model)', `${ondalik(boy(rp), 2)} m · kaynaklı 3,1 m`], ['RS-25 boyu (model)', `${ondalik(boy(rs), 2)} m · kaynaklı 4,3 m`],
            ['Çıkış çapları', `0,92 · ${ondalik(2 * rp.userData.motor.re, 2)} (v) · ${ondalik(2 * rs.userData.motor.re, 2)} m`]],
          faz: 'Aynı ölçek · çıkış düzlemleri zeminde' };
      },
    };
    return B;
  },
};
