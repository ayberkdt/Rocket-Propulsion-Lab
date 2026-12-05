/* plum-gl.mjs — Hacimsel (ışın yürütmeli) egzoz plümü çizici, ham WebGL2 (üç.js gerekmez: tek tam ekran üçgen).

   Alan eksenel simetriktir; x ekseni plüm ekseni (lüle çıkışı x = 0, akış +x), uzunluk birimi lüle çıkış yarıçapı Re.
   Geometri ve sıcaklık alanı plum-model.mjs'ten gelen sayılarla kurulur:
     sınır yarıçapı R(x) = Rj + (1 − Rj)·cos(2πx/Ls)·e^(−x/Ld)  (Prandtl doğrusal girdap tabakası salınımı) + karışım büyümesi
     şok elmasları x_n = x₀ + n·Ls (parlaklık e^(−0,45n)), Mach diski x_MD (yarıçap r_MD), disk arkası T_disk (normal şok)
     art yanma: karışım tabakasında (r ≈ R) yakıtça zengin ürün × ortam yoğunluğu
   Işınım: emisyon–soğurma, j = ρ·LUT(T) (LUT: core/light-math kara cisim + hat renkleri, plum-renk.mjs), dτ = κ·ρ·ds.
   Ton eşleme 1 − e^(−I·pozlama), sonra sRGB. Lüle: kesik koni (ışın–koni kesişimi), basit metal gölgeleme. */

const VS = `#version 300 es
in vec2 p; out vec2 uv; void main(){ uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }`;

