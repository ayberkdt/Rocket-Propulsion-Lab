/* bolumler.mjs — bölüm sırası (üst gezinti ile aynı, ≤ 7). */
import blowdown from './bolum-blowdown.mjs';
import siviTank from './bolum-sivi-tank.mjs';
import borulama from './bolum-borulama.mjs';
import rcs from './bolum-rcs.mjs';
import sistem from './bolum-sistem.mjs';
export const BOLUMLER = [blowdown, siviTank, borulama, rcs, sistem];
