/* parca/index.mjs — roket motoru 3B parça kütüphanesinin tek giriş noktası.
 * Her fabrika: kurXxx(THREE, M, secenek) → THREE.Group; userData = { ad, kaynak, olcek, baglanti, ayarla, kesit, ucgen, ... }.
 * Ayrıntı ve API tablosu: parca/README.md. Saf fizik yardımcıları (DOM / three gerektirmez) `yasa` ad alanındadır. */
export { kurKureselVana, kurKelebekVana, kurCekValf } from './vana.mjs';
export { kurSolenoidVana, kurPiroVana, kurPatlamaDiski } from './vana2.mjs';
export { kurRegulator } from './regulator.mjs';
export { kurGirdapElemani, kurCarpismali, kurPintle, kurEnjektorKafasi, kurKaymaElemani, kurDusBasligi, sprey } from './enjektor.mjs';
export { kurTurbopompa } from './turbopompa.mjs';
export { kurItkiOdasi, kurGazJeneratoru, kurAtesleyici, alev } from './yanma.mjs';
export { kurGimbal, kurEyleyici, kurCOPV, kurKorukluHat, kurFiltre, kurDebimetre, clairautAcisi } from './yapi.mjs';
export { motorTopla } from './motor.mjs';
export { kurKatiTane, kurKatiMotor, kurSahaEklemi, EKLEM, taneMalzemesi, taneGeo, yanmaCizgileri } from './kati.mjs';
export { kurBlowdownTanki, kurSiviTank, degisenDonel, kapaliHacim, bolgeProfili, foldYuksekligi, SIVI_OLCU } from './tank.mjs';
export { kurBeslemeHatti, anRakor as hatAnRakor, flansCifti, kayanEklem, yalitimliBoru, hatDestegi, doldurmaVanasi, tupGovde } from './borulama.mjs';
export { kurRcsItici, kurRcsDortlu, TUR_OLCU } from './rcs.mjs';
export { kurMerlin1D, MERLIN_GEO } from './merlin.mjs';
export { kurRaptor, RAPTOR_GEO } from './raptor.mjs';
export { kurucu, boru, akisCizgisi, civatalar, ucgenSay, cizimSay, geoBirlestir, hareketliBul, AKIS_RENK, supurGeo, kanatGeo,
  yonlendir, egriNokta, anRakor, kaynakliEk, flansliBaglanti, boruKelepcesi, destekBraketi, emniyetTeliDizisi, kabloDemeti, hatDonatimi } from './temel.mjs';
export * as yasa from './yasa.mjs';

/* Bütün parça fabrikaları tek tabloda: denetim ve galeri döngüleri için (ad → fabrika). */
import * as V from './vana.mjs';
import * as V2 from './vana2.mjs';
import * as R from './regulator.mjs';
import * as E from './enjektor.mjs';
import * as T from './turbopompa.mjs';
import * as Y from './yanma.mjs';
import * as P from './yapi.mjs';
import * as MT from './motor.mjs';
import * as KT from './kati.mjs';
import * as TK from './tank.mjs';
import * as BR from './borulama.mjs';
import * as RC from './rcs.mjs';
import * as ML from './merlin.mjs';
import * as RP from './raptor.mjs';
export const FABRIKALAR = Object.freeze(Object.fromEntries(
  [V, V2, R, E, T, Y, P, KT, TK, BR, RC, ML, RP].flatMap(m => Object.entries(m).filter(([k, f]) => k.startsWith('kur') && typeof f === 'function'))
    .concat([['motorTopla', MT.motorTopla]]),
));
