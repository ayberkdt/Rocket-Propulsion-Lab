/* grafik.mjs — SAHNE İÇİ GRAFİK PANELİ: kameraya bağlı düzlem + tuval dokusu (WebGL içinde çizilir, DOM değil).
 * Grafikler doğrudan etiketlidir (açıklama kutusu yok), eksen metinleri ≥ 12 piksel ekran puntosu, tek vurgu rengi.
 * spec: { baslik, grafikler: [{ ad, x: { ad, min, max, birim? }, y: { ad, min, max }, seriler: [{ x[], y[], renk, ad }], isaret: { x, y, renk, etiket }, dikey?: { x, etiket } }] }
 * Çakışma önlemi: etiketler grafik alanının dışındaki üst şeritte ve eksen kenarındadır; eğri üstüne yazı yok (yalnız işaret etiketi,
 * sağ/sol yarıya göre yön değiştirir). Tuval 1000 piksel genişlik, ekranda ≈ 520 piksel (punto ×0,52). */
import { ondalik } from '../roket_parca_3b/ortak.mjs';

const FONT = '"Space Grotesk Deck", system-ui, sans-serif', MONO = '"JetBrains Mono Deck", ui-monospace, monospace';
const RENK = { zemin: 'rgba(9,12,17,0.94)', cizgi: '#2a303c', metin: '#eceef2', soluk: '#9aa1ad', sicak: '#ff9a52', oks: '#5ebafc', yak: '#edca68', izgara: 'rgba(154,161,173,0.18)' };

function adimBul(aralik, hedef = 5) {
  const ham = aralik / hedef, us = 10 ** Math.floor(Math.log10(ham)), f = ham / us;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * us;
}
export function grafikCiz(c, spec, W = 1000, hGraf = 300) {
  const n = spec.grafikler.length, H = 52 + n * hGraf + 12;
  c.width = W; c.height = H; const g = c.getContext('2d');
  g.clearRect(0, 0, W, H); g.fillStyle = RENK.zemin; g.fillRect(0, 0, W, H); g.strokeStyle = RENK.cizgi; g.lineWidth = 2; g.strokeRect(1, 1, W - 2, H - 2);
  g.fillStyle = RENK.soluk; g.font = `700 22px ${MONO}`; g.textBaseline = 'middle'; g.textAlign = 'left'; g.fillText(spec.baslik.toLocaleUpperCase('tr'), 24, 30);   // tr büyütmesi: dil.js küçük hâlini sözlükte bulur (toUpperCase 'i'yi 'I' yapıp eşleşmeyi bozuyordu)
  spec.grafikler.forEach((gr, k) => {
    const y0 = 52 + k * hGraf, sol = 96, sag = W - 40, ust = y0 + 44, alt = y0 + hGraf - 60;
    const X = (v) => sol + (v - gr.x.min) / (gr.x.max - gr.x.min) * (sag - sol), Yp = (v) => alt - (v - gr.y.min) / (gr.y.max - gr.y.min) * (alt - ust);
    g.fillStyle = RENK.metin; g.font = `700 26px ${FONT}`; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(gr.ad, 24, y0 + 18);
    /* ızgara + eksen metinleri */
    g.font = `500 22px ${MONO}`; g.fillStyle = RENK.soluk; g.strokeStyle = RENK.izgara; g.lineWidth = 1;
    const ay = adimBul(gr.y.max - gr.y.min, 4), ax = adimBul(gr.x.max - gr.x.min, 6);
    g.textAlign = 'right'; g.textBaseline = 'middle';
    for (let v = Math.ceil(gr.y.min / ay - 1e-9) * ay; v <= gr.y.max + 1e-9; v += ay) { const yy = Yp(v); g.beginPath(); g.moveTo(sol, yy); g.lineTo(sag, yy); g.stroke(); const enAlt = Math.abs(v - gr.y.min) < ay * 1e-6; g.textBaseline = enAlt ? 'bottom' : 'middle'; g.fillText(ondalik(v, ay < 1 ? 1 : 0), sol - 10, enAlt ? yy - 2 : yy); }   // en alt değer eksen çizgisinin üstünde: köşede x'in ilk etiketiyle çakışmasın
    g.textAlign = 'center'; g.textBaseline = 'top';
    for (let v = Math.ceil(gr.x.min / ax - 1e-9) * ax; v <= gr.x.max + 1e-9; v += ax) { const xx = X(v); g.beginPath(); g.moveTo(xx, ust); g.lineTo(xx, alt); g.stroke(); g.fillText(ondalik(v, ax < 1 ? 1 : 0), xx, alt + 14); }   // işaret dairesi (r 9 + 2) eksen etiketine değmesin
    g.textAlign = 'right'; g.textBaseline = 'bottom'; g.fillText(gr.x.ad, sag, y0 + hGraf - 2);
    g.textAlign = 'left'; g.textBaseline = 'bottom'; g.fillStyle = RENK.soluk; g.fillText(gr.y.ad, sol, ust - 6);
    g.strokeStyle = RENK.soluk; g.lineWidth = 2; g.beginPath(); g.moveTo(sol, ust); g.lineTo(sol, alt); g.lineTo(sag, alt); g.stroke();
    /* seriler */
    for (const s of gr.seriler) {
      g.strokeStyle = s.renk; g.lineWidth = 4; g.lineJoin = 'round'; g.beginPath();
      s.x.forEach((xv, i) => { const px = X(xv), py = Yp(Math.min(gr.y.max, Math.max(gr.y.min, s.y[i]))); if (i) g.lineTo(px, py); else g.moveTo(px, py); });
      g.stroke();
    }
    if (gr.dikey) { const xx = X(gr.dikey.x); g.setLineDash([6, 6]); g.strokeStyle = RENK.soluk; g.lineWidth = 2; g.beginPath(); g.moveTo(xx, ust); g.lineTo(xx, alt); g.stroke(); g.setLineDash([]); }
    if (gr.isaret) {
      const px = X(gr.isaret.x), py = Yp(Math.min(gr.y.max, Math.max(gr.y.min, gr.isaret.y)));
      g.fillStyle = RENK.zemin; g.strokeStyle = gr.isaret.renk ?? RENK.metin; g.lineWidth = 4; g.beginPath(); g.arc(px, py, 9, 0, 6.2832); g.fill(); g.stroke();
      if (gr.isaret.etiket) {
        g.font = `700 22px ${MONO}`; g.fillStyle = RENK.metin; const solda = px > (sol + sag) / 2;
        g.textAlign = solda ? 'right' : 'left'; g.textBaseline = py < (ust + alt) / 2 ? 'top' : 'bottom'; const ex = px + (solda ? -16 : 16), ey = py + (g.textBaseline === 'top' ? 14 : -14), ew = g.measureText(gr.isaret.etiket).width;
        g.fillStyle = RENK.zemin; g.fillRect(solda ? ex - ew - 4 : ex - 4, g.textBaseline === 'top' ? ey - 2 : ey - 26, ew + 8, 28); g.fillStyle = RENK.metin; g.fillText(gr.isaret.etiket, ex, ey);   // zemin kutusu: eğri ve kesikli çizgi yazının içinden geçmesin
      }
    }
    if (gr.not) { g.font = `500 22px ${FONT}`; g.fillStyle = gr.notRenk ?? RENK.soluk; g.textAlign = 'right'; g.textBaseline = 'top'; g.fillText(gr.not, sag, y0 + 10); }
  });
  return H;
}

