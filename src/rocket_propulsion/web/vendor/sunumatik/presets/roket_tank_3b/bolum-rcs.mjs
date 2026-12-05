/* bolum-rcs.mjs — 4. bölüm: hipergolik NTO/MMH bipropellant RCS iticisi (R-4D ve Draco sınıfı) ve dörtlü pod. Yapı GÖSTERİMDİR.
 * Animasyon: 6 s döngüde iki kısa darbe (gerçek 80 ms, 8 kat yavaşlatılmış): çift solenoid vana açılır, hipergolik tutuşma parlar,
 * oda basıncı birinci mertebe yükselir, lüle ısınır; vakum plümü. Sayılar model.mjs (F, Isp, p_c kaynaklı; boğaz ve çıkış türetilir). */
import { kurRcsItici, kurRcsDortlu } from '../roket_3b_ortak/parca/rcs.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { RCS, RCS_SURE, rcsGeometri, rcsDizi, rcsDarbeKapali } from './model.mjs';
import { cerceve, isiklar, ondalik, zemineOtur } from './ortak.mjs';

const TURLER = ['r4d164', 'r4d300', 'draco', 'dortlu'], ADLAR = ['R-4D ε 164', 'R-4D ε 300', 'Draco', 'Dörtlü pod'];
const OZET = {
  r4d164: 'R-4D sınıfı apojee/RCS iticisi (490 N, NTO/MMH, hipergolik): iki solenoid vana (oksitleyici ve yakıt) enjektöre açılır; karşıt iki püskürtme (çarpışmalı çift) çarpışınca yakıt ve oksitleyici temas anında tutuşur, ateşleme sistemi yoktur. Oda ve boğaz niyobyum alaşımı (C-103) üzerinde silisit kaplama; lüle dışa ışıyarak soğur. Kısa darbelerle (milisaniyeler) itki sağlar; basınç kararlı bir hâle varmadan düşer.',
  r4d300: 'Aynı itici, daha uzun lüle (ε = 300): gaz vakumda daha fazla genleşir, özgül itki artar, itki katsayısı büyür. Çıkış çapı ε\'nin kareköküyle büyür; lüle renyum/iridyum gibi daha sıcağa dayanan malzemeyle yapılabilir. Boğaz aynı kalır, çünkü A* = F/(C_F·p_c) ile F ve p_c sabit tutulur.',
  draco: 'Draco sınıfı (400 N, NTO/MMH): kapsül itkileri için küçük, daha kısa lüleli hipergolik itici. Çift solenoid vana, enjektör kafası, silisit kaplı niyobyum oda ve iki cıvatalı montaj flanşı. Yapı genel bir düzendir; üreticinin çizimi değildir.',
  dortlu: 'Dörtlü (quad): kavisli bir gövde paneline oturan küçük muhafazada dört itici "+" düzeninde durur: ikisi teğetsel (yuvarlanma yönü), ikisi eksenel (ileri ve geri). Lüleler muhafazadan dışarı çıkar; valfler, enjektör kafaları ve iki halka toplayıcı (mavi oksitleyici, kırmızı yakıt) içeridedir ve kesitte görünür. Kafalar ısıtıcı şeritleriyle sıcak tutulur, kapak altın folyodur. Burada iticiler sırayla darbe verir.',
};
const DURUM = (t, i) => rcsDizi(t - i * 1.1);

