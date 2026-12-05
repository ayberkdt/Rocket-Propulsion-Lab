/* dil.js — PRESET SAYFALARINI SEÇİLEN DİLDE GÖSTERİR (klasik betik, <head>'de).
 *
 * Açılış sayfasında (index.html) EN seçiliyken katalogdan açılan sahnelerin çoğu
 * Türkçe kalıyordu: 125 preset sayfasının 122'si lang="tr". Her sayfayı iki dilli
 * yeniden yazmak yerine bu katman, İngilizce seçiliyse sayfanın GÖRÜNEN metnini
 * merkezi bir sözlükten (core/ceviri/en.json, scripts/ceviri-cikar.mjs çıkarır)
 * çevirir:
 *   · metin düğümleri, title / aria-label / placeholder / alt, belge başlığı;
 *   · sonradan JS'in yazdıkları (MutationObserver) ve tuval yazısı (fillText);
 *   · sayılar şablonla korunur: "4. geçiş · 4 ayrık nokta" sözlükte
 *     "⟨#⟩. geçiş · ⟨#⟩ ayrık nokta" olarak durur; Türkçe ondalık virgül noktaya,
 *     binlik nokta virgüle döner.
 * Tam eşleşme yoksa sözlükteki parçalar (JS şablon dizelerinin sabit parçaları)
 * sözcük sınırında değiştirilir — ama sonuç hâlâ Türkçe kokuyorsa kabul edilmez
 * (yarı çevrilmiş cümle yerine tutarlı Türkçe). Etiketlerle bölünmüş cümleler
 * satır içi koşu olarak birlikte çevrilir (kosuCevir).
 *
 * Dil kaynağı: ?dil=tr (ya da ?lang=tr) yalnız bakım içindir; aksi hâlde HER ZAMAN en.
 * Kayıtlı tercih (localStorage 'sunumatik.lang') artık okunmaz.
 * İngilizce seçiliyse <html lang> "en" olur: core/tr-bicim.mjs (ondalık virgül)
 * yalnız lang="tr" iken kurulur, bu betik modüllerden önce çalıştığı için kurulmaz.
 * Sözlük gelene dek gövde en çok 5 s gizli kalır (Türkçe yanıp sönmesin).
 */
