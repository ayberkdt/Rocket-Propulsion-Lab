/* bolum-rejeneratif.mjs — 3. bölüm: itki odası soğutması. Altı yöntem (rejeneratif, film, ablatif, ışınım, transpirasyon,
 * ısı emici) roket_motor_sogutma sayfasının kapsamıyla: aynı model (sogutma-model.mjs kopyası), aynı kaydırıcılar (pc, Tc, N,
 * w, h, t, x, film kesri ve yönteme özgüler), URL ?yontem= (eski ?odak= anahtarları da). 3B: temsilî odanın 60° duvar dilimi
 * (katmanlar 3× büyütülmüş, GÖSTERİM), gaz yüzü model sıcaklığıyla boyanır; panelde Bartz q ve sıcaklık profilleri, duvar
 * kesiti büyüteci. Temsilî oda: rt 0,12 m, ε 40, ceket A/A* = 10'a kadar (sogutma-model.mjs). */
import { kurKanalDilimi } from '../roket_3b_ortak/parca/yanma.mjs';
import { AKIS_RENK } from '../roket_3b_ortak/parca/temel.mjs';
import { sicaklikRengi } from '../roket_motor_ortak/renk.mjs';
import { SG, YONTEMLER, YONTEM_AD, IST, SOG_KD, SOG_SEC, SOG_DUZEN, sogVarsayilan, sogutmaHesap } from './model.mjs';
import { profilGrafik, duvarGrafik } from './grafik.mjs';
import { cerceve, isiklar, etiket, ondalik } from './ortak.mjs';

const OZET = {
  rejeneratif: 'Yakıt (ya da oksitleyici) enjektöre gitmeden önce oda ve lüle duvarındaki kanallardan geçer, duvarın ısısını alır ve o enerji yanmaya geri döner. Isı akısı Bartz bağıntısıyla boğazda tepe yapar; gaz yüzü sıcaklığı astar malzemesinin sınırının altında kalmalıdır. Kanallar frezelenmiş bakır alaşım astarda açılır ve üstü elektroform nikelle kapatılır (RS-25, Vulcain); eski motorlarda lehimli tüp demeti kullanılır (F-1, RS-25 lülesi).',
  film: 'Yakıtın küçük bir kesri duvar boyunca ince bir film olarak püskürtülür. Film, sıcak gazla duvar arasında soğuk bir tabaka bırakır; adyabatik duvar sıcaklığı düşer. Bedeli: filmdeki yakıt tam yanmaz, Isp biraz azalır. Merlin ve RS-25 rejeneratif soğutmayı enjektör çevresindeki film ile birlikte kullanır.',
  ablatif: 'Astar (silika-fenolik, karbon-fenolik) yanma boyunca ısı alıp kömürleşir ve yüzeyden aşınır; buharlaşan ürünler sınır tabakayı kalınlaştırıp ısı akısını azaltır. Basit ve ucuzdur, ama boğaz büyür ve astar tek kullanımlıktır.',
  isinim: 'İnce bir refrakter metal levha (niyobyum, renyum) ısıyı ışınımla uzaya verir: denge sıcaklığı q = εσT⁴ ile bulunur. Yalnız ısı akısı küçük olan bölgelerde (lüle uzantısı, küçük itkiler) uygundur; MVac uzantısı ve Apollo SM motoru böyledir.',
  transpirasyon: 'Gözenekli duvardan soğutucu odaya doğru sızar; sınır tabakayı şişirip ısı aktarımını keser. Teoride en verimli yöntemdir; gözeneklerin tıkanması ve imalat zorluğu yüzünden uçuşta yaygın değildir (RS-25 enjektör yüzü örnek).',
  emici: 'Kalın bakır (ısı emici) ısıyı yalnızca kendi ısıl kapasitesiyle depolar; duvar sınıra ulaşana kadar motor çalışabilir. Kısa süreli test odaları ve deney motorları için.',
};
const TUR = { rejeneratif: 'kanal', film: 'film', ablatif: 'ablatif', isinim: 'isinim', transpirasyon: 'transpirasyon', emici: 'emici' };
const GEO_ANAHTAR = new Set(['N', 'w', 'h', 't']);
/* dilim 60°, kamera dış yüze bakar (solda nikel ceket, sağda açık kanallar). İç (gaz) yüzü sıcaklık rengiyle boyalıdır; sahne
 * döndürülünce görünür. Dış yüz ile iç yüz tek bakış açısından birlikte görünmez (iç yüz önündeki duvarın arkasında kalır). */