export default {
  id: 'rcs', ad: 'RCS',
  ustYazi: 'Bölüm 4 · Hipergolik itici',
  baslik: 'RCS iticisi: kısa darbe, hipergolik tutuşma',
  altBaslik: 'Valf açılır, iki sıvı çarpışır ve tutuşur, oda basıncı yükselir, valf kapanır.',
  kur({ THREE, M }) {
    const grup = new THREE.Group(), yap = {}, plum = {};
    isiklar(THREE, grup, { merkez: [0, 0, 0], r: 0.3, guc: 0.3 });
    let secim = 0, kesit = true, geo = null, son = null;
    const al = (i) => {
      const k = TURLER[i];
      if (!yap[k]) {
        const p = k === 'dortlu' ? kurRcsDortlu(THREE, M, { tur: 'draco', birlestir: true }) : kurRcsItici(THREE, M, { tur: k });
        if (k === 'dortlu') p.rotation.x = -Math.PI / 2;   // pod yerel Z (dışa) → sahne +Y
        p.userData.kesit(kesit); grup.add(p); zemineOtur(THREE, p, k === 'dortlu' ? 0.06 : 0.3); grup.updateMatrixWorld(true); yap[k] = p;
        if (k === 'dortlu') {
          const g = rcsGeometri('draco'), ps = p.userData.itici.map((it) => {
            const pl = plumKur(THREE, { re: it.userData.re, uzunluk: 12 * it.userData.re, yakit: 'hipergolik', parlak: 0.9 });
            pl.mesh.position.set(0, it.userData.yCik, 0); pl.mesh.userData.akis = true; pl.mesh.visible = false; it.add(pl.mesh); return pl;
          });
          plum.dortlu = { ps, g, re: p.userData.itici[0].userData.re };
        } else {
          const e = p.userData, g = rcsGeometri(k), pl = plumKur(THREE, { re: e.re, uzunluk: 12 * e.re, yakit: 'hipergolik', parlak: 0.9 });
          const c = new THREE.Vector3(...p.userData.baglanti.cikis); p.localToWorld(c); grup.worldToLocal(c);
          pl.mesh.position.copy(c); pl.mesh.userData.akis = true; pl.mesh.visible = false; grup.add(pl.mesh);
          plum[k] = { pl, g, re: e.re };
        }
      }
      return yap[k];
    };
    const kutuNok = (p, x, y) => (v) => { v.set(x, y, 0); p.localToWorld(v); return v; };
    const sab = (p, ad, x, y, alt = null, ek = {}) => ({ ad, alt, ...ek, nokta: kutuNok(p, x, y) });
    const B = {
      grup, secenekler: ADLAR, secimAdi: 'İtici', varsayilan: 2, patlatVar: false, sure: RCS_SURE, donukT: 1.0,
      k1: null, k2: null, isik: { merkez: [0, 0.2, 0], r: 0.5 },
      kaynak: 'Yapı GÖSTERİMDİR (genel hipergolik RCS iticisi; üretici çizimi değil). Kaynaklı: R-4D 490 N (vakum), Isp 312 s, p_c 693 kPa, NTO/MMH, hipergolik, basınçla beslemeli; ilk odalar Mo alaşımı üzerinde MoSi₂ kaplama, sonra niyobyum alaşımı, R-4D-14\'ten itibaren iridyum astarlı renyum (Wikipedia "R-4D", erişim 2026-12-05); Draco 400 N (vakum), Isp 300 s, NTO/MMH, hipergolik (Wikipedia "SpaceX Draco", erişim 2026-12-05). Çelişki: R-4D sayfası 150 mm çap yazar, bu F = 490 N ve ε = 164 ile uyuşmaz; modelde A* = F/(C_F·p_c) ile TÜRETİLEN çıkış çapı kullanıldı. Varsayım: ε = 164 ve 300 (görev tanımı), Draco ε = 40 ve p_c (R-4D ile aynı), γ = 1,2, O/F 1,65, enjektör Δp = 0,25·p_c, C_d = 0,7, 6 çarpışmalı çift, daralma oranı 4, lüle Rao parabolik çan (boy kesri 0,8), darbe 80 ms, τ_yükselme 20 ms, τ_düşme 30 ms. Türetim: C_F izantropik (vakum), ṁ = F/(Isp·g₀), c* = p_c·A*/ṁ, darbe I = F·∫(p_c/p_c,tas)dt (kapalı biçim ve sayısal integral). NTO 1442,46 ve MMH 875 kg/m³ (roket_motor_ortak/cevrim.mjs). Animasyon gerçek darbeden 8 kat yavaştır (gösterim).',
      secimDegisti(i) { secim = i; for (const [k, p] of Object.entries(yap)) { p.visible = k === TURLER[i]; if (plum[k]?.pl) plum[k].pl.mesh.visible = false; else plum[k]?.ps.forEach((x) => { x.mesh.visible = false; }); } al(i).visible = true; geo = TURLER[i] === 'dortlu' ? null : rcsGeometri(TURLER[i]); },
      kesitVar: true,
      kesitAyarla(b) { kesit = b; for (const p of Object.values(yap)) p.userData.kesit(b); },
      cekim(i) { const p = al(i); return cerceve(THREE, p, i === 3 ? { yon: [0.45, 0.78, 1], pay: 0.8, sagPay: 0.28 } : { yon: [0.55, 0.15, 1], pay: 1.05, sagPay: 0.4, kaydir: [0, -0.42, 0] }); },
      etiketler(i) {
        const p = al(i), u = p.userData;
        if (i === 3) {
          const it = u.itici, ub = (n) => it[n].userData, tn = (n, x, y, z = 0) => (v) => { v.set(x, y, z); it[n].localToWorld(v); return v; };
          const pp = (x, y, z) => (v) => { v.set(x, y, z); p.localToWorld(v); return v; };
          return [
            { ad: 'RCS iticisi (×4, + düzeni)', taraf: 'sag', nokta: tn(3, ub(3).rDis(ub(3).yCik * 0.7), ub(3).yCik * 0.7) },
            { ad: 'Enjektör kafası', taraf: 'sol', nokta: tn(1, 0, 0.02) },
            { ad: 'Solenoid valf çifti', taraf: 'sol', nokta: tn(2, ub(2).baglanti.oks[0] * 0.7, ub(2).baglanti.oks[1]) },
            { ad: 'Isıtıcı şeridi', taraf: 'sag', nokta: tn(0, ub(0).Rh + 0.0036, 0.0145) },
            { ad: 'Oksitleyici halka hattı', taraf: 'sol', nokta: pp(0, u.hOx, u.zO) },
            { ad: 'Yakıt halka hattı', taraf: 'sag', nokta: pp(0, u.Lh, u.zF) },
            { ad: 'Kavisli gövde paneli', taraf: 'sag', nokta: (v) => { const x = -0.22, y = -(u.Pw - 0.03); v.set(x, y, u.zPanel(x) - 0.011); p.localToWorld(v); return v; } },
          ];
        }
        const e = u, b = u.baglanti, k = TURLER[i], uzun = e.re * 0.45;
        return [
          sab(p, 'Oksitleyici solenoid vanası (NTO)', b.oks[0], b.oks[1], () => son ? `valf ${ondalik(son.valf * 100, 0)}%` : ''), sab(p, 'Yakıt solenoid vanası (MMH)', b.yak[0], b.yak[1]),
          sab(p, 'Enjektör kafası (çarpışmalı çift)', e.rc * 0.6, b.kafa[1], null, { taraf: 'sag' })   /* merkez çapası soldaki oksitleyici vanası liderini kesiyordu: sağ yüze, sağ sütuna */, sab(p, 'Yanma odası (niyobyum + silisit)', e.rc * 0.9, e.yBog * 0.45, () => son ? `p_c ${ondalik(son.pcPa / 1e3, 0)} kPa` : ''),
          sab(p, 'Boğaz', e.rt, e.yBog, () => son ? `Ø ${ondalik(2 * e.rt * 1000, 1)} mm` : ''), sab(p, 'Radyasyonla soğutulan lüle', uzun, (e.yBog + e.yCik) / 2, () => son ? `Ø çıkış ${ondalik(2 * e.re * 1000, 0)} mm` : ''),
          sab(p, 'Montaj flanşı', e.Rh, e.yF),
        ];
      },
      guncelle(t) {
        const p = al(secim), k = TURLER[secim];
        if (k === 'dortlu') {
          const P = plum.dortlu, g = P.g, ds = [0, 1, 2, 3].map((i) => DURUM(t, i)); p.userData.ayarla({ durum: ds, t });
          ds.forEach((d, i) => { const pl = P.ps[i]; pl.mesh.visible = d.pc > 0.04; if (d.pc > 0.04) pl.guncelle(plumDurumu({ g: RCS.gamma.v, eps: g.eps.v, pc: Math.max(0.15e6, d.pc * g.pc.v), pa: 0, re: P.re }), { zaman: t, gaz: d.pc }); });
          son = { ...ds[0], pcPa: ds[0].pc * g.pc.v };
          return { ad: 'RCS dörtlüsü (quad)', ozet: OZET.dortlu, sayilar: [
            ['İtici (R-4D/Draco sınıfı, ε = 40 varsayım)', `${ondalik(g.F.v, 0)} N, Isp ${ondalik(g.Isp.v, 0)} s`], ['Toplam itki (anlık, 4 itici)', `${ondalik(ds.reduce((a, d) => a + d.pc, 0) * g.F.v, 0)} N`],
            ['Debi (tek itici, tasarım)', `${ondalik(g.mDot * 1000, 0)} g/s`], ['Darbe itkisi (80 ms)', `${ondalik(rcsDarbeKapali(g.F.v), 1)} N·s`], ['Düzen', '+ (2 teğetsel, 2 eksenel; gösterim)'] ] };
        }
        const d = rcsDizi(t), P = plum[k], g = P.g;
        p.userData.ayarla({ valf: d.valf, pc: d.pc, flas: d.flas, isi: d.isi, t });
        son = { ...d, pcPa: d.pc * g.pc.v };
        P.pl.mesh.visible = d.pc > 0.04;
        if (d.pc > 0.04) P.pl.guncelle(plumDurumu({ g: RCS.gamma.v, eps: g.eps.v, pc: Math.max(0.15e6, d.pc * g.pc.v), pa: 0, re: P.re }), { zaman: t, gaz: d.pc });
        return {
          ad: g.ad, ozet: OZET[k],
          sayilar: [
            ['İtki F (vakum, anlık)', `${ondalik(d.pc * g.F.v, 0)} N (tasarım ${ondalik(g.F.v, 0)})`], ['Oda basıncı p_c (anlık)', `${ondalik(d.pc * g.pc.v / 1e3, 0)} kPa (tasarım ${ondalik(g.pc.v / 1e3, 0)})`],
            ['Boğaz · çıkış çapı (türetim)', `${ondalik(g.dt * 1000, 1)} mm · ${ondalik(g.de * 1000, 0)} mm`], ['Alan oranı ε · itki katsayısı C_F', `${ondalik(g.eps.v, 0)} · ${ondalik(g.CF, 3)}`],
            ['Debi · O/F', `${ondalik(g.mDot * 1000, 0)} g/s · ${ondalik(RCS.OF.v, 2)}`], ['Karakteristik hız c*', `${ondalik(g.cYildiz, 0)} m/s`],
            ['Darbe itkisi (80 ms, kapalı biçim)', `${ondalik(rcsDarbeKapali(g.F.v), 1)} N·s`], ['Valf · tutuşma parlaması', `${ondalik(d.valf * 100, 0)}% · ${ondalik(d.flas * 100, 0)}%`],
          ],
        };
      },
    };
    return B;
  },
};