const FS = `#version 300 es
precision highp float;
in vec2 uv; out vec4 frag;
uniform vec4 uVp;            // görüntü alanı (piksel): x, y, w, h
uniform vec3 uKam, uHedef, uUp; uniform float uFov;
uniform float uRj, uLs, uLd, uXmd, uRmd, uDelta0, uLen, uTe, uTdisk, uTel, uAb, uKappa, uParc, uZaman, uPoz, uGok, uLut, uEps, uAdim, uIsik;
uniform sampler2D uLutTex, uProf; uniform int uAdimI; uniform float uTon;

float hash(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float gurultu(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }

vec3 lut(float T){ float u = clamp((T - 300.0) / 3700.0, 0.0, 1.0); return texture(uLutTex, vec2(u, (uLut + 0.5) / 6.0)).rgb; }
/* eksen profili (plum-model.mjs profilKur): R(x), elmas, disk, disk arkası */
vec4 profil(float x){ return texture(uProf, vec2(clamp(x / uLen, 0.0, 1.0) * (1023.0 / 1024.0) + 0.5 / 1024.0, 0.5)); }

/* sıcaklık alanı */
float sicaklik(float x, float r, vec4 pr, out float ab){
  float R = pr.x, rr = r / R;
  float T = uTe * (1.0 + 0.25 * (1.0 - smoothstep(0.0, 1.0, rr)));
  T += (uTel - uTe) * pr.y * (1.0 - smoothstep(0.35, 0.8, rr));
  if (uXmd > 0.0) {
    float disk = pr.z * (1.0 - smoothstep(uRmd * 0.85, uRmd * 1.05, r));
    float arka = pr.w * (1.0 - smoothstep(uRmd * 0.6, uRmd * 1.2, r));
    T = max(T, mix(T, uTdisk, max(disk, 0.85 * arka)));
  }
  T *= mix(1.0, 0.55, clamp(x / uLen, 0.0, 1.0));
  float kat = exp(-pow((r - R) / (0.22 + 0.06 * x), 2.0));
  ab = uAb * kat * smoothstep(0.0, 2.5, x) * exp(-x / (0.7 * uLen));
  return max(T, 2350.0 * ab);
}

bool silindir(vec3 ro, vec3 rd, float R, out float t0, out float t1){
  float a = rd.y * rd.y + rd.z * rd.z, b = ro.y * rd.y + ro.z * rd.z, c = ro.y * ro.y + ro.z * ro.z - R * R;
  if (a < 1e-6) { if (c > 0.0) return false; t0 = -1e5; t1 = 1e5; return true; }
  float d = b * b - a * c; if (d < 0.0) return false; d = sqrt(d);
  t0 = (-b - d) / a; t1 = (-b + d) / a; return true;
}
/* lüle: kesik koni r(x) = rt + (1 − rt)(x + L)/L, x ∈ [−L, 0]; odası silindir x ∈ [−L − 1,4, −L] */
float lule(vec3 ro, vec3 rd, out vec3 n){
  float L = 1.7, rt = 1.0 / sqrt(uEps), b = (1.0 - rt) / L, a = 1.0;   // r = a + b x  (x = 0'da 1)
  float tbest = 1e9;
  float A = rd.y * rd.y + rd.z * rd.z - b * b * rd.x * rd.x;
  float B = ro.y * rd.y + ro.z * rd.z - b * rd.x * (a + b * ro.x);
  float C = ro.y * ro.y + ro.z * ro.z - (a + b * ro.x) * (a + b * ro.x);
  float D = B * B - A * C;
  if (D > 0.0 && abs(A) > 1e-6) {
    float s = sqrt(D);
    for (int i = 0; i < 2; i++) {
      float t = (-B + (i == 0 ? -s : s)) / A;
      vec3 p = ro + rd * t;
      if (t > 0.0 && p.x > -L && p.x < 0.0 && t < tbest) { tbest = t; vec2 yz = normalize(p.yz); n = normalize(vec3(-b, yz)); }
    }
  }
  float rc = 0.62, t0, t1;
  if (silindir(ro, rd, rc, t0, t1)) {
    vec3 p = ro + rd * t0;
    if (t0 > 0.0 && p.x < -L && p.x > -L - 1.4 && t0 < tbest) { tbest = t0; n = normalize(vec3(0.0, p.yz)); }
  }
  /* enjektör kubbesi: yanma odasının başında yarım küre (merkez x = −L − 1,4, yarıçap rc) */
  vec3 oc = ro - vec3(-L - 1.4, 0.0, 0.0);
  float kb = dot(oc, rd), kc = dot(oc, oc) - rc * rc, kd = kb * kb - kc;
  if (kd > 0.0) { float tk = -kb - sqrt(kd); vec3 p = ro + rd * tk; if (tk > 0.0 && p.x <= -L - 1.4 && tk < tbest) { tbest = tk; n = normalize(p - vec3(-L - 1.4, 0.0, 0.0)); } }
  /* besleme hattı: kubbenin ardında ince boru (r = 0,16) */
  if (silindir(ro, rd, 0.16, t0, t1)) {
    vec3 p = ro + rd * t0;
    if (t0 > 0.0 && p.x < -L - 1.4 - rc * 0.9 && p.x > -L - 3.4 && t0 < tbest) { tbest = t0; n = normalize(vec3(0.0, p.yz)); }
  }
  return tbest;
}

void main(){
  vec2 px = (gl_FragCoord.xy - uVp.xy) / uVp.zw;
  if (px.x < 0.0 || px.y < 0.0 || px.x > 1.0 || px.y > 1.0) discard;
  vec2 q = px * 2.0 - 1.0; q.x *= uVp.z / uVp.w;
  vec3 f = normalize(uHedef - uKam), s = normalize(cross(f, uUp)), u = cross(s, f);
  vec3 rd = normalize(f + (q.x * s + q.y * u) * tan(uFov * 0.5)), ro = uKam;

  /* gök: yoğunluğa göre mavi → siyah */
  vec3 gok = mix(vec3(0.006, 0.008, 0.012), vec3(0.045, 0.085, 0.16), uGok) * (0.7 + 0.3 * px.y);
  vec3 renk = gok;

  vec3 nn; float tl = lule(ro, rd, nn);
  float Rmax = max(uRj, 1.0) + abs(1.0 - uRj) + 0.05 * uLen + 1.2;
  float t0, t1;
  vec3 I = vec3(0.0); float tau = 0.0;
  if (silindir(ro, rd, Rmax, t0, t1)) {
    /* x ∈ [0, uLen] dilimi: rd.x ≈ 0 iken bölme yok (eski sürümde ekranın ortasında yatay çizgi kalıyordu) */
    float sa = -1e5, sb = 1e5;
    if (abs(rd.x) > 1e-5) { float a0 = (0.0 - ro.x) / rd.x, a1 = (uLen - ro.x) / rd.x; sa = min(a0, a1); sb = max(a0, a1); }
    else if (ro.x < 0.0 || ro.x > uLen) { sa = 1.0; sb = 0.0; }
    float ta = max(max(t0, 0.0), sa);
    float tb = min(min(t1, tl), sb);
    if (tb > ta) {
      float ds = (tb - ta) / uAdim;
      float jit = hash(vec3(gl_FragCoord.xy, uZaman)) * ds;
      for (int ii = 0; ii < uAdimI; ii++) {              // tekdüze sınır: D3D derleyicisi döngüyü açmasın (ilk derleme 40 s → kısa)
        float i = float(ii);
        float t = ta + jit + i * ds;
        vec3 p = ro + rd * t;
        float x = p.x; if (x < 0.0 || x > uLen) continue;
        vec4 pr = profil(x);
        float r = length(p.yz), R = pr.x;
        float yum = 0.07 + 0.02 * x;
        float icerde = 1.0 - smoothstep(R - yum, R + yum, r);
        if (icerde <= 0.001 && uAb <= 0.0) continue;
        /* üç oktav: en ince oktav (2026-11) kayma tabakasındaki küçük girdapları verir — eski iki oktav büyütülünce kaba kalıyordu */
        float tur = gurultu(vec3(x * 1.1 - uZaman * 3.0, p.y * 1.6, p.z * 1.6)) * 0.55 + gurultu(vec3(x * 2.3 - uZaman * 5.0, p.y * 3.4, p.z * 3.4)) * 0.29
                  + gurultu(vec3(x * 5.1 - uZaman * 9.0, p.y * 7.3, p.z * 7.3)) * 0.16;
        float rho = icerde / (R * R) * (0.75 + 0.5 * tur * smoothstep(1.0, 5.0, x));
        float ab; float T = sicaklik(x, r, pr, ab);
        float abR = ab * (0.6 + 0.8 * tur);
        vec3 j = lut(T) * (rho + 2.0 * abR);
        /* Al2O3: yüksek albedolu parçacıklar ortam ışığını saçar, aşağı akışta beyaz duman */
        vec3 sac = uParc * rho * (vec3(0.7) * uIsik + vec3(0.15)) * (0.5 + smoothstep(0.3, 1.0, x / uLen));
        float kap = uKappa * rho + uParc * 0.6 * rho;
        float tr = exp(-tau);
        I += tr * (j + sac) * ds;
        tau += kap * ds;
        if (tau > 6.0) break;
      }
    }
  }
  if (tl < 1e8) {
    vec3 L1 = normalize(vec3(-0.3, 0.8, 0.5));
    float dif = 0.25 + 0.75 * max(0.0, dot(nn, L1));
    vec3 pl = ro + rd * tl;
    vec3 met = vec3(0.30, 0.31, 0.34) * dif * (0.4 + 0.6 * uIsik) + vec3(0.25, 0.12, 0.06) * smoothstep(-0.4, 0.0, pl.x) * 0.6;
    /* gövde ayrıntısı (görsel): lüle eteğinde soğutma borusu şeritleri, çıkış dudağı, boğaz manifoldu ve enjektör flanşı */
    float boru = (pl.x > -1.7) ? 0.80 + 0.20 * sin(atan(pl.z, pl.y) * 28.0) : 1.0;
    float halka = 1.0 + 0.55 * smoothstep(0.08, 0.0, abs(pl.x + 0.04)) - 0.40 * smoothstep(0.10, 0.0, abs(pl.x + 1.7))
                + 0.35 * smoothstep(0.07, 0.0, abs(pl.x + 3.1)) - 0.25 * smoothstep(0.05, 0.0, abs(pl.x + 2.4));
    renk = met * boru * halka;
  }
  vec3 ton = 1.0 - exp(-pow(I * uPoz, vec3(uTon)));         // uTon < 1: geniş dinamik aralığı sıkıştırır (parlaklık sırası korunur)
  renk = renk * exp(-tau) + ton;
  renk = pow(clamp(renk, 0.0, 1.0), vec3(1.0 / 2.2));
  frag = vec4(renk, 1.0);
}`;

