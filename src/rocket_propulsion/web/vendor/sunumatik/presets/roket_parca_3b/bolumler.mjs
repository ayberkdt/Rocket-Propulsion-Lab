/* bolumler.mjs — bölüm sırası (üst gezinti ile aynı, ≤ 7). */
import sistem from './bolum-sistem.mjs';
import vana from './bolum-vana.mjs';
import regulator from './bolum-regulator.mjs';
import enjektor from './bolum-enjektor.mjs';
import turbopompa from './bolum-turbopompa.mjs';
import atesleme from './bolum-atesleme.mjs';
import gimbal from './bolum-gimbal.mjs';
export const BOLUMLER = [sistem, vana, regulator, enjektor, turbopompa, atesleme, gimbal];