(function () {
  'use strict';
  var q = new URLSearchParams(location.search);
  var dil = q.get('dil') || q.get('lang');
  /* Tek kullanıcı dili İngilizce: kayıtlı 'tr' tercihi okunmaz (açılış sayfasında artık düğme yok);
     Türkçe yalnız bakım için ?dil=tr ile açılır. */
  if (dil !== 'tr') dil = 'en';
  var kok = document.documentElement;
  var sayfa = (kok.lang || '').slice(0, 2).toLowerCase();
  window.__dil = { dil: dil, aktif: false, sayfa: sayfa };
  if (dil !== 'en' || sayfa !== 'tr') return;

  kok.lang = 'en';
  kok.setAttribute('data-ceviri', 'en');
  var bekleStil = document.createElement('style');
  bekleStil.textContent = 'html[data-ceviri-bekle] body{visibility:hidden}';
  document.head.appendChild(bekleStil);
  kok.setAttribute('data-ceviri-bekle', '');
  var ac = function () { kok.removeAttribute('data-ceviri-bekle'); };
  setTimeout(ac, 5000);

  /* SAYI BİÇİMİ: sayfa betikleri sayıyı toLocaleString('tr-TR') / Intl.NumberFormat('tr-TR') ile biçimler ("3,15", "924.647").
     İngilizce modda 'tr' yerelleri en-GB'ye yönlendirilir; üretilen sayı dizeleri `uretilen` kümesine yazılır ki
     aşağıdaki enSayi onları ikinci kez (Türkçe biçim sanıp) çevirmesin. Elle yazılmış Türkçe HTML sayıları kümede yoktur → çevrilir. */
  var uretilen = new Set();
  var kayitSayi = function (str) {
    if (uretilen.size > 20000) uretilen.clear();
    var m = String(str).match(/[-−]?\d+(?:[.,]\d+)*/g);
    if (m) for (var i = 0; i < m.length; i++) if (/[.,]/.test(m[i]) && !/^[-−]?[1-9]\d{0,2}(\.\d{3})+$/.test(m[i])) uretilen.add(m[i]);   // "2.023": Türkçe binlik olabilir → kaydedilmez
    return str;
  };
  var trYerel = function (l) { return typeof l === 'string' && /^tr(-|$)/i.test(l) ? 'en-GB' : l; };
  try {
    var NF0 = Intl.NumberFormat, TLS0 = Number.prototype.toLocaleString;
    var NF1 = function (l, o) {
      var f = new NF0(trYerel(l), o), asil = f.format;
      Object.defineProperty(f, 'format', { value: function (v) { return kayitSayi(asil.call(f, v)); } });
      return f;
    };
    NF1.prototype = NF0.prototype; NF1.supportedLocalesOf = NF0.supportedLocalesOf;
    Intl.NumberFormat = NF1;
    Number.prototype.toLocaleString = function (l, o) { return kayitSayi(TLS0.call(this, trYerel(l), o)); };
  } catch (e) { /* yerel yönlendirme yoksa Türkçe biçim enSayi ile çevrilir */ }
  /* toFixed her zaman ondalık NOKTA yazar: (2.4).toFixed(3) = "2.400" binlik değil, ondalıktır. Kaydedilmezse enSayi onu
     Türkçe binlik sanıp "2,400" yapıyordu (İngilizce okura 1000 kat yanlış: roket tank/regülatör basınçları). */
  try {
    var TF0 = Number.prototype.toFixed;
    Number.prototype.toFixed = function (d) {
      var s = TF0.call(this, d);
      if (/\.\d{3}$/.test(s)) { if (uretilen.size > 20000) uretilen.clear(); uretilen.add(s); }
      return s;
    };
  } catch (e) { /* değiştirilemezse üç ondalıklı değerler binlik sanılabilir */ }
  /* Elle yazılmış ondalık virgül deyimi: x.toFixed(2).replace('.', ',') (≈90 sayfa). İngilizce modda ondalık NOKTA kalır:
     tam bu deyim (desen '.' ya da /\./, yerine ',') etkisiz olur; başka replace çağrıları değişmez. */
  try {
    var REPLACE0 = String.prototype.replace;
    String.prototype.replace = function (p, r) {
      if (r === ',' && (p === '.' || (p instanceof RegExp && p.source === '\\.'))) return String(this);
      return REPLACE0.apply(this, arguments);
    };
  } catch (e) { /* değiştirilemezse sayfa Türkçe virgüllü kalır */ }

  var src = document.currentScript && document.currentScript.src;
  var url = new URL('ceviri/en.json', src || location.href);
  /* Sahne sayfası önce KENDİ sözlüğünü ister (scripts/ceviri-bol.mjs: index.html'in import kapanışındaki
     dizeler, ortalama ~12 KB); yoksa bütün sözlüğe (1,3 MB) düşer. İç içe sayfalar bütün sözlüğü kullanır. */
  var sahne = String(location.pathname || '').match(/\/presets\/([\w-]+)\/(?:index\.html)?$/);
  var sahneUrl = sahne ? new URL('ceviri/en/' + sahne[1] + '.json', src || location.href) : null;
  var sozlukAl = function (u) { return fetch(u).then(function (r) { return r.ok ? r.json() : null; }); };

  var SAYI = /[-−]?\d+(?:[.,]\d+)*/g;
  var sablon = function (s) { return s.replace(/\s+/g, ' ').trim().replace(SAYI, '⟨#⟩'); };
  /* Türkçe sayı biçimi → İngilizce: 1.496.559 → 1,496,559 ; 0,67 → 0.67 */
  var enSayi = function (n) {
    if (uretilen.has(n)) return n;                                   // sayfa betiği zaten İngilizce biçimledi
    if (/^[-−]?[1-9]\d{0,2}(\.\d{3})+$/.test(n)) return n.replace(/\./g, ',');   // 0.889 ondalıktır, binlik değil
    return n.replace(/(\d),(\d)/g, '$1.$2');
  };
  var tam = null, kovalar = null, onbellek = new Map();
  var kac = function (x) { return x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); };
  var SAYI_RE = '[-−]?\\d+(?:[.,]\\d+)*';
  var HARIC = 'script,style,code,pre,samp,textarea,[data-ceviri-yok],.sk-kod';   // kbd çevrilir: tuş adları da Türkçe (Boşluk → Space)

  var TR_KALIR = /[çğışÇĞİŞ]|(?<![\p{L}\p{N}])(?:ve|ile|bir|için|veya|gibi|olarak|kadar|göre|değil|yok|var)(?![\p{L}\p{N}])/u;
  /* yalnız ö/ü taşıyan Türkçe sözcük de kalıntıdır ("sürükleme", "dönen", "üstel"); özel adlar hariç */
  var OZEL_AD = /^(Möbius|Gödel|Schrödinger|Müller|Görtler|Zürich|Köln|Jülich|Göttingen|München|Hückel|Rössler|Förster|Löwner|Böhm|Fröhlich|Düsseldorf|Würzburg|Tübingen|Lüders|Björck|Türksat|Türkiye|TÜİK|Göreme|GÖREME|Ö|Ü|ö|ü)$/;
  var TR_SOZ = /(?<![\p{L}\p{N}])(?:Kaynak|Kaynaklar|Sahne|Oynat|Duraklat|Kapat|Durum|Hedef|Mart|Nisan|Haziran|Temmuz|Ekim)(?![\p{L}\p{N}])/u;
  /* TÜRKÇE HARFSİZ TÜRKÇE (2026-10): "kademe", "zaman", "irtifa", "yunuslama" Türkçe harf taşımaz. Bu sözcükler
     (1) yarı çevrilmiş sonucu ("2. kademe · vertical liftoff · 4× zaman") Türkçe saydırmıyor, (2) parça
     çevirisinin kapısından ("irtifa 12 km · menzil 30 km") geçemiyor, (3) bütün sözlüğe geçişi tetiklemiyordu
     (sahne sözlüğünde olmayan "irtifa" ekranda kalıyordu). Ölçüt yüklü sözlükten çıkar: anahtarlarda geçip
     İngilizce değerlerde HİÇ geçmeyen, en az 4 harfli ASCII sözcükler. Tarama: kare-kaydet KARE_DIL aynı ölçütü kullanır. */
  var trAscii = new Set();
  /* oran: sözcüklerin en az dörtte biri böyle olmalı — İngilizce cümlede tek bir rastlantı ("the old tamam drum…")
     metni Türkçe saydırmasın. Yarı çevrilmiş SONUCU reddetmek için tek sözcük yeter (trKalir: herBiri). */
  function asciiTr(s, herBiri) {
    if (!trAscii.size) return false;
    var m = String(s).toLocaleLowerCase('tr').match(/[a-z]{3,}/g);
    if (!m) return false;
    var n = 0; for (var i = 0; i < m.length; i++) if (m[i].length >= 4 && trAscii.has(m[i])) n++;
    return herBiri ? n > 0 : n > 0 && n * 4 >= m.length;
  }
  function trKalir(s) {
    if (TR_KALIR.test(s) || TR_SOZ.test(s) || asciiTr(s, true)) return true;
    var m = s.match(/\p{L}*[öüÖÜ]\p{L}*/gu);
    if (m) for (var i = 0; i < m.length; i++) if (!OZEL_AD.test(m[i])) return true;
    return false;
  }
  /* girdide Türkçe izi (ö/ü dahil): yoksa parça çevirisi hiç denenmez — İngilizce metindeki bir
     sözcük Türkçe anahtarla çakışıp bozulmasın */
  /* Türkçe harf taşımayan sık arayüz sözcükleri de iz sayılır: "Kaynak: Bell 429 TCDS" başka türlü hiç denenmiyordu */
  var TR_IZ = /[çğıöşüÇĞİÖŞÜ]|(?<![\p{L}\p{N}])(?:ve|ile|bir|için|veya|gibi|olarak|kadar|göre|değil|yok|var|Kaynak|Kaynaklar|kaynak|Sahne|sahne|Oynat|Duraklat|Kapat|Durum|durum|Hedef|hedef|Ocak|Mart|Nisan|Haziran|Temmuz|Ekim)(?![\p{L}\p{N}])/u;
  function tamCevir(t) {
    var k = sablon(t);
    if (!tam.has(k)) return null;
    var sayilar = t.match(SAYI) || [], i = 0;
    return tam.get(k).replace(/⟨#⟩/g, function () { var n = sayilar[i++]; return n == null ? '' : enSayi(n); });
  }
  /* PARÇA ÇEVİRİSİ (tam eşleşme yoksa): sözlük anahtarları — sayılı olanlar dahil, ⟨#⟩ herhangi bir
     sayıyla eşleşir — metnin içinde en uzun önce aranır; aradaki tek başına sayılar İngilizce biçime
     döner. Sonuç hâlâ Türkçe kokuyorsa (Türkçe harf ya da bağlaç) KABUL EDİLMEZ, null döner:
     "Turuncu çizgiler: akım döner" → "Orange çizgiler: akım rotates" gibi yarı çevrilmiş cümle,
     tutarlı Türkçeden kötüdür (2026-10 tarama, akışkan sayfaları). Ölçüt trKalir(): ö/ü'lü sözcük de
     sayılır, OZEL_AD'daki özel adlar (Möbius, Gödel…) hariç. t boşlukları sıkıştırılmış gelir. */
  /* Arama İLK SÖZCÜĞE GÖRE KOVALANIR: 15 000 alternatifli tek regex her konumda bütün anahtarları
     deniyordu (230 karakterlik metin 190 ms — saniyede birkaç kez yazılan panel sayfayı dondurur).
     Şimdi yalnız sözcük başlarında, o sözcükle başlayan anahtarların küçük regex'i denenir (tembel
     derlenir, kova başına bir kez). Kova adı: ilk harf koşusu ("Turuncu"), sayı ise "#", yoksa ilk
     noktalama ("("). */
  /* alt çizgi sözcüğün parçası: kontrol_paneli içinde "kontrol" aranmaz */
  var HARFSAYI = /[\p{L}\p{N}_]/u, HARF = /\p{L}/u, HARF_KOSU = /\p{L}+/uy, SAYI_Y = /[-−]?\d+(?:[.,]\d+)*/y, SAYI_BAS = /^[-−]?\d/;
  /* sayıyla başlayan anahtarlar (688 tane) tek kovada ilk kullanımda ~220 ms derleniyordu: sayıdan
     sonraki ilk sözcüğe göre bölünür ("⟨#⟩ gün" → "#gün") */
  function ilkSozcuk(t) { var m = /^\p{L}+/u.exec(t); return m ? m[0] : t.charAt(0); }
  function kovaAdi(k) {
    if (k.indexOf('⟨#⟩') === 0) return '#' + ilkSozcuk(k.slice(3).replace(/^\s+/, ''));
    return ilkSozcuk(k);
  }
  function kovaRe(ad) {
    var kv = kovalar.get(ad);
    if (!kv) return null;
    if (!kv.re) {
      kv.liste.sort(function (a, b) { return b.length - a.length; });
      /* sözcük sınırı yalnız harf/rakamla (ya da sayıyla) biten anahtara: "çizgiden ±" ardından sayı gelebilir */
      kv.re = new RegExp('(?:' + kv.liste.map(function (x) { return kac(x).split('⟨#⟩').join(SAYI_RE) + (/[\p{L}\p{N}⟩]$/u.test(x) ? '(?![\\p{L}\\p{N}_])' : ''); }).join('|') + ')', 'uy');
    }
    return kv.re;
  }
  /* parçalar yan yana gelince sözcükler yapışmasın: çeviri "occupies" + "12.3" → "occupies 12.3" */
  var KENAR_SON = /[\p{L}\p{N}]$/u, KENAR_BAS = /^[\p{L}\p{N}]/u;
  /* boşluk yalnız ÇEVRİLMİŞ parçanın kenarına: özgün "3D", "x2" bitişik kalır */
  var sonCeviri = false;
  function bitistir(a, b, ceviri) {
    var r = a && b && (ceviri || sonCeviri) && KENAR_SON.test(a) && KENAR_BAS.test(b) ? a + ' ' + b : a + b;
    if (b) sonCeviri = !!ceviri;
    return r;
  }
  function parcaCevir(t) {
    if (!kovalar) return null;
    var out = '', i = 0, son = 0, n = t.length;
    sonCeviri = false;
    while (i < n) {
      var ch = t.charAt(i);
      /* sözcük ortası atlanır; noktalama ile başlayan anahtar ("'ünü kaplıyor…") sayıdan hemen sonra da denenir */
      if (/\s/.test(ch) || (i > 0 && HARFSAYI.test(ch) && HARFSAYI.test(t.charAt(i - 1)))) { i++; continue; }
      var sayi = null, ad;
      if (SAYI_BAS.test(t.slice(i, i + 2))) { SAYI_Y.lastIndex = i; sayi = SAYI_Y.exec(t)[0]; ad = '#' + ilkSozcuk(t.slice(i + sayi.length).replace(/^\s+/, '')); }
      else ad = HARF.test(ch) ? (HARF_KOSU.lastIndex = i, HARF_KOSU.exec(t)[0]) : ch;
      var re = kovaRe(ad);
      if (re) {
        re.lastIndex = i;
        var m = re.exec(t);
        if (m) { var y = tamCevir(m[0]); if (y != null) { out = bitistir(bitistir(out, t.slice(son, i)), y, true); i += m[0].length; son = i; continue; } }
      }
      if (sayi !== null) { out = bitistir(bitistir(out, t.slice(son, i)), enSayi(sayi)); i += sayi.length; son = i; continue; }
      i += ad.length;
    }
    out = bitistir(out, t.slice(son));
    return trKalir(out) ? null : out;
  }
  var YUZDE_ON = /(^|[\s(·:,/=+→±–—-])%\s?([-−]?\d+(?:[.,]\d+)*)/gu;
  function cevir(metin) {
    /* harfsiz metin çevrilmez; tek istisna Türkçe önek yüzde ("%63" → "63%") */
    if (!tam || !metin) return metin;
    /* yalnız sayı taşıyan hücre ("2,10"): Türkçe ondalık virgülü noktaya — yalnız belirsiz olmayan biçim (virgülden sonra
       1–2 ya da 4+ hane; tam 3 hane İngilizce binlik de olabilir, dokunulmaz) */
    if (!/\p{L}/u.test(metin) && !/%\s?\d/.test(metin)) return /\d,\d/.test(metin) ? metin.replace(/(\d),(\d{1,2}|\d{4,})(?!\d)/g, '$1.$2') : metin;
    if (onbellek.has(metin)) return onbellek.get(metin);
    var bas = metin.match(/^\s*/)[0], son = metin.match(/\s*$/)[0];
    var t = metin.trim(), y = tamCevir(t);
    /* JS'in toLocaleUpperCase('tr') ile büyüttüğü etiket ('verici' → 'VERİCİ'): küçük hâli aranır */
    if (y == null && /\p{Lu}{2}/u.test(t) && t === t.toLocaleUpperCase('tr')) {
      var kucuk = t.toLocaleLowerCase('tr'), yk = tamCevir(kucuk);
      if (yk == null) yk = tamCevir(kucuk.charAt(0).toLocaleUpperCase('tr') + kucuk.slice(1));
      if (yk != null) y = yk.toUpperCase();
    }
    /* kısa etiket (≤ 40 karakter: "itki / m·g", tuval lejantları) Türkçe harf taşımasa da denenir */
    if (y == null && (TR_IZ.test(t) || t.length <= 40 || asciiTr(t))) { var sik = t.replace(/\s+/g, ' '), p = parcaCevir(sik); if (p != null && p !== sik) y = p; }
    /* Türkçe önek yüzde İngilizcede sona: "propellant %50" → "propellant 50%" (sözlük önekleri "yakıt %" diye taşır) */
    var z = y == null ? t : y, z2 = z.replace(YUZDE_ON, '$1$2%');
    if (z2 !== z) y = z2;
    var sonuc = y == null ? metin : bas + y + son;
    if (onbellek.size > 20000) onbellek.clear();
    onbellek.set(metin, sonuc);
    return sonuc;
  }
  window.__dil.cevir = cevir;

  /* KOŞU ÇEVİRİSİ: JS'in innerHTML ile yazdığı "Turuncu çizgiler <b>şok</b>: akım bir anda döner…"
     DOM'da birkaç metin düğümüne bölünür; sözlükte ise etiketleri boşlukla silinmiş BÜTÜN cümle durur
     (ceviri-cikar.mjs). Düğüm tek başına çevrilemiyorsa, onu içeren satır içi koşu (br ya da blok
     sınırına kadar yan yana metin + b/i/sub/span…) birlikte çevrilir; çeviri koşunun ilk metin
     düğümüne yazılır, ötekiler boşalır, öğeler yerinde kalır. Kimlikli (JS'in güncellediği değer
     yuvası) öğe taşıyan koşuya dokunulmaz. Bedeli: koşu içindeki kalın/renk vurgusu gider;
     karşılığı: cümle tek dilde ve bütün. */
  var SATIR_ICI = /^(B|STRONG|I|EM|SUB|SUP|SPAN|A|ABBR|SMALL|MARK|U|S|Q|VAR|CITE|DFN|TIME|WBR)$/;
  var kosuOnbellek = new Map();
  function satirIciMi(c) { return c.nodeType === 3 || (c.nodeType === 1 && SATIR_ICI.test(c.tagName)); }
  /* koşu, düğümlerin ÖZGÜN metniyle aranır: <b>Kanal dar…</b> tek başına çevrildikten sonra koşu
     "The channel is narrow… Silindir…" diye karışık okunuyor, hiçbir anahtar tutmuyordu */
  var orijinal = new WeakMap();
  function ozgun(c) { return (orijinal.has(c) && yazdim.get(c) === c.data) ? orijinal.get(c) : c.data; }
  function bosluklu(c) {
    if (c.nodeType === 3) return ozgun(c);
    var out = ' ';
    for (var d = c.firstChild; d; d = d.nextSibling) out += d.nodeType === 1 && d.tagName === 'BR' ? ' ' : bosluklu(d);
    return out + ' ';
  }
  function guvenli(c) {
    if (c.nodeType !== 1) return true;
    if (c.id || c.hasAttribute('data-ceviri-yok') || !SATIR_ICI.test(c.tagName)) return false;
    var alt = c.getElementsByTagName('*');
    for (var i = 0; i < alt.length; i++) if (alt[i].id || alt[i].hasAttribute('data-ceviri-yok') || !(SATIR_ICI.test(alt[i].tagName) || alt[i].tagName === 'BR')) return false;
    return true;
  }
  function kosuCevir(n, yalnizTam) {
    var a = n;
    while (a.parentElement && SATIR_ICI.test(a.parentElement.tagName) && !a.parentElement.id) a = a.parentElement;
    var ebeveyn = a.parentElement;
    if (!ebeveyn || ebeveyn.closest(HARIC)) return false;
    var ilk = a, son = a;
    while (ilk.previousSibling && satirIciMi(ilk.previousSibling)) ilk = ilk.previousSibling;
    while (son.nextSibling && satirIciMi(son.nextSibling)) son = son.nextSibling;
    if (ilk === son && a === n) return false;                       // tek düğüm: cevir() zaten denedi
    var dugumler = [], ham = '', metinler = [];
    for (var c = ilk; ; c = c.nextSibling) {
      if (!guvenli(c)) return false;
      dugumler.push(c); ham += bosluklu(c);
      if (c.nodeType === 3) metinler.push(c);
      else { var w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT); for (var d = w.nextNode(); d; d = w.nextNode()) metinler.push(d); }
      if (c === son) break;
    }
    /* en az iki harfli metin düğümü: <div><span>Kalkış</span></div> bir koşu değildir, kendi düğümünde çevrilir */
    var harfli = 0;
    for (var h = 0; h < metinler.length; h++) if (/\p{L}/u.test(metinler[h].data)) harfli++;
    if (harfli < 2) return false;
    var t = ham.replace(/\s+/g, ' ').trim();
    var y = yalnizTam ? tamCevir(t) : kosuOnbellek.get(t);
    if (y === undefined) {
      y = tamCevir(t);
      if (y == null) y = parcaCevir(t);
      if (kosuOnbellek.size > 5000) kosuOnbellek.clear();
      kosuOnbellek.set(t, y);
    }
    if (y == null) return false;
    /* etiket silinirken araya giren boşluk: "shocks : the flow" → "shocks: the flow" */
    y = y.replace(/\s+([:;,!?)\]]|\.(?=\s|$))/g, '$1').replace(/([(\[])\s+/g, '$1');
    /* ÖĞELER SÖKÜLMEZ (sayfa JS'i span/b'yi sınıfıyla ya da firstElementChild ile tutuyor olabilir —
       launch_ascent, reentry_corridor): çeviri koşunun ilk doğrudan metin düğümüne (yoksa ilk metin
       düğümüne) yazılır, öteki metin düğümleri boşaltılır. */
    var oncesi = /^\s/.test(ham) ? ' ' : '', sonrasi = /\s$/.test(ham) ? ' ' : '';
    var hedef = null;
    for (var i = 0; i < dugumler.length && !hedef; i++) if (dugumler[i].nodeType === 3 && /\S/.test(dugumler[i].data)) hedef = dugumler[i];
    if (!hedef) hedef = metinler[0];
    for (var j = 0; j < metinler.length; j++) {
      if (!orijinal.has(metinler[j]) || yazdim.get(metinler[j]) !== metinler[j].data) orijinal.set(metinler[j], metinler[j].data);
      var yeniVeri = metinler[j] === hedef ? oncesi + y + sonrasi : '';
      yazdim.set(metinler[j], yeniVeri);
      if (metinler[j].data !== yeniVeri) metinler[j].data = yeniVeri;
    }
    return true;
  }

  var yazdim = new WeakMap();
  function metinDugumu(n) {
    var p = n.parentElement;
    if (!p || !n.isConnected || p.closest(HARIC)) return;
    var v = n.data;
    if (yazdim.get(n) === v) return;
    orijinal.set(n, v);
    /* önce koşunun BÜTÜNÜ sözlükte mi: kardeş düğümler tek tek çevrilirse bütün cümle eşleşmez olur */
    if (/\p{L}{2}/u.test(v) && kosuCevir(n, true)) return;
    var y = cevir(v);
    if (y === v && trKalir(v) && kosuCevir(n, false)) return;
    if (y === v) kaldi(v);
    yazdim.set(n, y);
    if (y !== v) n.data = y;
  }
  var OZ = ['title', 'aria-label', 'placeholder', 'alt'];
  function oznitelik(el) {
    /* textarea'nın HAZIR taslak metni (media_layouts'ta alt metin örneği) çevrilir; kullanıcının
       yazdığına dokunulmaz: yalnız değer hâlâ varsayılana eşitse ve bir kez */
    if (el.tagName === 'TEXTAREA' && !el.dataset.dilTaslak && el.value && el.value === el.defaultValue) {
      el.dataset.dilTaslak = '1';
      var yt = cevir(el.value);
      if (yt !== el.value) { el.defaultValue = yt; el.value = yt; } else kaldi(el.value);
    }
    /* textarea İÇERİĞİ kullanıcınındır (HARIC), ama aria-label / placeholder arayüz metnidir: dışlama kabından sorulur
       ("Mimari tarifi (JSON)" ekran okuyucuya İngilizce modda Türkçe okunuyordu) */
    var kap = el.tagName === 'TEXTAREA' ? el.parentElement : el;
    if (kap && kap.closest && kap.closest(HARIC)) return;
    for (var i = 0; i < OZ.length; i++) {
      var a = el.getAttribute(OZ[i]);
      if (a) { var y = cevir(a); if (y !== a) el.setAttribute(OZ[i], y); else kaldi(a); }
    }
    if (el.tagName === 'INPUT' && (el.type === 'button' || el.type === 'submit') && el.value) el.value = cevir(el.value);
    if (el.tagName === 'OPTION' && el.label && el.label !== el.textContent) el.label = cevir(el.label);
    /* grup başlığı: özel açılır liste (core/secim.mjs) onu görünür satır olarak çizer */
    if (el.tagName === 'OPTGROUP' && el.label) { var yg = cevir(el.label); if (yg !== el.label) el.label = yg; else kaldi(el.label); }
  }
  function agac(kokDugum) {
    if (kokDugum.nodeType === 3) { metinDugumu(kokDugum); return; }
    if (kokDugum.nodeType !== 1) return;
    oznitelik(kokDugum);
    /* önce topla, sonra çevir: blok çevirisi düğümleri söker, canlı yürüyücü yolunu kaybederdi */
    var w = document.createTreeWalker(kokDugum, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    var n, liste = [];
    while ((n = w.nextNode())) liste.push(n);
    for (var i = 0; i < liste.length; i++) { n = liste[i]; if (n.nodeType === 3) metinDugumu(n); else if (n.isConnected) oznitelik(n); }
  }

  /* tuval yazısı (grafik etiketleri, eksen adları) */
  var C2 = window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype;
  if (C2) ['fillText', 'strokeText', 'measureText'].forEach(function (ad) {
    var orj = C2[ad];
    C2[ad] = function (t) { var a = Array.prototype.slice.call(arguments); if (typeof t === 'string') { a[0] = cevir(t); if (a[0] === t) kaldi(t); } return orj.apply(this, a); };
  });

  /* sözlükten arama yapıları: tam eşleşme haritası + ilk sözcüğe göre parça kovaları */
  function sozlukKur(s) {
    tam = new Map();
    var anahtarlar = [], sozK = new Set(), sozV = new Set(), SOZ = /[a-zçğıöşü]{4,}/g;
    for (var k in s) {
      if (!Object.prototype.hasOwnProperty.call(s, k) || !s[k] || s[k] === k) continue;
      tam.set(k, s[k]);
      (k.toLocaleLowerCase('tr').match(SOZ) || []).forEach(function (w) { sozK.add(w); });
      (String(s[k]).toLocaleLowerCase('tr').match(SOZ) || []).forEach(function (w) { sozV.add(w); });
      /* parça adayı: en az 4 harflik sabit metin (⟨#⟩ yer tutucuları sayılmaz) */
      var sabit = k.replace(/⟨#⟩/g, '');
      /* ya da 2–3 harfli ama Türkçe harfli (şok, yıl, ağ, üst): bunlar İngilizce sözcükle çakışmaz */
      var harf = sabit.replace(/[^\p{L}]/gu, '');
      if (harf.length >= 4 || (harf.length >= 2 && /[çğıöşüÇĞİÖŞÜ]/.test(harf))) anahtarlar.push(k);
    }
    /* kovalar: ilk sözcük → anahtarlar (regex'i ilk kullanımda derlenir) */
    kovalar = new Map();
    for (var a = 0; a < anahtarlar.length; a++) {
      var ad = kovaAdi(anahtarlar[a]);
      if (!kovalar.has(ad)) kovalar.set(ad, { liste: [], re: null });
      kovalar.get(ad).liste.push(anahtarlar[a]);
    }
    trAscii = new Set(); sozK.forEach(function (w) { if (!sozV.has(w) && /^[a-z]+$/.test(w)) trAscii.add(w); });
    onbellek.clear(); kosuOnbellek.clear();
    window.__dil.boyut = tam.size; window.__dil.trAscii = trAscii.size;
  }
  /* GÜVENLİK AĞI: sahne sözlüğü import kapanışından üretilir; kapanış bir dosyayı kaçırırsa ekranda Türkçe
     kalır. cevir() Türkçe bir metni (metin düğümü, öznitelik, tuval yazısı) çeviremediği anda bütün sözlük
     bir kez indirilir ve sayfa yeniden çevrilir — tam kapsanan sayfa büyük dosyayı hiç indirmez. Sabit
     zamanlı denetim geç beliren metni kaçırıyordu (tarama: 12 sayfada tek satır). */
  var tumu = true, eksikZamani = 0;
  /* bütün yollar (tam, parça, koşu) denendi ve metin hâlâ Türkçe: bütün sözlük bir kez */
  function kaldi(t) { if (!tumu && !eksikZamani && (TR_KALIR.test(t) || TR_SOZ.test(t) || asciiTr(t))) { if (!window.__dil.tetik) window.__dil.tetik = String(t).trim().slice(0, 120); eksikVar(); } }   // tetik: tanı için
  function eksikVar() {
    if (tumu || eksikZamani) return;
    eksikZamani = setTimeout(function () {
      tumu = true;
      sozlukAl(url).then(function (s) {
        if (!s) return;
        /* sahnenin elle anahtarları üstte kalır: bütün sözlükte "Giriş" → "Input" iken sahnede "Entry"; salt değiştirince
           tek çevrilmemiş sözcük bütün yolculuk etiketlerini Türkçeye düşürüyordu (Kasım 2026, venus_rotorcraft) */
        if (sahneSozluk) for (var k in sahneSozluk) if (Object.prototype.hasOwnProperty.call(sahneSozluk, k)) s[k] = sahneSozluk[k];
        sozlukKur(s);
        window.__dil.kaynak = 'tum';
        if (!document.body) return;
        var w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (var n = w.nextNode(); n; n = w.nextNode()) if (orijinal.has(n) && yazdim.get(n) === n.data) n.data = orijinal.get(n);
        yazdim = new WeakMap();
        document.querySelectorAll('textarea[data-dil-taslak]').forEach(function (t) { if (t.value === t.defaultValue) delete t.dataset.dilTaslak; });
        document.title = cevir(document.title);
        agac(document.body);
      }).catch(function () {});
    }, 50);
  }

  var sahnedenGeldi = false, sahneSozluk = null;
  (sahneUrl ? sozlukAl(sahneUrl).catch(function () { return null; }) : Promise.resolve(null)).then(function (s) {
    if (s) { sahnedenGeldi = true; sahneSozluk = s; return s; }
    return sozlukAl(url);
  }).then(function (s) {
    if (!s) { ac(); return; }
    sozlukKur(s);
    tumu = !sahnedenGeldi;
    window.__dil.kaynak = sahnedenGeldi ? 'sahne' : 'tum';
    window.__dil.aktif = true;
    var basla = function () {
      document.title = cevir(document.title);
      /* scenes set document.title again on every section change (head, outside the body observer): translate each new title */
      var bas = document.querySelector('title');
      if (bas) new MutationObserver(function () { var c = cevir(document.title); if (c !== document.title) document.title = c; }).observe(bas, { childList: true, characterData: true, subtree: true });
      agac(document.body);
      new MutationObserver(function (kayitlar) {
        for (var i = 0; i < kayitlar.length; i++) {
          var r = kayitlar[i];
          if (r.type === 'characterData') metinDugumu(r.target);
          else if (r.type === 'attributes') oznitelik(r.target);
          else for (var j = 0; j < r.addedNodes.length; j++) agac(r.addedNodes[j]);
        }
      }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: OZ });
      ac();
    };
    if (document.body) basla(); else document.addEventListener('DOMContentLoaded', basla, { once: true });
  }).catch(function () { ac(); });
})();