const ACI = Math.PI / 3, DONUS = 0, F_IC = -0.4;   // F_IC: iç yüz etiketlerinin dilim içi açısı (rad)
const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);   // köşe renkleri doğrusal uzayda: sRGB değerini çevir (yoksa soluk görünür)
const sogRenk = (k) => (/ch4|metan/i.test(k) ? AKIS_RENK.ch4 : /h2|hidro/i.test(k) ? AKIS_RENK.lh2 : AKIS_RENK.rp1);

export default {
  id: 'rejeneratif', ad: 'Soğutma',
  ustYazi: 'Bölüm 3 · Soğutma',
  baslik: 'Rejeneratif soğutma: yakıt duvarı soğutur',
  altBaslik: 'Isı akısı boğazda tepe yapar; altı yöntem aynı temsilî odada, canlı Bartz profiliyle.',
  kur({ THREE, M, O }) {
    const grup = new THREE.Group();
    isiklar(THREE, grup, { merkez: [0, 0.6, 0.3], r: 0.6, guc: 0.7 });
    const d = sogVarsayilan();
    for (const [k, [, a, b]] of Object.entries(SOG_KD)) { const u = parseFloat(O.q.get(k)); if (Number.isFinite(u)) d[k] = Math.min(b, Math.max(a, u)); }
    for (const [k, [, se]] of Object.entries(SOG_SEC)) if (se[O.q.get(k)]) d[k] = O.q.get(k);
    let secim = 0, duvar = O.q.get('duvar') === 'tup' ? 'tup' : 'kanal', kesit = true, dilim = null, halka = null, sonuc = null, zamanlayici = 0, grafikler = null;
    const x0 = IST.ist[0].x, icTam = IST.ist.map(s => [s.r, -(s.x - x0)]), icCeket = icTam.slice(0, IST.iCeket + 1);
    const rAt = (x) => { const a = IST.ist; for (let i = 1; i < a.length; i++) if (a[i].x >= x) { const u = (x - a[i - 1].x) / (a[i].x - a[i - 1].x || 1); return a[i - 1].r + (a[i].r - a[i - 1].r) * u; } return a.at(-1).r; };
    const ara = (dizi, x, al) => { if (!dizi.length) return 0; if (x <= dizi[0].x) return al(dizi[0]); for (let i = 1; i < dizi.length; i++) if (dizi[i].x >= x) { const u = (x - dizi[i - 1].x) / (dizi[i].x - dizi[i - 1].x || 1); return al(dizi[i - 1]) + (al(dizi[i]) - al(dizi[i - 1])) * u; } return al(dizi.at(-1)); };
    const yontem = () => YONTEMLER[secim];
    const hesap = () => { sonuc = sogutmaHesap(yontem(), d); };
    function boya() {
      if (!dilim || !sonuc) return;
      const P = dilim.userData.parcalar, dv = sonuc.duvar;
      P.yuzeyRenk((y) => sicaklikRengi(ara(dv, x0 - y, v => v.T), true).map(v => lin(v / 255)));
      if (P.film && sonuc.Y) P.filmYogun((y) => 0.55 * ara(sonuc.Y.ceket, x0 - y, v => v.eta ?? 0));
      /* kesit konumu halkası: iç yüzde, dilim açısı boyunca */
      const xk = sonuc.kesitX, r = rAt(xk) - 0.002, y = -(xk - x0), A = ACI, p = [];
      for (let i = 0; i <= 24; i++) { const f = -A / 2 + A * i / 24; p.push(new THREE.Vector3(Math.sin(f) * r, y, Math.cos(f) * r)); }
      halka.geometry.setFromPoints(p); halka.geometry.computeBoundingSphere(); halka.userData.y = y; halka.userData.r = r;
    }
    function kur() {
      if (dilim) { grup.remove(dilim); dilim.traverse(o => { o.geometry?.dispose?.(); }); }
      const tur = yontem() === 'rejeneratif' ? duvar : TUR[yontem()];
      dilim = kurKanalDilimi(THREE, M, { ic: yontem() === 'isinim' ? icTam : icCeket, tur, N: tur === 'tup' ? Math.round(d.N * 0.6) : d.N, w: d.w / 1e3, h: d.h / 1e3, t: d.t / 1e3, akisRenk: sogRenk(d.sog), detay: 'yuksek', aci: ACI });
      const L = -Math.min(...(yontem() === 'isinim' ? icTam : icCeket).map(p => p[1]));
      dilim.rotation.y = DONUS;
      dilim.position.y = L + 0.08; grup.add(dilim); dilim.userData.kesit(kesit);
      if (!halka) { halka = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xffffff, toneMapped: false })); halka.userData.akis = true; halka.renderOrder = 4; }
      dilim.add(halka);
      boya();
    }
    const yenidenKur = (sonra) => { clearTimeout(zamanlayici); zamanlayici = setTimeout(() => { kur(); sonra?.(); }, 140); };
    const bicim = (k, v) => { const [, , , , , birim, bs] = SOG_KD[k]; return `${ondalik(v, bs)}${birim ? ` ${birim}` : ''}`; };
    function grafikCiz() {
      if (!grafikler) return;
      profilGrafik(grafikler.profil, sonuc.paneller, { xIm: sonuc.kesitX });
      const dg = (yontem() === 'rejeneratif' || yontem() === 'film') && sonuc.kesit?.Twc != null;
      grafikler.duvar.hidden = !dg; if (dg) duvarGrafik(grafikler.duvar, sonuc.kesit);
    }
    hesap();
    const B = {
      grup, secenekler: YONTEMLER.map(k => YONTEM_AD[k]), secimAdi: 'Soğutma yöntemi', varsayilan: 0, kesitVar: false, sure: 8, donukT: 2, k1: null,
      isik: { merkez: [0, 0.6, 0], r: 1.2 },
      kaynak: 'Model: roket_motor_sogutma/sogutma-model.mjs (bu sayfaya kopyalandı; eski sayfa emekliye ayrılıyor): Bartz gaz tarafı ısı aktarımı, kanatlı kanal ısıl direnci, Gnielinski / Dittus–Boelter soğutucu bağıntısı, adım adım karşı akış yürüyüşü; film etkinliği, ablatif gerileme, ışınım dengesi, transpirasyon üfleme, ısı emici süre modelleri. Malzeme sınırları ve özellikleri o dosyada kaynaklı / varsayım etiketli (GRCop-84, NARloy-Z, bakır, Inconel). Temsilî oda rt 0,12 m, ε 40 (varsayım). 3B dilimde katman kalınlıkları 3× büyütülmüştür (GÖSTERİM); kanal ve tüp sayısı kaydırıcıdan. Rejeneratif yapı: RS-25 astarı NARloy-Z, yaklaşık 390 kanal (Wikipedia "RS-25", erişim 2026-12-05); lüle lehimli paslanmaz tüp demeti. Tüp duvar görünümünde hesap eşdeğer kanal modeliyle yapılır.',
      urlSecim(q) { const k = q.get('yontem') ?? q.get('odak'); const i = YONTEMLER.indexOf(k); return i >= 0 ? i : null; },
      secimDegisti(i) { secim = i; hesap(); kur(); },
      kesitAyarla(b) { kesit = b; dilim?.userData.kesit(b); },
      cekim() { return cerceve(THREE, dilim, { yon: [0.95, 0.12, 1], pay: 1.05, sagPay: 0.06, kaydir: [0, -0.02, 0] }); },
      etiketler() {
        const ic = yontem() === 'isinim' ? icTam : icCeket, iB = IST.iBogaz, n = ic.length, A = ACI, fw = A / 2 - 0.12 * A;
        const pt = (i, dr, f) => { const [r, y] = ic[Math.max(0, Math.min(n - 1, i))]; return [Math.sin(f) * (r + dr), y, Math.cos(f) * (r + dr)]; };
        /* çapa eksenel konumdan (m, boğaz = 0): istasyonlar boğaz çevresinde sık, indeks oranı çapaları boğaza yığıyordu */
        const ix = (xm) => { let b = 0; for (let i = 1; i < n; i++) if (Math.abs(x0 - ic[i][1] - xm) < Math.abs(x0 - ic[b][1] - xm)) b = i; return b; };
        const bz = 3e-3, t = d.t / 1e3 * bz / 1e-3, h = d.h / 1e3 * 3;
        const tepe = etiket('Boğaz: en yüksek', dilim, pt(iB, -0.004, F_IC), () => sonuc.yontem === 'emici' ? `${ondalik(sonuc.tepe.q, 1)} s` : sonuc.yontem === 'transpirasyon' ? `G ${ondalik(sonuc.tepe.q, 0)} kg/m²s` : `q ${ondalik(sonuc.tepe.q / 1e6, 1)} MW/m²`);
        const xk = etiket('Kesit konumu x', halka, [Math.sin(0.3) * (halka.userData.r ?? 0.2), halka.userData.y ?? 0, Math.cos(0.3) * (halka.userData.r ?? 0.2)], () => `${ondalik(sonuc.kesitX * 1e3, 0)} mm`, { taraf: 'sol' });   // sol sütun: boğaz etiketinin çizgisiyle kesişmesin
        const gaz = etiket('Gaz yüzü', dilim, pt(ix(-0.3), -0.004, F_IC), () => (sonuc.kesit?.Twg != null ? `Twg ${Math.round(sonuc.kesit.Twg)} K (kesitte)` : 'iç yüz'));
        const y = yontem();
        if (y === 'rejeneratif' && duvar === 'tup') return [gaz, tepe, xk, etiket('Lehimli tüp demeti', dilim, pt(ix(0.2), 0.012, fw)), etiket('Çember kuşak', dilim, pt(ix(0.42), 0.02, -0.1)), etiket('Karşı akış', dilim, pt(ix(-0.4), 0.01, fw + 0.05), () => 'lüle → enjektör')];
        if (y === 'rejeneratif' || y === 'film') {
          const L = [gaz, tepe, xk, etiket('Bakır alaşım astar', dilim, pt(ix(-0.4), t / 2, fw), () => SG.MALZEME[d.mlz]?.ad ?? ''), etiket('Soğutma kanalları', dilim, pt(ix(0.2), t + h / 2, fw), () => `N ${d.N} · w ${ondalik(d.w, 1)} mm`), etiket('Elektroform nikel ceket', dilim, pt(ix(-0.15), t + h + 0.004, -0.25))];
          if (y === 'film') L.push(etiket('Film perdesi', dilim, pt(ix(-0.46), -0.006, F_IC + 0.1), () => `yakıtın %${d.film}'i`));
          else L.push(etiket('Karşı akış', dilim, pt(ix(0.42), t + h / 2, fw + 0.05), () => `çıkış ${Math.round(sonuc.Y.Tcikis)} K`));
          return L;
        }
        if (y === 'ablatif') return [gaz, tepe, etiket('Silika-fenolik astar', dilim, pt(ix(-0.35), 0.006, 0.1), () => `boğazda −${ondalik(sonuc.A.bogazGerileme * 1e3, 1)} mm`), etiket('Çelik gövde', dilim, pt(ix(0.25), 0.0135, -0.2))];
        if (y === 'isinim') return [gaz, tepe, xk, etiket('Niyobyum levha', dilim, pt(Math.round(n * 0.8), 0.003, 0.1), () => `ε ${ondalik(d.eps, 2)} · σT⁴`)];
        if (y === 'transpirasyon') return [gaz, tepe, xk, etiket('Gözenekli astar', dilim, pt(ix(-0.35), 0.002, 0.1), () => 'sinter tel örgü'), etiket('Üflenen soğutucu', dilim, pt(ix(-0.46), -0.008, F_IC + 0.1))];
        return [gaz, tepe, xk, etiket('Kalın bakır (ısı emici)', dilim, pt(ix(-0.35), 0.01, 0.1), () => SG.MALZEME[d.mlz]?.ad ?? '')];
      },
      ekKur(el, { yenile, baslik, cekimYenile }) {
        baslik('Profil ve ayarlar');
        const y = yontem(), [ana, anaSec, ek, ekSec] = SOG_DUZEN[y];
        if (y === 'rejeneratif') {
          const fs = document.createElement('fieldset'); fs.className = 'm3-ek-secim';
          fs.innerHTML = '<legend>Duvar yapısı</legend><label><input type="radio" name="m3-duvar" value="kanal"><span>Frezeli kanal</span></label><label><input type="radio" name="m3-duvar" value="tup"><span>Tüp duvar</span></label>';
          fs.querySelector(`input[value="${duvar}"]`).checked = true;
          fs.addEventListener('change', (e) => { duvar = e.target.value; kur(); cekimYenile(); yenile(); });
          el.append(fs);
        }
        const svgP = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), svgD = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svgP.setAttribute('role', 'img'); svgP.setAttribute('aria-label', 'Eksenel profil grafiği'); svgD.setAttribute('role', 'img'); svgD.setAttribute('aria-label', 'Duvar kesiti sıcaklıkları');
        el.append(svgP, svgD); grafikler = { profil: svgP, duvar: svgD };
        const liste = document.createElement('div'); liste.className = 'm3-ayarlar';
        const kaydirici = (k, ust) => {
          const [ad, a, b, adim] = SOG_KD[k], lab = document.createElement('label'); lab.className = 'm3-ayar';
          lab.innerHTML = `<span>${ad}</span><output></output><input type="range" min="${a}" max="${b}" step="${adim}">`;
          const inp = lab.querySelector('input'), out = lab.querySelector('output'); inp.value = d[k]; out.textContent = bicim(k, d[k]);
          inp.addEventListener('input', () => {
            d[k] = Number(inp.value); out.textContent = bicim(k, d[k]); hesap(); grafikCiz();
            if (GEO_ANAHTAR.has(k)) yenidenKur(() => { boya(); yenile(); }); else boya();
            yenile();
          });
          ust.append(lab);
        };
        const secici = (k, ust) => {
          const [ad, se] = SOG_SEC[k], lab = document.createElement('label'); lab.className = 'm3-ayar';
          lab.innerHTML = `<span>${ad}</span><select>${Object.entries(se).map(([v, s]) => `<option value="${v}">${s}</option>`).join('')}</select>`;
          const s = lab.querySelector('select'); s.value = d[k];
          s.addEventListener('change', () => { d[k] = s.value; hesap(); grafikCiz(); if (k === 'sog') kur(); else boya(); cekimYenile(); yenile(); });
          ust.append(lab);
        };
        for (const k of ana) kaydirici(k, liste);
        for (const k of anaSec) secici(k, liste);
        el.append(liste);
        if (ek.length || ekSec.length) {
          const det = document.createElement('details'); det.className = 'r3-katla'; det.innerHTML = '<summary>Daha fazla ayar</summary>';
          const l2 = document.createElement('div'); l2.className = 'm3-ayarlar'; for (const k of ek) kaydirici(k, l2); for (const k of ekSec) secici(k, l2);
          det.append(l2); el.append(det);
        }
        grafikCiz();
      },
      guncelle(t) {
        dilim?.userData.ayarla({ t, akis: 1 });
        const s = sonuc;
        return {
          ad: `${YONTEM_AD[yontem()]} soğutma`, ozet: OZET[yontem()],
          sayilar: s.sayilar.map(([a, b, tur]) => [a, tur ? `${b} (${tur})` : b]),
          faz: s.uyari ? `<b>Uyarı:</b> ${s.uyari}` : `${YONTEM_AD[yontem()]} · kesit x = ${ondalik(s.kesitX * 1e3, 0)} mm`,
        };
      },
    };
    kur();
    return B;
  },
};