/** Kameraya bağlı panel. kur: { mesh, ciz(spec), yerlestir() } — sahne.scene'e kamera eklenmiş olmalı. */
export function grafikPaneli(THREE, S, kap, { genislikPx = 540, kenar = 20 } = {}) {
  const c = document.createElement('canvas'), tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const mz = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false, toneMapped: false });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mz); mesh.renderOrder = 200; mesh.frustumCulled = false; mesh.userData.akis = true; mesh.name = 'grafik paneli';
  S.kamera.add(mesh);
  let H = 1, sonSpec = null;
  const yerlestir = () => {
    const W = kap.clientWidth || 1, Hh = kap.clientHeight || 1, dz = 2, hw = 2 * dz * Math.tan(S.kamera.fov / 2 * Math.PI / 180), pw = Math.min(genislikPx, W * 0.46), ph = pw * H / 1000;
    const bw = hw / Hh;   // dünya birimi / piksel
    /* kamera görüntü kaydırması (sahne.mjs kayUygula → setViewOffset) kameraya bağlı paneli de kaydırır: ekrandaki kayma
       (sağa −offsetX/fullWidth·W, aşağı −offsetY/fullHeight·H) burada geri alınır, panel sağ alt köşede sabit kalır */
    const v = S.kamera.view, kx = v?.enabled ? -v.offsetX / v.fullWidth * W : 0, ky = v?.enabled ? -v.offsetY / v.fullHeight * Hh : 0;
    mesh.scale.set(pw * bw, ph * bw, 1);
    mesh.position.set((W / 2 - kenar - pw / 2 - kx) * bw, (-Hh / 2 + 44 + ph / 2 + ky) * bw, -dz);   // sağ alt: alt durum şeridinin (44 px) üstü
  };
  mesh.onBeforeRender = () => { yerlestir(); mesh.updateMatrixWorld(); };   // kay geçişte her kare değişir
  return {
    mesh,
    ciz(spec) { sonSpec = spec; H = grafikCiz(c, spec, 1000, spec.hGraf ?? 300); tex.needsUpdate = true; yerlestir(); },
    yerlestir, gizle(b) { mesh.visible = !b; },
    get spec() { return sonSpec; }, get yukseklik() { return H; },
    kutuPx() { const W = kap.clientWidth, Hh = kap.clientHeight, pw = Math.min(genislikPx, W * 0.46), ph = pw * H / 1000; return { x0: W - kenar - pw, x1: W - kenar, y0: Hh - 44 - ph, y1: Hh - 44 }; },
  };
}