export class PlumGL {
  constructor(canvas) {
    const t0 = performance.now();
    const gl = canvas.getContext('webgl2', { antialias: false, preserveDrawingBuffer: true, alpha: false });
    if (!gl) throw new Error('WebGL2 yok');
    this.gl = gl; this.canvas = canvas;
    const sh = (tip, kaynak) => { const s = gl.createShader(tip); gl.shaderSource(s, kaynak); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
    this.pr = pr; gl.useProgram(pr);
    const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.u = {};
    for (let i = 0, n = gl.getProgramParameter(pr, gl.ACTIVE_UNIFORMS); i < n; i++) { const a = gl.getActiveUniform(pr, i); this.u[a.name] = gl.getUniformLocation(pr, a.name); }
    this.tex = gl.createTexture(); this.texP = gl.createTexture();
    this.derlemeMs = performance.now() - t0;
  }
  /** satirlar: 6 × 256 RGB (doğrusal, Float32) — plum-renk.mjs lutKur(). */
  lut(veri) {
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, 256, 6, 0, gl.RGBA, gl.FLOAT, veri);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  /** Eksen profili: 1024 × 1 RGBA Float32 (plum-model.mjs profilKur). */
  profil(veri) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.texP);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1024, 1, 0, gl.RGBA, gl.FLOAT, veri);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.activeTexture(gl.TEXTURE0);
  }
  boyutla(w, h) { if (this.canvas.width !== w || this.canvas.height !== h) { this.canvas.width = w; this.canvas.height = h; } }
  temizle() { const gl = this.gl; gl.viewport(0, 0, this.canvas.width, this.canvas.height); gl.clearColor(10 / 255, 12 / 255, 15 / 255, 1); /* kabuk zemini --mls-zemin #0A0C0F */ gl.clear(gl.COLOR_BUFFER_BIT); }
  /** Bir görüntü alanına (piksel, alt-sol köken) bir plüm çizer. p: tekdüze değerler. */
  ciz(vp, p) {
    const gl = this.gl, u = this.u;
    gl.useProgram(this.pr);
    gl.viewport(vp[0], vp[1], vp[2], vp[3]);
    gl.uniform4f(u.uVp, vp[0], vp[1], vp[2], vp[3]);
    gl.uniform3fv(u.uKam, p.kam); gl.uniform3fv(u.uHedef, p.hedef); gl.uniform3fv(u.uUp, p.up ?? [0, 1, 0]);
    gl.uniform1f(u.uTon, p.uTon ?? 0.6);
    for (const k of ['uFov', 'uRj', 'uLs', 'uLd', 'uXmd', 'uRmd', 'uDelta0', 'uLen', 'uTe', 'uTdisk', 'uTel', 'uAb', 'uKappa', 'uParc', 'uZaman', 'uPoz', 'uGok', 'uLut', 'uEps', 'uAdim', 'uIsik']) if (u[k]) gl.uniform1f(u[k], p[k]);
    gl.uniform1i(u.uAdimI, Math.round(p.uAdim));
    if (p.profil) this.profil(p.profil);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.texP); gl.uniform1i(u.uProf, 1);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.tex); gl.uniform1i(u.uLutTex, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}

/** JS ikizi: kamera izdüşümü (kaplama katmanındaki etiketler için). Dönen [x, y] CSS piksel (görüntü alanına göre). */
export function izdusum(P, kam, hedef, fov, w, h, up = [0, 1, 0]) {
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const nrm = (a) => { const l = Math.hypot(...a); return a.map((v) => v / l); };
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const f = nrm(sub(hedef, kam)), s = nrm(cross(f, up)), u = cross(s, f);
  const d = sub(P, kam), z = dot(d, f);
  if (z <= 0) return [NaN, NaN];
  const t = Math.tan(fov / 2), qx = dot(d, s) / z / t, qy = dot(d, u) / z / t;
  return [(qx / (w / h) + 1) / 2 * w, (1 - (qy + 1) / 2) * h];
}
