/* bolumler.mjs — bölüm sırası (üst gezinti ile aynı, ≤ 7). */
import taneler from './bolum-taneler.mjs';
import yanma from './bolum-yanma.mjs';
import motor from './bolum-motor.mjs';
import segment from './bolum-segment.mjs';
import ateslik from './bolum-ateslik.mjs';
export const BOLUMLER = [taneler, yanma, motor, segment, ateslik];
